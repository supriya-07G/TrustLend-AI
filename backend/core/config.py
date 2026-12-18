"""Application configuration loaded from environment variables."""

import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    app_env: str = os.getenv("APP_ENV", "development")
    api_port: int = int(os.getenv("API_PORT", "8000"))
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./trustlend_demo.db")
    cors_origins: list[str] = field(
        default_factory=lambda: [
            o.strip()
            for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
            if o.strip()
        ]
    )
    model_path: str = os.getenv("MODEL_PATH", "models/model.joblib")
    features_path: str = os.getenv("FEATURES_PATH", "models/features.json")
    supabase_jwt_secret: str = os.getenv("SUPABASE_JWT_SECRET", "")


settings = Settings()
