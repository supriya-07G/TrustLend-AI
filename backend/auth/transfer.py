"""Per-transfer approval for money leaving escrow.

Before escrow pays out (disbursement to the borrower), the lender's portal session must
approve that exact transfer with a fresh email code. The email states the amount and who
receives it. A verified code gives a single-use grant bound to (session, loan, amount)
that expires after TRANSFER_GRANT_SECONDS; it cannot be reused for another transfer and
the general 10-minute money-action window does not cover it.
"""

from __future__ import annotations

import os
import threading
import time
from decimal import Decimal
from typing import Optional

TRANSFER_GRANT_SECONDS = int(os.getenv("TRANSFER_GRANT_SECONDS", "300"))


class TransferApprovals:
    def __init__(self) -> None:
        self._pending: dict[str, tuple[str, str, Decimal]] = {}  # challenge_id -> (session, loan, amount)
        self._grants: dict[tuple[str, str], tuple[Decimal, float]] = {}
        self._lock = threading.Lock()

    def bind(self, challenge_id: str, session_id: str, loan_id: str, amount: Decimal) -> None:
        with self._lock:
            if len(self._pending) > 5000:
                self._pending.clear()
            self._pending[challenge_id] = (session_id, loan_id, Decimal(amount))

    def pending(self, challenge_id: str) -> Optional[tuple[str, str, Decimal]]:
        with self._lock:
            return self._pending.get(challenge_id)

    def grant(self, challenge_id: str) -> Optional[tuple[str, Decimal]]:
        with self._lock:
            p = self._pending.pop(challenge_id, None)
            if not p:
                return None
            session_id, loan_id, amount = p
            now = time.time()
            self._grants = {k: v for k, v in self._grants.items() if v[1] > now}
            self._grants[(session_id, loan_id)] = (amount, now + TRANSFER_GRANT_SECONDS)
            return loan_id, amount

    def consume(self, session_id: str, loan_id: str, amount: Decimal) -> bool:
        """True once for a matching, unexpired grant; the grant is spent either way."""
        with self._lock:
            g = self._grants.pop((session_id, loan_id), None)
            return bool(g and g[1] > time.time() and g[0] == Decimal(amount))

    def peek(self, session_id: str, loan_id: str) -> bool:
        with self._lock:
            g = self._grants.get((session_id, loan_id))
            return bool(g and g[1] > time.time())

    def clear(self) -> None:
        with self._lock:
            self._pending.clear()
            self._grants.clear()


approvals = TransferApprovals()
