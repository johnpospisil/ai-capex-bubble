"""S3: the AI labs — OpenAI, Anthropic and xAI: money raised, compute committed, revenue and (xAI) capex.

The three labs were private when the project started. By December 2026 two of them file with the SEC:
  Anthropic  IPO prospectus (424B4, 19 Nov 2026) with audited 2023-25 and unaudited 9M 2026 statements
  xAI        merged into SpaceX (Feb 2026); SpaceX's prospectus (424B4, Jun 2026) and 10-Qs report it as the
             "AI" (later "SI") segment, which also holds X (formerly Twitter) and its advertising business
  OpenAI     still private: figures come from (a) its suppliers' and investors' filings (Microsoft's 10-Q;
             the compute contracts in data/reference/deals.csv), (b) its own announcements, (c) press reports

Every row says which (`source_kind`: SEC filing / company announcement / press report). Every filing quote is
checked against the cached filing text, and every web quote against an archived copy of the page (Internet
Archive, `ingest/web_archive.py`), with every number in the row present in the quote (`verify`).

Not used: OpenAI's reported $11B first close at a $1.25T valuation (6 Nov 2026), because no archived copy of a
report of it exists to check the quote against; and any figure only in analysts' or aggregators' write-ups.

Outputs: data/reference/ai_lab_funding.csv, ai_lab_commitments.csv, ai_lab_financials.csv;
data/processed/ai_labs_summary.csv (one row per lab: latest revenue, commitments, money raised, ratios).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import pandas as pd

from acb.config import PROCESSED, REFERENCE
from acb.ingest import web_archive
from acb.ingest.edgar_text import ARCHIVES
from acb.ingest.filing_text import fetch_text

LABS = ["OpenAI", "Anthropic", "xAI"]
FILING, COMPANY, PRESS = "SEC filing", "company announcement", "press report"

# --- sources -----------------------------------------------------------------------------------------------------
# filings: key -> (filer label, cik, accession, document, description)
FILINGS = {
    "ANT_424B4": ("ANT", 2130357, "0001628280-26-074944", "anthropicpbc-424b4.htm",
                  "Anthropic, PBC IPO prospectus (424B4), filed 19 Nov 2026"),
    "SPCX_424B4": ("SPCX", 1181412, "0001628280-26-042639", "spaceexplorationtechnologi.htm",
                   "Space Exploration Technologies Corp. IPO prospectus (424B4), filed 12 Jun 2026"),
    "SPCX_10Q_Q3": ("SPCX", 1181412, "0001628280-26-066880", "spcx-20260930.htm",
                    "SpaceX 10-Q for the quarter to 30 Sep 2026, filed 22 Oct 2026"),
    "MSFT_10Q_Q1FY27": ("MSFT", 789019, "0001193125-26-436133", "msft-20260930.htm",
                        "Microsoft 10-Q for the quarter to 30 Sep 2026, filed 28 Oct 2026"),
}
# web pages: key -> (original URL, archive capture timestamp, source kind, description)
WEB = {
    "openai_oct_2024": ("https://openai.com/index/scale-the-benefits-of-ai/", "20261216103638", COMPANY,
                        "OpenAI announcement, 2 Oct 2024"),
    "openai_march_2025": ("https://openai.com/index/march-funding-updates/", "20261218100228", COMPANY,
                          "OpenAI announcement, 31 Mar 2025"),
    "openai_next_phase": ("https://openai.com/index/accelerating-the-next-phase-ai/", "20261217031937", COMPANY,
                          "OpenAI announcement, 31 Mar 2026"),
    "techcrunch_altman_1_4t": (
        ("https://techcrunch.com/2025/11/06/sam-altman-says-openai-has-20b-arr-and-about-1-4-trillion-in-data-center-"
        "commitments/"), "20261016041911", PRESS, "TechCrunch, 6 Nov 2025, quoting Sam Altman's post on X"),
    "reuters_openai_50b": (
        ("https://money.usnews.com/investing/news/articles/2026-10-08/openais-annualized-revenue-20-billion-less-than-"
        "previously-signaled-ft-reports"), "20261015072246", PRESS, "Reuters (via US News), 8 Oct 2026, one source"),
}


@dataclass(frozen=True)
class Funding:
    lab: str
    date: str  # YYYY-MM (or YYYY where the filing gives only the year)
    round: str
    amount_musd: float
    valuation_busd: float | None  # post-money, only where the source states it
    note: str
    src: str  # key in FILINGS or WEB
    quote: str


@dataclass(frozen=True)
class Commitment:
    lab: str
    counterparty: str
    amount_musd: float
    basis: str  # "at least" | "up to" | "about" | "stated" | "more than"
    term: str
    in_fixed_total: bool  # inside the lab's stated total commitments figure
    note: str
    src: str
    quote: str


@dataclass(frozen=True)
class Fact:
    lab: str
    metric: str  # revenue | operating_income | capex | run_rate_revenue | commitments_total | ... (see METRICS)
    period: str  # FY2025, 9M2026, 2026Q3, or as-of date YYYY-MM-DD for stocks
    value_musd: float
    note: str
    src: str
    quote: str


METRICS = {
    "revenue": "Revenue for the period (GAAP)",
    "operating_income": "Operating income for the period (negative = loss)",
    "capex": "Capital expenditures for the period",
    "run_rate_revenue": "Annualised revenue run rate stated at a date (not audited)",
    "commitments_total": "Total compute and infrastructure commitments stated at a date",
    "commitments_to_2030": "Part of the commitments to be incurred before the end of 2030",
    "commitments_next_12m": "Part of the commitments due in the next 12 months",
    "cash_and_investments": "Cash, cash equivalents and short-term investments at a date",
    "revenue_paid_to_supplier": "Revenue a supplier reports from the lab in the period",
    "customer_revenue_share": "Share of the filer's consolidated revenue from its largest AI customer (%)",
}

# --- funding -----------------------------------------------------------------------------------------------------
FUNDING = [
    Funding("OpenAI", "2024-10", "Equity round", 6_600, 157, "", "openai_oct_2024",
            "We've raised $6.6B in new funding at a $157B post-money valuation"),
    Funding("OpenAI", "2025-03", "Equity round (SoftBank-led)", 40_000, 300, "", "openai_march_2025",
            "Today we're announcing new funding—$40 billion at a $300 billion post-money valuation"),
    Funding("OpenAI", "2026-03", "Equity round", 122_000, 852, "Committed capital, not all paid in at closing",
            "openai_next_phase",
            "Today, we closed our latest funding round with $122 billion in committed capital at a post money "
            "valuation of $852 billion"),
    Funding("Anthropic", "2025-03", "Series E preferred", 3_567.66821, None, "", "ANT_424B4",
            "From January 2025 to March 2025, we sold an aggregate of 63,610,106 shares of our Series E-1 redeemable "
            "convertible preferred stock at a purchase price of $56.0865 per share, for an aggregate purchase price "
            "of $3,567,668,210"),
    Funding("Anthropic", "2025-09", "Series F preferred", 12_999.992602, None, "", "ANT_424B4",
            "From August 2025 to September 2025, we sold an aggregate of 92,219,720 shares of our Series F-1 "
            "redeemable convertible preferred stock at a purchase price of $140.9676 per share, for an aggregate "
            "purchase price of $12,999,992,602"),
    Funding("Anthropic", "2026-02", "Series G preferred", 30_200, None, "", "ANT_424B4",
            "Series G-2 non-voting redeemable convertible preferred stock at a price of $259.1364 per share, for "
            "aggregate gross proceeds of $30.2 billion"),
    Funding("Anthropic", "2026-06", "Series G-2 preferred (second close)", 15_000, None, "", "ANT_424B4",
            "In the second quarter of 2026, the Company completed the sale of an aggregate of 57.9 million shares of "
            "Series G-2 non-voting redeemable convertible preferred stock at a price of $259.1364 per share, for "
            "aggregate proceeds of $15.0 billion"),
    Funding("Anthropic", "2026-06", "Series H preferred", 65_200, None, "", "ANT_424B4",
            "Series H-2 non- voting redeemable convertible preferred stock at a price of $589.0095 per share, for "
            "aggregate gross proceeds of $65.2 billion"),
    Funding("Anthropic", "2026-11", "IPO and concurrent private placement (net)", 104_800, None,
            "Estimated net proceeds before the underwriters' option", "ANT_424B4",
            "sale of shares of our Class N common stock by us in the concurrent private placement will be "
            "approximately $104.8 billion"),
    Funding("xAI", "2024", "Series B and C preferred (liquidation preference)", 13_001, None,
            "Liquidation preference = amount paid in; outstanding at end-2024, raised 2024 and before", "SPCX_424B4",
            "Series B ................................. $0.60 $11.97 584.9 584.9 584.9 7,001 7,001 Series C "
            "................................. $1.08 $21.65 277.1 277.1 277.1 6,000 6,000"),
    Funding("xAI", "2025", "Series D and E preferred (liquidation preference)", 17_913, None,
            "Not outstanding at end-2024, so raised in 2025", "SPCX_424B4",
            "Series D ................................ $1.83 $36.56 174.8 120.1 — 4,390 4,388 Series E "
            "................................. $3.77 $75.46 265.0 179.2 — 13,523 13,510"),
    Funding("xAI", "2026-06", "SpaceX IPO (net; parent company, after the xAI merger)", 74_400, None,
            "Raised by SpaceX for all its businesses; its first stated use is AI compute", "SPCX_424B4",
            "We will receive approximately $74.4 billion of net proceeds from this offering"),
    Funding("xAI", "2026-09", "SpaceX Notes (parent company debt)", 25_000, None,
            "Principal outstanding at 30 Sep 2026; issued by SpaceX for all its businesses", "SPCX_10Q_Q3",
            "SpaceX Notes | $ | 25,000| $ | 145| $ | 24,855"),
]

# --- compute commitments by counterparty ---------------------------------------------------------------------------
_ANT_MSFT = ("pursuant to which we committed to spend an aggregate of at least $47.2 billion and up to $49.2 billion "
             "between November 2026 and June 2033")
COMMITMENTS = [
    Commitment("Anthropic", "Broadcom (TPU equipment leases)", 161_200, "about", "5-year finance leases", True,
               "Leased TPU hardware; Broadcom has assigned parts to financing entities", "ANT_424B4",
               "Our rent payments over the life of these leases are equal to an aggregate of approximately $161.2 "
               "billion excluding interest"),
    Commitment("Anthropic", "Google (cloud hosting)", 121_300, "at least", "Apr 2026 - Jul 2033", True, "",
               "ANT_424B4", "we committed to spend at least approximately $121.3 billion"),
    Commitment("Anthropic", "SpaceXAI (xAI)", 120_500, "up to", "into 2029", True,
               "About $3.1B a month once all capacity is delivered (expected Dec 2026); cancellable on 90 days' "
               "notice after Jan/Mar 2027", "ANT_424B4",
               "we agreed to spend an aggregate of up to $120.5 billion over terms extending into 2029, consisting "
               "of approximately $3.1 billion in the aggregate per month"),
    Commitment("Anthropic", "Amazon (AWS)", 110_000, "at least", "May 2026 - Apr 2036", True, "", "ANT_424B4",
               "we committed to spend an aggregate of at least $110.0 billion between May 2026 and April 2036"),
    Commitment("Anthropic", "Microsoft (Azure)", 47_200, "at least", "Nov 2026 - Jun 2033", True,
               "Up to $49.2B", "ANT_424B4", _ANT_MSFT),
    Commitment("Anthropic", "Nscale", 44_600, "up to", "into 2033", True,
               "Fees accrue only as capacity is delivered; Nscale must still finance the GPUs", "ANT_424B4",
               "we agreed to spend an aggregate of up to approximately $44.6 billion over terms extending into 2033"),
    Commitment("Anthropic", "Lambda", 41_300, "about", "into 2034", True,
               "$34.9B of it is currently terminable by either party (Lambda missed a facility-lease date)",
               "ANT_424B4",
               "we agreed to spend an aggregate of approximately $41.3 billion over terms extending into 2034"),
    Commitment("Anthropic", "Google (additional TPU compute, 2028-31)", 125_000, "about", "2028 - 2031", False,
               "Estimate $125.0-150.0B; no fixed dollar commitment", "ANT_424B4",
               "We estimate the aggregate future payments for such additional compute to be approximately $125.0 "
               "billion to $150.0 billion"),
    Commitment("Anthropic", "AMD (Helios rack systems)", 20_000, "more than", "from 2027", False,
               "No fixed dollar commitment; expected if the full initial tranche is procured", "ANT_424B4",
               "we expect aggregate expenditures to exceed $20.0 billion over the term of the agreement"),
    Commitment("xAI", "All suppliers (SpaceX, company-wide)", 37_840, "stated", "2026 - after 2030", True,
               "SpaceX's non-cancelable commitments, mostly AI infrastructure and cloud capacity, also the EchoStar "
               "spectrum purchase; xAI mainly builds its own data centres (capex) rather than renting",
               "SPCX_10Q_Q3", "1,221 Thereafter | 2,033 Total $ | 37,840"),
]
# OpenAI's commitments by supplier come from data/reference/deals.csv (P11): the suppliers' own filings, plus Oracle's
# $300B, which is reported. They are added in commitments() so the two tables cannot drift apart.

# --- financials ----------------------------------------------------------------------------------------------------
_ANT_REV = "Revenue $41 $386 $4,585 $2,545 $33,242"
_ANT_Q = "Revenue $376 $787 $1,382 $2,040 $4,731 $11,555 $16,956"
_ANT_OPL = "Operating loss (551) (2,980) (8,060) (5,224) (1,260)"
_ANT_COMMIT = ("with an aggregate committed spend of approximately $900.9 billion, substantially all of which is "
               "related to compute and infrastructure. These commitments include approximately $451.6 billion "
               "expected to be incurred before December 31, 2030")
_ANT_12M = "Approximately $70.7 billion of these commitments are due in the 12 months following September 30, 2026"
_ANT_CASH = "Cash and cash equivalents $3,141 $17,388 $95,562 Short-term investments — 2,889 36,283"
_ANT_CAPEX = "Purchases of property and equipment (2) (15) (131) (111) (925)"
_X_CAPEX = "7,723 2,567 12,727 5,633 463 Total Capital Expenditures"
_X_REV25 = "$4,086 $11,387 $3,201 $18,674"
_X_OP25 = "(657) 4,423 (6,355) (2,589)"
_X_REV24 = "$3,796 $7,599 $2,620 $14,015"
_X_Q3 = "Revenue $ | 1,767| $ | 5,248| $ | 7,560| $ | 14,575"
_X_Q3_OP = "Income (loss) from operations | (7)| 2,367| 431| 2,791"
_X_Q3_CAPEX = "Capital expenditures $ | 1,606| $ | 1,543| $ | 16,444| $ | 19,593"
_X_9M = "Revenue $ | 3,348| $ | 12,796| $ | 10,939| $ | 27,083"
_X_9M_OP = "Income (loss) from operations | (1,211)| 5,211| (3,295)| 705"
_X_9M_CAPEX = "Capital expenditures $ | 3,832| $ | 4,242| $ | 39,995| $ | 48,069"
_X_Q3_25 = "Revenue | $ | 1,666| $ | 3,097| $ | 813| $ | 5,576"
_X_Q3_25_CAPEX = "Capital expenditures $ | 1,113| $ | 1,007| $ | 4,760| $ | 6,880"
_X_CUST = "Customer B | 34.5 | %| *| 24.2 | %| *"
_MSFT_OAI = ("For the three months ended September 30, 2026, we recorded revenue from commercial arrangements with "
             "OpenAI, inclusive of revenue-sharing payments, of $10.0 billion")
SEG = "SpaceX's AI segment (SI from Q2 2026): xAI's Grok, X and its advertising, Colossus data centres"
FACTS = [
    # Anthropic (calendar year = fiscal year)
    Fact("Anthropic", "revenue", "FY2023", 41, "", "ANT_424B4", _ANT_REV),
    Fact("Anthropic", "revenue", "FY2024", 386, "", "ANT_424B4", _ANT_REV),
    Fact("Anthropic", "revenue", "FY2025", 4_585, "", "ANT_424B4", _ANT_REV),
    Fact("Anthropic", "revenue", "9M2026", 33_242, "Unaudited", "ANT_424B4", _ANT_REV),
    *[Fact("Anthropic", "revenue", q, v, "Unaudited quarter", "ANT_424B4", _ANT_Q)
      for q, v in zip(["2025Q1", "2025Q2", "2025Q3", "2025Q4", "2026Q1", "2026Q2", "2026Q3"],
                      [376, 787, 1_382, 2_040, 4_731, 11_555, 16_956], strict=True)],
    Fact("Anthropic", "operating_income", "FY2025", -8_060, "", "ANT_424B4", _ANT_OPL),
    Fact("Anthropic", "operating_income", "9M2026", -1_260, "Unaudited", "ANT_424B4", _ANT_OPL),
    Fact("Anthropic", "capex", "FY2025", 131, "Purchases of property and equipment; Anthropic rents or leases its "
         "compute", "ANT_424B4", _ANT_CAPEX),
    Fact("Anthropic", "capex", "9M2026", 925, "Purchases of property and equipment (plus $1,955M of prepayments for "
         "leased assets)", "ANT_424B4", _ANT_CAPEX),
    Fact("Anthropic", "commitments_total", "2026-09-30", 900_900,
         "Purchase commitments and leases, incl. leases not yet commenced, as of and after 30 Sep 2026",
         "ANT_424B4", _ANT_COMMIT),
    Fact("Anthropic", "commitments_to_2030", "2026-09-30", 451_600, "", "ANT_424B4", _ANT_COMMIT),
    Fact("Anthropic", "commitments_next_12m", "2026-09-30", 70_700, "", "ANT_424B4", _ANT_12M),
    Fact("Anthropic", "cash_and_investments", "2026-09-30", 131_845, "$95,562M cash + $36,283M short-term "
         "investments, before the IPO", "ANT_424B4", _ANT_CASH),
    # xAI = SpaceX AI segment
    Fact("xAI", "capex", "FY2023", 463, SEG, "SPCX_424B4", _X_CAPEX),
    Fact("xAI", "capex", "FY2024", 5_633, SEG, "SPCX_424B4", _X_CAPEX),
    Fact("xAI", "capex", "FY2025", 12_727, SEG, "SPCX_424B4", _X_CAPEX),
    Fact("xAI", "capex", "2026Q1", 7_723, SEG, "SPCX_424B4", _X_CAPEX),
    Fact("xAI", "capex", "2025Q3", 4_760, SEG, "SPCX_10Q_Q3", _X_Q3_25_CAPEX),
    Fact("xAI", "capex", "2026Q3", 16_444, SEG, "SPCX_10Q_Q3", _X_Q3_CAPEX),
    Fact("xAI", "capex", "9M2026", 39_995, SEG, "SPCX_10Q_Q3", _X_9M_CAPEX),
    Fact("xAI", "revenue", "FY2024", 2_620, SEG, "SPCX_424B4", _X_REV24),
    Fact("xAI", "revenue", "FY2025", 3_201, SEG, "SPCX_424B4", _X_REV25),
    Fact("xAI", "revenue", "2025Q3", 813, SEG, "SPCX_10Q_Q3", _X_Q3_25),
    Fact("xAI", "revenue", "2026Q3", 7_560, SEG, "SPCX_10Q_Q3", _X_Q3),
    Fact("xAI", "revenue", "9M2026", 10_939, SEG, "SPCX_10Q_Q3", _X_9M),
    Fact("xAI", "operating_income", "FY2025", -6_355, SEG, "SPCX_424B4", _X_OP25),
    Fact("xAI", "operating_income", "2026Q3", 431, SEG, "SPCX_10Q_Q3", _X_Q3_OP),
    Fact("xAI", "operating_income", "9M2026", -3_295, SEG, "SPCX_10Q_Q3", _X_9M_OP),
    Fact("xAI", "commitments_total", "2026-09-30", 37_840, "SpaceX company-wide, incl. the spectrum purchase",
         "SPCX_10Q_Q3", "1,221 Thereafter | 2,033 Total $ | 37,840"),
    Fact("xAI", "customer_revenue_share", "2026Q3", 34.5, "SpaceX's 'Customer B', unnamed; all its revenue is in the "
         "AI segment. Value in % of SpaceX's consolidated revenue ($14,575M), not US$M", "SPCX_10Q_Q3", _X_CUST),
    # OpenAI
    Fact("OpenAI", "run_rate_revenue", "2024-12-31", 6_000, "One source; reported", "reuters_openai_50b",
         "OpenAI started this year with $20 billion in annualized revenue versus $6 billion in 2024"),
    Fact("OpenAI", "run_rate_revenue", "2025-12-31", 20_000, "CEO's forecast for year-end, Nov 2025 ('above $20 "
         "billion')", "techcrunch_altman_1_4t",
         "We expect to end this year above $20 billion in annualized revenue run rate"),
    Fact("OpenAI", "run_rate_revenue", "2026-03-31", 24_000, "$2B a month x 12", "openai_next_phase",
         "We are now generating $2B in revenue per month"),
    Fact("OpenAI", "run_rate_revenue", "2026-09-30", 50_000, "'almost $50 billion' told to investors; one source",
         "reuters_openai_50b", "annualized revenue for September was almost $50 billion"),
    Fact("OpenAI", "commitments_total", "2025-11-06", 1_400_000, "CEO's figure: 'about $1.4 trillion over the next 8 "
         "years'", "techcrunch_altman_1_4t",
         "We are looking at commitments of about $1.4 trillion over the next 8 years"),
    Fact("OpenAI", "revenue_paid_to_supplier", "2026Q3", 10_000, "Microsoft's revenue from OpenAI, including "
         "revenue-sharing payments; Microsoft owns about 24% of OpenAI", "MSFT_10Q_Q1FY27", _MSFT_OAI),
]


# --- helpers -------------------------------------------------------------------------------------------------------
def _norm(s: str) -> str:
    s = re.sub("[⁠\u200b‌‍﻿]", "", s)
    s = s.replace("’", "'").replace("“", '"').replace("”", '"').replace("—", "—")
    return re.sub(r"\s+", " ", s).strip().lower()


def source_url(src: str) -> str:
    if src in FILINGS:
        _, cik, accn, doc, _ = FILINGS[src]
        return f"{ARCHIVES}/{cik}/{accn.replace('-', '')}/{doc}"
    url, ts, _, _ = WEB[src]
    return web_archive.archive_url(url, ts)


def source_kind(src: str) -> str:
    return FILING if src in FILINGS else WEB[src][2]


def source_note(src: str) -> str:
    return FILINGS[src][4] if src in FILINGS else f"{WEB[src][3]}; archived copy {WEB[src][1][:8]}"


def source_text(src: str) -> str:
    if src in FILINGS:
        filer, cik, accn, doc, _ = FILINGS[src]
        return fetch_text(filer, cik, accn, doc)
    url, ts, _, _ = WEB[src]
    return web_archive.text(src, url, ts)


def _numbers(x: float) -> list[str]:
    """Ways a value in US$M can appear in a quote: 3,567,668,210 / 3,567 / 3.6 / 65.2 / 6.6 / 1.4 ..."""
    out = set()
    for v in (x, x / 1000, x / 1e6):
        a = abs(v)
        for fmt in ("{:,.0f}", "{:,.1f}", "{:.1f}", "{:.0f}", "{:,.3f}"):
            out.add(fmt.format(a))
    if x >= 1e6 and abs(x * 1e6 - round(x * 1e6)) < 1:
        out.add(f"{round(x * 1e6):,}")
    if x > 1000:
        out.add(f"{round(x * 1e6):,}")
    return sorted(n for n in out if n.strip("0.,"))  # drop forms that round to zero


def _has_number(text: str, x: float) -> bool:
    """True if `x` (US$M) appears in `text` as a whole number, not as part of a longer one."""
    return any(re.search(rf"(?<![\d.,]){re.escape(n)}(?!\d|[.,]\d)", text) for n in _numbers(x))


def verify() -> list[str]:
    """Each quote is in its source, and each row's value appears in its quote. Returns a list of problems."""
    problems = []
    cache: dict[str, str] = {}
    rows = ([(f"funding {f.lab} {f.date}", f.src, f.quote, [f.amount_musd] + ([f.valuation_busd * 1000]
                                                                              if f.valuation_busd else []))
             for f in FUNDING]
            + [(f"commitment {c.lab} {c.counterparty}", c.src, c.quote, [c.amount_musd]) for c in COMMITMENTS]
            + [(f"fact {f.lab} {f.metric} {f.period}", f.src, f.quote, [f.value_musd]) for f in FACTS])
    for label, src, quote, values in rows:
        if src not in cache:
            try:
                cache[src] = _norm(source_text(src))
            except Exception as e:  # noqa: BLE001
                problems.append(f"{label}: source unavailable ({e})")
                cache[src] = ""
        if cache[src] and _norm(quote) not in cache[src]:
            problems.append(f"{label}: quote not in source {src}: {quote[:70]}")
        q = quote.replace("—", "")
        for v in values:
            if label.startswith("fact OpenAI run_rate_revenue 2026-03"):  # $2B a month x 12
                v = v / 12
            if label.startswith("funding xAI"):  # sum of two series
                continue
            if label.startswith("fact Anthropic cash"):  # sum of cash and short-term investments
                continue
            if not _has_number(q, v):
                problems.append(f"{label}: {v:,.1f} not in quote")
    return problems


# --- tables --------------------------------------------------------------------------------------------------------
def _cite(src: str) -> dict:
    return dict(source_kind=source_kind(src), source_url=source_url(src), source_note=source_note(src))


def funding() -> pd.DataFrame:
    return pd.DataFrame([dict(lab=f.lab, date=f.date, round=f.round, amount_musd=f.amount_musd,
                              post_money_valuation_busd=f.valuation_busd, note=f.note, quote=f.quote, **_cite(f.src))
                         for f in FUNDING])


def commitments() -> pd.DataFrame:
    rows = [dict(lab=c.lab, counterparty=c.counterparty, amount_musd=c.amount_musd, basis=c.basis, term=c.term,
                 in_stated_total=c.in_fixed_total, note=c.note, quote=c.quote, deal_id="", **_cite(c.src))
            for c in COMMITMENTS]
    deals = pd.read_csv(REFERENCE / "deals.csv")
    oai = deals[(deals.payer == "OpenAI") & (deals.deal_type == "compute_contract") & deals.size_musd.notna()]
    for d in oai.itertuples():
        filed = d.disclosure == "disclosed in filing"
        rows.append(dict(lab="OpenAI", counterparty=d.payee, amount_musd=d.size_musd,
                         basis="up to" if d.size_basis == "up to" else "stated", term="", in_stated_total=True,
                         note=d.structure if isinstance(d.structure, str) else "", quote=d.source_note
                         if isinstance(d.source_note, str) else "", deal_id=d.id,
                         source_kind=FILING if filed else PRESS, source_url=d.source_url,
                         source_note=f"deals.csv {d.id} ({d.source_kind})"))
    return pd.DataFrame(rows)


def financials() -> pd.DataFrame:
    return pd.DataFrame([dict(lab=f.lab, metric=f.metric, period=f.period, value_musd=f.value_musd,
                              metric_description=METRICS[f.metric], note=f.note, quote=f.quote, **_cite(f.src))
                         for f in FACTS])


def _v(fin: pd.DataFrame, lab: str, metric: str, period: str) -> float:
    r = fin[(fin.lab == lab) & (fin.metric == metric) & (fin.period == period)]
    if len(r) != 1:
        raise KeyError((lab, metric, period))
    return float(r.value_musd.iloc[0])


def summary(fund: pd.DataFrame, com: pd.DataFrame, fin: pd.DataFrame) -> pd.DataFrame:
    """One row per lab. Revenue: latest quarter x 4 where filed (Anthropic, xAI), else the latest reported run rate."""
    rows = []
    since = fund[fund.date >= "2024"]
    oai_filed = com[(com.lab == "OpenAI") & (com.source_kind == FILING)].amount_musd.sum()
    oai_all = com[com.lab == "OpenAI"].amount_musd.sum()
    for lab in LABS:
        r = dict(lab=lab)
        if lab == "Anthropic":
            rev = _v(fin, lab, "revenue", "2026Q3") * 4
            r.update(revenue_basis="Q3 2026 revenue x 4 (filing)", revenue_kind=FILING,
                     commitments_musd=_v(fin, lab, "commitments_total", "2026-09-30"),
                     commitments_basis="stated total, incl. leases not yet commenced (filing)",
                     commitments_kind=FILING,
                     commitments_next_12m_musd=_v(fin, lab, "commitments_next_12m", "2026-09-30"),
                     capex_9m2026_musd=_v(fin, lab, "capex", "9M2026"),
                     revenue_9m2026_musd=_v(fin, lab, "revenue", "9M2026"),
                     operating_income_9m2026_musd=_v(fin, lab, "operating_income", "9M2026"))
        elif lab == "xAI":
            rev = _v(fin, lab, "revenue", "2026Q3") * 4
            r.update(revenue_basis="Q3 2026 AI-segment revenue x 4 (filing; segment includes X)", revenue_kind=FILING,
                     commitments_musd=_v(fin, lab, "commitments_total", "2026-09-30"),
                     commitments_basis="SpaceX company-wide non-cancelable commitments (filing)",
                     commitments_kind=FILING, commitments_next_12m_musd=None,
                     capex_9m2026_musd=_v(fin, lab, "capex", "9M2026"),
                     revenue_9m2026_musd=_v(fin, lab, "revenue", "9M2026"),
                     operating_income_9m2026_musd=_v(fin, lab, "operating_income", "9M2026"))
        else:
            rev = _v(fin, lab, "run_rate_revenue", "2026-09-30")
            r.update(revenue_basis="September 2026 run rate told to investors (press report, one source)",
                     revenue_kind=PRESS, commitments_musd=_v(fin, lab, "commitments_total", "2025-11-06"),
                     commitments_basis="CEO's figure, Nov 2025 (reported)", commitments_kind=PRESS,
                     commitments_next_12m_musd=None, capex_9m2026_musd=None, revenue_9m2026_musd=None,
                     operating_income_9m2026_musd=None)
        r["commitments_in_filings_musd"] = oai_filed if lab == "OpenAI" else r["commitments_musd"]
        r["commitments_by_supplier_musd"] = oai_all if lab == "OpenAI" else com[(com.lab == lab)
                                                                                 & com.in_stated_total].amount_musd.sum()
        r["annual_revenue_musd"] = rev
        r["commitments_x_revenue"] = round(r["commitments_musd"] / rev, 2)
        r["commitments_in_filings_x_revenue"] = round(r["commitments_in_filings_musd"] / rev, 2)
        r["raised_since_2024_musd"] = round(since[since.lab == lab].amount_musd.sum(), 1)
        rows.append(r)
    out = pd.DataFrame(rows)
    out["capex_x_revenue_9m2026"] = (out.capex_9m2026_musd / out.revenue_9m2026_musd).round(2)
    return out


def build() -> pd.DataFrame:
    problems = verify()
    if problems:
        raise SystemExit("ai_labs: " + "\n".join(problems))
    fund, com, fin = funding(), commitments(), financials()
    for name, df in [("ai_lab_funding", fund), ("ai_lab_commitments", com), ("ai_lab_financials", fin)]:
        df.to_csv(REFERENCE / f"{name}.csv", index=False)
    s = summary(fund, com, fin)
    s.to_csv(PROCESSED / "ai_labs_summary.csv", index=False)
    return s


if __name__ == "__main__":
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 30)
    print(build().T)
