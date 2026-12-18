"""Verify local Grok configuration with a synthetic sample document."""

import json
import argparse
import sys
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
load_dotenv(ROOT / ".env", override=True)

from backend.document_ai.service import GenAIServiceError, analyze_document


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Check Grok using the included synthetic income-proof PDF."
    )
    parser.parse_args()

    sample_path = ROOT / "sample_documents" / "income_proof.pdf"
    if not sample_path.is_file():
        print(
            "Synthetic sample is missing. Run: python sample_documents\\generate_samples.py",
            file=sys.stderr,
        )
        return 1

    try:
        result = analyze_document(
            content=sample_path.read_bytes(),
            filename=sample_path.name,
            content_type="application/pdf",
            loan_id="loan_grok_smoke_test",
            document_type="income_proof",
            expected_fields={"monthly_income": 50000},
        )
    except GenAIServiceError as exc:
        print(f"Grok check failed: {exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as exc:
        print(f"Document check failed: {exc}", file=sys.stderr)
        return 1

    print("Live Grok document analysis succeeded.")
    print(json.dumps(result.model_dump(mode="json"), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
