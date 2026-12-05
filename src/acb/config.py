"""Project paths and settings."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
RAW, INTERIM, PROCESSED, REFERENCE = (DATA / p for p in ("raw", "interim", "processed", "reference"))
FIGURES = ROOT / "report" / "figures"

load_dotenv(ROOT / ".env")


def sec_user_agent() -> str:
    """SEC requires a descriptive User-Agent with contact info. Kept out of git."""
    ua = os.environ.get("SEC_USER_AGENT", "").strip()
    if not ua or "@" not in ua:
        raise RuntimeError("Set SEC_USER_AGENT in .env, e.g. 'ai-capex-bubble research you@example.com'")
    return ua
