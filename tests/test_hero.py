"""P15 hero: alignment and the spec's 'finding would be wrong if' test."""
from __future__ import annotations

import pytest

from acb.models import hero as H


@pytest.fixture(scope="module")
def a():
    return H.aligned()


def test_alignment(a) -> None:
    h, c = a[a.series == "Hyperscalers"], a[(a.series == "Telecom carriers") & (a.basis == "as_reported")]
    assert h[h.year_from_start == 0].year.iloc[0] == 2023
    assert c[c.year_from_start == 0].year.iloc[0] == 1996
    assert h.year.min() == 2015 and c.year.min() == 1995 and c.year.max() == 2002
    assert h.sort_values("year").period.iloc[-1].endswith("TTM")  # the latest point is trailing twelve months


def test_pinned_values(a) -> None:
    c = a[(a.series == "Telecom carriers") & (a.basis == "as_reported")].set_index("year")
    assert c.loc[2000, "capex_to_ocf"] == pytest.approx(1.4069, abs=1e-3)
    assert c.loc[1999, "capex_to_ocf"] == pytest.approx(1.2640, abs=1e-3)
    h = a[a.series == "Hyperscalers"].set_index("period")
    # P23: capex counts finance (capital) lease assets when taken on; 2015 includes Amazon's $4,717M of property
    # acquired under capital leases (10-K 2015), so 0.279 (cash capex) became 0.330
    assert h.loc["2015", "capex_to_ocf"] == pytest.approx(0.330, abs=2e-3)
    assert h.loc["2026 TTM", "capex_to_ocf"] == pytest.approx(1.003, abs=2e-3)


def test_wrong_if_structure() -> None:
    t = H.wrong_if_test()
    head = t[t.basis == "as_reported"]
    assert len(head) == 3  # capex/OCF, capex/revenue, financing
    assert set(head.holds) <= {True, False}
    for r in head.itertuples():  # every condition states its threshold and the numbers it rests on
        assert r.threshold and r.reading
    ocf_row = head[head.condition.str.startswith("Capex ÷ operating")].iloc[0]
    assert ocf_row.holds == (ocf_row.share_of_peak < H.WELL_BELOW)
    assert ("not all conditions hold" in H.verdict(t)) == (not head.holds.all())


def test_boom_start_rule() -> None:
    import pandas as pd

    from acb.models.p23_review import boom_runs, boom_start
    s = pd.Series({2015: 30.0, 2016: 40.0, 2017: 55.0, 2018: 80.0, 2019: 88.0, 2020: 112.0, 2021: 142.0,
                   2022: 162.0, 2023: 161.0, 2024: 260.0, 2025: 446.0, 2026: 726.0})
    assert boom_runs(s) == [2016, 2024]  # 2020-21 grew >30% but only for two years
    assert boom_start(s) == 2024
    t = pd.Series({1995: 8.2, 1996: 9.4, 1997: 13.0, 1998: 18.9, 1999: 31.0, 2000: 40.8, 2001: 34.8})
    assert boom_start(t) == 1997
