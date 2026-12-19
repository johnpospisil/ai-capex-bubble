"""P25 quarterly refresh: window helpers, the refresh-once rule and the window detection (synthetic)."""

import os
import time

import pandas as pd
import pytest

from acb.build import refresh
from acb.config import quarter_shift, stale, ttm_label, ttm_month, ttm_quarters


def test_window_helpers():
    assert ttm_quarters("2026Q3") == ("2025Q4", "2026Q1", "2026Q2", "2026Q3")
    assert ttm_quarters("2027Q1") == ("2026Q2", "2026Q3", "2026Q4", "2027Q1")
    assert quarter_shift("2026Q1", -1) == "2025Q4"
    assert ttm_label("2026Q3") == "2026 TTM"
    assert ttm_label("2026Q4") == "2026"  # a full calendar year is shown as the year
    assert ttm_month("2027Q1") == "Mar 2027"


def test_stale_only_during_a_refresh(tmp_path, monkeypatch):
    f = tmp_path / "companyfacts.json"
    f.write_text("{}")
    monkeypatch.delenv("ACB_REFRESH_SINCE", raising=False)
    assert not stale(f)
    monkeypatch.setenv("ACB_REFRESH_SINCE", str(time.time() + 60))
    assert stale(f)  # older than the run's start: fetch again
    monkeypatch.setenv("ACB_REFRESH_SINCE", str(os.path.getmtime(f) - 60))
    assert not stale(f)  # already fetched in this run


def test_latest_common_quarter_waits_for_every_hyperscaler():
    rows = []
    for t in refresh.HYP:
        last = "2026Q3" if t == "ORCL" else "2026Q4"
        for q in ("2026Q2", "2026Q3", "2026Q4"):
            if q <= last:
                rows += [dict(ticker=t, concept=c, cal_period=q, value_musd=1.0) for c in ("capex", "ocf")]
    rows.append(dict(ticker="MSFT", concept="capex", cal_period="2027Q1", value_musd=1.0))  # no OCF yet
    assert refresh.latest_common_quarter(pd.DataFrame(rows)) == "2026Q3"


def test_set_window_only_moves_forward(tmp_path, monkeypatch):
    cfg = tmp_path / "config.py"
    cfg.write_text('TTM_END_DEFAULT = "2026Q3"\n')
    monkeypatch.setattr(refresh, "CONFIG", cfg)
    monkeypatch.setattr(refresh, "TTM_END_DEFAULT", "2026Q3")
    assert not refresh.set_window("2026Q2")
    assert not refresh.set_window("2026Q3")
    assert refresh.set_window("2026Q4")
    assert cfg.read_text() == 'TTM_END_DEFAULT = "2026Q4"\n'


def test_in_window_uses_the_panel_quarter_rule():
    from acb.config import in_window
    # Nvidia's quarter to late October and Oracle's to August fall in Q3; Oracle's to November does not
    assert in_window("2026-10-25", "2026Q3")
    assert in_window("2026-08-31", "2026Q3")
    assert not in_window("2026-11-30", "2026Q3")
    assert in_window("2026-11-30", "2026Q4")
    s = in_window(pd.Series(pd.to_datetime(["2026-09-30", "2026-12-31"])), "2026Q3")
    assert s.tolist() == [True, False]


def test_fact_exclusions_are_cited_and_dropped():
    from acb.build import standardise_tags as st
    from acb.config import INTERIM, REFERENCE
    x = pd.read_csv(REFERENCE / "xbrl_fact_exclusions.csv")
    assert x.source_url.str.startswith("https://www.sec.gov/").all()
    assert x.source_note.str.len().gt(20).all() and x.reason.notna().all()
    if not (INTERIM / "facts_long.parquet").exists():
        pytest.skip("needs data/interim (make ingest)")
    f = st.load_facts()
    for r in x.itertuples():
        hit = f[(f.ticker == r.ticker) & (f.key == r.tag) & (f.accn == r.accn)
                & (f.start == pd.Timestamp(r.start)) & (f.end == pd.Timestamp(r.end))]
        assert hit.empty, r
