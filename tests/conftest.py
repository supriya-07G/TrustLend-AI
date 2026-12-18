"""Ensure automated pytest runs always use an isolated local SQLite test DB, never live Supabase."""

import os

os.environ["DATABASE_URL"] = "sqlite:///./trustlend_test.db"
os.environ["ALLOW_DEMO_AUTH"] = "true"
