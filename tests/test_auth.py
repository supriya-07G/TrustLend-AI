"""Role-based portal login: password check, portal/role binding, lockout, logout revocation."""

import pytest
from fastapi.testclient import TestClient

import re

from backend.auth import accounts, mailer, otp, stepup
from backend.main import app

PW = accounts.DEFAULT_DEMO_PASSWORD


@pytest.fixture(autouse=True)
def _reset_throttle(monkeypatch):
    # Tests sign in repeatedly; individual tests re-enable the send cooldown when they check it.
    monkeypatch.setattr(otp, "OTP_RESEND_COOLDOWN", 0)
    accounts.ip_limiter.reset()
    accounts.throttle.reset()
    otp.challenges.clear()
    stepup.grants.clear()
    yield
    accounts.throttle.reset()
    otp.challenges.clear()


def _login(client, email, password=PW, portal="borrower"):
    return client.post("/auth/login", json={"email": email, "password": password, "portal": portal})


def _code(client, challenge_id):
    mail = client.get(f"/auth/demo-inbox/{challenge_id}").json()
    return re.search(r"\b(\d{6})\b", mail["text"]).group(1)


def _full_login(client, email, portal="borrower", password=PW):
    ch = _login(client, email, password=password, portal=portal).json()
    assert ch["mfa_required"] is True and "token" not in ch
    r = client.post("/auth/verify-otp", json={"challenge_id": ch["challenge_id"], "code": _code(client, ch["challenge_id"])})
    assert r.status_code == 200, r.text
    return r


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
        r = _full_login(client, "Rahul.Iyer@bankissuing.demo", portal="lender")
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
        assert s["auth_methods"] == ["pwd", "otp"]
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
        token = _full_login(client, "admin@trustlend.demo", portal="admin").json()["token"]
        h = {"Authorization": f"Bearer {token}"}
        assert client.get("/auth/session", headers=h).status_code == 200
        assert client.post("/auth/logout", headers=h).json()["signed_out"] is True
        assert client.get("/auth/session", headers=h).status_code == 401
        assert client.get("/loans", headers=h).status_code == 401


def test_portal_session_enforces_rbac_on_existing_endpoints():
    with TestClient(app) as client:
        token = _full_login(client, "ananya.rao@borrower.demo").json()["token"]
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


def test_password_alone_gives_no_session_and_code_is_masked():
    with TestClient(app) as client:
        ch = _login(client, "priya.menon@bankissuing.demo", portal="lender").json()
        assert ch["sent_to"].endswith("@bankissuing.demo") and "*" in ch["sent_to"]
        assert ch["delivery"] == "demo-inbox"
        mail = client.get(f"/auth/demo-inbox/{ch['challenge_id']}").json()
        assert "sign-in code" in mail["subject"]


def test_wrong_codes_burn_the_challenge_and_codes_are_single_use():
    with TestClient(app) as client:
        ch = _login(client, "ananya.rao@borrower.demo").json()
        cid = ch["challenge_id"]
        good = _code(client, cid)
        bad = "000000" if good != "000000" else "111111"
        r = client.post("/auth/verify-otp", json={"challenge_id": cid, "code": bad})
        assert r.status_code == 401 and "4 attempts left" in r.json()["detail"]
        assert client.post("/auth/verify-otp", json={"challenge_id": cid, "code": good}).status_code == 200
        # Replay of the same code fails: the challenge is gone.
        assert client.post("/auth/verify-otp", json={"challenge_id": cid, "code": good}).status_code == 410

        ch2 = _login(client, "ananya.rao@borrower.demo").json()
        good2 = _code(client, ch2["challenge_id"])
        bad2 = "000000" if good2 != "000000" else "111111"
        for _ in range(otp.OTP_MAX_ATTEMPTS - 1):
            client.post("/auth/verify-otp", json={"challenge_id": ch2["challenge_id"], "code": bad2})
        last = client.post("/auth/verify-otp", json={"challenge_id": ch2["challenge_id"], "code": bad2})
        # The 5th wrong code locks the whole account, not just this challenge.
        assert last.status_code == 429
        assert client.post("/auth/verify-otp", json={"challenge_id": ch2["challenge_id"], "code": good2}).status_code == 410


def test_resend_has_cooldown(monkeypatch):
    monkeypatch.setattr(otp, "OTP_RESEND_COOLDOWN", 30)
    with TestClient(app) as client:
        ch = _login(client, "karan.bose@audit.demo", portal="auditor").json()
        r = client.post("/auth/resend-otp", json={"challenge_id": ch["challenge_id"]})
        assert r.status_code == 429
        assert int(r.headers["Retry-After"]) > 0


def test_money_actions_need_step_up_once_per_window():
    with TestClient(app) as client:
        token = _full_login(client, "ananya.rao@borrower.demo").json()["token"]
        h = {"Authorization": f"Bearer {token}"}
        pay = lambda: client.post("/loans/loan_missing/repayments", headers=h, json={"amount": "1000"})
        r = pay()
        assert r.status_code == 428 and r.json()["detail"]["code"] == "step_up_required"
        assert client.get("/auth/step-up", headers=h).json()["active"] is False

        ch = client.post("/auth/step-up/start", headers=h).json()
        assert ch["purpose"] == "step_up"
        mail = client.get(f"/auth/demo-inbox/{ch['challenge_id']}").json()
        assert "money action" in mail["subject"]
        # A step-up code cannot be used as a login code.
        assert client.post("/auth/verify-otp", json={"challenge_id": ch["challenge_id"], "code": _code(client, ch["challenge_id"])}).status_code == 410
        ok = client.post("/auth/step-up/verify", headers=h,
                         json={"challenge_id": ch["challenge_id"], "code": _code(client, ch["challenge_id"])})
        assert ok.status_code == 200 and ok.json()["expires_in"] > 500
        # Past the step-up gate now: the handler runs (and the loan doesn't exist).
        assert pay().status_code == 404
        assert client.get("/auth/step-up", headers=h).json()["active"] is True


def test_step_up_window_is_bound_to_the_session():
    with TestClient(app) as client:
        t1 = _full_login(client, "priya.menon@bankissuing.demo", portal="lender").json()["token"]
        t2 = _full_login(client, "priya.menon@bankissuing.demo", portal="lender").json()["token"]
        h1, h2 = {"Authorization": f"Bearer {t1}"}, {"Authorization": f"Bearer {t2}"}
        ch = client.post("/auth/step-up/start", headers=h1).json()
        code = _code(client, ch["challenge_id"])
        # Session 2 cannot redeem session 1's code.
        assert client.post("/auth/step-up/verify", headers=h2, json={"challenge_id": ch["challenge_id"], "code": code}).status_code == 410
        assert client.post("/loans/loan_missing/fund", headers=h2).status_code == 428


def test_email_api_providers_build_correct_requests(monkeypatch):
    sent = []
    monkeypatch.setattr(mailer, "_post_json", lambda url, headers, body: sent.append((url, headers, body)))
    monkeypatch.setenv("EMAIL_API_KEY", "test-key")
    monkeypatch.setenv("EMAIL_FROM", "otp@example.com")
    for provider, host in [("resend", "api.resend.com"), ("brevo", "api.brevo.com"), ("sendgrid", "api.sendgrid.com")]:
        monkeypatch.setenv("EMAIL_PROVIDER", provider)
        assert mailer.delivery_channel() == provider
        m = mailer.send("k", "user@gmail.com", "subj", "text", "<b>html</b>")
        assert m.provider == provider
        assert host in sent[-1][0]
        assert "user@gmail.com" in str(sent[-1][2])
    monkeypatch.delenv("EMAIL_PROVIDER")
    assert mailer.delivery_channel() == "demo-inbox"


def test_override_only_redirects_test_and_invalid_addresses(monkeypatch):
    monkeypatch.setenv("OTP_DELIVERY_OVERRIDE", "presenter@gmail.com")
    for fake in ["ananya.rao@borrower.demo", "x@foo.test", "a@example.com", "b@mail.example.org",
                 "c@host.invalid", "d@box.local", "not-an-email", "e@nodot"]:
        assert mailer.delivery_address(fake) == "presenter@gmail.com", fake
    for real in ["someone@gmail.com", "officer@bank.co.in", "admin@trustlend.ai"]:
        assert mailer.delivery_address(real) == real
    monkeypatch.delenv("OTP_DELIVERY_OVERRIDE")
    assert mailer.delivery_address("ananya.rao@borrower.demo") == "ananya.rao@borrower.demo"


def test_fake_addresses_never_hit_real_provider_without_override(monkeypatch):
    sent = []
    monkeypatch.setattr(mailer, "_post_json", lambda url, headers, body: sent.append(body))
    monkeypatch.setenv("EMAIL_PROVIDER", "resend")
    monkeypatch.setenv("EMAIL_API_KEY", "test-key")
    m = mailer.send("k1", "ananya.rao@borrower.demo", "s", "t", "h")
    assert m.provider == "demo-inbox" and sent == []
    assert mailer.channel_for("ananya.rao@borrower.demo") == "demo-inbox"
    m = mailer.send("k2", "someone@gmail.com", "s", "t", "h")
    assert m.provider == "resend" and len(sent) == 1


# ---------- hardening ----------

def _wrong(code):
    return "000000" if code != "000000" else "111111"


def test_wrong_codes_count_toward_account_lock_across_resends_and_logins():
    with TestClient(app) as client:
        statuses = []
        for _ in range(3):
            ch = _login(client, "meera.das@bankpartner.demo", portal="lender").json()
            if "challenge_id" not in ch:
                statuses.append("locked-at-login")
                break
            good = _code(client, ch["challenge_id"])
            for _ in range(2):
                statuses.append(client.post("/auth/verify-otp", json={"challenge_id": ch["challenge_id"], "code": _wrong(good)}).status_code)
        assert 429 in statuses  # 5 wrong codes in total lock the account
        assert _login(client, "meera.das@bankpartner.demo", portal="lender").status_code == 429


def test_login_and_step_up_emails_have_a_send_cooldown(monkeypatch):
    with TestClient(app) as client:
        token = _full_login(client, "ananya.rao@borrower.demo").json()["token"]
        h = {"Authorization": f"Bearer {token}"}
        monkeypatch.setattr(otp, "OTP_RESEND_COOLDOWN", 30)
        assert _login(client, "ananya.rao@borrower.demo").status_code == 200
        again = _login(client, "ananya.rao@borrower.demo")
        assert again.status_code == 429 and "Retry-After" in again.headers
        assert client.post("/auth/step-up/start", headers=h).status_code == 200
        assert client.post("/auth/step-up/start", headers=h).status_code == 429


def test_ip_limit_stops_spraying_many_accounts(monkeypatch):
    monkeypatch.setattr(accounts.ip_limiter, "limit", 3)
    with TestClient(app) as client:
        for e in ["a1@x.in", "a2@x.in", "a3@x.in"]:
            assert _login(client, e, password="nope").status_code == 401
        blocked = _login(client, "ananya.rao@borrower.demo")
        assert blocked.status_code == 429 and "network" in blocked.json()["detail"]


@pytest.mark.parametrize("bad", ["not-an-email", "a@b", "x@y.com\r\nBcc: evil@z.com", "<x>@y.com", "a,b@c.com", " @c.com"])
def test_login_rejects_malformed_emails(bad):
    with TestClient(app) as client:
        assert _login(client, bad).status_code == 422


def test_email_html_escapes_names():
    _, _, html = mailer.otp_email("<script>alert(1)</script>", "123456", "Borrower portal", 5)
    assert "<script>" not in html and "&lt;script&gt;" in html


def test_demo_tokens_can_be_switched_off(monkeypatch):
    from backend.core.config import settings
    with TestClient(app) as client:
        legacy = client.post("/demo/session/admin").json()["token"]
        monkeypatch.setattr(settings, "allow_demo_tokens", False)
        assert client.get("/loans", headers={"Authorization": "Bearer demo-admin-token"}).status_code == 401
        assert client.get("/loans", headers={"Authorization": f"Bearer {legacy}"}).status_code == 401
        assert client.post("/demo/session/admin").status_code == 403
        # Real portal sign-in (password + email code) still works.
        token = _full_login(client, "admin@trustlend.demo", portal="admin").json()["token"]
        assert client.get("/auth/session", headers={"Authorization": f"Bearer {token}"}).status_code == 200


@pytest.mark.parametrize("portal", ["borrower", "lender", "auditor", "admin"])
def test_new_registration(portal):
    from uuid import uuid4
    from backend.auth.registration import approve
    email = f"{uuid4().hex}@example.test"
    data = dict(portal=portal, name="Test Person", email=email, password="Example-1234-Test")
    with TestClient(app) as client:
        assert client.post("/auth/register", json={**data, "active": True}).status_code == 422
        assert client.post("/auth/register", json={**data, "password": "weak"}).status_code == 422
        challenge = client.post("/auth/register", json=data).json()
        cid = challenge["challenge_id"]
        proof = dict(challenge_id=cid, code=_code(client, cid))
        assert client.post("/auth/verify-otp", json=proof).status_code == 410
        assert accounts.lookup(email) is None
        result = client.post("/auth/register/verify", json=proof)
        assert result.json()["status"] == ("active" if portal == "borrower" else "pending")
        assert client.post("/auth/register/verify", json=proof).status_code == 410
        assert client.post("/auth/register", json={**data, "email": email.upper()}).status_code == 409
        assert email not in client.get("/auth/portals").text
        if portal != "borrower":
            assert _login(client, email, data["password"], portal).status_code == 403
            with pytest.raises(ValueError):
                approve(email, "borrower")
            approve(email, portal)
        response = _full_login(client, email, portal, data["password"]).json()
        assert response["user"]["role"] == portal
        assert response["user"]["user_id"].startswith(portal + "_")
