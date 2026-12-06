"""Download 10-K/10-Q/20-F primary documents, keep compressed plain text, extract topic passages.

Raw HTML (~2 GB for 576 documents) is not kept: each document is converted to plain text and
cached gzip-compressed under data/raw/sec/text/<ticker>/<accession>.txt.gz (~40 MB total), so
passage rules can be re-run cheaply in P09/P10 without re-downloading.

Output: data/interim/filing_passages.parquet
  ticker, form, filed, report_date, accn, topic, start_line, text, source_url
"""
from __future__ import annotations

import gzip
import re
from concurrent.futures import ThreadPoolExecutor, as_completed

import lxml.html
import pandas as pd

from acb.companies import COMPANIES
from acb.config import INTERIM
from acb.ingest import sec_client
from acb.ingest.edgar_text import ARCHIVES, filings
from acb.ingest.sec_client import SEC_CACHE

TEXT_CACHE = SEC_CACHE / "text"
FORMS = ("10-K", "10-Q", "20-F")

BLOCK = {"p", "div", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "br", "table", "section"}
CELL = {"td", "th"}

# Topic -> regex. Matches are case-insensitive; a passage is the matching line plus context.
TOPICS: dict[str, str] = {
    "useful_life": r"useful li(?:fe|ves)[^.]{0,200}(?:server|network|computer|technical infrastructure|equipment)"
                   r"|(?:server|network|computer|technical infrastructure)[^.]{0,200}useful li(?:fe|ves)"
                   r"|change in (?:accounting )?estimate[^.]{0,200}(?:useful|depreciat)",
    "leases_not_commenced": r"not yet commenced|have not commenced|has not commenced|yet to commence"
                            r"|leases? (?:that|which) (?:have|has) not (?:yet )?commenced",
    "purchase_commitments": r"purchase (?:commitments?|obligations?)|non-?cancel+able (?:purchase|commitment)"
                            r"|contractual (?:obligations|commitments)|capacity commitments?",
    "rpo": r"remaining performance obligations?|commercial remaining performance|unearned revenue[^.]{0,80}expect"
           r"|have performance obligations",  # Amazon: "we have performance obligations, primarily related to AWS"
    "segments": r"reportable segments?|segment information|segment results",
    "financing_arrangements": r"OEM[- ]financ|vendor[- ]financ|delayed[- ]draw|special[- ]purpose|variable interest"
                              r" entit|joint venture|GPU[- ]backed|asset[- ]backed|equipment financ"
                              r"|sale[- ]leaseback|build[- ]to[- ]suit",
}
CONTEXT = 3  # lines either side of a hit


def html_to_text(html: bytes) -> str:
    root = lxml.html.fromstring(html)
    # Drop scripts/styles and the inline-XBRL header (hidden facts). The HTML parser keeps the
    # "ix:" prefix in the tag name, so match on the name's suffix.
    bad = [el for el in root.iter() if isinstance(el.tag, str)
           and el.tag.lower().rsplit(":", 1)[-1].rsplit("}", 1)[-1] in ("script", "style", "header")
           and (":" in el.tag or "}" in el.tag or el.tag.lower() in ("script", "style"))]
    for el in bad:
        el.drop_tree()
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        tag = el.tag.split("}")[-1].lower()
        if tag in BLOCK:
            el.tail = "\n" + (el.tail or "")
        elif tag in CELL:
            el.tail = " | " + (el.tail or "")
    text = root.text_content().replace("\xa0", " ").replace("\u200b", "")
    lines = (re.sub(r"[ \t|]*\|[ \t|]*(?=\|)", "", re.sub(r"[ \t]+", " ", ln)).strip(" |") for ln in text.split("\n"))
    return "\n".join(ln for ln in lines if ln)


def fetch_text(ticker: str, cik: int, accn: str, doc: str, refresh: bool = False) -> str:
    path = TEXT_CACHE / ticker / f"{accn}.txt.gz"
    if path.exists() and not refresh:
        return gzip.decompress(path.read_bytes()).decode("utf-8")
    tmp = SEC_CACHE / "tmp" / f"{accn}.htm"
    html = sec_client.fetch(f"{ARCHIVES}/{cik}/{accn.replace('-', '')}/{doc}", tmp, refresh=True)
    text = html_to_text(html)
    tmp.unlink(missing_ok=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(text.encode("utf-8"), 6))
    return text


def passages(text: str, topics: dict[str, str] = TOPICS, context: int = CONTEXT) -> list[tuple[str, int, str]]:
    """(topic, start_line, passage) with overlapping windows merged per topic."""
    lines = text.split("\n")
    out = []
    for topic, pat in topics.items():
        rx = re.compile(pat, re.IGNORECASE)
        hits = [i for i, ln in enumerate(lines) if rx.search(ln)]
        windows: list[list[int]] = []
        for i in hits:
            lo, hi = max(0, i - context), min(len(lines), i + context + 1)
            if windows and lo <= windows[-1][1]:
                windows[-1][1] = max(windows[-1][1], hi)
            else:
                windows.append([lo, hi])
        out += [(topic, lo, "\n".join(lines[lo:hi])) for lo, hi in windows]
    return out


# Non-10-K/10-Q documents with statement-level disclosures (Nebius files interim statements as 6-K exhibits).
EXTRA_DOCS = [  # (ticker, form label, filed, report_date, accession, document)
    ("NBIS", "6-K", "2026-05-20", "2026-03-31", "0001104659-26-064092", "nbis-20260331xex99d2.htm"),
    ("NBIS", "6-K", "2026-08-12", "2026-06-30", "0001104659-26-094844", "nbis-20260812xex99d2.htm"),
    ("NBIS", "6-K", "2026-11-12", "2026-09-30", "0001104659-26-126238", "nbis-ex99d2.htm"),
]


def filing_list(since: str = "2015-01-01") -> pd.DataFrame:
    tickers = sec_client.company_tickers()
    frames = []
    for t in COMPANIES:
        f = filings(tickers[t])
        f = f[f["form"].isin(FORMS) & (f["filingDate"] >= since)]
        frames.append(f.assign(ticker=t)[["ticker", "cik", "form", "filingDate", "reportDate", "accessionNumber",
                                          "primaryDocument"]])
    extra = pd.DataFrame(EXTRA_DOCS, columns=["ticker", "form", "filingDate", "reportDate", "accessionNumber",
                                              "primaryDocument"])
    extra["cik"] = extra["ticker"].map(tickers)
    return pd.concat(frames + [extra], ignore_index=True)


def _one(r) -> list[dict]:
    text = fetch_text(r.ticker, r.cik, r.accessionNumber, r.primaryDocument)
    url = f"{ARCHIVES}/{r.cik}/{r.accessionNumber.replace('-', '')}/{r.primaryDocument}"
    return [dict(ticker=r.ticker, form=r.form, filed=r.filingDate, report_date=r.reportDate, accn=r.accessionNumber,
                 topic=topic, start_line=line, text=txt, source_url=url)
            for topic, line, txt in passages(text)]


def build(since: str = "2015-01-01", workers: int = 4) -> pd.DataFrame:
    todo = filing_list(since)
    rows, failed = [], []
    with ThreadPoolExecutor(workers) as pool:
        futs = {pool.submit(_one, r): r for r in todo.itertuples()}
        for i, fut in enumerate(as_completed(futs), 1):
            try:
                rows += fut.result()
            except Exception as e:  # noqa: BLE001 - keep going; report failures at the end
                failed.append((futs[fut].ticker, futs[fut].accessionNumber, str(e)[:120]))
            if i % 100 == 0:
                print(f"{i}/{len(futs)} filings", flush=True)
    df = pd.DataFrame(rows)
    INTERIM.mkdir(parents=True, exist_ok=True)
    df.to_parquet(INTERIM / "filing_passages.parquet", index=False)
    for f in failed:
        print("FAILED", *f)
    return df


if __name__ == "__main__":
    df = build()
    print(f"{len(df):,} passages from {df.accn.nunique()} filings")
    print(df.pivot_table(index="topic", columns="ticker", values="accn", aggfunc="nunique").fillna(0).astype(int).to_string())
