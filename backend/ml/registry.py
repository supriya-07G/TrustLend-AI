"""Missing-model-safe dual ML model registry and checksum-verified loader."""

import hashlib
import json
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Optional
import joblib

from backend.core.config import settings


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
    checksum_sha256: Optional[str] = None
    input_schema: dict[str, Any] = field(default_factory=dict)
    metrics: dict[str, Any] = field(default_factory=dict)
    error_message: Optional[str] = None
    pipeline: Any = None


def compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class DualModelRegistry:
    """Loads borrower and lender models once at startup; never crashes if missing."""

    def __init__(self) -> None:
        self.entries: dict[str, LoadedModelEntry] = {}
        self._initialized = False

    def initialize(self) -> None:
        manifest = self._read_manifest()
        configs = {
            "borrower": Path(settings.borrower_model_path),
            "lender": Path(settings.lender_model_path),
        }
        for key, path in configs.items():
            self.entries[key] = self._load_single(key, path, manifest.get(key, {}))
        self._initialized = True

    def _read_manifest(self) -> dict[str, Any]:
        manifest_path = Path(settings.model_manifest_path)
        if not manifest_path.exists():
            return {}
        try:
            return json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _load_single(
        self, key: str, path: Path, manifest_meta: dict[str, Any]
    ) -> LoadedModelEntry:
        entry = LoadedModelEntry(
            model_key=key,
            artifact_path=path,
            model_name=manifest_meta.get("model_name"),
            model_version=manifest_meta.get("model_version"),
            input_schema=manifest_meta.get("input_schema", {}),
            metrics=manifest_meta.get("metrics", {}),
        )
        if not path.exists():
            entry.status = ModelAvailability.NOT_AVAILABLE
            entry.error_message = f"Model artifact not found at {path}"
            return entry

        actual_sha = compute_sha256(path)
        entry.checksum_sha256 = actual_sha
        expected_sha = manifest_meta.get("sha256")
        if expected_sha and actual_sha != expected_sha:
            entry.status = ModelAvailability.INVALID_CHECKSUM
            entry.error_message = "Artifact SHA-256 checksum mismatch against manifest"
            return entry

        try:
            entry.pipeline = joblib.load(path)
            entry.status = ModelAvailability.READY
        except Exception as exc:
            entry.status = ModelAvailability.LOAD_ERROR
            entry.error_message = f"Failed to load artifact: {exc}"
        return entry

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
                "artifact_path": str(e.artifact_path),
                "model_name": e.model_name,
                "model_version": e.model_version,
                "checksum_sha256": e.checksum_sha256,
                "error": e.error_message,
            }
            for key, e in self.entries.items()
        }


model_registry = DualModelRegistry()
