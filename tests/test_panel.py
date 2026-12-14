"""Checks on the built panels. Skipped when data/processed has not been built (e.g. in CI)."""
import pandas as pd
import pytest

from acb.config import PROCESSED

Q = PROCESSED / "panel_quarterly.parquet"
A = PROCESSED / "panel_annual.parquet"
pytestmark = pytest.mark.skipif(not (Q.exists() and A.exists()), reason="panels not built")

CORE = ["capex", "da", "ocf", "revenue", "operating_income"]
# Fiscal years with fewer than four quarters available, by design:
# AVGO's current registrant starts mid-FY2017; CoreWeave's FY2023 exists only as a 10-K comparative;
# Nebius quarters are hand-extracted from 2025 on.
PARTIAL_OK = {("AVGO", 2016), ("AVGO", 2017), ("CRWV", 2023)} | {("NBIS", y) for y in range(2008, 2025)}


# Restated years whose restated quarters were never filed: quarters stay on the original basis.
KNOWN_RESTATEMENTS = {
    ("MSFT", "revenue", 2016),  # ASC 606 full retrospective adoption (FY2018 10-K recast FY2016-17)
    ("AMD", "revenue", 2016),  # ASC 606 full retrospective: 4,319 restated vs 4,272 as reported
    ("MSFT", "ocf", 2015),  # cash-flow recast in later 10-K; 0.2% gap vs first-reported
    ("SMCI", "revenue", 2015),  # 2019 restatement of FY2015-17 after audit-committee investigation
}


@pytest.fixture(scope="module")
def panels():
    return pd.read_parquet(Q), pd.read_parquet(A)


def quarter_sum_mismatches(q: pd.DataFrame, a: pd.DataFrame, since: str = "2015-06-01") -> list[tuple]:
    out = []
    for r in a[a.concept.isin(CORE) & (a.end >= since)].itertuples():
        if (r.ticker, r.fiscal_year) in PARTIAL_OK or (r.ticker, r.concept, r.fiscal_year) in KNOWN_RESTATEMENTS:
            continue
        qq = q[(q.ticker == r.ticker) & (q.concept == r.concept)
               & (q.start >= r.start - pd.Timedelta(days=3)) & (q.end <= r.end + pd.Timedelta(days=3))]
        if len(qq) != 4:
            out.append((r.ticker, r.concept, r.fiscal_year, f"{len(qq)} quarters"))
            continue
        # Quarters are as filed in 10-Qs; the annual value may since have been restated
        # (e.g. MSFT FY2016 under ASC 606), so accept a match with either version.
        total = qq.value_musd.sum()
        tol = max(1.0, 0.002 * abs(r.value_musd))
        if min(abs(total - r.value_musd), abs(total - r.value_first_musd)) > tol:
            out.append((r.ticker, r.concept, r.fiscal_year, round(total - r.value_musd, 1)))
    return out


def test_one_annual_row_per_fiscal_year(panels):
    _, a = panels
    assert not a.duplicated(["ticker", "concept", "fiscal_year"]).any()


def test_one_quarter_per_calendar_period(panels):
    q, _ = panels
    assert not q.duplicated(["ticker", "concept", "cal_period"]).any()


def test_quarters_sum_to_fiscal_year(panels):
    q, a = panels
    bad = quarter_sum_mismatches(q, a)
    assert not bad, f"{len(bad)} fiscal years where quarters != annual: {bad[:20]}"


@pytest.mark.parametrize(
    "ticker,fy,concept,expected",
    [  # values from the filed statements (see docs/p05_panel_notes.md)
        ("MSFT", 2025, "capex", 64551.0),
        ("GOOGL", 2024, "capex", 52535.0),
        ("AMZN", 2024, "capex", 82999.0),
        ("META", 2024, "capex", 37256.0),
        ("AMZN", 2017, "capex", 11955.0),
    ],
)
def test_pinned_annual_values(panels, ticker, fy, concept, expected):
    _, a = panels
    got = a[(a.ticker == ticker) & (a.fiscal_year == fy) & (a.concept == concept)].value_musd
    assert len(got) == 1 and got.iloc[0] == pytest.approx(expected, abs=0.5)


# --- P06: values verified against the printed statements (docs/p06_verification.csv) -------------
VERIFIED = PROCESSED.parent.parent / "docs" / "p06_verification.csv"


def test_verified_against_printed_statements(panels):
    """Each pinned value was found in the filing's printed statement row (acb.build.verify_filed)."""
    q, a = panels
    v = pd.read_csv(VERIFIED)
    assert len(v) >= 20 and v.verified.all(), v[~v.verified]
    for r in v.itertuples():
        if r.period.startswith("FY"):
            row = a[(a.ticker == r.ticker) & (a.concept == r.concept) & (a.fiscal_year == int(r.period[2:]))]
            got = row.value_first_musd if "first-reported" in str(r.note) else row.value_musd
        else:
            got = q[(q.ticker == r.ticker) & (q.concept == r.concept) & (q.end == r.period[2:])].value_musd
        assert len(got) == 1 and got.iloc[0] == pytest.approx(r.value_musd, abs=0.01), (r.ticker, r.concept, r.period)


# --- P06: sign conventions ------------------------------------------------------------------------
@pytest.mark.parametrize("concept", ["capex", "da", "revenue", "ppe_net", "cash"])
def test_non_negative_concepts(panels, concept):
    q, _ = panels
    s = q[(q.concept == concept) & (q.end >= "2015-01-01")]
    bad = s[s.value_musd < 0]
    assert bad.empty, bad[["ticker", "cal_period", "value_musd"]].head()


def test_capex_is_reported_as_positive_outflow(panels):
    # Payments tags are positive in XBRL; a sign flip would make most capex negative.
    q, _ = panels
    assert (q[q.concept == "capex"].value_musd > 0).mean() > 0.99


def test_every_company_has_recent_core_data(panels):
    q, _ = panels
    recent = q[(q.cal_period >= "2026Q1") & q.concept.isin(CORE)]
    assert set(recent.ticker) == {"MSFT", "GOOGL", "AMZN", "META", "ORCL", "CRWV", "NBIS", "NVDA", "AMD", "AVGO",
                                  "SMCI", "EQIX", "DLR", "AAPL"}


def test_lease_liabilities_have_no_quarter_on_quarter_collapse(panels):
    """A lease total that drops by more than half in one quarter is a tagging slip (P23: MSFT tagged
    only the current portion as FinanceLeaseLiability in its FY2026 10-K)."""
    q, _ = panels
    for concept in ("fin_lease_liab", "op_lease_liab"):
        s = q[q["concept"] == concept].sort_values("end")
        for ticker, g in s.groupby("ticker"):
            v = g["value_musd"].to_numpy()
            bad = [(g["cal_period"].iloc[i], v[i - 1], v[i]) for i in range(1, len(v))
                   if v[i - 1] > 1000 and v[i] < 0.5 * v[i - 1]]
            assert not bad, f"{ticker} {concept}: {bad}"


def test_msft_lease_liability_matches_lease_note(panels):
    """MSFT 10-K FY2026 lease note: finance lease liabilities $66,594M at 2026-06-30
    (payments due $89,686M less imputed interest $23,092M)."""
    q, _ = panels
    r = q[(q["ticker"] == "MSFT") & (q["concept"] == "fin_lease_liab") & (q["cal_period"] == "2026Q2")]
    assert r["value_musd"].iloc[0] == pytest.approx(66594, abs=1)
