"""Missing-model-safe dual inference router supporting active V3 engines and controlled V2 rollback."""

from typing import Any, Protocol
import pandas as pd

from backend.core.schemas import (
    LenderRiskPredictionResponse,
    MLPredictionResponse,
    RiskCategory,
    TopFactor,
)
from backend.ml.adapters.v3 import BorrowerV3Adapter, LenderV3Adapter
from backend.ml.registry import DualModelRegistry, ModelAvailability, model_registry

BORROWER_HISTORY_KEYS = [
    "DAYS_EMPLOYED",
    "prior_credit_count",
    "max_overdue_days",
    "outstanding_debt",
    "late_payment_ratio",
    "paid_installment_count",
    "bureau_delinquent_month_ratio",
    "previous_refusal_ratio",
    "pos_mean_days_past_due",
    "card_mean_utilization",
    "active_credit_count",
    "mean_credit_amount",
    "mean_overdue_amount",
    "mean_payment_delay",
    "mean_payment_shortfall",
]


class ModelUnavailableError(RuntimeError):
    """Raised when a genuine trained model artifact is not available."""


class RiskInferenceAdapter(Protocol):
    def predict_borrower(self, loan_id: str, features: dict[str, Any]) -> MLPredictionResponse: ...
    def predict_lender(
        self, institution_id: str, features: dict[str, Any]
    ) -> LenderRiskPredictionResponse: ...


def _opt_float(val: Any) -> float | None:
    if val is None:
        return None
    return float(val)


def _map_v2_borrower_payload(features: dict[str, Any]) -> dict[str, Any]:
    """Legacy V2 mapping retained exclusively for V2 rollback mode."""
    if "AMT_INCOME_TOTAL" in features and "AMT_CREDIT" in features and "AMT_ANNUITY" in features:
        mapped = dict(features)
        for k in ["AMT_GOODS_PRICE", *BORROWER_HISTORY_KEYS]:
            mapped.setdefault(k, None)
        return mapped

    monthly_income = float(features.get("monthly_income", 0))
    requested_amount = float(features.get("requested_amount", 0))
    tenure_months = max(int(features.get("tenure_months", 12)), 1)

    on_time = features.get("on_time_payments")
    late = features.get("late_payments")
    late_ratio = None
    paid_count = None
    if on_time is not None and late is not None and (int(on_time) + int(late)) > 0:
        late_ratio = float(late) / float(int(on_time) + int(late))
        paid_count = int(on_time) + int(late)

    raw_debt = (
        features.get("existing_debt")
        if features.get("existing_debt") is not None
        else features.get("outstanding_debt")
    )

    return {
        "AMT_INCOME_TOTAL": monthly_income * 12.0,
        "AMT_CREDIT": requested_amount,
        "AMT_ANNUITY": (requested_amount / tenure_months) * 12.0,
        "AMT_GOODS_PRICE": requested_amount,
        "DAYS_EMPLOYED": _opt_float(features.get("DAYS_EMPLOYED")),
        "prior_credit_count": _opt_float(features.get("prior_credit_count")),
        "max_overdue_days": _opt_float(features.get("max_overdue_days")),
        "outstanding_debt": _opt_float(raw_debt),
        "late_payment_ratio": _opt_float(features.get("late_payment_ratio"))
        if features.get("late_payment_ratio") is not None
        else late_ratio,
        "paid_installment_count": _opt_float(features.get("paid_installment_count"))
        if features.get("paid_installment_count") is not None
        else (float(paid_count) if paid_count is not None else None),
        "bureau_delinquent_month_ratio": _opt_float(features.get("bureau_delinquent_month_ratio")),
        "previous_refusal_ratio": _opt_float(features.get("previous_refusal_ratio")),
        "pos_mean_days_past_due": _opt_float(features.get("pos_mean_days_past_due")),
        "card_mean_utilization": _opt_float(features.get("card_mean_utilization")),
        "active_credit_count": _opt_float(features.get("active_credit_count")),
        "mean_credit_amount": _opt_float(features.get("mean_credit_amount")),
        "mean_overdue_amount": _opt_float(features.get("mean_overdue_amount")),
        "mean_payment_delay": _opt_float(features.get("mean_payment_delay")),
        "mean_payment_shortfall": _opt_float(features.get("mean_payment_shortfall")),
    }


def _to_top_factors(raw_factors: list[dict[str, Any]]) -> list[TopFactor]:
    out: list[TopFactor] = []
    for f in raw_factors:
        direction = "increases_risk" if f.get("direction") == "increases" else "decreases_risk"
        val = float(f.get("contribution", 0.0))
        out.append(
            TopFactor(
                feature=str(f["feature"]),
                importance_or_contribution=round(abs(val), 6),
                delta_probability=val,
                direction=direction,
            )
        )
    return out


class ProductionModelInferenceAdapter:
    """Runs loaded V3 (or explicit rollback V2) engines; never fabricates or substitutes versions."""

    def __init__(self, registry: DualModelRegistry = model_registry) -> None:
        self.registry = registry

    def predict_borrower(self, loan_id: str, features: dict[str, Any]) -> MLPredictionResponse:
        entry = self.registry.get("borrower")
        if entry.status != ModelAvailability.READY or entry.pipeline is None:
            raise ModelUnavailableError(
                f"Borrower risk model is {entry.status.value}: {entry.error_message}"
            )

        # V3 Portable Bundle Dispatch
        if isinstance(entry.pipeline, dict) and entry.pipeline.get("version") == "V3":
            adapter = BorrowerV3Adapter(entry.pipeline, entry.checksum_sha256)
            return adapter.predict(loan_id=loan_id, features=features)

        # V2 Rollback Dispatch
        if entry.predict_module is not None and isinstance(entry.pipeline, dict):
            mapped = _map_v2_borrower_payload(features)
            raw = entry.predict_module.predict(mapped, entry.pipeline)
            score_pct = round(float(raw["risk_score"]) * 100.0, 4)
            return MLPredictionResponse(
                loan_id=loan_id,
                risk_category=RiskCategory(raw["risk_category"]),
                risk_score=score_pct,
                risk_probability=float(raw["risk_score"]),
                risk_score_pct=score_pct,
                model_name=str(raw["model_name"]),
                model_version=str(raw["model_version"]),
                training_dataset="Home Credit Default Risk",
                training_data_type="historical",
                prediction_target="Historical payment difficulty indicator",
                prediction_horizon="Historical window",
                top_factors=_to_top_factors(raw.get("top_factors", [])),
                explanation=str(raw["explanation"]),
                artifact_checksum=entry.checksum_sha256,
                disclaimer=str(raw.get("disclaimer", "demo risk indication only")),
                is_genuine=True,
            )

        expected_cols = entry.input_schema.get("required_keys") or list(features.keys())
        missing = [c for c in expected_cols if c not in features]
        if missing:
            raise ValueError(f"Missing required borrower model features: {missing}")
        df = pd.DataFrame([[features[c] for c in expected_cols]], columns=expected_cols)
        prob = float(entry.pipeline.predict_proba(df)[0][1])
        score = round(prob * 100.0, 4)
        category = (
            RiskCategory.LOW
            if prob < 0.30
            else (RiskCategory.MEDIUM if prob < 0.65 else RiskCategory.HIGH)
        )
        return MLPredictionResponse(
            loan_id=loan_id,
            risk_category=category,
            risk_score=score,
            risk_probability=prob,
            risk_score_pct=score,
            model_name=entry.model_name or "borrower_risk_model",
            model_version=entry.model_version or "unversioned",
            top_factors=[],
            explanation=f"Genuine model inference ({score:.2f}% default probability).",
            artifact_checksum=entry.checksum_sha256,
            is_genuine=True,
        )

    def predict_lender(
        self, institution_id: str, features: dict[str, Any]
    ) -> LenderRiskPredictionResponse:
        entry = self.registry.get("lender")
        if entry.status != ModelAvailability.READY or entry.pipeline is None:
            raise ModelUnavailableError(
                f"Lender institutional risk model is {entry.status.value}: {entry.error_message}"
            )

        # V3 Portable Bundle Dispatch
        if isinstance(entry.pipeline, dict) and entry.pipeline.get("version") == "V3":
            adapter = LenderV3Adapter(entry.pipeline, entry.checksum_sha256)
            return adapter.predict(institution_id=institution_id, features=features)

        # V2 Rollback Dispatch
        if entry.predict_module is not None and isinstance(entry.pipeline, dict):
            raw = entry.predict_module.predict(dict(features), entry.pipeline)
            score_pct = round(float(raw["risk_score"]) * 100.0, 4)
            return LenderRiskPredictionResponse(
                institution_id=institution_id,
                risk_category=RiskCategory(raw["risk_category"]),
                risk_score=score_pct,
                risk_probability=float(raw["risk_score"]),
                risk_score_pct=score_pct,
                model_name=str(raw["model_name"]),
                model_version=str(raw["model_version"]),
                training_dataset="FDIC Historical Bank Failures",
                training_data_type="historical",
                prediction_target="Historical bank failure indicator",
                prediction_horizon="12 months",
                top_factors=_to_top_factors(raw.get("top_factors", [])),
                explanation=f"Advisory only — {raw['explanation']}",
                artifact_checksum=entry.checksum_sha256,
                disclaimer=str(raw.get("disclaimer", "demo institutional risk indication only")),
                is_genuine=True,
            )

        expected_cols = entry.input_schema.get("required_keys") or list(features.keys())
        missing = [c for c in expected_cols if c not in features]
        if missing:
            raise ValueError(f"Missing required lender model features: {missing}")
        df = pd.DataFrame([[features[c] for c in expected_cols]], columns=expected_cols)
        prob = float(entry.pipeline.predict_proba(df)[0][1])
        score = round(prob * 100.0, 4)
        category = (
            RiskCategory.LOW
            if prob < 0.25
            else (RiskCategory.MEDIUM if prob < 0.60 else RiskCategory.HIGH)
        )
        return LenderRiskPredictionResponse(
            institution_id=institution_id,
            risk_category=category,
            risk_score=score,
            risk_probability=prob,
            risk_score_pct=score,
            model_name=entry.model_name or "lender_risk_model",
            model_version=entry.model_version or "unversioned",
            top_factors=[],
            explanation=f"Advisory only — genuine institutional model inference ({score:.2f}%).",
            artifact_checksum=entry.checksum_sha256,
            is_genuine=True,
        )


class TestOnlyMockInferenceAdapter:
    """Explicitly labeled test-only adapter; NEVER enabled in deployed mode."""

    def predict_borrower(self, loan_id: str, features: dict[str, Any]) -> MLPredictionResponse:
        return MLPredictionResponse(
            loan_id=loan_id,
            risk_category=RiskCategory.LOW,
            risk_score=0.185,
            risk_probability=0.185,
            risk_score_pct=18.5,
            model_name="TEST_MOCK_BORROWER",
            model_version="test-only",
            top_factors=[
                TopFactor(
                    feature="test_mock_factor",
                    importance_or_contribution=0.5,
                    delta_probability=-0.5,
                    direction="decreases_risk",
                )
            ],
            explanation="TEST-ONLY MOCK OUTPUT. Do not use for real/deployed decisions.",
            disclaimer="TEST-ONLY MOCK - NOT A GENUINE MODEL",
            is_genuine=False,
        )

    def predict_lender(
        self, institution_id: str, features: dict[str, Any]
    ) -> LenderRiskPredictionResponse:
        return LenderRiskPredictionResponse(
            institution_id=institution_id,
            risk_category=RiskCategory.LOW,
            risk_score=0.12,
            risk_probability=0.12,
            risk_score_pct=12.0,
            model_name="TEST_MOCK_LENDER",
            model_version="test-only",
            top_factors=[],
            explanation="TEST-ONLY MOCK OUTPUT. Do not use for real/deployed decisions.",
            disclaimer="TEST-ONLY MOCK - NOT A GENUINE MODEL",
            is_genuine=False,
        )
