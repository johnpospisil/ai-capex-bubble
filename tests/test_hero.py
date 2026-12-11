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
    assert h.loc["2015", "capex_to_ocf"] == pytest.approx(0.279, abs=2e-3)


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
