"""Verify panel values against the filed statements' printed text (not XBRL tags).

For each check: open the filing's primary HTML document, find the statement row whose label
matches, and confirm the panel value appears in that row (in $M or $K, the units filers print).
This is independent of tag mapping, so it catches mapping errors the XBRL path cannot.

Output: docs/p06_verification.csv. Network required (SEC); results are cached.
"""
from __future__ import annotations

import re
import warnings
from dataclasses import dataclass

import pandas as pd
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

from acb.companies import COMPANIES
from acb.config import PROCESSED, ROOT
from acb.ingest import sec_client
from acb.ingest.edgar_text import ARCHIVES, filings
from acb.ingest.sec_client import SEC_CACHE


@dataclass(frozen=True)
class Check:
    ticker: str
    concept: str
    period: str  # "FY2025" (fiscal year) or "Q:2026-09-30" (quarter ending)
    label: str  # regex for the printed row label
    accn: str | None = None  # filing to read; default = the panel row's source filing
    value_musd: float | None = None  # expected value; default = the panel value
    note: str = ""


CHECKS = [
    Check("MSFT", "capex", "FY2025", r"^Additions to property and equipment"),
    Check("MSFT", "revenue", "FY2025", r"^Total revenue"),
    Check("MSFT", "capex", "Q:2026-09-30", r"^Additions to property and equipment"),
    Check("MSFT", "da", "FY2025", r"^Depreciation, amortization, and other",
          note="latest (recast) value, as printed in the FY2026 10-K"),
    Check("MSFT", "da", "FY2025", r"^Depreciation, amortization, and other", accn="FIRST",
          note="first-reported value, as printed in the FY2025 10-K"),
    Check("GOOGL", "capex", "FY2024", r"^Purchases of property and equipment"),
    Check("GOOGL", "ocf", "FY2024", r"^Net cash provided by operating activities"),
    Check("AMZN", "capex", "FY2024", r"^Purchases of property and equipment"),
    Check("AMZN", "revenue", "FY2024", r"^Total net sales"),
    Check("META", "capex", "FY2024", r"^Purchases of property and equipment"),
    Check("META", "revenue", "FY2024", r"^Revenue"),
    Check("ORCL", "capex", "FY2026", r"^Capital expenditures"),
    Check("ORCL", "revenue", "FY2020", r"^Total revenues",
          note="year where Oracle mis-dated its XBRL revenue fact"),
    Check("NVDA", "revenue", "FY2026", r"^Revenue"),
    Check("NVDA", "capex", "FY2026", r"^Purchases related to property and equipment and intangible assets"),
    Check("AVGO", "revenue", "FY2025", r"^Total net revenue|^Net revenue"),
    Check("CRWV", "capex", "FY2025", r"^Purchases? of property and equipment"),
    Check("EQIX", "capex", "FY2024", r"^Purchases of other property, plant and equipment"),
    Check("DLR", "revenue", "Q:2026-09-30", r"^Total operating revenues",
          note="quarter missing from SEC companyfacts; came from the filing's XBRL instance"),
    Check("SMCI", "revenue", "FY2025", r"^Net sales"),
    Check("AAPL", "capex", "FY2025", r"^Payments for acquisition of property, plant and equipment"),
    Check("AMD", "revenue", "FY2024", r"^Net revenue"),
]

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)  # iXBRL documents parse fine as HTML

NUM = re.compile(r"\(?\$?\s*([\d,]+(?:\.\d+)?)\s*\)?")


def _panel_row(c: Check) -> pd.Series:
    if c.period.startswith("FY"):
        a = pd.read_parquet(PROCESSED / "panel_annual.parquet")
        r = a[(a.ticker == c.ticker) & (a.concept == c.concept) & (a.fiscal_year == int(c.period[2:]))]
    else:
        q = pd.read_parquet(PROCESSED / "panel_quarterly.parquet")
        r = q[(q.ticker == c.ticker) & (q.concept == c.concept) & (q.end == c.period[2:])]
    if len(r) != 1:
        raise LookupError(f"{c}: {len(r)} panel rows")
    return r.iloc[0]


def _first_accn(c: Check) -> str:
    """Accession of the filing that first reported this fiscal-year value."""
    f = pd.read_parquet(ROOT / "data" / "interim" / "facts_long.parquet",
                        columns=["ticker", "start", "end", "accn_first", "val", "val_first", "dims"])
    row = _panel_row(c)
    m = f[(f.ticker == c.ticker) & (f.start == row.start) & (f.end == row.end) & (f.dims == "")
          & ((f.val_first / 1e6 - row.value_first_musd).abs() < 0.5)]
    return m.accn_first.iloc[0]


def _rows(cik: int, accn: str) -> list[tuple[str, list[float]]]:
    sub = filings(cik)
    doc = sub.loc[sub.accessionNumber == accn, "primaryDocument"].iloc[0]
    html = sec_client.fetch(f"{ARCHIVES}/{cik}/{accn.replace('-', '')}/{doc}",
                            SEC_CACHE / "primary_docs" / f"{accn}.htm")
    soup = BeautifulSoup(html, "lxml")
    rows = []
    for tr in soup.find_all("tr"):
        cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
        cells = [c for c in cells if c and c not in ("$", ")", "%")]
        if len(cells) < 2:
            continue
        nums = []
        for c in cells[1:]:
            m = NUM.fullmatch(c.replace("\u200b", "").strip())
            if m:
                nums.append(float(m.group(1).replace(",", "")))
        rows.append((cells[0], nums))
    return rows


def run() -> pd.DataFrame:
    ciks = sec_client.company_tickers()
    out = []
    for c in CHECKS:
        row = _panel_row(c)
        expected = c.value_musd
        if expected is None:
            expected = row.value_first_musd if c.accn == "FIRST" else row.value_musd
        accn = _first_accn(c) if c.accn == "FIRST" else (c.accn or row.accn)
        rows = _rows(ciks[c.ticker], accn)
        matches = [(lbl, nums) for lbl, nums in rows if re.search(c.label, lbl, re.IGNORECASE)]
        targets = {round(abs(expected), 1), round(abs(expected) * 1000, 0)}  # $M or $K printing
        found = any(round(n, 1) in targets or round(n, 0) in targets for _, nums in matches for n in nums)
        out.append(dict(
            ticker=c.ticker, company=COMPANIES[c.ticker][0], concept=c.concept, period=c.period,
            value_musd=expected, accn=accn, label_regex=c.label, rows_matched=len(matches),
            printed=" | ".join(f"{lbl[:50]}: {nums}" for lbl, nums in matches[:2]), verified=found, note=c.note,
            source_url=f"{ARCHIVES}/{ciks[c.ticker]}/{accn.replace('-', '')}/",
        ))
    return pd.DataFrame(out)


if __name__ == "__main__":
    df = run()
    df.to_csv(ROOT / "docs" / "p06_verification.csv", index=False)
    print(df[["ticker", "concept", "period", "value_musd", "rows_matched", "verified"]].to_string())
    print(f"{df.verified.sum()}/{len(df)} verified against printed statements")
