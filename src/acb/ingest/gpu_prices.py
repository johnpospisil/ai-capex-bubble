"""S1: archived copies of GPU clouds' public price pages, from the Internet Archive (Wayback Machine).

One snapshot a month per page (the first successful capture of the month), cached under
data/raw/wayback/<page>/<timestamp>.html and never fetched twice. Every price later read from a
snapshot cites its archive URL, so anyone can open the page as it was on that day.

Pages:
  Lambda    lambdalabs.com/service/gpu-cloud (to Mar 2025), lambda.ai/pricing (from Jun 2025)
  CoreWeave coreweave.com/gpu-cloud-pricing (Aug 2022-Dec 2024), www.coreweave.com/pricing (other months)
  RunPod    www.runpod.io/gpu-instance/pricing (to Jun 2024), www.runpod.io/pricing (from Jul 2024)

The archive is asked politely: one request at a time, at most one every 3 seconds, with retries.
"""
from __future__ import annotations

import json
import time

import requests

from acb.config import RAW, stale

CACHE = RAW / "wayback"
HEADERS = {"User-Agent": "acb-research-client (open-data project; cached, 1 request per 3 s)"}
CDX = "https://web.archive.org/cdx/search/cdx"
PAGES = {
    "lambda_old": ("Lambda", "lambdalabs.com/service/gpu-cloud"),
    "lambda_new": ("Lambda", "lambda.ai/pricing"),
    "coreweave_mid": ("CoreWeave", "coreweave.com/gpu-cloud-pricing"),
    "coreweave": ("CoreWeave", "www.coreweave.com/pricing"),
    "runpod_old": ("RunPod", "www.runpod.io/gpu-instance/pricing"),
    "runpod_new": ("RunPod", "www.runpod.io/pricing"),
}
SINCE = "202001"  # A100 launched May 2020; H100 rentals from 2023
_last = [0.0]


def _get(url: str, tries: int = 5) -> requests.Response:
    for k in range(tries):
        wait = 3.0 - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        try:
            r = requests.get(url, headers=HEADERS, timeout=120)
            if r.status_code == 200 and b"Temporarily Offline" not in r.content[:2000]:
                return r
        except requests.RequestException:
            pass
        time.sleep(10 * (k + 1))
    raise RuntimeError(f"archive unavailable: {url}")


def snapshots(key: str) -> list[str]:
    """Timestamps of the first 200-status capture of each month (cached list; refreshed with the pages)."""
    path = CACHE / key / "cdx.json"
    if path.exists() and not stale(path):  # the list of captures grows; a quarterly refresh reads it again
        return json.loads(path.read_text())
    _, url = PAGES[key]
    r = _get(f"{CDX}?url={url}&output=json&filter=statuscode:200&collapse=timestamp:6&fl=timestamp")
    ts = [row[0] for row in r.json()[1:] if row[0][:6] >= SINCE]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(ts))
    return ts


def archive_url(key: str, ts: str) -> str:
    return f"https://web.archive.org/web/{ts}/https://{PAGES[key][1]}"


def fetch(key: str, ts: str) -> str:
    path = CACHE / key / f"{ts}.html"
    if not path.exists():
        r = _get(f"https://web.archive.org/web/{ts}id_/https://{PAGES[key][1]}")
        path.write_bytes(r.content)
    return path.read_text(errors="ignore")


def ingest() -> None:
    for key in PAGES:
        ts = snapshots(key)
        new = [t for t in ts if not (CACHE / key / f"{t}.html").exists()]
        print(f"{key}: {len(ts)} months, {len(new)} to download", flush=True)
        for t in new:
            fetch(key, t)


if __name__ == "__main__":
    ingest()
