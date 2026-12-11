"""Server and network-equipment asset base, from each company's property-and-equipment note.

For the eight companies that changed server lives (P09), this reads the gross cost of the asset class
that holds servers and network gear, and total gross PP&E, at every fiscal year-end. P16 uses the ratio
of the two (`server_share`) to split each quarter's capex into servers and everything else.

Sources, in order of preference:
1. XBRL instance facts (`PropertyPlantAndEquipmentGross` on the `PropertyPlantAndEquipmentByTypeAxis`
   member named in SERVER_MEMBERS); total gross is the same tag with no dimension.
2. The PP&E table in the cached 10-K text where the company does not tag the class (Microsoft,
   Oracle), or where the XBRL member is missing (Amazon 2020-23, Alphabet 2024-25). Each value is
   stored with the table row it was read from (`quote`).

What the class holds differs by company; `class_label` names it and `scale` records any adjustment:
- Amazon: until 2023 only "Equipment" is shown (servers, networking, fulfilment and other equipment).
  Its 2025 10-K splits Equipment for 2024: servers and networking equipment were 51.7% of it. That
  share is applied to the earlier Equipment figures (stated assumption, `scale`).
- Alphabet: from 2024 "Technical infrastructure", of which "approximately 60%" is servers and network
  equipment (footnote to the 2025 10-K table), so scale 0.60. Before that, "Information technology
  assets" (XBRL TechnologyEquipmentMember).
- Microsoft: "Computer equipment and software" (renamed "Servers, network equipment, and software" in
  FY2026), so it includes capitalised software.
- Oracle: "Computer, network, machinery and equipment", "comprised primarily of servers and networking
  equipment".
- Nvidia: computer equipment, later "equipment, compute hardware, and software" (includes test
  equipment). CoreWeave and Nebius: "technology equipment".

Output: data/reference/server_assets.csv
"""
from __future__ import annotations

import glob
import gzip
import re

import pandas as pd

from acb.config import INTERIM, REFERENCE
from acb.ingest import sec_client
from acb.ingest.edgar_text import ARCHIVES
from acb.ingest.filing_text import TEXT_CACHE
from acb.ingest.sec_client import SEC_CACHE

INSTANCES = SEC_CACHE / "instances"
TICKERS = ("MSFT", "GOOGL", "AMZN", "META", "ORCL", "NVDA", "CRWV", "NBIS")
AXIS = "us-gaap:PropertyPlantAndEquipmentByTypeAxis"

# XBRL members holding servers and network gear, in priority order, with a scale and label.
SERVER_MEMBERS: dict[str, list[tuple[str, float, str]]] = {
    "AMZN": [("amzn:ServersAndNetworkingEquipmentMember", 1.0, "Servers and networking equipment"),
             ("us-gaap:EquipmentMember", 0.517, "Equipment x 51.7% (servers' share of Equipment in 2024)"),
             ("amzn:EquipmentAndInternalUseSoftwareMember", 0.517,
              "Equipment and internal-use software x 51.7% (servers' share of Equipment in 2024)")],
    "GOOGL": [("us-gaap:TechnologyEquipmentMember", 1.0, "Information technology assets")],
    "META": [("meta:ServersAndNetworkAssetsMember", 1.0, "Servers and network assets"),
             ("meta:ServersAndNetworkAssetsComponentsStoredBySuppliersMember", 1.0, "Servers and network assets"),
             ("fb:ServersAndNetworkAssetsMember", 1.0, "Servers and network assets"),
             ("fb:NetworkEquipmentMember", 1.0, "Network equipment (servers and network)"),
             ("us-gaap:ComputerEquipmentMember", 1.0, "Network equipment (servers and network)")],
    "NVDA": [("nvda:EquipmentComputeHardwareAndSoftwareMember", 1.0, "Equipment, compute hardware, and software"),
             ("us-gaap:ComputerEquipmentMember", 1.0, "Computer equipment")],
    "CRWV": [("us-gaap:TechnologyEquipmentMember", 1.0, "Technology equipment")],
    "NBIS": [("us-gaap:TechnologyEquipmentMember", 1.0, "Technology equipment")],
}
FIRST_YEAR = {"NBIS": "2023-01-01"}  # Nebius before 2023 is Yandex (roubles, different business)

# Text table rows: (ticker, label regex, scale, class label). `total` regex reads total gross PP&E.
TEXT_SERVER = {
    "MSFT": (r"^(Computer equipment and software|Servers, network equipment, and software)\b", 1.0,
             "Computer equipment and software"),
    "ORCL": (r"^Computer, network, machinery and equipment", 1.0, "Computer, network, machinery and equipment"),
    "AMZN": (r"^Equipment\s*(\||$)", 0.517, "Equipment x 51.7% (servers' share of Equipment in 2024)"),
    "GOOGL": (r"^Technical infrastructure", 0.60, "Technical infrastructure x 60% (servers and network share)"),
}
TEXT_TOTAL = {"MSFT": r"^Total, at cost", "ORCL": r"^Total property, plant and equipment\s*(\||$)",
              "AMZN": r"^(Gross property and equipment|Total gross property and equipment)\s*(\||$)",
              "GOOGL": r"^Property and equipment, in service"}
# Total gross PP&E read from text where XBRL stops tagging it (Meta after 2020); table prints newest first.
TEXT_TOTAL_ONLY = {"META": (r"^Property and equipment, gross\s*(\||$)", "2021")}
TEXT_EXTRA = {"GOOGL": r"^Add: assets not yet in service"}  # added to GOOGL's in-service total
TEXT_FILED_FROM = {"MSFT": "2015", "ORCL": "2015", "AMZN": "2021", "GOOGL": "2026"}
NUM = re.compile(r"^\(?\$?\s*([\d,]+(?:\.\d+)?)\s*\)?$")
SKIP = {"", "$", "—", ")", "-"}


def _numbers_after(lines: list[str], i: int, n: int = 2) -> tuple[list[float], str]:
    """First n numbers after the label on line i (same line, cells split by '|', or following lines)."""
    vals, used = [], [lines[i]]
    cells = lines[i].split("|")[1:]
    for c in cells:
        m = NUM.match(c.strip())
        if m:
            vals.append(float(m.group(1).replace(",", "")))
    j = i + 1
    while len(vals) < n and j < min(len(lines), i + 12):
        s = lines[j].strip()
        if s in SKIP or re.search(r"(?i)years?|^\(\d\)$", s):
            used.append(s)
            j += 1
            continue
        if any(NUM.match(c.strip()) for c in s.split("|") if c.strip() not in SKIP):
            for c in s.split("|"):
                m = NUM.match(c.strip())
                if m:
                    vals.append(float(m.group(1).replace(",", "")))
            used.append(s)
            j += 1
            continue
        break
    return vals[:n], " ".join(x.strip() for x in used)


def _filings() -> pd.DataFrame:
    return (pd.read_parquet(INTERIM / "filing_passages.parquet",
                            columns=["ticker", "form", "filed", "report_date", "accn", "source_url"])
            .drop_duplicates("accn"))


def _instances(ticker: str) -> pd.DataFrame:
    frames = [pd.read_parquet(p) for p in glob.glob(str(INSTANCES / ticker / "*.parquet"))]
    d = pd.concat([f for f in frames if len(f)], ignore_index=True)
    d = d[(d.tag == "PropertyPlantAndEquipmentGross") & d.form.isin(["10-K", "20-F", "10-K/A"])]
    return d[d.unit.astype(str).str.upper().str.startswith("USD")]


def xbrl_rows() -> pd.DataFrame:
    """Server class and total gross PP&E at each fiscal year-end from XBRL; latest filing wins."""
    rows = []
    for t in TICKERS:
        d = _instances(t).sort_values("filed")
        d = d[d.end >= FIRST_YEAR.get(t, "2000-01-01")]
        nodim = d[d.dims.fillna("") == ""]
        total = nodim.drop_duplicates("end", keep="last").set_index("end")
        # The total from the same filing as the class value: a later filing may re-present the total
        # (Alphabet's 2024 10-K shows 2023 PP&E in service only, without construction in progress).
        same = nodim.set_index(["accn", "end"]).val
        same = same[~same.index.duplicated(keep="last")]
        for member, scale, label in SERVER_MEMBERS.get(t, []):
            s = d[d.dims == f"{AXIS}={member}"].drop_duplicates("end", keep="last")
            for r in s.itertuples():
                rows.append(dict(ticker=t, period_end=str(r.end)[:10], class_label=label, scale=scale,
                                 class_gross_musd=r.val / 1e6,
                                 total_gross_musd=same.get((r.accn, r.end), total.val.get(r.end, float("nan"))) / 1e6,
                                 method="xbrl", quote=f"XBRL PropertyPlantAndEquipmentGross [{member}]",
                                 accn=r.accn, filed=str(r.filed)[:10]))
        # Total-only years (used when text supplies the class)
        for end, r in total.iterrows():
            rows.append(dict(ticker=t, period_end=str(end)[:10], class_label=None, scale=None, class_gross_musd=None,
                             total_gross_musd=r.val / 1e6, method="xbrl_total",
                             quote="XBRL PropertyPlantAndEquipmentGross [no dimension]", accn=r.accn,
                             filed=str(r.filed)[:10]))
    return pd.DataFrame(rows)


def _order(ticker: str, filed: str) -> str:
    """Column order of the PP&E table: Amazon (from its 2017 10-K) and Alphabet print the older year first."""
    if ticker == "GOOGL" or (ticker == "AMZN" and filed >= "2017"):
        return "asc"
    return "desc"


def text_rows() -> pd.DataFrame:
    rows = []
    meta = _filings()
    meta = meta[meta.form.isin(["10-K"]) & meta.ticker.isin(list(TEXT_SERVER))]
    for r in meta.itertuples():
        if r.filed < TEXT_FILED_FROM[r.ticker]:
            continue
        p = TEXT_CACHE / r.ticker / f"{r.accn}.txt.gz"
        if not p.exists():
            continue
        lines = [x.strip() for x in gzip.decompress(p.read_bytes()).decode("utf-8").splitlines()]
        pat, scale, label = TEXT_SERVER[r.ticker]
        hits = [i for i, l in enumerate(lines) if re.match(pat, l)
                and any(re.match(TEXT_TOTAL[r.ticker], x) for x in lines[i:i + 40])]
        if not hits:
            continue
        i = hits[0]
        sv, sq = _numbers_after(lines, i)
        k = next(j for j in range(i, i + 40) if re.match(TEXT_TOTAL[r.ticker], lines[j]))
        tv, tq = _numbers_after(lines, k)
        quote = f"{sq} ... {tq}"
        if r.ticker in TEXT_EXTRA:
            e = next((j for j in range(k, k + 10) if re.match(TEXT_EXTRA[r.ticker], lines[j])), None)
            if e is not None:
                ev, eq = _numbers_after(lines, e)
                tv = [a + b for a, b in zip(tv, ev)]
                quote += f" ... {eq}"
        if len(sv) < 2 or len(tv) < 2:
            continue
        end = pd.Timestamp(r.report_date)
        ends = [end, end - pd.DateOffset(years=1)]
        if _order(r.ticker, r.filed) == "asc":
            sv, tv = sv[::-1], tv[::-1]
        for e, s, tot in zip(ends, sv, tv):
            rows.append(dict(ticker=r.ticker, period_end=e.strftime("%Y-%m-%d"), class_label=label, scale=scale,
                             class_gross_musd=s, total_gross_musd=tot, method="text", quote=quote, accn=r.accn,
                             filed=r.filed, current=(e == end)))
    return pd.DataFrame(rows)


def text_totals() -> pd.DataFrame:
    rows = []
    meta = _filings()
    meta = meta[meta.form.isin(["10-K"]) & meta.ticker.isin(list(TEXT_TOTAL_ONLY))]
    for r in meta.itertuples():
        pat, since = TEXT_TOTAL_ONLY[r.ticker]
        p = TEXT_CACHE / r.ticker / f"{r.accn}.txt.gz"
        if r.filed < since or not p.exists():
            continue
        lines = [x.strip() for x in gzip.decompress(p.read_bytes()).decode("utf-8").splitlines()]
        k = next((i for i, l in enumerate(lines) if re.match(pat, l)), None)
        if k is None:
            continue
        tv, tq = _numbers_after(lines, k)
        end = pd.Timestamp(r.report_date)
        for e, tot in zip([end, end - pd.DateOffset(years=1)], tv):
            rows.append(dict(ticker=r.ticker, period_end=e.strftime("%Y-%m-%d"), total_gross_musd=tot,
                             total_quote=tq, total_accn=r.accn, current=(e == end), filed=r.filed))
    df = pd.DataFrame(rows)
    return df.sort_values(["current", "filed"]).drop_duplicates(["ticker", "period_end"], keep="last")


def _snap(ticker: str, period_end: pd.Series, ref: pd.Series) -> pd.Series:
    """Text dates are report_date minus one year; snap them to the nearest XBRL year-end within 10 days."""
    ref = pd.to_datetime(pd.Series(sorted(set(ref))))
    out = []
    for p in pd.to_datetime(period_end):
        near = ref[(ref - p).abs() <= pd.Timedelta(days=10)]
        out.append(near.iloc[0].strftime("%Y-%m-%d") if len(near) else p.strftime("%Y-%m-%d"))
    return pd.Series(out, index=period_end.index)


def build() -> pd.DataFrame:
    x = xbrl_rows()
    t = text_rows()
    if len(t):
        for tk in t.ticker.unique():
            m = t.ticker == tk
            t.loc[m, "period_end"] = _snap(tk, t.loc[m, "period_end"], x[x.ticker == tk].period_end)
        # current-year columns beat prior-year comparatives; then the latest filing
        t = t.sort_values(["current", "filed"]).drop_duplicates(["ticker", "period_end"], keep="last")
    cls = x[x.method == "xbrl"].copy()
    # keep the highest-priority member per year-end
    pri = {(tk, lab): n for tk, mem in SERVER_MEMBERS.items() for n, (_, _, lab) in enumerate(mem)}
    cls["pri"] = [pri.get((a, b), 9) for a, b in zip(cls.ticker, cls.class_label)]
    cls = cls.sort_values("pri").drop_duplicates(["ticker", "period_end"], keep="first").drop(columns="pri")
    # Text fills only the years XBRL lacks, except where the text definition is the one we want
    # (Alphabet 2024+ technical infrastructure x 60% replaces nothing: IT assets stop in 2023).
    if len(t):
        have = set(zip(cls.ticker, cls.period_end))
        t = t[[(a, b) not in have for a, b in zip(t.ticker, t.period_end)]].drop(columns="current")
    out = pd.concat([cls, t], ignore_index=True)
    # Fill missing totals from the XBRL no-dimension total
    tot = x[x.method == "xbrl_total"].drop_duplicates(["ticker", "period_end"], keep="last").set_index(
        ["ticker", "period_end"]).total_gross_musd
    miss = out.total_gross_musd.isna()
    out.loc[miss, "total_gross_musd"] = [float(tot.get((a, b), float("nan"))) for a, b in zip(out.ticker[miss], out.period_end[miss])]
    tt = text_totals()
    if len(tt):
        tt = tt.set_index(["ticker", "period_end"])
        for i in out.index[out.total_gross_musd.isna()]:
            key = (out.at[i, "ticker"], out.at[i, "period_end"])
            if key in tt.index:
                out.at[i, "total_gross_musd"] = tt.at[key, "total_gross_musd"]
                out.at[i, "quote"] += f" ... total from 10-K {tt.at[key, 'total_accn']}: {tt.at[key, 'total_quote']}"
    # Last resort: the sum of every PP&E class the same filing tags on the by-type axis (Meta 2019).
    for i in out.index[out.total_gross_musd.isna() & (out.method == "xbrl")]:
        d = _instances(out.at[i, "ticker"])
        d = d[(d.accn == out.at[i, "accn"]) & (d.end.astype(str).str[:10] == out.at[i, "period_end"])
              & d.dims.fillna("").str.startswith(AXIS + "=")]
        if len(d):
            out.at[i, "total_gross_musd"] = d.drop_duplicates("dims").val.sum() / 1e6
            out.at[i, "quote"] += f" ... total = sum of the {d.dims.nunique()} PP&E classes tagged in the same filing"
    out["server_gross_musd"] = out.class_gross_musd * out.scale
    out["server_share"] = out.server_gross_musd / out.total_gross_musd
    urls = _filings().set_index("accn").source_url
    ciks = sec_client.company_tickers()
    out["source_url"] = [urls.get(a) or f"{ARCHIVES}/{ciks[tk]}/{a.replace('-', '')}/"
                         for tk, a in zip(out.ticker, out.accn)]
    out["source_note"] = [f"{tk} filing {a} (filed {f}), property and equipment note: {q}"
                          for tk, a, f, q in zip(out.ticker, out.accn, out.filed, out.quote)]
    out = out.dropna(subset=["server_share"]).sort_values(["ticker", "period_end"])
    cols = ["ticker", "period_end", "class_label", "class_gross_musd", "scale", "server_gross_musd",
            "total_gross_musd", "server_share", "method", "quote", "accn", "filed", "source_url", "source_note"]
    out = out[cols].reset_index(drop=True)
    out.to_csv(REFERENCE / "server_assets.csv", index=False)
    return out


if __name__ == "__main__":
    df = build()
    pd.set_option("display.width", 200)
    print(df[["ticker", "period_end", "method", "class_gross_musd", "server_gross_musd", "total_gross_musd",
              "server_share"]].to_string())
