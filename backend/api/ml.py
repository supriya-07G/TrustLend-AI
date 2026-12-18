"""ML readiness, registry, metrics, and dual-sided inference endpoints."""

from pathlib import Path
from typing import Any
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse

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


_ARTIFACT_IMAGES = {"roc.png", "confusion.png", "precision_recall.png", "shap_summary.png"}
_MODELS_DIR = Path(__file__).resolve().parents[2] / "models"


@router.get("/artifacts/{model}/{name}")
def model_artifact_image(model: str, name: str) -> FileResponse:
    """Evaluation charts produced at training time (ROC, confusion matrix, PR curve, SHAP)."""
    if model not in ("borrower", "lender") or name not in _ARTIFACT_IMAGES:
        raise HTTPException(status_code=404, detail="Unknown model artifact")
    path = _MODELS_DIR / model / name
    if not path.exists():
        raise HTTPException(status_code=404, detail="Artifact not generated")
    return FileResponse(path, media_type="image/png")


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
