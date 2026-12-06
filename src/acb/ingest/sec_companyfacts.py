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

KEY = ["ticker", "taxonomy", "tag", "unit", "start", "end"]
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
    return pd.DataFrame(
        rows,
        columns=["ticker", "cik", "taxonomy", "tag", "unit", "start", "end", "val", "fy", "fp", "form", "filed",
                 "accn", "frame"],
    )


def collapse(raw: pd.DataFrame) -> pd.DataFrame:
    """Latest-filed value per period, plus the first-reported value and how many filings reported it."""
    df = raw.copy()
    df["start"] = pd.to_datetime(df["start"])
    df["end"] = pd.to_datetime(df["end"])
    df["filed"] = pd.to_datetime(df["filed"])
    # Order by filing date; within a date, original forms before amendments.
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


def build(refresh: bool = False) -> pd.DataFrame:
    ciks = sec_client.company_tickers(refresh=refresh)
    raw = pd.concat(
        [flatten(t, ciks[t], sec_client.companyfacts(ciks[t], refresh=refresh)) for t in COMPANIES],
        ignore_index=True,
    )
    out = collapse(raw)
    INTERIM.mkdir(parents=True, exist_ok=True)
    out.to_parquet(INTERIM / "facts_long.parquet", index=False)
    return out


if __name__ == "__main__":
    df = build()
    print(f"{len(df):,} facts, {df.ticker.nunique()} companies, {df.tag.nunique():,} tags")
    print(df.groupby("ticker").size().to_string())
    print(f"restated (latest != first reported): {df.restated.sum():,}")
