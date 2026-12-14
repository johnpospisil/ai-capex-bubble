"""P13 telecom panel: number parsing, pinned values read from the 10-Ks, quotes, restated basis."""
from __future__ import annotations

import pandas as pd
import pytest

from acb.build import telecom as T
from acb.config import PROCESSED, REFERENCE


# ------------------------------------------------------------------ parsing (no data needed)
@pytest.mark.parametrize("line,expected", [
    ("Capital expenditures.......... (9,868) (8,716) (5,418)", [-9868, -8716, -5418]),
    ("Revenues | $ 32,202 | $ 37,668 | $ 39,344", [32202, 37668, 39344]),
    ("Short-term debt ........ -- 1,200", [0, 1200]),
    ("Net cash used in operating activities | (464.4) | (83.2) | (15.0)", [-464.4, -83.2, -15.0]),
    ("696,703 543,214 330,948", [696703, 543214, 330948]),
])
def test_numbers(line: str, expected: list[float]) -> None:
    assert T.numbers(line) == pytest.approx(expected)


def test_fiscal_year() -> None:
    assert T.fiscal_year("2000-07-29", 7) == 2000   # Cisco FY2000 ends July 2000
    assert T.fiscal_year("1999-09-30", 9) == 1999   # Lucent
    assert T.fiscal_year("2001-12-31", 12) == 2001


# ------------------------------------------------------------------ published tables
@pytest.fixture(scope="module")
def long() -> pd.DataFrame:
    path = REFERENCE / "telecom_financials.csv"
    if not path.exists():
        pytest.skip("run `python -m acb.build.telecom` first")
    return pd.read_csv(path)


@pytest.fixture(scope="module")
def wide() -> pd.DataFrame:
    return pd.read_csv(PROCESSED / "telecom_annual.csv")


def value(df: pd.DataFrame, company: str, fy: int, metric: str, basis: str = "as_reported") -> float:
    r = df[(df.company == company) & (df.fiscal_year == fy) & (df.metric == metric) & (df.basis == basis)]
    assert len(r) == 1, (company, fy, metric, basis)
    return float(r.value_musd.iloc[0])


# Values read by eye from the printed statements (P03 pilot and the P13 second pass).
PINNED = [
    ("WorldCom", 2000, "revenue", 39090), ("WorldCom", 2000, "operating_cash_flow", 7666),
    ("WorldCom", 2000, "capex", 11484), ("WorldCom", 2000, "total_debt", 24896),
    ("Level 3", 2000, "capex", 5944), ("Global Crossing", 2000, "capex", 4289),
    ("Winstar", 1997, "capex", 213.4), ("McLeodUSA", 2002, "cash", 170.6), ("McLeodUSA", 2002, "total_debt", 719.9),
    ("Nortel", 2000, "operating_income", -3065), ("Cisco", 2000, "total_debt", 0),
]


@pytest.mark.parametrize("company,fy,metric,expected", PINNED)
def test_pinned(long: pd.DataFrame, company: str, fy: int, metric: str, expected: float) -> None:
    assert value(long, company, fy, metric) == pytest.approx(expected, abs=0.5)


def test_worldcom_restated(long: pd.DataFrame) -> None:
    # FY2002 10-K (filed March 2004), statements of operations and cash flows, 2001 and 2000 columns
    assert value(long, "WorldCom", 2001, "revenue", "restated") == pytest.approx(37668)
    assert value(long, "WorldCom", 2001, "operating_income", "restated") == pytest.approx(-11444)
    assert value(long, "WorldCom", 2001, "operating_cash_flow", "restated") == pytest.approx(2845)
    assert value(long, "WorldCom", 2001, "capex", "restated") == pytest.approx(6465)
    assert value(long, "WorldCom", 2000, "capex", "restated") == pytest.approx(11668)
    assert value(long, "WorldCom", 2000, "revenue", "restated") == pytest.approx(39344)


def test_every_value_cited(long: pd.DataFrame) -> None:
    v = long[long.value_musd.notna()]
    assert v.source_url.str.startswith("https://www.sec.gov/Archives/edgar/data/").all()
    assert v.source_note.notna().all()
    no_line = (v.metric == "total_debt") & (v.company == "Cisco") | v.rule_note.isin(T.NO_LINE.values())
    assert v[~no_line]["quote"].notna().all()
    assert (v[v.rule_note.isin(T.NO_LINE.values())].value_musd == 0).all()  # zero only when no line exists


def test_missing_values_explained(long: pd.DataFrame) -> None:
    miss = long[long.value_musd.isna()]
    assert miss.rule_note.fillna("").str.len().gt(0).all(), miss[["company", "fiscal_year", "metric"]]


@pytest.mark.sources
def test_quotes_in_filing_text(long: pd.DataFrame) -> None:
    """Every quoted line is in the cached filing (skipped where the text cache is absent, e.g. CI)."""
    fl = T.filings()
    ciks = dict(zip(fl.accn, fl.cik, strict=False))
    ciks.update({a: fl[fl.company == co].cik.iloc[-1] for co, a in T.RESTATED_FILINGS.items()})
    sample = long[long["quote"].notna()]
    checked = 0
    for accn, grp in sample.groupby("accession"):
        path = T.TEXT / f"{accn}.txt.gz"
        if not path.exists():
            continue
        lines = " ".join(" ".join(x.split()) for x in T.text(int(ciks[accn]), accn).split("\n"))
        for q in grp["quote"]:
            for part in q.split(" || "):
                assert " ".join(part.split())[:40] in lines, (accn, part)
                checked += 1
    if not checked:
        pytest.skip("filing text cache not present")


def test_wide_ratios(wide: pd.DataFrame) -> None:
    r = wide[(wide.company == "WorldCom") & (wide.fiscal_year == 2000) & (wide.basis == "as_reported")].iloc[0]
    assert r.capex_to_revenue == pytest.approx(11484 / 39090, abs=1e-4)
    assert r.capex_to_ocf == pytest.approx(11484 / 7666, abs=1e-4)
    # no ratio on a negative denominator
    neg = wide[wide.operating_cash_flow <= 0]
    assert neg.capex_to_ocf.isna().all()
    assert set(wide.basis) == {"as_reported", "restated"}
    assert wide.company.nunique() == 18
