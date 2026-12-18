"""Borrower self-registration: strong password, email code, then normal sign-in."""

import re

import pytest
from fastapi.testclient import TestClient

from backend.auth import accounts, otp, stepup
from backend.db.database import Base, SessionLocal, engine
from backend.main import app

GOOD = {"name": "Kavya Nair", "business_name": "Nair Organic Exports", "city": "Thrissur, KL",
        "email": "kavya.nair@example-coop.test", "password": "Spice#Route2026"}


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    monkeypatch.setattr(otp, "OTP_RESEND_COOLDOWN", 0)
    from backend.api import auth as auth_api
    auth_api.registration_limit.reset()
    accounts.throttle.reset()
    accounts.ip_limiter.reset()
    otp.challenges.clear()
    stepup.grants.clear()
    yield


def _code(c, cid):
    return re.search(r"\b(\d{6})\b", c.get(f"/auth/demo-inbox/{cid}").json()["text"]).group(1)


def test_register_verify_then_sign_in_and_borrow():
    with TestClient(app) as c:
        ch = c.post("/auth/register", json=GOOD).json()
        assert ch["purpose"] == "register" and ch["user"]["role"] == "borrower"
        mail = c.get(f"/auth/demo-inbox/{ch['challenge_id']}").json()
        assert "verifies your new TrustLend AI account" in mail["subject"] and "3 minutes" in mail["text"]
        # Not usable before the email is verified.
        assert c.post("/auth/login", json={"email": GOOD["email"], "password": GOOD["password"], "portal": "borrower"}).status_code == 401
        s = c.post("/auth/register/verify", json={"challenge_id": ch["challenge_id"], "code": _code(c, ch["challenge_id"])}).json()
        assert s["status"] == "active" and s["user"]["title"] == "Nair Organic Exports · Thrissur, KL"
        assert s["user"]["role"] == "borrower" and s["user"]["user_id"].startswith("borrower_") and s["auth_methods"] == ["pwd", "otp"]
        h = {"Authorization": f"Bearer {s['token']}"}
        me = c.get("/credit-limits/me", headers=h).json()
        assert me["is_default"] is True
        assert c.post("/loans", headers=h, json={"requested_amount": "150000", "tenure_months": 12,
                                                 "monthly_income": "60000", "purpose": "Packaging stock"}).status_code == 201
        # Normal two-step sign-in now works, and the account is not shown in the public demo list.
        ch2 = c.post("/auth/login", json={"email": GOOD["email"], "password": GOOD["password"], "portal": "borrower"})
        assert ch2.status_code == 200
        portals = c.get("/auth/portals").json()
        listed = [a["email"] for p in portals["portals"] for a in p["accounts"]]
        assert GOOD["email"] not in listed and portals["registration_open"] is True
        # A lender can see the new borrower in the limits panel.
        names = [b["name"] for b in c.get("/credit-limits", headers={"Authorization": "Bearer demo-lender-token"}).json()["borrowers"]]
        assert "Kavya Nair" in names


def test_survives_restart_and_duplicate_refused():
    with TestClient(app) as c:
        ch = c.post("/auth/register", json=GOOD).json()
        c.post("/auth/register/verify", json={"challenge_id": ch["challenge_id"], "code": _code(c, ch["challenge_id"])})
        assert c.post("/auth/register", json=GOOD).status_code == 409
        assert c.post("/auth/register", json={**GOOD, "email": "ananya.rao@borrower.demo"}).status_code == 409
    # Stored in the database, so it survives restarts.
    assert accounts.authenticate(GOOD["email"], GOOD["password"]) is not None
    assert accounts.authenticate(GOOD["email"], "wrong") is None


@pytest.mark.parametrize("pw", ["Short1!Abcd", "alllowercase1!", "NoDigitsHere!!", "NoSymbols12345", "Kavya#Nair2026x", "kavya.nair#X1zz"])
def test_weak_passwords_rejected(pw):
    with TestClient(app) as c:
        r = c.post("/auth/register", json={**GOOD, "password": pw})
        assert r.status_code == 422 and ("Password needs" in str(r.json()["detail"]) or "at least 12" in str(r.json()["detail"]))


def test_bad_input_wrong_code_and_no_staff_signup():
    with TestClient(app) as c:
        assert c.post("/auth/register", json={**GOOD, "email": "x@y"}).status_code == 422
        assert c.post("/auth/register", json={**GOOD, "name": "<script>x</script>"}).status_code == 422
        ch = c.post("/auth/register", json=GOOD).json()
        r = c.post("/auth/register/verify", json={"challenge_id": ch["challenge_id"], "code": "000000"})
        assert r.status_code == 401
        assert GOOD["email"] not in accounts.ACCOUNTS
        # A login challenge id can't be used to finish registration, and vice versa.
        lg = c.post("/auth/login", json={"email": "ananya.rao@borrower.demo", "password": accounts.DEFAULT_DEMO_PASSWORD, "portal": "borrower"}).json()
        assert c.post("/auth/register/verify", json={"challenge_id": lg["challenge_id"], "code": _code(c, lg["challenge_id"])}).status_code == 410
        assert c.post("/auth/verify-otp", json={"challenge_id": ch["challenge_id"], "code": "123456"}).status_code == 410
        # Unknown fields (e.g. trying to set role or active directly) are rejected outright.
        assert c.post("/auth/register", json={**GOOD, "email": "sneaky@example-coop.test", "role": "admin"}).status_code == 422
        assert c.post("/auth/register", json={**GOOD, "email": "sneaky@example-coop.test", "active": True}).status_code == 422
