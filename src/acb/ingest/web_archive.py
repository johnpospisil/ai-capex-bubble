"""S3: archived copies of web pages (company announcements, news reports) cited for figures that are not in SEC filings.

Each page is read from the Internet Archive (Wayback Machine) at a fixed capture time, so the citation points at a
copy that does not change. Copies are cached under data/raw/web/<key>/<timestamp>.html and never fetched twice.
Requests are polite: one at a time, at most one every 3 seconds (shared with the S1 price-page ingest).
"""
from __future__ import annotations

import re

import lxml.html

from acb.config import RAW
from acb.ingest.gpu_prices import _get

CACHE = RAW / "web"


def archive_url(url: str, ts: str) -> str:
    return f"https://web.archive.org/web/{ts}/{url}"


def capture(url: str, near: str) -> str:
    """Timestamp of the capture of `url` closest to `near` (YYYYMMDD...), from the archive's availability API."""
    r = _get(f"https://archive.org/wayback/available?url={url}&timestamp={near}")
    snap = r.json().get("archived_snapshots", {}).get("closest") or {}
    if snap.get("status") != "200":
        raise RuntimeError(f"no archived copy of {url}")
    return snap["timestamp"]


def fetch(key: str, url: str, ts: str) -> str:
    """Raw HTML of the capture (the `id_` form returns the page as archived, without the archive's toolbar)."""
    path = CACHE / key / f"{ts}.html"
    if not path.exists():
        r = _get(f"https://web.archive.org/web/{ts}id_/{url}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(r.content)
    return path.read_text(errors="ignore")


def text(key: str, url: str, ts: str) -> str:
    """Visible text of the capture, whitespace collapsed."""
    doc = lxml.html.fromstring(fetch(key, url, ts))
    for bad in doc.xpath("//script|//style|//noscript"):
        bad.drop_tree()
    return re.sub(r"\s+", " ", doc.text_content()).strip()
