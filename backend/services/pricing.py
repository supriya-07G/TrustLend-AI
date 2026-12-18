"""Negotiation base rate (floor): no counter-proposal or offer may go below it."""

from __future__ import annotations

import os
from typing import Any, Optional

from sqlalchemy.orm import Session

from backend.db.models import LoanApplicationORM, LoanProductORM

# Platform default floor when the loan has no product or the product sets none (8.00% p.a.,
# roughly the MCLR benchmark Indian banks price business loans above).
PLATFORM_BASE_RATE_BPS = int(os.getenv("PLATFORM_BASE_RATE_BPS", "800"))


def floor_for(db: Session, loan: LoanApplicationORM) -> dict[str, Any]:
    product: Optional[LoanProductORM] = None
    if getattr(loan, "product_id", None):
        product = db.query(LoanProductORM).filter(LoanProductORM.product_id == loan.product_id).first()
    if product and product.base_rate_bps is not None:
        return {"base_rate_bps": product.base_rate_bps, "source": "product",
                "product_id": product.product_id, "product_name": product.name,
                "list_rate_bps": product.interest_rate_bps}
    return {"base_rate_bps": PLATFORM_BASE_RATE_BPS, "source": "platform",
            "product_id": product.product_id if product else None,
            "product_name": product.name if product else None,
            "list_rate_bps": product.interest_rate_bps if product else None}


def below_floor_message(rate_bps: int, floor: dict[str, Any]) -> Optional[str]:
    if rate_bps < floor["base_rate_bps"]:
        where = f"the {floor['product_name']} product" if floor["source"] == "product" else "the platform"
        return (f"Rate {rate_bps / 100:.2f}% is below the base rate of {floor['base_rate_bps'] / 100:.2f}% "
                f"set for {where}. Proposals below the base rate are not sent.")
    return None
