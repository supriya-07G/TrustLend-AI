"""Authenticated multipart endpoint for P2 document analysis."""

import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from starlette.concurrency import run_in_threadpool

from backend.auth.dependencies import require_roles
from backend.core.schemas import (
    DocumentIntelligenceResponse,
    Role,
    UserContext,
)
from backend.document_ai.service import (
    GenAIServiceError,
    analyze_document,
    supported_document_types,
)
from backend.ocr.extractor import (
    MAX_DOCUMENT_BYTES,
    DocumentInputError,
    TextExtractionError,
)


router = APIRouter(prefix="/document-ai", tags=["document-ai"])


@router.post("/analyze", response_model=DocumentIntelligenceResponse)
async def analyze_uploaded_document(
    file: Annotated[UploadFile, File(...)],
    loan_id: Annotated[str, Form(min_length=1, max_length=64)],
    document_type: Annotated[str, Form()],
    expected_fields: Annotated[str, Form()] = "{}",
    document_id: Annotated[str | None, Form(max_length=64)] = None,
    user: UserContext = Depends(
        require_roles(Role.BORROWER, Role.LENDER, Role.AUDITOR)
    ),
) -> DocumentIntelligenceResponse:
    if document_type not in supported_document_types():
        allowed = ", ".join(supported_document_types())
        raise HTTPException(
            status_code=422,
            detail=f"Unsupported document_type. Choose one of: {allowed}.",
        )
    try:
        application_values: Any = json.loads(expected_fields)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail="expected_fields must be valid JSON.") from exc
    if not isinstance(application_values, dict):
        raise HTTPException(status_code=422, detail="expected_fields must be a JSON object.")

    content = await file.read(MAX_DOCUMENT_BYTES + 1)
    try:
        return await run_in_threadpool(
            analyze_document,
            content=content,
            filename=file.filename or "",
            content_type=file.content_type,
            loan_id=loan_id,
            document_type=document_type,
            expected_fields=application_values,
            document_id=document_id,
        )
    except DocumentInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except TextExtractionError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except GenAIServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
