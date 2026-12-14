"""P18: analysis QA — every headline claim recomputes, and the robustness findings hold."""
import pandas as pd
import pytest

from acb.config import PROCESSED
from acb.models import qa


@pytest.fixture(scope="module")
def claims():
    return qa.claims()


def test_every_claim_recomputes(claims):
    bad = claims[~claims.ok]
    assert bad.empty, bad[["claim", "stated", "recomputed"]].to_string()
    assert len(claims) >= 20


def test_restated_basis_replaces_rows():
    t = qa._telecom("restated_where_available")
    assert not t.duplicated(["company", "fiscal_year"]).any()
    wc = t[(t.company == "WorldCom") & (t.fiscal_year == 2000)].iloc[0]
    assert wc.basis == "restated"


def test_hero_headline_below_every_telecom_variant():
    """P23: the hyperscaler headline (and its leave-one-out and lease variants) sits below every telecom variant;
    the OCF-quality stress case and the latest quarter alone reach the carriers' range, which the report says."""
    r = pd.read_csv(PROCESSED / "qa_robustness.csv")
    hyp = r[r.test.str.startswith("Hyperscaler") & ~r.note.fillna("").str.startswith("first-reported")]
    tel = r[r.test.str.startswith("Telecom")]
    core = hyp[~hyp.variant.str.contains("stress|Latest quarter|stock pay")]
    assert core.value.max() < tel.value.min()
    assert hyp.value.max() > tel.value.min()  # the overlap the report discloses


def test_restatements_move_hyperscaler_ratio_little():
    """Largest first-reported vs latest gap: fiscal 2015, 1.1 points (P23: lease assets taken on now count)."""
    fl = qa.first_vs_latest()
    assert fl.ocf_ratio_change_pts.abs().max() < 1.5


def test_fiscal_alignment_no_duplicates_or_gaps():
    f = qa.fiscal_alignment()
    assert (f.duplicate_calendar_quarters == 0).all() and (f.gaps == 0).all() and f.mapping_rule_holds.all()
    hyp = f[f.ticker.isin(qa.HYP)]
    assert hyp.in_2026_ttm.all()
    assert hyp.days_before_calendar_quarter_end.abs().max() <= 31  # Oracle's quarter ends a month early


@pytest.mark.sources
def test_double_counting_checks():
    d = qa.double_counting()
    assert not d.status.str.contains("failed").any()
    nv = d[d.check.str.startswith("Nvidia")].iloc[0]
    assert 0.2 < nv.ratio < 0.8  # a large share of capex, but well below all of it


def test_core_panel_complete_for_hyperscalers():
    dq = qa.data_quality()
    assert dq[dq.ticker.isin(qa.HYP + qa.NEO)].n_missing.sum() == 0
    assert dq.attrs["duplicates"] == 0


def test_margin_extension_monotone():
    m = pd.read_csv(PROCESSED / "qa_margin_extension.csv")
    assert m.median_busd.is_monotonic_decreasing
    assert m.at_or_below_cloud_revenue.is_monotonic_increasing
