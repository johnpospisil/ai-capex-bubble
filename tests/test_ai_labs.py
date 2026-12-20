"""S3: the AI labs (Anthropic and SpaceX filings; OpenAI announcements, press reports and suppliers' filings)."""
import pandas as pd
import pytest

from acb.build import ai_labs as al
from acb.config import PROCESSED, REFERENCE


@pytest.mark.sources
def test_every_quote_in_its_source_with_its_numbers():
    assert al.verify() == []


def test_number_matching_needs_whole_numbers():
    assert al._has_number("Revenue $41 $386 $4,585", 4_585)
    assert al._has_number("at a $157B post-money valuation", 157_000)
    assert al._has_number("approximately $900.9 billion", 900_900)
    assert not al._has_number("Revenue $41 $386", 42)
    assert not al._has_number("$1,382 and $2,040", 1_300)
    assert not al._has_number("$4,585", 585)  # part of a longer number


def test_every_row_names_its_source_kind():
    srcs = {f.src for f in al.FUNDING} | {c.src for c in al.COMMITMENTS} | {f.src for f in al.FACTS}
    assert srcs <= set(al.FILINGS) | set(al.WEB)
    assert {al.source_kind(s) for s in srcs} == {al.FILING, al.COMPANY, al.PRESS}
    # OpenAI files nothing: its own figures can only come from web pages or from other companies' filings
    oai = {f.src for f in al.FUNDING + al.FACTS if f.lab == "OpenAI"}
    assert all(s in al.WEB or s.startswith("MSFT") for s in oai)
    assert all(al.source_url(s).startswith("https://web.archive.org/web/2") for s in al.WEB)


@pytest.mark.skipif(not (PROCESSED / "ai_labs_summary.csv").exists(), reason="run acb.build.ai_labs")
def test_published_tables_cited_and_consistent():
    for name in ("ai_lab_funding", "ai_lab_commitments", "ai_lab_financials"):
        d = pd.read_csv(REFERENCE / f"{name}.csv")
        assert d.source_url.str.startswith("https://").all(), name
        assert d.source_kind.isin([al.FILING, al.COMPANY, al.PRESS]).all(), name
    s = pd.read_csv(PROCESSED / "ai_labs_summary.csv").set_index("lab")
    assert (s.commitments_musd / s.annual_revenue_musd).round(2).sub(s.commitments_x_revenue).abs().max() < 0.01
    f = pd.read_csv(REFERENCE / "ai_lab_funding.csv")
    raised = f[f.date >= "2024"].groupby("lab").amount_musd.sum()
    assert raised.round(1).sub(s.raised_since_2024_musd).abs().max() < 0.1
    fin = pd.read_csv(REFERENCE / "ai_lab_financials.csv")
    ant_q = fin[(fin.lab == "Anthropic") & (fin.metric == "revenue") & fin.period.str.startswith("2026Q")]
    nine = fin[(fin.lab == "Anthropic") & (fin.metric == "revenue") & (fin.period == "9M2026")].value_musd.iloc[0]
    assert ant_q.value_musd.sum() == pytest.approx(nine, abs=1)  # quarters add up to the nine months
