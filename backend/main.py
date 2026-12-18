"""FastAPI application entrypoint with lifecycle, correlation IDs, and readiness checks."""

import uuid
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from backend.api.admin import router as admin_router
from backend.api.loans import router as loans_router
from backend.api.ml import router as ml_router
from backend.core.config import settings
from backend.core.logging import configure_logging, correlation_id_ctx
from backend.db.database import Base, SessionLocal, engine
from backend.document_ai.router import router as document_ai_router
from backend.ml.registry import model_registry


@asynccontextmanager
async def lifespan(_app: FastAPI):
    configure_logging()
    Base.metadata.create_all(bind=engine)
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


app.include_router(loans_router)
app.include_router(ml_router)
app.include_router(admin_router)
app.include_router(document_ai_router)


@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    return {"status": "ok", "env": settings.app_env}


@app.get("/ready", tags=["system"])
def readiness_check() -> dict:
    db_ok = False
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    return {
        "database": "READY" if db_ok else "UNAVAILABLE",
        "models": model_registry.readiness_summary(),
    }
