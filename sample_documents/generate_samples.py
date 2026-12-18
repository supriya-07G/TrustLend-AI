"""Generate synthetic PDF documents for local TrustLend AI demonstrations."""

from pathlib import Path

import pymupdf as fitz


OUTPUT_DIR = Path(__file__).resolve().parent
SAMPLES = {
    "income_proof.pdf": (
        "Synthetic Demo Payroll Record\n"
        "This document contains fictional values for software testing only.\n"
        "Monthly Income: INR 50,000\n"
        "Pay Period: Monthly\n"
    ),
    "bank_statement.pdf": (
        "Synthetic Demo Bank Statement\n"
        "This document contains fictional values for software testing only.\n"
        "Statement Period: 2026-10\n"
        "Closing Balance: INR 82,500\n"
    ),
    "loan_agreement.pdf": (
        "Synthetic Demo Loan Agreement\n"
        "This document contains fictional values for software testing only.\n"
        "Loan Amount: INR 120,000\n"
        "Tenure: 12 months\n"
    ),
}


def main() -> None:
    for filename, text in SAMPLES.items():
        document = fitz.open()
        page = document.new_page()
        page.insert_text((72, 72), text, fontsize=12)
        document.save(OUTPUT_DIR / filename)
        document.close()
        print(f"Generated {filename}")


if __name__ == "__main__":
    main()
