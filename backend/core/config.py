"""Centralized application configuration and environment validation."""

import os
from dataclasses import dataclass, field
from pathlib import Path


def _load_dotenv(path: Path = Path(".env")) -> None:
    """Load key=value pairs from .env if present, without overwriting existing env vars."""
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = val


_load_dotenv()


@dataclass
class Settings:
    app_name: str = "TrustLend AI API"
    app_env: str = os.getenv("APP_ENV", "development")
    api_port: int = int(os.getenv("PORT", os.getenv("API_PORT", "8000")))
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./trustlend_demo.db")
    cors_origins: list[str] = field(
        default_factory=lambda: [
            o.strip()
            for o in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
            if o.strip()
        ]
    )

    # Supabase Auth
    supabase_url: str = os.getenv("SUPABASE_URL", "")
    supabase_anon_key: str = os.getenv("SUPABASE_ANON_KEY", "")
    supabase_jwt_secret: str = os.getenv("SUPABASE_JWT_SECRET", "")
    supabase_jwks_json: str = os.getenv("SUPABASE_JWKS_JSON", "")
    supabase_jwt_audience: str = os.getenv("SUPABASE_JWT_AUDIENCE", "authenticated")
    supabase_jwt_issuer: str = os.getenv("SUPABASE_JWT_ISSUER", "")
    allow_demo_auth: bool = os.getenv("ALLOW_DEMO_AUTH", "true").lower() == "true"
    # Static demo tokens + /demo/session skip password, 2FA and step-up. Turn off for a locked-down demo.
    allow_demo_tokens: bool = os.getenv("ALLOW_DEMO_TOKENS", "true").lower() == "true"

    # Dual ML Model Artifacts (missing-model-safe, versioned V3 active / V2 rollback)
    borrower_model_version: str = os.getenv("BORROWER_MODEL_VERSION", "V3").upper()
    lender_model_version: str = os.getenv("LENDER_MODEL_VERSION", "V3").upper()
    borrower_model_path: str = os.getenv(
        "BORROWER_MODEL_PATH",
        "backend/ml/artifacts/v3/borrower/portable_bundle.json"
        if os.getenv("BORROWER_MODEL_VERSION", "V3").upper() == "V3"
        else "models/borrower/portable_model.json",
    )
    lender_model_path: str = os.getenv(
        "LENDER_MODEL_PATH",
        "backend/ml/artifacts/v3/lender/portable_bundle.json"
        if os.getenv("LENDER_MODEL_VERSION", "V3").upper() == "V3"
        else "models/lender/portable_model.json",
    )
    model_manifest_path: str = os.getenv(
        "MODEL_MANIFEST_PATH", "backend/ml/artifacts/manifest.json"
    )

    # P3 Blockchain & IPFS Integrations
    chain_enabled: bool = os.getenv("CHAIN_ENABLED", "false").lower() == "true"
    chain_rpc_url: str = os.getenv("CHAIN_RPC_URL", "http://127.0.0.1:8545")
    ipfs_enabled: bool = os.getenv("IPFS_ENABLED", "true").lower() == "true"

    # Security & Operational Limits
    max_upload_bytes: int = int(os.getenv("MAX_UPLOAD_BYTES", str(10 * 1024 * 1024)))
    worker_poll_interval_sec: float = float(os.getenv("WORKER_POLL_INTERVAL_SEC", "2.0"))
    worker_lease_seconds: int = int(os.getenv("WORKER_LEASE_SECONDS", "60"))
    max_job_attempts: int = int(os.getenv("MAX_JOB_ATTEMPTS", "5"))


settings = Settings()
