"""Hero comparison: capex as a share of operating cash flow, hyperscalers vs telecom carriers, on years from boom start.

Alignment (decided 2026-12-11): year 0 = 2023 for the AI build-out (first full year after ChatGPT, when hyperscaler
capex began its sharp rise) and 1996 for telecom (Telecommunications Act, February 1996). Only the gap between the two
start years matters (27 years); the sensitivity uses gaps of 26 and 28, which covers AI starts of 2022/2024 and
telecom starts of 1995/1997.

The spec's falsification test (31-ai-capex-bubble.md section 1): "A finding that would be wrong if capex/revenue and
capex/operating cash flow ratios stay well below telecom-era peaks, and financing remains mostly internal cash flow."
Its terms were fixed in P15, before the hero comparison was drawn (P14 had already published the group ratios,
so "before the data was in" would overstate it; P23 review). The P23 review kept the thresholds unchanged:
  well below      under 75% of the telecom carriers' peak (as reported; restated shown too)
  mostly internal operating cash flow covers at least the whole of capex, and the rise in net debt over the same
                  twelve months is under half of capex
The finding would be wrong only if all three conditions hold. Note (P23): capex/revenue = capex/OCF x the OCF
margin, so the first two conditions are not independent: the hyperscalers' cash margin (about 37%) is about
twice the carriers' (about 20%), which is why capex/revenue fails while capex/OCF holds. Capex counts finance-lease
assets when taken on (P23), which moves operating-cash-flow cover of capex to just under 100%.

Outputs: data/processed/hero_aligned.csv, data/processed/wrong_if_test.csv
"""
from __future__ import annotations

import pandas as pd

from acb.config import PROCESSED, TTM_END

AI_START, TELECOM_START = 2023, 1996
GAPS = (26, 27, 28)  # AI start year - telecom start year; 27 is the headline
WELL_BELOW = 0.75
HYPERSCALERS = ["MSFT", "GOOGL", "AMZN", "META", "ORCL"]


def aligned() -> pd.DataFrame:
    """Hyperscalers (calendar years + latest TTM) and telecom carriers (fiscal years) on years from boom start."""
    g = pd.read_parquet(PROCESSED / "ratios_group.parquet")
    ttm = g[g.is_ttm].period.max()
    h = g[(g.group == "Hyperscalers") & (~g.is_ttm | (g.period == ttm))].copy()
    h["series"], h["basis"] = "Hyperscalers", "as_reported"
    c = g[g.group == "Telecom carriers"].copy()
    c["series"] = "Telecom carriers"
    d = pd.concat([h, c], ignore_index=True)
    d["year_from_start"] = d.year - d.series.map({"Hyperscalers": AI_START, "Telecom carriers": TELECOM_START})
    cols = ["series", "basis", "period", "year", "year_from_start", "n_companies", "capex_to_ocf", "capex_cash_to_ocf",
            "capex_principal_to_ocf", "capex_to_ocf_less_sbc", "capex_to_ebitda", "capex_to_revenue",
            "capex_incl_leases", "capex", "ocf", "revenue", "ebitda", "net_debt"]
    return d[cols].sort_values(["series", "basis", "year"]).reset_index(drop=True)


def _hyperscaler_financing(ttm_period: str) -> dict:
    """Operating cash flow vs capex, and the change in net debt, over the latest twelve months."""
    q = pd.read_parquet(PROCESSED / "panel_quarterly.parquet")
    q = q[q.ticker.isin(HYPERSCALERS)]
    end = min(q[q.concept == "capex"].groupby("ticker").cal_period.max().min(), TTM_END)
    year, qn = int(end[:4]), int(end[-1])
    start = f"{year - 1}Q{qn}"
    bal = q[q.concept.isin(["lt_debt", "cash", "marketable_securities"]) & q.cal_period.isin([start, end])]
    b = bal.pivot_table(index="cal_period", columns="concept", values="value_musd", aggfunc="sum")
    nd = b.lt_debt - b.cash - b.marketable_securities.fillna(0)
    g = pd.read_parquet(PROCESSED / "ratios_group.parquet")
    r = g[(g.group == "Hyperscalers") & (g.period == ttm_period)].iloc[0]
    bonds = pd.read_csv(PROCESSED.parent / "reference" / "bond_issues.csv")
    bonds = bonds[bonds.ticker.isin(HYPERSCALERS)]
    issued = pd.to_datetime(bonds.issued)
    q_end = pd.Period(f"{year}Q{qn}", freq="Q").end_time
    in_window = (issued > q_end - pd.DateOffset(years=1)) & (issued <= q_end)
    return dict(window=f"{start} to {end}", ocf=r.ocf, capex=r.capex_incl_leases,
                net_debt_start=nd[start], net_debt_end=nd[end], debt_start=b.lt_debt[start], debt_end=b.lt_debt[end],
                bonds_issued=bonds[in_window].principal_musd.sum())


def wrong_if_test() -> pd.DataFrame:
    d = aligned()
    h = d[d.series == "Hyperscalers"]
    latest = h.sort_values("year").iloc[-1]
    rows = []
    for metric, label in (("capex_to_ocf", "Capex ÷ operating cash flow"), ("capex_to_revenue", "Capex ÷ revenue")):
        for basis in ("as_reported", "restated_where_available"):
            c = d[(d.series == "Telecom carriers") & (d.basis == basis)]
            peak = c.loc[c[metric].idxmax()]
            share = latest[metric] / peak[metric]
            rows.append(dict(
                condition=f"{label} well below the telecom carriers' peak", basis=basis,
                hyperscalers=round(latest[metric], 4), hyperscalers_period=latest.period,
                telecom=round(peak[metric], 4), telecom_period=peak.period, share_of_peak=round(share, 4),
                threshold=f"under {WELL_BELOW:.0%} of the peak", holds=bool(share < WELL_BELOW),
                reading=(f"hyperscalers {latest[metric]:.0%} = {share:.0%} of the carriers' {int(peak.year)} peak "
                         f"({peak[metric]:.0%}); " + ("below" if share < 1 else "above") + " the peak")))
    f = _hyperscaler_financing(latest.period)
    cover = f["ocf"] / f["capex"]
    nd_rise = f["net_debt_end"] - f["net_debt_start"]
    holds = cover >= 1 and nd_rise < 0.5 * f["capex"]
    rows.append(dict(
        condition="Financing remains mostly internal cash flow", basis="as_reported",
        hyperscalers=round(cover, 4), hyperscalers_period=f["window"], telecom=None, telecom_period=None,
        share_of_peak=None, threshold="operating cash flow >= capex and net-debt rise < 50% of capex", holds=bool(holds),
        reading=(f"operating cash flow covers {cover:.1%} of capex (${f['ocf'] / 1e3:,.0f}B vs ${f['capex'] / 1e3:,.0f}B);"
                 f" net debt rose ${nd_rise / 1e3:,.0f}B ({nd_rise / f['capex']:.0%} of capex), gross debt rose "
                 f"${(f['debt_end'] - f['debt_start']) / 1e3:,.0f}B and bonds issued were ${f['bonds_issued'] / 1e3:,.0f}B "
                 f"({f['bonds_issued'] / f['capex']:.0%} of capex)")))
    return pd.DataFrame(rows)


def verdict(t: pd.DataFrame) -> str:
    head = t[t.basis == "as_reported"]
    if head.holds.all():
        return "all conditions hold: on these measures the AI build-out does not resemble the telecom boom"
    failed = "; ".join(head[~head.holds].condition)
    return f"not all conditions hold, so the comparison is not ruled out (fails: {failed})"


def build() -> tuple[pd.DataFrame, pd.DataFrame]:
    a, t = aligned(), wrong_if_test()
    a.round(4).to_csv(PROCESSED / "hero_aligned.csv", index=False)
    t.to_csv(PROCESSED / "wrong_if_test.csv", index=False)
    return a, t


if __name__ == "__main__":
    a, t = build()
    pd.set_option("display.width", 250)
    pd.set_option("display.max_colwidth", 200)
    print(t[["condition", "basis", "holds", "reading"]].to_string())
    print(verdict(t))
