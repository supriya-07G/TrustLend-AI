"""ML readiness, registry, metrics, and dual-sided inference endpoints."""

from typing import Any
from fastapi import APIRouter, Depends, HTTPException, status

from backend.auth.dependencies import require_roles
from backend.core.schemas import LenderRiskPredictionResponse, MLPredictionResponse, Role, UserContext
from backend.ml.predictor import (
    ModelUnavailableError,
    ProductionModelInferenceAdapter,
    RiskInferenceAdapter,
)
from backend.ml.registry import ModelAvailability, model_registry

router = APIRouter(prefix="/ml", tags=["ml"])


def get_inference_adapter() -> RiskInferenceAdapter:
    return ProductionModelInferenceAdapter(model_registry)


@router.get("/health")
def ml_health() -> dict[str, Any]:
    summary = model_registry.readiness_summary()
    all_ready = all(v["status"] == ModelAvailability.READY.value for v in summary.values())
    return {
        "overall_status": "READY" if all_ready else "PARTIAL_OR_NOT_AVAILABLE",
        "models": summary,
    }


@router.get("/models")
def list_models(
    user: UserContext = Depends(require_roles(Role.LENDER, Role.AUDITOR, Role.ADMIN)),
) -> dict[str, Any]:
    return model_registry.readiness_summary()


@router.get("/borrower/metrics")
def borrower_metrics(
    user: UserContext = Depends(require_roles(Role.LENDER, Role.AUDITOR, Role.ADMIN)),
) -> dict[str, Any]:
    entry = model_registry.get("borrower")
    if entry.status != ModelAvailability.READY:
        return {
            "status": entry.status.value,
            "metrics": None,
            "message": "Borrower model artifact not yet available; no fabricated metrics.",
        }
    return {"status": entry.status.value, "model_version": entry.model_version, "metrics": entry.metrics}


@router.get("/lender/metrics")
def lender_metrics(
    user: UserContext = Depends(require_roles(Role.LENDER, Role.AUDITOR, Role.ADMIN)),
) -> dict[str, Any]:
    entry = model_registry.get("lender")
    if entry.status != ModelAvailability.READY:
        return {
            "status": entry.status.value,
            "metrics": None,
            "message": "Lender model artifact not yet available; no fabricated metrics.",
        }
    return {"status": entry.status.value, "model_version": entry.model_version, "metrics": entry.metrics}


@router.post("/borrower/predict", response_model=MLPredictionResponse)
def predict_borrower_endpoint(
    loan_id: str,
    features: dict[str, Any],
    user: UserContext = Depends(require_roles(Role.LENDER, Role.ADMIN)),
    adapter: RiskInferenceAdapter = Depends(get_inference_adapter),
) -> MLPredictionResponse:
    try:
        return adapter.predict_borrower(loan_id=loan_id, features=features)
    except ModelUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.post("/lender/predict", response_model=LenderRiskPredictionResponse)
def predict_lender_endpoint(
    institution_id: str,
    features: dict[str, Any],
    user: UserContext = Depends(require_roles(Role.AUDITOR, Role.ADMIN)),
    adapter: RiskInferenceAdapter = Depends(get_inference_adapter),
) -> LenderRiskPredictionResponse:
    try:
        return adapter.predict_lender(institution_id=institution_id, features=features)
    except ModelUnavailableError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
