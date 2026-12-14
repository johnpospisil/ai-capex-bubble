"""Useful-life change table: citations resolve, ids consistent, signs follow the convention."""
import pytest

from acb.build import useful_life as ul
from acb.ingest.filing_text import TEXT_CACHE

needs_cache = pytest.mark.skipif(not TEXT_CACHE.exists(), reason="filing text cache not built")


def test_change_ids_unique_and_every_change_has_effects():
    ids = [c.id for c in ul.CHANGES]
    assert len(ids) == len(set(ids))
    assert {e.change for e in ul.EFFECTS} == set(ids)


def test_sign_convention():
    direction = {c.id: c.new_years - c.old_years for c in ul.CHANGES}
    for e in ul.EFFECTS:
        if e.metric != "accelerated_depreciation":
            assert (e.value_musd > 0) == (direction[e.change] > 0), e


@needs_cache
def test_every_quote_found_in_its_filing():
    assert ul.verify_quotes() == []


@needs_cache
def test_quote_contains_the_number():
    # The entered value must appear in its own quote ($M, or $B with one or two decimals).
    for e in ul.EFFECTS:
        v = abs(e.value_musd)
        forms = {f"{v:,.0f} million", f"{v:g}", f"{v / 1000:.1f} billion", f"{v / 1000:.2f} billion"}
        assert any(f in e.quote.replace("$", "") for f in forms), e


@pytest.mark.sources
def test_income_effect_column_matches_sign():
    df = ul.build()
    assert set(df.income_effect) == {"raises income", "lowers income"}
    assert (df.value_musd.gt(0) == df.income_effect.eq("raises income")).all()
    assert (df.value_label.str[0] == df.value_musd.gt(0).map({True: "+", False: "−"})).all()
    assert set(df.loc[df.income_effect == "lowers income", "change_id"]) == {"AMZN-2025"}
