"""Sanity checks on macro series (skipped until built)."""
import pandas as pd
import pytest

from acb.config import PROCESSED

Q = PROCESSED / "macro_quarterly.csv"
pytestmark = pytest.mark.skipif(not Q.exists(), reason="macro not built")


@pytest.fixture(scope="module")
def m():
    return pd.read_csv(Q, index_col="quarter")


def test_coverage(m):
    assert m.index[0] == "1995Q1"
    assert m["gdp"].notna().all() and m["treasury_10y_pct"].notna().all()
    assert m.loc["2014Q1":, "data_center_construction"].notna().all()


def test_magnitudes(m):
    # Published orders of magnitude ($ billions, SAAR): GDP ~29.4T in 2024; 10-yr yield 0-8%.
    assert 28_500 < m.loc["2024Q4", "gdp"] < 30_500
    assert m["treasury_10y_pct"].between(0.3, 8.0).all()
    assert (m["computers_and_peripherals"] < m["equipment_investment"]).all()


def test_telecom_peak_share(m):
    share = m["communication_equipment"] / m["gdp"]
    assert share.idxmax().startswith("2000")
