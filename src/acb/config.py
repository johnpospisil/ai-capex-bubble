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


def stale(path: Path) -> bool:
    """True if a cached copy of a file that changes over time should be downloaded again.

    Set ACB_REFRESH_SINCE to a Unix time (the quarterly refresh sets it to the run's start): any such file older
    than that is fetched again, once per run, however many steps read it. Filings never change and are never
    re-fetched; only indexes and series (company facts, submissions, the ticker map, macro data) use this.
    """
    since = os.environ.get("ACB_REFRESH_SINCE")
    return bool(since) and path.exists() and path.stat().st_mtime < float(since)


# ---------------------------------------------------------------- analysis window (P25)
# The latest calendar quarter that all five hyperscalers have reported. Every "twelve months to ..." figure ends
# here. The quarterly refresh (acb.build.refresh) moves it forward; ACB_TTM_END overrides it for a one-off run.
TTM_END_DEFAULT = "2026Q3"
TTM_END = os.environ.get("ACB_TTM_END", TTM_END_DEFAULT)
_MONTHS = ("Mar", "Jun", "Sep", "Dec")


def quarter_shift(quarter: str, k: int) -> str:
    """'2026Q3', -4 -> '2025Q3'."""
    y, q = int(quarter[:4]), int(quarter[-1])
    y, q = divmod(y * 4 + q - 1 + k, 4)
    return f"{y}Q{q + 1}"


def ttm_quarters(end: str | None = None) -> tuple[str, ...]:
    """The four calendar quarters ending at `end` (default TTM_END), oldest first."""
    end = end or TTM_END
    return tuple(quarter_shift(end, k) for k in (-3, -2, -1, 0))


def ttm_label(end: str | None = None) -> str:
    """Period label used in the ratio tables: '2026 TTM', or the calendar year when the window is a full year."""
    end = end or TTM_END
    return end[:4] if end.endswith("Q4") else f"{end[:4]} TTM"


def ttm_month(end: str | None = None) -> str:
    """'Sep 2026': the month the window ends, for chart and table text."""
    end = end or TTM_END
    return f"{_MONTHS[int(end[-1]) - 1]} {end[:4]}"


def in_window(dates, end: str | None = None):
    """True where a period ending on `dates` falls in or before the window's last calendar quarter. Uses the
    panel's own rule (the calendar quarter holding end - 45 days), so Nvidia's quarter to late October and
    Oracle's to August count as Q3, and Oracle's quarter to November does not. Works on a date or a Series."""
    import pandas as pd
    cut = pd.Timestamp(quarter_end_date(end))
    d = pd.to_datetime(dates) - pd.Timedelta(days=45)
    return d <= cut


def quarter_end_date(quarter: str | None = None) -> str:
    """'2026Q3' -> '2026-09-30'."""
    import pandas as pd
    return pd.Period(quarter or TTM_END, "Q").end_time.date().isoformat()
