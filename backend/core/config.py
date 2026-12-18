"""Centralized application configuration and environment validation."""

import os
from dataclasses import dataclass, field


@dataclass
class Settings:
    app_name: str = "TrustLend AI API"
    app_env: str = os.getenv("APP_ENV", "development")
    api_port: int = int(os.getenv("PORT", os.getenv("API_PORT", "8000")))
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./trustlend_demo.db")
    cors_origins: list[str] = field(
        default_factory=lambda: [
            o.strip()
            for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
            if o.strip()
        ]
    )

    # Supabase Auth
    supabase_url: str = os.getenv("SUPABASE_URL", "")
    supabase_anon_key: str = os.getenv("SUPABASE_ANON_KEY", "")
    supabase_jwt_secret: str = os.getenv("SUPABASE_JWT_SECRET", "")
    supabase_jwt_audience: str = os.getenv("SUPABASE_JWT_AUDIENCE", "authenticated")
    allow_demo_auth: bool = os.getenv("ALLOW_DEMO_AUTH", "true").lower() == "true"

    # Dual ML Model Artifacts (missing-model-safe)
    borrower_model_path: str = os.getenv(
        "BORROWER_MODEL_PATH", "models/borrower/borrower_risk_model.pkl"
    )
    lender_model_path: str = os.getenv(
        "LENDER_MODEL_PATH", "models/lender/lender_risk_model.pkl"
    )
    model_manifest_path: str = os.getenv("MODEL_MANIFEST_PATH", "models/manifest.json")

    # Security & Operational Limits
    max_upload_bytes: int = int(os.getenv("MAX_UPLOAD_BYTES", str(10 * 1024 * 1024)))
    worker_poll_interval_sec: float = float(os.getenv("WORKER_POLL_INTERVAL_SEC", "2.0"))
    worker_lease_seconds: int = int(os.getenv("WORKER_LEASE_SECONDS", "60"))
    max_job_attempts: int = int(os.getenv("MAX_JOB_ATTEMPTS", "5"))


settings = Settings()
