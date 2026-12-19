"""P23 review: the method changes the two reviewers asked for, set beside the figures published before them.

Adopted 2026-12-14: capex counts finance-lease assets when taken on; capex ÷ EBITDA is a second headline; the
required-revenue model splits capex into servers and long-lived assets, grosses up for tax and uses a 50% margin;
the pre-set test keeps its P15 thresholds. Rows labelled "before" reproduce the P14-P22 method for comparison.
See docs/p23_method_changes.md.

Output: data/processed/p23_method_changes.csv
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from acb.config import PROCESSED, REFERENCE, quarter_shift, ttm_label, ttm_month
from acb.models.required_revenue import (
    HYPERSCALERS,
    LONG_LIFE,
    SHORT_SHARE,
    TAX,
    TTM_END,
    ai_capex,
    capex_quarterly,
    comparators,
    required_mixed,
    treasury_latest,
)

TTM = ttm_label()
MONTH = ttm_month()
CARRIERS_CONSTANT = ["AT&T", "Sprint", "WorldCom"]  # present 1995-2002; Qwest enters in 1997 via LCI/US WEST
BOOM_GROWTH, BOOM_YEARS = 0.30, 3  # year 0 = first of 3 straight years with capex growth above 30%
LEASE_DISCOUNT = 0.055  # incremental borrowing rate for the present value of leases not yet commenced


def _g() -> pd.DataFrame:
    return pd.read_csv(PROCESSED / "ratios_group.csv")


def _c() -> pd.DataFrame:
    return pd.read_csv(PROCESSED / "ratios_company.csv")


def server_flow_share() -> float:
    s = pd.read_csv(REFERENCE / "server_assets.csv", parse_dates=["period_end"])
    s = s[s.ticker.isin(HYPERSCALERS)].sort_values("period_end")
    num = den = 0.0
    for _, g in s.groupby("ticker"):
        start = g[g.period_end.dt.year <= 2023].iloc[-1]
        end = g.iloc[-1]
        num += end.server_gross_musd - start.server_gross_musd
        den += end.total_gross_musd - start.total_gross_musd
    return num / den


def boom_runs(capex: pd.Series) -> list[int]:
    """Start years of every run of at least BOOM_YEARS straight years with capex growth above BOOM_GROWTH."""
    gr = capex.sort_index().pct_change()
    fast = gr > BOOM_GROWTH
    runs, start = [], None
    for y, f in fast.items():
        if f and start is None:
            start = y
        if not f:
            if start is not None and y - start >= BOOM_YEARS:
                runs.append(int(start))
            start = None
    if start is not None and capex.index.max() + 1 - start >= BOOM_YEARS:
        runs.append(int(start))
    return runs


def boom_start(capex: pd.Series) -> int:
    """Year 0 = start of the latest run of BOOM_YEARS+ straight years of capex growth above BOOM_GROWTH."""
    runs = boom_runs(capex)
    if not runs:
        raise ValueError("no boom start found")
    return runs[-1]


def lease_pv_factor(rate: float = LEASE_DISCOUNT) -> float:
    """PV per $1 of leases not yet commenced, on Amazon's disclosed schedule (10-Q Sep 2026): the 'thereafter'
    amount is spread at the year-5 rate. Payments assumed to start one year out."""
    sched = [2_590, 12_448, 11_477, 12_193, 11_385]
    rest = 114_829
    n_after = int(np.ceil(rest / sched[-1]))
    flows = sched + [rest / n_after] * n_after
    pv = sum(f / (1 + rate) ** (t + 1) for t, f in enumerate(flows))
    return pv / sum(flows)


def required_variants() -> list[dict]:
    treasury, _ = treasury_latest()
    ai = ai_capex()
    hyp = ai[list(HYPERSCALERS)].sum(axis=1).to_numpy()
    hyp_before = _ai_capex_principal()
    comp = comparators().loc[pd.Period(TTM_END, "Q")]
    r = treasury + 0.04
    share = 0.75
    rows = []

    def add(variant, **kw):
        v = float(required_mixed(hyp * share, r, **kw)[-1])
        rows.append(dict(area="Required revenue", measure=variant, value=v / 1e3, unit="US$B",
                         note=f"vs cloud revenue {comp.cloud_ttm / 1e3:,.0f}B, added since 2022 "
                              f"{comp.added_since_2022 / 1e3:,.0f}B"))
        return v

    v = float(required_mixed(hyp_before * share, r, 0.35)[-1])
    rows.append(dict(area="Required revenue", measure="Before (P17-P22): capex + principal, all 5 yrs, 35%, no tax",
                     value=v / 1e3, unit="US$B", note=""))
    add("Capex + finance-lease assets taken on, otherwise as before", margin=0.35)
    add("+ asset split 50% servers (5 yrs) / 50% buildings & power (20 yrs)", margin=0.35,
        short_share=SHORT_SHARE, long_life=LONG_LIFE)
    add("+ tax gross-up (21%)", margin=0.35, short_share=SHORT_SHARE, long_life=LONG_LIFE, tax=TAX)
    for m in (0.45, 0.50, 0.55):
        add(f"+ margin {m:.0%}", margin=m, short_share=SHORT_SHARE, long_life=LONG_LIFE, tax=TAX)
    add("Adopted central + buildings charged 4 quarters after spend (sensitivity)", margin=0.50, short_share=SHORT_SHARE,
        long_life=LONG_LIFE, tax=TAX, long_lag_q=4)
    add("Adopted central, servers 60% of capex", margin=0.50, short_share=0.60, long_life=LONG_LIFE, tax=TAX)
    add("Adopted central, servers 3-yr life", margin=0.50, short_share=SHORT_SHARE, short_life=3,
        long_life=LONG_LIFE, tax=TAX)

    latest = pd.read_csv(PROCESSED / "required_revenue_latest.csv")
    vals = list(latest.required_hyperscalers_musd)
    rows.append(dict(area="Required revenue", measure=f"Adopted grid range ({len(vals)} scenarios)",
                     value=min(vals) / 1e3, value2=max(vals) / 1e3, unit="US$B",
                     note=f"median {np.median(vals) / 1e3:,.0f}B; "
                          f"{sum(v <= comp.added_since_2022 for v in vals)} of {len(vals)} at or below revenue added"
                          f" since 2022"))
    # margin-free yardstick: the pre-margin charge vs hyperscaler EBITDA added since 2022
    pre = float(required_mixed(hyp * share, r, 1.0, short_share=SHORT_SHARE, long_life=LONG_LIFE, tax=TAX)[-1])
    g = _g()
    e = g[(g.group == "Hyperscalers") & (g.basis == "as_reported")].set_index("period").ebitda
    rows.append(dict(area="Required revenue", measure="Margin-free test: pre-tax capital charge (adopted central)",
                     value=pre / 1e3, unit="US$B",
                     note=f"vs hyperscaler EBITDA added since 2022: {(e[TTM] - e['2022']) / 1e3:,.0f}B "
                          f"({e['2022'] / 1e3:,.0f}B -> {e[TTM] / 1e3:,.0f}B), all growth credited to AI"))
    return rows


def _ai_capex_principal() -> np.ndarray:
    """Hyperscaler capex + finance-lease principal above the 2022 average quarter (the P17-P22 input)."""
    q = pd.read_parquet(PROCESSED / "panel_quarterly.parquet")
    q = q[q.ticker.isin(HYPERSCALERS) & q.concept.isin(["capex", "fin_lease_principal"])]
    w = q.pivot_table(index="cal_period", columns=["ticker", "concept"], values="value_musd").fillna(0.0)
    w.index = pd.PeriodIndex(w.index, freq="Q")
    idx = capex_quarterly().quarter.drop_duplicates().sort_values()
    total = sum(w[t].sum(axis=1) for t in HYPERSCALERS).reindex(idx).fillna(0.0)
    above = sum(((w[t].sum(axis=1) - w[t].sum(axis=1)[w.index.year == 2022].mean()).clip(lower=0))
                .reindex(idx).fillna(0.0) for t in HYPERSCALERS)
    return above.to_numpy() if len(total) else np.zeros(0)


def build() -> pd.DataFrame:
    g, c = _g(), _c()
    rows = []

    def add(area, measure, value, unit="ratio", note="", value2=None):
        rows.append(dict(area=area, measure=measure, value=value, value2=value2, unit=unit, note=note))

    h = g[(g.group == "Hyperscalers") & (g.period == TTM)].iloc[0]
    car = g[(g.group == "Telecom carriers") & (g.basis == "as_reported")].set_index("year")
    car_r = g[(g.group == "Telecom carriers") & (g.basis == "restated_where_available")].set_index("year")
    hc = c[(c.group == "Hyperscalers") & (c.period == TTM)].set_index("ticker")

    # 1. capex definition and OCF quality
    A = f"Capex ÷ OCF, hyperscalers, 12 months to {MONTH}"
    add(A, "Before (P14-P22): capex + finance-lease principal", h.capex_principal_to_ocf)
    add(A, "Adopted: capex + finance-lease assets taken on", h.capex_to_ocf,
        note=f"finance-lease assets taken on {(h.capex_incl_leases - h.capex) / 1e3:,.1f}B vs principal "
             f"{(h.capex_incl_principal - h.capex) / 1e3:,.1f}B")
    add(A, "… and OCF less stock pay", h.capex_to_ocf_less_sbc,
        note=f"stock pay {h.sbc / 1e3:,.1f}B; telecom-era options were not expensed")
    add(A, "… and OCF less stock pay and deferred tax (stress)", h.capex_to_ocf_core,
        note=f"deferred-tax add-back {h.deferred_tax / 1e3:,.1f}B (2025 law: bonus depreciation, R&D expensing);"
             " telecom deferred taxes not extracted, so AI-only")
    add(A, "Telecom carriers, year 3 (1999) / peak (2000)", car.loc[1999, "capex_to_ocf"],
        value2=car.loc[2000, "capex_to_ocf"], note=f"restated peak {car_r.loc[2000, 'capex_to_ocf']:.0%}")

    B = "Capex ÷ EBITDA (margin- and tax-neutral)"
    add(B, f"Hyperscalers, 12 months to {MONTH}", h.capex_to_ebitda)
    add(B, "Telecom carriers, year 3 (1999) / 2000", car.loc[1999, "capex_to_ebitda"],
        value2=car.loc[2000, "capex_to_ebitda"],
        note=f"1998 {car.loc[1998, 'capex_to_ebitda']:.0%} (WorldCom/MCI and Qwest/LCI merger charges cut EBITDA);"
             " AI EBITDA is after stock pay, telecom's was not")
    add(B, "Capex ÷ D&A: hyperscalers / carriers' peak", h.capex_to_da,
        value2=car.capex_to_da.max(), note="longer server lives lower D&A, which raises the AI ratio")

    # 2. latest quarter
    q = pd.read_parquet(PROCESSED / "panel_quarterly.parquet")
    hq = q[q.ticker.isin(HYPERSCALERS)].pivot_table(index="cal_period", columns="concept", values="value_musd",
                                                     aggfunc="sum")
    for p in (quarter_shift(TTM_END, -1), TTM_END):
        r = hq.loc[p]
        add("Latest quarter alone", f"Hyperscaler capex + finance-lease assets ÷ OCF, {p}",
            (r.capex + r.fin_lease_rou_added) / r.ocf, note="telecom has no quarterly panel to set beside it")

    # 3. alignment
    hy = g[(g.group == "Hyperscalers") & ~g.is_ttm].set_index("year").capex_incl_leases
    hy.loc[int(TTM_END[:4])] = h.capex_incl_leases  # the twelve months to TTM_END stand for its year
    ai0, tel0 = boom_start(hy), boom_start(car.capex_incl_leases)
    add("Alignment", "Data-dated year 0: hyperscalers / carriers", ai0, value2=tel0, unit="year",
        note=f"start of the latest run of {BOOM_YEARS}+ straight years of capex growth above {BOOM_GROWTH:.0%}; gap "
             f"{ai0 - tel0} (event-dated headline: 2023/1996, gap 27). Earlier hyperscaler runs: "
             f"{', '.join(str(y) for y in boom_runs(hy)[:-1]) or 'none'} (the first cloud build-out)")
    stage = 2026 - ai0
    add("Alignment", f"Carriers at the same stage (year {stage}, {tel0 + stage})", car.loc[tel0 + stage, "capex_to_ocf"])
    cc = c[(c.group == "Telecom carriers") & (c.basis == "as_reported")]
    const = cc[cc.company.isin(CARRIERS_CONSTANT)].groupby("year")[["capex_incl_leases", "ocf"]].sum()
    const = const.capex_incl_leases / const.ocf
    add("Alignment", "Carriers, constant three (AT&T, Sprint, WorldCom): 1999 / 2000", const[1999],
        value2=const[2000], note=f"peak {const.max():.0%} ({const.idxmax()})")
    med = cc.groupby("year").capex_to_ocf.median()
    add("Alignment", "Median carrier: 1999 / 2000", med[1999], value2=med[2000])
    add("Alignment", f"Median hyperscaler, 12 months to {MONTH}", hc.capex_to_ocf.median(),
        note="; ".join(f"{t} {v:.0%}" for t, v in hc.capex_to_ocf.sort_values(ascending=False).items()))

    # 4. leverage incl. leases
    D = f"Net debt ÷ EBITDA, hyperscalers, {MONTH}"
    add(D, "Net debt (as before)", h.net_debt / h.ebitda)
    add(D, "+ lease liabilities on the balance sheet", h.net_debt_incl_leases / h.ebitda,
        note=f"lease liabilities {h.lease_liab / 1e3:,.0f}B (after the MSFT tagging fix)")
    cl = pd.read_csv(REFERENCE / "commitments_latest.csv")
    lnc = cl[cl.ticker.isin(HYPERSCALERS)].leases_not_commenced.sum()
    pvf = lease_pv_factor()
    add(D, "+ present value of leases not yet commenced", (h.net_debt_incl_leases + lnc * pvf) / h.ebitda,
        note=f"{lnc / 1e3:,.0f}B signed x PV factor {pvf:.2f} at {LEASE_DISCOUNT:.1%} (Amazon's schedule)")
    add(D, "Telecom carriers: 1999 / 2000", car.loc[1999, "net_debt_to_ebitda"], value2=car.loc[2000, "net_debt_to_ebitda"])
    o = hc.loc["ORCL"]
    add(D, "Oracle alone: net debt (+ leases)", o.net_debt / o.ebitda, value2=o.net_debt_incl_leases / o.ebitda,
        note=f"capex ÷ OCF {o.capex_to_ocf:.0%}, capex ÷ revenue {o.capex_to_revenue:.0%}")

    # 5. macro and required revenue
    rows += required_variants()
    rows.append(dict(area="Required revenue", measure="Servers' share of the rise in gross PP&E since 2023",
                     value=server_flow_share(), unit="ratio", note="lower bound for the servers' share of capex"))
    out = pd.DataFrame(rows)
    out.to_csv(PROCESSED / "p23_method_changes.csv", index=False, float_format="%.4f")
    return out


def _fmt(v: float, unit: str) -> str:
    if unit == "year":
        return f"{v:.0f}"
    if unit == "US$B":
        return f"{v:,.0f}"
    return f"{v:.0%}"


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    pd.set_option("display.max_colwidth", 140)
    d = build()
    for area, g in d.groupby("area", sort=False):
        print(f"\n== {area}")
        for r in g.itertuples():
            print(f"  {r.measure:<75} {_fmt(r.value, r.unit)}"
                  + (f" / {_fmt(r.value2, r.unit)}" if pd.notna(r.value2) else "")
                  + (f"   {r.note}" if isinstance(r.note, str) else ""))
