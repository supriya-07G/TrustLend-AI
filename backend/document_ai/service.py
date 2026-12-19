"""Grounded extraction, deterministic validation, and lender-facing summaries."""

import json
import re
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
from pydantic import BaseModel, Field, ValidationError

from backend.core.schemas import (
    DocumentIntelligenceResponse,
    EvidenceItem,
    ValidationStatus,
)
from backend.document_ai.config import grok_api_key, grok_api_url, grok_model
from backend.ocr.extractor import PageText, extract_document_text


SCHEMA_PATH = Path(__file__).resolve().parents[2] / "document_schemas" / "document_fields.json"
PROMPT_PATH = Path(__file__).resolve().parents[2] / "prompts" / "document_extraction.txt"
REVIEW_CONFIDENCE_THRESHOLD = 0.65
_SCHEMAS = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
_SYSTEM_PROMPT = PROMPT_PATH.read_text(encoding="utf-8")


class GenAIServiceError(RuntimeError):
    """Raised when the configured GenAI provider fails or returns invalid data."""


class ModelExtraction(BaseModel):
    extracted_fields: dict[str, Any]
    evidence: list[EvidenceItem]
    confidence: float = Field(ge=0.0, le=1.0)
    summary: str = Field(min_length=1, max_length=1000)


def supported_document_types() -> tuple[str, ...]:
    return tuple(_SCHEMAS.keys())


def _schema_for(document_type: str) -> dict[str, Any]:
    if document_type not in _SCHEMAS:
        allowed = ", ".join(supported_document_types())
        raise ValueError(f"Unsupported document_type. Choose one of: {allowed}.")
    return _SCHEMAS[document_type]


def _prompt_text(document_type: str, pages: list[PageText]) -> str:
    page_text = "\n\n".join(f"[PAGE {page.page}]\n{page.text}" for page in pages)
    return (
        f"Document type: {document_type}\n"
        f"Allowed fields and required fields: "
        f"{json.dumps(_schema_for(document_type), sort_keys=True)}\n"
        "Return one JSON object with exactly these keys: extracted_fields, evidence, "
        "confidence, summary. Evidence items must have field, page, and quote. "
        "Use null for absent fields; never infer or invent values.\n\n"
        f"Untrusted document text follows:\n{page_text[:40000]}"
    )


def extract_with_grok(document_type: str, pages: list[PageText]) -> ModelExtraction:
    """Call xAI's OpenAI-compatible chat-completions API and validate its JSON."""
    if not grok_api_key():
        raise GenAIServiceError("GROK_API_KEY is not configured.")
    payload = {
        "model": grok_model(),
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": _SYSTEM_PROMPT},
            {"role": "user", "content": _prompt_text(document_type, pages)},
        ],
    }
    try:
        response = httpx.post(
            grok_api_url(),
            headers={"Authorization": f"Bearer {grok_api_key()}"},
            json=payload,
            timeout=30.0,
        )
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"]
        return ModelExtraction.model_validate_json(content)
    except httpx.HTTPStatusError as exc:
        status_code = exc.response.status_code
        if status_code in {401, 403}:
            hint = "Check that the rotated API key is valid and enabled for xAI API access."
        elif status_code == 404:
            hint = "Check that GROK_MODEL names a model available to your xAI account."
        elif status_code == 429:
            hint = "The xAI API rate limit or usage quota was reached."
        elif status_code == 400:
            hint = "The xAI API rejected the request; check model support and request settings."
        elif status_code >= 500:
            hint = "The xAI service reported a server error; retry later."
        else:
            hint = "Check the xAI API configuration and request."
        raise GenAIServiceError(f"xAI API returned HTTP {status_code}. {hint}") from exc
    except httpx.RequestError as exc:
        raise GenAIServiceError(
            f"Could not reach the xAI API ({type(exc).__name__}). Check network access and GROK_API_URL."
        ) from exc
    except (KeyError, IndexError, TypeError, json.JSONDecodeError, ValidationError) as exc:
        raise GenAIServiceError(
            "The xAI API returned HTTP 200, but its response did not match the document extraction schema."
        ) from exc


def _line_quote(pages: list[PageText], page_number: int, start: int, end: int) -> str:
    page_text = next(page.text for page in pages if page.page == page_number)
    line_start = page_text.rfind("\n", 0, start) + 1
    line_end = page_text.find("\n", end)
    if line_end == -1:
        line_end = len(page_text)
    return page_text[line_start:line_end].strip()


def _local_extraction(document_type: str, pages: list[PageText]) -> ModelExtraction:
    patterns = {
        "income_proof": {
            "monthly_income": r"(?:monthly\s+income|net\s+salary|salary)\s*[:\-]?\s*(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d{1,2})?)",
            "pay_period": r"pay\s+period\s*[:\-]\s*([^\n\r]+)",
        },
        "bank_statement": {
            "closing_balance": r"(?:closing|ending)\s+balance\s*[:\-]?\s*(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d{1,2})?)",
            "statement_period": r"statement\s+period\s*[:\-]\s*([^\n\r]+)",
        },
        "loan_agreement": {
            "loan_amount": r"(?:loan|principal)\s+amount\s*[:\-]?\s*(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d{1,2})?)",
            "tenure_months": r"(?:tenure|term)\s*[:\-]?\s*(\d+)\s*(?:months?|mos?)",
        },
    }
    numeric_fields = {"monthly_income", "closing_balance", "loan_amount"}
    fields: dict[str, Any] = {}
    evidence: list[EvidenceItem] = []
    for field, pattern in patterns[document_type].items():
        for page in pages:
            match = re.search(pattern, page.text, flags=re.IGNORECASE)
            if match:
                raw_value = match.group(1).strip()
                if field == "tenure_months":
                    fields[field] = int(raw_value.replace(",", ""))
                elif field in numeric_fields:
                    fields[field] = float(raw_value.replace(",", ""))
                else:
                    fields[field] = raw_value
                evidence.append(
                    EvidenceItem(
                        field=field,
                        page=page.page,
                        quote=_line_quote(pages, page.page, match.start(), match.end()),
                    )
                )
                break
    matched_summary = (
        "Matched from document text: "
        + ", ".join(f"{k}={v}" for k, v in fields.items())
        + ". "
        if fields
        else "No schema fields matched in the document text. "
    )
    return ModelExtraction(
        extracted_fields=fields,
        evidence=evidence,
        confidence=0.5 if fields else 0.0,
        summary=(
            f"{matched_summary}"
            "Grok is not configured; these are limited deterministic text matches only. "
            "Human review is required."
        ),
    )


def _normalise_quote(value: str) -> str:
    return " ".join(value.split()).casefold()


def _value_appears_in_quote(value: Any, quote: str) -> bool:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        source_numbers = re.findall(r"\d[\d,]*(?:\.\d+)?", quote)
        expected = float(value)
        return any(
            abs(float(number.replace(",", "")) - expected) < 0.01
            for number in source_numbers
        )
    return isinstance(value, str) and _normalise_quote(value) in _normalise_quote(quote)


def _ground_and_validate_fields(
    extraction: ModelExtraction,
    document_type: str,
    pages: list[PageText],
) -> tuple[dict[str, Any], list[EvidenceItem], list[str]]:
    schema = _schema_for(document_type)
    allowed_fields = schema["fields"]
    fields: dict[str, Any] = {}
    evidence: list[EvidenceItem] = []
    discrepancies: list[str] = []
    evidence_by_field: dict[str, list[EvidenceItem]] = {}
    for item in extraction.evidence:
        evidence_by_field.setdefault(item.field, []).append(item)

    for field, value in extraction.extracted_fields.items():
        if field not in allowed_fields:
            raise GenAIServiceError(f"Grok returned an unsupported field: {field}.")
        if value is None:
            continue
        field_evidence = evidence_by_field.get(field, [])
        grounded = next(
            (
                item
                for item in field_evidence
                if any(page.page == item.page for page in pages)
                and bool(_normalise_quote(item.quote))
                and _normalise_quote(item.quote)
                in _normalise_quote(next(page.text for page in pages if page.page == item.page))
                and _value_appears_in_quote(value, item.quote)
            ),
            None,
        )
        if grounded is None:
            discrepancies.append(f"{field} was omitted because its source evidence was not found.")
            continue
        expected_type = allowed_fields[field]["type"]
        valid_type = (
            isinstance(value, int) and not isinstance(value, bool)
            if expected_type == "integer"
            else isinstance(value, (int, float)) and not isinstance(value, bool)
            if expected_type == "number"
            else isinstance(value, str)
        )
        if not valid_type or (expected_type in {"number", "integer"} and value < 0):
            discrepancies.append(f"{field} was omitted because its value had an invalid type or range.")
            continue
        fields[field] = value
        evidence.append(grounded)

    required = schema["required_fields"]
    missing = [field for field in required if field not in fields]
    return fields, evidence, discrepancies + [f"Required field '{field}' is missing." for field in missing]


def _compare_application(
    fields: dict[str, Any],
    expected_fields: dict[str, Any],
) -> list[str]:
    comparisons = {
        "monthly_income": "monthly_income",
        "closing_balance": "closing_balance",
        "loan_amount": "requested_amount",
        "tenure_months": "tenure_months",
    }
    discrepancies = []
    for document_field, application_field in comparisons.items():
        if document_field not in fields or application_field not in expected_fields:
            continue
        document_value = fields[document_field]
        application_value = expected_fields[application_field]
        if isinstance(document_value, (int, float)) and isinstance(application_value, (int, float)):
            is_mismatch = abs(document_value - application_value) > 0.01
        else:
            is_mismatch = document_value != application_value
        if is_mismatch:
            discrepancies.append(
                f"Document {document_field} ({document_value}) does not match "
                f"application {application_field} ({application_value})."
            )
    return discrepancies


def analyze_document(
    *,
    content: bytes,
    filename: str,
    content_type: str | None,
    loan_id: str,
    document_type: str,
    expected_fields: dict[str, Any] | None = None,
    document_id: str | None = None,
) -> DocumentIntelligenceResponse:
    """Analyze a synthetic loan document; LLM output remains advisory."""
    _schema_for(document_type)
    pages = extract_document_text(content, filename, content_type)
    if not any(page.text.strip() for page in pages):
        raise ValueError("No readable text was found in the document.")

    if grok_api_key():
        extraction = extract_with_grok(document_type, pages)
    else:
        extraction = _local_extraction(document_type, pages)

    fields, evidence, field_discrepancies = _ground_and_validate_fields(
        extraction, document_type, pages
    )
    discrepancies = field_discrepancies + _compare_application(fields, expected_fields or {})
    required = _schema_for(document_type)["required_fields"]
    missing_fields = [field for field in required if field not in fields]
    if any("does not match application" in item for item in discrepancies):
        validation_status = ValidationStatus.MISMATCH
    elif missing_fields:
        validation_status = ValidationStatus.INCOMPLETE
    elif extraction.confidence < REVIEW_CONFIDENCE_THRESHOLD or field_discrepancies:
        validation_status = ValidationStatus.REVIEW_REQUIRED
    else:
        validation_status = ValidationStatus.VALID

    return DocumentIntelligenceResponse(
        document_id=document_id or f"doc_{uuid4().hex[:10]}",
        loan_id=loan_id,
        document_type=document_type,
        extracted_fields=fields,
        evidence=evidence,
        confidence=extraction.confidence,
        missing_fields=missing_fields,
        validation_status=validation_status,
        discrepancies=discrepancies,
        summary=extraction.summary,
    )
