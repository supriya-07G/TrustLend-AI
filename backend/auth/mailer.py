"""Outbound email for sign-in codes.

Delivery, first match wins:
  1. EMAIL_PROVIDER=resend|brevo|sendgrid + EMAIL_API_KEY  -> provider HTTPS API
     (use this on Railway: its free/trial plans block outbound SMTP)
  2. SMTP_HOST (+ SMTP_PORT/USER/PASSWORD)                -> SMTP (Gmail app password etc.)
  3. nothing configured                                    -> in-memory demo inbox shown on
     the login page, clearly labelled as a simulation.
EMAIL_FROM (or SMTP_FROM) sets the sender address.

Demo accounts use fictional @*.demo addresses. OTP_DELIVERY_OVERRIDE redirects mail for
fake, test or invalid addresses only (.demo, .test, .example, .invalid, .local, example.com...)
to one real inbox; real addresses always receive their own mail.
"""

from __future__ import annotations

from html import escape as html_escape
import json
import os
import re
import smtplib
import urllib.error
import urllib.request
import ssl
import threading
import time
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Optional


@dataclass
class SentMail:
    to: str
    subject: str
    text: str
    html: str
    sent_at: float
    provider: str


API_PROVIDERS = ("resend", "brevo", "sendgrid")


def api_provider() -> str | None:
    p = os.getenv("EMAIL_PROVIDER", "").strip().lower()
    return p if p in API_PROVIDERS and os.getenv("EMAIL_API_KEY") else None


def smtp_configured() -> bool:
    """True when any real delivery channel is configured (provider API or SMTP)."""
    return bool(api_provider() or os.getenv("SMTP_HOST"))


def delivery_channel() -> str:
    return api_provider() or ("smtp" if os.getenv("SMTP_HOST") else "demo-inbox")


def _sender() -> str:
    return os.getenv("EMAIL_FROM") or os.getenv("SMTP_FROM") or os.getenv("SMTP_USER") or "onboarding@resend.dev"


# Reserved / non-deliverable domains (RFC 2606 + RFC 6761) and our own fake demo domain.
_TEST_TLDS = (".demo", ".test", ".example", ".invalid", ".localhost", ".local")
_TEST_DOMAINS = ("example.com", "example.org", "example.net")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")


def is_test_address(email: str) -> bool:
    """True for addresses that cannot or must not receive real mail."""
    e = (email or "").strip().lower()
    if not _EMAIL_RE.match(e):
        return True
    domain = e.rsplit("@", 1)[1]
    return domain.endswith(_TEST_TLDS) or domain in _TEST_DOMAINS or any(domain.endswith("." + d) for d in _TEST_DOMAINS)


def delivery_address(account_email: str) -> str:
    """Real addresses get their own mail. Only fake/test/invalid ones go to OTP_DELIVERY_OVERRIDE."""
    override = os.getenv("OTP_DELIVERY_OVERRIDE", "").strip()
    if override and is_test_address(account_email):
        return override
    return account_email


class DemoInbox:
    """Last message per challenge, only used while SMTP is not configured."""

    def __init__(self) -> None:
        self._mail: dict[str, SentMail] = {}
        self._lock = threading.Lock()

    def put(self, key: str, mail: SentMail) -> None:
        with self._lock:
            now = time.time()
            self._mail = {k: m for k, m in self._mail.items() if now - m.sent_at < 900}
            self._mail[key] = mail

    def get(self, key: str) -> Optional[SentMail]:
        with self._lock:
            return self._mail.get(key)

    def drop(self, key: str) -> None:
        with self._lock:
            self._mail.pop(key, None)


demo_inbox = DemoInbox()


def _smtp_send(to: str, subject: str, text: str, html: str) -> None:
    host = os.environ["SMTP_HOST"]
    port = int(os.getenv("SMTP_PORT", "587"))
    user = os.getenv("SMTP_USER", "")
    password = os.getenv("SMTP_PASSWORD", "")
    sender = _sender()

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = f"TrustLend AI <{sender}>" if "<" not in sender else sender
    msg["To"] = to
    msg.set_content(text)
    msg.add_alternative(html, subtype="html")

    ctx = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(host, port, context=ctx, timeout=15) as s:
            if user:
                s.login(user, password)
            s.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=15) as s:
            s.starttls(context=ctx)
            if user:
                s.login(user, password)
            s.send_message(msg)


def _post_json(url: str, headers: dict[str, str], body: dict) -> None:
    req = urllib.request.Request(
        url, data=json.dumps(body).encode(), method="POST",
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "TrustLend-AI/1.0",
            **headers,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as res:
            if res.status >= 300:
                raise RuntimeError(f"email API returned {res.status}")
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"email API returned {exc.code}: {exc.read()[:300]!r}") from exc


def _api_send(provider: str, to: str, subject: str, text: str, html: str) -> None:
    key = os.environ["EMAIL_API_KEY"].strip()
    sender = _sender().strip()
    formatted_from = f"TrustLend AI <{sender}>" if "<" not in sender else sender
    if provider == "resend":
        _post_json("https://api.resend.com/emails", {"Authorization": f"Bearer {key}"},
                   {"from": formatted_from, "to": [to], "subject": subject, "text": text, "html": html})
    elif provider == "brevo":
        _post_json("https://api.brevo.com/v3/smtp/email", {"api-key": key},
                   {"sender": {"name": "TrustLend AI", "email": sender}, "to": [{"email": to}],
                    "subject": subject, "textContent": text, "htmlContent": html})
    elif provider == "sendgrid":
        _post_json("https://api.sendgrid.com/v3/mail/send", {"Authorization": f"Bearer {key}"},
                   {"personalizations": [{"to": [{"email": to}]}], "from": {"email": sender, "name": "TrustLend AI"},
                    "subject": subject, "content": [{"type": "text/plain", "value": text}, {"type": "text/html", "value": html}]})


def channel_for(to: str) -> str:
    """Real providers only get real addresses; fake/test ones (no override) use the demo inbox."""
    return "demo-inbox" if is_test_address(to) else delivery_channel()


def send(key: str, to: str, subject: str, text: str, html: str) -> SentMail:
    """Send now. Raises on delivery failure so the caller can tell the user."""
    provider = api_provider() if not is_test_address(to) else None
    if provider:
        _api_send(provider, to, subject, text, html)
        return SentMail(to, subject, text, html, time.time(), provider)
    if os.getenv("SMTP_HOST") and not is_test_address(to):
        _smtp_send(to, subject, text, html)
        return SentMail(to, subject, text, html, time.time(), "smtp")
    mail = SentMail(to, subject, text, html, time.time(), "demo-inbox")
    demo_inbox.put(key, mail)
    return mail


def otp_email(name: str, code: str, portal_label: str, minutes: int, purpose: str = "login",
              window_minutes: int = 10) -> tuple[str, str, str]:
    expiry = minutes if isinstance(minutes, str) else f"{minutes} minutes"
    if purpose == "register":
        subject = f"{code} verifies your new TrustLend AI account"
        lead = f"Use this code to verify your email and finish registering for the {html_escape(portal_label)}."
    elif purpose == "step_up":
        subject = f"{code} confirms your TrustLend AI money action"
        lead = (f"Use this code to confirm a money action (escrow funding, disbursement, repayment, "
                f"authorisation, or a credit-limit or security-setting change). It unlocks money actions for {window_minutes} minutes in this session.")
    else:
        subject = f"{code} is your TrustLend AI sign-in code"
        lead = f"Use this code to finish signing in to the <b>{portal_label}</b>."
    intro = (f"{lead}\n\nYour code:" if purpose in ("step_up", "register")
             else f"Your TrustLend AI verification code for the {portal_label} is:")
    text = (
        f"Hi {name},\n\n{intro}\n\n"
        f"    {code}\n\n"
        f"It expires in {expiry} and can be used once.\n\n"
        + ("If you didn't sign up, ignore this email. No account is created without this code.\n\n" if purpose == "register" else
           "If this wasn't you, do not share the code and sign out of TrustLend AI. If you did not try to sign in, "
           "your password may be known to someone else, so change it.\n\n") +
        "TrustLend AI never asks for this code by phone, chat or email.\n"
        "- TrustLend AI security\n"
    )
    spaced = " ".join(code)
    footer = ("If you didn't sign up, ignore this email. No account is created without this code." if purpose == "register"
              else "If this wasn't you, ignore this email. Your password was entered correctly, so consider changing it.")
    name = html_escape(name)
    lead = lead if purpose in ("register", "step_up") else f"Use this code to finish signing in to the <b>{html_escape(portal_label)}</b>."
    html = f"""<!doctype html><html><body style="margin:0;background:#05070f;font-family:Segoe UI,Arial,sans-serif;color:#e8eeff">
<table width="100%" cellpadding="0" cellspacing="0" style="padding:32px 12px"><tr><td align="center">
<table width="100%" cellpadding="0" cellspacing="0" style="max-width:480px;background:#0e1428;border:1px solid #26305a;border-radius:16px;padding:32px">
<tr><td style="font-size:18px;font-weight:800">TrustLend<span style="color:#00e5ff">AI</span></td></tr>
<tr><td style="padding-top:20px;font-size:15px">Hi {name},</td></tr>
<tr><td style="padding-top:8px;font-size:14px;color:#b8c3e6">{lead}</td></tr>
<tr><td align="center" style="padding:26px 0">
<div style="display:inline-block;font-family:Consolas,monospace;font-size:34px;letter-spacing:10px;font-weight:700;color:#00e5ff;background:#05070f;border:1px solid #00e5ff55;border-radius:12px;padding:14px 22px">{spaced}</div>
</td></tr>
<tr><td style="font-size:13px;color:#8b97b8">Expires in {expiry}. Single use.</td></tr>
<tr><td style="padding-top:18px;font-size:13px;color:#8b97b8;border-top:1px solid #26305a">{footer} TrustLend AI never asks for this code by phone, chat or email.</td></tr>
</table></td></tr></table></body></html>"""
    return subject, text, html


def transfer_email(name: str, code: str, amount: str, recipient: str, loan_id: str, expiry: str) -> tuple[str, str, str]:
    """Approval code for money leaving escrow: states the amount and who receives it."""
    subject = f"{code} approves releasing INR {amount} from escrow"
    text = (
        f"Hi {name},\n\nYou are about to release money from escrow on TrustLend AI.\n\n"
        f"    Amount:   INR {amount}\n    To:       {recipient}\n    Loan:     {loan_id}\n\n"
        f"Approval code:\n\n    {code}\n\n"
        f"It expires in {expiry}, works once, and only for this transfer.\n\n"
        "If you did not start this transfer, do not share the code and tell your bank's operations team.\n"
        "TrustLend AI never asks for this code by phone, chat or email.\n- TrustLend AI security\n"
    )
    e = html_escape
    spaced = " ".join(code)
    html = f"""<!doctype html><html><body style="margin:0;background:#05070f;font-family:Segoe UI,Arial,sans-serif;color:#e8eeff">
<table width="100%" cellpadding="0" cellspacing="0" style="padding:32px 12px"><tr><td align="center">
<table width="100%" cellpadding="0" cellspacing="0" style="max-width:480px;background:#0e1428;border:1px solid #26305a;border-radius:16px;padding:32px">
<tr><td style="font-size:18px;font-weight:800">TrustLend<span style="color:#00e5ff">AI</span></td></tr>
<tr><td style="padding-top:20px;font-size:15px">Hi {e(name)},</td></tr>
<tr><td style="padding-top:8px;font-size:14px;color:#b8c3e6">You are about to release money from escrow. Check the details before approving.</td></tr>
<tr><td style="padding-top:16px"><table width="100%" cellpadding="0" cellspacing="0" style="background:#05070f;border:1px solid #26305a;border-radius:12px;padding:14px;font-size:14px">
<tr><td style="color:#8b97b8;padding:4px 0">Amount</td><td align="right" style="font-size:20px;font-weight:800;color:#ffc400">INR {e(amount)}</td></tr>
<tr><td style="color:#8b97b8;padding:4px 0">To</td><td align="right" style="font-weight:700">{e(recipient)}</td></tr>
<tr><td style="color:#8b97b8;padding:4px 0">Loan</td><td align="right" style="font-family:Consolas,monospace">{e(loan_id)}</td></tr>
</table></td></tr>
<tr><td align="center" style="padding:24px 0">
<div style="display:inline-block;font-family:Consolas,monospace;font-size:34px;letter-spacing:10px;font-weight:700;color:#00e5ff;background:#05070f;border:1px solid #00e5ff55;border-radius:12px;padding:14px 22px">{spaced}</div>
</td></tr>
<tr><td style="font-size:13px;color:#8b97b8">Expires in {e(expiry)}. Works once, only for this transfer.</td></tr>
<tr><td style="padding-top:18px;font-size:13px;color:#8b97b8;border-top:1px solid #26305a">If you did not start this transfer, do not share the code. TrustLend AI never asks for this code by phone, chat or email.</td></tr>
</table></td></tr></table></body></html>"""
    return subject, text, html
