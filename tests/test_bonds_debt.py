"""Bond issues (parsing rules + pinned values from filings) and the debt/funding tables."""
import gzip

import pandas as pd
import pytest

from acb.build.bonds import _norm, cover_tranches, eightk_tranches, verify_hand
from acb.config import PROCESSED, REFERENCE
from acb.ingest.filing_text import TEXT_CACHE


def test_cover_skips_fee_table_and_preliminary():
    fee_table = ("CALCULATION OF REGISTRATION FEE 1.850% Notes due 2020 $1,500,000,000 99.86% $174,283 "
                 "2.375% Notes due 2022\nPROSPECTUS SUPPLEMENT (To Prospectus dated February 10, 2015)\n"
                 "$1,500,000,000 1.850% Notes due 2020\n$1,750,000,000 2.375% Notes due 2022\nWe are offering ...")
    kind, tr = cover_tranches(fee_table)
    assert kind == "notes" and [t["musd_local"] for t in tr] == [1500, 1750]
    assert cover_tranches("SUBJECT TO COMPLETION\nPROSPECTUS SUPPLEMENT\n$ % Notes due 20")[0] == "prelim"


def test_8k_drops_exchanges_and_earlier_notes():
    new = ("Item 2.03 On May 27, 2025, the Company issued $2,000 million in aggregate principal amount of 9.250% "
           "Senior Notes due 2030 (the “Notes”) pursuant to Section 13(a) of the Exchange Act.")
    assert [t["musd_local"] for t in eightk_tranches(new)] == [2000]
    exchange = ("the following notes were validly tendered, accepted for exchange: (i) $479,609,000 aggregate "
                "principal amount of 5.000% Senior Notes due 2030")
    assert eightk_tranches(exchange) == []
    typo = "completed its private offering of $1,750,000 aggregate principal amount of its 9.750% Senior Notes due 2031"
    assert eightk_tranches(typo) == []  # below MIN_RAW: a typo, corrected from the later 8-K


@pytest.fixture(scope="module")
def bonds():
    return pd.read_csv(REFERENCE / "bond_issues.csv")


@pytest.mark.parametrize("ticker,issued,musd", [
    ("META", "2025-11-03", 30_000),   # 424B2 cover, six tranches
    ("META", "2022-08-09", 10_000),   # 144A, from the 8-K (Item 8.01)
    ("ORCL", "2026-02-03", 25_000),
    ("AMZN", "2026-03-12", 37_000),
    ("MSFT", "2017-01-31", 17_000),
    ("NVDA", "2026-06-17", 25_000),
    ("CRWV", "2026-04-14", 5_750),    # $4.0B convert + $1.75B notes (typo corrected)
    ("CRWV", "2026-04-21", 1_000),    # reopening of the 2031 notes: a separate issue
    ("NBIS", "2026-08-24", 5_750),
])
def test_pinned_issues(bonds, ticker, issued, musd):
    row = bonds[(bonds.ticker == ticker) & (bonds.issued == issued)]
    assert len(row) == 1
    assert row.principal_musd.iloc[0] == pytest.approx(musd, rel=1e-6)


def test_non_dollar_converted(bonds):
    eur = bonds[bonds.currency == "EUR"]
    assert len(eur) > 10
    assert eur.usd_per_unit.between(0.95, 1.3).all() and eur.fx_date.notna().all()
    crwv = bonds[(bonds.ticker == "CRWV") & (bonds.issued == "2026-06-18")].iloc[0]
    assert crwv.currency == "EUR+USD" and crwv.principal_local_m == 3250 and 3_400 < crwv.principal_musd < 3_700


@pytest.mark.sources
def test_every_row_cited_and_quoted(bonds):
    assert bonds.source_url.str.startswith("https://www.sec.gov/Archives/").all()
    assert bonds.source_note.str.len().gt(20).all()
    assert not bonds.duplicated(["ticker", "issued", "accn"]).any()
    for r in bonds[bonds.registered != "8-K/6-K text"].itertuples():
        text = _norm(gzip.decompress((TEXT_CACHE / r.ticker / f"{r.quote_accn}.txt.gz").read_bytes()).decode())
        first = r.quote.split(" | ")[0]
        assert _norm(first) in text, (r.ticker, r.issued)


@pytest.mark.sources
def test_hand_quotes():
    verify_hand()


@pytest.fixture(scope="module")
def funding():
    return pd.read_csv(PROCESSED / "funding_annual.csv")


@pytest.mark.parametrize("ticker,year,debt", [
    ("CRWV", 2025, 21_373.0),   # recourse + non-recourse, current + non-current (crwv: extension tags)
    ("ORCL", 2025, 108_075.0),  # notes payable current + long-term notes
    ("META", 2021, 0.0),        # no debt before the August 2022 bond
    ("MSFT", 2025, 40_262.0),
])
def test_year_end_debt(funding, ticker, year, debt):
    row = funding[(funding.ticker == ticker) & (funding.cal_year == year)].iloc[0]
    assert row.total_debt == pytest.approx(debt, abs=0.5)


def test_funding_identities(funding):
    f = funding.dropna(subset=["ocf", "capex"])
    assert (f.capex_incl_leases - f.capex - f.fin_lease_rou_added).abs().max() < 0.2
    assert (f.fcf_after_capex - (f.ocf - f.capex_incl_leases)).abs().max() < 0.2
    d = funding.dropna(subset=["total_debt", "cash_and_securities"])
    assert (d.net_debt - (d.total_debt - d.cash_and_securities)).abs().max() < 0.2


def test_noncash_coreweave():
    n = pd.read_csv(REFERENCE / "noncash_ppe.csv")
    row = n[(n.ticker == "CRWV") & (n.fiscal_year_end == "2025-12-31")].iloc[0]
    assert row.noncash_ppe_additions == pytest.approx(11_151.0)
    assert row.noncash_to_cash_capex > 1  # vendor-financed additions exceeded cash capex


def test_prospectus_not_fee_exhibit(monkeypatch):
    # EDGAR's submissions list can name the filing-fee exhibit as a 424B2's primary document (P25 refresh)
    import json

    from acb.build import bonds
    idx = {"directory": {"item": [{"name": "d37885dexfilingfees.htm", "size": "9000"},
                                  {"name": "d37885d424b2.htm", "size": "800000"},
                                  {"name": "0001193125-25-217490-index.htm", "size": ""}]}}
    monkeypatch.setattr(bonds.sec_client, "fetch", lambda url, path, **k: json.dumps(idx).encode())
    assert bonds.main_document(1341439, "0001193125-25-217490", "d37885dexfilingfees.htm") == "d37885d424b2.htm"
    assert bonds.main_document(1341439, "x", "d1d424b2.htm") == "d1d424b2.htm"
