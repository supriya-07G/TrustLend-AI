"""Role-based portal login: password check, portal/role binding, lockout, logout revocation."""

import pytest
from fastapi.testclient import TestClient

from backend.auth import accounts
from backend.main import app

PW = accounts.DEFAULT_DEMO_PASSWORD


@pytest.fixture(autouse=True)
def _reset_throttle():
    accounts.throttle.reset()
    yield
    accounts.throttle.reset()


def _login(client, email, password=PW, portal="borrower"):
    return client.post("/auth/login", json={"email": email, "password": password, "portal": portal})


def test_portals_list_accounts_without_secrets():
    with TestClient(app) as client:
        r = client.get("/auth/portals")
        assert r.status_code == 200
        body = r.json()
        keys = {p["key"] for p in body["portals"]}
        assert keys == {"borrower", "lender", "auditor", "admin"}
        lender = next(p for p in body["portals"] if p["key"] == "lender")
        assert len(lender["accounts"]) == 3
        assert "password" not in r.text.lower().replace("demo_password_hint", "")


def test_login_success_issues_signed_session_with_institution_scope():
    with TestClient(app) as client:
        r = _login(client, "Rahul.Iyer@bankissuing.demo", portal="lender")
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["user"]["role"] == "lender"
        assert body["user"]["persona_key"] == "checker"
        h = {"Authorization": f"Bearer {body['token']}"}
        s = client.get("/auth/session", headers=h).json()
        assert s["user_id"] == "lender_checker_001"
        assert s["institution_id"] == "bank_issuing"
        assert "checker" in s["permissions"]
        assert 0 < s["expires_in"] <= 3600
        assert client.get("/api/auth/session", headers=h).status_code == 200


def test_wrong_password_is_generic_and_counts_down():
    with TestClient(app) as client:
        r = _login(client, "ananya.rao@borrower.demo", password="nope")
        assert r.status_code == 401
        assert "Invalid email or password" in r.json()["detail"]
        assert "4 attempts left" in r.json()["detail"]
        unknown = _login(client, "nobody@borrower.demo", password="nope")
        assert unknown.status_code == 401
        assert "Invalid email or password" in unknown.json()["detail"]


def test_account_cannot_use_another_roles_portal():
    with TestClient(app) as client:
        r = _login(client, "ananya.rao@borrower.demo", portal="admin")
        assert r.status_code == 403
        assert r.json()["detail"]["correct_portal"] == "borrower"


def test_lockout_after_repeated_failures():
    with TestClient(app) as client:
        for _ in range(accounts.MAX_FAILED_ATTEMPTS):
            last = _login(client, "karan.bose@audit.demo", password="bad", portal="auditor")
        assert last.status_code == 429
        # Even the right password is refused while locked.
        locked = _login(client, "karan.bose@audit.demo", portal="auditor")
        assert locked.status_code == 429
        assert int(locked.headers["Retry-After"]) > 0


def test_logout_revokes_the_credential():
    with TestClient(app) as client:
        token = _login(client, "admin@trustlend.demo", portal="admin").json()["token"]
        h = {"Authorization": f"Bearer {token}"}
        assert client.get("/auth/session", headers=h).status_code == 200
        assert client.post("/auth/logout", headers=h).json()["signed_out"] is True
        assert client.get("/auth/session", headers=h).status_code == 401
        assert client.get("/loans", headers=h).status_code == 401


def test_portal_session_enforces_rbac_on_existing_endpoints():
    with TestClient(app) as client:
        token = _login(client, "ananya.rao@borrower.demo").json()["token"]
        h = {"Authorization": f"Bearer {token}"}
        # Borrower cannot reach admin-only operations.
        assert client.get("/admin/users", headers=h).status_code in (401, 403, 404)
        created = client.post(
            "/loans",
            headers=h,
            json={"requested_amount": "180000", "tenure_months": 18, "monthly_income": "55000",
                  "repayment_history": "GOOD", "purpose": "Working capital"},
        )
        assert created.status_code in (201, 422), created.text
