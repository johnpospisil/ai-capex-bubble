"""Flatten SEC companyfacts JSON into one long table of XBRL facts.

One row per (company, taxonomy, tag, unit, period start, period end). The same period
is usually reported several times (10-Q, then as a comparative in the 10-K and later
filings); we keep the value from the latest filing and also record the value first
reported, so restatements stay visible.

Output: data/interim/facts_long.parquet
"""
from __future__ import annotations

import pandas as pd

from acb.companies import COMPANIES
from acb.config import INTERIM
from acb.ingest import sec_client
from acb.ingest.edgar_text import filings
from acb.ingest.xbrl_instance import INSTANCES

KEY = ["ticker", "taxonomy", "tag", "unit", "start", "end", "dims"]
TAXONOMIES = ("us-gaap", "ifrs-full", "dei", "srt")


def flatten(ticker: str, cik: int, facts: dict) -> pd.DataFrame:
    rows = []
    for taxonomy in TAXONOMIES:
        for tag, body in facts["facts"].get(taxonomy, {}).items():
            for unit, vals in body["units"].items():
                for v in vals:
                    rows.append(
                        (ticker, cik, taxonomy, tag, unit, v.get("start"), v["end"], v["val"], v.get("fy"),
                         v.get("fp"), v["form"], v["filed"], v["accn"], v.get("frame"))
                    )
    df = pd.DataFrame(
        rows,
        columns=["ticker", "cik", "taxonomy", "tag", "unit", "start", "end", "val", "fy", "fp", "form", "filed",
                 "accn", "frame"],
    )
    df["dims"] = ""
    return df


def instance_facts() -> pd.DataFrame:
    """Facts parsed from each filing's own XBRL instance (see acb.ingest.xbrl_instance)."""
    files = sorted(INSTANCES.glob("*/*.parquet"))
    if not files:
        return pd.DataFrame()
    df = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    df["dims"] = df["dims"].fillna("")
    df["fy"] = pd.to_numeric(df["fy"], errors="coerce")
    return df.drop(columns=["decimals"])


def report_dates(ciks: dict[str, int]) -> dict[str, str]:
    """Accession number -> period of report, from each company's submissions index."""
    out = {}
    for t in COMPANIES:
        f = filings(ciks[t])
        out.update(dict(zip(f["accessionNumber"], f["reportDate"].replace("", None))))
    return out


def collapse(raw: pd.DataFrame) -> pd.DataFrame:
    """Latest-filed value per period, plus the first-reported value and how many filings reported it."""
    df = raw.copy()
    df["start"] = pd.to_datetime(df["start"])
    df["end"] = pd.to_datetime(df["end"])
    df["filed"] = pd.to_datetime(df["filed"])
    # Drop mis-dated facts: a 10-Q reports periods up to ~13 months old (prior-year comparatives),
    # a 10-K/20-F up to ~3 years. Older "facts" are filer tagging slips (e.g. EQIX's Q1-2025
    # revenue tagged with 2023 dates) and would otherwise overwrite the true value.
    # Age is measured from the filing's own period of report (late filers stay valid).
    ref = pd.to_datetime(df["report_date"]) if "report_date" in df else df["filed"]
    ref = ref.fillna(df["filed"])
    age = (ref - df["end"]).dt.days
    quarterly_form = df["form"].str.startswith(("10-Q", "6-K"))
    df = df[~((quarterly_form & (age > 380)) | (~quarterly_form & (age > 1150)))]
    # Order by filing date; within a date, original forms before amendments.
    df["dims"] = df["dims"].fillna("") if "dims" in df else ""
    df["_amend"] = df["form"].str.endswith("/A")
    df = df.sort_values(KEY + ["filed", "_amend", "accn"], na_position="first")
    g = df.groupby(KEY, dropna=False, sort=False)
    first = g.first()[["val", "filed", "accn"]].rename(
        columns={"val": "val_first", "filed": "filed_first", "accn": "accn_first"}
    )
    n = g.size().rename("n_reports")
    last = g.last()
    out = last.join(first).join(n).reset_index().drop(columns="_amend")
    out["duration_days"] = (out["end"] - out["start"]).dt.days
    out["restated"] = out["val"].ne(out["val_first"])
    return out


def build(refresh: bool = False, include_instances: bool = True) -> pd.DataFrame:
    ciks = sec_client.company_tickers(refresh=refresh)
    raw = pd.concat(
        [flatten(t, ciks[t], sec_client.companyfacts(ciks[t], refresh=refresh)) for t in COMPANIES],
        ignore_index=True,
    )
    if include_instances:
        raw = pd.concat([raw, instance_facts()], ignore_index=True)
    raw["report_date"] = raw["accn"].map(report_dates(ciks))
    out = collapse(raw)
    INTERIM.mkdir(parents=True, exist_ok=True)
    out.to_parquet(INTERIM / "facts_long.parquet", index=False)
    return out


if __name__ == "__main__":
    df = build()
    print(f"{len(df):,} facts, {df.ticker.nunique()} companies, {df.tag.nunique():,} tags")
    print(df.groupby("ticker").size().to_string())
    print(f"restated (latest != first reported): {df.restated.sum():,}")
    print(f"dimensional facts: {(df.dims != '').sum():,}; custom-taxonomy facts: {(~df.taxonomy.isin(['us-gaap', 'dei', 'srt', 'ifrs-full'])).sum():,}")
