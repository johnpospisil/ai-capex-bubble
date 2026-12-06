"""Unit tests for quarter derivation and calendar alignment (synthetic data, no network)."""
import pandas as pd
import pytest

from acb.build.standardise_tags import annual_from_durations, calendar_quarter, quarters_from_durations

T = pd.Timestamp


def facts(rows):
    """rows: (start, end, val, filed)"""
    return pd.DataFrame(
        [(T(s), T(e), v, f"acc-{i}", T(f)) for i, (s, e, v, f) in enumerate(rows)],
        columns=["start", "end", "val", "accn", "filed"],
    )


def by_end(q):
    return {r.end.strftime("%Y-%m-%d"): (r.val, r.derived) for r in q.itertuples()}


def test_ytd_chain_and_q4_from_fy_minus_9m():
    # Typical cash-flow tagging: Q1 3M, then 6M and 9M YTD, then FY.
    q = by_end(quarters_from_durations(facts([
        ("2024-01-01", "2024-03-31", 10, "2024-05-01"),
        ("2024-01-01", "2024-06-30", 25, "2024-08-01"),
        ("2024-01-01", "2024-09-30", 45, "2024-11-01"),
        ("2024-01-01", "2024-12-31", 70, "2025-02-01"),
    ])))
    assert q == {"2024-03-31": (10, False), "2024-06-30": (15, True), "2024-09-30": (20, True),
                 "2024-12-31": (25, True)}


def test_direct_quarter_preferred_when_same_vintage():
    q = by_end(quarters_from_durations(facts([
        ("2024-01-01", "2024-03-31", 10, "2024-05-01"),
        ("2024-04-01", "2024-06-30", 15, "2024-08-01"),
        ("2024-01-01", "2024-06-30", 25, "2024-08-01"),
    ])))
    assert q["2024-06-30"] == (15, False)


def test_newer_vintage_wins_and_q1_backed_out():
    # MSFT FY2025 D&A pattern: Q1 as first filed (old basis); H1, Q2, 9M, Q3, FY later recast.
    q = by_end(quarters_from_durations(facts([
        ("2024-07-01", "2024-09-30", 7383, "2025-10-29"),
        ("2024-07-01", "2024-12-31", 12383, "2026-01-28"),
        ("2024-10-01", "2024-12-31", 5667, "2026-01-28"),
        ("2024-07-01", "2025-03-31", 20116, "2026-04-29"),
        ("2025-01-01", "2025-03-31", 7734, "2026-04-29"),
        ("2024-07-01", "2025-06-30", 29433, "2026-07-29"),
    ])))
    assert q["2024-09-30"] == (6716, True)  # 12383 - 5667, recast basis
    # Filers round each printed figure, so direct and derived quarters can differ by $1M.
    assert sum(v for v, _ in q.values()) == pytest.approx(29433, abs=1)


def test_misdated_annual_fact_dropped():
    # ORCL FY2020: a "3-month" revenue fact equal to the full-year value.
    q = by_end(quarters_from_durations(facts([
        ("2019-06-01", "2019-08-31", 9218, "2019-09-01"),
        ("2019-06-01", "2020-02-29", 28629, "2020-03-01"),
        ("2020-03-01", "2020-05-31", 39068, "2020-06-20"),  # mis-dated
        ("2019-06-01", "2020-05-31", 39068, "2020-06-20"),
    ])))
    assert q["2020-05-31"] == (39068 - 28629, True)


def test_ttm_disclosures_do_not_create_quarters_or_years():
    # AMZN-style trailing-twelve-month facts in 10-Qs.
    d = facts([
        ("2016-04-01", "2016-06-30", 100, "2016-07-29"),
        ("2016-04-01", "2017-03-31", 500, "2017-04-28"),  # TTM ending Q1
        ("2017-01-01", "2017-03-31", 130, "2017-04-28"),
    ])
    q = by_end(quarters_from_durations(d))
    assert q == {"2016-06-30": (100, False), "2017-03-31": (130, False)}
    assert annual_from_durations(d, fye_month=12).empty


@pytest.mark.parametrize("end,expected", [
    ("2026-09-30", (2026, 3)),  # MSFT fiscal Q1 FY2027 (June fiscal year)
    ("2026-06-30", (2026, 2)),  # MSFT fiscal Q4
    ("2026-08-31", (2026, 3)),  # ORCL fiscal Q1 (May fiscal year)
    ("2026-02-28", (2026, 1)),  # ORCL fiscal Q3
    ("2026-01-25", (2025, 4)),  # NVDA fiscal Q4 FY2026 ends late January
    ("2025-11-02", (2025, 3)),  # AVGO fiscal Q4 ends early November -> Aug-Oct quarter
    ("2017-04-01", (2017, 1)),  # AAPL/AMD 52/53-week quarter ending on the 1st
    ("2025-12-27", (2025, 4)),  # AMD 52-week year
])
def test_calendar_quarter_alignment(end, expected):
    y, q = calendar_quarter(pd.Series([T(end)]))
    assert (int(y.iloc[0]), int(q.iloc[0])) == expected
