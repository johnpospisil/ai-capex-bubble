"""Capex-boom ratios for the AI panel (2015 on) and the telecom panel (1995-2002), by company and by group.

Company rows (data/processed/ratios_company.{csv,parquet}), one per company x period x basis:
  capex_incl_leases   capex + finance-lease principal payments (headline, see CLAUDE.md decisions); telecom
                      builders bought their networks outright, so for them it equals cash capex
  capex_to_revenue    capex_incl_leases / revenue           (cash-only sensitivity: capex_cash_to_revenue)
  capex_to_ocf        capex_incl_leases / operating cash flow, blank when OCF <= 0 (capex_cash_to_ocf)
  fcf_after_capex     operating cash flow - capex_incl_leases; fcf_margin = fcf_after_capex / revenue
  da_growth, revenue_growth  year-on-year change; da_minus_revenue_growth in percentage points
                      (positive = depreciation growing faster than revenue)
  ebitda              operating income + D&A, as reported
  ebitda_before_impairments  ebitda + impairments of goodwill, intangibles, property and leases
  net_debt_to_ebitda  (total debt - cash) / EBITDA, blank when EBITDA <= 0; both EBITDA versions
AI panel: calendar years from discrete quarters (fiscal quarters mapped to calendar quarters), a year needs all
four quarters; December year-end companies fall back to the 10-K annual figure (CoreWeave before its 2025 IPO).
The current year is shown as trailing twelve months to the latest quarter ("2026 TTM"). Cash = cash, cash
equivalents and current marketable securities (net_debt_cash_only uses cash and equivalents alone, as telecom).
Telecom panel: fiscal years. basis = as_reported (headline); restated (WorldCom, Qwest 2000-2001 only, balance-sheet
gaps filled from as reported); restated_where_available (all companies, restated where it exists: the sensitivity
used for group totals). Group rows are built from as_reported and restated_where_available.

Group rows (data/processed/ratios_group.{csv,parquet}): each ratio is the sum of its numerator over the sum of
its denominator across the group's companies that report both in that period (n_companies says how many);
growth rates compare the same companies in both years.
"""
from __future__ import annotations

import pandas as pd

from acb.companies import COMPANIES
from acb.config import PROCESSED

FLOWS = ["revenue", "operating_income", "da", "impairment", "ocf", "capex", "fin_lease_principal"]
GROUPS = {  # display group per panel; telecom groups prefixed so the two eras never share a name
    "Hyperscaler": "Hyperscalers", "Neocloud": "Neoclouds", "Chips & servers": "Chip & server vendors",
    "DC landlord": "Data-centre landlords", "Control": "Control (Apple)",
    "Carrier": "Telecom carriers", "Fibre / CLEC": "Telecom fibre & CLECs", "Data centres": "Telecom data centres",
    "Vendor": "Telecom vendors",
}
AI_GROUPS = ["Hyperscalers", "Neoclouds", "Chip & server vendors", "Data-centre landlords", "Control (Apple)"]
TELECOM_GROUPS = ["Telecom carriers", "Telecom fibre & CLECs", "Telecom data centres", "Telecom vendors"]
RATIOS = {  # ratio -> (numerator, denominator); denominator must be > 0 where marked
    "capex_to_revenue": ("capex_incl_leases", "revenue"),
    "capex_cash_to_revenue": ("capex", "revenue"),
    "capex_to_ocf": ("capex_incl_leases", "ocf"),
    "capex_cash_to_ocf": ("capex", "ocf"),
    "fcf_margin": ("fcf_after_capex", "revenue"),
    "net_debt_to_ebitda": ("net_debt", "ebitda"),
    "net_debt_to_ebitda_before_impairments": ("net_debt", "ebitda_before_impairments"),
}
SINCE = 2015
# Nebius Group N.V. was Yandex N.V. until the 2024 divestiture: its earlier filings describe a search business.
START = {"NBIS": 2022}
LEVELS = ["revenue", "operating_income", "da", "impairment", "ebitda", "ebitda_before_impairments", "ocf", "capex",
          "fin_lease_principal", "capex_incl_leases", "fcf_after_capex", "total_debt", "cash", "net_debt",
          "net_debt_cash_only"]


# ---------------------------------------------------------------- AI panel
def _impairment_quarters(q: pd.DataFrame, a: pd.DataFrame) -> pd.DataFrame:
    """Impairments by calendar quarter. Many companies tag them only in the 10-K: the part of a fiscal-year total
    not found in that year's quarters is placed in its last quarter."""
    iq = q[q.concept == "impairment"][["ticker", "end", "cal_year", "cal_quarter", "value_musd"]]
    ia = a[a.concept == "impairment"][["ticker", "start", "end", "value_musd"]]
    extra = []
    for r in ia.itertuples():
        inside = iq[(iq.ticker == r.ticker) & (iq.end > r.start) & (iq.end <= r.end + pd.Timedelta(days=7))]
        rest = r.value_musd - inside.value_musd.sum()
        if abs(rest) > 0.5:
            mid = r.end - pd.Timedelta(days=45)
            extra.append(dict(ticker=r.ticker, end=r.end, cal_year=mid.year, cal_quarter=mid.quarter, value_musd=rest))
    out = pd.concat([iq, pd.DataFrame(extra)], ignore_index=True) if extra else iq
    return out.groupby(["ticker", "cal_year", "cal_quarter"], as_index=False).value_musd.sum()


def ai_flows() -> tuple[pd.DataFrame, str]:
    """Calendar-year flows per company (+ trailing twelve months for the current year) and the TTM label."""
    q = pd.read_parquet(PROCESSED / "panel_quarterly.parquet")
    a = pd.read_parquet(PROCESSED / "panel_annual.parquet")
    base = q[q.concept.isin([c for c in FLOWS if c != "impairment"])]
    wide = base.pivot_table(index=["ticker", "cal_year", "cal_quarter"], columns="concept", values="value_musd").reset_index()
    imp = _impairment_quarters(q, a).rename(columns={"value_musd": "impairment"})
    wide = wide.merge(imp, on=["ticker", "cal_year", "cal_quarter"], how="left")
    wide[["impairment", "fin_lease_principal"]] = wide[["impairment", "fin_lease_principal"]].fillna(0.0)
    wide = wide.dropna(subset=["revenue", "ocf", "capex"])
    wide["qi"] = wide.cal_year * 4 + wide.cal_quarter - 1

    years = (wide.groupby(["ticker", "cal_year"])
             .agg(**{c: (c, lambda s: s.sum(min_count=1)) for c in FLOWS}, n_quarters=("cal_quarter", "nunique"))
             .reset_index())
    full = years[years.n_quarters == 4].drop(columns="n_quarters").assign(period=lambda d: d.cal_year.astype(str))

    # December year-ends: the 10-K annual figure where the quarters are incomplete (e.g. pre-IPO years).
    dec = [t for t, (_, _, m) in COMPANIES.items() if m == 12]
    aa = a[a.ticker.isin(dec) & a.concept.isin(FLOWS)].pivot_table(
        index=["ticker", "fiscal_year"], columns="concept", values="value_musd").reset_index()
    aa = aa.rename(columns={"fiscal_year": "cal_year"})
    have = set(zip(full.ticker, full.cal_year, strict=True))
    aa = aa[[(t, y) not in have for t, y in zip(aa.ticker, aa.cal_year, strict=True)]].dropna(subset=["revenue", "ocf", "capex"])
    aa[["impairment", "fin_lease_principal"]] = aa.reindex(columns=["impairment", "fin_lease_principal"]).fillna(0.0)
    aa = aa.assign(period=aa.cal_year.astype(str))

    # Trailing twelve months to the latest quarter the hyperscalers have all reported.
    hyp = [t for t, (_, g, _) in COMPANIES.items() if g == "Hyperscaler"]
    end_qi = int(wide[wide.ticker.isin(hyp)].groupby("ticker").qi.max().min())
    end_year, end_q = divmod(end_qi, 4)
    label = f"{end_year} TTM"
    ttm = []
    if end_q + 1 < 4:  # the year is not complete: show the trailing twelve months instead
        for t, g in wide.groupby("ticker"):
            # a company whose latest fiscal quarter maps one calendar quarter earlier (Nvidia, Broadcom) uses
            # the four quarters to its latest quarter
            last = int(g.qi.max())
            if last not in (end_qi, end_qi - 1):
                continue
            for k, (yr, per) in enumerate(((end_year, label), (end_year - 1, f"{end_year - 1} TTM"))):
                w4 = g[g.qi.between(last - 3 - 4 * k, last - 4 * k)]  # k=1: the TTM a year earlier (growth)
                if len(w4) == 4:
                    ey, eq = divmod(last - 4 * k, 4)
                    ttm.append(dict(ticker=t, cal_year=yr, period=per, ttm_end=f"{ey}Q{eq + 1}",
                                    **{c: w4[c].sum() for c in FLOWS}))
    out = pd.concat([full, aa, pd.DataFrame(ttm)], ignore_index=True)
    out["is_ttm"] = out.period.str.endswith("TTM")
    out = out[(out.cal_year >= SINCE) & (out.cal_year >= out.ticker.map(START).fillna(0))]
    return out, label


def ai_balances() -> pd.DataFrame:
    """Debt and cash at the last quarter-end of each calendar year (funding_annual, P12) and at the TTM end."""
    f = pd.read_parquet(PROCESSED / "funding_annual.parquet")
    q = pd.read_parquet(PROCESSED / "panel_quarterly.parquet")
    cash = (q[q.concept == "cash"].sort_values("end").groupby(["ticker", "cal_year"]).tail(1)
            [["ticker", "cal_year", "value_musd"]].rename(columns={"value_musd": "cash_only"}))
    b = f[["ticker", "cal_year", "total_debt", "cash_and_securities"]].merge(cash, on=["ticker", "cal_year"], how="left")
    return b.rename(columns={"cash_and_securities": "cash"})


def ai_company() -> pd.DataFrame:
    fl, label = ai_flows()
    d = fl.merge(ai_balances(), on=["ticker", "cal_year"], how="left")
    d["company"] = d.ticker.map(lambda t: COMPANIES[t][0])
    d["group"] = d.ticker.map(lambda t: GROUPS[COMPANIES[t][1]])
    d["panel"], d["basis"], d["year"] = "AI", "as_reported", d.cal_year
    d["capex_incl_leases"] = d.capex + d.fin_lease_principal
    d["net_debt"] = d.total_debt - d.cash
    d["net_debt_cash_only"] = d.total_debt - d.cash_only
    # growth: calendar year vs previous calendar year; TTM vs the TTM a year earlier
    d = d.sort_values(["ticker", "is_ttm", "year"])
    d = _derive(d, by=["ticker", "is_ttm"])
    # the TTM a year earlier serves the growth rates; its balances would be from the wrong quarter-end
    prior = d.is_ttm & (d.period != label)
    bal = ["total_debt", "cash", "net_debt", "net_debt_cash_only", "net_debt_to_ebitda",
           "net_debt_to_ebitda_before_impairments"]
    d.loc[prior, bal] = float("nan")
    return d


# ---------------------------------------------------------------- telecom panel
def telecom_company() -> pd.DataFrame:
    w = pd.read_parquet(PROCESSED / "telecom_annual.parquet")
    d = w.rename(columns={"d_and_a": "da", "operating_cash_flow": "ocf", "impairments": "impairment",
                          "fiscal_year": "year"})
    d = d.drop(columns=[c for c in ("ebitda", "ebitda_before_impairments", "net_debt", "free_cash_flow",
                                    "capex_to_revenue", "capex_to_ocf", "net_debt_to_ebitda",
                                    "net_debt_to_ebitda_before_impairments") if c in d])
    d["group"] = d.group.map(GROUPS)
    d["panel"], d["ticker"], d["period"], d["is_ttm"] = "Telecom", None, d.year.astype(str), False
    d["fin_lease_principal"] = 0.0
    d["capex_incl_leases"] = d.capex
    d["net_debt"] = d.total_debt - d.cash
    d["net_debt_cash_only"] = d.net_debt
    # Restated rows lack the balance-sheet items the restated 10-K does not show (end-2000 for WorldCom): take
    # them from the as-reported row. "restated_where_available" = every company-year, restated where it exists,
    # so group totals compare like with like.
    rep_ = d[d.basis == "as_reported"].set_index(["company", "year"])
    rs = d[d.basis == "restated"].set_index(["company", "year"])
    rs = rs.fillna(rep_.reindex(rs.index)[rs.columns])
    rs["basis"] = "restated"
    rwa = pd.concat([rep_.drop(index=rs.index), rs]).assign(basis="restated_where_available")
    d = pd.concat([rep_.reset_index(), rs.reset_index(), rwa.reset_index()], ignore_index=True)
    d = d.sort_values(["company", "basis", "year"])
    return _derive(d, by=["company", "basis"])


# ---------------------------------------------------------------- shared
def _ratio(num: pd.Series, den: pd.Series) -> pd.Series:
    return (num / den).where(den > 0)


def _derive(d: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    d = d.copy()
    d["ebitda"] = d.operating_income + d.da
    d["ebitda_before_impairments"] = d.ebitda + d.impairment.fillna(0)
    d["fcf_after_capex"] = d.ocf - d.capex_incl_leases
    for r, (n, m) in RATIOS.items():
        d[r] = _ratio(d[n], d[m])
    g = d.groupby(by, dropna=False)
    consecutive = g.year.diff() == 1
    for c in ("revenue", "da"):
        prev = g[c].shift()
        d[f"{c}_growth"] = (d[c] / prev - 1).where(consecutive & (prev > 0))
    d["da_minus_revenue_growth"] = d.da_growth - d.revenue_growth
    return d


COLUMNS = ["panel", "group", "company", "ticker", "period", "year", "is_ttm", "ttm_end", "basis", *LEVELS, *RATIOS,
           "revenue_growth", "da_growth", "da_minus_revenue_growth"]


def company_ratios() -> pd.DataFrame:
    d = pd.concat([ai_company(), telecom_company()], ignore_index=True)
    order = {g: i for i, g in enumerate(AI_GROUPS + TELECOM_GROUPS)}
    d = d.sort_values(["panel", "group", "company", "basis", "is_ttm", "year"],
                      key=lambda s: s.map(order) if s.name == "group" else s).reset_index(drop=True)
    d = d.reindex(columns=COLUMNS)
    d["ticker"] = d.ticker.astype("string")
    return d


def group_ratios(c: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (panel, group, period, basis), g in c[c.basis != "restated"].groupby(["panel", "group", "period", "basis"],
                                                                                sort=False):
        r = dict(panel=panel, group=group, period=period, year=int(g.year.iloc[0]), is_ttm=bool(g.is_ttm.iloc[0]),
                 basis=basis, n_companies=int(g.company.nunique()))
        for lv in ("revenue", "capex_incl_leases", "capex", "ocf", "ebitda", "net_debt", "total_debt"):
            r[lv] = g[lv].sum(min_count=1)
        for name, (n, m) in RATIOS.items():
            ok = g[[n, m]].dropna()
            r[name] = ok[n].sum() / ok[m].sum() if len(ok) and ok[m].sum() > 0 else float("nan")
            r[f"{name}_n"] = len(ok)
        rows.append(r)
    order = {g: i for i, g in enumerate(AI_GROUPS + TELECOM_GROUPS)}
    out = pd.DataFrame(rows).sort_values(["panel", "group", "basis", "is_ttm", "year"],
                                         key=lambda s: s.map(order) if s.name == "group" else s).reset_index(drop=True)
    # like-for-like growth: companies present in both periods
    keyed = c.set_index(["panel", "group", "basis", "is_ttm", "year", "company"]).sort_index()
    for c_ in ("revenue", "da"):
        gr = []
        for r in out.itertuples():
            try:
                now = keyed.loc[(r.panel, r.group, r.basis, r.is_ttm, r.year)][c_]
                prev = keyed.loc[(r.panel, r.group, r.basis, r.is_ttm, r.year - 1)][c_]
            except KeyError:
                gr.append(float("nan"))
                continue
            both = pd.concat([now, prev], axis=1, keys=["now", "prev"]).dropna()
            both = both[both.prev > 0]
            gr.append(both.now.sum() / both.prev.sum() - 1 if len(both) else float("nan"))
        out[f"{c_}_growth"] = gr
    out["da_minus_revenue_growth"] = out.da_growth - out.revenue_growth
    return out


def build() -> tuple[pd.DataFrame, pd.DataFrame]:
    c = company_ratios()
    g = group_ratios(c)
    for name, df in (("ratios_company", c), ("ratios_group", g)):
        num = df.select_dtypes("number").columns
        df[num] = df[num].round(4)
        df.to_csv(PROCESSED / f"{name}.csv", index=False)
        df.to_parquet(PROCESSED / f"{name}.parquet", index=False)
    return c, g


if __name__ == "__main__":
    c, g = build()
    cols = ["group", "period", "n_companies", "capex_to_revenue", "capex_to_ocf", "fcf_margin", "da_minus_revenue_growth",
            "net_debt_to_ebitda", "net_debt_to_ebitda_before_impairments"]
    print(g[g.basis == "as_reported"][cols].to_string())
