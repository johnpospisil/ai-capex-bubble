"""P16: server asset base and the depreciation vintage model."""
import numpy as np
import pandas as pd
import pytest

from acb.build.server_assets import text_rows, xbrl_rows
from acb.config import PROCESSED, REFERENCE
from acb.models.depreciation_sensitivity import _quarter, depreciate, life_steps, old_life


def test_straight_line_constant_life():
    a = np.zeros(20)
    a[0] = 120.0
    dep = depreciate(a, np.full(20, 3.0))  # 12 quarters
    assert dep[0] == 0  # starts the quarter after purchase
    assert np.allclose(dep[1:13], 10.0) and np.allclose(dep[13:], 0.0)
    assert dep.sum() == pytest.approx(120.0)


def test_extension_is_prospective():
    a = np.zeros(30)
    a[0] = 120.0
    life = np.full(30, 3.0)
    life[5:] = 6.0  # after 4 charges of 10, book value 80 over the remaining 20 quarters
    dep = depreciate(a, life)
    assert np.allclose(dep[1:5], 10.0)
    assert np.allclose(dep[5:25], 4.0)
    assert dep.sum() == pytest.approx(120.0)


def test_shortening_writes_off_expired_book_value():
    a = np.zeros(30)
    a[0] = 240.0
    life = np.full(30, 6.0)  # 10/quarter
    life[18:] = 4.0  # 17 quarters charged: remaining life 16 - 17 < 1 -> write off the rest at once
    dep = depreciate(a, life)
    assert dep[18] == pytest.approx(240 - 17 * 10)
    assert dep[19:].sum() == 0


def test_change_quarters_follow_fiscal_year_starts():
    assert str(_quarter("2020-07-01")) == "2020Q3"  # Microsoft FY2021
    assert str(_quarter("2022-06-01")) == "2022Q3"  # Oracle FY2023
    assert str(_quarter("2023-01-30")) == "2023Q1"  # Nvidia FY2024
    assert old_life("ORCL") == 4 and old_life("MSFT") == 3
    assert [y for _, y in life_steps("META")] == [4.0, 4.5, 5.0, 5.5]


def test_server_assets_cited_and_plausible():
    s = pd.read_csv(REFERENCE / "server_assets.csv")
    assert s.source_url.str.startswith("https://www.sec.gov/").all()
    assert s.source_note.str.len().gt(20).all()
    assert s.server_share.between(0.1, 0.8).all()
    for t in ["MSFT", "GOOGL", "AMZN", "META", "ORCL", "NVDA", "CRWV", "NBIS"]:
        assert (s.ticker == t).any()
    # Microsoft FY2026: servers, network equipment and software $215,874M of $431,767M at cost (10-K Note)
    r = s[(s.ticker == "MSFT") & (s.period_end == "2026-06-30")].iloc[0]
    assert (r.server_gross_musd, r.total_gross_musd) == (215874, 431767)


@pytest.mark.sources
def test_text_totals_match_xbrl():
    """Text-read totals (column order guessed per company) must equal the XBRL no-dimension total."""
    t = text_rows()
    x = xbrl_rows()
    x = x[x.method == "xbrl_total"].drop_duplicates(["ticker", "period_end"], keep="last")
    x = x.set_index(["ticker", "period_end"]).total_gross_musd
    checked = 0
    for r in t[t.current].itertuples():
        if (r.ticker, r.period_end) in x.index and r.ticker != "GOOGL":  # GOOGL text total = in service + not yet
            assert r.total_gross_musd == pytest.approx(x[(r.ticker, r.period_end)], rel=0.002), r
            checked += 1
    assert checked >= 10


def test_model_matches_most_disclosed_effects():
    c = pd.read_csv(PROCESSED / "useful_life_model_check.csv")
    free = c[~c.note.fillna("").str.startswith("calibrated")]
    assert len(free) >= 14
    assert free.model_to_disclosed.median() == pytest.approx(1.0, abs=0.2)
    assert (free.model_to_disclosed.between(0.75, 1.35)).sum() >= 10


def test_direction_of_effects():
    y = pd.read_csv(PROCESSED / "depreciation_sensitivity.csv")
    last = y[y.year == "2026 TTM"].set_index("ticker")
    assert (last.boost_vs_old >= 0).all() and (last.cut_3y >= last.boost_vs_old - 1e-6).all()
    for t in ["MSFT", "GOOGL", "AMZN", "META", "NVDA"]:  # pre-2020 life was 3 years: same scenario
        assert last.at[t, "boost_vs_old"] == pytest.approx(last.at[t, "cut_3y"])
    # modelled server depreciation stays below reported total D&A
    assert (last.dep_actual < last.da).all()
