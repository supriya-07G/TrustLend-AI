"""Integration adapters for P2 (Document AI) and P3 (Blockchain, IPFS, Identity).

Real adapters raise IntegrationUnavailableError when P2/P3 endpoints are not configured,
triggering TECHNICAL_HOLD / safe retry rather than fabricating tx hashes, CIDs, or scores.
Test-only adapters are explicitly labeled and injected only in tests.
"""

import hashlib
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any, Protocol

from backend.core.schemas import (
    ChainActionResult,
    DocumentIntelligenceResponse,
    DocumentReference,
    ValidationStatus,
)


class IntegrationUnavailableError(RuntimeError):
    """Raised when an external P2/P3 integration is unavailable (triggers technical hold)."""


class DocumentIntelligenceAdapter(Protocol):
    def analyze(
        self, loan_id: str, document_id: str, document_type: str, content_hash: str
    ) -> DocumentIntelligenceResponse: ...


class StorageAdapter(Protocol):
    def upload(
        self, loan_id: str, document_id: str, document_type: str, filename: str, content: bytes, uploaded_by: str
    ) -> DocumentReference: ...
    def verify_hash(self, cid: str, expected_hash: str) -> bool: ...


class BlockchainAdapter(Protocol):
    def fund_escrow(self, loan_id: str, amount: Decimal, idempotency_key: str) -> ChainActionResult: ...
    def disburse(self, loan_id: str, amount: Decimal, idempotency_key: str) -> ChainActionResult: ...
    def record_repayment(self, loan_id: str, amount: Decimal, idempotency_key: str) -> ChainActionResult: ...


class IdentityAdapter(Protocol):
    def verify_credential(self, user_id: str, proof_payload: dict[str, Any]) -> bool: ...


class UnconfiguredP2Adapter:
    def analyze(
        self, loan_id: str, document_id: str, document_type: str, content_hash: str
    ) -> DocumentIntelligenceResponse:
        raise IntegrationUnavailableError("P2 Document Intelligence service not yet connected")


class UnconfiguredP3StorageAdapter:
    def upload(
        self, loan_id: str, document_id: str, document_type: str, filename: str, content: bytes, uploaded_by: str
    ) -> DocumentReference:
        raise IntegrationUnavailableError("P3 IPFS storage adapter not yet connected")

    def verify_hash(self, cid: str, expected_hash: str) -> bool:
        raise IntegrationUnavailableError("P3 IPFS storage adapter not yet connected")


class UnconfiguredP3BlockchainAdapter:
    def fund_escrow(self, loan_id: str, amount: Decimal, idempotency_key: str) -> ChainActionResult:
        raise IntegrationUnavailableError("P3 Blockchain escrow adapter not yet connected")

    def disburse(self, loan_id: str, amount: Decimal, idempotency_key: str) -> ChainActionResult:
        raise IntegrationUnavailableError("P3 Blockchain disbursement adapter not yet connected")

    def record_repayment(self, loan_id: str, amount: Decimal, idempotency_key: str) -> ChainActionResult:
        raise IntegrationUnavailableError("P3 Blockchain repayment adapter not yet connected")


class UnconfiguredP3IdentityAdapter:
    def verify_credential(self, user_id: str, proof_payload: dict[str, Any]) -> bool:
        raise IntegrationUnavailableError("P3 Digital Identity proof adapter not yet connected")


# --- TEST-ONLY DI ADAPTERS (NEVER USED AS DEFAULT IN DEPLOYED MODE) ---


class TestOnlyP2Adapter:
    def analyze(
        self, loan_id: str, document_id: str, document_type: str, content_hash: str
    ) -> DocumentIntelligenceResponse:
        return DocumentIntelligenceResponse(
            document_id=document_id,
            loan_id=loan_id,
            document_type=document_type,
            extracted_fields={"declared_monthly_income": 5000.0},
            evidence=[],
            confidence=0.95,
            missing_fields=[],
            validation_status=ValidationStatus.VALID,
            discrepancies=[],
            summary="TEST-ONLY MOCK P2 SUMMARY",
        )


class TestOnlyP3StorageAdapter:
    def upload(
        self, loan_id: str, document_id: str, document_type: str, filename: str, content: bytes, uploaded_by: str
    ) -> DocumentReference:
        digest = hashlib.sha256(content).hexdigest()
        return DocumentReference(
            loan_id=loan_id,
            document_id=document_id,
            document_type=document_type,
            cid=f"bafytest{digest[:38]}",
            content_hash=digest,
            filename=filename,
            uploaded_by=uploaded_by,
            uploaded_at=datetime.now(timezone.utc),
        )

    def verify_hash(self, cid: str, expected_hash: str) -> bool:
        return cid.startswith("bafytest")


class TestOnlyP3BlockchainAdapter:
    def fund_escrow(self, loan_id: str, amount: Decimal, idempotency_key: str) -> ChainActionResult:
        return ChainActionResult(
            success=True,
            action="fund_escrow",
            loan_id=loan_id,
            transaction_hash=f"0xtest{uuid.uuid4().hex[:28]}",
            contract_address="0xTestContract",
            block_number=10,
            message="TEST-ONLY MOCK ESCROW FUNDED",
        )

    def disburse(self, loan_id: str, amount: Decimal, idempotency_key: str) -> ChainActionResult:
        return ChainActionResult(
            success=True,
            action="disburse",
            loan_id=loan_id,
            transaction_hash=f"0xtest{uuid.uuid4().hex[:28]}",
            contract_address="0xTestContract",
            block_number=11,
            message="TEST-ONLY MOCK DISBURSED",
        )

    def record_repayment(self, loan_id: str, amount: Decimal, idempotency_key: str) -> ChainActionResult:
        return ChainActionResult(
            success=True,
            action="repayment",
            loan_id=loan_id,
            transaction_hash=f"0xtest{uuid.uuid4().hex[:28]}",
            contract_address="0xTestContract",
            block_number=12,
            message="TEST-ONLY MOCK REPAYMENT",
        )
