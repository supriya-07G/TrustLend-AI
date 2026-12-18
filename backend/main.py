"""FastAPI application entrypoint for TrustLend AI."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.loans import router as loans_router
from backend.core.config import settings
from backend.db.database import Base, engine
from backend.document_ai.router import router as document_ai_router

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="TrustLend AI API",
    version="0.1.0",
    description="AI-Powered Blockchain-Based Smart Lending and Financial Trust Platform",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(loans_router)
app.include_router(document_ai_router)


@app.get("/health", tags=["system"])
def health_check() -> dict[str, str]:
    return {"status": "ok", "env": settings.app_env}
