"""Dedicated V3 Inference Adapters for Borrower (XGBoost / SIHCR-V1) & Lender (Logistic Regression / SIFIR-V1).

Reproduces original fitted imputation, standard scaling, champion estimation,
Platt logistic-logit calibration, bundle thresholds, and baseline-replacement
sensitivity explanations without loading untrusted arbitrary binaries.
"""

from __future__ import annotations

from datetime import datetime, timezone
import math
import uuid
from typing import Any

import numpy as np
from scipy.special import expit, logit
import xgboost as xgb

from backend.core.schemas import (
    LenderRiskPredictionResponse,
    MLPredictionResponse,
    RiskCategory,
    TopFactor,
)
from backend.ml.schemas.v3 import BORROWER_V3_FEATURES, LENDER_V3_FEATURES
from backend.ml.services.feature_engineering import (
    derive_borrower_v3_features,
    derive_lender_v3_features,
)

DISCLAIMER_V3 = "Synthetic simulation only; not validated for real Indian lending."


def _transform_row(
    row_dict: dict[str, Any],
    features: list[str],
    medians: np.ndarray,
    mean: np.ndarray,
    scale: np.ndarray,
) -> np.ndarray:
    arr = np.array(
        [[np.nan if row_dict.get(f) is None else float(row_dict[f]) for f in features]],
        dtype=np.float64,
    )
    arr = np.where(np.isnan(arr), medians, arr)
    return (arr - mean) / scale


def _apply_platt(raw_prob: float, cal_cfg: dict[str, Any]) -> float:
    eps = float(cal_cfg.get("clip_eps", 1e-12))
    coef = float(cal_cfg["coef"])
    intercept = float(cal_cfg["intercept"])
    clipped = min(max(float(raw_prob), eps), 1.0 - eps)
    cal_prob = float(expit(coef * float(logit(clipped)) + intercept))
    if not math.isfinite(cal_prob) or not (0.0 <= cal_prob <= 1.0):
        raise ValueError(f"Calibrated probability out of finite [0,1] bounds: {cal_prob}")
    return cal_prob


def _classify_v3(prob: float, thresholds: dict[str, Any]) -> tuple[RiskCategory, float, bool]:
    t_med = float(thresholds["medium"])
    t_high = float(thresholds["high"])
    review_t = float(thresholds.get("review_threshold", t_med))
    if prob >= t_high:
        cat = RiskCategory.HIGH
    elif prob >= t_med:
        cat = RiskCategory.MEDIUM
    else:
        cat = RiskCategory.LOW
    return cat, review_t, bool(prob >= review_t)


class _BaseV3Adapter:
    """Shared math helper for calibrated probability and baseline-replacement sensitivity."""

    def __init__(self, bundle: dict[str, Any], checksum: str | None) -> None:
        self.bundle = bundle
        self.checksum = checksum
        self.features: list[str] = list(bundle["features"])
        self.medians = np.asarray(bundle["imputer_medians"], dtype=np.float64)
        self.mean = np.asarray(bundle["scaler_mean"], dtype=np.float64)
        self.scale = np.asarray(bundle["scaler_scale"], dtype=np.float64)
        self.cal_cfg: dict[str, Any] = dict(bundle["calibrator"])
        self.reference: dict[str, float] = dict(bundle["reference"])
        self.thresholds: dict[str, Any] = dict(bundle["thresholds"])
        self.booster: xgb.Booster | None = bundle.get("_native_booster")

    def _raw_prob(self, x_scaled: np.ndarray) -> float:
        champ = str(self.bundle["champion"])
        if champ == "XGBoost":
            if self.booster is None:
                raise RuntimeError("XGBoost native Booster not initialized")
            raw_p = float(self.booster.predict(xgb.DMatrix(x_scaled))[0])
        elif champ == "Logistic Regression":
            lin = self.bundle["linear_estimator"]
            coef = np.asarray(lin["coef"], dtype=np.float64)
            intercept = float(lin["intercept"])
            raw_p = float(expit(float(x_scaled[0] @ coef + intercept)))
        else:
            raise RuntimeError(f"Unsupported V3 champion algorithm: {champ}")
        if not math.isfinite(raw_p):
            raise ValueError(f"Non-finite model output: {raw_p}")
        return raw_p

    def _calibrated_prob(self, row_dict: dict[str, Any]) -> float:
        x_scaled = _transform_row(row_dict, self.features, self.medians, self.mean, self.scale)
        return _apply_platt(self._raw_prob(x_scaled), self.cal_cfg)

    def _sensitivity_factors(self, row_dict: dict[str, Any], base_prob: float, top_n: int = 5) -> list[TopFactor]:
        deltas: list[tuple[str, float]] = []
        for f in self.features:
            mod = dict(row_dict)
            mod[f] = self.reference[f]
            p_ref = self._calibrated_prob(mod)
            # delta_probability > 0 means current input value raises risk relative to median baseline
            deltas.append((f, base_prob - p_ref))
        deltas.sort(key=lambda item: abs(item[1]), reverse=True)
        out: list[TopFactor] = []
        for fname, dp in deltas[:top_n]:
            direction = "increases_risk" if dp >= 0.0 else "decreases_risk"
            out.append(
                TopFactor(
                    feature=fname,
                    importance_or_contribution=round(abs(dp), 8),
                    delta_probability=dp,
                    direction=direction,
                )
            )
        return out


class BorrowerV3Adapter(_BaseV3Adapter):
    """Borrower credit-risk engine (Champion: XGBoost, Dataset: SIHCR-V1, 20 features)."""

    def predict(self, loan_id: str, features: dict[str, Any]) -> MLPredictionResponse:
        if self.features != BORROWER_V3_FEATURES:
            raise ValueError("Borrower V3 feature schema mismatch against bundle")
        validated = derive_borrower_v3_features(features)
        ordered = validated.ordered_dict()

        prob = self._calibrated_prob(ordered)
        cat, review_t, review_flag = _classify_v3(prob, self.thresholds)
        factors = self._sensitivity_factors(ordered, prob, top_n=5)

        driver_txt = ", ".join(
            f"{tf.feature} ({'raises' if tf.direction == 'increases_risk' else 'lowers'} risk)"
            for tf in factors[:3]
        )
        explanation = (
            f"Simulated 12-month >=90 DPD probability: {prob * 100:.2f}% ({cat.value}). "
            f"Review flag: {'REQUIRED' if review_flag else 'Standard human review'} "
            f"(threshold {review_t:.4f}). Top sensitivity drivers: {driver_txt}. "
            "Sensitivity values show predictive impact relative to training medians, not causal proof."
        )

        return MLPredictionResponse(
            assessment_id=f"asmt_{uuid.uuid4().hex[:12]}",
            assessment_type="borrower",
            loan_id=loan_id,
            risk_category=cat,
            risk_score=prob,
            risk_probability=prob,
            risk_score_pct=round(prob * 100.0, 4),
            model_name=str(self.bundle["champion"]),
            model_version=str(self.bundle["version"]),
            training_dataset=str(self.bundle.get("dataset", "SIHCR-V1")),
            training_data_type=str(self.bundle.get("dataset_type", "synthetic_indian")),
            prediction_target=str(self.bundle.get("prediction_target", "Simulated >=90 DPD within 12 months")),
            prediction_horizon=str(self.bundle.get("prediction_horizon", "12 months")),
            review_threshold=review_t,
            review_flag=review_flag,
            human_review_required=True,
            calibrated=True,
            explanation_method="baseline_replacement_sensitivity",
            top_factors=factors,
            explanation=explanation,
            artifact_checksum=self.checksum,
            assessment_timestamp=datetime.now(timezone.utc),
            disclaimer=DISCLAIMER_V3,
            is_genuine=True,
        )


class LenderV3Adapter(_BaseV3Adapter):
    """Lender institutional-risk engine (Champion: Logistic Regression, Dataset: SIFIR-V1, 19 features)."""

    def predict(self, institution_id: str, features: dict[str, Any]) -> LenderRiskPredictionResponse:
        if self.features != LENDER_V3_FEATURES:
            raise ValueError("Lender V3 feature schema mismatch against bundle")
        validated = derive_lender_v3_features(features)
        ordered = validated.ordered_dict()

        prob = self._calibrated_prob(ordered)
        cat, review_t, review_flag = _classify_v3(prob, self.thresholds)
        factors = self._sensitivity_factors(ordered, prob, top_n=5)

        driver_txt = ", ".join(
            f"{tf.feature} ({'raises' if tf.direction == 'increases_risk' else 'lowers'} risk)"
            for tf in factors[:3]
        )
        explanation = (
            f"Advisory only — simulated 4-quarter institutional distress probability: {prob * 100:.2f}% ({cat.value}). "
            f"Review flag: {'FLAGGED' if review_flag else 'Normal advisory'} (threshold {review_t:.4f}). "
            f"Top sensitivity drivers: {driver_txt}. Lender model has low precision (2.55%) and reduced stress discrimination (0.631 AUC); human review required."
        )

        return LenderRiskPredictionResponse(
            assessment_id=f"asmt_{uuid.uuid4().hex[:12]}",
            assessment_type="lender",
            institution_id=institution_id,
            risk_category=cat,
            risk_score=prob,
            risk_probability=prob,
            risk_score_pct=round(prob * 100.0, 4),
            model_name=str(self.bundle["champion"]),
            model_version=str(self.bundle["version"]),
            training_dataset=str(self.bundle.get("dataset", "SIFIR-V1")),
            training_data_type=str(self.bundle.get("dataset_type", "synthetic_indian")),
            prediction_target=str(self.bundle.get("prediction_target", "Simulated institutional distress within 4 quarters")),
            prediction_horizon=str(self.bundle.get("prediction_horizon", "4 quarters")),
            review_threshold=review_t,
            review_flag=review_flag,
            human_review_required=True,
            calibrated=True,
            explanation_method="baseline_replacement_sensitivity",
            top_factors=factors,
            explanation=explanation,
            artifact_checksum=self.checksum,
            assessment_timestamp=datetime.now(timezone.utc),
            disclaimer=DISCLAIMER_V3,
            is_genuine=True,
        )
