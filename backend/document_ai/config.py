"""Configuration for the optional Grok document extraction service."""

import os


def grok_api_key() -> str:
    return os.getenv("GROK_API_KEY", "").strip()


def grok_model() -> str:
    return os.getenv("GROK_MODEL", "").strip() or "grok-3-mini"


def grok_api_url() -> str:
    return (
        os.getenv("GROK_API_URL", "").strip()
        or "https://api.x.ai/v1/chat/completions"
    )
