"""Deal map: major AI deals 2019-2026 among the panel companies and the AI labs.

Covers compute contracts (a lab or hyperscaler buying cloud capacity), equity stakes by suppliers in
their customers, chip-purchase deals paid partly in the supplier's own stock (warrants), data-centre
joint ventures / SPVs, and vendor financing (guarantees, GPU-backed vehicles, backstops).

Every row is hand-entered and cited:
  * disclosure == "disclosed in filing": the figure is in a 10-K/10-Q/20-F/6-K of a panel company, or in
    Anthropic's IPO prospectus (424B4, Nov 2026);
    `quote` is verbatim and build() checks it against the cached filing text (ingest/filing_text.py).
  * disclosure == "reported": the figure comes from a company announcement or a media report
    (`source_kind`), cited by URL. Not independently verifiable from filings.

Size is the headline US$ value as stated ("up to" values kept as stated, flagged in `size_basis`).
`size_x_payer_revenue` / `size_x_payee_revenue` divide size by the annual revenue of the party paying /
receiving: trailing-four-quarter revenue from the panel for panel companies, and the latest reported
annualized run-rate at or before the deal for AI labs (LAB_REVENUE, cited). Multi-year contracts are
compared at full size; `term_years` lets readers annualise.

Output: data/reference/deals.csv
"""
from __future__ import annotations

import gzip
import re
from dataclasses import dataclass

import pandas as pd

from acb.config import INTERIM, PROCESSED, REFERENCE
from acb.ingest.filing_text import TEXT_CACHE

PANEL = {"MSFT": "Microsoft", "GOOGL": "Alphabet", "AMZN": "Amazon", "META": "Meta", "ORCL": "Oracle",
         "CRWV": "CoreWeave", "NBIS": "Nebius", "NVDA": "Nvidia", "AMD": "AMD", "AVGO": "Broadcom"}
NAME_TO_TICKER = {v: k for k, v in PANEL.items()}

FILING = "disclosed in filing"
REPORTED = "reported"


@dataclass(frozen=True)
class Deal:
    id: str
    date: str  # YYYY-MM announced/signed; where a filing dates a deal only to a quarter, the quarter's last month
    payer: str  # party committing the money
    payee: str  # party receiving it
    deal_type: str  # compute_contract | equity_investment | chip_supply_with_warrant | jv_spv | vendor_financing
    size_musd: float | None  # None = not disclosed
    size_basis: str  # "stated" | "up to" | "not disclosed" | "plan"
    structure: str
    disclosure: str  # FILING | REPORTED
    source_kind: str  # e.g. "10-Q", "20-F", "company announcement", "media report (Bloomberg)"
    source_url: str
    quote: str  # verbatim from the filing (FILING) or a short paraphrase of the source (REPORTED)
    filer: str = ""  # ticker whose cached filing holds the quote (FILING rows)
    accn: str = ""
    capacity_gw: float | None = None
    term_years: float | None = None


def _sec(cik: int, accn: str, doc: str) -> str:
    """The filing document's URL. build() prefers the URL recorded in the filing-text index (same document)."""
    return f"https://www.sec.gov/Archives/edgar/data/{cik}/{accn.replace('-', '')}/{doc}"


ANT_ACCN, ANT_DOC = "0001628280-26-074944", "anthropicpbc-424b4.htm"  # Anthropic's IPO prospectus (filer "ANT")


DEALS = [
    # ---- Microsoft / OpenAI
    Deal("MSFT-OPENAI-EQ", "2023-01", "Microsoft", "OpenAI", "equity_investment", 13_000, "stated",
         "Cumulative funding commitments 2019-2023; equity-method investment", FILING, "10-Q",
         _sec(789019, "0000950170-24-118967", "msft-20240930.htm"),
         "We have an investment in OpenAI Global, LLC (“OpenAI”) and have made total funding commitments of "
         "$13 billion.", "MSFT", "0000950170-24-118967"),
    Deal("OPENAI-AZURE-250", "2025-10", "OpenAI", "Microsoft", "compute_contract", 250_000, "stated",
         "Incremental Azure purchase commitment in the October 2025 recapitalisation", FILING, "10-Q",
         _sec(789019, "0001193125-25-256321", "msft-20250930.htm"),
         "Under the new agreement, OpenAI has contracted to purchase an incremental $250 billion of Azure services",
         "MSFT", "0001193125-25-256321"),
    # ---- Amazon / OpenAI, Anthropic
    Deal("OPENAI-AWS-38", "2025-11", "OpenAI", "Amazon", "compute_contract", 38_000, "stated",
         "Multi-year AWS compute commitment (Nvidia GPUs)", FILING, "10-Q",
         _sec(1018724, "0001018724-26-000014", "amzn-20260331.htm"),
         "announced an expansion of the existing $38.0 billion multi-year commitment and commercial arrangement with "
         "OpenAI", "AMZN", "0001018724-26-000014"),
    Deal("OPENAI-AWS-100", "2026-03", "OpenAI", "Amazon", "compute_contract", 100_000, "stated",
         "Expansion of the AWS commitment, incl. obligations tied to AWS chips", FILING, "10-Q",
         _sec(1018724, "0001018724-26-000014", "amzn-20260331.htm"),
         "announced an expansion of the existing $38.0 billion multi-year commitment and commercial arrangement with "
         "OpenAI by $100.0 billion over 8.0 years", "AMZN", "0001018724-26-000014", term_years=8),
    Deal("AMZN-OPENAI-EQ", "2026-03", "Amazon", "OpenAI", "equity_investment", 50_000, "stated",
         "$15B Series C preferred plus $35B equity commitment letter", FILING, "10-Q",
         _sec(1018724, "0001018724-26-000014", "amzn-20260331.htm"),
         "In Q1 2026, we invested $15.0 billion in OpenAI’s Series C Preferred Stock and entered into an equity "
         "commitment letter agreement to purchase an additional $35.0 billion of OpenAI’s Series C Preferred Stock",
         "AMZN", "0001018724-26-000014"),
    Deal("AMZN-ANTHROPIC-NOTES", "2023-09", "Amazon", "Anthropic", "equity_investment", 8_000, "stated",
         "Convertible notes Q3 2023-Q4 2025, partly converted to non-voting preferred", FILING, "10-Q",
         _sec(1018724, "0001018724-26-000014", "amzn-20260331.htm"),
         "From Q3 2023 to Q4 2025, we invested $8.0 billion in convertible notes from Anthropic",
         "AMZN", "0001018724-26-000014"),
    Deal("AMZN-ANTHROPIC-EQ-2026", "2026-04", "Amazon", "Anthropic", "equity_investment", 5_000, "stated",
         "Non-voting preferred stock", FILING, "10-Q", _sec(1018724, "0001018724-26-000014", "amzn-20260331.htm"),
         "Subsequent to March 31, 2026, we invested $5.0 billion in Anthropic nonvoting preferred stock.",
         "AMZN", "0001018724-26-000014"),
    Deal("AMZN-ANTHROPIC-FACILITY", "2026-03", "Amazon", "Anthropic", "vendor_financing", 20_000, "up to",
         "Financing facility from the cloud supplier to its customer; expires 30 months after a liquidity event",
         FILING, "10-Q", _sec(1018724, "0001018724-26-000014", "amzn-20260331.htm"),
         "we entered into a financing arrangement to make available to Anthropic an aggregate facility not to exceed "
         "$20.0 billion", "AMZN", "0001018724-26-000014"),
    # ---- Anthropic's own IPO prospectus (424B4, 19 Nov 2026). Replaces three earlier rows: its Google TPU deal
    # (announced Oct 2025, size not disclosed), its $30B Azure commitment (Microsoft's announcement) and Amazon's
    # "more than $100B" AWS expansion (Amazon's 10-Q), which the prospectus states as at least $110.0B.
    Deal("ANTHROPIC-AZURE-47", "2025-11", "Anthropic", "Microsoft", "compute_contract", 47_200, "at least",
         "Azure commitment Nov 2026 - Jun 2033, up to $49.2B; amended Feb-Nov 2026 (announced at $30B in Nov 2025)",
         FILING, "424B4", _sec(2130357, ANT_ACCN, ANT_DOC),
         "In November 2025, we entered into an agreement with Microsoft, which was subsequently amended between "
         "February and November 2026, pursuant to which we committed to spend an aggregate of at least $47.2 billion "
         "and up to $49.2 billion between November 2026 and June 2033, regardless of actual usage", "ANT", ANT_ACCN,
         term_years=6.6),
    Deal("ANTHROPIC-GOOGLE-121", "2026-03", "Anthropic", "Alphabet", "compute_contract", 121_300, "at least",
         "Google Cloud hosting (TPUs) Apr 2026 - Jul 2033, amended May-Oct 2026; a further $125-150B of TPU compute "
         "from 2028 has no fixed amount and is not included", FILING, "424B4", _sec(2130357, ANT_ACCN, ANT_DOC),
         "In March 2026, we entered into a CSP hosting agreement with Google, which was subsequently amended between "
         "May and October 2026, pursuant to which we committed to spend at least approximately $121.3 billion",
         "ANT", ANT_ACCN, term_years=7.3),
    Deal("ANTHROPIC-BROADCOM-161", "2026-03", "Anthropic", "Broadcom", "compute_contract", 161_200, "stated",
         "Five-year master equipment leases of TPU-based hardware (finance leases), incl. the March 2026 lease; "
         "Broadcom has assigned parts to financing entities", FILING, "424B4", _sec(2130357, ANT_ACCN, ANT_DOC),
         "Our rent payments over the life of these leases are equal to an aggregate of approximately $161.2 billion "
         "excluding interest", "ANT", ANT_ACCN, term_years=5),
    Deal("ANTHROPIC-AWS-110", "2026-04", "Anthropic", "Amazon", "compute_contract", 110_000, "at least",
         "AWS commitment May 2026 - Apr 2036 (Amazon's 10-Q: expansion by 'more than $100.0 billion')", FILING,
         "424B4", _sec(2130357, ANT_ACCN, ANT_DOC),
         "In April 2026, we entered into an agreement with Amazon, pursuant to which we committed to spend an "
         "aggregate of at least $110.0 billion between May 2026 and April 2036, regardless of actual usage", "ANT",
         ANT_ACCN, term_years=10),
    Deal("ANTHROPIC-XAI-120", "2026-05", "Anthropic", "xAI", "compute_contract", 120_500, "up to",
         "Nvidia GPU compute from SpaceXAI (xAI, a SpaceX subsidiary), into 2029; about $3.1B a month once delivered; "
         "cancellable on 90 days' notice after Jan/Mar 2027", FILING, "424B4", _sec(2130357, ANT_ACCN, ANT_DOC),
         "Under the SpaceXAI Arrangements, we agreed to spend an aggregate of up to $120.5 billion over terms "
         "extending into 2029", "ANT", ANT_ACCN),
    Deal("ANTHROPIC-AMD-HELIOS", "2026-07", "Anthropic", "AMD", "compute_contract", 20_000, "at least",
         "Hardware supply agreement for AMD Helios rack systems (MI450 GPUs) from 2027; no fixed dollar amount, "
         "'exceed $20.0 billion' if the initial tranche is bought in full", FILING, "424B4",
         _sec(2130357, ANT_ACCN, ANT_DOC),
         "If we procure the full amount of this initial committed capacity, we expect aggregate expenditures to "
         "exceed $20.0 billion over the term of the agreement", "ANT", ANT_ACCN),
    Deal("ANTHROPIC-NSCALE-45", "2026-08", "Anthropic", "Nscale", "compute_contract", 44_600, "up to",
         "Nvidia GPU services into 2033; fees only as capacity is delivered; Nscale must still finance the GPUs",
         FILING, "424B4", _sec(2130357, ANT_ACCN, ANT_DOC),
         "Under the Nscale Services Agreements, we agreed to spend an aggregate of up to approximately $44.6 billion "
         "over terms extending into 2033", "ANT", ANT_ACCN),
    Deal("ANTHROPIC-LAMBDA-41", "2026-08", "Anthropic", "Lambda", "compute_contract", 41_300, "stated",
         "Nvidia GPU compute into 2034 (May, Jun, Aug 2026 agreements); the $34.9B August agreement is terminable by "
         "either party (Lambda missed a facility-lease date)", FILING, "424B4", _sec(2130357, ANT_ACCN, ANT_DOC),
         "Under the Lambda Agreements, we agreed to spend an aggregate of approximately $41.3 billion over terms "
         "extending into 2034", "ANT", ANT_ACCN),
    Deal("GOOGL-ANTHROPIC-EQ-2026", "2026-03", "Alphabet", "Anthropic", "equity_investment", 10_000, "stated",
         "Series G-2 preferred: 38.6M shares x $259.1364 = about $10.0B, in the Google 2026 note purchase agreement",
         FILING, "424B4", _sec(2130357, ANT_ACCN, ANT_DOC),
         "In March 2026 (unaudited), the Company entered into a note purchase agreement (the \"Google 2026 NPA\") with "
         "Google LLC (\"Google\"), which included a commitment to sell 38.6 million shares of the Company's Series G-2 "
         "redeemable convertible preferred stock at $259.1364 per share", "ANT", ANT_ACCN),
    Deal("GOOGL-ANTHROPIC-NOTES", "2026-03", "Alphabet", "Anthropic", "vendor_financing", 20_000, "up to",
         "Note facility from the cloud supplier to its customer, draw period to Dec 2030; cut to $10.0B when Google "
         "buys $10.0B of shares in the IPO's concurrent private placement", FILING, "424B4",
         _sec(2130357, ANT_ACCN, ANT_DOC),
         "Will be reduced from $20.0 billion to $10.0 billion upon the closing of the concurrent private placement",
         "ANT", ANT_ACCN),
    Deal("AVGO-ANTHROPIC-NOTES", "2026-03", "Broadcom", "Anthropic", "vendor_financing", 42_000, "up to",
         "Convertible-note facility from the chip supplier (or its financial partner) to finance Anthropic's rent "
         "under the 2026 Broadcom equipment lease", FILING, "424B4", _sec(2130357, ANT_ACCN, ANT_DOC),
         "we have the ability to issue, if needed, up to $42.0 billion in aggregate principal amount of convertible "
         "promissory notes to Broadcom", "ANT", ANT_ACCN),
    Deal("AMD-ANTHROPIC-EQ", "2026-07", "AMD", "Anthropic", "equity_investment", 5_000, "up to",
         "Chip supplier commits to buy its customer's stock, drawn as AMD GPUs are delivered and deployed; $2.5B of it "
         "used in the IPO's concurrent private placement", FILING, "424B4", _sec(2130357, ANT_ACCN, ANT_DOC),
         "AMD has provided a commitment to purchase up to $5.0 billion of our Class N common stock", "ANT", ANT_ACCN),
    Deal("SUPPLIERS-ANTHROPIC-IPO", "2026-11", "Other suppliers (IPO placement)", "Anthropic", "equity_investment",
         13_500, "derived",
         "Concurrent private placement at the IPO price: $26.0B in all from Google, Nvidia, AMD, Broadcom, Micron, "
         "Microsoft and TSMC; shown net of Google's $10.0B and AMD's $2.5B, which are counted in the rows above",
         FILING, "424B4", _sec(2130357, ANT_ACCN, ANT_DOC),
         "pursuant to which they have agreed, severally and not jointly, to purchase an aggregate of $26.0 billion of "
         "our Class N common stock in a private placement at a price per share equal to the initial public offering "
         "price", "ANT", ANT_ACCN),
    # ---- CoreWeave
    Deal("OPENAI-CRWV-11.9", "2025-03", "OpenAI", "CoreWeave", "compute_contract", 11_900, "up to",
         "Master services agreement; OpenAI also received $350M of CoreWeave stock", FILING, "10-Q",
         _sec(1769628, "0001769628-25-000014", "crwv-20250331.htm"),
         "OpenAI has committed to pay the Company up to $11.9 billion through October 2030.",
         "CRWV", "0001769628-25-000014", term_years=5),
    Deal("OPENAI-CRWV-4.0", "2025-05", "OpenAI", "CoreWeave", "compute_contract", 4_000, "up to",
         "Expansion of the master services agreement", FILING, "10-Q",
         _sec(1769628, "0001769628-25-000014", "crwv-20250331.htm"),
         "OpenAI has committed to pay the Company up to $4.0 billion through April 2029 related to this agreement.",
         "CRWV", "0001769628-25-000014"),
    Deal("OPENAI-CRWV-6.5", "2025-09", "OpenAI", "CoreWeave", "compute_contract", 6_500, "up to",
         "Order form under the May 2025 master services agreement", FILING, "10-Q",
         _sec(1769628, "0001769628-25-000062", "crwv-20250930.htm"),
         "OpenAI has committed to pay us up to approximately $6.5 billion through May 31, 2031",
         "CRWV", "0001769628-25-000062"),
    Deal("META-CRWV", "2025-09", "Meta", "CoreWeave", "compute_contract", 21_000, "up to",
         "Initially $14.2B through 2031; expanded in 2026 to ~$21B through 2032", FILING, "10-Q",
         _sec(1769628, "0001769628-26-000465", "crwv-20260930.htm"),
         "initially committed to pay us up to approximately $21.0 billion", "CRWV", "0001769628-26-000465"),
    Deal("NVDA-CRWV-EQ", "2026-01", "Nvidia", "CoreWeave", "equity_investment", 2_000, "stated",
         "Private placement at $87.20/share (supplier buys stock in its customer)", FILING, "10-K",
         _sec(1769628, "0001769628-26-000104", "crwv-20251231.htm"),
         "In January 2026, NVIDIA Corporation invested $2 billion in the Company's Class A common stock",
         "CRWV", "0001769628-26-000104"),
    Deal("NVDA-CRWV-BACKSTOP", "2025-09", "Nvidia", "CoreWeave", "vendor_financing", 6_300, "stated",
         "Nvidia must buy CoreWeave capacity left unsold to other customers through April 2032", REPORTED,
         "media report (Bloomberg; from CoreWeave 8-K)",
         "https://www.bloomberg.com/news/articles/2025-09-15/coreweave-says-nvidia-cloud-contract-valued-at-6-3-billion",
         "CoreWeave says Nvidia cloud contract valued at $6.3 billion; Nvidia to buy residual unsold capacity."),
    # ---- Nebius
    Deal("MSFT-NBIS", "2025-09", "Microsoft", "Nebius", "compute_contract", 17_400, "up to",
         "Dedicated GPU capacity, Vineland NJ, five years; option for ~$2B more", FILING, "20-F",
         _sec(1513845, "0001104659-26-052948", "nbis-20251231x20f.htm"),
         "the total contract value is estimated to be up to about $17.4 billion through 2031",
         "NBIS", "0001104659-26-052948", term_years=5),
    Deal("META-NBIS-12", "2026-03", "Meta", "Nebius", "compute_contract", 12_000, "stated",
         "Second Meta agreement: dedicated GPU clusters, 5-year orders from early 2027", FILING, "6-K",
         _sec(1513845, "0001104659-26-064092", "nbis-20260331xex99d2.htm"),
         "These Meta Orders have a total contract value of $12 billion.", "NBIS", "0001104659-26-064092",
         term_years=5),
    Deal("META-NBIS-15-BACKSTOP", "2026-03", "Meta", "Nebius", "vendor_financing", 15_000, "up to",
         "Customer backstop: Meta buys any capacity Nebius cannot sell to others", FILING, "6-K",
         _sec(1513845, "0001104659-26-064092", "nbis-20260331xex99d2.htm"),
         "This Meta Order has a potential total contract value of up to $15 billion.", "NBIS",
         "0001104659-26-064092", term_years=5),
    Deal("NVDA-NBIS-EQ", "2026-03", "Nvidia", "Nebius", "equity_investment", 2_000, "stated",
         "Pre-funded warrant private placement (supplier buys stock in its customer)", FILING, "20-F",
         _sec(1513845, "0001104659-26-052948", "nbis-20251231x20f.htm"),
         "for aggregate gross proceeds of approximately $2.0 billion", "NBIS", "0001104659-26-052948"),
    # ---- Chip vendors
    Deal("AMD-OPENAI-WARRANT", "2025-10", "OpenAI", "AMD", "chip_supply_with_warrant", None, "not disclosed",
         "Up to 6 GW of AMD GPUs; AMD issues OpenAI a warrant for up to 160M shares at $0.01, vesting on purchase "
         "milestones and AMD share-price targets (~10% of AMD)", FILING, "10-Q",
         _sec(2488, "0000002488-25-000166", "amd-20250927.htm"),
         "the Company issued to OpenAI OpCo, LLC (the Warrantholder) a warrant to purchase up to an aggregate of 160 "
         "million shares of the Company’s common stock at an exercise price of $0.01 per share.",
         "AMD", "0000002488-25-000166", capacity_gw=6),
    Deal("AMD-META-WARRANT", "2026-02", "Meta", "AMD", "chip_supply_with_warrant", None, "not disclosed",
         "Up to 6 GW of AMD GPUs with a share warrant to Meta on the same model as OpenAI's", FILING, "10-Q",
         _sec(2488, "0000002488-26-000076", "amd-20260328.htm"),
         "Meta agreed to deploy up to 6 gigawatts of AMD GPUs", "AMD", "0000002488-26-000076", capacity_gw=6),
    Deal("NVDA-ANTHROPIC-EQ", "2025-11", "Nvidia", "Anthropic", "equity_investment", 10_000, "up to",
         "Part of the Microsoft-Nvidia-Anthropic partnership (Anthropic to use up to 1 GW of Nvidia systems)", FILING,
         "10-Q", _sec(1045810, "0001045810-25-000230", "nvda-20251026.htm"),
         "In November 2025, we entered into an agreement, subject to certain closing conditions, to invest up to $10 "
         "billion in Anthropic.", "NVDA", "0001045810-25-000230"),
    Deal("NVDA-INTEL-EQ", "2025-09", "Nvidia", "Intel", "equity_investment", 5_000, "stated",
         "Equity stake alongside a product collaboration", FILING, "10-Q",
         _sec(1045810, "0001045810-25-000230", "nvda-20251026.htm"),
         "including $5 billion in Intel Corporation which is subject to regulatory approval", "NVDA",
         "0001045810-25-000230"),
    Deal("NVDA-CLOUD-BUYBACK", "2026-04", "Nvidia", "Cloud providers", "compute_contract", 30_000, "stated",
         "Nvidia's own multi-year cloud service commitments, i.e. renting back capacity built on its chips",
         FILING, "10-Q", _sec(1045810, "0001045810-26-000052", "nvda-20260426.htm"),
         "Multi-year cloud service agreement commitments as of April 26, 2026, were $30 billion", "NVDA",
         "0001045810-26-000052"),
    Deal("NVDA-OPENAI-LOI", "2025-09", "Nvidia", "OpenAI", "equity_investment", 100_000, "plan",
         "Letter of intent: invest up to $100B progressively per GW of Nvidia systems deployed (10 GW). Superseded "
         "by the $30B equity investment in 2026.", REPORTED, "company announcement",
         "https://nvidianews.nvidia.com/news/openai-and-nvidia-announce-strategic-partnership-to-deploy-10gw-of-nvidia-systems",
         "NVIDIA intends to invest up to $100 billion in OpenAI progressively as each gigawatt is deployed.",
         capacity_gw=10),
    Deal("NVDA-OPENAI-EQ", "2026-02", "Nvidia", "OpenAI", "equity_investment", 30_000, "stated",
         "Equity in OpenAI's $110B round (with Amazon $50B, SoftBank $30B)", REPORTED, "media report (CNBC)",
         "https://www.cnbc.com/2026/02/27/open-ai-funding-round-amazon.html",
         "OpenAI announces $110 billion funding round with backing from Amazon ($50B), Nvidia ($30B), SoftBank ($30B)."),
    Deal("NVDA-SBENERGY-GUARANTEE", "2026-08", "Nvidia", "OpenAI", "vendor_financing", 105_000, "up to",
         "Credit-support guarantees on the land, power and shell for SB Energy's Ohio campus leased to OpenAI "
         "(~4.25 GW) to host Nvidia compute", FILING, "10-Q",
         _sec(1045810, "0001045810-26-000075", "nvda-20260726.htm"),
         "In August 2026, we entered into guarantees, capped at a total of $105 billion, to provide credit support on a "
         "land, power, and shell buildout", "NVDA", "0001045810-26-000075", capacity_gw=4.25, term_years=20),
    Deal("AVGO-XPV", "2026-06", "Financial partners", "Broadcom", "vendor_financing", 35_000, "stated",
         "AI XPV platform: financing vehicle to deploy >1 GW of Broadcom custom accelerators for one frontier-lab "
         "customer (unnamed)", FILING, "10-Q", _sec(1730168, "0001730168-26-000080", "avgo-20260802.htm"),
         "In June 2026, we launched the AI XPV platform with an initial tranche of $35 billion led by a financial "
         "partner", "AVGO", "0001730168-26-000080", capacity_gw=1),
    Deal("OPENAI-AVGO-10GW", "2025-10", "OpenAI", "Broadcom", "compute_contract", None, "not disclosed",
         "Co-developed custom accelerators + Broadcom networking, 10 GW, deployments from late 2026", REPORTED,
         "company announcement", "https://openai.com/index/openai-and-broadcom-announce-strategic-collaboration/",
         "OpenAI and Broadcom to deploy 10 gigawatts of OpenAI-designed AI accelerators; financial terms not disclosed.",
         capacity_gw=10),
    # ---- Oracle, Google, Microsoft neocloud deals, other labs
    Deal("OPENAI-ORCL-300", "2025-09", "OpenAI", "Oracle", "compute_contract", 300_000, "stated",
         "About five years from 2027, 4.5 GW (Stargate); Oracle names no customer in filings", REPORTED,
         "media report (WSJ, via Tom's Hardware)",
         "https://www.tomshardware.com/tech-industry/openai-signs-contract-to-buy-usd300-billion-worth-of-oracle-"
         "computing-power-over-the-next-five-years-company-needs-4-5-gigawatts-of-power-enough-to-power-four-million-homes",
         "OpenAI signs contract to buy $300 billion of Oracle computing power over five years; 4.5 GW.",
         capacity_gw=4.5, term_years=5),
    Deal("STARGATE", "2025-01", "SoftBank, OpenAI, Oracle, MGX", "OpenAI", "jv_spv", 500_000, "plan",
         "Stargate LLC: $100B initially, up to $500B over four years of US AI infrastructure for OpenAI", REPORTED,
         "company announcement", "https://openai.com/index/announcing-the-stargate-project/",
         "The Stargate Project intends to invest $500 billion over the next four years building AI infrastructure "
         "for OpenAI.", term_years=4),
    Deal("META-GOOGLE-CLOUD", "2025-08", "Meta", "Alphabet", "compute_contract", 10_000, "stated",
         "At least $10B over six years for Google Cloud servers and storage", REPORTED, "media report (Bloomberg)",
         "https://www.bloomberg.com/news/articles/2025-08-22/meta-signs-10-billion-google-cloud-computing-deal-amid-ai-race",
         "Meta signs $10 billion Google Cloud computing deal; companies did not confirm terms.", term_years=6),
    Deal("MSFT-ANTHROPIC-EQ", "2025-11", "Microsoft", "Anthropic", "equity_investment", 5_000, "up to",
         "Same partnership as the $30B Azure commitment", REPORTED, "company announcement",
         "https://blogs.microsoft.com/blog/2025/11/18/microsoft-nvidia-and-anthropic-announce-strategic-partnerships/",
         "NVIDIA and Microsoft are committing to invest up to $10 billion and up to $5 billion respectively in "
         "Anthropic."),
    Deal("MSFT-IREN", "2025-11", "Microsoft", "IREN", "compute_contract", 9_700, "stated",
         "Five-year GPU cloud contract (Nvidia GB300, Childress TX) with 20% prepayment", REPORTED,
         "media report (Reuters, via Yahoo Finance)",
         "https://finance.yahoo.com/news/microsoft-signs-9-7-billion-110844856.html",
         "Microsoft signs $9.7 billion five-year cloud deal with IREN for Nvidia GB300 capacity.", term_years=5),
    Deal("XAI-GPU-SPV", "2025-10", "xAI (via SPV)", "Nvidia", "jv_spv", 20_000, "stated",
         "SPV raises ~$7.5B equity (Nvidia up to $2B) + ~$12.5B GPU-backed debt, buys Nvidia chips, leases them to "
         "xAI for five years", REPORTED, "media report (Bloomberg, via Tom's Hardware)",
         "https://www.tomshardware.com/pc-components/gpus/nvidia-backs-20-billion-xai-chip-deal",
         "xAI to raise $20 billion via an Nvidia-backed special purpose vehicle; debt collateralised by the GPUs.",
         term_years=5),
    # ---- Data-centre joint ventures (Meta)
    Deal("META-LOUISIANA-JV", "2025-10", "Blue Owl-led investors", "Meta", "jv_spv", 27_000, "stated",
         "Hyperion (Louisiana) venture: investors fund the campus, Meta leases it back and gives a residual value "
         "guarantee; off Meta's balance sheet", FILING, "10-Q", _sec(1326801, "0001628280-26-066773", "meta-20260930.htm"),
         "$27 billion for the Louisiana Venture and $14 billion for the Texas Venture, in total estimated development "
         "costs.", "META", "0001628280-26-066773"),
    Deal("META-TEXAS-JV", "2026-09", "JV investors", "Meta", "jv_spv", 14_000, "stated",
         "Second off-balance-sheet campus venture on the Louisiana model", FILING, "10-Q",
         _sec(1326801, "0001628280-26-066773", "meta-20260930.htm"),
         "$27 billion for the Louisiana Venture and $14 billion for the Texas Venture, in total estimated development "
         "costs.", "META", "0001628280-26-066773"),
]

# Annual revenue for parties outside the XBRL panel: AI labs' reported annualized run-rates (not audited).
LAB_REVENUE = [  # (party, as_of YYYY-MM, US$M, source_url, note)
    ("OpenAI", "2024-12", 6_000, "https://openai.com/blog/a-business-that-scales-with-the-value-of-intelligence",
     "CFO: $6B annualized revenue in 2024"),
    ("OpenAI", "2025-12", 20_000, "https://openai.com/blog/a-business-that-scales-with-the-value-of-intelligence",
     "CFO: $20B+ annualized revenue in 2025"),
    ("Anthropic", "2025-12", 9_000,
     "https://www.bloomberg.com/news/articles/2026-03-03/anthropic-nears-20-billion-revenue-run-rate-amid-pentagon-feud",
     "Run rate ~$9B at end-2025 (Bloomberg)"),
    ("Anthropic", "2026-07", 65_000, "https://www.thestar.com.my/tech/tech-news/2026/08/18/anthropic-revenue-run-rate-tops-65-billion-source-says",
     "Run rate >$65B by end-July 2026 (Reuters)"),
]


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s.replace("’", "'").replace("“", '"').replace("”", '"')).strip().lower()


def verify_quotes() -> list[str]:
    problems = []
    for d in DEALS:
        if d.disclosure != FILING:
            continue
        p = TEXT_CACHE / d.filer / f"{d.accn}.txt.gz"
        if not p.exists():
            problems.append(f"{d.id}: filing text not cached ({d.filer} {d.accn})")
        elif _norm(d.quote) not in _norm(gzip.decompress(p.read_bytes()).decode("utf-8")):
            problems.append(f"{d.id}: quote not found in {d.filer} {d.accn}: {d.quote[:70]}")
    return problems


def _panel_ttm_revenue() -> pd.DataFrame:
    q = pd.read_parquet(PROCESSED / "panel_quarterly.parquet")
    r = q[q.concept == "revenue"].sort_values(["ticker", "end"])
    r["ttm"] = r.groupby("ticker").value_musd.transform(lambda s: s.rolling(4).sum())
    return r.dropna(subset=["ttm"])[["ticker", "end", "ttm"]]


def annual_revenue(party: str, month: str, ttm: pd.DataFrame) -> tuple[float | None, str]:
    """(US$M, basis) for a party at a deal month: last panel TTM revenue ending at or before the month's end,
    else the latest cited lab run-rate at or before it (none if the deal predates all cited figures)."""
    cutoff = pd.Period(month, "M").to_timestamp(how="end")
    if party in NAME_TO_TICKER:
        t = ttm[(ttm.ticker == NAME_TO_TICKER[party]) & (ttm.end <= cutoff)]
        if len(t):
            return float(t.ttm.iloc[-1]), f"TTM revenue to {t.end.iloc[-1]:%Y-%m-%d} (XBRL)"
        return None, ""
    labs = [x for x in LAB_REVENUE if x[0] == party]
    if not labs:
        return None, ""
    prior = [x for x in labs if x[1] <= month]
    if not prior:  # deal predates every cited figure: no ratio rather than a later year's revenue
        return None, ""
    x = prior[-1]
    return float(x[2]), f"reported annualized run-rate {x[1]} ({x[4]})"


def build() -> pd.DataFrame:
    problems = verify_quotes()
    if problems:
        raise ValueError("deal citations failed:\n" + "\n".join(problems))
    ids = [d.id for d in DEALS]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate deal ids")
    urls = (pd.read_parquet(INTERIM / "filing_passages.parquet", columns=["accn", "source_url"])
            .drop_duplicates("accn").set_index("accn").source_url)
    ttm = _panel_ttm_revenue()
    rows = []
    for d in DEALS:
        row = d.__dict__.copy()
        if d.disclosure == FILING:
            row["source_url"] = urls.get(d.accn, d.source_url)  # the filing's own primary document
        for side in ("payer", "payee"):
            rev, basis = annual_revenue(getattr(d, side), d.date, ttm)
            row[f"{side}_revenue_musd"] = rev
            row[f"{side}_revenue_basis"] = basis
            row[f"size_x_{side}_revenue"] = round(d.size_musd / rev, 2) if (rev and d.size_musd) else None
        rows.append(row)
    df = pd.DataFrame(rows).sort_values(["date", "id"]).reset_index(drop=True)
    df["source_note"] = df.source_kind + ': "' + df.quote + '"'
    REFERENCE.mkdir(parents=True, exist_ok=True)
    df.drop(columns=["quote"]).to_csv(REFERENCE / "deals.csv", index=False)
    pd.DataFrame(LAB_REVENUE, columns=["party", "as_of", "annualized_revenue_musd", "source_url", "source_note"]).to_csv(
        REFERENCE / "ai_lab_revenue.csv", index=False)
    return df


if __name__ == "__main__":
    df = build()
    print(f"{len(df)} deals ({(df.disclosure == FILING).sum()} disclosed in filings, "
          f"{(df.disclosure == REPORTED).sum()} reported); all filing quotes found")
    pd.set_option("display.width", 200)
    print(df[["date", "payer", "payee", "deal_type", "size_musd", "disclosure", "size_x_payer_revenue",
              "size_x_payee_revenue"]].to_string(index=False))
