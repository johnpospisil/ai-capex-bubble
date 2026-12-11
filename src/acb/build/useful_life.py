"""Server / network-equipment useful-life changes, with disclosed earnings effects.

Every change and every number is hand-entered from the filing that disclosed it. Each effect row
carries a verbatim `quote`; build() checks that the quote appears in the cached plain text of that
filing (data/raw/sec/text, from ingest/filing_text.py), so a mistyped number or wrong accession fails
the build. Candidate sentences were found with the `useful_life` passages from P08; companies with
no server-life change since 2015 (AAPL, AMD, AVGO, SMCI, EQIX, DLR) have no rows.

Output: data/reference/useful_life_changes.csv. One row per change x disclosed effect.

Sign convention (one rule for every row, whatever the metric): value_musd is the effect on
INCOME. Positive = the change raised operating/net income (depreciation fell); negative = it
lowered income (depreciation rose: Amazon's 2025 shortening and accelerated depreciation).
A "depreciation_reduction" of $3.9B is therefore stored as +3900. The `income_effect` column
spells the sign out ("raises income" / "lowers income") and `value_label` shows it as "+$3,900M".
"""
from __future__ import annotations

import gzip
import re
from dataclasses import dataclass

import pandas as pd

from acb.companies import COMPANIES
from acb.config import INTERIM, REFERENCE
from acb.ingest.filing_text import TEXT_CACHE


@dataclass(frozen=True)
class Change:
    id: str
    ticker: str
    effective: str  # first day the new life applied
    assets: str
    lives: str  # as disclosed, e.g. "servers 3->4 y; network 2->4 y"
    old_years: float  # server life before (headline asset)
    new_years: float  # server life after
    reason: str = ""


@dataclass(frozen=True)
class Effect:
    change: str
    metric: str  # operating_income | net_income | depreciation_reduction | operating_expense_reduction
    basis: str  # expected (announced before the period) | actual (reported after it)
    period: str  # e.g. FY2021, Q1 FY2021, 9M 2026
    value_musd: float
    eps_diluted: float | None
    accn: str
    section: str
    quote: str


CHANGES = [
    Change("AMZN-2020", "AMZN", "2020-01-01", "servers", "servers 3->4 y", 3, 4),
    Change("MSFT-FY2021", "MSFT", "2020-07-01", "server and network equipment",
           "servers 3->4 y; network 2->4 y", 3, 4),
    Change("GOOGL-2021", "GOOGL", "2021-01-01", "servers and certain network equipment",
           "servers 3->4 y; certain network 3->5 y", 3, 4),
    Change("META-2021", "META", "2021-01-01", "selected cohorts of servers and network assets",
           "selected cohorts 3->4 y (several steps, 2021 and earlier)", 3, 4,
           "longer refresh cycles in our data centers"),
    Change("AMZN-2022", "AMZN", "2022-01-01", "servers and networking equipment",
           "servers 4->5 y; networking 5->6 y", 4, 5),
    Change("META-2022", "META", "2022-04-01", "majority of servers and network assets",
           "4->4.5 y from Q2 2022, then ->5 y from Q4 2022", 4, 5,
           "expected longer refresh cycles in our data centers"),
    Change("ORCL-FY2023", "ORCL", "2022-06-01", "servers", "servers 4->5 y", 4, 5),
    Change("MSFT-FY2023", "MSFT", "2022-07-01", "server and network equipment",
           "servers and network 4->6 y", 4, 6,
           "investments in software that increased efficiencies ... as well as advances in technology"),
    Change("GOOGL-2023", "GOOGL", "2023-01-01", "servers and certain network equipment",
           "servers 4->6 y; certain network 5->6 y", 4, 6),
    Change("CRWV-2023", "CRWV", "2023-01-01", "computing equipment in data centers",
           "computing equipment 5->6 y", 5, 6,
           "advancements in hardware performance, software optimization, and data center design"),
    Change("NVDA-FY2024", "NVDA", "2023-01-30", "majority of server, storage and network equipment",
           "servers/storage/network 3->4-5 y (midpoint 4.5 used); assembly & test 5->7 y", 3, 4.5,
           "advances in technology and usage rate"),
    Change("AMZN-2024", "AMZN", "2024-01-01", "servers", "servers 5->6 y", 5, 6),
    Change("ORCL-FY2025", "ORCL", "2024-06-01", "servers and networking equipment",
           "servers and networking 5->6 y", 5, 6),
    Change("META-2025", "META", "2025-01-01", "most servers and network assets", "->5.5 y (from 5 y)", 5, 5.5),
    Change("AMZN-2025", "AMZN", "2025-01-01", "a subset of servers and networking equipment",
           "subset 6->5 y (shortened); plus early retirement of some servers", 6, 5,
           "increased pace of technology development, particularly in the area of artificial intelligence "
           "and machine learning"),
    Change("NBIS-2026", "NBIS", "2026-01-01", "servers and network equipment", "servers and network 4->5 y", 4, 5,
           "updated information and usage patterns"),
]

MDA = "MD&A, Critical accounting estimates"
NOTE1 = "Note 1, Use of estimates / change in accounting estimate"
EFFECTS = [
    Effect("AMZN-2020", "operating_income", "expected", "FY2020", 2300, None, "0001018724-20-000004", MDA,
           "will have an anticipated impact to our 2020 operating income of $2.3 billion"),
    Effect("MSFT-FY2021", "operating_income", "actual", "FY2021", 2700, 0.30, "0001564590-21-039151", NOTE1,
           "the effect of this change in estimate for fiscal year 2021 was an increase in operating income of "
           "$2.7 billion and net income of $2.3 billion, or $0.30 per both basic and diluted share"),
    Effect("MSFT-FY2021", "net_income", "actual", "FY2021", 2300, 0.30, "0001564590-21-039151", NOTE1,
           "net income of $2.3 billion, or $0.30 per both basic and diluted share"),
    Effect("GOOGL-2021", "operating_income", "expected", "FY2021", 2100, None, "0001652044-21-000010",
           "MD&A, Change in accounting estimate",
           "we expect operating results to be favorably impacted by approximately $2.1 billion for the full "
           "fiscal year 2021"),
    Effect("GOOGL-2021", "depreciation_reduction", "actual", "FY2021", 2600, 2.98, "0001652044-22-000019", NOTE1,
           "the effect of this change in estimate was a reduction in depreciation expense of $2.6 billion and an "
           "increase in net income of $2.0 billion, or $3.02 per basic share and $2.98 per diluted share"),
    Effect("GOOGL-2021", "net_income", "actual", "FY2021", 2000, 2.98, "0001652044-22-000019", NOTE1,
           "an increase in net income of $2.0 billion, or $3.02 per basic share and $2.98 per diluted share"),
    Effect("META-2021", "depreciation_reduction", "actual", "FY2021", 620, 0.18, "0001326801-22-000018", NOTE1,
           "The effect of the 2021 changes was a reduction in depreciation expense of $620 million and an "
           "increase in net income of $516 million, or $0.18 per diluted share for the year ended December 31, 2021"),
    Effect("META-2021", "net_income", "actual", "FY2021", 516, 0.18, "0001326801-22-000018", NOTE1,
           "an increase in net income of $516 million, or $0.18 per diluted share for the year ended December 31, 2021"),
    Effect("AMZN-2022", "operating_income", "expected", "FY2022", 3100, None, "0001018724-22-000005", MDA,
           "will have an anticipated impact to our 2022 operating income of $3.1 billion"),
    Effect("META-2022", "depreciation_reduction", "actual", "FY2022", 860, 0.26, "0001326801-23-000013", NOTE1,
           "The financial impact of the changes was a reduction in depreciation expense of $860 million and an "
           "increase in net income of $693 million, or $0.26 per diluted share for the year ended December 31, 2022"),
    Effect("META-2022", "net_income", "actual", "FY2022", 693, 0.26, "0001326801-23-000013", NOTE1,
           "an increase in net income of $693 million, or $0.26 per diluted share for the year ended December 31, 2022"),
    Effect("ORCL-FY2023", "operating_expense_reduction", "actual", "FY2023", 434, None, "0000950170-23-028914",
           NOTE1, "this change in accounting estimate decreased our total operating expenses by $434 million "
           "during fiscal 2023"),
    Effect("MSFT-FY2023", "operating_income", "actual", "FY2023", 3700, 0.40, "0000950170-23-035122", NOTE1,
           "the effect of this change in estimate for fiscal year 2023 was an increase in operating income of "
           "$3.7 billion and net income of $3.0 billion, or $0.40 per both basic and diluted share"),
    Effect("MSFT-FY2023", "net_income", "actual", "FY2023", 3000, 0.40, "0000950170-23-035122", NOTE1,
           "net income of $3.0 billion, or $0.40 per both basic and diluted share"),
    Effect("GOOGL-2023", "depreciation_reduction", "expected", "FY2023", 3400, None, "0001652044-23-000016", MDA,
           "which we expect to result in a reduction of depreciation of approximately $3.4 billion for the full "
           "fiscal year 2023"),
    Effect("GOOGL-2023", "depreciation_reduction", "actual", "FY2023", 3900, 0.24, "0001652044-24-000022", NOTE1,
           "the effect of this change in estimate was a reduction in depreciation expense of $3.9 billion and an "
           "increase in net income of $3.0 billion, or $0.24 per basic and $0.24 per diluted share, for the year "
           "ended December 31, 2023"),
    Effect("GOOGL-2023", "net_income", "actual", "FY2023", 3000, 0.24, "0001652044-24-000022", NOTE1,
           "an increase in net income of $3.0 billion, or $0.24 per basic and $0.24 per diluted share"),
    Effect("CRWV-2023", "operating_expense_reduction", "actual", "FY2023", 20, 0.10, "0001769628-26-000104",
           "Note 1, Significant accounting policies: Property and equipment, net",
           "The effects of this change in estimate for the year ended December 31, 2023 on computing equipment that "
           "was included in property and equipment, net on the consolidated balance sheets as of December 31, 2023 "
           "was a reduction in total expenses of $20 million"),
    Effect("NVDA-FY2024", "operating_income", "expected", "FY2024", 133, None, "0001045810-23-000017", MDA,
           "it is estimated this change will increase our fiscal year 2024 operating income by $133 million"),
    Effect("NVDA-FY2024", "operating_income", "actual", "FY2024", 135, 0.05, "0001045810-24-000029", NOTE1,
           "which resulted in an increase in operating income of $135 million and net income of $114 million after "
           "tax, or $0.05 per both basic and diluted share"),
    Effect("NVDA-FY2024", "net_income", "actual", "FY2024", 114, 0.05, "0001045810-24-000029", NOTE1,
           "net income of $114 million after tax, or $0.05 per both basic and diluted share"),
    Effect("AMZN-2024", "operating_income", "expected", "FY2024", 3100, None, "0001018724-24-000008", MDA,
           "will have an anticipated impact to our 2024 operating income of $3.1 billion"),
    Effect("ORCL-FY2025", "operating_expense_reduction", "actual", "FY2025", 733, 0.20, "0000950170-25-087926",
           NOTE1, "this change in accounting estimate decreased our total operating expenses by $733 million and "
           "increased our net income by $573 million, or $0.21 per basic and $0.20 per diluted share, during fiscal 2025"),
    Effect("ORCL-FY2025", "net_income", "actual", "FY2025", 573, 0.20, "0000950170-25-087926", NOTE1,
           "increased our net income by $573 million, or $0.21 per basic and $0.20 per diluted share, during fiscal 2025"),
    Effect("META-2025", "depreciation_reduction", "expected", "FY2025", 2900, None, "0001326801-25-000017", MDA,
           "we expect this change in accounting estimate will reduce our full-year 2025 depreciation expense by "
           "approximately $2.9 billion"),
    Effect("META-2025", "depreciation_reduction", "actual", "FY2025", 2920, 1.00, "0001628280-26-003942", NOTE1,
           "the financial impact of this change in estimate included a reduction in depreciation expense of "
           "$2.92 billion and an increase in net income of $2.59 billion, or $1.00 per diluted share, for the year "
           "ended December 31, 2025"),
    Effect("META-2025", "net_income", "actual", "FY2025", 2590, 1.00, "0001628280-26-003942", NOTE1,
           "an increase in net income of $2.59 billion, or $1.00 per diluted share, for the year ended December 31, 2025"),
    Effect("AMZN-2025", "operating_income", "expected", "FY2025", -700, None, "0001018724-25-000004", MDA,
           "we anticipate a decrease in 2025 operating income of approximately $0.7 billion"),
    Effect("AMZN-2025", "accelerated_depreciation", "actual", "Q4 2024", -920, None, "0001018724-25-000004", MDA,
           "We recorded approximately $920 million of accelerated depreciation and related charges for the quarter "
           "ended December 31, 2024 related to these decisions"),
    Effect("AMZN-2025", "accelerated_depreciation", "expected", "FY2025", -600, None, "0001018724-25-000004", MDA,
           "The accelerated depreciation will continue into 2025 and decrease operating income by approximately "
           "$0.6 billion in 2025"),
    Effect("NBIS-2026", "depreciation_reduction", "expected", "FY2026", 167.6, None, "0001104659-26-052948",
           "Item 5, Critical accounting estimates",
           "we expect this change in accounting estimate will reduce the depreciation expenses for fiscal year 2026 "
           "by approximately $167.6 million"),
    Effect("NBIS-2026", "depreciation_reduction", "actual", "9M 2026", 129.2, None, "0001104659-26-126238",
           "6-K Ex. 99.2, Note 1, Use of estimates",
           "the financial impact of this change in estimate for the nine months ended September 30, 2026 included a "
           "reduction in depreciation expense of $129.2 and an increase in net income and net income from continuing "
           "operations of $113.6"),
    Effect("NBIS-2026", "net_income", "actual", "9M 2026", 113.6, None, "0001104659-26-126238",
           "6-K Ex. 99.2, Note 1, Use of estimates",
           "an increase in net income and net income from continuing operations of $113.6"),
]


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("’", "'").replace("“", '"').replace("”", '"')).strip().lower()


def filing_text(ticker: str, accn: str) -> str:
    return gzip.decompress((TEXT_CACHE / ticker / f"{accn}.txt.gz").read_bytes()).decode("utf-8")


def verify_quotes() -> list[str]:
    """Return a list of problems; empty when every quote is found in its filing."""
    ticker = {c.id: c.ticker for c in CHANGES}
    problems = []
    for e in EFFECTS:
        if e.change not in ticker:
            problems.append(f"{e.change}: unknown change id")
            continue
        try:
            text = _norm(filing_text(ticker[e.change], e.accn))
        except FileNotFoundError:
            problems.append(f"{e.change} {e.accn}: filing text not cached (run ingest.filing_text)")
            continue
        if _norm(e.quote) not in text:
            problems.append(f"{e.change} {e.accn}: quote not found: {e.quote[:80]}")
    return problems


def build() -> pd.DataFrame:
    problems = verify_quotes()
    if problems:
        raise ValueError("useful-life citations failed:\n" + "\n".join(problems))
    meta = (pd.read_parquet(INTERIM / "filing_passages.parquet", columns=["accn", "form", "filed", "report_date",
                                                                            "source_url"])
            .drop_duplicates("accn").set_index("accn"))
    ch = pd.DataFrame([c.__dict__ for c in CHANGES]).rename(columns={"id": "change_id"})
    ef = pd.DataFrame([e.__dict__ for e in EFFECTS]).rename(columns={"change": "change_id"})
    df = ef.merge(ch, on="change_id", how="left")
    df["company"] = df["ticker"].map(lambda t: COMPANIES[t][0])
    df = df.join(meta, on="accn")
    df["direction"] = (df["new_years"] > df["old_years"]).map({True: "extended", False: "shortened"})
    df["income_effect"] = df["value_musd"].gt(0).map({True: "raises income", False: "lowers income"})
    df["value_label"] = df["value_musd"].map(lambda v: f"{'+' if v > 0 else '−'}${abs(v):,.1f}M".replace(".0M", "M"))
    df["source_note"] = (df["form"] + " for period ending " + df["report_date"] + " (filed " + df["filed"]
                         + "), " + df["section"] + ': "' + df["quote"] + '"')
    cols = ["change_id", "ticker", "company", "effective", "assets", "lives", "old_years", "new_years", "direction",
            "reason", "metric", "basis", "period", "value_musd", "income_effect", "value_label", "eps_diluted", "form", "filed", "accn",
            "source_url", "source_note"]
    df = df[cols].sort_values(["effective", "ticker", "basis", "metric"]).reset_index(drop=True)
    REFERENCE.mkdir(parents=True, exist_ok=True)
    df.to_csv(REFERENCE / "useful_life_changes.csv", index=False)
    return df


if __name__ == "__main__":
    df = build()
    print(f"{df.change_id.nunique()} changes, {len(df)} cited effect rows; all quotes found in their filings")
    print(df[["change_id", "lives", "metric", "basis", "period", "value_musd"]].to_string(index=False))
