"""S2: written capex guidance vs capex reported so far."""
import pandas as pd
import pytest

from acb.build import capex_guidance as cg
from acb.config import PROCESSED, REFERENCE


@pytest.mark.sources
def test_every_quote_in_its_filing_with_its_numbers():
    assert cg.verify() == []


def test_statement_numbers_in_quote_and_ordered():
    for s in cg.GUIDANCE:
        assert s.low <= s.high
        assert s.ticker in cg.BASIS
        for n in cg._numbers(s):
            assert n in s.quote, (s.ticker, s.filed, n)


def test_fiscal_year_follows_year_end():
    ends = pd.Series(pd.to_datetime(["2026-08-31", "2026-11-30", "2027-02-28", "2027-05-31", "2027-08-31"]))
    assert list(cg.fiscal_year(ends, "ORCL")) == [2027, 2027, 2027, 2027, 2028]
    assert list(cg.fiscal_year(pd.Series(pd.to_datetime(["2026-09-30"])), "MSFT")) == [2027]
    assert list(cg.fiscal_year(pd.Series(pd.to_datetime(["2026-09-30"])), "META")) == [2026]


def test_tracker_arithmetic_on_synthetic_data():
    stm = pd.DataFrame([dict(ticker=t, fiscal_year=2026, filed="2026-10-01", low_busd=lo, high_busd=hi,
                             mid_busd=(lo + hi) / 2, prior_low_busd=None, prior_high_busd=None,
                             source_url="u", quote="q") for t, lo, hi in [("META", 100, 120)]])
    rows = [("META", f"2026-{m:02d}-28", 2026, v) for m, v in [(3, 20.0), (6, 25.0), (9, 30.0)]]
    rows += [(t, "2026-09-30", 2026, 1.0) for t in cg.TICKERS if t != "META"]
    act = pd.DataFrame(rows, columns=["ticker", "end", "fy", "actual"]).assign(end=lambda d: pd.to_datetime(d.end))
    r = cg.tracker(stm, act).set_index("ticker").loc["META"]
    assert r.ytd_busd == 75 and r.quarters_reported == 3
    assert r.implied_per_quarter_busd == pytest.approx(35)  # 110 - 75
    assert r.implied_per_quarter_low_busd == pytest.approx(25)
    assert r.implied_vs_latest == pytest.approx(35 / 30 - 1, abs=1e-4)


def test_change_labels():
    d = cg.statements()
    meta24 = d[(d.ticker == "META") & (d.fiscal_year == 2024)]
    assert list(meta24.change) == ["first", "raised", "raised", "raised", "raised"]
    meta23 = d[(d.ticker == "META") & (d.fiscal_year == 2023)]
    assert list(meta23.change) == ["lowered", "unchanged", "lowered", "lowered"]


def test_scan_skips_known_statements_and_table_text():
    known = cg.GUIDANCE[0]
    assert cg._overlaps(cg._norm(known.quote), cg._norm("Some text. " + known.quote))
    assert not cg._overlaps(cg._norm(known.quote), cg._norm("We expect revenue of $10 billion."))


@pytest.mark.skipif(not (REFERENCE / "capex_guidance.csv").exists(), reason="run acb.build.capex_guidance")
def test_published_tables_cited_and_consistent():
    g = pd.read_csv(REFERENCE / "capex_guidance.csv")
    assert g.source_url.str.startswith("https://www.sec.gov/Archives/").all()
    assert g.quote.str.len().gt(20).all() and g.source_note.notna().all()
    t = pd.read_csv(PROCESSED / "capex_tracker.csv")
    x = t[t.implied_per_quarter_busd.notna()]
    rest = 4 - x.quarters_reported
    assert ((x.guide_mid_busd - x.ytd_busd) / rest).round(2).sub(x.implied_per_quarter_busd).abs().max() < 0.02


@pytest.mark.sources
def test_fixed_ciks_match_sec():
    from acb.ingest import sec_client
    m = sec_client.company_tickers()
    assert {t: m[t] for t in cg.TICKERS} == cg.CIK
