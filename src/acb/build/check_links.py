"""Check that every link resolves (P22): links on the rendered site and every citation URL in data/reference.

- SEC URLs: requested with the SEC User-Agent from .env (never printed), at most 5 requests a second
  (half the SEC's limit). HEAD first; GET if the server refuses HEAD.
- Other sites: a browser-like User-Agent; 401/403/429 are reported as `blocked` (the site refuses
  automated requests), not as dead links.
- Internal links on the site (relative hrefs, #anchors) are checked against the rendered files.

Output: docs/p22_link_check.csv (url, where, status, result). Run after `make report`.
"""
from __future__ import annotations

import re
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from urllib.parse import urldefrag, urljoin, urlparse

import pandas as pd
import requests

from acb.config import REFERENCE, ROOT, sec_user_agent

SITE = ROOT / "report" / "_site"
SITE_URL = "https://johnpospisil.github.io/ai-capex-bubble/"
OUT = ROOT / "docs" / "p22_link_check.csv"
SEC_RPS = 5
BROWSER_UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36"


class _Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs, self.ids = [], set()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id"):
            self.ids.add(a["id"])
        for k in ("href", "src"):
            if a.get(k) and tag in ("a", "img", "link", "script", "iframe"):
                self.hrefs.append(a[k])


def site_links() -> tuple[dict[str, set[str]], list[dict]]:
    """External URLs on the site (url -> pages) and the results of the internal-link check."""
    external: dict[str, set[str]] = defaultdict(set)
    parsed = {}
    for f in SITE.rglob("*.html"):
        if "site_libs" in f.parts or f.parent.name == "figures":
            continue
        p = _Links()
        p.feed(f.read_text(errors="ignore"))
        parsed[f] = p
    internal = []
    for f, p in parsed.items():
        page = f.relative_to(SITE).as_posix()
        for h in p.hrefs:
            if h.startswith(("mailto:", "javascript:", "data:")):
                continue
            if h.startswith("http"):
                if not h.startswith(SITE_URL):
                    external[h].add(page)
                    continue
                h = h[len(SITE_URL):] or "index.html"
            target, frag = urldefrag(urljoin(page, h))
            path = SITE / (target or page)
            if path.is_dir():
                path = path / "index.html"
            ok = path.exists()
            if ok and frag and path.suffix == ".html":
                ids = parsed[path].ids if path in parsed else set(re.findall(r'id="([^"]+)"', path.read_text(errors="ignore")))
                ok = frag in ids
            if not ok:
                internal.append(dict(url=h, where=page, status="", result="dead (internal)"))
    return external, internal


def citation_links() -> dict[str, set[str]]:
    urls: dict[str, set[str]] = defaultdict(set)
    for f in sorted(REFERENCE.glob("*.csv")):
        d = pd.read_csv(f, low_memory=False)
        for c in d.columns:
            if c.endswith("url"):
                for u in d[c].dropna().unique():
                    urls[u].add(f"data/reference/{f.name}")
    return urls


_last = [0.0]


def _check(url: str, session: requests.Session, sec: bool) -> tuple[str, str]:
    for attempt in range(3):
        if sec:
            wait = 1 / SEC_RPS - (time.monotonic() - _last[0])
            if wait > 0:
                time.sleep(wait)
            _last[0] = time.monotonic()
        try:
            r = session.head(url, allow_redirects=True, timeout=30)
            if r.status_code in (403, 405, 501) and not sec or r.status_code == 405:
                r = session.get(url, allow_redirects=True, timeout=30, stream=True)
                r.close()
        except requests.RequestException as e:
            if attempt == 2:
                return "", f"error: {type(e).__name__}"
            time.sleep(2)
            continue
        s = r.status_code
        if s == 429 and attempt < 2:
            time.sleep(5)
            continue
        if s < 400:
            return str(s), "ok"
        if s in (401, 403, 429):
            return str(s), "blocked (site refuses automated requests; check by hand)"
        return str(s), "dead"
    return "", "error"


def run() -> pd.DataFrame:
    external, internal = site_links()
    cites = citation_links()
    where: dict[str, set[str]] = defaultdict(set)
    for src in (external, cites):
        for u, w in src.items():
            where[u] |= w
    sec_urls = sorted(u for u in where if urlparse(u).netloc.endswith("sec.gov"))
    other = sorted(u for u in where if u not in set(sec_urls))

    sec_s = requests.Session()
    sec_s.headers.update({"User-Agent": sec_user_agent(), "Accept-Encoding": "gzip, deflate"})
    rows = []
    for i, u in enumerate(sec_urls, 1):
        s, res = _check(u, sec_s, sec=True)
        rows.append(dict(url=u, where="; ".join(sorted(where[u])), status=s, result=res))
        if i % 100 == 0:
            print(f"  SEC {i}/{len(sec_urls)}")
    web = requests.Session()
    web.headers.update({"User-Agent": BROWSER_UA, "Accept": "text/html,*/*"})
    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(lambda u: _check(u, web, sec=False), other))
    rows += [dict(url=u, where="; ".join(sorted(where[u])), status=s, result=r)
             for u, (s, r) in zip(other, res, strict=True)]
    out = pd.DataFrame(rows + internal).sort_values(["result", "url"])
    OUT.parent.mkdir(exist_ok=True)
    out.to_csv(OUT, index=False)
    return out


if __name__ == "__main__":
    df = run()
    print(df.result.str.split(" ").str[0].value_counts().to_string())
    bad = df[~df.result.eq("ok")]
    if len(bad):
        print(bad[["url", "status", "result", "where"]].to_string(index=False, max_colwidth=90))
