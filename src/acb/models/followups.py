"""P23 follow-ups: four checks the AI-assisted review asked for, built from data already in the project.

1. Neoclouds on EBITDA and on incurred capex. Their operating cash flow is swollen by customer prepayments, and
   CoreWeave's cash capex leaves out equipment it took on but had not yet paid for.
2. Returns on capital deployed: EBITDA and operating income added since the boom began ÷ the capex spent since,
   for the hyperscalers and the telecom carriers at the same stage.
3. Interest coverage: EBITDA ÷ interest expense (expensed interest; capitalised interest is excluded).
4. Debt maturities from each company's latest 10-K schedule (standard XBRL tags), against cash and a year of OCF.

Writes data/processed/followup_*.csv. Run: `uv run python -m acb.models.followups` (part of `make models`).
"""

from __future__ import annotations

import pandas as pd

from acb.companies import COMPANIES
from acb.config import (
    INTERIM,
    PROCESSED,
    REFERENCE,
    TTM_END,
    in_window,
    quarter_end_date,
    quarter_shift,
    ttm_label,
    ttm_month,
)

HYPERSCALERS = ["MSFT", "GOOGL", "AMZN", "META", "ORCL"]
NEOCLOUDS = ["CRWV", "NBIS"]
NAMES = {"MSFT": "Microsoft", "GOOGL": "Alphabet", "AMZN": "Amazon", "META": "Meta", "ORCL": "Oracle",
         "CRWV": "CoreWeave", "NBIS": "Nebius"}
LABEL = ttm_label()
MONTH = ttm_month()
G = "us-gaap:"


def _company() -> pd.DataFrame:
    return pd.read_csv(PROCESSED / "ratios_company.csv")


def _group() -> pd.DataFrame:
    return pd.read_csv(PROCESSED / "ratios_group.csv")


def _quarterly() -> pd.DataFrame:
    return pd.read_parquet(PROCESSED / "panel_quarterly.parquet")


# ------------------------------------------------------------------ 1. neoclouds
def incurred_capex() -> pd.DataFrame:
    """Neocloud capex on an incurred basis, by fiscal year (annual disclosure only).

    us-gaap:CapitalExpendituresIncurredButNotYetPaid is a supplemental non-cash disclosure. Filers use it either for
    the unpaid amount at year end (a balance) or for the year's non-cash additions (a flow), and CoreWeave's label
    does not say which. Both readings are shown: cash capex + the change in the amount (balance reading) and cash
    capex + the amount (flow reading). Finance-lease assets taken on are added in both, as in the headline.
    """
    n = pd.read_csv(REFERENCE / "noncash_ppe.csv", parse_dates=["fiscal_year_end"])
    n = n[n.ticker.isin(NEOCLOUDS)].sort_values(["ticker", "fiscal_year_end"])
    n["year"] = n.fiscal_year_end.dt.year
    n["change"] = n.groupby("ticker").noncash_ppe_additions.diff()
    c = _company()
    c = c[c.ticker.isin(NEOCLOUDS) & ~c.is_ttm.astype(bool)][["ticker", "year", "revenue", "fin_lease_rou_added",
                                                              "capex_incl_leases"]]
    c["year"] = c.year.astype(int)
    m = n.merge(c, on=["ticker", "year"], how="inner")
    m["leases"] = m.fin_lease_rou_added.fillna(0)
    m["incurred_balance_reading"] = m.capex_cash + m.change + m.leases
    m["incurred_flow_reading"] = m.capex_cash + m.noncash_ppe_additions + m.leases
    return m[["ticker", "year", "revenue", "capex_cash", "leases", "capex_incl_leases", "noncash_ppe_additions",
              "change", "incurred_balance_reading", "incurred_flow_reading", "source_url"]]


def neocloud_checks() -> pd.DataFrame:
    """Neoclouds vs the telecom fibre & CLEC builders: capex ÷ EBITDA, OCF vs EBITDA, incurred capex ÷ revenue."""
    g = _group()
    g = g[g.basis == "as_reported"]
    rows = []

    def add(measure, who, period, value, unit="ratio", note=""):
        rows.append(dict(measure=measure, group=who, period=period, value=value, unit=unit, note=note))

    neo = g[(g.group == "Neoclouds") & (g.period == LABEL)].iloc[0]
    fib = g[g.group == "Telecom fibre & CLECs"].set_index("period")
    add("EBITDA margin", "Neoclouds", LABEL, neo.ebitda / neo.revenue)
    for y in ("1999", "2000"):
        add("EBITDA margin", "Telecom fibre & CLECs", y, fib.loc[y, "ebitda"] / fib.loc[y, "revenue"])
    add("Capex ÷ EBITDA", "Neoclouds", LABEL, neo.capex_incl_leases / neo.ebitda)
    add("Capex ÷ EBITDA", "Telecom fibre & CLECs", "2000", float("nan"), note="EBITDA negative every year 1996-2002")
    add("(OCF − EBITDA) ÷ revenue", "Neoclouds", LABEL, (neo.ocf - neo.ebitda) / neo.revenue,
        note="mostly customer prepayments")
    add("(OCF − EBITDA) ÷ revenue", "Telecom fibre & CLECs", "2000",
        (fib.loc["2000", "ocf"] - fib.loc["2000", "ebitda"]) / fib.loc["2000", "revenue"],
        note="partly upfront payments for fibre capacity (IRUs)")
    add("OCF ÷ EBITDA", "Neoclouds", LABEL, neo.ocf / neo.ebitda)

    inc = incurred_capex()
    y = inc[inc.year == 2025]
    rev = y.revenue.sum()
    add("Capex ÷ revenue, cash basis (incl. finance leases)", "Neoclouds", "2025", y.capex_incl_leases.sum() / rev)
    add("Capex ÷ revenue, incurred (balance reading)", "Neoclouds", "2025", y.incurred_balance_reading.sum() / rev)
    add("Capex ÷ revenue, incurred (flow reading)", "Neoclouds", "2025", y.incurred_flow_reading.sum() / rev)
    add("Capex ÷ revenue, as reported (cash)", "Telecom fibre & CLECs", "2000", fib.loc["2000", "capex_to_revenue"],
        note="telecom capex is cash; unpaid equipment not extracted")
    for t in inc[inc.year == 2025].itertuples():
        add("Incurred capex (balance reading), US$B", NAMES[t.ticker], "2025", t.incurred_balance_reading / 1e3,
            "US$B", f"cash capex {t.capex_cash / 1e3:.1f}B")
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ 2. returns on capital
def returns_on_capital() -> pd.DataFrame:
    """EBITDA and operating income added since the year before the boom ÷ capex spent since.

    Credits all profit growth to the new capex (generous: includes non-AI growth and acquisitions) and charges no
    lag (strict: capex still under construction earns nothing yet). A lagged variant stops the capex a year earlier.
    """
    q = _quarterly()
    rows = []
    # Hyperscalers: base 2022, end 12 months to Sep 2026; capex 2023Q1-2026Q3 (lagged: to 2025Q3).
    c = _company()
    h = c[c.ticker.isin(HYPERSCALERS)]
    base = h[h.period == "2022"][["ebitda", "operating_income"]].sum()
    end = h[h.period == LABEL][["ebitda", "operating_income"]].sum()
    hq = q[q.ticker.isin(HYPERSCALERS) & q.concept.isin(["capex", "fin_lease_rou_added"])]
    hq = hq.groupby("cal_period").value_musd.sum()
    cum = hq[(hq.index >= "2023Q1") & (hq.index <= TTM_END)].sum()
    cum_lag = hq[(hq.index >= "2023Q1") & (hq.index <= quarter_shift(TTM_END, -4))].sum()
    for what in ("ebitda", "operating_income"):
        d = end[what] - base[what]
        rows.append(dict(group="Hyperscalers", measure=what, base_period="2022", end_period=LABEL,
                         base_musd=base[what], end_musd=end[what], added_musd=d, capex_musd=cum,
                         return_on_capex=d / cum, capex_lagged_musd=cum_lag, return_lagged=d / cum_lag,
                         note=f"capex 2023Q1-{TTM_END} incl. finance-lease assets; lagged = capex to {quarter_shift(TTM_END, -4)}"))
    ppe = q[q.ticker.isin(HYPERSCALERS) & (q.concept == "ppe_net")].groupby("cal_period").value_musd.sum()
    dppe = ppe.get(TTM_END) - ppe.get("2022Q4")
    d = end.ebitda - base.ebitda
    rows.append(dict(group="Hyperscalers", measure="ebitda per net PP&E added", base_period="2022Q4",
                     end_period=TTM_END, base_musd=ppe.get("2022Q4"), end_musd=ppe.get(TTM_END), added_musd=d,
                     capex_musd=dppe, return_on_capex=d / dppe, note="EBITDA added ÷ rise in net PP&E"))
    # Telecom carriers, same stage: base 1996 (year 0), end 1999 (year 3) and 2000 (peak). Constant three
    # (AT&T, Sprint, WorldCom): Qwest's 10-Ks start in 1997.
    t = c[(c.group == "Telecom carriers") & (c.basis == "as_reported") & (c.company != "Qwest")].copy()
    t["year"] = t.year.astype(int)
    for end_year in (1999, 2000):
        b = t[t.year == 1996][["ebitda", "operating_income"]].sum()
        e = t[t.year == end_year][["ebitda", "operating_income"]].sum()
        cx = t[(t.year > 1996) & (t.year <= end_year)].capex_incl_leases.sum()
        cx_lag = t[(t.year > 1996) & (t.year <= end_year - 1)].capex_incl_leases.sum()
        for what in ("ebitda", "operating_income"):
            d = e[what] - b[what]
            rows.append(dict(group="Telecom carriers (AT&T, Sprint, WorldCom)", measure=what, base_period="1996",
                             end_period=str(end_year), base_musd=b[what], end_musd=e[what], added_musd=d,
                             capex_musd=cx, return_on_capex=d / cx, capex_lagged_musd=cx_lag,
                             return_lagged=d / cx_lag,
                             note="includes profit bought through mergers (WorldCom-MCI 1998, AT&T-TCI 1999, "
                                  "AT&T-MediaOne 2000), so an upper bound"))
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ 3. interest coverage
INTEREST_TAGS = ("InterestExpenseNonoperating", "InterestExpense", "InterestExpenseDebt")


def _facts() -> pd.DataFrame:
    return pd.read_parquet(INTERIM / "facts_long.parquet",
                           columns=["ticker", "tag", "start", "end", "val", "form", "accn", "dims"])


def ttm_from_filings(f: pd.DataFrame, ticker: str, tags=INTEREST_TAGS, end_by: str | None = None) -> tuple[float, str]:
    """Twelve months to the latest quarter from the filings' own figures: last fiscal year + this year to date −
    the same period a year earlier, on one tag. Avoids gaps where a company tags no stand-alone Q1."""
    end_by = end_by or quarter_end_date()
    x = f[(f.ticker == ticker) & f.tag.isin(tags) & f.start.notna() & (f.end <= end_by)]
    x = x[x.dims.isna() | (x.dims == "")] if "dims" in x else x
    if x.empty:
        return float("nan"), ""
    last = x.end.max()
    tag = min(x[x.end == last].tag.unique(), key=tags.index)
    x = x[x.tag == tag]
    ytd = x[x.end == last].sort_values("start").iloc[0]  # longest period ending at the latest date
    days = (ytd.end - ytd.start).days
    if days > 350:
        return ytd.val / 1e6, tag
    fy = x[(x.end == ytd.start - pd.Timedelta(days=1)) & ((x.end - x.start).dt.days > 350)]
    prior = x[((x.end - (ytd.end - pd.DateOffset(years=1))).dt.days.abs() <= 7)
              & (((x.end - x.start).dt.days - days).abs() <= 7)]
    if fy.empty or prior.empty:
        return float("nan"), tag
    return (fy.val.iloc[-1] + ytd.val - prior.val.iloc[-1]) / 1e6, tag


def interest_coverage() -> pd.DataFrame:
    """EBITDA ÷ interest expense, 2022 and the 12 months to Sep 2026 (Nebius: fiscal years, EBITDA negative).

    Expensed interest only: interest capitalised into construction (large at Meta and CoreWeave) is left out,
    so coverage is higher than on interest incurred.
    """
    q = _quarterly()
    a = pd.read_parquet(PROCESSED / "panel_annual.parquet")
    f = _facts()
    c = _company()
    rows = []
    for t in HYPERSCALERS + NEOCLOUDS:
        periods = [("2024", 2024), ("2025", 2025)] if t == "NBIS" else [("2022", 2022), (LABEL, None)]
        for label, fy in periods:
            tag = ""
            if t == "NBIS":
                i = a[(a.ticker == t) & (a.concept == "interest_expense") & (a.fiscal_year == fy)].value_musd
                interest = float(i.iloc[0]) if len(i) else float("nan")
            elif label == "2022":
                s = q[(q.ticker == t) & (q.concept == "interest_expense")].set_index("cal_period").value_musd
                keep = [p for p in s.index if p.startswith("2022")]
                interest = s.loc[keep].sum() if len(keep) == 4 else float("nan")
                if len(keep) < 4 and COMPANIES[t][2] == 12:  # December year-end: the 10-K's full year is calendar 2022
                    i = a[(a.ticker == t) & (a.concept == "interest_expense") & (a.fiscal_year == fy)].value_musd
                    interest = float(i.iloc[0]) if len(i) else float("nan")
            else:
                interest, tag = ttm_from_filings(f, t)
            r = c[(c.ticker == t) & (c.period == label)]
            if r.empty:
                continue
            r = r.iloc[0]
            ok = pd.notna(interest) and interest > 0 and r.ebitda > 0
            rows.append(dict(ticker=t, company=NAMES[t], period=label, ebitda=r.ebitda,
                             operating_income=r.operating_income, interest_expense=interest,
                             ebitda_to_interest=r.ebitda / interest if ok else float("nan"),
                             ebit_to_interest=r.operating_income / interest if ok else float("nan"),
                             net_debt=r.net_debt, source_tag=tag,
                             note="" if ok else ("EBITDA negative" if r.ebitda <= 0 else "no expensed interest tagged")))
    df = pd.DataFrame(rows)
    for label in ("2022", LABEL):
        s = df[(df.period == label) & df.ticker.isin(HYPERSCALERS) & df.ebitda_to_interest.notna()]
        df.loc[len(df)] = dict(ticker="HYP", company="Hyperscalers (group)", period=label, ebitda=s.ebitda.sum(),
                               operating_income=s.operating_income.sum(), interest_expense=s.interest_expense.sum(),
                               ebitda_to_interest=s.ebitda.sum() / s.interest_expense.sum(),
                               ebit_to_interest=s.operating_income.sum() / s.interest_expense.sum(),
                               net_debt=s.net_debt.sum(), source_tag="",
                               note="companies: " + ", ".join(s.ticker))
    return df


# ------------------------------------------------------------------ 4. debt maturities
MATURITY_TAGS = {
    "due_1y": ["LongTermDebtMaturitiesRepaymentsOfPrincipalInNextTwelveMonths"],
    "due_2y": ["LongTermDebtMaturitiesRepaymentsOfPrincipalInYearTwo"],
    "due_3y": ["LongTermDebtMaturitiesRepaymentsOfPrincipalInYearThree"],
    "due_4y": ["LongTermDebtMaturitiesRepaymentsOfPrincipalInYearFour"],
    "due_5y": ["LongTermDebtMaturitiesRepaymentsOfPrincipalInYearFive"],
    "due_after_5y": ["LongTermDebtMaturitiesRepaymentsOfPrincipalAfterYearFive"],
}


def debt_maturities() -> pd.DataFrame:
    """Principal due by year from each company's latest 10-K (fiscal year-end) schedule. Nebius tags none."""
    f = pd.read_parquet(INTERIM / "facts_long.parquet",
                        columns=["ticker", "tag", "end", "val", "form", "accn", "dims"])
    f = f[f.ticker.isin(HYPERSCALERS + NEOCLOUDS) & f.form.isin(["10-K", "10-K/A"])]
    f = f[f.dims.isna() | (f.dims == "")] if "dims" in f else f
    q = _quarterly()
    rows = []
    for t in HYPERSCALERS + NEOCLOUDS:
        ft = f[(f.ticker == t) & f.tag.isin([x for v in MATURITY_TAGS.values() for x in v]) & in_window(f.end)]
        if ft.empty:
            continue
        end = ft.end.max()
        ft = ft[ft.end == end].drop_duplicates("tag", keep="last").set_index("tag").val
        row = dict(ticker=t, company=NAMES[t], as_of=end.date().isoformat(),
                   accn=f[(f.ticker == t) & (f.end == end)].accn.iloc[-1])
        for k, tags in MATURITY_TAGS.items():
            v = [ft.get(x) for x in tags if x in ft.index]
            row[k] = v[0] / 1e6 if v else float("nan")
        row["total_scheduled"] = sum(row[k] for k in MATURITY_TAGS if pd.notna(row[k]))
        # cash + marketable securities at the schedule date, and OCF over the four quarters ending there
        mid = end - pd.Timedelta(days=45)
        cp = f"{mid.year}Q{(mid.month - 1) // 3 + 1}"
        qt = q[q.ticker == t]
        bal = qt[(qt.cal_period == cp) & qt.concept.isin(["cash", "marketable_securities"])].value_musd.sum()
        o = qt[qt.concept == "ocf"].set_index("cal_period").value_musd.sort_index()
        o = o[o.index <= cp].tail(4)
        row["cal_period"] = cp
        row["cash_and_securities"] = bal if bal else float("nan")
        row["ocf_year"] = o.sum() if len(o) == 4 else float("nan")
        row["due_within_3y"] = sum(row[k] for k in ("due_1y", "due_2y", "due_3y") if pd.notna(row[k]))
        rows.append(row)
    d = pd.DataFrame(rows)
    d["due_3y_to_cash"] = d.due_within_3y / d.cash_and_securities
    d["due_3y_to_ocf"] = d.due_within_3y / d.ocf_year
    return d


def build() -> dict[str, pd.DataFrame]:
    out = {"followup_neoclouds": neocloud_checks(), "followup_incurred_capex": incurred_capex(),
           "followup_returns": returns_on_capital(), "followup_interest_coverage": interest_coverage(),
           "followup_debt_maturities": debt_maturities()}
    for name, df in out.items():
        df.to_csv(PROCESSED / f"{name}.csv", index=False)
        df.to_parquet(PROCESSED / f"{name}.parquet", index=False)
    return out


if __name__ == "__main__":
    pd.set_option("display.width", 220, "display.max_columns", 30)
    for k, v in build().items():
        print(f"\n== {k}\n{v.round(3).to_string()}")
