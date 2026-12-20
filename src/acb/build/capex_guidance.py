"""S2: full-year capex guidance from earnings releases vs capex reported so far.

Sources: only what the companies put in SEC filings, the earnings press releases (8-K Ex. 99, Nebius 6-K
shareholder letters). Each statement below is quoted from the exhibit and the quote is checked against the cached
text, with every number in it (`verify`). Guidance given only on earnings calls is not in filings and is not used:
Microsoft gives none in writing, and Alphabet's, Amazon's and CoreWeave's changes between written statements
came on calls. So the latest written figure can be older than the latest guidance.

Actual capex is put on each company's guidance basis:
  Meta       capex + principal payments on finance leases (Meta's own definition; reproduces its printed figures)
  Amazon     purchases of property and equipment, net of proceeds from sales and incentives ("cash capex")
  Others     purchases of property and equipment from the cash-flow statement (Nebius: its reported capex)
CoreWeave's release does not define the basis of its guidance; it is compared with cash purchases and flagged.

`scan()` lists guidance-like sentences in earnings releases that no statement below covers: the quarterly refresh
prints them so new guidance is added by hand, quote and all.

Outputs: data/reference/capex_guidance.csv (one row per statement), data/processed/capex_tracker.csv (the fiscal
year in progress, per company) and data/processed/capex_guidance_vs_actual.csv (finished years).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

import pandas as pd

from acb.build import standardise_tags as st
from acb.companies import COMPANIES
from acb.config import PROCESSED, REFERENCE, ROOT
from acb.ingest import edgar_text, sec_client
from acb.ingest.edgar_text import ARCHIVES
from acb.ingest.filing_text import html_to_text
from acb.ingest.sec_client import SEC_CACHE

TICKERS = ["MSFT", "GOOGL", "AMZN", "META", "ORCL", "CRWV", "NBIS"]
SCAN_SINCE = "2023-01-01"

BASIS = {
    "META": "capex incl. principal payments on finance leases",
    "AMZN": "purchases of property and equipment, net of proceeds from sales and incentives",
    "GOOGL": "purchases of property and equipment",
    "MSFT": "purchases of property and equipment",
    "ORCL": "capital expenditures (cash flow statement)",
    "CRWV": "basis not stated; compared with purchases of property and equipment",
    "NBIS": "capital expenditures as reported in the shareholder letter",
}


@dataclass(frozen=True)
class Stmt:
    ticker: str
    filed: str
    accn: str
    doc: str
    fy: int  # fiscal year the guidance is for (Oracle: FY ending May of that year)
    low: float  # US$ billion
    high: float
    quote: str
    prior_low: float | None = None  # earlier range the same sentence cites
    prior_high: float | None = None


S = Stmt
GUIDANCE: list[Stmt] = [
    # Meta: every release since 2023
    S("META", "2023-02-01", "0001326801-23-000008", "meta-12312022xexhibit991.htm", 2023, 30, 33,
      "We expect capital expenditures to be in the range of $30-33 billion, lowered from our prior estimate of "
      "$34-37 billion.", 34, 37),
    S("META", "2023-04-26", "0001326801-23-000063", "meta03312023-exhibit991.htm", 2023, 30, 33,
      "We expect capital expenditures to be in the range of $30-33 billion, unchanged from our prior estimate.", 30, 33),
    S("META", "2023-07-26", "0001326801-23-000089", "meta06302023-exhibit991.htm", 2023, 27, 30,
      "We expect our full-year 2023 capital expenditures to be in the range of $27-30 billion, lowered from our prior "
      "estimate of $30-33 billion.", 30, 33),
    S("META", "2023-10-25", "0001326801-23-000100", "meta09302023-exhibit991.htm", 2023, 27, 29,
      "We expect 2023 capital expenditures to be in the range of $27-29 billion, updated from our prior estimate of "
      "$27-30 billion.", 27, 30),
    S("META", "2023-10-25", "0001326801-23-000100", "meta09302023-exhibit991.htm", 2024, 30, 35,
      "We anticipate our full-year 2024 capital expenditures will be in the range of $30-35 billion"),
    S("META", "2024-02-01", "0001326801-24-000010", "meta-12312023xexhibit991.htm", 2024, 30, 37,
      "We anticipate our full-year 2024 capital expenditures will be in the range of $30-37 billion, a $2 billion "
      "increase of the high end of our prior range."),
    S("META", "2024-04-24", "0001326801-24-000044", "meta-03312024xexhibit991.htm", 2024, 35, 40,
      "We anticipate our full-year 2024 capital expenditures will be in the range of $35-40 billion, increased from "
      "our prior range of $30-37 billion", 30, 37),
    S("META", "2024-07-31", "0001326801-24-000065", "meta-06302024xexhibit991.htm", 2024, 37, 40,
      "We anticipate our full-year 2024 capital expenditures will be in the range of $37-40 billion, updated from our "
      "prior range of $35-40 billion.", 35, 40),
    S("META", "2024-10-30", "0001326801-24-000077", "meta-09302024xexhibit991.htm", 2024, 38, 40,
      "We anticipate our full-year 2024 capital expenditures will be in the range of $38-40 billion, updated from our "
      "prior range of $37-40 billion.", 37, 40),
    S("META", "2025-01-29", "0001326801-25-000014", "meta-12312024xexhibit991.htm", 2025, 60, 65,
      "We anticipate our full year 2025 capital expenditures will be in the range of $60-65 billion."),
    S("META", "2025-04-30", "0001326801-25-000050", "meta-03312025xexhibit991.htm", 2025, 64, 72,
      "We anticipate our full year 2025 capital expenditures, including principal payments on finance leases, will be "
      "in the range of $64-72 billion, increased from our prior outlook of $60-65 billion.", 60, 65),
    S("META", "2025-07-30", "0001628280-25-036719", "meta-06302025xexhibit991.htm", 2025, 66, 72,
      "We currently expect 2025 capital expenditures, including principal payments on finance leases, to be in the "
      "range of $66-72 billion, narrowed from our prior outlook of $64-72 billion", 64, 72),
    S("META", "2025-10-29", "0001628280-25-047114", "meta-09302025xexhibit991.htm", 2025, 70, 72,
      "We currently expect 2025 capital expenditures, including principal payments on finance leases, to be in the "
      "range of $70-72 billion, increased from our prior outlook of $66-72 billion.", 66, 72),
    S("META", "2026-01-28", "0001628280-26-003832", "meta-12312025xexhibit991.htm", 2026, 115, 135,
      "We anticipate 2026 capital expenditures, including principal payments on finance leases, to be in the range of "
      "$115-135 billion"),
    S("META", "2026-04-29", "0001628280-26-028364", "meta-03312026xexhibit991.htm", 2026, 125, 145,
      "We anticipate 2026 capital expenditures, including principal payments on finance leases, to be in the range of "
      "$125-145 billion, increased from our prior range of $115-135 billion.", 115, 135),
    S("META", "2026-07-29", "0001628280-26-050596", "meta-06302026xexhibit991.htm", 2026, 130, 145,
      "We anticipate 2026 capital expenditures, including principal payments on finance leases, to be in the range of "
      "$130-145 billion, narrowed from our prior outlook of $125-145 billion.", 125, 145),
    S("META", "2026-10-21", "0001628280-26-066700", "meta-09302026xexhibit991.htm", 2026, 135, 145,
      "We anticipate 2026 capital expenditures, including principal payments on finance leases, to be in the range of "
      "$135-145 billion, narrowed from our prior outlook of $130-145 billion.", 130, 145),
    # Alphabet
    S("GOOGL", "2025-02-04", "0001652044-25-000010", "googexhibit991q42024.htm", 2025, 75, 75,
      "we expect to invest approximately $75 billion in capital expenditures in 2025."),
    S("GOOGL", "2025-07-23", "0001652044-25-000056", "googexhibit991q22025.htm", 2025, 85, 85,
      "we are increasing our investment in capital expenditures in 2025 to approximately $85 billion"),
    S("GOOGL", "2025-10-29", "0001652044-25-000087", "googexhibit991q32025.htm", 2025, 91, 93,
      "we now expect 2025 capital expenditures to be in a range of $91 billion to $93 billion."),
    S("GOOGL", "2026-02-04", "0001652044-26-000012", "googexhibit991q42025.htm", 2026, 175, 185,
      "our 2026 CapEx investments are anticipated to be in the range of $175 to $185 billion."),
    # Amazon
    S("AMZN", "2026-02-05", "0001018724-26-000002", "amzn-20251231xex991.htm", 2026, 200, 200,
      "we expect to invest about $200 billion in capital expenditures across Amazon in 2026"),
    S("AMZN", "2026-10-29", "0001018724-26-000038", "amzn-20260930xex991.htm", 2026, 220, 220,
      "We continue to expect 2026 cash capital expenditures to be approximately $220 billion."),
    # Oracle (fiscal years end in May)
    S("ORCL", "2026-03-10", "0001193125-26-100148", "orcl-ex99_1.htm", 2026, 50, 50,
      "For fiscal year 2026, we expect revenue of $67 billion and capital expenditures of $50 billion. This is "
      "unchanged from our most recent previous guidance."),
    S("ORCL", "2026-12-14", "0001193125-26-495937", "orcl-ex99_1.htm", 2027, 90, 95,
      "reaffirms its full-year fiscal 2027 capital expenditures guidance of $90 to $95 billion"),
    # CoreWeave
    S("CRWV", "2026-11-10", "0001769628-26-000461", "coreweave3q26earningspress.htm", 2026, 37, 39,
      "We now expect full year 2026 capital expenditures of $37 billion to $39 billion, raising the low end of our "
      "prior guidance range of $35 billion to $39 billion.", 35, 39),
    # Nebius (6-K shareholder letter)
    S("NBIS", "2026-11-12", "0001104659-26-126008", "tm2629571d1_ex99-2.htm", 2026, 27, 27,
      "Capital expenditures: Approximately $27 billion, above our $20-25 billion range", 20, 25),
    S("NBIS", "2026-11-12", "0001104659-26-126008", "tm2629571d1_ex99-2.htm", 2027, 40, 45,
      "We anticipate capex of $40-45 billion"),
]


# ---------------------------------------------------------------- filing text
def _norm(s: str) -> str:
    s = s.replace("’", "'").replace("“", '"').replace("”", '"').replace("\xa0", " ").replace("–", "-")
    return re.sub(r"\s+", " ", s).strip().lower()


# SEC company numbers, fixed so that source links can be built without SEC access (CI, fresh clones)
CIK = {"MSFT": 789019, "GOOGL": 1652044, "AMZN": 1018724, "META": 1326801, "ORCL": 1341439,
       "CRWV": 1769628, "NBIS": 1513845}


def exhibit_url(ticker: str, accn: str, doc: str) -> str:
    cik = CIK[ticker]
    return f"{ARCHIVES}/{cik}/{accn.replace('-', '')}/{doc}"


def exhibit_text(ticker: str, accn: str, doc: str) -> str:
    cik = CIK[ticker]
    nd = accn.replace("-", "")
    return html_to_text(sec_client.fetch(f"{ARCHIVES}/{cik}/{nd}/{doc}", SEC_CACHE / "exhibits" / str(cik) / f"{nd}_{doc}"))


def _numbers(s: Stmt) -> list[str]:
    nums = {s.low, s.high} | ({s.prior_low, s.prior_high} - {None})
    return [f"{v:g}" for v in nums]


def verify() -> list[str]:
    """Every quote is in its exhibit, and every number of the row is in the quote."""
    problems = []
    for s in GUIDANCE:
        if _norm(s.quote) not in _norm(exhibit_text(s.ticker, s.accn, s.doc)):
            problems.append(f"{s.ticker} {s.filed}: quote not found in {s.doc}")
        for n in _numbers(s):
            if not re.search(rf"(?<![\d.]){re.escape(n)}(?![\d])", s.quote):
                problems.append(f"{s.ticker} {s.filed}: {n} not in quote")
        if s.low > s.high:
            problems.append(f"{s.ticker} {s.filed}: low above high")
    return problems


def _release_exhibits(ticker: str, since: str = SCAN_SINCE) -> list[tuple[str, str, str]]:
    """(filed, accn, doc) for every exhibit of an earnings 8-K (Item 2.02) or a 6-K."""
    cik = CIK[ticker]
    f = edgar_text.filings(cik)
    f = f[(f.filingDate >= since) & (((f.form == "8-K") & f["items"].fillna("").str.contains("2.02"))
                                     | (f.form == "6-K"))]
    out = []
    for r in f.itertuples():
        nd = r.accessionNumber.replace("-", "")
        idx = json.loads(sec_client.fetch(f"{ARCHIVES}/{cik}/{nd}/index.json",
                                          SEC_CACHE / "filing_index" / f"{r.accessionNumber}.json"))
        for i in idx["directory"]["item"]:
            n = i["name"]
            if (n.lower().endswith(".htm") and n != r.primaryDocument and not re.match(r"R\d+\.htm|.*index", n)
                    and not re.search(r"exhibit(1|2|3)\d", n, re.IGNORECASE)):
                out.append((r.filingDate, r.accessionNumber, n))
    return out


SENTENCE = re.compile(r"(?:[^.•]|\.(?=\d))*?(?:capital expenditure|capex)(?:[^.•]|\.(?=\d))*\.?", re.IGNORECASE)
GUIDE_WORD = re.compile(r"expect|outlook|guidance|anticipate|forecast|increasing our investment", re.IGNORECASE)
BILLIONS = re.compile(r"\$\s?\d[\d.,]*\s*(?:-|to|–)?\s*\$?[\d.,]*\s*billion", re.IGNORECASE)
NOT_GUIDE = re.compile(r"forward-looking|were approximately|finance the capital|to fund|share of capex|free cash flow"
                       r"|cover", re.IGNORECASE)


def _overlaps(quote: str, sentence: str, k: int = 50) -> bool:
    """The quote and the sentence share a k-character stretch (a quote can span two sentences or cut one short)."""
    return quote in sentence or any(quote[i:i + k] in sentence for i in range(0, max(1, len(quote) - k + 1), 5))


def scan(since: str = SCAN_SINCE) -> pd.DataFrame:
    """Guidance-like sentences in earnings releases that no GUIDANCE statement covers."""
    known = {(s.accn, _norm(s.quote)) for s in GUIDANCE}
    rows = []
    for t in TICKERS:
        for filed, accn, doc in _release_exhibits(t, since):
            text = re.sub(r"\s+", " ", exhibit_text(t, accn, doc))
            for m in SENTENCE.finditer(text):
                sent = m.group(0).strip()
                if (len(sent) > 600 or not (GUIDE_WORD.search(sent) and BILLIONS.search(sent))  # >600: table text
                        or NOT_GUIDE.search(sent)):
                    continue
                ns = _norm(sent)
                if any(a == accn and _overlaps(q, ns) for a, q in known):
                    continue
                rows.append(dict(ticker=t, filed=filed, accn=accn, doc=doc, sentence=sent[:400]))
    return pd.DataFrame(rows, columns=["ticker", "filed", "accn", "doc", "sentence"]).drop_duplicates()


# ---------------------------------------------------------------- actuals on the guidance basis
def fiscal_year(end: pd.Series, ticker: str) -> pd.Series:
    fye = COMPANIES[ticker][2]
    return end.dt.year + (end.dt.month > fye).astype(int)


def amazon_proceeds() -> pd.DataFrame:
    c = st.Concept("amzn_ppe_proceeds", "Proceeds from property and equipment sales and incentives", "duration",
                   ("amzn:ProceedsFromPropertyPlantAndEquipmentSalesAndIncentives",))
    q, _ = st.concept_series(st.load_facts(), "AMZN", c)
    return q[["end", "val"]].assign(val=lambda d: d.val / 1e6)


def actual_quarters() -> pd.DataFrame:
    """Quarterly capex on each company's guidance basis, US$ billion, with fiscal year."""
    q = pd.read_parquet(PROCESSED / "panel_quarterly.parquet")
    q = q[q.ticker.isin(TICKERS) & q.concept.isin(["capex", "fin_lease_principal"])]
    w = q.pivot_table(index=["ticker", "end"], columns="concept", values="value_musd").reset_index()
    w["actual"] = w["capex"]
    meta = w.ticker == "META"
    w.loc[meta, "actual"] = w.loc[meta, "capex"] + w.loc[meta, "fin_lease_principal"].fillna(0)
    pro = amazon_proceeds().rename(columns={"val": "proceeds"})
    w = w.merge(pro.assign(ticker="AMZN"), on=["ticker", "end"], how="left")
    amzn = w.ticker == "AMZN"
    if w.loc[amzn & (w.end >= "2022-01-01"), "proceeds"].isna().any():
        raise RuntimeError("Amazon proceeds missing for a quarter since 2022")
    w.loc[amzn, "actual"] = w.loc[amzn, "capex"] - w.loc[amzn, "proceeds"].fillna(0)
    w = w.dropna(subset=["actual"])
    w["actual"] = w["actual"] / 1e3
    w["fy"] = pd.concat([fiscal_year(g.end, t) for t, g in w.groupby("ticker")])
    return w[["ticker", "end", "fy", "actual"]].sort_values(["ticker", "end"]).reset_index(drop=True)


# ---------------------------------------------------------------- tables
def statements() -> pd.DataFrame:
    rows = []
    for s in GUIDANCE:
        rows.append(dict(ticker=s.ticker, company=COMPANIES[s.ticker][0], fiscal_year=s.fy, filed=s.filed,
                         low_busd=s.low, high_busd=s.high, mid_busd=(s.low + s.high) / 2,
                         prior_low_busd=s.prior_low, prior_high_busd=s.prior_high, basis=BASIS[s.ticker],
                         quote=s.quote, source_url=exhibit_url(s.ticker, s.accn, s.doc),
                         source_note=f"{'6-K' if s.ticker == 'NBIS' else '8-K'} exhibit {s.doc}, earnings release "
                                     f"filed {s.filed}"))
    d = pd.DataFrame(rows).sort_values(["ticker", "fiscal_year", "filed"], kind="stable").reset_index(drop=True)
    # change against the previous written statement for the same year, else against the prior range quoted
    prev = d.groupby(["ticker", "fiscal_year"]).mid_busd.shift()
    quoted_prior = (d.prior_low_busd + d.prior_high_busd) / 2
    base = prev.fillna(quoted_prior)
    d["change_busd"] = d.mid_busd - base
    d["change"] = d.change_busd.map(lambda x: "first" if pd.isna(x) else "raised" if x > 0.01
                                    else "lowered" if x < -0.01 else "unchanged")
    return d


def tracker(stm: pd.DataFrame, act: pd.DataFrame) -> pd.DataFrame:
    """Per company: the fiscal year in progress, latest written guidance vs capex reported so far."""
    rows = []
    for t in TICKERS:
        a = act[act.ticker == t]
        last = a.iloc[-1]
        fy = int(last.fy)
        ytd = a[a.fy == fy]
        n = len(ytd)
        if n == 4:  # the latest quarter closed a year: the year in progress has nothing reported yet
            fy, ytd, n = fy + 1, ytd.iloc[0:0], 0
        g = stm[(stm.ticker == t) & (stm.fiscal_year == fy)]
        nxt = stm[(stm.ticker == t) & (stm.fiscal_year == fy + 1)]
        r = dict(ticker=t, company=COMPANIES[t][0], fiscal_year=fy, quarters_reported=n,
                 latest_quarter_end=last.end.date().isoformat(), latest_quarter_busd=round(last.actual, 2),
                 ytd_busd=round(ytd.actual.sum(), 2), basis=BASIS[t])
        if len(g):
            gl = g.iloc[-1]
            first = g.iloc[0]
            mid = gl.mid_busd
            rest = 4 - n
            r.update(guidance_filed=gl.filed, guide_low_busd=gl.low_busd, guide_high_busd=gl.high_busd,
                     guide_mid_busd=mid, first_guide_mid_busd=first.mid_busd if len(g) > 1 or pd.isna(gl.prior_low_busd)
                     else (gl.prior_low_busd + gl.prior_high_busd) / 2,
                     share_spent=round(r["ytd_busd"] / mid, 4) if mid else None,
                     share_of_year=n / 4,
                     implied_rest_busd=round(mid - r["ytd_busd"], 2),
                     implied_per_quarter_busd=round((mid - r["ytd_busd"]) / rest, 2) if rest else None,
                     implied_per_quarter_low_busd=round((gl.low_busd - r["ytd_busd"]) / rest, 2) if rest else None,
                     implied_per_quarter_high_busd=round((gl.high_busd - r["ytd_busd"]) / rest, 2) if rest else None,
                     source_url=gl.source_url, quote=gl.quote)
            if rest:
                r["implied_vs_latest"] = round(r["implied_per_quarter_busd"] / r["latest_quarter_busd"] - 1, 4)
        if len(nxt):
            nl = nxt.iloc[-1]
            r.update(next_year_low_busd=nl.low_busd, next_year_high_busd=nl.high_busd, next_year_filed=nl.filed)
        rows.append(r)
    return pd.DataFrame(rows)


def vs_actual(stm: pd.DataFrame, act: pd.DataFrame) -> pd.DataFrame:
    """Finished fiscal years with written guidance: first and last guidance vs the actual."""
    full = act.groupby(["ticker", "fy"]).agg(actual_busd=("actual", "sum"), n=("actual", "size")).reset_index()
    full = full[full.n == 4]
    rows = []
    for (t, fy), g in stm.groupby(["ticker", "fiscal_year"]):
        a = full[(full.ticker == t) & (full.fy == fy)]
        if a.empty:
            continue
        first, last = g.iloc[0], g.iloc[-1]
        act_v = float(a.actual_busd.iloc[0])
        rows.append(dict(ticker=t, company=COMPANIES[t][0], fiscal_year=fy, statements=len(g),
                         first_filed=first.filed, first_low_busd=first.low_busd, first_high_busd=first.high_busd,
                         last_filed=last.filed, last_low_busd=last.low_busd, last_high_busd=last.high_busd,
                         actual_busd=round(act_v, 2),
                         actual_vs_first_mid=round(act_v / first.mid_busd - 1, 4),
                         actual_vs_last_mid=round(act_v / last.mid_busd - 1, 4),
                         within_last_range=bool(last.low_busd - 0.005 <= act_v <= last.high_busd + 0.005),
                         basis=BASIS[t]))
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- the tracker page
PAGE = ROOT / "report" / "tracker.qmd"
GH = "https://github.com/johnpospisil/ai-capex-bubble/blob/main"


def _b(v: float) -> str:
    return f"\\${v:,.1f}B" if v < 100 else f"\\${v:,.0f}B"


def _range(lo: float, hi: float) -> str:
    return f"about \\${lo:g}B" if lo == hi else f"\\${lo:g}–{hi:g}B"


def _pct(v: float) -> str:
    return f"{'up' if v > 0 else 'down'} {abs(v):.1%}" if abs(v) < 0.01 else f"{'up' if v > 0 else 'down'} {abs(v):.0%}"


def _fy(t: str, fy: int) -> str:
    return f"FY{fy} (to May {fy})" if t == "ORCL" else (f"FY{fy} (to June {fy})" if t == "MSFT" else str(fy))


def _date(s: str) -> str:
    return f"{pd.Timestamp(s):%-d %b %Y}"


def write_page(stm: pd.DataFrame, trk: pd.DataFrame, va: pd.DataFrame) -> None:
    g = trk[trk.implied_per_quarter_busd.notna()]
    more = g[g.implied_vs_latest > 0].sort_values("implied_vs_latest", ascending=False)
    less = g[g.implied_vs_latest <= 0].sort_values("implied_vs_latest")
    asof = max(stm.filed.max(), trk.latest_quarter_end.max())
    meta = stm[stm.ticker == "META"]
    meta_up = meta[(meta.fiscal_year >= 2024) & (meta.change != "first")]
    L = ["---", 'title: "Earnings tracker: capex vs guidance"',
         ('description: "Each company\'s latest full-year capex guidance, as written in its earnings release, against the'
         ' capex it has reported so far."'), "---", "",
         "<!-- Generated by `python -m acb.build.capex_guidance`; do not edit by hand. -->", "",
         (f"Updated with filings to **{_date(asof)}**. Each company's latest written full-year capex guidance, set against"
         " the capex it has reported so far that fiscal year, on the company's own definition of capex. Guidance comes"
         " only from earnings releases filed with the SEC, each quoted and checked against the filing. Guidance given"
         " only on earnings calls is left out, so a company's latest written figure can be older than its latest"
         " guidance. This page uses every quarter filed so far; the [report](index.qmd) stops at the twelve months to"
         " September 2026. It is refreshed with the rest of the data each quarter."), "",
         "## The year in progress", ""]
    bl = []
    for r in more.itertuples():
        bl.append(f"- **{r.company}** must spend {_b(r.implied_per_quarter_busd)} a quarter for the rest of"
                  f" {_fy(r.ticker, r.fiscal_year)} to reach its guidance of"
                  f" {_range(r.guide_low_busd, r.guide_high_busd)}"
                  f"{'' if r.guide_low_busd == r.guide_high_busd else ' (midpoint)'}, **{_pct(r.implied_vs_latest)}** on its latest quarter ({_b(r.latest_quarter_busd)}).")
    for r in less.itertuples():
        bl.append(f"- **{r.company}** reaches its guidance of {_range(r.guide_low_busd, r.guide_high_busd)}"
                  f" ({'' if r.guide_low_busd == r.guide_high_busd else 'midpoint; '}written"
                  f" {_date(r.guidance_filed)}) at {_b(r.implied_per_quarter_busd)} a quarter for the rest of"
                  f" {_fy(r.ticker, r.fiscal_year)}, **{_pct(r.implied_vs_latest)}** on its latest quarter"
                  f" ({_b(r.latest_quarter_busd)}).")
    L += bl
    L += [("- **Microsoft** gives its capex outlook only on earnings calls, so it has no written guidance to track. It"
          f" spent {_b(float(trk[trk.ticker == 'MSFT'].latest_quarter_busd.iloc[0]))} in the first quarter of its fiscal"
          " 2027 (July–September 2026)."), ""]
    if "ORCL" in set(less.ticker):
        L += [("Oracle said in its release that early delivery of data-centre capacity brought spending forward and that it"
              " does not expect this to change the full year, so a lower second half is its own guidance. Alphabet's"
              " latest written figure is from February 2026; any change since came on calls."), ""]
    L += ["::: {.column-page}", "", "![Latest quarter's capex vs the average a quarter needed for the rest of the fiscal year to reach written"
          " guidance, by company.](figures/s2_capex_vs_guidance.png){fig-alt=\"Dumbbell chart, one row per company: a"
          " ring for the latest quarter's capex and a dot with a range bar for the average a quarter needed for the"
          " rest of the year. " + "; ".join(
              f"{r.company}: {r.latest_quarter_busd:.1f} to {r.implied_per_quarter_busd:.1f} billion dollars,"
              f" {_pct(r.implied_vs_latest)}" for r in g.sort_values("implied_vs_latest").itertuples()) + ".\"}", "", ":::", "",
          "[Interactive chart](figures/s2_capex_vs_guidance.html) · [Data](figures/s2_capex_vs_guidance.csv)", "",
          ("| Company | Fiscal year | Latest written guidance | Spent so far | Share of guidance spent | Needed a quarter for"
          " the rest of the year | vs latest quarter |"), "|---|---|---|---|---|---|---|"]
    for r in trk.itertuples():
        if pd.isna(r.guide_mid_busd):
            L.append(f"| {r.company} | {_fy(r.ticker, r.fiscal_year)} | none in filings | {_b(r.ytd_busd)}"
                     f" ({r.quarters_reported} of 4 quarters) | – | – | – |")
            continue
        L.append(f"| {r.company} | {_fy(r.ticker, r.fiscal_year)} | [{_range(r.guide_low_busd, r.guide_high_busd)}]"
                 f"({r.source_url}), {_date(r.guidance_filed)} | {_b(r.ytd_busd)} ({r.quarters_reported} of 4"
                 f" quarters) | {r.share_spent:.0%} | {_b(r.implied_per_quarter_busd)}"
                 + ("" if r.guide_low_busd == r.guide_high_busd else
                    f" ({_b(r.implied_per_quarter_low_busd)}–{_b(r.implied_per_quarter_high_busd)})")
                 + f" | {_pct(r.implied_vs_latest)} |")
    nxt = trk[trk.next_year_low_busd.notna()] if "next_year_low_busd" in trk else trk.iloc[0:0]
    for r in nxt.itertuples():
        L += ["", (f"Guidance for the following year: **{r.company}** expects {_range(r.next_year_low_busd, r.next_year_high_busd)}"
                  f" for {r.fiscal_year + 1} (written {_date(r.next_year_filed)}), up from"
                  f" {_range(r.guide_low_busd, r.guide_high_busd)} in {r.fiscal_year}.")]
    L += ["", "## Guidance against the outcome", "",
          (f"Meta has written its capex guidance into every earnings release since 2023. It lowered it"
          f" {(meta[meta.fiscal_year == 2023].change == 'lowered').sum()} times in 2023, then raised the midpoint at"
          f" {'all ' if (meta_up.change == 'raised').all() else str((meta_up.change == 'raised').sum()) + ' of '}"
          f"{len(meta_up)} updates from 2024 to 2026"
          ". Finished years with written guidance:"), "",
          ("| Company | Fiscal year | First written guidance | Last written guidance | Actual | Actual vs first midpoint |"
          " Actual vs last midpoint |"), "|---|---|---|---|---|---|---|"]
    for r in va.itertuples():
        L.append(f"| {r.company} | {_fy(r.ticker, r.fiscal_year)} | {_range(r.first_low_busd, r.first_high_busd)}"
                 f" ({_date(r.first_filed)}) | {_range(r.last_low_busd, r.last_high_busd)} ({_date(r.last_filed)}) |"
                 f" {_b(r.actual_busd)} | {_pct(r.actual_vs_first_mid)} | {_pct(r.actual_vs_last_mid)} |")
    L += ["", "::: {.column-page}", "", ("![Every written full-year capex guidance statement since 2023, by company and fiscal year, with the"
          " actual.](figures/s2_guidance_history.png){fig-alt=\"Six small panels, one per company, showing guidance"
          " midpoints and ranges by the date they were written, one colour per fiscal year, and the actual for finished"
          " years as a diamond. Meta's guidance for 2024, 2025 and 2026 rises at each update; its actuals were 28, 39"
          " and 72 billion dollars for 2023 to 2025.\"}"), "", ":::", "",
          "[Interactive chart](figures/s2_guidance_history.html) · [Data](figures/s2_guidance_history.csv)", "",
          "## How to read it", "",
          ("- **Capex definitions differ by company, and each is compared on its own.** Meta's guidance and actuals"
          " include principal payments on finance leases. Amazon's are purchases of property and equipment net of"
          " proceeds from sales and incentives. Alphabet, Microsoft and Oracle use cash purchases of property and"
          " equipment. Nebius uses the capex in its shareholder letter. CoreWeave's release does not say which basis its"
          " guidance uses, so it is compared with cash purchases; if the guidance counts equipment bought on vendor"
          " credit, the needed step-up is smaller."),
          ("- **Needed a quarter** = (guidance − capex reported so far in the fiscal year) ÷ quarters left. The midpoint"
          " is used, with the range shown. A single figure (\"approximately \\$220 billion\") has no range."),
          ("- **These are not forecasts.** The page compares what companies said with what they have reported, using"
          " only their own numbers."), "",
          "## Every statement used", "",
          "::: {.callout-note collapse=\"true\" appearance=\"simple\"}", f"## {len(stm)} statements, each quoted from the filing", "",
          "| Company | Written | For | Guidance | Change | Quote |", "|---|---|---|---|---|---|"]
    for r in stm.sort_values(["ticker", "filed", "fiscal_year"]).itertuples():
        q = r.quote.replace("|", "/").replace("$", "\\$")
        ch = r.change if r.change in ("first", "unchanged") else f"{r.change} {_b(abs(r.change_busd))}"
        L.append(f"| {r.company} | [{_date(r.filed)}]({r.source_url}) | {_fy(r.ticker, r.fiscal_year)} |"
                 f" {_range(r.low_busd, r.high_busd)} | {ch} | \"{q}\" |")
    L += [":::", "", (f"Data: [`capex_guidance.csv`]({GH}/data/reference/capex_guidance.csv) (statements, with quotes and"
          f" filing links) · [`capex_tracker.csv`]({GH}/data/processed/capex_tracker.csv) ·"
          f" [`capex_guidance_vs_actual.csv`]({GH}/data/processed/capex_guidance_vs_actual.csv). Not investment"
          " advice."), ""]
    PAGE.write_text("\n".join(L))


def build() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    problems = verify()
    if problems:
        raise RuntimeError("capex guidance quotes:\n" + "\n".join(problems))
    stm = statements()
    act = actual_quarters()
    trk, va = tracker(stm, act), vs_actual(stm, act)
    stm.to_csv(REFERENCE / "capex_guidance.csv", index=False)
    trk.to_csv(PROCESSED / "capex_tracker.csv", index=False)
    va.to_csv(PROCESSED / "capex_guidance_vs_actual.csv", index=False)
    write_page(stm, trk, va)
    return stm, trk, va


if __name__ == "__main__":
    stm, trk, va = build()
    print(f"{len(stm)} guidance statements")
    pd.set_option("display.width", 250)
    print(trk[["ticker", "fiscal_year", "quarters_reported", "latest_quarter_busd", "ytd_busd", "guide_low_busd",
               "guide_high_busd", "share_spent", "implied_per_quarter_busd", "implied_vs_latest",
               "next_year_low_busd", "next_year_high_busd"]].to_string(index=False))
    print(va[["ticker", "fiscal_year", "first_low_busd", "first_high_busd", "last_low_busd", "last_high_busd",
              "actual_busd", "actual_vs_first_mid", "actual_vs_last_mid", "within_last_range"]].to_string(index=False))
    new = scan()
    print(f"{len(new)} guidance-like sentences not covered:")
    print(new.to_string(index=False, max_colwidth=160))
