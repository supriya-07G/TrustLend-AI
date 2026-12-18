"""ML readiness, registry, metrics, evaluation charts, and dual-sided V3/V2 inference endpoints."""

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
    return {
        "status": entry.status.value,
        "model_name": entry.model_name,
        "model_version": entry.model_version,
        "dataset": entry.dataset_name,
        "dataset_type": entry.dataset_type,
        "feature_count": entry.feature_count,
        "checksum_sha256": entry.checksum_sha256,
        "metrics": entry.metrics,
    }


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
    return {
        "status": entry.status.value,
        "model_name": entry.model_name,
        "model_version": entry.model_version,
        "dataset": entry.dataset_name,
        "dataset_type": entry.dataset_type,
        "feature_count": entry.feature_count,
        "checksum_sha256": entry.checksum_sha256,
        "metrics": entry.metrics,
    }


_ARTIFACT_IMAGES: dict[str, list[str]] = {
    "roc.png": ["ROC.png", "roc.png"],
    "precision_recall.png": ["Precision\u2013recall.png", "Precision-recall.png", "precision_recall.png"],
    "calibration.png": ["Calibration.png", "calibration.png"],
    "confusion.png": ["confusion.png"],
    "shap_summary.png": ["shap_summary.png"],
}
_ROOT = Path(__file__).resolve().parents[2]


def _resolve_image_path(model: str, name: str, version: str | None = None) -> Path | None:
    if model not in ("borrower", "lender") or name not in _ARTIFACT_IMAGES:
        return None
    entry = model_registry.get(model)
    ver = (version or entry.model_version or "V3").lower()
    search_dirs = [
        _ROOT / "backend" / "ml" / "artifacts" / ("v2" if ver in ("v2", "2.0") else "v3") / model,
        _ROOT / "models" / model,
    ]
    for base in search_dirs:
        for candidate in _ARTIFACT_IMAGES[name]:
            p = base / candidate
            if p.exists():
                return p
    return None


@router.get("/artifacts/{model}/{name}")
def model_artifact_image(model: str, name: str) -> FileResponse:
    """Evaluation charts produced at training time for the active version."""
    path = _resolve_image_path(model, name)
    if path is None:
        raise HTTPException(status_code=404, detail="Artifact not found")
    return FileResponse(path, media_type="image/png")


@router.get("/artifacts/{version}/{model}/{name}")
def versioned_model_artifact_image(version: str, model: str, name: str) -> FileResponse:
    path = _resolve_image_path(model, name, version=version)
    if path is None:
        raise HTTPException(status_code=404, detail="Artifact not found")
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
