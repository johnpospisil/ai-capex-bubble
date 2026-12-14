"""Required-revenue model: how much AI revenue the AI capital being deployed needs to earn its keep.

Method (decided 2026-12-12, revised 2026-12-14 after the P23 review; see docs/p17_required_revenue.md and
docs/p23_method_changes.md):

1. AI capital. For each hyperscaler, quarterly capex incl. finance-lease assets taken on (the headline capex
   measure) above its 2022 average quarter is the capex attributed to the AI build-out, times an
   AI share (50%, 75% or 100%). No company reports an AI share of capex, so the share is a scenario.
   Neoclouds (CoreWeave, Nebius) are pure AI clouds: all their capex counts, in a separate layer.
2. Annual capital charge. Each quarter's AI capex is a vintage that has to earn back its cost plus
   a cost of capital over its useful life: a level annual charge = capex x CRF(r, L), the capital
   recovery factor r / (1 - (1 + r)^-L). This is depreciation plus cost of capital, levelised.
   (The spec's simple form, capital x (1/L + r), charges the cost of capital on the gross amount and
   so gives a higher figure; the levelised form is the fairer, lower number.)
   A vintage needs its charge for L years from the quarter it is bought (spending on construction in
   progress counts from the start, which makes the latest quarters a slightly high estimate).
   Asset mix (P23): only part of capex is servers and network gear. SHORT_SHARE of each vintage is recovered
   over the server life L, the rest (buildings, power, land) over LONG_LIFE years. Servers took at least 43%
   of the rise in the hyperscalers' gross PP&E from 2023 (data/reference/server_assets.csv; a lower bound,
   since retirements are mostly servers); central split 50/50.
   Tax (P23): the cost of capital is after tax, so the charge's return part is grossed up for income tax
   at TAX (21%): pre-tax charge = (C - TAX x straight-line depreciation) / (1 - TAX).
3. Required revenue. The charge has to come out of what is left of AI revenue after running costs
   (power, staff, other operating costs) but before depreciation and the cost of capital:
   required revenue = sum of the live vintages' charges / margin. `margin` is that pre-depreciation
   margin.
4. Scenario grid: server life 3/4/5/6 years x cost of capital (10-yr Treasury at the latest quarter
   + 2/4/6 points) x margin 35/50/65% x AI share 50/75/100%. Central case: 5 years, +4 points, 50%, 75%
   (P17-P22 used 35%, no asset split and no tax: US$439B; the P23 reviewers found 35% below the margins the
   report itself calls typical, and CoreWeave's actual EBITDA margin is 52%).
5. Leases signed but not yet commenced (P10) add a layer once they start: annual payment taken as
   7.3% of the committed total (Amazon's own schedule: years 2-5 average $12.0B a year of $164.9B,
   see LEASE_PAYMENT_SHARE) x AI share / margin.

What it is compared with (reported revenue, annual):
- cloud segment revenue, trailing twelve months: Microsoft Cloud, Google Cloud, AWS, Oracle Cloud
  Infrastructure (XBRL segment facts from each filing);
- the same, and Meta's total revenue, as revenue ADDED since 2022: the generous comparison, crediting
  all cloud growth and all of Meta's growth to AI (Meta has no cloud; its AI pays back through ads);
- AI revenue run-rates the companies disclosed in 8-K earnings releases (quotes checked against the
  cached exhibit);
- AI labs' run-rates (data/reference/ai_lab_revenue.csv, reported, not filed). Lab revenue is not
  additive to cloud revenue: much of it is spent on the hyperscalers' clouds.

Outputs: data/processed/required_revenue_quarterly.csv (every scenario, every quarter),
required_revenue_latest.csv (grid at the latest quarter with layers), cloud_revenue_quarterly.csv,
data/reference/ai_revenue_disclosed.csv, report/data/required_revenue_inputs.json (calculator).
"""
from __future__ import annotations

import itertools
import json
import re
from dataclasses import dataclass

import numpy as np
import pandas as pd

from acb.build.standardise_tags import calendar_quarter, quarters_from_durations
from acb.config import INTERIM, PROCESSED, REFERENCE, ROOT
from acb.ingest import sec_client
from acb.ingest.filing_text import html_to_text
from acb.ingest.sec_client import SEC_CACHE

HYPERSCALERS = ("MSFT", "GOOGL", "AMZN", "META", "ORCL")
LEASE_FLOW = "fin_lease_rou_added"  # P23: leased assets count when taken on (was fin_lease_principal)
NEOCLOUDS = ("CRWV", "NBIS")
BASE_YEAR = 2022
FIRST_QUARTER = "2019Q1"
TTM_END = "2026Q3"

LIVES = (3, 4, 5, 6)
SPREADS = (0.02, 0.04, 0.06)
MARGINS = (0.35, 0.50, 0.65)
AI_SHARES = (0.50, 0.75, 1.00)
SHORT_SHARE = 0.50  # servers and network gear, recovered over `life`
LONG_LIFE = 20  # buildings, power and land
TAX = 0.21
CENTRAL = dict(life=5, spread=0.04, margin=0.50, ai_share=0.75)
# Calculator presets (decided 2026-12-12; central case revised 2026-12-14). Capex growth is a separate control and
# starts at 0% in every preset.
PRESETS = {
    "Central case": CENTRAL,
    "Company guidance": dict(life=6, spread=0.02, margin=0.55, ai_share=0.75),
    "Telecom-like": dict(life=4, spread=0.06, margin=0.35, ai_share=1.00),
    "Bear": dict(life=3, spread=0.06, margin=0.25, ai_share=1.00),
    "Bull": dict(life=6, spread=0.02, margin=0.65, ai_share=0.50),
}
PROJECT_TO = "2028Q4"

# Amazon 10-Q (Sep 2026) contractual-obligations table: leases not yet commenced $2,590M (rest of 2026),
# $12,448M, $11,477M, $12,193M, $11,385M (2027-2030), $114,829M thereafter, $164,922M in total.
LEASE_PAYMENT_SHARE = (12_448 + 11_477 + 12_193 + 11_385) / 4 / 164_922  # 7.2% a year
LEASE_SOURCE = ("Amazon 10-Q for the quarter to 30 Sep 2026, contractual obligations table, row 'Leases not yet"
                " commenced'")

# Cloud segment revenue: (ticker, dimension member) in the XBRL instances.
CLOUD_SEGMENTS = {
    "MSFT": ("Microsoft Cloud", "msft:ProductsOrServicesSecondaryCategorizationAxis=msft:MicrosoftCloudMember"),
    "GOOGL": ("Google Cloud", "us-gaap:StatementBusinessSegmentsAxis=goog:GoogleCloudMember"),
    "AMZN": ("AWS", "us-gaap:StatementBusinessSegmentsAxis=amzn:AmazonWebServicesSegmentMember"),
    "ORCL": ("Oracle Cloud Infrastructure", "srt:ProductOrServiceAxis=orcl:CloudInfrastructureMember"),
}
REVENUE_TAG = "RevenueFromContractWithCustomerExcludingAssessedTax"


@dataclass(frozen=True)
class Disclosed:
    ticker: str
    quarter: str  # calendar quarter the run-rate describes
    run_rate_musd: float
    quote: str
    url: str
    note: str


DISCLOSED = [
    Disclosed("MSFT", "2024Q4", 13_000,
              "our AI business has surpassed an annual revenue run rate of $13 billion, up 175% year-over-year",
              "https://www.sec.gov/Archives/edgar/data/789019/000095017025010484/msft-ex99_1.htm",
              "8-K Ex. 99.1, press release for the quarter to 31 Dec 2024 (filed 2025-01-29), CEO quote"),
    Disclosed("MSFT", "2026Q1", 37_000,
              "Our AI business surpassed an annual revenue run rate of $37 billion, up 123% year-over-year",
              "https://www.sec.gov/Archives/edgar/data/789019/000119312526191457/msft-ex99_1.htm",
              "8-K Ex. 99.1, press release for the quarter to 31 Mar 2026 (filed 2026-04-29), CEO quote"),
    Disclosed("AMZN", "2026Q2", 25_000,
              "our AI and Chips businesses each eclipsed run rates of more than $25 billion",
              "https://www.sec.gov/Archives/edgar/data/1018724/000101872426000024/amzn-20260630xex991.htm",
              "8-K Ex. 99.1, press release for the quarter to 30 Jun 2026 (filed 2026-07-30), CEO quote; AWS AI"
              " business only (the chips business is counted separately and not included)"),
]


# ---------------------------------------------------------------- the formula
def crf(rate: float | np.ndarray, life: float | np.ndarray) -> float | np.ndarray:
    """Capital recovery factor: the level annual charge per $1 of capital over `life` years at `rate`."""
    rate = np.asarray(rate, dtype=float)
    life = np.asarray(life, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.where(rate == 0, 1 / life, rate / (1 - (1 + rate) ** -life))
    return out.item() if out.ndim == 0 else out


def required_run_rate(ai_capex_q: np.ndarray, life: float, rate: float, margin: float) -> np.ndarray:
    """Annual required revenue at each quarter: charges of all vintages bought in the last `life` years,
    divided by the pre-depreciation margin. `ai_capex_q` is AI capex per quarter (same units out)."""
    n = round(life * 4)
    live = np.convolve(np.asarray(ai_capex_q, dtype=float), np.ones(n))[: len(ai_capex_q)]
    return live * crf(rate, life) / margin


def required(ai_capex_q: np.ndarray, life: float, rate: float, margin: float) -> np.ndarray:
    """The model's requirement: `required_mixed` with the central asset split, long life and tax."""
    return required_mixed(ai_capex_q, rate, margin, short_share=SHORT_SHARE, short_life=life, long_life=LONG_LIFE,
                          tax=TAX)


def required_mixed(ai_capex_q: np.ndarray, rate: float, margin: float, short_share: float = 1.0,
                   short_life: float = 5, long_life: float = 20, tax: float = 0.0,
                   long_lag_q: int = 0) -> np.ndarray:
    """Required revenue with the P23 review refinements (defaults reproduce `required_run_rate`).

    short_share  part of AI capex in servers and network gear, recovered over `short_life`; the rest
                 (buildings, power, land) over `long_life`
    tax          income-tax rate: the levelised charge C is after tax, so pre-tax revenue must cover
                 P = (C - tax x straight-line depreciation) / (1 - tax), i.e. the return part grossed up
    long_lag_q   quarters before long-lived spending starts to need its charge (construction in progress)
    """
    k = np.asarray(ai_capex_q, dtype=float)

    def part(share: float, life: float, lag: int) -> np.ndarray:
        x = k * share
        if lag:
            x = np.concatenate([np.zeros(lag), x[:-lag]])
        n = round(life * 4)
        live = np.convolve(x, np.ones(n))[: len(x)]
        c = crf(rate, life)
        return live * (c - tax / life) / (1 - tax)

    pre_margin = part(short_share, short_life, 0)
    if short_share < 1:
        pre_margin = pre_margin + part(1 - short_share, long_life, long_lag_q)
    return pre_margin / margin


# ---------------------------------------------------------------- inputs
def _quarters() -> pd.PeriodIndex:
    return pd.period_range(FIRST_QUARTER, TTM_END, freq="Q")


def capex_quarterly() -> pd.DataFrame:
    """Capex incl. finance-lease assets taken on per company and calendar quarter (US$M), hyperscalers and
    neoclouds. Neocloud years with only an annual figure (CoreWeave 2023, from its S-1) are spread evenly."""
    q = pd.read_parquet(PROCESSED / "panel_quarterly.parquet")
    a = pd.read_parquet(PROCESSED / "panel_annual.parquet")
    tick = HYPERSCALERS + NEOCLOUDS
    q = q[q.ticker.isin(tick) & q.concept.isin(["capex", LEASE_FLOW])]
    w = q.pivot_table(index=["ticker", "cal_period"], columns="concept", values="value_musd")
    w = w.reindex(columns=["capex", LEASE_FLOW]).fillna(0.0)
    w = (w.capex + w[LEASE_FLOW]).rename("capex_incl_leases").reset_index()
    rows = []
    for t in NEOCLOUDS:
        have = set(w[w.ticker == t].cal_period.str[:4].astype(int))
        aa = a[(a.ticker == t) & a.concept.isin(["capex", LEASE_FLOW]) & (a.fiscal_year >= 2023)]
        aa = aa.pivot_table(index="fiscal_year", columns="concept", values="value_musd").fillna(0.0)
        for y, r in aa.iterrows():
            if y not in have:
                total = r.get("capex", 0.0) + r.get(LEASE_FLOW, 0.0)
                rows += [dict(ticker=t, cal_period=f"{y}Q{k}", capex_incl_leases=total / 4) for k in range(1, 5)]
    w = pd.concat([w, pd.DataFrame(rows)], ignore_index=True)
    w["quarter"] = pd.PeriodIndex(w.cal_period, freq="Q")
    return w[w.quarter.between(pd.Period(FIRST_QUARTER, "Q"), pd.Period(TTM_END, "Q"))].drop(columns="cal_period")


def _capex_wide() -> pd.DataFrame:
    """Capex incl. finance-lease assets taken on per quarter (US$M), hyperscalers and neoclouds; missing = 0."""
    w = capex_quarterly().pivot_table(index="quarter", columns="ticker", values="capex_incl_leases")
    return w.reindex(_quarters()).fillna(0.0)[list(HYPERSCALERS + NEOCLOUDS)]


def _bases() -> pd.Series:
    """Each hyperscaler's average quarterly capex in the base year (US$M)."""
    w = _capex_wide()
    return w.loc[w.index.year == BASE_YEAR, list(HYPERSCALERS)].mean()


def ai_capex(capex: pd.DataFrame | None = None) -> pd.DataFrame:
    """Quarterly capex above each company's 2022 average quarter (hyperscalers; floor 0), and all neocloud
    capex, at a 100% AI share (scale by the share). Index: quarters; columns: tickers (US$M)."""
    capex = capex_quarterly() if capex is None else capex
    wide = capex.pivot_table(index="quarter", columns="ticker", values="capex_incl_leases").reindex(_quarters())
    out = pd.DataFrame(index=wide.index)
    for t in HYPERSCALERS:
        base = wide.loc[wide.index.year == BASE_YEAR, t].mean()
        out[t] = (wide[t] - base).clip(lower=0).fillna(0.0)
    for t in NEOCLOUDS:
        out[t] = wide[t].fillna(0.0)
    return out


def treasury_latest() -> tuple[float, str]:
    m = pd.read_csv(PROCESSED / "macro_quarterly.csv").dropna(subset=["treasury_10y_pct"])
    r = m[m.quarter <= TTM_END].iloc[-1]
    return float(r.treasury_10y_pct) / 100, str(r.quarter)


def cloud_revenue() -> pd.DataFrame:
    """Discrete calendar quarters of cloud segment revenue (US$M) with TTM, from dimensional XBRL facts.

    Oracle tags OCI revenue on its own only from fiscal 2025 (quarters from Jun 2024) plus the fiscal 2024
    total; fiscal 2024 (Jun 2023-May 2024) is spread evenly over its quarters (flagged `derived`)."""
    f = pd.read_parquet(INTERIM / "facts_long.parquet", columns=["ticker", "tag", "unit", "dims", "start", "end",
                                                                  "val", "accn", "filed"])
    rows = []
    for t, (seg, member) in CLOUD_SEGMENTS.items():
        d = f[(f.ticker == t) & (f.tag == REVENUE_TAG) & (f.unit == "USD") & (f.dims == member)].copy()
        if t == "ORCL":  # facts_long may lack the latest instances: add them straight from the parsed filings
            d = pd.concat([d, _instance_facts(t, member)], ignore_index=True)
        d = d.sort_values("filed").drop_duplicates(["start", "end"], keep="last")
        qd = quarters_from_durations(d)
        if t == "ORCL":
            fy = d[(d.end - d.start).dt.days.between(350, 380) & (d.end == pd.Timestamp("2024-05-31"))]
            if len(fy):
                fy = fy.iloc[0]
                ends = pd.DatetimeIndex(["2023-08-31", "2023-11-30", "2024-02-29", "2024-05-31"])
                starts = pd.DatetimeIndex(["2023-06-01", "2023-09-01", "2023-12-01", "2024-03-01"])
                fill = pd.DataFrame(dict(start=starts, end=ends, val=fy.val / 4, derived=True, accn=fy.accn))
                qd = pd.concat([fill, qd[~qd.end.isin(ends)]], ignore_index=True)
        yr, qt = calendar_quarter(qd.end)
        qd = qd.assign(ticker=t, segment=seg, quarter=pd.PeriodIndex.from_fields(year=yr, quarter=qt, freq="Q"))
        rows.append(qd)
    c = pd.concat(rows, ignore_index=True).sort_values(["ticker", "quarter"])
    c = c.drop_duplicates(["ticker", "quarter"], keep="last")
    c["revenue_musd"] = c.val / 1e6
    c["ttm_musd"] = c.groupby("ticker").revenue_musd.transform(lambda s: s.rolling(4).sum())
    gap = c.groupby("ticker").quarter.diff().map(lambda x: x.n if pd.notna(x) else 1)
    c.loc[gap.groupby(c.ticker).transform(lambda s: s.rolling(4).max()) > 1, "ttm_musd"] = np.nan
    return c[["ticker", "segment", "quarter", "start", "end", "revenue_musd", "ttm_musd", "derived", "accn"]]


def _instance_facts(ticker: str, member: str) -> pd.DataFrame:
    from acb.ingest.xbrl_instance import INSTANCES
    frames = [pd.read_parquet(p) for p in (INSTANCES / ticker).glob("*.parquet")]
    d = pd.concat(frames, ignore_index=True)
    d = d[(d.tag == REVENUE_TAG) & (d.dims == member) & (d.unit == "USD")]
    return d.assign(start=pd.to_datetime(d.start), end=pd.to_datetime(d.end), filed=pd.to_datetime(d.filed),
                    val=d.val.astype(float))[["ticker", "tag", "unit", "dims", "start", "end", "val", "accn", "filed"]]


def meta_revenue_ttm() -> pd.Series:
    q = pd.read_parquet(PROCESSED / "panel_quarterly.parquet")
    m = q[(q.ticker == "META") & (q.concept == "revenue")].copy()
    m["quarter"] = pd.PeriodIndex(m.cal_period, freq="Q")
    return m.set_index("quarter").value_musd.sort_index().rolling(4).sum()


def comparators() -> pd.DataFrame:
    """Reported annual revenue to set against the requirement, per quarter (US$M):
    cloud_ttm (the four cloud segments, TTM), added_since_2022 (cloud TTM minus calendar 2022, plus Meta's
    TTM revenue minus 2022; Oracle's baseline is its earliest OCI year, fiscal 2024, so its growth is
    understated by a few $B)."""
    c = cloud_revenue()
    w = c.pivot_table(index="quarter", columns="ticker", values="ttm_musd").reindex(_quarters())
    base = {}
    for t in CLOUD_SEGMENTS:
        y = c[(c.ticker == t) & (c.quarter.dt.year == BASE_YEAR)]
        base[t] = y.revenue_musd.sum() if len(y) == 4 else w[t].dropna().iloc[0]
    meta = meta_revenue_ttm().reindex(_quarters())
    meta_base = meta.loc[pd.Period(f"{BASE_YEAR}Q4", "Q")]
    out = pd.DataFrame(index=w.index)
    out["cloud_ttm"] = w[["MSFT", "GOOGL", "AMZN"]].sum(axis=1, min_count=3) + w["ORCL"].fillna(0)
    added = sum(w[t] - base[t] for t in ("MSFT", "GOOGL", "AMZN")) + (w["ORCL"] - base["ORCL"]).fillna(0)
    out["cloud_added_since_2022"] = added
    out["meta_added_since_2022"] = meta - meta_base
    out["added_since_2022"] = added + out.meta_added_since_2022
    out.loc[out.index.year < BASE_YEAR + 1, ["cloud_added_since_2022", "meta_added_since_2022",
                                             "added_since_2022"]] = np.nan
    for t in CLOUD_SEGMENTS:
        out[f"cloud_ttm_{t}"] = w[t]
    return out


# ---------------------------------------------------------------- disclosed AI run-rates
def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("’", "'").replace("“", '"').replace("”", '"')).strip().lower()


def _exhibit_text(url: str) -> str:
    parts = url.split("/")
    cache = SEC_CACHE / "exhibits" / parts[-3] / f"{parts[-2]}_{parts[-1]}"
    return html_to_text(sec_client.fetch(url, cache))


def verify_disclosed() -> list[str]:
    problems = []
    for d in DISCLOSED:
        if _norm(d.quote) not in _norm(_exhibit_text(d.url)):
            problems.append(f"{d.ticker} {d.quarter}: quote not found in {d.url}")
    return problems


def disclosed_table() -> pd.DataFrame:
    return pd.DataFrame([dict(ticker=d.ticker, quarter=d.quarter, ai_run_rate_musd=d.run_rate_musd,
                              disclosure="filing (8-K exhibit)", quote=d.quote, source_url=d.url,
                              source_note=d.note) for d in DISCLOSED])


# ---------------------------------------------------------------- scenarios
def grid() -> list[dict]:
    return [dict(life=L, spread=s, margin=m, ai_share=a)
            for L, s, m, a in itertools.product(LIVES, SPREADS, MARGINS, AI_SHARES)]


def scenarios(ai: pd.DataFrame | None = None, treasury: float | None = None) -> pd.DataFrame:
    """Required revenue (US$M, annual run-rate) for every scenario and quarter: hyperscalers and neoclouds."""
    ai = ai_capex() if ai is None else ai
    treasury = treasury_latest()[0] if treasury is None else treasury
    hyp = ai[list(HYPERSCALERS)].sum(axis=1).to_numpy()
    neo = ai[list(NEOCLOUDS)].sum(axis=1).to_numpy()
    rows = []
    for g in grid():
        r = treasury + g["spread"]
        rows.append(pd.DataFrame(dict(
            quarter=ai.index.astype(str), **g, cost_of_capital=r, crf=crf(r, g["life"]),
            ai_capex_q_musd=hyp * g["ai_share"],
            required_hyperscalers_musd=required(hyp * g["ai_share"], g["life"], r, g["margin"]),
            required_neoclouds_musd=required(neo, g["life"], r, g["margin"]),
        )))
    out = pd.concat(rows, ignore_index=True)
    out["is_central"] = np.logical_and.reduce([out[k] == v for k, v in CENTRAL.items()])
    return out


def leases_layer() -> pd.DataFrame:
    """Leases signed but not yet commenced at the latest date (P10), with the annual payment they imply."""
    c = pd.read_csv(REFERENCE / "commitments_latest.csv")
    c = c[c.ticker.isin(HYPERSCALERS + NEOCLOUDS)][["ticker", "leases_not_commenced", "as_of"]].dropna()
    c["annual_payment_musd"] = c.leases_not_commenced * LEASE_PAYMENT_SHARE
    return c


def latest_table(s: pd.DataFrame, comp: pd.DataFrame) -> pd.DataFrame:
    """Every scenario at the latest quarter, with layers, against the comparators."""
    last = s[s.quarter == TTM_END].copy()
    lease = leases_layer()
    hyp_lease = lease[lease.ticker.isin(HYPERSCALERS)].annual_payment_musd.sum()
    neo_lease = lease[lease.ticker.isin(NEOCLOUDS)].annual_payment_musd.sum()
    last["required_leases_musd"] = (hyp_lease * last.ai_share + neo_lease) / last.margin
    last["required_all_layers_musd"] = (last.required_hyperscalers_musd + last.required_neoclouds_musd
                                        + last.required_leases_musd)
    cmp_ = comp.loc[pd.Period(TTM_END, "Q")]
    for k in ("cloud_ttm", "added_since_2022"):
        last[k + "_musd"] = cmp_[k]
        last[f"hyperscalers_to_{k}"] = last.required_hyperscalers_musd / cmp_[k]
    return last


def calculator_inputs(s: pd.DataFrame, comp: pd.DataFrame, treasury: float, tq: str) -> dict:
    ai = ai_capex()
    lease = leases_layer()
    return {
        "note": "Inputs for the P20 scenario calculator. US$ millions. See docs/p17_required_revenue.md.",
        "formula": "required = [short_share x live charges over the server life L + (1 - short_share) x live"
                   " charges over long_life] / margin; each charge = capex x (CRF(r, life) - tax/life) / (1 - tax);"
                   " CRF(r, L) = r / (1 - (1 + r)^-L); r = treasury_10y + spread",
        "short_share": SHORT_SHARE, "long_life": LONG_LIFE, "tax": TAX,
        "treasury_10y": round(treasury, 5), "treasury_quarter": tq, "ttm_end": TTM_END, "base_year": BASE_YEAR,
        "grid": {"life": list(LIVES), "spread": list(SPREADS), "margin": list(MARGINS), "ai_share": list(AI_SHARES)},
        "central": CENTRAL,
        "presets": PRESETS, "project_to": PROJECT_TO,
        "quarters": [str(q) for q in ai.index],
        "capex_q": {t: v.round(1).tolist() for t, v in _capex_wide().items()},
        "base_q": {t: round(float(v), 1) for t, v in _bases().items()},
        "ai_capex_above_base_q": {t: ai[t].round(1).tolist() for t in HYPERSCALERS},
        "neocloud_capex_q": {t: ai[t].round(1).tolist() for t in NEOCLOUDS},
        "leases_not_commenced": {r.ticker: float(r.leases_not_commenced) for r in lease.itertuples()},
        "lease_payment_share": round(LEASE_PAYMENT_SHARE, 4), "lease_source": LEASE_SOURCE,
        "comparators": {k: [None if pd.isna(v) else round(float(v), 1) for v in comp[k]]
                        for k in ("cloud_ttm", "cloud_added_since_2022", "meta_added_since_2022", "added_since_2022")},
        "ai_revenue_disclosed": [dict(ticker=d.ticker, quarter=d.quarter, run_rate=d.run_rate_musd, url=d.url)
                                 for d in DISCLOSED],
        "ai_lab_revenue": pd.read_csv(REFERENCE / "ai_lab_revenue.csv")[
            ["party", "as_of", "annualized_revenue_musd", "source_url"]].to_dict("records"),
    }


def build() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    problems = verify_disclosed()
    if problems:
        raise SystemExit("Disclosed AI revenue quotes failed:\n" + "\n".join(problems))
    treasury, tq = treasury_latest()
    s = scenarios(treasury=treasury)
    comp = comparators()
    latest = latest_table(s, comp)
    cloud = cloud_revenue()

    PROCESSED.mkdir(parents=True, exist_ok=True)
    s.round(4).to_csv(PROCESSED / "required_revenue_quarterly.csv", index=False)
    latest.round(4).to_csv(PROCESSED / "required_revenue_latest.csv", index=False)
    cloud.assign(quarter=cloud.quarter.astype(str), revenue_musd=cloud.revenue_musd.round(3),
                 ttm_musd=cloud.ttm_musd.round(3)).to_csv(PROCESSED / "cloud_revenue_quarterly.csv", index=False)
    comp.assign(quarter=comp.index.astype(str)).round(1).to_csv(PROCESSED / "required_revenue_comparators.csv",
                                                                index=False)
    disclosed_table().to_csv(REFERENCE / "ai_revenue_disclosed.csv", index=False)
    out = ROOT / "report" / "data"
    out.mkdir(parents=True, exist_ok=True)
    (out / "required_revenue_inputs.json").write_text(json.dumps(calculator_inputs(s, comp, treasury, tq), indent=1))
    return s, latest, comp


def summary(latest: pd.DataFrame) -> str:
    c = latest[latest.is_central].iloc[0]
    lines = [f"Treasury {c.cost_of_capital - CENTRAL['spread']:.2%}; central case at {TTM_END}:",
             f"  hyperscalers' AI capex -> required {c.required_hyperscalers_musd / 1e3:,.0f}B",
             (f"  + neoclouds {c.required_neoclouds_musd / 1e3:,.0f}B + leases {c.required_leases_musd / 1e3:,.0f}B"
              f" = {c.required_all_layers_musd / 1e3:,.0f}B"),
             f"  cloud TTM {c.cloud_ttm_musd / 1e3:,.0f}B, added since 2022 {c.added_since_2022_musd / 1e3:,.0f}B",
             (f"  grid range (hyperscalers): {latest.required_hyperscalers_musd.min() / 1e3:,.0f}"
              f"-{latest.required_hyperscalers_musd.max() / 1e3:,.0f}B")]
    return "\n".join(lines)


if __name__ == "__main__":
    _, latest, _ = build()
    print(summary(latest))
