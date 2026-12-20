"""P18 analysis QA: re-check every headline finding (P05-P17) before the report is written.

Six checks, each written to data/processed/qa_<name>.csv:

1. claims         every headline number stated in docs/p*.md, recomputed here by an independent route
                  (plain sums over the processed or reference tables, not the model code that produced it)
2. double_counting where the same dollars show up in two places: Nvidia's data-centre revenue is the
                  hyperscalers' capex; CoreWeave's revenue is largely Microsoft's spending; OpenAI's
                  commitments sit inside its suppliers' RPO; the P17 layers
3. fiscal_alignment which fiscal quarter each company contributes to the latest calendar quarter and TTM
4. survivorship   telecom panel membership by year, and the carriers' ratios on a constant set of companies
5. robustness     the hero ratio and the P17 requirement under alternative definitions, leave-one-out
                  company sets, first-reported values, and margins of 55% and 65%
6. data_quality   gaps, duplicates and signs in the quarterly panel

Run: uv run python -m acb.models.qa (after `make build models`). The build fails if a claim does not
recompute within its tolerance.
"""
from __future__ import annotations

import gzip
import re

import numpy as np
import pandas as pd

from acb.build.standardise_tags import calendar_quarter, quarters_from_durations
from acb.companies import COMPANIES
from acb.config import (
    INTERIM,
    PROCESSED,
    REFERENCE,
    TTM_END,
    in_window,
    ttm_month,
    ttm_quarters,
)
from acb.ingest.filing_text import TEXT_CACHE

HYP = ("MSFT", "GOOGL", "AMZN", "META", "ORCL")
NEO = ("CRWV", "NBIS")
TTM = ttm_quarters()
MONTH = ttm_month()
CARRIERS = ("AT&T", "Qwest", "Sprint", "WorldCom")
LEASE = "fin_lease_rou_added"  # P23: capex counts finance-lease assets when taken on (was fin_lease_principal)
CRWV_10K = "0001769628-26-000104"  # CoreWeave 10-K for 2025
CRWV_MSFT_QUOTE = ("We recognized an aggregate of approximately 67% of our revenue from our top customer, Microsoft,"
                   " for the year ended December 31, 2025")


# ---------------------------------------------------------------- shared readers
def _pq() -> pd.DataFrame:
    return pd.read_parquet(PROCESSED / "panel_quarterly.parquet")


def _ttm(tickers, concepts, quarters=TTM) -> pd.Series:
    q = _pq()
    d = q[q.ticker.isin(tickers) & q.concept.isin(concepts) & q.cal_period.isin(quarters)]
    return d.groupby("concept").value_musd.sum().reindex(concepts).fillna(0.0)


def _telecom(basis="as_reported") -> pd.DataFrame:
    """basis 'as_reported', or 'restated_where_available': restated rows replace the as-reported ones."""
    t = pd.read_parquet(PROCESSED / "telecom_annual.parquet")
    if basis == "as_reported":
        return t[t.basis == "as_reported"]
    t = t.assign(rank=(t.basis == "restated").astype(int)).sort_values("rank")
    return t.drop_duplicates(["company", "fiscal_year"], keep="last").drop(columns="rank")


def _carriers_ratio(year, companies=CARRIERS, basis="as_reported", num="capex", den="operating_cash_flow") -> float:
    t = _telecom(basis)
    t = t[t.company.isin(companies) & (t.fiscal_year == year)]
    return t[num].sum() / t[den].sum()


# ---------------------------------------------------------------- 1. claims register
def _recompute_required_central() -> float:
    """Required-revenue central case (P23 method) by a plain loop over quarters (not the model's convolution):
    half of each vintage recovered over 5 years, half over 20, charges grossed up for 21% tax, 50% margin."""
    q = _pq()
    c = q[q.ticker.isin(HYP) & q.concept.isin(["capex", LEASE])]
    total = c.groupby(["cal_period", "ticker"]).value_musd.sum().unstack()
    base = total.loc[total.index.str.startswith("2022")].mean()
    above = (total - base).clip(lower=0).fillna(0).sum(axis=1)
    m = pd.read_csv(PROCESSED / "macro_quarterly.csv").set_index("quarter")
    r = m.loc[TTM_END, "treasury_10y_pct"] / 100 + 0.04
    tax, need = 0.21, 0.0
    periods = [p for p in sorted(total.index) if p <= TTM_END]
    for life, part in ((5, 0.5), (20, 0.5)):
        charge = (r / (1 - (1 + r) ** -life) - tax / life) / (1 - tax)
        need += sum(0.75 * part * above[p] for p in periods[-life * 4:]) * charge
    return need / 0.50


def claims() -> pd.DataFrame:
    rows = []

    def add(prompt, claim, stated, value, tol, unit, doc):
        rows.append(dict(prompt=prompt, claim=claim, stated=stated, recomputed=round(float(value), 4), tolerance=tol,
                         unit=unit, ok=abs(float(value) - stated) <= tol, doc=doc))

    t = _ttm(HYP, ["capex", LEASE, "fin_lease_principal", "ocf", "revenue", "operating_income", "da", "sbc"])
    capex = t.capex + t[LEASE]
    add("P23", f"Hyperscaler capex incl. finance-lease assets taken on ÷ operating cash flow, 12 months to {MONTH}",
        1.00, capex / t.ocf, 0.005, "ratio", "docs/p23_method_changes.md")
    add("P14", "…with finance-lease principal instead (P14-P22 headline)", 0.97,
        (t.capex + t.fin_lease_principal) / t.ocf, 0.005, "ratio", "docs/p14_ratios.md")
    add("P23", "…with operating cash flow less stock pay", 1.15, capex / (t.ocf - t.sbc), 0.005, "ratio",
        "docs/p23_method_changes.md")
    add("P23", f"Hyperscaler capex ÷ EBITDA, 12 months to {MONTH}", 1.02, capex / (t.operating_income + t.da), 0.005,
        "ratio", "docs/p23_method_changes.md")
    tel = _telecom()
    tel = tel[tel.company.isin(CARRIERS)].groupby("fiscal_year")[["capex", "operating_income", "d_and_a"]].sum()
    add("P23", "Telecom carriers' capex ÷ EBITDA, 1999 (same stage)", 0.90,
        tel.loc[1999, "capex"] / (tel.loc[1999, "operating_income"] + tel.loc[1999, "d_and_a"]), 0.005, "ratio",
        "docs/p23_method_changes.md")
    add("P23", "Telecom carriers' capex ÷ EBITDA, 2000", 1.09,
        tel.loc[2000, "capex"] / (tel.loc[2000, "operating_income"] + tel.loc[2000, "d_and_a"]), 0.005, "ratio",
        "docs/p23_method_changes.md")
    add("P14", f"Hyperscaler free cash flow after capex ÷ revenue, 12 months to {MONTH}",
        0.00, (t.ocf - capex) / t.revenue, 0.005, "ratio", "docs/p14_ratios.md")
    add("P15", f"Hyperscaler capex ÷ revenue, 12 months to {MONTH}", 0.38, capex / t.revenue, 0.005, "ratio",
        "docs/p15_hero.md")
    add("P13/P15", "Telecom carriers' capex ÷ operating cash flow, 2000, as reported", 1.41, _carriers_ratio(2000),
        0.005, "ratio", "docs/p13_telecom.md")
    add("P13/P15", "Telecom carriers' capex ÷ operating cash flow, 2000, restated where available", 1.62,
        _carriers_ratio(2000, basis="restated_where_available"), 0.005, "ratio", "docs/p15_hero.md")
    add("P15", "Telecom carriers' capex ÷ revenue, 2000, as reported", 0.28,
        _carriers_ratio(2000, num="capex", den="revenue"), 0.005, "ratio", "docs/p15_hero.md")
    add("P15", "Telecom carriers' capex ÷ operating cash flow, 1999 (year 3)", 1.26, _carriers_ratio(1999), 0.005,
        "ratio", "docs/p15_hero.md")

    c = pd.read_csv(REFERENCE / "commitments_latest.csv").set_index("ticker")
    four = c.loc[["MSFT", "GOOGL", "AMZN", "META"], "leases_not_commenced"].sum()
    add("P10", "Leases signed, not yet commenced: Microsoft + Alphabet + Amazon + Meta (US$B)", 1016, four / 1e3, 0.5,
        "US$B", "docs/p10_commitments.md")
    add("P10", "…plus Oracle and CoreWeave (US$T)", 1.35,
        (four + c.loc[["ORCL", "CRWV"], "leases_not_commenced"].sum()) / 1e6, 0.005, "US$T", "docs/p10_commitments.md")

    b = pd.read_csv(REFERENCE / "bond_issues.csv")
    add("P12", "Bond issues found (count)", 155, len(b), 0, "count", "docs/p12_debt.md")
    add("P12", "Bond issues, total principal (US$B)", 991, b.principal_musd.sum() / 1e3, 0.5, "US$B", "docs/p12_debt.md")
    hb = b[b.ticker.isin(HYP)].groupby("year").principal_musd.sum() / 1e3
    add("P12", "Hyperscaler bonds issued in 2025 (US$B)", 108, hb.get(2025, 0), 0.5, "US$B", "docs/p12_debt.md")
    add("P12", "Hyperscaler bonds issued in 2026 to November (US$B)", 286, hb.get(2026, 0), 0.5, "US$B",
        "docs/p12_debt.md")

    d = pd.read_csv(REFERENCE / "deals.csv")
    oa = d[(d.payer == "OpenAI") & (d.deal_type == "compute_contract")].size_musd.sum()
    add("P11", "OpenAI compute commitments (US$B)", 710, oa / 1e3, 0.5, "US$B", "docs/p11_deals.md")
    add("P11", "…as a multiple of OpenAI's end-2025 run rate ($20B)", 35, oa / 20_000, 0.6, "×", "docs/p11_deals.md")

    q = pd.read_csv(PROCESSED / "depreciation_sensitivity_quarterly.csv")
    boost = q[q.ticker.isin(HYP) & q.quarter.isin(TTM)].eval("dep_old - dep_actual").sum()
    add("P16/P23", f"Longer server lives raised hyperscaler operating income, 12 months to {MONTH} (US$B)", 35.8,
        boost / 1e3, 0.05, "US$B", "docs/p16_depreciation.md")

    m = pd.read_csv(PROCESSED / "macro_quarterly.csv").set_index("quarter")
    add("P07", "Computers & peripherals investment ÷ GDP, 2026Q3", 0.0155,
        m.loc["2026Q3", "computers_and_peripherals"] / m.loc["2026Q3", "gdp"], 0.00005, "ratio", "CLAUDE.md P07")
    add("P07", "Communication equipment investment ÷ GDP, 2000Q4 (telecom peak)", 0.0124,
        m.loc["2000Q4", "communication_equipment"] / m.loc["2000Q4", "gdp"], 0.00005, "ratio", "CLAUDE.md P07")
    cc = m["computers_and_peripherals"] + m["communication_equipment"]
    add("P23", "Computers + communication equipment ÷ GDP, 2026Q3 (like-for-like)", 0.0222,
        cc["2026Q3"] / m.loc["2026Q3", "gdp"], 0.00005, "ratio", "docs/p23_feedback.csv")
    add("P23", "Computers + communication equipment ÷ GDP, 2000Q4 (like-for-like)", 0.0224,
        cc["2000Q4"] / m.loc["2000Q4", "gdp"], 0.00005, "ratio", "docs/p23_feedback.csv")

    add("P17/P23", f"Required AI revenue, central case, 12 months to {MONTH} (US$B)", 259,
        _recompute_required_central() / 1e3, 0.5, "US$B", "docs/p17_required_revenue.md")
    k = pd.read_csv(PROCESSED / "cloud_revenue_quarterly.csv")
    cloud = k[k.quarter.isin(TTM)].revenue_musd.sum() / 1e3
    add("P17", f"Cloud revenue (Microsoft Cloud, Google Cloud, AWS, OCI), 12 months to {MONTH} (US$B)", 506, cloud,
        0.5, "US$B", "docs/p17_required_revenue.md")
    # P23 follow-ups (models/followups.py), recomputed from the quarterly panel by plain sums.
    n = _ttm(["CRWV", "NBIS"], ["capex", LEASE, "operating_income", "da"])
    add("P23+", f"Neocloud capex ÷ EBITDA, 12 months to {MONTH}", 8.05,
        (n.capex + n[LEASE]) / (n.operating_income + n.da), 0.05, "ratio", "docs/p23_followups.md")
    q = _pq()
    hq = q[q.ticker.isin(HYP)]
    cx = hq[hq.concept.isin(["capex", LEASE]) & (hq.cal_period >= "2023Q1") & (hq.cal_period <= TTM_END)]
    e22 = hq[hq.concept.isin(["operating_income", "da"]) & hq.cal_period.str.startswith("2022")].value_musd.sum()
    e_now = t.operating_income + t.da
    add("P23+", "Hyperscaler EBITDA added since 2022 ÷ capex since 2023", 0.29, (e_now - e22) / cx.value_musd.sum(),
        0.005, "ratio", "docs/p23_followups.md")
    for tick, stated in (("ORCL", 6.65), ("CRWV", 2.46)):
        o = _ttm([tick], ["operating_income", "da", "interest_expense"])
        add("P23+", f"{tick} EBITDA ÷ interest expense, 12 months to {MONTH}", stated,
            (o.operating_income + o.da) / o.interest_expense, 0.05, "×", "docs/p23_followups.md")
    # S1: GPU rental list prices (archived price pages)
    g = gpu_price_changes()
    h = g[g.gpu == "H100 SXM"]
    add("S1", "H100 rental price change over the latest 12 months, lowest of 3 clouds", 0.31, h.chg_1y.min(), 0.005,
        "ratio", "docs/s1_gpu_prices.md")
    add("S1", "H100 rental price change over the latest 12 months, highest of 3 clouds", 0.47, h.chg_1y.max(), 0.005,
        "ratio", "docs/s1_gpu_prices.md")
    a = g[g.gpu == "A100 80GB"]
    add("S1", "A100 latest rental price vs its first archived price, lowest of 3 clouds", 0.16, a.vs_first.min(),
        0.005, "ratio", "docs/s1_gpu_prices.md")
    add("S1", "CoreWeave H100 on-demand price per GPU-hour, latest (US$)", 8.07,
        h[h.provider == "CoreWeave"]["last"].iloc[0], 0.005, "US$", "docs/s1_gpu_prices.md")
    # S2: written capex guidance vs capex reported so far
    cg = capex_guidance_checks()
    add("S2", "Meta: capex a quarter needed for the rest of 2026 to reach its guidance midpoint, vs Q3 2026", 0.55,
        cg["meta_needed_vs_latest"], 0.005, "ratio", "docs/s2_capex_tracker.md")
    add("S2", "Meta: guidance updates in 2024-2026 that raised the midpoint (of 10)", 10, cg["meta_raised"], 0,
        "count", "docs/s2_capex_tracker.md")
    add("S2", "Meta 2025 capex incl. finance-lease principal (US$B; release prints $72.22B)", 72.22,
        cg["meta_2025_actual"], 0.01, "US$B", "docs/s2_capex_tracker.md")
    # S3: the AI labs (Anthropic and SpaceX filings; OpenAI announcements, press and suppliers' filings)
    lab = ai_lab_checks()
    add("S3", "Anthropic: compute commitments ÷ annualised Q3 2026 revenue", 13.3, lab["ant_commit_x_rev"], 0.05, "×",
        "docs/s3_ai_labs.md")
    add("S3", "xAI (SpaceX AI segment): capex ÷ revenue, Jan-Sep 2026", 3.7, lab["xai_capex_x_rev"], 0.05, "×",
        "docs/s3_ai_labs.md")
    add("S3", "OpenAI: compute commitments disclosed in its suppliers' filings (US$B)", 410, lab["oai_filed_busd"], 0.5,
        "US$B", "docs/s3_ai_labs.md")
    add("S3", "SpaceX's largest AI customer: share of its AI-segment revenue, Q3 2026", 0.67, lab["xai_top_customer"],
        0.005, "ratio", "docs/s3_ai_labs.md")
    return pd.DataFrame(rows)


def capex_guidance_checks() -> dict[str, float]:
    """S2, recomputed from the cited guidance table and the quarterly panel, not from capex_tracker.csv."""
    g = pd.read_csv(REFERENCE / "capex_guidance.csv").sort_values(["ticker", "fiscal_year", "filed"])
    q = pd.read_parquet(PROCESSED / "panel_quarterly.parquet")
    q = q[q.concept.isin(["capex", "fin_lease_principal"])].pivot_table(
        index=["ticker", "end"], columns="concept", values="value_musd").reset_index()
    meta = q[(q.ticker == "META") & (q.end.dt.year == 2026)]
    meta_ytd = (meta.capex + meta.fin_lease_principal).sum() / 1e3
    last_q = (meta.capex + meta.fin_lease_principal).iloc[-1] / 1e3
    mg = g[(g.ticker == "META") & (g.fiscal_year == 2026)].iloc[-1]
    rest = 4 - len(meta)
    m = g[(g.ticker == "META") & (g.fiscal_year >= 2024)]
    upd = m.groupby("fiscal_year").mid_busd.diff().dropna()
    needed = ((mg.low_busd + mg.high_busd) / 2 - meta_ytd) / rest / last_q - 1 if rest else float("nan")
    return {"meta_needed_vs_latest": needed,
            "meta_updates": len(upd), "meta_raised": int((upd > 0).sum()), "statements": len(g),
            "meta_2025_actual": float(q[(q.ticker == "META") & (q.end.dt.year == 2025)]
                                      [["capex", "fin_lease_principal"]].sum().sum() / 1e3)}


def ai_lab_checks() -> dict[str, float]:
    """S3, recomputed from the cited financials table and deals.csv, not from ai_labs_summary.csv."""
    f = pd.read_csv(REFERENCE / "ai_lab_financials.csv")

    def v(lab: str, metric: str, period: str) -> float:
        return float(f[(f.lab == lab) & (f.metric == metric) & (f.period == period)].value_musd.iloc[0])

    d = pd.read_csv(REFERENCE / "deals.csv")
    oai = d[(d.payer == "OpenAI") & (d.deal_type == "compute_contract") & (d.disclosure == "disclosed in filing")]
    spacex_q3 = 14_575  # SpaceX consolidated revenue, Q3 2026 (10-Q segment table, the same row as the AI segment's)
    return {"ant_commit_x_rev": v("Anthropic", "commitments_total", "2026-09-30") / (v("Anthropic", "revenue", "2026Q3") * 4),
            "xai_capex_x_rev": v("xAI", "capex", "9M2026") / v("xAI", "revenue", "9M2026"),
            "oai_filed_busd": oai.size_musd.sum() / 1e3,
            "xai_top_customer": v("xAI", "customer_revenue_share", "2026Q3") / 100 * spacex_q3
            / v("xAI", "revenue", "2026Q3")}


def gpu_price_changes() -> pd.DataFrame:
    """Per GPU and cloud: first, lowest, a-year-earlier and latest list price, and the changes (S1)."""
    d = pd.read_csv(REFERENCE / "gpu_rental_prices.csv")
    rows = []
    for (gpu, prov), x in d.groupby(["gpu", "provider"]):
        x = x.sort_values("month").set_index("month").usd_per_gpu_hour
        last = x.index[-1]
        prior = x[x.index <= f"{int(last[:4]) - 1}{last[4:]}"]
        rows.append(dict(gpu=gpu, provider=prov, first_month=x.index[0], first=x.iloc[0], low=x.min(),
                         year_ago_month=prior.index[-1] if len(prior) else None,
                         year_ago=prior.iloc[-1] if len(prior) else float("nan"), last_month=last, last=x.iloc[-1]))
    r = pd.DataFrame(rows)
    r["chg_1y"], r["vs_first"] = r["last"] / r.year_ago - 1, r["last"] / r["first"] - 1
    return r


# ---------------------------------------------------------------- 2. double counting
def nvidia_data_center_ttm() -> tuple[float, str, str]:
    """Nvidia's last four quarters of data-centre revenue inside the window, the months they cover, and the
    calendar quarter the last one maps to (end - 45 days, the panel's rule)."""
    f = pd.read_parquet(INTERIM / "facts_long.parquet", columns=["ticker", "tag", "unit", "dims", "start", "end",
                                                                  "val", "accn", "filed"])
    d = f[(f.ticker == "NVDA") & f.tag.isin(["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax"])
          & f.dims.fillna("").str.contains(r"(?i)ProductOrServiceAxis=nvda:Data ?center", regex=True)]
    d = d.sort_values("filed").drop_duplicates(["start", "end"], keep="last")
    qd = quarters_from_durations(d)
    qd = qd[in_window(qd.end)].sort_values("end").tail(4)
    last = (qd.end.iloc[-1] - pd.Timedelta(days=45)).to_period("Q")
    return float(qd.val.sum() / 1e6), f"{qd.end.iloc[0]:%b %Y}–{qd.end.iloc[-1]:%b %Y}", str(last)


def double_counting() -> pd.DataFrame:
    rows = []
    # 1. Nvidia data-centre revenue vs its customers' capex
    dc, window, nv_end = nvidia_data_center_ttm()
    nv_q = ttm_quarters(nv_end)  # the calendar quarters Nvidia's four quarters map to
    t = _ttm(HYP + NEO, ["capex", LEASE], nv_q)
    cap = t.sum()
    rows.append(dict(
        check="Nvidia data-centre revenue vs hyperscaler + neocloud capex",
        a_label=f"Nvidia data-centre revenue ({window})", a_musd=dc,
        b_label="Hyperscaler + neocloud capex incl. finance leases, same calendar quarters", b_musd=cap,
        ratio=dc / cap,
        handling="Never added together. Nvidia appears only in the 'Chip & server vendors' group and its own capex;"
                 " no total in the report sums supplier revenue with buyer capex. The ratio shows how much of the"
                 " capex is GPUs and networking bought from one supplier (Nvidia also sells to other buyers).",
        status="no double count"))
    # 2. CoreWeave's revenue from Microsoft
    txt = gzip.decompress((TEXT_CACHE / "CRWV" / f"{CRWV_10K}.txt.gz").read_bytes()).decode("utf-8")
    found = re.sub(r"\s+", " ", CRWV_MSFT_QUOTE) in re.sub(r"\s+", " ", txt)
    a = pd.read_parquet(PROCESSED / "panel_annual.parquet")
    crwv_rev = a[(a.ticker == "CRWV") & (a.concept == "revenue") & (a.fiscal_year == 2025)].value_musd.iloc[0]
    crwv_cap = a[(a.ticker == "CRWV") & (a.concept == "capex") & (a.fiscal_year == 2025)].value_musd.iloc[0]
    rows.append(dict(
        check="CoreWeave revenue paid by Microsoft (2025)",
        a_label="67% of CoreWeave's 2025 revenue (CoreWeave 10-K, quote checked)" if found else "QUOTE NOT FOUND",
        a_musd=0.67 * crwv_rev, b_label="CoreWeave 2025 cash capex", b_musd=crwv_cap, ratio=0.67 * crwv_rev / crwv_cap,
        handling="Microsoft's payments are its operating costs, not its capex, so capex totals do not count the same"
                 " servers twice. But Microsoft resells the capacity: in P17 the neocloud layer and Microsoft Cloud"
                 " revenue describe the same machines, so the layers are shown separately and not netted.",
        status="overlap disclosed (P17 layers)" if found else "check failed"))
    # 3. OpenAI commitments inside suppliers' RPO
    d = pd.read_csv(REFERENCE / "deals.csv")
    oa = d[(d.payer == "OpenAI") & (d.deal_type == "compute_contract")]
    payees = {"Microsoft": "MSFT", "Oracle": "ORCL", "Amazon": "AMZN", "CoreWeave": "CRWV"}
    c = pd.read_csv(REFERENCE / "commitments_latest.csv").set_index("ticker")
    rpo = c.loc[list(payees.values()), "rpo"].sum()
    rows.append(dict(
        check="OpenAI's compute commitments inside its suppliers' RPO",
        a_label="OpenAI commitments to Microsoft, Oracle, Amazon, CoreWeave", a_musd=oa.size_musd.sum(),
        b_label="Those four suppliers' RPO (latest)", b_musd=rpo, ratio=oa.size_musd.sum() / rpo,
        handling="Shown side by side (P10, P11), never summed. About this share of the suppliers' contracted backlog"
                 " depends on one customer whose run rate is $20B; terms differ and RPO excludes some cancellable"
                 " amounts, so the share is indicative.",
        status="no double count; concentration noted"))
    # 4. P17 layers
    latest = pd.read_csv(PROCESSED / "required_revenue_latest.csv")
    cen = latest[latest.is_central].iloc[0]
    rows.append(dict(
        check="P17 layers: hyperscalers + neoclouds + leases not yet started",
        a_label="Neocloud + lease layers (central)", a_musd=cen.required_neoclouds_musd + cen.required_leases_musd,
        b_label="Hyperscaler layer (central)", b_musd=cen.required_hyperscalers_musd,
        ratio=(cen.required_neoclouds_musd + cen.required_leases_musd) / cen.required_hyperscalers_musd,
        handling="Headline uses the hyperscaler layer only. Neocloud capacity is rented by hyperscalers and labs, and"
                 " leases not yet started may include neocloud capacity, so the three-layer total is an upper reading."
                 " When leases start, finance-lease assets enter capex_incl_leases as they are taken on: the quarterly"
                 " refresh must drop them from the lease layer to avoid counting them twice.",
        status="headline excludes overlap"))
    # 5. Finance-lease principal: capex incl. leases vs leases also counted as debt
    rows.append(dict(
        check="Finance leases in both capex (headline) and debt",
        a_label=f"Hyperscaler finance-lease assets taken on, 12 months to {MONTH}",
        a_musd=_ttm(HYP, [LEASE]).sum(), b_label="Hyperscaler cash capex, same period",
        b_musd=_ttm(HYP, ["capex"]).sum(), ratio=_ttm(HYP, [LEASE]).sum() / _ttm(HYP, ["capex"]).sum(),
        handling="Different measures, not added: capex_incl_leases counts leased assets when taken on (a flow); the"
                 " lease-adjusted leverage (P23) adds the lease liability (a stock) to net debt. The headline net debt"
                 " excludes lease liabilities. No ratio adds a lease's flow to its stock.",
        status="no double count"))
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- 3. fiscal alignment
def fiscal_alignment() -> pd.DataFrame:
    q = _pq()
    q = q[q.concept == "capex"].copy()
    q["end"] = pd.to_datetime(q.end)
    rows = []
    for t, g in q.groupby("ticker"):
        g = g.sort_values("end")
        last = g.iloc[-1]
        cal_end = pd.Period(last.cal_period, "Q").end_time.normalize()
        periods = pd.PeriodIndex(g.cal_period, freq="Q")
        steps = np.diff(periods.asi8)
        fye = COMPANIES[t][2]
        yr, qt = calendar_quarter(g.end)
        consistent = (yr.astype(str) + "Q" + qt.astype(str) == g.cal_period).all()
        rows.append(dict(
            ticker=t, company=COMPANIES[t][0], fiscal_year_end_month=fye, latest_fiscal_quarter_end=f"{last.end:%Y-%m-%d}",
            latest_calendar_quarter=last.cal_period, days_before_calendar_quarter_end=(cal_end - last.end).days,
            quarters=len(g), duplicate_calendar_quarters=int((steps == 0).sum()), gaps=int((steps > 1).sum()),
            mapping_rule_holds=bool(consistent),
            in_2026_ttm=all(p in set(g.cal_period) for p in TTM)))
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- 4. survivorship
def survivorship() -> pd.DataFrame:
    t = _telecom()
    rows = []
    for g, d in t.groupby("group"):
        for y, dy in d.groupby("fiscal_year"):
            rows.append(dict(group=g, year=y, n_companies=dy.company.nunique(),
                             companies=", ".join(sorted(dy.company)),
                             capex_to_ocf=dy.capex.sum() / dy.operating_cash_flow.sum() if dy.operating_cash_flow.sum() > 0 else np.nan,
                             capex_to_revenue=dy.capex.sum() / dy.revenue.sum()))
    # constant-membership variants for the hero comparison group
    for label, comp in (("Carriers, constant 3 (AT&T, Sprint, WorldCom: all years)", ("AT&T", "Sprint", "WorldCom")),
                        ("Carriers without WorldCom", ("AT&T", "Qwest", "Sprint")),
                        ("Carriers that survived intact (AT&T, Sprint)", ("AT&T", "Sprint"))):
        for y in range(1995, 2003):
            rows.append(dict(group=label, year=y, n_companies=len(comp), companies=", ".join(comp),
                             capex_to_ocf=_carriers_ratio(y, comp),
                             capex_to_revenue=_carriers_ratio(y, comp, num="capex", den="revenue")))
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- 5. robustness
def stock_comp_ttm(tickers=HYP, quarters=TTM) -> float:
    """Stock-based compensation added back in operating cash flow (US$M), from each cash-flow statement."""
    f = pd.read_parquet(INTERIM / "facts_long.parquet", columns=["ticker", "tag", "unit", "dims", "start", "end", "val",
                                                                  "accn", "filed"])
    total = 0.0
    for t in tickers:
        d = f[(f.ticker == t) & (f.tag == "ShareBasedCompensation") & (f.unit == "USD") & (f.dims.fillna("") == "")]
        d = d.sort_values("filed").drop_duplicates(["start", "end"], keep="last")
        qd = quarters_from_durations(d)
        y, qq = calendar_quarter(qd.end)
        p = y.astype(str) + "Q" + qq.astype(str)
        sel = qd[p.isin(quarters).to_numpy()]
        if len(sel) != len(quarters):
            raise ValueError(f"{t}: stock compensation quarters incomplete")
        total += sel.val.sum() / 1e6
    return total


def _hyp_ratio(tickers=HYP, lease=LEASE, quarters=TTM) -> float:
    """Capex (+ the lease measure, None = cash only) ÷ OCF."""
    t = _ttm(tickers, ["capex", "ocf", *([lease] if lease else [])], quarters)
    return (t.capex + (t[lease] if lease else 0)) / t.ocf


def first_vs_latest() -> pd.DataFrame:
    """Hyperscaler capex ÷ OCF and capex ÷ revenue by fiscal year, from latest-filed vs first-reported values."""
    a = pd.read_parquet(PROCESSED / "panel_annual.parquet")
    a = a[a.ticker.isin(HYP) & a.fiscal_year.between(2015, 2025)
          & a.concept.isin(["capex", LEASE, "ocf", "revenue"])]
    rows = []
    for y, g in a.groupby("fiscal_year"):
        lat = g.groupby("concept").value_musd.sum()
        fst = g.groupby("concept").value_first_musd.sum()
        cap_l = lat.capex + lat.get(LEASE, 0)
        cap_f = fst.capex + fst.get(LEASE, 0)
        rows.append(dict(fiscal_year=y, capex_to_ocf_latest=cap_l / lat.ocf, capex_to_ocf_first=cap_f / fst.ocf,
                         capex_to_revenue_latest=cap_l / lat.revenue, capex_to_revenue_first=cap_f / fst.revenue))
    d = pd.DataFrame(rows)
    d["ocf_ratio_change_pts"] = (d.capex_to_ocf_latest - d.capex_to_ocf_first) * 100
    d["revenue_ratio_change_pts"] = (d.capex_to_revenue_latest - d.capex_to_revenue_first) * 100
    return d


def _required(life=5, spread=0.04, margin=0.50, share=0.75, base_year=2022, simple=False, short_share=None,
              tax=None) -> float:
    from acb.models.required_revenue import (
        HYPERSCALERS,
        LONG_LIFE,
        SHORT_SHARE,
        TAX,
        capex_quarterly,
        required_mixed,
        treasury_latest,
    )
    cq = capex_quarterly()
    wide = cq.pivot_table(index="quarter", columns="ticker", values="capex_incl_leases")
    wide = wide[wide.index <= pd.Period(TTM_END, "Q")]
    above = sum((wide[t] - wide.loc[wide.index.year == base_year, t].mean()).clip(lower=0).fillna(0)
                for t in HYPERSCALERS)
    r = treasury_latest()[0] + spread
    if simple:  # the spec's form on all capex: capital x (1/L + r), no split, no tax
        n = life * 4
        return float(above.iloc[-n:].sum() * share * (1 / life + r) / margin)
    s = SHORT_SHARE if short_share is None else short_share
    return float(required_mixed(above.to_numpy() * share, r, margin, short_share=s, short_life=life,
                                long_life=LONG_LIFE, tax=TAX if tax is None else tax)[-1])


def robustness() -> pd.DataFrame:
    rows = []

    def add(test, variant, value, unit, note=""):
        rows.append(dict(test=test, variant=variant, value=round(float(value), 4), unit=unit, note=note))

    T = f"Hyperscaler capex ÷ OCF, 12 months to {MONTH}"
    add(T, "Headline: five hyperscalers", _hyp_ratio(), "ratio")
    add(T, "Lease principal, not assets (P14-P22)", _hyp_ratio(lease="fin_lease_principal"), "ratio")
    add(T, "Cash capex only", _hyp_ratio(lease=None), "ratio")
    for t in HYP:
        add(T, f"Without {COMPANIES[t][0]}", _hyp_ratio(tuple(x for x in HYP if x != t)), "ratio", "leave-one-out")
    add(T, "Plus neoclouds (CoreWeave, Nebius)", _hyp_ratio(HYP + NEO), "ratio")
    t = _ttm(HYP, ["capex", LEASE, "ocf", "deferred_tax"])
    sbc = stock_comp_ttm()
    add(T, "OCF less stock pay", (t.capex + t[LEASE]) / (t.ocf - sbc), "ratio",
        f"stock compensation US${sbc / 1e3:.1f}B; telecom-era options were not expensed, so no add-back then")
    add(T, "OCF less stock pay & deferred tax (stress)", (t.capex + t[LEASE]) / (t.ocf - sbc - t.deferred_tax),
        "ratio", f"deferred-tax add-back US${t.deferred_tax / 1e3:.1f}B after the 2025 tax law; AI side only")
    add(T, f"Latest quarter alone ({TTM_END})", _hyp_ratio(quarters=(TTM_END,)), "ratio", "exit rate; no telecom quarters")
    fl = first_vs_latest()
    worst = fl.loc[fl.ocf_ratio_change_pts.abs().idxmax()]
    add(T, f"Largest restatement effect, fiscal {int(worst.fiscal_year)}: as first reported",
        worst.capex_to_ocf_first, "ratio", "first-reported vs latest, fiscal 2015-2025")
    add(T, f"Largest restatement effect, fiscal {int(worst.fiscal_year)}: latest-filed",
        worst.capex_to_ocf_latest, "ratio", "first-reported vs latest, fiscal 2015-2025")

    S = "Telecom carriers' capex ÷ OCF at the same stage, 1999"
    add(S, "Four carriers, as reported", _carriers_ratio(1999), "ratio", "year 2 on data-dated starts, year 3 on events")
    add(S, "Constant three (AT&T, Sprint, WorldCom)", _carriers_ratio(1999, ("AT&T", "Sprint", "WorldCom")), "ratio",
        "Qwest enters the panel in 1997")
    add(S, "Survivors only (AT&T, Sprint)", _carriers_ratio(1999, ("AT&T", "Sprint")), "ratio", "survivorship")

    C = "Telecom carriers' capex ÷ OCF, peak year 2000"
    add(C, "Headline: four carriers, as reported", _carriers_ratio(2000), "ratio")
    add(C, "WorldCom & Qwest restated", _carriers_ratio(2000, basis="restated_where_available"),
        "ratio")
    add(C, "Without WorldCom", _carriers_ratio(2000, ("AT&T", "Qwest", "Sprint")), "ratio", "leave-one-out")
    add(C, "Without Qwest", _carriers_ratio(2000, ("AT&T", "Sprint", "WorldCom")), "ratio", "leave-one-out")
    add(C, "Without AT&T", _carriers_ratio(2000, ("Qwest", "Sprint", "WorldCom")), "ratio", "leave-one-out")
    add(C, "Without Sprint", _carriers_ratio(2000, ("AT&T", "Qwest", "WorldCom")), "ratio", "leave-one-out")
    add(C, "Survivors only (AT&T, Sprint)", _carriers_ratio(2000, ("AT&T", "Sprint")), "ratio", "survivorship")

    R = f"Required AI revenue, central case, US$B a year ({MONTH})"
    add(R, "Central: servers 5 yrs (half of capex), +4%, 50% margin, 75% AI, 21% tax", _required() / 1e3, "US$B")
    add(R, "Margin 35% (P17-P22 central)", _required(margin=0.35) / 1e3, "US$B")
    add(R, "Margin 65% (mature cloud)", _required(margin=0.65) / 1e3, "US$B")
    add(R, "No asset split (all capex over the server life)", _required(short_share=1.0) / 1e3, "US$B")
    add(R, "No tax gross-up", _required(tax=0.0) / 1e3, "US$B")
    add(R, "Simple formula on all capex, capital × (1/L + r), no tax", _required(simple=True) / 1e3, "US$B",
        "spec form")
    add(R, "Baseline 2021 instead of 2022", _required(base_year=2021) / 1e3, "US$B")
    add(R, "Baseline 2023 instead of 2022", _required(base_year=2023) / 1e3, "US$B")
    add(R, "6-year life (most companies' guidance)", _required(life=6) / 1e3, "US$B")
    add(R, "3-year life (GPU-like)", _required(life=3) / 1e3, "US$B")
    add(R, "AI share 50%", _required(share=0.5) / 1e3, "US$B")
    add(R, "AI share 100%", _required(share=1.0) / 1e3, "US$B")
    add(R, "Most favourable: 6 yrs, +2%, 65%, 50% AI",
        _required(life=6, spread=0.02, margin=0.65, share=0.5) / 1e3, "US$B", "extension asked 2026-12-12")
    return pd.DataFrame(rows)


def margin_grid_extension() -> pd.DataFrame:
    """How many scenarios stay at or below the comparisons when margins of 55% and 65% join the grid."""
    from acb.models.required_revenue import AI_SHARES, LIVES, SPREADS
    latest = pd.read_csv(PROCESSED / "required_revenue_latest.csv").iloc[0]
    added, cloud = latest.added_since_2022_musd, latest.cloud_ttm_musd
    rows = []
    for m in (0.35, 0.45, 0.50, 0.55, 0.65):
        vals = [_required(L, s, m, a) for L in LIVES for s in SPREADS for a in AI_SHARES]
        rows.append(dict(margin=m, n=len(vals), min_busd=min(vals) / 1e3, median_busd=float(np.median(vals)) / 1e3,
                         max_busd=max(vals) / 1e3, at_or_below_added_since_2022=sum(v <= added for v in vals),
                         at_or_below_cloud_revenue=sum(v <= cloud for v in vals)))
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- 6. data quality
CORE = ("revenue", "capex", "ocf", "da", "operating_income")


def data_quality(since: str = "2015Q1") -> pd.DataFrame:
    q = _pq()
    rows = []
    start = {"NBIS": "2025Q1", "CRWV": "2024Q1"}  # quarterly coverage starts (annual before: P05 notes)
    for t in COMPANIES:
        g = q[q.ticker == t]
        last = g.cal_period.max()
        want = pd.period_range(max(since, start.get(t, since)), last, freq="Q").astype(str)
        for c in CORE:
            have = set(g[g.concept == c].cal_period)
            miss = [p for p in want if p not in have]
            v = g[g.concept == c].value_musd
            neg = int((v < 0).sum()) if c in ("revenue", "capex") else 0
            rows.append(dict(ticker=t, concept=c, expected=len(want), present=len(want) - len(miss),
                             missing=", ".join(miss[:8]) + (" …" if len(miss) > 8 else ""), n_missing=len(miss),
                             negative_values=neg))
    out = pd.DataFrame(rows)
    out.attrs["duplicates"] = int(q.duplicated(["ticker", "concept", "cal_period"]).sum())
    return out


# ---------------------------------------------------------------- build
def build() -> dict[str, pd.DataFrame]:
    out = {
        "claims": claims(), "double_counting": double_counting(), "fiscal_alignment": fiscal_alignment(),
        "survivorship": survivorship(), "robustness": robustness(), "first_vs_latest": first_vs_latest(), "margin_extension": margin_grid_extension(),
        "data_quality": data_quality(),
    }
    for k, v in out.items():
        v.to_csv(PROCESSED / f"qa_{k}.csv", index=False)
    bad = out["claims"][~out["claims"].ok]
    if len(bad):
        raise SystemExit("Claims that did not recompute:\n" + bad.to_string())
    return out


if __name__ == "__main__":
    pd.set_option("display.width", 250, "display.max_colwidth", 90)
    o = build()
    for k, v in o.items():
        print(f"\n== {k}")
        print(v.drop(columns=[c for c in ("handling", "companies", "doc") if c in v]).to_string())
