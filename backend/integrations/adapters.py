"""Integration adapters for P2 (Document AI) and P3 (Hardhat Blockchain, Helia IPFS, Identity).

Real adapters delegate to P3's backend/storage/ipfs.py and backend/chain/adapter.py
without rewriting P3 internals, and raise IntegrationUnavailableError on connectivity failure.
"""

import hashlib
import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Optional, Protocol
from web3 import Web3

from backend.core.config import settings
from backend.core.schemas import (
    ChainActionResult,
    DocumentIntelligenceResponse,
    DocumentReference,
    ValidationStatus,
)
from backend.storage import ipfs as p3_ipfs


class IntegrationUnavailableError(RuntimeError):
    """Raised when an external P2/P3 integration is unavailable (triggers technical hold)."""


class DocumentIntelligenceAdapter(Protocol):
    def analyze(
        self, loan_id: str, document_id: str, document_type: str, content_hash: str
    ) -> DocumentIntelligenceResponse: ...
    def analyze_bytes(
        self,
        *,
        content: bytes,
        filename: str,
        content_type: Optional[str],
        loan_id: str,
        document_id: str,
        document_type: str,
        expected_fields: dict[str, Any],
    ) -> DocumentIntelligenceResponse: ...


class StorageAdapter(Protocol):
    def upload(
        self, loan_id: str, document_id: str, document_type: str, filename: str, content: bytes, uploaded_by: str
    ) -> DocumentReference: ...
    def retrieve_bytes(self, cid: str, content_hash: str) -> bytes: ...
    def verify_hash(self, cid: str, expected_hash: str) -> bool: ...


class BlockchainAdapter(Protocol):
    def fund_escrow(self, loan_id: str, amount: Decimal, idempotency_key: str) -> ChainActionResult: ...
    def disburse(self, loan_id: str, amount: Decimal, idempotency_key: str) -> ChainActionResult: ...
    def record_repayment(self, loan_id: str, amount: Decimal, idempotency_key: str) -> ChainActionResult: ...
    def record_stage(
        self, loan_id: str, action: str, amount: Decimal, proof_payload: dict[str, Any]
    ) -> ChainActionResult: ...
    def reconcile_transaction(self, tx_hash: str) -> dict[str, Any]: ...


class UnconfiguredP2Adapter:
    def analyze(
        self, loan_id: str, document_id: str, document_type: str, content_hash: str
    ) -> DocumentIntelligenceResponse:
        raise IntegrationUnavailableError("P2 Document Intelligence service not yet connected")

    def analyze_bytes(
        self,
        *,
        content: bytes,
        filename: str,
        content_type: Optional[str],
        loan_id: str,
        document_id: str,
        document_type: str,
        expected_fields: dict[str, Any],
    ) -> DocumentIntelligenceResponse:
        raise IntegrationUnavailableError("P2 Document Intelligence service not yet connected")


class RealP2DocumentIntelligenceAdapter:
    """Real P2 GenAI/OCR adapter delegating to backend/document_ai/service.py."""

    def analyze(
        self, loan_id: str, document_id: str, document_type: str, content_hash: str
    ) -> DocumentIntelligenceResponse:
        raise IntegrationUnavailableError("Use analyze_bytes with document content for P2 analysis")

    def analyze_bytes(
        self,
        *,
        content: bytes,
        filename: str,
        content_type: Optional[str],
        loan_id: str,
        document_id: str,
        document_type: str,
        expected_fields: dict[str, Any],
    ) -> DocumentIntelligenceResponse:
        from backend.document_ai.service import GenAIServiceError, analyze_document
        from backend.ocr.extractor import TextExtractionError

        try:
            return analyze_document(
                content=content,
                filename=filename,
                content_type=content_type,
                loan_id=loan_id,
                document_type=document_type,
                expected_fields=expected_fields,
                document_id=document_id,
            )
        except (TextExtractionError, GenAIServiceError) as exc:
            raise IntegrationUnavailableError(str(exc)) from exc


class UnconfiguredP3StorageAdapter:
    def upload(
        self, loan_id: str, document_id: str, document_type: str, filename: str, content: bytes, uploaded_by: str
    ) -> DocumentReference:
        raise IntegrationUnavailableError("P3 IPFS storage adapter not yet connected")

    def retrieve_bytes(self, cid: str, content_hash: str) -> bytes:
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

    def record_stage(
        self, loan_id: str, action: str, amount: Decimal, proof_payload: dict[str, Any]
    ) -> ChainActionResult:
        raise IntegrationUnavailableError("P3 Blockchain adapter not yet connected")

    def reconcile_transaction(self, tx_hash: str) -> dict[str, Any]:
        return {"transaction_hash": tx_hash, "status": "UNAVAILABLE"}


# --- REAL P3 ADAPTERS ---


class HeliaUnixFSStorageAdapter:
    """Real P3 Helia UnixFS adapter delegating to backend/storage/ipfs.py."""

    def upload(
        self, loan_id: str, document_id: str, document_type: str, filename: str, content: bytes, uploaded_by: str
    ) -> DocumentReference:
        try:
            res = p3_ipfs.upload(content, filename, loan_id, uploaded_by)
        except ValueError:
            raise
        except Exception as exc:
            raise IntegrationUnavailableError(f"Helia UnixFS upload failed: {exc}") from exc

        return DocumentReference(
            loan_id=loan_id,
            document_id=res.get("document_id", document_id),
            document_type=document_type,
            cid=res["cid"],
            content_hash=res["content_hash"],
            filename=res["filename"],
            uploaded_by=uploaded_by,
            uploaded_at=datetime.fromisoformat(res["uploaded_at"]),
        )

    def retrieve_bytes(self, cid: str, content_hash: str) -> bytes:
        try:
            return p3_ipfs.retrieve({"cid": cid, "content_hash": content_hash})
        except ValueError:
            raise
        except Exception as exc:
            raise IntegrationUnavailableError(f"Helia UnixFS retrieve failed: {exc}") from exc

    def verify_hash(self, cid: str, expected_hash: str) -> bool:
        data = self.retrieve_bytes(cid, expected_hash)
        return hashlib.sha256(data).hexdigest() == expected_hash


class HardhatLendingBlockchainAdapter:
    """Real P3 EVM adapter interfacing with blockchain/Lending.sol via Web3."""

    def _connect(self):
        deploy_path = Path(__file__).resolve().parents[2] / "blockchain" / "deployment.local.json"
        if not deploy_path.exists():
            raise IntegrationUnavailableError(
                "Contract not deployed: blockchain/deployment.local.json missing"
            )
        try:
            w = Web3(Web3.HTTPProvider(settings.chain_rpc_url, request_kwargs={"timeout": 5}))
            if not w.is_connected():
                raise IntegrationUnavailableError("Blockchain RPC unreachable")
            if w.eth.chain_id != 31337:
                raise IntegrationUnavailableError(f"Unexpected chain_id {w.eth.chain_id}; expected 31337")
            spec = json.loads(deploy_path.read_text(encoding="utf-8"))
            c = w.eth.contract(**spec)
            if not w.eth.get_code(c.address):
                raise IntegrationUnavailableError("Contract bytecode missing at configured address")
            return w, c
        except IntegrationUnavailableError:
            raise
        except Exception as exc:
            raise IntegrationUnavailableError(f"Blockchain connection failed: {exc}") from exc

    def record_stage(
        self, loan_id: str, action: str, amount: Decimal, proof_payload: dict[str, Any]
    ) -> ChainActionResult:
        w, c = self._connect()
        proof_hex = hashlib.sha256(
            json.dumps(proof_payload, sort_keys=True, default=str).encode("utf-8")
        ).hexdigest()
        proof_bytes = bytes.fromhex(proof_hex)
        key = w.keccak(text=loan_id)
        whole_amount = int(amount)

        stages = {"assess": 2, "approve": 3, "reject": 4, "accept": 5, "fund": 6, "disburse": 7}
        if action == "apply":
            call = c.functions.applyFor(key, whole_amount, proof_bytes)
        elif action == "upload":
            call = c.functions.document(key, proof_bytes)
        elif action == "repay":
            call = c.functions.repay(key, whole_amount, proof_bytes)
        else:
            call = c.functions.advance(key, stages[action], proof_bytes)

        is_borrower = action in ("apply", "upload", "accept", "repay")
        sender = w.eth.accounts[1 if is_borrower else 0]
        try:
            tx = call.transact({"from": sender})
            receipt = w.eth.wait_for_transaction_receipt(tx, timeout=15)
        except Exception as exc:
            return ChainActionResult(
                success=False,
                action=action,
                loan_id=loan_id,
                contract_address=c.address,
                error_code="REVERTED",
                message=f"Contract reverted or failed: {exc}",
            )

        if receipt.status != 1:
            return ChainActionResult(
                success=False,
                action=action,
                loan_id=loan_id,
                transaction_hash=w.to_hex(tx),
                contract_address=c.address,
                block_number=receipt.blockNumber,
                error_code="REVERTED",
                message="Transaction reverted on-chain",
            )

        return ChainActionResult(
            success=True,
            action=action,
            loan_id=loan_id,
            transaction_hash=w.to_hex(tx),
            contract_address=c.address,
            block_number=receipt.blockNumber,
            message="Confirmed on Hardhat EVM",
        )

    def fund_escrow(self, loan_id: str, amount: Decimal, idempotency_key: str) -> ChainActionResult:
        return self.record_stage(loan_id, "fund", amount, {"idempotency_key": idempotency_key})

    def disburse(self, loan_id: str, amount: Decimal, idempotency_key: str) -> ChainActionResult:
        return self.record_stage(loan_id, "disburse", amount, {"idempotency_key": idempotency_key})

    def record_repayment(self, loan_id: str, amount: Decimal, idempotency_key: str) -> ChainActionResult:
        return self.record_stage(loan_id, "repay", amount, {"idempotency_key": idempotency_key})

    def reconcile_transaction(self, tx_hash: str) -> dict[str, Any]:
        try:
            w, c = self._connect()
            receipt = w.eth.get_transaction_receipt(tx_hash)
            return {
                "transaction_hash": tx_hash,
                "contract_address": c.address,
                "status": "CONFIRMED" if receipt.status == 1 else "REVERTED",
                "block_number": receipt.blockNumber,
            }
        except IntegrationUnavailableError:
            return {"transaction_hash": tx_hash, "status": "UNAVAILABLE"}
        except Exception:
            return {"transaction_hash": tx_hash, "status": "PENDING"}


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

    def analyze_bytes(
        self,
        *,
        content: bytes,
        filename: str,
        content_type: Optional[str],
        loan_id: str,
        document_id: str,
        document_type: str,
        expected_fields: dict[str, Any],
    ) -> DocumentIntelligenceResponse:
        return self.analyze(loan_id, document_id, document_type, "")


class TestOnlyP3StorageAdapter:
    _store: dict[str, bytes] = {}

    def upload(
        self, loan_id: str, document_id: str, document_type: str, filename: str, content: bytes, uploaded_by: str
    ) -> DocumentReference:
        digest = hashlib.sha256(content).hexdigest()
        cid = f"bafytest{digest[:38]}"
        self._store[cid] = content
        return DocumentReference(
            loan_id=loan_id,
            document_id=document_id,
            document_type=document_type,
            cid=cid,
            content_hash=digest,
            filename=filename,
            uploaded_by=uploaded_by,
            uploaded_at=datetime.now(timezone.utc),
        )

    def retrieve_bytes(self, cid: str, content_hash: str) -> bytes:
        data = self._store.get(cid, b"%PDF-1.4 test")
        return data

    def verify_hash(self, cid: str, expected_hash: str) -> bool:
        return cid.startswith("bafytest")


class TestOnlyP3BlockchainAdapter:
    def record_stage(
        self, loan_id: str, action: str, amount: Decimal, proof_payload: dict[str, Any]
    ) -> ChainActionResult:
        return ChainActionResult(
            success=True,
            action=action,
            loan_id=loan_id,
            transaction_hash=f"0xtest{uuid.uuid4().hex[:28]}",
            contract_address="0xTestContract",
            block_number=9,
            message=f"TEST-ONLY MOCK {action.upper()}",
        )

    def fund_escrow(self, loan_id: str, amount: Decimal, idempotency_key: str) -> ChainActionResult:
        return self.record_stage(loan_id, "fund", amount, {"idempotency_key": idempotency_key})

    def disburse(self, loan_id: str, amount: Decimal, idempotency_key: str) -> ChainActionResult:
        return self.record_stage(loan_id, "disburse", amount, {"idempotency_key": idempotency_key})

    def record_repayment(self, loan_id: str, amount: Decimal, idempotency_key: str) -> ChainActionResult:
        return self.record_stage(loan_id, "repay", amount, {"idempotency_key": idempotency_key})

    def reconcile_transaction(self, tx_hash: str) -> dict[str, Any]:
        return {"transaction_hash": tx_hash, "status": "CONFIRMED", "block_number": 9}
