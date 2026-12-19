"""Minimal SEC EDGAR client: descriptive User-Agent, rate limit, retries, disk cache.

SEC fair-access rules: at most 10 requests/second and a User-Agent with contact info.
https://www.sec.gov/os/accessing-edgar-data
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

import requests

from acb.config import RAW, sec_user_agent, stale

SEC_CACHE = RAW / "sec"
MAX_RPS = 8  # stay under SEC's 10/s ceiling

_lock = threading.Lock()
_last_request = 0.0
_session: requests.Session | None = None


def _get_session() -> requests.Session:
    global _session
    if _session is None:
        _session = requests.Session()
        _session.headers.update({"User-Agent": sec_user_agent(), "Accept-Encoding": "gzip, deflate"})
    return _session


def _throttle() -> None:
    global _last_request
    with _lock:
        wait = 1.0 / MAX_RPS - (time.monotonic() - _last_request)
        if wait > 0:
            time.sleep(wait)
        _last_request = time.monotonic()


def fetch(url: str, cache_path: Path, *, refresh: bool = False, retries: int = 4, mutable: bool = False) -> bytes:
    """GET url, caching the body at cache_path. Returns the bytes.

    mutable: the resource changes over time (company facts, submissions); it is fetched again during a quarterly
    refresh (see config.stale). Filing documents are immutable and always served from the cache.
    """
    if mutable and stale(cache_path):
        refresh = True
    if cache_path.exists() and not refresh:
        return cache_path.read_bytes()
    for attempt in range(retries):
        _throttle()
        resp = _get_session().get(url, timeout=60)
        if resp.status_code == 200:
            cache_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = cache_path.with_suffix(cache_path.suffix + ".part")
            tmp.write_bytes(resp.content)
            tmp.replace(cache_path)
            return resp.content
        if resp.status_code in (429, 500, 502, 503, 504):
            time.sleep(2**attempt)
            continue
        resp.raise_for_status()
    raise RuntimeError(f"SEC request failed after {retries} attempts: {url}")


def fetch_json(url: str, cache_path: Path, *, refresh: bool = False, mutable: bool = False) -> Any:
    return json.loads(fetch(url, cache_path, refresh=refresh, mutable=mutable))


def company_tickers(refresh: bool = False) -> dict[str, int]:
    """Ticker -> CIK map from SEC's company_tickers.json."""
    data = fetch_json(
        "https://www.sec.gov/files/company_tickers.json", SEC_CACHE / "company_tickers.json", refresh=refresh, mutable=True
    )
    return {row["ticker"].upper(): int(row["cik_str"]) for row in data.values()}


def companyfacts(cik: int, refresh: bool = False) -> dict:
    cik10 = f"{cik:010d}"
    return fetch_json(
        f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik10}.json",
        SEC_CACHE / "companyfacts" / f"CIK{cik10}.json",
        refresh=refresh, mutable=True,
    )


def submissions(cik: int, refresh: bool = False) -> dict:
    cik10 = f"{cik:010d}"
    return fetch_json(
        f"https://data.sec.gov/submissions/CIK{cik10}.json",
        SEC_CACHE / "submissions" / f"CIK{cik10}.json",
        refresh=refresh, mutable=True,
    )
