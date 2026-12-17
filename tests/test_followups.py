"""P23 follow-ups: twelve-month interest from filing figures, on synthetic facts."""

import pandas as pd

from acb.models.followups import ttm_from_filings


def _fact(tag, start, end, val):
    return dict(ticker="X", tag=tag, start=pd.Timestamp(start), end=pd.Timestamp(end), val=val * 1e6,
                form="10-Q", accn="a", dims=None)


def test_ttm_is_last_year_plus_ytd_minus_prior_ytd():
    f = pd.DataFrame([
        _fact("InterestExpenseDebt", "2025-01-01", "2025-12-31", 1090),
        _fact("InterestExpenseDebt", "2025-01-01", "2025-09-30", 668),
        _fact("InterestExpenseDebt", "2026-01-01", "2026-09-30", 2170),
        _fact("InterestExpenseDebt", "2026-07-01", "2026-09-30", 882),  # quarter alone: not used
    ])
    v, tag = ttm_from_filings(f, "X")
    assert tag == "InterestExpenseDebt"
    assert abs(v - (1090 + 2170 - 668)) < 1e-9


def test_ttm_uses_full_year_when_latest_is_a_fiscal_year():
    f = pd.DataFrame([_fact("InterestExpense", "2025-06-01", "2026-05-31", 4000)])
    assert ttm_from_filings(f, "X")[0] == 4000


def test_ttm_prefers_the_tag_with_the_latest_figure():
    f = pd.DataFrame([
        _fact("InterestExpenseNonoperating", "2024-01-01", "2024-12-31", 10),
        _fact("InterestExpenseDebt", "2025-01-01", "2025-12-31", 20),
    ])
    assert ttm_from_filings(f, "X") == (20, "InterestExpenseDebt")


def test_meta_2022_interest_comes_from_the_annual_figure():
    """Meta tags no full set of 2022 quarters; its 10-K shows $185M for the year."""
    from acb.config import PROCESSED
    d = pd.read_csv(PROCESSED / "followup_interest_coverage.csv")
    m = d[(d.ticker == "META") & (d.period == "2022")].iloc[0]
    assert m.interest_expense == 185
    assert d[d.ticker.isin(["MSFT", "GOOGL", "AMZN", "META", "ORCL"])].ebitda_to_interest.notna().all()
