"""Ensure automated pytest runs always use an isolated local SQLite test DB and offline chain flag."""

import os

os.environ["DATABASE_URL"] = "sqlite:///./trustlend_test.db"
os.environ["ALLOW_DEMO_AUTH"] = "true"
os.environ["CHAIN_ENABLED"] = "false"
# Never send real email from tests, even if a developer's .env has a provider key.
for _k in ("EMAIL_PROVIDER", "EMAIL_API_KEY", "SMTP_HOST", "OTP_DELIVERY_OVERRIDE"):
    os.environ[_k] = ""
