"""Deal map: every filing quote resolves, every row is cited and flagged."""
import pandas as pd
import pytest

from acb.build import deals as dl
from acb.config import REFERENCE
from acb.ingest.filing_text import TEXT_CACHE

needs_cache = pytest.mark.skipif(not TEXT_CACHE.exists(), reason="filing text cache not built")


def test_ids_unique_and_fields_valid():
    ids = [d.id for d in dl.DEALS]
    assert len(ids) == len(set(ids))
    types = {"compute_contract", "equity_investment", "chip_supply_with_warrant", "jv_spv", "vendor_financing"}
    for d in dl.DEALS:
        assert d.deal_type in types, d.id
        assert d.disclosure in (dl.FILING, dl.REPORTED), d.id
        assert (d.size_musd is None) == (d.size_basis == "not disclosed"), d.id
        assert d.size_musd is None or d.size_musd > 0, d.id
        if d.disclosure == dl.FILING:
            assert d.filer and d.accn, d.id
        else:
            assert d.source_url.startswith("https://"), d.id


@needs_cache
def test_filing_quotes_found():
    assert dl.verify_quotes() == []


@needs_cache
def test_build_output():
    df = dl.build()
    assert df.source_url.str.startswith("https://").all()
    assert (REFERENCE / "deals.csv").exists() and (REFERENCE / "ai_lab_revenue.csv").exists()
    # Ratios only where both size and a revenue base exist.
    has = df.size_musd.notna() & df.payer_revenue_musd.notna()
    assert df.loc[has, "size_x_payer_revenue"].notna().all()
    # Lab revenue never borrowed from after the deal date.
    early = df[(df.payee == "OpenAI") & (df.date < "2024-12")]
    assert early.payee_revenue_musd.isna().all()


def test_lab_revenue_rows_cited():
    lab = pd.DataFrame(dl.LAB_REVENUE, columns=["party", "as_of", "v", "url", "note"])
    assert lab.url.str.startswith("https://").all() and (lab.v > 0).all()
