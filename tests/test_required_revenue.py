"""P17: required-revenue model."""
import numpy as np
import pandas as pd
import pytest

from acb.config import PROCESSED
from acb.models.required_revenue import (
    CENTRAL,
    DISCLOSED,
    HYPERSCALERS,
    LEASE_PAYMENT_SHARE,
    TTM_END,
    ai_capex,
    cloud_revenue,
    crf,
    grid,
    required_run_rate,
    verify_disclosed,
)


def test_crf_known_values():
    assert crf(0.0, 5) == pytest.approx(0.2)  # no cost of capital: straight-line
    assert crf(0.10, 5) == pytest.approx(0.263797, rel=1e-5)  # standard annuity factor
    # levelised charge sits between straight-line and the simple 1/L + r form
    assert 1 / 5 < crf(0.088, 5) < 1 / 5 + 0.088


def test_required_run_rate_window_and_scale():
    capex = np.zeros(40)
    capex[0] = 100.0  # one vintage
    r = required_run_rate(capex, life=3, rate=0.0, margin=0.5)
    assert np.allclose(r[:12], 100 / 3 / 0.5)  # charged for 12 quarters from purchase
    assert np.allclose(r[12:], 0.0)  # then fully recovered
    # steady spending of 10/quarter for 5 years: 200 of live capital at a 5-year life
    r = required_run_rate(np.full(40, 10.0), life=5, rate=0.08, margin=0.35)
    assert r[-1] == pytest.approx(200 * crf(0.08, 5) / 0.35)


def test_grid_and_central():
    g = grid()
    assert len(g) == 4 * 3 * 3 * 3
    assert CENTRAL in g


def test_ai_capex_above_2022_floor_zero():
    a = ai_capex()
    assert (a[list(HYPERSCALERS)] >= 0).all().all()
    assert a.loc[a.index.year == 2022, list(HYPERSCALERS)].sum().sum() > 0  # above-average 2022 quarters count
    assert a.loc[pd.Period(TTM_END, "Q"), list(HYPERSCALERS)].sum() > 100_000  # 2026Q3: >$100B above 2022 level


@pytest.mark.sources
def test_cloud_revenue_pins():
    """Segment revenue for the quarter to Sep 2026 as printed in the 10-Qs / earnings releases."""
    c = cloud_revenue().set_index(["ticker", "quarter"]).revenue_musd
    q = pd.Period("2026Q3", "Q")
    assert c[("AMZN", q)] == pytest.approx(45_984, abs=1)
    assert c[("GOOGL", q)] == pytest.approx(30_709, abs=1)
    assert c[("MSFT", q)] == pytest.approx(63_900, abs=1)
    assert c[("ORCL", q)] == pytest.approx(7_388, abs=1)  # Oracle quarter to Aug 2026


def test_lease_payment_share():
    assert LEASE_PAYMENT_SHARE == pytest.approx(0.072, abs=0.001)


@pytest.mark.sources
def test_disclosed_quotes_in_filings():
    assert len(DISCLOSED) == 3
    assert verify_disclosed() == []


def test_outputs_consistent():
    s = pd.read_csv(PROCESSED / "required_revenue_quarterly.csv")
    last = s[s.quarter == TTM_END]
    assert len(last) == len(grid())
    cen = last[last.is_central].iloc[0]
    assert last.required_hyperscalers_musd.min() < cen.required_hyperscalers_musd < last.required_hyperscalers_musd.max()
    # more AI share, shorter life, higher cost of capital, lower margin -> more required revenue
    base = last.set_index(["life", "spread", "margin", "ai_share"]).required_hyperscalers_musd
    assert base[(3, 0.04, 0.35, 0.75)] > base[(5, 0.04, 0.35, 0.75)] > base[(6, 0.04, 0.35, 0.75)]
    assert base[(5, 0.06, 0.35, 0.75)] > base[(5, 0.02, 0.35, 0.75)]
    assert base[(5, 0.04, 0.25, 0.75)] > base[(5, 0.04, 0.45, 0.75)]
    assert base[(5, 0.04, 0.35, 1.0)] == pytest.approx(base[(5, 0.04, 0.35, 0.5)] * 2)
