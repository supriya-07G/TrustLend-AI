"""Missing-model-safe inference service with test-only DI adapter support."""

from typing import Any, Protocol
import pandas as pd

from backend.core.schemas import (
    LenderRiskPredictionResponse,
    MLPredictionResponse,
    RiskCategory,
    TopFactor,
)
from backend.ml.registry import DualModelRegistry, ModelAvailability, model_registry


class ModelUnavailableError(RuntimeError):
    """Raised when a genuine trained model artifact is not available."""


class RiskInferenceAdapter(Protocol):
    def predict_borrower(self, loan_id: str, features: dict[str, Any]) -> MLPredictionResponse: ...
    def predict_lender(
        self, institution_id: str, features: dict[str, Any]
    ) -> LenderRiskPredictionResponse: ...


class ProductionModelInferenceAdapter:
    """Runs genuine loaded joblib pipelines; never fabricates scores."""

    def __init__(self, registry: DualModelRegistry = model_registry) -> None:
        self.registry = registry

    def predict_borrower(self, loan_id: str, features: dict[str, Any]) -> MLPredictionResponse:
        entry = self.registry.get("borrower")
        if entry.status != ModelAvailability.READY or entry.pipeline is None:
            raise ModelUnavailableError(
                f"Borrower risk model is {entry.status.value}: {entry.error_message}"
            )
        expected_cols = entry.input_schema.get("features") or list(features.keys())
        missing = [c for c in expected_cols if c not in features]
        if missing:
            raise ValueError(f"Missing required borrower model features: {missing}")
        df = pd.DataFrame([[features[c] for c in expected_cols]], columns=expected_cols)
        prob = float(entry.pipeline.predict_proba(df)[0][1])
        score = round(prob * 100.0, 2)
        category = (
            RiskCategory.LOW
            if prob < 0.30
            else (RiskCategory.MEDIUM if prob < 0.65 else RiskCategory.HIGH)
        )
        return MLPredictionResponse(
            loan_id=loan_id,
            risk_category=category,
            risk_score=score,
            model_name=entry.model_name or "borrower_risk_model",
            model_version=entry.model_version or "unversioned",
            top_factors=[],
            explanation=f"Genuine model inference ({score:.2f}% default probability).",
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
        expected_cols = entry.input_schema.get("features") or list(features.keys())
        missing = [c for c in expected_cols if c not in features]
        if missing:
            raise ValueError(f"Missing required lender model features: {missing}")
        df = pd.DataFrame([[features[c] for c in expected_cols]], columns=expected_cols)
        prob = float(entry.pipeline.predict_proba(df)[0][1])
        score = round(prob * 100.0, 2)
        category = (
            RiskCategory.LOW
            if prob < 0.25
            else (RiskCategory.MEDIUM if prob < 0.60 else RiskCategory.HIGH)
        )
        return LenderRiskPredictionResponse(
            institution_id=institution_id,
            risk_category=category,
            risk_score=score,
            model_name=entry.model_name or "lender_risk_model",
            model_version=entry.model_version or "unversioned",
            top_factors=[],
            explanation=f"Genuine institutional model inference ({score:.2f}% distress probability).",
            is_genuine=True,
        )


class TestOnlyMockInferenceAdapter:
    """Explicitly labeled test-only adapter; NEVER enabled in deployed mode."""

    def predict_borrower(self, loan_id: str, features: dict[str, Any]) -> MLPredictionResponse:
        return MLPredictionResponse(
            loan_id=loan_id,
            risk_category=RiskCategory.LOW,
            risk_score=18.5,
            model_name="TEST_MOCK_BORROWER",
            model_version="test-only",
            top_factors=[
                TopFactor(
                    feature="test_mock_factor",
                    importance_or_contribution=0.5,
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
            risk_score=12.0,
            model_name="TEST_MOCK_LENDER",
            model_version="test-only",
            top_factors=[],
            explanation="TEST-ONLY MOCK OUTPUT. Do not use for real/deployed decisions.",
            disclaimer="TEST-ONLY MOCK - NOT A GENUINE MODEL",
            is_genuine=False,
        )
