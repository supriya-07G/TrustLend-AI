"""Negotiation base rate: proposals, offers and acceptances below the floor are refused."""

import pytest
from fastapi.testclient import TestClient

from backend.db.database import Base, engine
from backend.main import app
from backend.services import pricing

B1 = {"Authorization": "Bearer demo-borrower-token"}
MAKER = {"Authorization": "Bearer demo-lender-token"}
ADMIN = {"Authorization": "Bearer demo-admin-token"}


@pytest.fixture(autouse=True)
def _fresh():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


def _product(c, rate=1200, base=1050):
    r = c.post("/admin/loan-products", headers=ADMIN, json={
        "name": "MSME Working Capital", "min_amount": "50000", "max_amount": "2500000",
        "max_tenure_months": 36, "interest_rate_bps": rate, "base_rate_bps": base})
    assert r.status_code == 200, r.text
    return r.json()["product_id"]


def _apply(c, product_id=None, amount="300000", tenure=12):
    body = {"requested_amount": amount, "tenure_months": tenure, "monthly_income": "120000", "purpose": "Inventory"}
    if product_id:
        body["product_id"] = product_id
    return c.post("/loans", headers=B1, json=body)


def test_product_floor_blocks_low_counter_proposals_both_sides():
    with TestClient(app) as c:
        pid = _product(c)
        loan = _apply(c, pid).json()["loan_id"]
        floor = c.get(f"/loans/{loan}/pricing", headers=B1).json()
        assert floor == {"base_rate_bps": 1050, "source": "product", "product_id": pid,
                         "product_name": "MSME Working Capital", "list_rate_bps": 1200}
        low = c.post(f"/loans/{loan}/negotiations", headers=B1, json={"proposed_rate_bps": 999, "message": "Can we do 9.99%?"})
        assert low.status_code == 422 and "base rate of 10.50%" in low.json()["detail"]
        assert c.post(f"/loans/{loan}/negotiations", headers=MAKER, json={"proposed_rate_bps": 1000, "message": "10%?"}).status_code == 422
        # Exactly at the floor is allowed, and nothing below it was stored.
        ok = c.post(f"/loans/{loan}/negotiations", headers=B1, json={"proposed_rate_bps": 1050, "message": "10.5% please"})
        assert ok.status_code == 200
        wf = c.get(f"/loans/{loan}/workflow", headers=B1).json()
        assert [n["proposed_rate_bps"] for n in wf["negotiations"]] == [1050]
        # Tenure-only proposals don't touch the rate and are always fine.
        assert c.post(f"/loans/{loan}/negotiations", headers=B1, json={"proposed_tenure_months": 18, "message": "Longer tenure"}).status_code == 200


def test_offer_below_floor_refused_and_platform_floor_without_product():
    with TestClient(app) as c:
        pid = _product(c)
        loan = _apply(c, pid).json()["loan_id"]
        bad = c.post(f"/loans/{loan}/offers", headers=MAKER, json={"approved_amount": "300000", "interest_rate_bps": 900, "tenure_months": 12})
        assert bad.status_code == 422
        assert c.post(f"/loans/{loan}/offers", headers=MAKER, json={"approved_amount": "300000", "interest_rate_bps": 1100, "tenure_months": 12}).status_code == 200
        plain = _apply(c, amount="100000").json()["loan_id"]
        f = c.get(f"/loans/{plain}/pricing", headers=B1).json()
        assert f["source"] == "platform" and f["base_rate_bps"] == pricing.PLATFORM_BASE_RATE_BPS
        assert c.post(f"/loans/{plain}/negotiations", headers=B1, json={"proposed_rate_bps": pricing.PLATFORM_BASE_RATE_BPS - 1, "message": "lower"}).status_code == 422


def test_cannot_accept_legacy_below_floor_proposal_after_floor_raised():
    with TestClient(app) as c:
        pid = _product(c, base=900)
        loan = _apply(c, pid).json()["loan_id"]
        neg = c.post(f"/loans/{loan}/negotiations", headers=B1, json={"proposed_rate_bps": 950, "message": "9.5%"}).json()
        assert c.patch(f"/admin/loan-products/{pid}", headers=ADMIN, json={"base_rate_bps": 1000}).status_code == 200
        r = c.post(f"/loans/{loan}/negotiations/respond", headers=MAKER, json={"negotiation_id": neg["negotiation_id"], "action": "ACCEPT", "message": "ok"})
        assert r.status_code == 409 and "below the base rate" in r.json()["detail"]
        assert c.post(f"/loans/{loan}/negotiations/respond", headers=MAKER, json={"negotiation_id": neg["negotiation_id"], "action": "REJECT", "message": "below floor"}).status_code == 200


def test_product_rules_and_admin_validation():
    with TestClient(app) as c:
        pid = _product(c)
        assert _apply(c, pid, amount="10000").status_code == 422          # under product minimum
        assert _apply(c, pid, tenure=48).status_code == 422               # over product tenure
        assert _apply(c, "prod_nope").status_code == 422
        assert c.patch(f"/admin/loan-products/{pid}", headers=ADMIN, json={"base_rate_bps": 1300}).status_code == 422  # above list rate
        assert c.patch(f"/admin/loan-products/{pid}", headers=MAKER, json={"base_rate_bps": 100}).status_code == 403
        bad = c.post("/admin/loan-products", headers=ADMIN, json={"name": "X product", "interest_rate_bps": 800, "base_rate_bps": 900})
        assert bad.status_code == 422
