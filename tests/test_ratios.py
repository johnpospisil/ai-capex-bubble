"""P14 ratios: derivation rules on synthetic rows, then values pinned to the panels."""
from __future__ import annotations

import pandas as pd
import pytest

from acb.config import FIGURES, PROCESSED
from acb.models import ratios as R


def frame(rows: list[dict]) -> pd.DataFrame:
    base = dict(panel="Telecom", group="G", ticker=None, is_ttm=False, ttm_end=None, basis="as_reported",
                operating_income=10.0, da=5.0, impairment=0.0, fin_lease_principal=0.0, total_debt=50.0, cash=10.0)
    d = pd.DataFrame([{**base, **r} for r in rows])
    d["period"] = d.year.astype(str)
    d["capex_incl_leases"] = d.capex + d.fin_lease_principal
    d["net_debt"] = d.total_debt - d.cash
    d["net_debt_cash_only"] = d.net_debt
    return R._derive(d.sort_values(["company", "year"]), by=["company", "basis"])


def test_ratios_and_blank_denominators() -> None:
    d = frame([dict(company="A", year=2000, revenue=100.0, ocf=40.0, capex=60.0),
               dict(company="B", year=2000, revenue=100.0, ocf=-5.0, capex=30.0, operating_income=-20.0)])
    a, b = d.iloc[0], d.iloc[1]
    assert a.capex_to_revenue == pytest.approx(0.6)
    assert a.capex_to_ocf == pytest.approx(1.5)
    assert a.fcf_after_capex == pytest.approx(-20)
    assert a.net_debt_to_ebitda == pytest.approx(40 / 15)
    assert pd.isna(b.capex_to_ocf)            # negative operating cash flow: no ratio
    assert pd.isna(b.net_debt_to_ebitda)      # negative EBITDA: no ratio


def test_ebitda_before_impairments() -> None:
    d = frame([dict(company="A", year=2001, revenue=100.0, ocf=40.0, capex=10.0, operating_income=-30.0,
                    impairment=50.0)])
    r = d.iloc[0]
    assert r.ebitda == pytest.approx(-25)
    assert r.ebitda_before_impairments == pytest.approx(25)
    assert pd.isna(r.net_debt_to_ebitda)
    assert r.net_debt_to_ebitda_before_impairments == pytest.approx(40 / 25)


def test_growth_needs_consecutive_years() -> None:
    d = frame([dict(company="A", year=1998, revenue=100.0, ocf=1.0, capex=1.0, da=10.0),
               dict(company="A", year=1999, revenue=120.0, ocf=1.0, capex=1.0, da=15.0),
               dict(company="A", year=2001, revenue=150.0, ocf=1.0, capex=1.0, da=20.0)])
    assert d.iloc[1].revenue_growth == pytest.approx(0.2)
    assert d.iloc[1].da_growth == pytest.approx(0.5)
    assert d.iloc[1].da_minus_revenue_growth == pytest.approx(0.3)
    assert pd.isna(d.iloc[2].revenue_growth)  # 1999 -> 2001 is not a year-on-year change


def test_group_sums_and_like_for_like_growth() -> None:
    d = frame([dict(company="A", year=1999, revenue=100.0, ocf=50.0, capex=20.0, da=10.0),
               dict(company="A", year=2000, revenue=110.0, ocf=60.0, capex=40.0, da=12.0),
               dict(company="B", year=2000, revenue=50.0, ocf=-10.0, capex=50.0, da=100.0)])
    g = R.group_ratios(d.reindex(columns=R.COLUMNS))
    r = g[g.period == "2000"].iloc[0]
    assert r.n_companies == 2
    assert r.capex_to_ocf == pytest.approx(90 / 50)  # B's negative OCF counts in the group total
    assert r.revenue_growth == pytest.approx(0.10)    # B has no 1999: left out of growth
    assert r.da_growth == pytest.approx(0.20)


# ------------------------------------------------------------------ published tables
@pytest.fixture(scope="module")
def tables() -> tuple[pd.DataFrame, pd.DataFrame]:
    return (pd.read_parquet(PROCESSED / "ratios_company.parquet"), pd.read_parquet(PROCESSED / "ratios_group.parquet"))


def test_hyperscaler_ttm_matches_p12_chart(tables) -> None:
    _, g = tables
    p12 = pd.read_csv(FIGURES / "p12_funding_gap.csv")
    h = g[(g.group == "Hyperscalers") & g.is_ttm & (g.period == g[g.is_ttm].period.max())].iloc[0]
    assert h.capex_to_ocf == pytest.approx(p12.capex_to_ocf.iloc[-1], abs=0.002)
    full = g[(g.group == "Hyperscalers") & (g.period == "2025")].iloc[0]
    assert full.capex_to_ocf == pytest.approx(p12.set_index("period").loc["2025", "capex_to_ocf"], abs=0.002)


def test_telecom_pinned(tables) -> None:
    c, g = tables
    w = c[(c.company == "WorldCom") & (c.year == 2000)].set_index("basis")
    assert w.loc["as_reported", "capex_to_ocf"] == pytest.approx(11484 / 7666, abs=1e-3)
    # restated 2000: operating loss -49,079 + D&A 8,485 + impairments 47,180 (FY2002 10-K)
    assert w.loc["restated", "ebitda_before_impairments"] == pytest.approx(-49079 + 8485 + 47180)
    car = g[(g.group == "Telecom carriers") & (g.period == "2000") & (g.basis == "as_reported")].iloc[0]
    assert car.capex_to_ocf == pytest.approx(1.4069, abs=1e-3)


def test_scope(tables) -> None:
    c, _ = tables
    ai = c[c.panel == "AI"]
    assert ai.year.min() >= R.SINCE
    assert ai[ai.ticker == "NBIS"].year.min() >= 2022  # Yandex before 2022
    assert set(c.group) == set(R.AI_GROUPS + R.TELECOM_GROUPS)
    assert (c[c.panel == "Telecom"].capex_incl_leases == c[c.panel == "Telecom"].capex).all()
