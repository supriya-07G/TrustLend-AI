"""Versioned, missing-model-safe dual ML model registry with SHA-256 and startup parity checks."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import math
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Optional
import joblib
import xgboost as xgb

from backend.core.config import settings
from backend.ml.schemas.v3 import BORROWER_V3_FEATURES, LENDER_V3_FEATURES


class ModelAvailability(str, Enum):
    READY = "READY"
    NOT_AVAILABLE = "NOT_AVAILABLE"
    INVALID_CHECKSUM = "INVALID_CHECKSUM"
    LOAD_ERROR = "LOAD_ERROR"


@dataclass
class LoadedModelEntry:
    model_key: str  # "borrower" | "lender"
    artifact_path: Path
    status: ModelAvailability = ModelAvailability.NOT_AVAILABLE
    model_name: Optional[str] = None
    model_version: Optional[str] = None
    dataset_name: Optional[str] = None
    dataset_type: Optional[str] = None
    feature_count: Optional[int] = None
    checksum_sha256: Optional[str] = None
    input_schema: dict[str, Any] = field(default_factory=dict)
    metrics: dict[str, Any] = field(default_factory=dict)
    reference_parity_verified: bool = False
    error_message: Optional[str] = None
    pipeline: Any = None
    predict_module: Any = None


def compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_predict_module(model_dir: Path, model_key: str) -> Any:
    predict_py = model_dir / "predict.py"
    if not predict_py.exists():
        return None
    spec = importlib.util.spec_from_file_location(f"trustlend_ml_{model_key}_predict", predict_py)
    if spec is None or spec.loader is None:
        return None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _default_path_for(key: str, version: str) -> Path:
    if version.upper() == "V2":
        v2_arc = Path(f"backend/ml/artifacts/v2/{key}/portable_model.json")
        if v2_arc.exists():
            return v2_arc
        return Path(f"models/{key}/portable_model.json")
    return Path(f"backend/ml/artifacts/v3/{key}/portable_bundle.json")


class DualModelRegistry:
    """Loads active V3 (or rollback V2) borrower and lender models once at startup."""

    def __init__(self) -> None:
        self.entries: dict[str, LoadedModelEntry] = {}
        self._initialized = False

    def initialize(self) -> None:
        manifest = self._read_manifest()
        v_map = {
            "borrower": getattr(settings, "borrower_model_version", "V3").upper(),
            "lender": getattr(settings, "lender_model_version", "V3").upper(),
        }
        default_v3 = {
            "borrower": "backend/ml/artifacts/v3/borrower/portable_bundle.json",
            "lender": "backend/ml/artifacts/v3/lender/portable_bundle.json",
        }
        raw_paths = {
            "borrower": settings.borrower_model_path,
            "lender": settings.lender_model_path,
        }
        for key in ("borrower", "lender"):
            ver = v_map[key]
            # If user/test swapped BORROWER_MODEL_VERSION=V2 without overriding path, route to V2 archive
            if ver == "V2" and raw_paths[key] == default_v3[key]:
                path = _default_path_for(key, "V2")
            else:
                path = Path(raw_paths[key])

            meta = self._resolve_manifest_meta(manifest, key, ver)
            self.entries[key] = self._load_single(key, path, ver, meta)
        self._initialized = True

    def _read_manifest(self) -> dict[str, Any]:
        manifest_path = Path(settings.model_manifest_path)
        if not manifest_path.exists():
            fallback = Path("models/manifest.json")
            if fallback.exists():
                manifest_path = fallback
            else:
                return {}
        try:
            return json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _resolve_manifest_meta(
        self, manifest: dict[str, Any], key: str, version: str
    ) -> dict[str, Any]:
        ver_key = version.lower()
        if ver_key in manifest and isinstance(manifest[ver_key], dict):
            return manifest[ver_key].get(key, {})
        # Flat manifest format (used by V2 models/manifest.json or test fixtures)
        if key in manifest and isinstance(manifest[key], dict):
            return manifest[key]
        return {}

    def _load_single(
        self,
        key: str,
        path: Path,
        configured_version: str,
        manifest_meta: dict[str, Any],
    ) -> LoadedModelEntry:
        entry = LoadedModelEntry(
            model_key=key,
            artifact_path=path,
            model_name=manifest_meta.get("model_name"),
            model_version=manifest_meta.get("model_version") or configured_version,
            dataset_name=manifest_meta.get("dataset"),
            dataset_type=manifest_meta.get("dataset_type"),
            feature_count=manifest_meta.get("feature_count"),
            input_schema=manifest_meta.get("input_schema", {}),
            metrics=manifest_meta.get("metrics", {}),
        )
        if not path.exists():
            entry.status = ModelAvailability.NOT_AVAILABLE
            entry.error_message = f"Model artifact not found: {path.name}"
            return entry

        actual_sha = compute_sha256(path)
        entry.checksum_sha256 = actual_sha
        expected_sha = manifest_meta.get("sha256")
        if expected_sha and actual_sha != expected_sha:
            entry.status = ModelAvailability.INVALID_CHECKSUM
            entry.error_message = "Artifact SHA-256 checksum mismatch against manifest"
            return entry

        # Verify companion artifact checksums if listed (e.g. model_bundle.pkl, xgboost.ubj, etc.)
        files_sha = manifest_meta.get("files_sha256", {})
        for fname, f_exp in files_sha.items():
            fp = path.parent / fname
            if not fp.exists() or compute_sha256(fp) != f_exp:
                entry.status = ModelAvailability.INVALID_CHECKSUM
                entry.error_message = f"Companion artifact checksum failure: {fname}"
                return entry

        try:
            if path.name == "portable_bundle.json":
                bundle = json.loads(path.read_text(encoding="utf-8"))
                expected_feats = BORROWER_V3_FEATURES if key == "borrower" else LENDER_V3_FEATURES
                if list(bundle.get("features", [])) != expected_feats:
                    raise ValueError(f"{key} V3 feature ordering mismatch against schema")

                champ = str(bundle["champion"])
                if champ == "XGBoost":
                    ubj_path = path.parent / bundle.get("native_xgboost_file", "xgboost.ubj")
                    exp_native = manifest_meta.get("native_sha256") or bundle.get("native_xgboost_sha256")
                    if not ubj_path.exists():
                        raise FileNotFoundError(f"Missing native XGBoost file: {ubj_path.name}")
                    if exp_native and compute_sha256(ubj_path) != exp_native:
                        entry.status = ModelAvailability.INVALID_CHECKSUM
                        entry.error_message = "Native XGBoost SHA-256 checksum mismatch"
                        return entry
                    booster = xgb.Booster()
                    booster.load_model(str(ubj_path))
                    bundle["_native_booster"] = booster

                entry.pipeline = bundle
                entry.model_name = champ
                entry.model_version = str(bundle.get("version", "V3"))
                entry.dataset_name = str(bundle.get("dataset", entry.dataset_name or ""))
                entry.dataset_type = str(bundle.get("dataset_type", entry.dataset_type or "synthetic_indian"))
                entry.feature_count = len(bundle["features"])
                if not entry.metrics:
                    entry.metrics = {
                        "champion": champ,
                        "calibrated": True,
                        "leaderboard": bundle.get("leaderboard", []),
                        "metrics_table": bundle.get("metrics_table", []),
                    }
                entry.input_schema = {"features": list(bundle["features"]), "missing": "null; median imputation"}
                entry.reference_parity_verified = self._verify_v3_parity(key, path.parent, bundle)
                entry.status = ModelAvailability.READY
                return entry

            # V2 / legacy JSON or joblib path
            mod = _load_predict_module(path.parent, key)
            entry.predict_module = mod
            if path.suffix == ".json" and mod is not None:
                entry.pipeline = mod.load_model(path)
                expected_native_sha = manifest_meta.get("native_sha256")
                native_file = path.parent / entry.pipeline.get("native_file", "native_model.ubj")
                if expected_native_sha and native_file.exists():
                    if compute_sha256(native_file) != expected_native_sha:
                        entry.status = ModelAvailability.INVALID_CHECKSUM
                        entry.error_message = "Native model SHA-256 checksum mismatch against manifest"
                        entry.pipeline = None
                        return entry
                entry.dataset_name = entry.dataset_name or ("Home Credit V2" if key == "borrower" else "FDIC V2")
                entry.dataset_type = entry.dataset_type or "historical"
                entry.feature_count = len(entry.pipeline.get("raw_fields", []))
            else:
                entry.pipeline = joblib.load(path)
            entry.status = ModelAvailability.READY
        except Exception as exc:
            entry.status = ModelAvailability.LOAD_ERROR
            entry.error_message = f"Failed to load artifact: {exc}"
        return entry

    def _verify_v3_parity(self, key: str, model_dir: Path, bundle: dict[str, Any]) -> bool:
        """Smoke-verify first reference sample prediction against sample_predictions.json on startup."""
        sample_file = model_dir / "sample_predictions.json"
        if not sample_file.exists():
            return False
        samples = json.loads(sample_file.read_text(encoding="utf-8"))
        if not samples:
            return False
        from backend.ml.adapters.v3 import BorrowerV3Adapter, LenderV3Adapter

        adapter = (
            BorrowerV3Adapter(bundle, None) if key == "borrower" else LenderV3Adapter(bundle, None)
        )
        sample = samples[0]
        res = adapter.predict("startup-parity-check", sample["input"])
        expected_prob = float(sample["output"]["risk_score"])
        if not math.isclose(float(res.risk_probability or res.risk_score), expected_prob, abs_tol=1e-7, rel_tol=1e-4):
            raise ValueError(
                f"Startup parity mismatch for {key} V3: got {res.risk_probability} vs expected {expected_prob}"
            )
        return True

    def get(self, key: str) -> LoadedModelEntry:
        if not self._initialized:
            self.initialize()
        return self.entries[key]

    def readiness_summary(self) -> dict[str, Any]:
        if not self._initialized:
            self.initialize()
        return {
            key: {
                "status": e.status.value,
                "artifact_name": e.artifact_path.name,
                "model_name": e.model_name,
                "model_version": e.model_version,
                "dataset": e.dataset_name,
                "dataset_type": e.dataset_type,
                "feature_count": e.feature_count,
                "checksum_sha256": e.checksum_sha256,
                "reference_parity_verified": e.reference_parity_verified,
                "error": e.error_message,
            }
            for key, e in self.entries.items()
        }


model_registry = DualModelRegistry()
