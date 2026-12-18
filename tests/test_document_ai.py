"""Focused tests for P2 document intake and grounded intelligence."""

from io import BytesIO
import json

import pymupdf as fitz
from PIL import Image
from fastapi.testclient import TestClient
import pytest

from backend.document_ai import service
from backend.document_ai.service import ModelExtraction
from backend.main import app
from backend.ocr import extractor
from backend.ocr.extractor import PageText


client = TestClient(app)
LENDER_HEADERS = {"Authorization": "Bearer demo-lender-token"}


def make_pdf(text: str) -> bytes:
    document = fitz.open()
    page = document.new_page()
    page.insert_text((72, 72), text, fontsize=12)
    content = document.tobytes()
    document.close()
    return content


def post_analysis(
    content: bytes,
    *,
    filename: str = "synthetic.pdf",
    document_type: str = "income_proof",
    expected_fields: str = "{}",
):
    return client.post(
        "/document-ai/analyze",
        headers=LENDER_HEADERS,
        files={"file": (filename, BytesIO(content), "application/pdf")},
        data={
            "loan_id": "loan_test_001",
            "document_type": document_type,
            "expected_fields": expected_fields,
        },
    )


def test_document_analysis_requires_authentication():
    response = client.post(
        "/document-ai/analyze",
        files={"file": ("sample.pdf", make_pdf("Monthly Income: INR 50,000"), "application/pdf")},
        data={"loan_id": "loan_test_001", "document_type": "income_proof"},
    )

    assert response.status_code == 401


def test_local_fallback_is_transparent_and_detects_mismatch(monkeypatch):
    monkeypatch.delenv("GROK_API_KEY", raising=False)
    response = post_analysis(
        make_pdf("Monthly Income: INR 50,000\nPay Period: Monthly"),
        expected_fields='{"monthly_income":45000}',
    )

    assert response.status_code == 200
    result = response.json()
    assert result["extracted_fields"]["monthly_income"] == 50000.0
    assert result["evidence"][0]["page"] == 1
    assert "Monthly Income: INR 50,000" in result["evidence"][0]["quote"]
    assert result["validation_status"] == "MISMATCH"
    assert result["confidence"] < 0.65
    assert "Grok is not configured" in result["summary"]


def test_missing_required_field_is_not_fabricated(monkeypatch):
    monkeypatch.delenv("GROK_API_KEY", raising=False)
    response = post_analysis(make_pdf("Synthetic payroll record. No income amount shown."))

    assert response.status_code == 200
    result = response.json()
    assert result["extracted_fields"] == {}
    assert result["missing_fields"] == ["monthly_income"]
    assert result["validation_status"] == "INCOMPLETE"


@pytest.mark.parametrize(
    ("document_type", "text", "expected_fields", "expected_extraction"),
    [
        (
            "bank_statement",
            "Closing Balance: INR 82,500",
            '{"closing_balance":82500}',
            {"closing_balance": 82500.0},
        ),
        (
            "loan_agreement",
            "Loan Amount: INR 120,000\nTenure: 12 months",
            '{"requested_amount":120000,"tenure_months":12}',
            {"loan_amount": 120000.0, "tenure_months": 12},
        ),
    ],
)
def test_local_fallback_supports_other_document_types(
    monkeypatch, document_type, text, expected_fields, expected_extraction
):
    monkeypatch.delenv("GROK_API_KEY", raising=False)
    response = post_analysis(
        make_pdf(text),
        document_type=document_type,
        expected_fields=expected_fields,
    )

    assert response.status_code == 200
    result = response.json()
    assert result["extracted_fields"] == expected_extraction
    assert result["missing_fields"] == []
    assert result["validation_status"] == "REVIEW_REQUIRED"


def test_grok_http_client_sends_configured_model_and_parses_json(
    monkeypatch, httpx_mock
):
    monkeypatch.setenv("GROK_API_KEY", "test-key")
    monkeypatch.setenv("GROK_MODEL", "test-model")
    httpx_mock.add_response(
        url="https://api.x.ai/v1/chat/completions",
        json={
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "extracted_fields": {"monthly_income": 50000},
                                "evidence": [
                                    {
                                        "field": "monthly_income",
                                        "page": 1,
                                        "quote": "Monthly Income: INR 50,000",
                                    }
                                ],
                                "confidence": 0.9,
                                "summary": "The page states a monthly income.",
                            }
                        )
                    }
                }
            ]
        },
    )

    result = service.extract_with_grok(
        "income_proof", [PageText(page=1, text="Monthly Income: INR 50,000")]
    )
    request = httpx_mock.get_requests()[0]

    assert result.extracted_fields == {"monthly_income": 50000}
    assert request.headers["Authorization"] == "Bearer test-key"
    assert json.loads(request.read())["model"] == "test-model"


@pytest.mark.parametrize(
    ("status_code", "message_part"),
    [
        (401, "Check that the rotated API key is valid"),
        (403, "enabled for xAI API access"),
        (404, "GROK_MODEL"),
        (429, "usage quota"),
    ],
)
def test_grok_http_errors_include_safe_diagnostics(
    monkeypatch, httpx_mock, status_code, message_part
):
    monkeypatch.setenv("GROK_API_KEY", "never-echo-this-test-key")
    httpx_mock.add_response(
        url="https://api.x.ai/v1/chat/completions",
        status_code=status_code,
        json={"error": {"message": "provider details are intentionally not exposed"}},
    )

    with pytest.raises(service.GenAIServiceError) as error:
        service.extract_with_grok(
            "income_proof", [PageText(page=1, text="Monthly Income: INR 50,000")]
        )

    assert f"HTTP {status_code}" in str(error.value)
    assert message_part in str(error.value)
    assert "never-echo-this-test-key" not in str(error.value)
    assert "provider details" not in str(error.value)


def test_grok_success_with_invalid_shape_is_distinguished(
    monkeypatch, httpx_mock
):
    monkeypatch.setenv("GROK_API_KEY", "test-key")
    httpx_mock.add_response(
        url="https://api.x.ai/v1/chat/completions",
        json={"unexpected": "shape"},
    )

    with pytest.raises(service.GenAIServiceError, match="HTTP 200"):
        service.extract_with_grok(
            "income_proof", [PageText(page=1, text="Monthly Income: INR 50,000")]
        )


def test_document_endpoint_returns_safe_grok_diagnostic(monkeypatch, httpx_mock):
    monkeypatch.setenv("GROK_API_KEY", "never-echo-this-test-key")
    httpx_mock.add_response(
        url="https://api.x.ai/v1/chat/completions",
        status_code=401,
        json={"error": {"message": "unauthorized"}},
    )
    response = post_analysis(make_pdf("Monthly Income: INR 50,000"))

    assert response.status_code == 502
    assert "HTTP 401" in response.json()["detail"]
    assert "rotated API key" in response.json()["detail"]
    assert "never-echo-this-test-key" not in response.text


def test_grok_fields_require_source_evidence(monkeypatch):
    monkeypatch.setenv("GROK_API_KEY", "test-key")
    monkeypatch.setattr(
        service,
        "extract_with_grok",
        lambda document_type, pages: ModelExtraction(
            extracted_fields={"monthly_income": 50000},
            evidence=[
                {"field": "monthly_income", "page": 1, "quote": "Income is INR 50,000"}
            ],
            confidence=0.93,
            summary="The document states a monthly income of INR 50,000.",
        ),
    )
    response = post_analysis(make_pdf("Monthly Income: INR 50,000"))

    assert response.status_code == 200
    result = response.json()
    assert result["extracted_fields"] == {}
    assert result["missing_fields"] == ["monthly_income"]
    assert result["validation_status"] == "INCOMPLETE"
    assert "source evidence was not found" in result["discrepancies"][0]


def test_grounded_grok_extraction_can_validate(monkeypatch):
    monkeypatch.setenv("GROK_API_KEY", "test-key")
    monkeypatch.setattr(
        service,
        "extract_with_grok",
        lambda document_type, pages: ModelExtraction(
            extracted_fields={"monthly_income": 50000},
            evidence=[
                {"field": "monthly_income", "page": 1, "quote": "Monthly Income: INR 50,000"}
            ],
            confidence=0.93,
            summary="The document states a monthly income of INR 50,000.",
        ),
    )
    response = post_analysis(
        make_pdf("Monthly Income: INR 50,000"),
        expected_fields='{"monthly_income":50000}',
    )

    assert response.status_code == 200
    assert response.json()["validation_status"] == "VALID"


def test_grok_cannot_change_a_value_without_matching_source_evidence(monkeypatch):
    monkeypatch.setenv("GROK_API_KEY", "test-key")
    monkeypatch.setattr(
        service,
        "extract_with_grok",
        lambda document_type, pages: ModelExtraction(
            extracted_fields={"monthly_income": 70000},
            evidence=[
                {"field": "monthly_income", "page": 1, "quote": "Monthly Income: INR 50,000"}
            ],
            confidence=0.93,
            summary="The document states a monthly income.",
        ),
    )
    response = post_analysis(make_pdf("Monthly Income: INR 50,000"))

    assert response.status_code == 200
    result = response.json()
    assert result["extracted_fields"] == {}
    assert result["validation_status"] == "INCOMPLETE"


def test_scanned_pdf_uses_ocr_with_page_number(monkeypatch):
    image = Image.new("RGB", (200, 100), "white")
    image_bytes = BytesIO()
    image.save(image_bytes, format="PNG")

    document = fitz.open()
    page = document.new_page()
    page.insert_image(page.rect, stream=image_bytes.getvalue())
    scanned_pdf = document.tobytes()
    document.close()

    monkeypatch.setattr(extractor, "_ocr_image", lambda source: "Monthly Income: INR 50,000")
    pages = extractor.extract_document_text(scanned_pdf, "scan.pdf", "application/pdf")

    assert pages[0].page == 1
    assert pages[0].text == "Monthly Income: INR 50,000"


def test_unsupported_document_type_and_file_are_rejected(monkeypatch):
    monkeypatch.delenv("GROK_API_KEY", raising=False)
    response = post_analysis(
        make_pdf("Monthly Income: INR 50,000"),
        filename="synthetic.txt",
    )
    assert response.status_code == 422

    response = post_analysis(
        make_pdf("Monthly Income: INR 50,000"),
        document_type="passport",
    )
    assert response.status_code == 422
