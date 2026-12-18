"""FastAPI application entrypoint with lifecycle, correlation IDs, readiness, and unified UI serving."""

from pathlib import Path
import uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from backend.api.admin import router as admin_router
from backend.api.auth import router as auth_router
from backend.api.limits import router as limits_router
from backend.api.transfers import router as transfers_router
from backend.api.loans import router as loans_router
from backend.api.ml import router as ml_router
from backend.core.config import settings
from backend.core.logging import configure_logging, correlation_id_ctx
from backend.db.database import Base, SessionLocal, engine, ensure_schema_upgrades
from backend.db.schema_sync import add_missing_columns
from backend.services.platform_settings import load_into_runtime
from backend.document_ai.router import router as document_ai_router
from backend.ml.registry import ModelAvailability, model_registry

FRONTEND_DIST = Path(__file__).resolve().parents[1] / "frontend" / "dist"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    configure_logging()
    Base.metadata.create_all(bind=engine)
    ensure_schema_upgrades()
    add_missing_columns(engine)
    with SessionLocal() as db:
        load_into_runtime(db)
    model_registry.initialize()
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.2.0",
    description="AI-Powered Blockchain-Based Smart Lending and Financial Trust Platform",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def correlation_id_middleware(request: Request, call_next):
    cid = request.headers.get("X-Correlation-ID", f"req_{uuid.uuid4().hex[:12]}")
    token = correlation_id_ctx.set(cid)
    try:
        response = await call_next(request)
        response.headers["X-Correlation-ID"] = cid
        return response
    finally:
        correlation_id_ctx.reset(token)


# Root routes (used by tests & direct API clients)
app.include_router(auth_router)
app.include_router(limits_router)
app.include_router(transfers_router)
app.include_router(loans_router)
app.include_router(ml_router)
app.include_router(admin_router)
app.include_router(document_ai_router)

# /api prefixed routes (used by unified single-origin frontend)
app.include_router(auth_router, prefix="/api")
app.include_router(limits_router, prefix="/api")
app.include_router(transfers_router, prefix="/api")
app.include_router(loans_router, prefix="/api")
app.include_router(ml_router, prefix="/api")
app.include_router(admin_router, prefix="/api")
app.include_router(document_ai_router, prefix="/api")


@app.get("/health", tags=["system"])
@app.get("/api/health", tags=["system"])
def health_check() -> dict[str, str]:
    return {"status": "ok", "env": settings.app_env}


@app.get("/ready", tags=["system"])
@app.get("/api/ready", tags=["system"])
def readiness_check() -> dict:
    db_ok = False
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    models_summary = model_registry.readiness_summary()
    all_models_ready = all(v["status"] == ModelAvailability.READY.value for v in models_summary.values())
    return {
        "ready": bool(db_ok and all_models_ready),
        "database": "READY" if db_ok else "UNAVAILABLE",
        "ml_status": "READY" if all_models_ready else "DEGRADED",
        "models": models_summary,
    }


if (FRONTEND_DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")


@app.get("/", include_in_schema=False)
def serve_frontend_index():
    index = FRONTEND_DIST / "index.html"
    if index.exists():
        return FileResponse(index)
    return {"message": "TrustLend AI API is running. Build frontend/dist to serve UI at /."}
