# P2 Document Intelligence

This module accepts synthetic PDF, PNG, and JPEG loan documents, extracts page-aware
text, and returns the shared `DocumentIntelligenceResponse` shape. It supports
`income_proof`, `bank_statement`, and `loan_agreement`.

## Run

From the repository root, install `requirements.txt` and start the API:

```powershell
python -m pip install -r requirements.txt
python sample_documents\generate_samples.py
winget install --id UB-Mannheim.TesseractOCR --exact
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Edit the ignored local `.env` file and set `GROK_API_KEY` to a newly rotated xAI
key. Keep the key out of `.env.example`, source control, and chat. The template
defaults `GROK_MODEL` to `grok-3-mini`; change it if that model is not enabled for
your xAI account. Open a new terminal after installing Tesseract so its PATH update
takes effect, then start the API:

```powershell
python -m uvicorn backend.main:app --reload --port 8000 --env-file .env
```

To check the local key/model against xAI using only the synthetic income sample,
run this in a second terminal:

```powershell
python scripts\check_grok.py
```

Success prints the validated extraction JSON. Failure prints a safe status hint
without exposing the key. This test sends only the included synthetic document text
to xAI.

Tesseract OCR must also be installed and available on `PATH` for scanned PDFs and
images. Text-based PDFs do not need OCR. Without `GROK_API_KEY`, the service uses a
small deterministic text-pattern fallback; its response says that Grok is not
configured, caps confidence below the review threshold, and cannot be treated as
GenAI completion.

## Request

The endpoint is authenticated and accepts multipart form data. `expected_fields`
must be a JSON object containing only relevant application values, such as
`{"monthly_income": 50000}`:

```powershell
curl.exe -X POST "http://127.0.0.1:8000/document-ai/analyze" `
  -H "Authorization: Bearer demo-lender-token" `
  -F "file=@sample_documents\income_proof.pdf;type=application/pdf" `
  -F "loan_id=loan_demo_001" `
  -F "document_type=income_proof" `
  -F 'expected_fields={"monthly_income":50000}'
```

Responses include allowlisted extracted fields, page/quote evidence, confidence,
missing fields, deterministic mismatch results, and an advisory summary. Unsupported
file types, oversized files, malformed JSON, extraction failures, and provider
failures return explicit HTTP errors. Grok failures include a safe, status-specific
hint (for example, `401` suggests checking the API key and `404` suggests checking
the configured model); credentials and raw provider error bodies are never returned.
The service never approves/rejects a loan or authorizes a contract action.

## Integration boundary

The loan upload route passes the received bytes, document type, and loan application
values to P2's `backend.document_ai.service.analyze_document`, then stores its
analysis response with the document metadata. `POST /loans/{loan_id}/documents/analyze`
returns that persisted response for the lender UI. The analysis is advisory and does
not approve/reject the loan or authorize disbursement.

Document content retrieval from P3's IPFS adapter remains a separate integration
step: the current P1 upload route still uses its existing mock CID. Replace that
storage placeholder when P3's adapter is integrated; do not describe the mock CID as
decentralized storage.

## Synthetic test evidence

`tests/test_document_ai.py` generates small in-memory PDFs containing synthetic
figures and exercises grounded extraction, missing-field handling, deterministic
mismatch detection, auth, and invalid input. No external financial dataset or real
personal document is required.
