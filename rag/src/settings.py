"""Project settings and lightweight .env loading."""

from __future__ import annotations

import os
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parents[1]
ENV_PATH = BASE_DIR / ".env"


def load_dotenv() -> None:
    """Load simple KEY=VALUE pairs from the project .env file."""
    if not ENV_PATH.exists():
        return

    for raw_line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def get_gemini_api_key() -> str:
    """Return the configured Gemini API key or an empty string."""
    load_dotenv()
    return os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY", "")


def get_gemini_model() -> str:
    """Return the configured Gemini model name."""
    load_dotenv()
    return os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
