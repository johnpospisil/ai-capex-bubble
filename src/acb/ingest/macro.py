"""Macro context series, pulled from the publishing agencies directly (no API keys).

FRED was unreachable from the build machine (requests time out), so each series comes from its
source: BEA national-accounts bulk files, U.S. Treasury daily par yield curve, and Census
construction spending. All are public domain.

Output: data/processed/macro_quarterly.csv, data/processed/macro_annual.csv
"""
from __future__ import annotations

import io

import pandas as pd
import requests

from acb.config import PROCESSED, RAW, stale

HEADERS = {"User-Agent": "acb-research-client"}
BEA_Q = "https://apps.bea.gov/national/Release/TXT/NipaDataQ.txt"
BEA_A = "https://apps.bea.gov/national/Release/TXT/NipaDataA.txt"
BEA_REG = "https://apps.bea.gov/national/Release/TXT/SeriesRegister.txt"
CENSUS_PRIV_SA = "https://www.census.gov/construction/c30/xls/privsatime.xlsx"
TREASURY = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/"
            "{y}/all?type=daily_treasury_yield_curve&field_tdr_date_value={y}&page&_format=csv")

# BEA NIPA series, current dollars, seasonally adjusted annual rates ($ billions in the source: millions).
BEA_SERIES = {
    "A191RC": "gdp",
    "A008RC": "nonres_fixed_investment",
    "Y033RC": "equipment_investment",
    "A679RC": "info_processing_equipment_and_software",
    "Y034RC": "info_processing_equipment",
    "B935RC": "computers_and_peripherals",
    "B985RC": "software",
    "C275RC": "communication_equipment",  # annual detail; the telecom-era analogue
}


def _get(url: str, path, refresh: bool = False, mutable: bool = True) -> bytes:
    """Cached download. Series that get revised (mutable) are fetched again during a quarterly refresh
    (config.stale); past years of daily Treasury yields are final and are not."""
    if path.exists() and not refresh and not (mutable and stale(path)):
        return path.read_bytes()
    r = requests.get(url, headers=HEADERS, timeout=120)
    r.raise_for_status()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(r.content)
    return r.content


def bea(refresh: bool = False) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(quarterly, annual) wide frames of BEA_SERIES in $ billions (SAAR for quarterly)."""
    out = []
    for url, name in ((BEA_Q, "NipaDataQ.txt"), (BEA_A, "NipaDataA.txt")):
        raw = pd.read_csv(io.BytesIO(_get(url, RAW / "bea" / name, refresh)), thousands=",")
        raw.columns = [c.lstrip("%") for c in raw.columns]
        raw = raw[raw["SeriesCode"].isin(BEA_SERIES)]
        raw["series"] = raw["SeriesCode"].map(BEA_SERIES)
        raw["value_bn"] = pd.to_numeric(raw["Value"], errors="coerce") / 1e3  # millions -> billions
        out.append(raw.pivot_table(index="Period", columns="series", values="value_bn"))
    q, a = out
    q.index = pd.PeriodIndex(q.index.str.replace("Q", "-Q"), freq="Q")
    a.index = a.index.astype(int)
    return q, a


def treasury_10y(start_year: int = 1995, end_year: int | None = None, refresh: bool = False) -> pd.Series:
    """Daily 10-year Treasury par yield (%), from Treasury's yield-curve CSVs."""
    end_year = end_year or pd.Timestamp.today().year
    frames = []
    for y in range(start_year, end_year + 1):
        b = _get(TREASURY.format(y=y), RAW / "treasury" / f"yield_curve_{y}.csv", refresh or y == end_year,
                 mutable=y >= end_year - 1)
        df = pd.read_csv(io.BytesIO(b))
        frames.append(df[["Date", "10 Yr"]])
    d = pd.concat(frames)
    d["Date"] = pd.to_datetime(d["Date"], format="%m/%d/%Y")
    return d.set_index("Date")["10 Yr"].sort_index().rename("treasury_10y_pct")


def census_data_centers(refresh: bool = False) -> pd.Series:
    """Monthly private construction spending on data centers, SAAR, $ billions (Census C30)."""
    x = pd.read_excel(io.BytesIO(_get(CENSUS_PRIV_SA, RAW / "census" / "privsatime.xlsx", refresh)), header=None)
    header_row = next(i for i in range(10) if "Date" in str(x.iloc[i, 0]))
    cols = [str(c).strip() for c in x.iloc[header_row]]
    dc_col = cols.index("Data center")
    body = x.iloc[header_row + 1:, [0, dc_col]].dropna()
    body.columns = ["date", "value"]
    body["date"] = pd.to_datetime(body["date"].astype(str).str.rstrip("pr"), format="%b-%y", errors="coerce")
    body = body.dropna(subset=["date"])
    return (body.set_index("date")["value"].astype(float).sort_index() / 1e3).rename("data_center_construction")


def build(refresh: bool = False) -> tuple[pd.DataFrame, pd.DataFrame]:
    bq, ba = bea(refresh)
    t10 = treasury_10y(refresh=refresh)
    dc = census_data_centers(refresh)

    q = bq.copy()
    q["treasury_10y_pct"] = t10.groupby(t10.index.to_period("Q")).mean()
    q["data_center_construction"] = dc.groupby(dc.index.to_period("Q")).mean()
    q = q[q.index >= pd.Period("1995Q1")]
    q.index.name = "quarter"

    a = ba.copy()
    a["treasury_10y_pct"] = t10.groupby(t10.index.year).mean()
    dc_a = dc.groupby(dc.index.year)
    a["data_center_construction"] = dc_a.mean().where(dc_a.size() == 12)  # full years only
    a = a[a.index >= 1995]
    a.index.name = "year"

    PROCESSED.mkdir(parents=True, exist_ok=True)
    q.round(3).to_csv(PROCESSED / "macro_quarterly.csv")
    a.round(3).to_csv(PROCESSED / "macro_annual.csv")
    return q, a


if __name__ == "__main__":
    q, a = build()
    print(q.tail(6).round(1).to_string())
    print(a.loc[[1995, 2000, 2001, 2002, 2015, 2024, 2025]].round(1).to_string())
