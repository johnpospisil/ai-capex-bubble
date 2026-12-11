"""Commitments extraction: amount rules (synthetic) and pinned values read from filings."""
import pandas as pd
import pytest

from acb.build.leases import _lease_amount, extract
from acb.config import REFERENCE


@pytest.mark.parametrize("s,nxt,expected", [
    (("As of June 30, 2025, we had additional leases, primarily for datacenters, that had not yet commenced of "
     "$92.7 billion."), "", 92_700),
    (("As of December 31, 2024, we had additional operating and finance leases, primarily for datacenters, that had "
     "not yet commenced of $6.0 billion and $99.4 billion, respectively."), "", 105_400),
    (("we have entered into leases that have not yet commenced with future short-term and long-term lease payments of "
     "$606 million and $5.2 billion, excluding purchase options"), "", 5_806),
    (("As of September 27, 2025, the Company had $523 million of fixed payment obligations under additional leases "
     "that had not yet commenced."), "", 523),
    (("We had future payments of $0.2 billion under leases for our operations that have not yet commenced and "
     "investment commitments of up to $5.1 billion."), "", 200),
    (("We also have commitments for leases that have commenced for approximately $1.2 billion and leases that have "
     "not yet commenced for $4.5 billion."), "", 4_500),
    ("As of June 30, 2026, we have additional operating and finance leases that have not yet commenced.",
     "These lease obligations were approximately $278.99 billion, consisting of data centers.", 278_990),
])
def test_lease_amount_rules(s, nxt, expected):
    assert _lease_amount(s, nxt) == pytest.approx(expected)


def test_table_row_total():
    text = "Leases not yet commenced | 2,590| 12,448| 11,477| 12,193| 11,385| 114,829| 164,922\n"
    assert extract(text, "AMZN") == [("leases_not_commenced", 164_922.0, text.strip())]


PINNED = [  # (ticker, period_end, item, US$M) as printed in the filing
    ("MSFT", "2026-09-30", "leases_not_commenced", 364_600),
    ("MSFT", "2024-12-31", "leases_not_commenced", 105_400),
    ("GOOGL", "2026-09-30", "leases_not_commenced", 130_500),
    ("GOOGL", "2026-09-30", "purchase_commitments", 924_400),
    ("META", "2026-06-30", "leases_not_commenced", 278_990),
    ("META", "2026-09-30", "purchase_commitments", 454_520),
    ("AMZN", "2026-09-30", "leases_not_commenced", 164_922),
    ("AMZN", "2026-09-30", "construction_commitments", 159_640),
    ("ORCL", "2026-08-31", "leases_not_commenced", 288_000),
    ("CRWV", "2026-09-30", "leases_not_commenced", 47_400),
    ("DLR", "2026-09-30", "construction_commitments", 4_100),
    ("EQIX", "2026-09-30", "construction_commitments", 6_400),
]
needs_output = pytest.mark.skipif(not (REFERENCE / "commitments.csv").exists(), reason="run acb.build.leases")


@needs_output
@pytest.mark.parametrize("ticker,end,item,value", PINNED)
def test_pinned_values(ticker, end, item, value):
    d = pd.read_csv(REFERENCE / "commitments.csv")
    r = d[(d.ticker == ticker) & (d.period_end == end) & (d.item == item)]
    assert len(r) == 1 and r.value_musd.iloc[0] == pytest.approx(value)


@needs_output
def test_every_row_cited_and_unique():
    d = pd.read_csv(REFERENCE / "commitments.csv")
    assert d.source_url.notna().all() and d.source_note.notna().all()
    assert not d.duplicated(["ticker", "period_end", "item"]).any()
    assert (d.value_musd > 0).all()
