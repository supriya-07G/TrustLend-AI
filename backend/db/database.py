"""SQLAlchemy database engine and session management."""

from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from backend.core.config import settings


def normalize_sqlalchemy_url(url: str) -> str:
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url.removeprefix("postgres://")
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url.removeprefix("postgresql://")
    return url


db_url = normalize_sqlalchemy_url(settings.database_url)
connect_args = {"check_same_thread": False} if db_url.startswith("sqlite") else {}
engine = create_engine(db_url, connect_args=connect_args, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_schema_upgrades() -> None:
    """Apply idempotent additive columns for local SQLite databases without losing historical rows."""
    if not db_url.startswith("sqlite"):
        return
    expected_cols = {
        "assessment_id": "VARCHAR(64)",
        "subject_id": "VARCHAR(64)",
        "training_dataset": "VARCHAR(64)",
        "training_data_type": "VARCHAR(32)",
        "prediction_target": "VARCHAR(128)",
        "prediction_horizon": "VARCHAR(32)",
        "review_threshold": "FLOAT",
        "review_flag": "BOOLEAN NOT NULL DEFAULT 0",
        "human_review_required": "BOOLEAN NOT NULL DEFAULT 1",
        "calibrated": "BOOLEAN NOT NULL DEFAULT 1",
        "explanation_method": "VARCHAR(64)",
        "artifact_checksum": "VARCHAR(128)",
        "disclaimer": "TEXT",
        "input_snapshot": "JSON DEFAULT '{}'",
        "output_snapshot": "JSON DEFAULT '{}'",
    }
    from sqlalchemy import text

    with engine.begin() as conn:
        tables = {r[0] for r in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).fetchall()}
        if "risk_assessments" not in tables:
            return
        existing = {r[1] for r in conn.execute(text("PRAGMA table_info(risk_assessments)")).fetchall()}
        for col, ddl in expected_cols.items():
            if col not in existing:
                conn.execute(text(f"ALTER TABLE risk_assessments ADD COLUMN {col} {ddl}"))
