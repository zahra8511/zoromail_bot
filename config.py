"""Central configuration loaded from environment variables (.env)."""
from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()


def _get(name: str, default: str = "") -> str:
    return (os.getenv(name) or default).strip()


# --- Telegram ---------------------------------------------------------------
BOT_TOKEN: str = _get("BOT_TOKEN")

# --- ZoroMail API -----------------------------------------------------------
API_BASE: str = _get("ZOROMAIL_API_BASE", "https://zoromail.com").rstrip("/")
API_KEY: str = _get("ZOROMAIL_API_KEY")
AUTH_MODE: str = _get("ZOROMAIL_AUTH_MODE", "header").lower()   # "header" | "query"
AUTH_HEADER: str = _get("ZOROMAIL_AUTH_HEADER", "Authorization")
AUTH_PREFIX: str = os.getenv("ZOROMAIL_AUTH_PREFIX", "Bearer ")  # keep raw (trailing space)
AUTH_QUERY: str = _get("ZOROMAIL_AUTH_QUERY", "api_key")
DEFAULT_DOMAIN: str = _get("ZOROMAIL_DEFAULT_DOMAIN")

# --- Storage ----------------------------------------------------------------
DB_PATH: str = _get("DB_PATH", "zoromail_bot.db")


def validate() -> None:
    """Fail fast with a clear message if mandatory settings are missing."""
    missing = []
    if not BOT_TOKEN:
        missing.append("BOT_TOKEN")
    if missing:
        raise SystemExit(
            "Missing required environment variables: "
            + ", ".join(missing)
            + "\nCreate a .env file (see .env.example) and set them."
        )
