"""Depreciation sensitivity: what server depreciation and operating income would be under other lives.

Method (quarterly vintage model, per company):
1. Server additions each calendar quarter = capex incl. finance-lease principal (the panel's headline
   capex) x the share of gross PP&E that is servers and network equipment at that date
   (data/reference/server_assets.csv, interpolated between year-ends, held flat outside them).
2. Each quarter's additions are a vintage. A vintage starts depreciating the quarter after purchase,
   straight-line. When the life changes, its remaining book value is spread over its remaining new
   life (a change in estimate is prospective, ASC 250); if the new life has already run out (a
   shortening), the remaining book value is written off at once.
3. The same additions run under three life paths:
   - `actual`: the lives each company disclosed (data/reference/useful_life_changes.csv, P09);
   - `old`: the life in force before the first change (Microsoft, Alphabet, Amazon, Meta, Nvidia
     3 years; Oracle, Nebius 4; CoreWeave 5), i.e. as if no life had been extended since 2020;
   - `three_year`: 3 years for all servers and network equipment, applied as an UPPER BOUND on the
     effect of a GPU-like life (only part of the class is GPUs; networking and CPUs last longer).
4. Income effect = depreciation under a path minus actual depreciation. Positive `boost_vs_old` means
   the longer lives raised operating income by that amount; positive `cut_3y` means a 3-year life
   would lower operating income by that amount.
5. Check: for each disclosed change, the model's first-year effect (path with the change vs the same
   path without it, over the disclosed period) is set beside the company's own figure.

Amazon's January 2025 shortening (6 -> 5 years) applied to "a subset" of servers and networking
equipment. The subset is sized so that the model reproduces Amazon's own expected effect for 2025
(operating income $0.7B lower, computed on assets held at the end of 2024); the rest stays at 6 years.

Outputs (data/processed/): depreciation_sensitivity_quarterly.csv, depreciation_sensitivity.csv
(calendar years and 2026 TTM by company and for the hyperscaler group), useful_life_model_check.csv.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from acb.config import PROCESSED, REFERENCE, TTM_END, ttm_label

TICKERS = ("MSFT", "GOOGL", "AMZN", "META", "ORCL", "NVDA", "CRWV", "NBIS")
HYPERSCALERS = ("MSFT", "GOOGL", "AMZN", "META", "ORCL")
GPU_YEARS = 3.0
FIRST_QUARTER = {"NBIS": "2022Q1"}  # Nebius before 2022 is Yandex
# Meta's 2022 change came in two steps (4 -> 4.5 years from Q2, -> 5 years from Q4).
EXTRA_STEPS = {"META": [("2022-04-01", 4.5), ("2022-10-01", 5.0)]}
AMZN_SUBSET_CHANGE = "AMZN-2025"
PRETAX = ("depreciation_reduction", "operating_income", "operating_expense_reduction")


def _quarter(date: str) -> pd.Period:
    """Calendar quarter in which a change first applies: the panel maps each fiscal quarter to the
    calendar quarter holding most of it, so a change effective on a fiscal-year start (Microsoft
    1 July, Oracle 1 June, Nvidia 30 January) lands in the quarter 45 days later."""
    return (pd.Timestamp(date) + pd.Timedelta(days=45)).to_period("Q")


def changes() -> pd.DataFrame:
    u = pd.read_csv(REFERENCE / "useful_life_changes.csv")
    c = u.drop_duplicates("change_id")[["change_id", "ticker", "effective", "old_years", "new_years", "direction"]]
    return c.sort_values(["ticker", "effective"]).reset_index(drop=True)


def life_steps(ticker: str, skip: str | None = None) -> list[tuple[pd.Period, float]]:
    """(first quarter, life in years) steps of the disclosed path; `skip` drops one change (its old
    life then continues until the next change)."""
    c = changes()
    c = c[(c.ticker == ticker) & (c.change_id != skip)]
    steps = []
    for r in c.itertuples():
        if r.change_id == AMZN_SUBSET_CHANGE:
            continue  # handled as a separate sub-pool
        extra = EXTRA_STEPS.get(ticker, [])
        if extra and r.effective[:4] == extra[0][0][:4]:
            steps += [(_quarter(d), y) for d, y in extra]
        else:
            steps.append((_quarter(r.effective), float(r.new_years)))
    return sorted(steps)


def old_life(ticker: str) -> float:
    c = changes()
    return float(c[c.ticker == ticker].sort_values("effective").old_years.iloc[0])


def life_series(quarters: pd.PeriodIndex, start: float, steps: list[tuple[pd.Period, float]]) -> np.ndarray:
    life = np.full(len(quarters), start, dtype=float)
    for q, y in steps:
        life[quarters >= q] = y
    return life


def depreciate(additions: np.ndarray, life_years: np.ndarray, cutoff: int | None = None) -> np.ndarray:
    """Quarterly depreciation of vintages `additions[v]` under a quarterly life path (in years).

    A vintage starts depreciating the quarter after purchase. Each quarter its charge is book value /
    remaining quarters of the life then in force; if none remain, the whole book value. `cutoff`
    keeps only vintages bought up to that index (to mirror effects computed on assets already held).
    """
    n = len(additions)
    dep = np.zeros(n)
    nbv = np.zeros(n)
    age = np.zeros(n)
    for t in range(n):
        live = np.arange(t) if cutoff is None else np.arange(min(t, cutoff + 1))
        if len(live):
            remaining = life_years[t] * 4 - age[live]
            charge = np.where(remaining >= 1, nbv[live] / np.maximum(remaining, 1), nbv[live])
            charge = np.minimum(charge, nbv[live])
            nbv[live] -= charge
            age[live] += 1
            dep[t] = charge.sum()
        nbv[t] = additions[t]
    return dep


def server_share(ticker: str, quarters: pd.PeriodIndex) -> np.ndarray:
    a = pd.read_csv(REFERENCE / "server_assets.csv")
    a = a[a.ticker == ticker].sort_values("period_end")
    x = pd.to_datetime(a.period_end).map(pd.Timestamp.toordinal).to_numpy()
    mid = (quarters.start_time + (quarters.end_time - quarters.start_time) / 2).map(pd.Timestamp.toordinal).to_numpy()
    return np.interp(mid, x, a.server_share.to_numpy())


def quarterly_inputs(ticker: str) -> pd.DataFrame:
    q = pd.read_parquet(PROCESSED / "panel_quarterly.parquet")
    q = q[(q.ticker == ticker) & q.concept.isin(["capex", "fin_lease_rou_added", "operating_income", "da"])]
    w = q.pivot_table(index="cal_period", columns="concept", values="value_musd", aggfunc="sum").reindex(
        columns=["capex", "fin_lease_rou_added", "operating_income", "da"])
    w.index = pd.PeriodIndex(w.index, freq="Q")
    w = w.sort_index()
    first = pd.Period(FIRST_QUARTER.get(ticker, "2008Q1"), "Q")
    w = w[(w.index >= first) & w.capex.notna()]
    # Years reported only annually (CoreWeave 2023 from its S-1, Nebius 2022-24 from its 20-F):
    # spread the annual figure evenly over the year's quarters.
    a = pd.read_parquet(PROCESSED / "panel_annual.parquet")
    a = a[(a.ticker == ticker) & a.concept.isin(["capex", "fin_lease_rou_added"])
          & (a.start.dt.month == 1) & (a.start.dt.day == 1)]
    a = a.pivot_table(index="cal_year", columns="concept", values="value_musd").reindex(
        columns=["capex", "fin_lease_rou_added"])
    have = set(w.index.year)
    extra = []
    for yr, r in a.iterrows():
        if yr in have or pd.Period(f"{yr}Q4", "Q") < first or pd.isna(r.capex) or yr > w.index.max().year:
            continue
        for k in range(1, 5):
            extra.append(pd.Series({"capex": r.capex / 4, "fin_lease_rou_added": r.fin_lease_rou_added / 4},
                                   name=pd.Period(f"{yr}Q{k}", "Q")))
    if extra:
        w = pd.concat([w, pd.DataFrame(extra)]).sort_index()
    w["capex_from_annual"] = w.index.isin([e.name for e in extra])
    w = w[w.index >= first]
    w = w.reindex(pd.period_range(w.index.min(), w.index.max(), freq="Q"))
    w["capex_incl_leases"] = w.capex.fillna(0) + w.fin_lease_rou_added.fillna(0)  # P23: leased assets when taken on
    w["server_share"] = server_share(ticker, w.index)
    w["server_additions"] = w.capex_incl_leases * w.server_share
    return w


def amzn_subset(w: pd.DataFrame) -> float:
    """Share of Amazon's servers whose life went from 6 to 5 years in 2025, sized to Amazon's own
    expected 2025 effect (operating income $700M lower, on assets held at the end of 2024)."""
    u = pd.read_csv(REFERENCE / "useful_life_changes.csv")
    target = -u[(u.change_id == AMZN_SUBSET_CHANGE) & (u.metric == "operating_income")].value_musd.iloc[0]
    q0 = _quarter("2025-01-01")
    cut = int(np.where(w.index == q0)[0][0]) - 1
    base = life_series(w.index, old_life("AMZN"), life_steps("AMZN"))
    short = base.copy()
    short[w.index >= q0] = 5.0
    a = w.server_additions.to_numpy()
    yr = (w.index >= q0) & (w.index < q0 + 4)
    full = (depreciate(a, short, cut) - depreciate(a, base, cut))[yr].sum()
    return float(min(1.0, target / full)) if full > 0 else 0.0


def run(ticker: str) -> pd.DataFrame:
    w = quarterly_inputs(ticker)
    a = w.server_additions.fillna(0).to_numpy()
    actual_life = life_series(w.index, old_life(ticker), life_steps(ticker))
    dep_actual = depreciate(a, actual_life)
    if ticker == "AMZN":
        f = amzn_subset(w)
        short = actual_life.copy()
        short[w.index >= _quarter("2025-01-01")] = 5.0
        dep_actual = (1 - f) * dep_actual + f * depreciate(a, short)
        w["amzn_subset_share"] = f
    w["life_actual"] = actual_life
    w["dep_actual"] = dep_actual
    w["dep_old"] = depreciate(a, np.full(len(a), old_life(ticker)))
    w["dep_3y"] = depreciate(a, np.full(len(a), GPU_YEARS))
    w["ticker"] = ticker
    return w.reset_index(names="quarter")


def quarterly() -> pd.DataFrame:
    return pd.concat([run(t) for t in TICKERS], ignore_index=True)


def _years(q: pd.DataFrame) -> pd.DataFrame:
    """Calendar years with four quarters of data, plus the twelve months to TTM_END."""
    q = q.copy()
    q["year"] = q.quarter.dt.year.astype(str)
    full = q.groupby(["ticker", "year"]).quarter.transform("count") == 4
    yrs = q[full & (q.quarter <= pd.Period(TTM_END, "Q"))]
    # Twelve months to TTM_END, or to the company's latest quarter if earlier (Nvidia's latest fiscal
    # quarter maps to calendar Q2, as in P14).
    cap = pd.Period(TTM_END, "Q")
    last = q[q.operating_income.notna()].groupby("ticker").quarter.max().clip(upper=cap)
    end = q.ticker.map(last)
    ttm = q[(q.quarter > end - 4) & (q.quarter <= end)].assign(year=f"{cap.year} TTM")
    ttm = ttm[ttm.groupby("ticker").quarter.transform("count") == 4]
    return pd.concat([yrs, ttm])


def annual(q: pd.DataFrame) -> pd.DataFrame:
    cols = ["capex_incl_leases", "server_additions", "dep_actual", "dep_old", "dep_3y", "operating_income", "da"]
    y = _years(q).groupby(["ticker", "year"])[cols].sum(min_count=4).reset_index()
    hs = y[y.ticker.isin(HYPERSCALERS)].groupby("year")[cols].sum(min_count=5).reset_index().assign(
        ticker="Hyperscalers")
    hs = hs[hs.year.isin(y[y.ticker.isin(HYPERSCALERS)].groupby("year").ticker.nunique().loc[lambda s: s == 5].index)]
    y = pd.concat([y, hs], ignore_index=True)
    y["boost_vs_old"] = y.dep_old - y.dep_actual
    y["cut_3y"] = y.dep_3y - y.dep_actual
    y["op_inc_old_lives"] = y.operating_income - y.boost_vs_old
    y["op_inc_3y"] = y.operating_income - y.cut_3y
    oi = y.operating_income.where(y.operating_income > 0)
    y["boost_pct_oi"] = y.boost_vs_old / oi
    y["cut_3y_pct_oi"] = y.cut_3y / oi
    y["server_dep_share_of_da"] = y.dep_actual / y.da
    return y[y.year >= "2015"].sort_values(["ticker", "year"]).reset_index(drop=True)


def model_check(q: pd.DataFrame) -> pd.DataFrame:
    """Model first-year effect of each disclosed change vs the company's own figure."""
    u = pd.read_csv(REFERENCE / "useful_life_changes.csv")
    rows = []
    for cid, g in u.groupby("change_id", sort=False):
        t = g.ticker.iloc[0]
        pick = g[g.metric.isin(PRETAX)]
        pick = pick[pick.basis == "actual"] if (pick.basis == "actual").any() else pick
        if pick.empty:
            continue
        d = pick.iloc[0]
        w = q[q.ticker == t].set_index("quarter")
        a = w.server_additions.fillna(0).to_numpy()
        q0 = _quarter(d.effective)
        n = 3 if str(d.period).startswith("9M") else 4
        win = (w.index >= q0) & (w.index < q0 + n)
        if win.sum() < n:
            continue
        cut = int(np.where(w.index == q0)[0][0]) - 1 if d.basis == "expected" else None
        if cid == AMZN_SUBSET_CHANGE:
            model = d.value_musd  # the subset is sized to reproduce this figure
            note = "calibrated: the subset is sized to reproduce this figure"
        else:
            with_c = life_series(w.index, old_life(t), life_steps(t))
            without = life_series(w.index, old_life(t), life_steps(t, skip=cid))
            model = (depreciate(a, without, cut) - depreciate(a, with_c, cut))[win].sum()
            note = "assets held before the change only (as the company's estimate)" if cut is not None else ""
        rows.append(dict(change_id=cid, ticker=t, effective=d.effective, old_years=d.old_years,
                         new_years=d.new_years, lives=d.lives, metric=d.metric,
                         basis=d.basis, period=d.period, disclosed_musd=d.value_musd, model_musd=round(model, 1),
                         model_to_disclosed=round(model / d.value_musd, 2), note=note,
                         source_url=d.source_url))
    return pd.DataFrame(rows)


def build() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    q = quarterly()
    y = annual(q)
    c = model_check(q)
    qo = q.assign(quarter=q.quarter.astype(str))
    qo.to_csv(PROCESSED / "depreciation_sensitivity_quarterly.csv", index=False)
    y.to_csv(PROCESSED / "depreciation_sensitivity.csv", index=False)
    c.to_csv(PROCESSED / "useful_life_model_check.csv", index=False)
    return q, y, c


if __name__ == "__main__":
    q, y, c = build()
    pd.set_option("display.width", 220)
    print(c.drop(columns="source_url").to_string())
    show = y[y.year.isin([str(int(TTM_END[:4]) - k) for k in (3, 2, 1)] + [ttm_label()])]
    print(show[["ticker", "year", "server_additions", "dep_actual", "da", "server_dep_share_of_da", "boost_vs_old",
                "boost_pct_oi", "cut_3y", "cut_3y_pct_oi"]].round(2).to_string())
