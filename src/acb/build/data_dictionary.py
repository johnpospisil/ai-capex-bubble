"""Data dictionary for every published file (P21).

Published = every CSV in data/processed (built by code) and data/reference (hand-curated, every value cited).
This module holds one description per file and per column, and writes:

- data/dictionary.csv        one row per file x column (machine-readable)
- DATA.md                    the dictionary as Markdown (repository root)
- report/data.qmd            the Data page of the report, with download links
- a Parquet copy of every CSV (same name, .parquet), so each file comes in both formats

`tests/test_data_dictionary.py` fails if a published file or column has no description, so the dictionary
stays complete when files change.

Conventions (stated once in the outputs):
- Money: US$ millions unless the column name says otherwise (`_busd` = US$ billions; macro series are
  US$ billions at seasonally adjusted annual rates). Columns ending `_musd` are US$ millions.
- Ratios are fractions: 0.97 means 97%.
- Quarters are calendar quarters (`2026Q3`) unless the column says fiscal.
"""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from acb.config import PROCESSED, REFERENCE, ROOT

REPO = "https://github.com/johnpospisil/ai-capex-bubble"
RAW_URL = f"{REPO}/raw/main/data"
VERSION = "1.2.0"


@dataclass(frozen=True)
class FileDoc:
    title: str
    grain: str  # what one row is
    about: str
    source: str
    section: str  # report section that uses it
    columns: dict[str, str] | None = None  # file-specific column meanings (override COMMON)


_S3_SOURCE = ("Anthropic 424B4 prospectus; SpaceX 424B4 and 10-Q; Microsoft 10-Q (SEC EDGAR); OpenAI announcements"
              " and press reports, read from Internet Archive copies.")
_S3_COLS = {
    "lab": "AI lab: OpenAI, Anthropic or xAI (xAI = SpaceX's AI segment since the Feb 2026 merger).",
    "note": "Caveat or detail for the row.",
    "source_kind": "SEC filing, company announcement or press report.",
    "source_url": "Filing URL on SEC EDGAR, or the Internet Archive copy of the web page.",
    "source_note": "Which filing or page, and its date.",
    "quote": "Text quoted from the source; checked automatically against the cached filing or archived page.",
}


# ------------------------------------------------------------------ columns shared by several files
COMMON: dict[str, str] = {
    "ticker": "Stock ticker of the company (AI-era panel).",
    "company": "Company name.",
    "group": "Company group (Hyperscaler, Neocloud, Chips & servers, DC landlord, Control; telecom: Carrier, "
             "Fibre / CLEC, Data centres, Vendor).",
    "cik": "SEC Central Index Key.",
    "concept": "Standardised financial concept (see the concept list on the Data page).",
    "kind": "`duration` (flow over a period, e.g. capex) or `instant` (balance at a date, e.g. debt).",
    "start": "Start date of the reporting period (YYYY-MM-DD).",
    "end": "End date of the reporting period, or the balance-sheet date for instants.",
    "fiscal_year": "Company's fiscal year.",
    "cal_year": "Calendar year the period is assigned to (fiscal periods mapped by their midpoint).",
    "cal_quarter": "Calendar quarter number 1-4 the period is assigned to.",
    "cal_period": "Calendar quarter label, e.g. 2026Q3.",
    "quarter": "Calendar quarter, e.g. 2026Q3.",
    "year": "Year (calendar year for the AI panel, fiscal year for telecom).",
    "period": "Year (e.g. 2025) or a trailing-twelve-month label (e.g. TTM 2026Q3).",
    "is_ttm": "True if the row is the trailing twelve months to `ttm_end` rather than a full year.",
    "ttm_end": "Last calendar quarter of a trailing-twelve-month row.",
    "basis": "`as_reported` (figures as first filed), `restated` (later restated figures, e.g. WorldCom, Qwest) "
             "or `restated_where_available` (restated where a restatement exists, otherwise as reported).",
    "panel": "`AI` (2015-2026 companies) or `Telecom` (1995-2002 companies).",
    "n_companies": "Number of companies with data in the row.",
    "value_musd": "Value, US$ millions.",
    "derived": "True if the value was computed rather than read directly (e.g. Q4 = full year minus nine months, "
               "or a year spread evenly over its quarters).",
    "source_tag": "XBRL tag the value comes from.",
    "accn": "SEC accession number of the filing the value comes from.",
    "accession": "SEC accession number of the filing the value comes from.",
    "form": "SEC form type (10-K, 10-Q, 8-K, 20-F, 6-K, 424B2, ...).",
    "filed": "Date the filing was made.",
    "filing_date": "Date the filing was made.",
    "source_url": "Link to the filing or page the value comes from.",
    "source_note": "Where in the source the value sits (statement, note, page or section).",
    "quote": "The sentence or statement line quoted from the filing; checked automatically against the cached filing text.",
    "note": "Free-text note.",
    # flows and balances (US$ millions)
    "revenue": "Revenue, US$ millions.",
    "operating_income": "Operating income, US$ millions.",
    "da": "Depreciation and amortisation, US$ millions.",
    "d_and_a": "Depreciation and amortisation, US$ millions.",
    "impairment": "Asset impairments and write-downs, US$ millions.",
    "impairments": "Asset impairments and write-downs, US$ millions.",
    "ebitda": "EBITDA = operating income + D&A, US$ millions.",
    "ebitda_before_impairments": "EBITDA with impairments added back, US$ millions.",
    "ocf": "Operating cash flow, US$ millions.",
    "operating_cash_flow": "Operating cash flow, US$ millions.",
    "capex": "Capital expenditure: cash purchases of property and equipment, US$ millions.",
    "fin_lease_principal": "Principal repayments of finance leases (assets acquired under finance leases), US$ millions.",
    "capex_incl_leases": "Capex including finance-lease assets taken on in the period (the report's headline capex "
                         "from P23; telecom = cash capex), US$ millions.",
    "fcf_after_capex": "Operating cash flow minus capex including leases, US$ millions.",
    "free_cash_flow": "Operating cash flow minus capex, US$ millions.",
    "total_debt": "Total debt (short- plus long-term borrowings, excluding operating leases), US$ millions.",
    "cash": "Cash, cash equivalents and marketable securities, US$ millions.",
    "cash_and_securities": "Cash, cash equivalents and marketable securities, US$ millions.",
    "net_debt": "Total debt minus cash and securities, US$ millions (negative = net cash).",
    "net_debt_cash_only": "Total debt minus cash and equivalents only (marketable securities excluded), US$ millions.",
    # ratios (fractions)
    "capex_to_revenue": "Capex including leases ÷ revenue (fraction).",
    "capex_cash_to_revenue": "Cash capex ÷ revenue (fraction); sensitivity to the headline.",
    "capex_to_ocf": "Capex including leases ÷ operating cash flow (fraction; above 1 means capex exceeds the cash "
                    "the business generates). From P23 capex includes finance-lease assets when taken on.",
    "capex_cash_to_ocf": "Cash capex ÷ operating cash flow (fraction); sensitivity to the headline.",
    "fcf_margin": "Free cash flow after capex ÷ revenue (fraction).",
    "net_debt_to_ebitda": "Net debt ÷ EBITDA (multiple).",
    "net_debt_to_ebitda_before_impairments": "Net debt ÷ EBITDA before impairments (multiple).",
    "revenue_growth": "Revenue growth on the previous year (fraction).",
    "da_growth": "D&A growth on the previous year (fraction).",
    "da_minus_revenue_growth": "D&A growth minus revenue growth (fraction; positive = depreciation growing faster).",
    # P23 review measures
    "fin_lease_rou_added": "Right-of-use assets taken on under new finance leases in the period, US$ millions "
                           "(quarters missing in the filings share the annual total; see ratios.py).",
    "op_lease_rou_added": "Right-of-use assets taken on under new operating leases in the period, US$ millions.",
    "capex_incl_principal": "Capex plus finance-lease principal repayments, US$ millions (the P14-P22 headline; "
                            "now a sensitivity).",
    "sbc": "Stock-based compensation added back in operating cash flow, US$ millions.",
    "deferred_tax": "Deferred income taxes added back in operating cash flow, US$ millions (positive = cash taxes "
                    "below the tax expense).",
    "ocf_core": "Operating cash flow less stock pay and the deferred-tax add-back, US$ millions (AI panel only).",
    "lease_liab": "Operating plus finance lease liabilities at the period end, US$ millions.",
    "net_debt_incl_leases": "Net debt plus lease liabilities, US$ millions (telecom: net debt).",
    "capex_principal_to_ocf": "Capex plus finance-lease principal ÷ operating cash flow (fraction; P14-P22 "
                              "headline, now a sensitivity).",
    "ocf_less_sbc": "Operating cash flow less stock pay, US$ millions (telecom: operating cash flow; options were not "
                    "expensed then).",
    "capex_to_ocf_less_sbc": "Capex including leases ÷ operating cash flow less stock pay (fraction).",
    "capex_to_ocf_core": "Capex including leases ÷ operating cash flow less stock pay and deferred tax (fraction; "
                         "AI panel only, a stress case).",
    "capex_to_ebitda": "Capex including leases ÷ EBITDA (fraction; second headline from P23).",
    "capex_to_da": "Capex including leases ÷ D&A (multiple).",
    "net_debt_incl_leases_to_ebitda": "Net debt plus lease liabilities ÷ EBITDA (multiple).",
    # required-revenue model
    "life": "Assumed useful life of AI servers and network gear, years (the long-lived half of capex uses 20).",
    "spread": "Cost of capital above the 10-year Treasury yield (fraction; 0.04 = 4 points).",
    "margin": "Assumed margin on AI revenue before depreciation and the cost of capital (fraction).",
    "ai_share": "Share of capex above the 2022 level counted as AI (fraction).",
    "cost_of_capital": "10-year Treasury yield plus `spread` (fraction).",
    "crf": "Capital recovery factor: the annual charge per dollar invested that repays it with return over `life`.",
    "ai_capex_q_musd": "Hyperscalers' AI capex in the quarter (capex above the 2022 level × `ai_share`), US$ millions.",
    "required_hyperscalers_musd": "Annual AI revenue needed to recover hyperscalers' AI capex, US$ millions.",
    "required_neoclouds_musd": "Annual revenue needed to recover neoclouds' capex (all counted as AI), US$ millions.",
    "is_central": "True for the central case (servers half of capex at 5 years, the rest at 20; Treasury + 4 points; "
                  "21% tax; 50% margin; 75% AI share).",
}

MACRO: dict[str, str] = {
    "gdp": "Gross domestic product, US$ billions (BEA A191RC).",
    "nonres_fixed_investment": "Private nonresidential fixed investment, US$ billions (BEA A008RC).",
    "equipment_investment": "Private investment in equipment, US$ billions (BEA Y033RC).",
    "info_processing_equipment_and_software": "Information processing equipment and software, US$ billions (BEA A679RC).",
    "info_processing_equipment": "Information processing equipment, US$ billions (BEA Y034RC).",
    "computers_and_peripherals": "Computers and peripheral equipment, US$ billions (BEA B935RC).",
    "software": "Software investment, US$ billions (BEA B985RC).",
    "communication_equipment": "Communication equipment investment, US$ billions (BEA C275RC; the telecom-era analogue).",
    "treasury_10y_pct": "10-year Treasury par yield, average of daily values, percent.",
    "data_center_construction": "Private data-centre construction spending, US$ billions (Census C30; from 2014).",
}

# ------------------------------------------------------------------ files
FILES: dict[str, FileDoc] = {
    # ---------------- processed: panels
    "panel_quarterly.csv": FileDoc(
        "Company panel, quarterly", "company × concept × calendar quarter (long format)",
        "Standardised financials for the 14 AI-era companies, 2015 to Q3 2026: capex, D&A, operating cash flow, "
        "revenue, leases, debt, cash, RPO and more. Discrete quarters derived from year-to-date filings; fiscal "
        "quarters mapped to calendar quarters.",
        "SEC XBRL companyfacts and filing instances; Nebius quarters from its 6-K earnings releases.", "All sections"),
    "panel_annual.csv": FileDoc(
        "Company panel, annual", "company × concept × fiscal year (long format)",
        "The same concepts as the quarterly panel, by fiscal year, with the value as first reported beside the "
        "latest value.", "SEC XBRL companyfacts and filing instances.", "All sections",
        {"value_first_musd": "Value as first reported (before any later restatement), US$ millions."}),
    "tag_availability.csv": FileDoc(
        "XBRL tag availability", "company × concept",
        "Which XBRL tags each company uses for each concept, from when, and at what frequency.",
        "SEC XBRL companyfacts.", "Methods",
        {"concept": "Concept checked (capex, D&A, operating cash flow, revenue, leases, debt, RPO, segments).",
         "status": "`Quarterly`, `Annual only` or `Not in XBRL`.",
         "tags": "XBRL tags found, pipe-separated.",
         "n_facts": "Number of facts found.",
         "first_end": "Earliest period end found.",
         "last_end": "Latest period end found.",
         "forms": "Form types the facts come from, pipe-separated."}),
    "macro_quarterly.csv": FileDoc(
        "Macro context, quarterly", "calendar quarter",
        "US investment in equipment, computers, software and communication equipment, GDP, the 10-year Treasury "
        "yield and private data-centre construction, 1995 to 2026.",
        "BEA NIPA bulk files, US Treasury daily par yield curve, Census construction spending (C30).",
        "3. Scale", MACRO),
    "macro_annual.csv": FileDoc(
        "Macro context, annual", "calendar year", "Annual version of the macro series.",
        "BEA NIPA, US Treasury, Census C30.", "3. Scale", MACRO),
    "funding_annual.csv": FileDoc(
        "How the build-out is funded", "company × calendar year",
        "Operating cash flow, capex, bonds issued, debt and cash by company and year: the shift from cash-flow "
        "funding to debt.", "Company panel; bond issues from data/reference/bond_issues.csv.", "6. Debt",
        {"n_quarters": "Number of quarters of data in the year (4 = complete).",
         "bonds_issued": "Principal of bonds issued in the year, US$ millions."}),
    "telecom_annual.csv": FileDoc(
        "Telecom panel, annual", "company × fiscal year × basis",
        "The 18 telecom-era companies, 1995-2002, wide format with ratios, built from data/reference/"
        "telecom_financials.csv.", "Company 10-K filings on EDGAR (hand-extracted, each value cited).",
        "9. Telecom comparison"),
    # ---------------- processed: models
    "ratios_company.csv": FileDoc(
        "Ratios by company", "company × year (or trailing twelve months) × basis",
        "Capex ÷ revenue, capex ÷ operating cash flow, free cash flow margin, net debt ÷ EBITDA and growth rates "
        "for both panels.", "Company and telecom panels.", "2. Headline; 9. Telecom comparison"),
    "ratios_group.csv": FileDoc(
        "Ratios by group", "group × year (or trailing twelve months) × basis",
        "The same ratios summed over each group (sum of numerators ÷ sum of denominators, not an average of "
        "ratios). Each ratio has an `_n` column: the number of companies in it.", "ratios_company.csv.",
        "2. Headline; 9. Telecom comparison",
        {"group": "Group: Hyperscalers, Neoclouds, Chip & server vendors, Data-centre landlords, Control (Apple), "
                  "Telecom carriers, Telecom fibre & CLECs, Telecom data centres, Telecom vendors."}),
    "hero_aligned.csv": FileDoc(
        "Hero chart: capex ÷ operating cash flow, aligned", "series × basis × year",
        "Hyperscalers and telecom carriers aligned on years from the start of each boom (2023 and 1996 = year 0).",
        "ratios_group.csv.", "2. Headline",
        {"series": "`Hyperscalers` or `Telecom carriers`.",
         "year_from_start": "Years from the start of the boom (0 = 2023 for hyperscalers, 1996 for carriers)."}),
    "wrong_if_test.csv": FileDoc(
        "'Finding would be wrong if' test", "condition × basis",
        "The test set in advance: would the finding be wrong? Each condition compares hyperscalers with the "
        "telecom carriers' peak.", "hero_aligned.csv.", "2. Headline",
        {"condition": "Condition tested.",
         "hyperscalers": "Hyperscaler value (fraction).",
         "hyperscalers_period": "Period of the hyperscaler value.",
         "telecom": "Telecom carriers' peak value (fraction).",
         "telecom_period": "Period of the telecom value.",
         "share_of_peak": "Hyperscaler value ÷ telecom peak.",
         "threshold": "Threshold the condition uses.",
         "holds": "True if the condition holds.",
         "reading": "Plain-language reading of the result."}),
    "depreciation_sensitivity.csv": FileDoc(
        "Depreciation sensitivity, annual", "company × year",
        "Server depreciation and operating income under the actual useful lives, the lives before each change, "
        "and a 3-year life.", "Company panel; server_assets.csv; useful_life_changes.csv.", "4. Accounting",
        {"year": "Calendar year, or `TTM 2026Q3` for the twelve months to September 2026.",
         "server_additions": "Capex on servers and network equipment (capex incl. leases × server share), US$ millions.",
         "dep_actual": "Server depreciation under the lives actually used, US$ millions (model).",
         "dep_old": "Server depreciation had the lives never been lengthened, US$ millions (model).",
         "dep_3y": "Server depreciation under a 3-year life, US$ millions (model).",
         "boost_vs_old": "Operating income raised by the longer lives = dep_old − dep_actual, US$ millions.",
         "cut_3y": "Operating income lowered under a 3-year life = dep_3y − dep_actual, US$ millions.",
         "op_inc_old_lives": "Operating income had the lives not changed, US$ millions.",
         "op_inc_3y": "Operating income under a 3-year life, US$ millions.",
         "boost_pct_oi": "boost_vs_old ÷ operating income (fraction).",
         "cut_3y_pct_oi": "cut_3y ÷ operating income (fraction).",
         "server_dep_share_of_da": "Modelled server depreciation ÷ reported D&A (fraction)."}),
    "depreciation_sensitivity_quarterly.csv": FileDoc(
        "Depreciation sensitivity, quarterly", "company × calendar quarter",
        "The quarterly vintage model behind the annual table.", "As above.", "4. Accounting",
        {"capex_from_annual": "True if the quarter's capex was spread from an annual figure (years before quarterly XBRL).",
         "server_share": "Share of gross PP&E that is servers and network equipment (interpolated between year-ends).",
         "server_additions": "capex_incl_leases × server_share, US$ millions.",
         "life_actual": "Useful life in force for new servers in the quarter, years.",
         "dep_actual": "Server depreciation under the lives actually used, US$ millions.",
         "dep_old": "Server depreciation had the lives not been lengthened, US$ millions.",
         "dep_3y": "Server depreciation under a 3-year life, US$ millions.",
         "amzn_subset_share": "Amazon only: share of server additions in the 2025 shortened-life subset."}),
    "useful_life_model_check.csv": FileDoc(
        "Model vs disclosed effects of life changes", "useful-life change",
        "The depreciation model's first-year effect of each change beside the effect the company disclosed.",
        "useful_life_changes.csv; depreciation model.", "4. Accounting",
        {"change_id": "Identifier of the change (links to useful_life_changes.csv).",
         "effective": "Date the change took effect.",
         "old_years": "Life before the change, years.",
         "new_years": "Life after the change, years.",
         "lives": "Asset classes and lives changed.",
         "metric": "What the disclosed effect measures (operating income, net income, depreciation).",
         "basis": "`expected` (forecast in the filing) or `actual`.",
         "period": "Fiscal period of the disclosed effect.",
         "disclosed_musd": "Effect the company disclosed, US$ millions.",
         "model_musd": "Effect from this project's model, US$ millions.",
         "model_to_disclosed": "model_musd ÷ disclosed_musd."}),
    "required_revenue_quarterly.csv": FileDoc(
        "Required AI revenue, every scenario", "scenario × calendar quarter",
        "Annual revenue needed to recover AI capex: capex in service × capital recovery factor ÷ margin, for 108 "
        "scenarios (life 3-6 years, spread 2/4/6 points, margin 25/35/45%, AI share 50/75/100%).",
        "Company panel; 10-year Treasury from macro_quarterly.csv.", "7. Revenue gap"),
    "required_revenue_latest.csv": FileDoc(
        "Required AI revenue, latest quarter", "scenario",
        "Every scenario at Q3 2026, with the lease layer and the comparison with cloud revenue.",
        "required_revenue_quarterly.csv; cloud_revenue_quarterly.csv.", "7. Revenue gap",
        {"required_leases_musd": "Extra annual revenue needed once leases signed but not yet started begin, US$ millions.",
         "required_all_layers_musd": "Hyperscalers + neoclouds + leases, US$ millions.",
         "cloud_ttm_musd": "Cloud segment revenue, twelve months to the quarter, US$ millions.",
         "hyperscalers_to_cloud_ttm": "required_hyperscalers_musd ÷ cloud_ttm_musd.",
         "added_since_2022_musd": "Cloud revenue plus Meta revenue added since 2022, twelve months, US$ millions.",
         "hyperscalers_to_added_since_2022": "required_hyperscalers_musd ÷ added_since_2022_musd."}),
    "required_revenue_comparators.csv": FileDoc(
        "Revenue comparators", "calendar quarter",
        "Cloud revenue and revenue added since 2022, the yardsticks for the required revenue.",
        "cloud_revenue_quarterly.csv; company panel (Meta revenue).", "7. Revenue gap",
        {"cloud_ttm": "Cloud revenue of Microsoft, Alphabet, Amazon and Oracle, twelve months, US$ millions.",
         "cloud_added_since_2022": "Cloud revenue added since 2022 (twelve months), US$ millions.",
         "meta_added_since_2022": "Meta revenue added since 2022 (twelve months), US$ millions.",
         "added_since_2022": "cloud_added_since_2022 + meta_added_since_2022, US$ millions.",
         "cloud_ttm_MSFT": "Microsoft Cloud revenue, twelve months, US$ millions.",
         "cloud_ttm_GOOGL": "Google Cloud revenue, twelve months, US$ millions.",
         "cloud_ttm_AMZN": "AWS revenue, twelve months, US$ millions.",
         "cloud_ttm_ORCL": "Oracle Cloud Infrastructure revenue, twelve months, US$ millions."}),
    "cloud_revenue_quarterly.csv": FileDoc(
        "Cloud segment revenue", "company × calendar quarter",
        "Microsoft Cloud, Google Cloud, AWS and Oracle Cloud Infrastructure revenue from dimensional XBRL facts.",
        "SEC XBRL filing instances (segment members).", "7. Revenue gap",
        {"segment": "Segment reported.",
         "revenue_musd": "Revenue in the quarter, US$ millions.",
         "ttm_musd": "Revenue, twelve months to the quarter, US$ millions (blank if a quarter is missing)."}),
    # ---------------- processed: QA
    "qa_claims.csv": FileDoc(
        "QA: headline claims recomputed", "claim",
        "Every headline number in the report, recomputed independently and compared with the stated value.",
        "All processed tables.", "QA",
        {"prompt": "Project step the claim comes from (P05-P17).",
         "claim": "The claim as stated.",
         "stated": "Value stated in the report.",
         "recomputed": "Value recomputed independently.",
         "tolerance": "Largest difference accepted.",
         "unit": "Unit of the values.",
         "ok": "True if recomputed is within tolerance of stated.",
         "doc": "Note or document where the claim is made."}),
    "qa_data_quality.csv": FileDoc(
        "QA: data completeness", "company × concept",
        "Expected vs present quarters for each core concept, and negative values where none should be.",
        "Company panel.", "QA",
        {"expected": "Quarters expected.", "present": "Quarters present.",
         "missing": "Quarters missing, listed.", "n_missing": "Number of quarters missing.",
         "negative_values": "Number of negative values in a series that should not be negative."}),
    "qa_double_counting.csv": FileDoc(
        "QA: double-counting checks", "check",
        "Places where the same dollars could be counted twice (e.g. Nvidia revenue is hyperscaler capex) and how "
        "the report handles each.", "Company panel; deals.csv; commitments.csv.", "QA",
        {"check": "What is checked.", "a_label": "First amount.", "a_musd": "First amount, US$ millions.",
         "b_label": "Second amount.", "b_musd": "Second amount, US$ millions.", "ratio": "a ÷ b.",
         "handling": "How the report avoids double counting.", "status": "Outcome."}),
    "qa_first_vs_latest.csv": FileDoc(
        "QA: first-reported vs latest values", "fiscal year",
        "Hyperscaler ratios using values as first reported vs after later restatements.", "panel_annual.csv.", "QA",
        {"capex_to_ocf_latest": "Capex ÷ OCF, latest values.", "capex_to_ocf_first": "Capex ÷ OCF, first-reported values.",
         "capex_to_revenue_latest": "Capex ÷ revenue, latest values.",
         "capex_to_revenue_first": "Capex ÷ revenue, first-reported values.",
         "ocf_ratio_change_pts": "Change in capex ÷ OCF from restatements, percentage points.",
         "revenue_ratio_change_pts": "Change in capex ÷ revenue from restatements, percentage points."}),
    "qa_fiscal_alignment.csv": FileDoc(
        "QA: fiscal-to-calendar alignment", "company",
        "How each company's fiscal quarters map to calendar quarters, and checks for duplicates or gaps.",
        "Company panel.", "QA",
        {"fiscal_year_end_month": "Month the fiscal year ends.",
         "latest_fiscal_quarter_end": "End date of the latest fiscal quarter.",
         "latest_calendar_quarter": "Calendar quarter it maps to.",
         "days_before_calendar_quarter_end": "Days between the fiscal and the calendar quarter end.",
         "quarters": "Number of quarters.", "duplicate_calendar_quarters": "Calendar quarters filled twice (should be 0).",
         "gaps": "Missing calendar quarters (should be 0).", "mapping_rule_holds": "True if the midpoint rule holds.",
         "in_2026_ttm": "True if the company is in the twelve months to Q3 2026."}),
    "qa_margin_extension.csv": FileDoc(
        "QA: required revenue at higher margins", "margin",
        "Required-revenue grid extended to 55% and 65% margins.", "Required-revenue model.", "QA",
        {"n": "Number of scenarios.", "min_busd": "Lowest requirement, US$ billions.",
         "median_busd": "Median requirement, US$ billions.", "max_busd": "Highest requirement, US$ billions.",
         "at_or_below_added_since_2022": "Scenarios at or below revenue added since 2022.",
         "at_or_below_cloud_revenue": "Scenarios at or below cloud revenue."}),
    "qa_robustness.csv": FileDoc(
        "QA: robustness of the headline findings", "test × variant",
        "The headline ratios recomputed under alternative choices (leave one company out, survivors only, operating "
        "cash flow less stock pay, cash capex only, other margins).", "All processed tables.", "QA",
        {"test": "Headline being tested.", "variant": "Alternative choice.", "value": "Result.",
         "unit": "Unit of `value`."}),
    "p23_method_changes.csv": FileDoc(
        "Review (P23): method changes beside the published numbers", "area × measure",
        "Each method change the two reviewers asked for (capex counting leased assets when taken on, OCF quality, "
        "capex ÷ EBITDA, alignment, lease-adjusted leverage, required-revenue asset mix, tax and margin), with the "
        "published figure for comparison.", "ratios_group.csv, ratios_company.csv, panel_quarterly.csv, "
        "server_assets.csv, commitments_latest.csv, the required-revenue model.", "P23",
        {"area": "Finding the measure belongs to.", "measure": "Measure or variant.", "value": "Result.",
         "value2": "Second result where the row compares two (e.g. 1999 / 2000).",
         "unit": "Unit of `value` (ratio = fraction; US$B; year)."}),
    "followup_neoclouds.csv": FileDoc(
        "Review follow-up: neoclouds vs fibre builders on EBITDA and incurred capex", "measure × group × period",
        "Neoclouds (CoreWeave, Nebius) against the telecom fibre & CLEC builders on EBITDA margin, capex ÷ EBITDA, "
        "operating cash flow above EBITDA (prepayments), and capex ÷ revenue on a cash and an incurred basis.",
        "ratios_group.csv, noncash_ppe.csv.", "P23",
        {"measure": "Measure.", "value": "Result.", "unit": "Unit of `value` (ratio = fraction; US$B).",
         "note": "Caveat for the row.", "period": "Fiscal year, or 2026 TTM = 12 months to Sep 2026."}),
    "followup_incurred_capex.csv": FileDoc(
        "Review follow-up: neocloud capex counted when incurred", "company × fiscal year",
        "Cash capex plus equipment taken on but not yet paid for (us-gaap:CapitalExpendituresIncurredButNotYetPaid), "
        "under two readings of that tag: a year-end balance (add its change) or the year's non-cash additions "
        "(add the amount). Finance-lease assets taken on are added in both.",
        "noncash_ppe.csv, ratios_company.csv.", "P23",
        {"year": "Fiscal year.", "capex_cash": "Cash capex, US$ millions.",
         "leases": "Finance-lease assets taken on, US$ millions.",
         "noncash_ppe_additions": "Value of the unpaid-capex tag, US$ millions.",
         "change": "Change in that value from the year before, US$ millions.",
         "incurred_balance_reading": "Cash capex + change + leases (tag read as a year-end balance), US$ millions.",
         "incurred_flow_reading": "Cash capex + tag value + leases (tag read as the year's flow), US$ millions."}),
    "followup_returns.csv": FileDoc(
        "Review follow-up: profit added per dollar of capex", "group × measure × end period",
        "EBITDA (or operating income) added since the year before each boom, divided by the capex spent since. "
        "Credits all profit growth to the capex; telecom includes profit bought through mergers (an upper bound).",
        "ratios_company.csv, panel_quarterly.csv.", "P23",
        {"measure": "ebitda, operating_income, or EBITDA per net PP&E added.", "base_period": "Starting period.",
         "end_period": "End period.", "base_musd": "Profit (or PP&E) in the base period, US$ millions.",
         "end_musd": "Profit (or PP&E) in the end period, US$ millions.", "added_musd": "Profit added, US$ millions.",
         "capex_musd": "Capex spent after the base period (incl. finance-lease assets), US$ millions.",
         "return_on_capex": "added_musd ÷ capex_musd.",
         "capex_lagged_musd": "Capex spent up to a year before the end period, US$ millions.",
         "return_lagged": "added_musd ÷ capex_lagged_musd.", "note": "Caveat."}),
    "followup_interest_coverage.csv": FileDoc(
        "Review follow-up: interest coverage", "company × period",
        "EBITDA and operating income divided by expensed interest (capitalised interest excluded), 2022 and the "
        "12 months to Sep 2026; Nebius by fiscal year. Twelve-month interest is built from each filing's own "
        "figures (last fiscal year + year to date − the same period a year earlier).",
        "panel_quarterly.csv, panel_annual.csv, ratios_company.csv, XBRL company facts.", "P23",
        {"interest_expense": "Interest expense, US$ millions.", "ebitda_to_interest": "EBITDA ÷ interest expense.",
         "ebit_to_interest": "Operating income ÷ interest expense.", "source_tag": "XBRL tag of the twelve-month "
         "interest figure.", "note": "Why a ratio is missing, or which companies a group row covers."}),
    "followup_debt_maturities.csv": FileDoc(
        "Review follow-up: debt maturities", "company",
        "Principal due by year from each company's latest 10-K schedule (standard XBRL tags), against cash and "
        "marketable securities and four quarters of operating cash flow at that date. Nebius tags no schedule.",
        "XBRL company facts, panel_quarterly.csv.", "P23",
        {"as_of": "Fiscal year-end of the schedule.", "accn": "Accession number of the 10-K.",
         "due_1y": "Due within 12 months, US$ millions.", "due_2y": "Due in year two, US$ millions.",
         "due_3y": "Due in year three, US$ millions.", "due_4y": "Due in year four, US$ millions.",
         "due_5y": "Due in year five, US$ millions.", "due_after_5y": "Due after year five, US$ millions.",
         "total_scheduled": "Sum of the schedule, US$ millions.", "cal_period": "Calendar quarter of `as_of`.",
         "cash_and_securities": "Cash and marketable securities at `as_of`, US$ millions.",
         "ocf_year": "Operating cash flow, four quarters to `as_of`, US$ millions.",
         "due_within_3y": "Due within three years, US$ millions.",
         "due_3y_to_cash": "due_within_3y ÷ cash_and_securities.", "due_3y_to_ocf": "due_within_3y ÷ ocf_year."}),
    "qa_survivorship.csv": FileDoc(
        "QA: telecom survivorship", "telecom group × fiscal year",
        "How many telecom companies report each year, and the ratios on the companies present.",
        "telecom_annual.csv.", "QA",
        {"group": "Telecom group.", "companies": "Companies present, pipe-separated."}),
    # ---------------- reference (hand-curated, cited)
    "telecom_financials.csv": FileDoc(
        "Telecom financials, 1995-2002 (cited)", "company × fiscal year × metric × basis",
        "Annual figures for the 18 telecom-era companies read from their 10-Ks, each with the statement line "
        "quoted, plus a second, independent check against the next year's 10-K.",
        "Company 10-K filings on EDGAR.", "9. Telecom comparison",
        {"metric": "capex, revenue, operating_income, d_and_a, operating_cash_flow, total_debt, cash or impairments.",
         "basis": "`as_reported` (the year's own 10-K), `as_reported_comparative` (from the next 10-K's comparative "
                  "column) or `restated`.",
         "rule_note": "How the value was read (e.g. fiscal-year shifts, which line was used).",
         "basis_note": "Note on the basis (e.g. which restatement).",
         "checked": "Result of the second pass: match, differs (see telecom_discrepancies.csv) or not checked.",
         "check_value_musd": "Value found in the second pass, US$ millions.",
         "check_quote": "Line quoted in the second pass.",
         "check_accession": "Accession number of the filing used in the second pass.",
         "check_url": "Link to the filing used in the second pass."}),
    "telecom_discrepancies.csv": FileDoc(
        "Telecom second-pass discrepancies", "company × fiscal year × metric",
        "Every value that differs between the year's 10-K and the next one, with the reason (restatement, "
        "spin-off, pooling, re-presented discontinued operations).", "Company 10-K filings on EDGAR.", "Methods",
        {"metric": "Metric compared.", "value_musd": "Value in the year's own 10-K, US$ millions.",
         "check_value_musd": "Value in the next 10-K, US$ millions.",
         "difference_musd": "check_value_musd − value_musd, US$ millions.",
         "direction": "`later filing higher` or `later filing lower`.", "reason": "Why the value changed.",
         "check_quote": "Line quoted from the next 10-K.", "check_accession": "Accession number of the next 10-K.",
         "check_url": "Link to the next 10-K."}),
    "useful_life_changes.csv": FileDoc(
        "Server useful-life changes (cited)", "change × disclosed effect",
        "Every change to the useful life of servers and network equipment at the panel companies, with the effect "
        "the company disclosed and the quoted sentence.", "10-K and 10-Q filings.", "4. Accounting",
        {"change_id": "Identifier of the change.", "effective": "Date the change took effect.",
         "assets": "Assets affected.", "lives": "Lives before and after, by asset class.",
         "old_years": "Life before, years.", "new_years": "Life after, years.",
         "direction": "`lengthened` or `shortened`.", "reason": "Reason given by the company.",
         "metric": "What the effect measures: operating_income, net_income or depreciation_reduction.",
         "basis": "`expected` (forecast) or `actual`.", "period": "Fiscal period of the effect.",
         "value_musd": "Size of the effect, US$ millions (always positive; see income_effect for direction).",
         "income_effect": "`raises income` or `lowers income`.", "value_label": "Effect as printed in the report.",
         "eps_diluted": "Effect on diluted earnings per share, US$, where disclosed."}),
    "server_assets.csv": FileDoc(
        "Server and network equipment in gross PP&E (cited)", "company × year-end",
        "Each company's server and network equipment class of property and equipment, as a share of gross PP&E.",
        "XBRL property-class facts or the quoted 10-K PP&E table.", "4. Accounting",
        {"period_end": "Balance-sheet date.", "class_label": "Label of the PP&E class used.",
         "class_gross_musd": "Gross value of that class, US$ millions.",
         "scale": "Share of the class counted as servers and network equipment (1 = all).",
         "server_gross_musd": "class_gross_musd × scale, US$ millions.", "total_gross_musd": "Total gross PP&E, US$ millions.",
         "server_share": "server_gross_musd ÷ total_gross_musd.", "method": "`xbrl` or `text` (quoted table)."}),
    "commitments.csv": FileDoc(
        "Off-balance-sheet commitments (cited)", "company × period end × item",
        "Leases signed but not yet started, purchase commitments, construction commitments and remaining "
        "performance obligations (RPO) over time.", "10-K and 10-Q notes (text) and XBRL.", "5. Off balance sheet",
        {"period_end": "Date the commitment is measured.",
         "item": "`leases_not_commenced`, `purchase_commitments`, `construction_commitments` or `rpo`.",
         "method": "`xbrl` or `text` (quoted sentence)."}),
    "commitments_latest.csv": FileDoc(
        "Commitments vs a year of capex", "company",
        "Latest commitments beside twelve months of capex.", "commitments.csv; company panel.", "5. Off balance sheet",
        {"construction_commitments": "Construction commitments, US$ millions.",
         "leases_not_commenced": "Leases signed but not yet started, US$ millions.",
         "purchase_commitments": "Purchase commitments, US$ millions.", "rpo": "Remaining performance obligations, US$ millions.",
         "as_of": "Date of the commitments.", "capex_ttm_to": "Last quarter of the twelve-month capex.",
         "capex_ttm": "Cash capex, twelve months, US$ millions.",
         "capex_incl_leases_ttm": "Capex incl. leases, twelve months, US$ millions.",
         "off_balance_commitments": "Leases not commenced + purchase + construction commitments, US$ millions.",
         "commitments_to_capex": "off_balance_commitments ÷ capex_incl_leases_ttm (years of capex)."}),
    "deals.csv": FileDoc(
        "AI deal map (cited)", "deal",
        "Major AI deals since 2019: chip-maker stakes in customers, cloud contracts with AI labs, joint ventures, "
        "vendor financing. `disclosure` says whether the size is in a filing or only reported.",
        "8-K, 10-K, 10-Q filings; company press releases and news reports where flagged.", "8. Circularity",
        {"id": "Deal identifier.", "date": "Announcement or filing date.", "payer": "Party paying.", "payee": "Party paid.",
         "deal_type": "`compute_contract`, `equity_investment`, `chip_supply_with_warrant`, `vendor_financing` or `jv_spv`.",
         "size_musd": "Deal size, US$ millions.", "size_basis": ("How the size is stated: `stated`, `up to`, `at least`, `not disclosed`, `plan`, or "
                        "`derived` (computed from stated figures; see `structure`)."),
         "structure": "How the deal works.", "disclosure": "`disclosed in filing` or `reported` (not in a filing).",
         "source_kind": "Kind of source (filing, press release, news).", "filer": "Company whose filing discloses it.",
         "capacity_gw": "Data-centre capacity in gigawatts, where stated.", "term_years": "Contract length, years.",
         "payer_revenue_musd": "Payer's annual revenue, US$ millions.", "payer_revenue_basis": "Source of the payer's revenue.",
         "size_x_payer_revenue": "size_musd ÷ payer_revenue_musd.", "payee_revenue_musd": "Payee's annual revenue, US$ millions.",
         "payee_revenue_basis": "Source of the payee's revenue.", "size_x_payee_revenue": "size_musd ÷ payee_revenue_musd."}),
    "ai_lab_revenue.csv": FileDoc(
        "AI lab revenue (reported, not filed)", "AI lab",
        "Annualised revenue of private AI labs, used to size their commitments. These figures are reported, not "
        "from filings.", "Company statements and news reports (cited).", "8. Circularity",
        {"party": "AI lab.", "as_of": "Date of the figure.", "annualized_revenue_musd": "Annualised revenue, US$ millions."}),
    "ai_revenue_disclosed.csv": FileDoc(
        "AI revenue run rates disclosed by hyperscalers (cited)", "disclosure",
        "AI revenue run rates Microsoft and Amazon disclosed in earnings releases filed as 8-K exhibits.",
        "8-K Exhibit 99.1.", "7. Revenue gap",
        {"ai_run_rate_musd": "Annual AI revenue run rate, US$ millions.", "disclosure": "Where disclosed."}),
    "bond_issues.csv": FileDoc(
        "Bond issues (cited)", "bond issue",
        "Large bond issues by the panel companies, from 424B prospectus covers, 8-K Item 2.03 and Nebius 6-Ks; "
        "non-dollar issues converted at ECB reference rates.", "SEC filings; ECB reference rates.", "6. Debt",
        {"issued": "Issue date.", "instrument": "Type of security.", "n_tranches": "Number of tranches.",
         "tranches": "Tranches (coupon, maturity, size).", "currency": "Currency of issue.",
         "principal_local_m": "Principal in the issue currency, millions.", "usd_per_unit": "US$ per unit of the currency.",
         "fx_date": "Date of the exchange rate.", "principal_musd": "Principal, US$ millions.",
         "registered": "Registration type (e.g. registered via 424B prospectus, or private placement via 8-K).",
         "fx_source": "Source of the exchange rate.", "quote_accn": "Accession number of the filing the quote is from."}),
    "equity_offerings.csv": FileDoc(
        "Equity offerings", "offering filing",
        "Share offering filings by the panel companies (used to separate equity from debt funding).", "SEC filings.",
        "6. Debt", {"issued": "Filing date."}),
    "noncash_ppe.csv": FileDoc(
        "Non-cash PP&E additions, incl. vendor-financed (cited)", "company × fiscal year-end",
        "Property and equipment added without cash in the year (e.g. CoreWeave's OEM-financed equipment), beside "
        "cash capex.", "Supplemental cash-flow disclosures in 10-Ks.", "6. Debt",
        {"fiscal_year_end": "Fiscal year-end date.", "noncash_ppe_additions": "Non-cash PP&E additions, US$ millions.",
         "capex_cash": "Cash capex, US$ millions.", "noncash_to_cash_capex": "noncash_ppe_additions ÷ capex_cash.",
         "meaning": "What the company's line item covers."}),
    "nebius_quarterly.csv": FileDoc(
        "Nebius quarterly figures (cited)", "concept × quarter",
        "Nebius files annual XBRL only (20-F), so its quarters come from the 6-K earnings releases.",
        "Nebius 6-K earnings releases.", "Panel input"),
    "gpu_rental_prices.csv": FileDoc(
        "GPU rental list prices over time (cited)", "provider × GPU × month",
        "On-demand list price per GPU-hour at Lambda, CoreWeave and RunPod for A100 80GB, H100 SXM, H200 and B200,"
        " read from monthly Internet Archive copies of their public price pages. List prices for hourly capacity,"
        " not contract prices. CoreWeave's a-la-carte prices (2022–24) include the vCPU and RAM its 2025 node gives"
        " each GPU, so the series compares like with like.",
        "Internet Archive (Wayback Machine) copies of lambdalabs.com, lambda.ai, coreweave.com and runpod.io price"
        " pages.", "S1. GPU rental prices",
        {"provider": "GPU cloud.", "gpu": "GPU model (A100 80GB, H100 SXM, H200, B200).",
         "month": "Month of the archived copy (YYYY-MM).", "snapshot": "Date the archive captured the page.",
         "usd_per_gpu_hour": "On-demand list price, US$ per GPU-hour.",
         "note": "How the price was read (per GPU as listed, machine price ÷ GPUs, or a-la-carte total).",
         "quote": "The text the price was read from."}),
    "capex_guidance.csv": FileDoc(
        "Full-year capex guidance written in earnings releases (cited)", "one guidance statement × fiscal year",
        "Every full-year capex guidance figure the companies wrote into earnings releases filed with the SEC since"
        " 2023 (8-K Ex. 99; Nebius 6-K letters), each quoted and checked against the filing. Guidance given only on"
        " earnings calls is not included (Microsoft gives none in writing).",
        "8-K / 6-K earnings-release exhibits on SEC EDGAR.", "S2. Earnings tracker",
        {"fiscal_year": "Fiscal year the guidance is for (Oracle: year ending May; others calendar years).",
         "filed": "Date the earnings release was filed.",
         "low_busd": "Low end of the guided range, US$ billions (equal to high_busd for a single figure).",
         "high_busd": "High end of the guided range, US$ billions.", "mid_busd": "Midpoint, US$ billions.",
         "prior_low_busd": "Low end of the earlier range the same sentence cites, if any.",
         "prior_high_busd": "High end of the earlier range the same sentence cites, if any.",
         "basis": "The company's capex definition the guidance and the actuals use.",
         "change_busd": "Change in the midpoint from the previous written statement for the same year (or from the "
                        "prior range quoted), US$ billions.",
         "change": "`first`, `raised`, `lowered` or `unchanged`, from change_busd."}),
    "capex_tracker.csv": FileDoc(
        "Capex so far vs latest written guidance, fiscal year in progress", "company",
        "For each hyperscaler and neocloud: capex reported so far in the fiscal year in progress (all quarters filed,"
        " not cut at the report's window), on the company's own capex definition, against its latest written"
        " full-year guidance, and the average a quarter the rest of the year needs to reach it.",
        "capex_guidance.csv; panel_quarterly (capex, finance-lease principal); Amazon's proceeds from property and"
        " equipment sales and incentives (XBRL).", "S2. Earnings tracker",
        {"fiscal_year": "Fiscal year in progress (Oracle: to May; Microsoft: to June).",
         "quarters_reported": "Quarters of that fiscal year already reported.",
         "latest_quarter_end": "End date of the latest quarter reported.",
         "latest_quarter_busd": "Capex in the latest quarter, US$ billions, company's basis.",
         "ytd_busd": "Capex reported so far in the fiscal year, US$ billions, company's basis.",
         "basis": "The company's capex definition used for guidance and actuals.",
         "guidance_filed": "Date of the latest written guidance for the year.",
         "guide_low_busd": "Low end of that guidance, US$ billions.",
         "guide_high_busd": "High end, US$ billions.", "guide_mid_busd": "Midpoint, US$ billions.",
         "first_guide_mid_busd": "Midpoint of the first written guidance for the year, US$ billions.",
         "share_spent": "ytd_busd ÷ guide_mid_busd.", "share_of_year": "quarters_reported ÷ 4.",
         "implied_rest_busd": "guide_mid_busd − ytd_busd: capex left to reach the midpoint, US$ billions.",
         "implied_per_quarter_busd": "implied_rest_busd ÷ quarters left, US$ billions.",
         "implied_per_quarter_low_busd": "Same, to reach the low end of the guidance.",
         "implied_per_quarter_high_busd": "Same, to reach the high end of the guidance.",
         "implied_vs_latest": "implied_per_quarter_busd ÷ latest_quarter_busd − 1 (positive: must spend more a "
                              "quarter than in the latest quarter).",
         "source_url": "Link to the release with the latest guidance.", "quote": "The guidance sentence quoted.",
         "next_year_low_busd": "Low end of guidance for the following fiscal year, if written, US$ billions.",
         "next_year_high_busd": "High end of that guidance, US$ billions.",
         "next_year_filed": "Date that guidance was filed."}),
    "capex_guidance_vs_actual.csv": FileDoc(
        "Written capex guidance vs the outcome, finished fiscal years", "company × fiscal year",
        "First and last written full-year guidance for each finished fiscal year, against the capex the company"
        " reported for the year, on its own capex definition.", "capex_guidance.csv; panel_quarterly.",
        "S2. Earnings tracker",
        {"statements": "Number of written guidance statements for the year.",
         "first_filed": "Date of the first written guidance.", "first_low_busd": "Its low end, US$ billions.",
         "first_high_busd": "Its high end, US$ billions.", "last_filed": "Date of the last written guidance.",
         "last_low_busd": "Its low end, US$ billions.", "last_high_busd": "Its high end, US$ billions.",
         "actual_busd": "Capex for the fiscal year, US$ billions, company's basis.",
         "actual_vs_first_mid": "actual_busd ÷ first midpoint − 1.",
         "actual_vs_last_mid": "actual_busd ÷ last midpoint − 1.",
         "within_last_range": "True if the actual fell within the last written range.",
         "basis": "The company's capex definition used for guidance and actuals."}),
    **{name: FileDoc(title, grain, about, _S3_SOURCE, "S3. AI labs", {**_S3_COLS, **cols})
       for name, (title, grain, about, cols) in {
        "ai_lab_funding.csv": (
            "AI labs: money raised (cited)", "one funding round or issue",
            ("Equity rounds, IPOs and parent-company debt of OpenAI, Anthropic and xAI since 2024 (Anthropic and xAI"
            " from SEC filings; OpenAI from its own announcements). xAI's 2026 rows are SpaceX's, which owns xAI."),
            {"date": "Month the round closed (YYYY-MM), or year where the filing gives only the year.",
             "round": "Round or instrument.", "amount_musd": "Amount raised, US$ millions (net for IPOs).",
             "post_money_valuation_busd": "Post-money valuation, US$ billions, only where the source states it."}),
        "ai_lab_commitments.csv": (
            "AI labs: compute commitments by supplier (cited)", "lab × supplier agreement",
            ("Multi-year compute and infrastructure commitments by counterparty. Anthropic: its prospectus. OpenAI:"
            " the contracts in deals.csv (mostly its suppliers' filings; Oracle's $300B reported). xAI: SpaceX's"
            " company-wide total (xAI mainly builds rather than rents)."),
            {"counterparty": "Supplier (or 'All suppliers' for a company-wide total).",
             "amount_musd": "Committed spend, US$ millions.",
             "basis": "How the amount is stated: at least, up to, about, more than, stated.",
             "term": "Period the commitment runs over, as stated.",
             "in_stated_total": "True if the amount is part of the lab's stated commitments total.",
             "deal_id": "Row id in deals.csv (OpenAI rows)."}),
        "ai_lab_financials.csv": (
            "AI labs: revenue, operating income, capex, commitments, cash (cited)", "lab × metric × period",
            ("Anthropic from its IPO prospectus; xAI as SpaceX's AI segment (which also holds X) from SpaceX's"
            " prospectus and 10-Q; OpenAI's revenue run rates from its announcements and press reports, and"
            " Microsoft's revenue from OpenAI from Microsoft's 10-Q."),
            {"metric": "What the value measures (see metric_description).",
             "period": "FY2025, 9M2026 (Jan-Sep), 2026Q3, or the as-of date (YYYY-MM-DD) for stocks and run rates.",
             "value_musd": "Value, US$ millions (customer_revenue_share: percent).",
             "metric_description": "Plain-language meaning of the metric."}),
        "ai_labs_summary.csv": (
            "AI labs: revenue, commitments, money raised and capex compared", "lab",
            ("One row per lab: annual revenue (latest quarter × 4 where filed; else the latest reported run rate),"
            " compute commitments and their multiple of revenue, money raised since 2024, capex ÷ revenue."),
            {"revenue_basis": "How annual_revenue_musd is measured.",
             "revenue_kind": "Source kind of the revenue figure.",
             "commitments_musd": "Total compute commitments as stated, US$ millions.",
             "commitments_basis": "What the commitments figure covers.",
             "commitments_kind": "Source kind of the commitments figure.",
             "commitments_next_12m_musd": "Commitments due in the next 12 months, US$ millions (Anthropic only).",
             "capex_9m2026_musd": "Capex, January-September 2026, US$ millions.",
             "revenue_9m2026_musd": "Revenue, January-September 2026, US$ millions.",
             "operating_income_9m2026_musd": "Operating income, January-September 2026, US$ millions.",
             "commitments_in_filings_musd": "Commitments disclosed in SEC filings (OpenAI: its suppliers'), US$M.",
             "commitments_by_supplier_musd": "Sum of the supplier rows in ai_lab_commitments.csv inside the total.",
             "annual_revenue_musd": "Annual revenue as described in revenue_basis, US$ millions.",
             "commitments_x_revenue": "commitments_musd ÷ annual_revenue_musd.",
             "commitments_in_filings_x_revenue": "commitments_in_filings_musd ÷ annual_revenue_musd.",
             "raised_since_2024_musd": "Sum of ai_lab_funding.csv rows dated 2024 or later, US$ millions.",
             "capex_x_revenue_9m2026": "capex_9m2026_musd ÷ revenue_9m2026_musd."}),
    }.items()},
    "xbrl_fact_exclusions.csv": FileDoc(
        "XBRL facts left out as filer tagging errors (cited)", "one fact",
        "Facts a company tagged wrongly (e.g. one line of a table tagged as the total), each checked against the "
        "filing's printed table; the panel build skips them.", "10-K/10-Q filings (printed tables).", "Panel input",
        {"tag": "Taxonomy and tag, e.g. us-gaap:ShareBasedCompensation.", "start": "Period start.",
         "end": "Period end.", "accn": "Accession number of the filing with the wrong tag.",
         "value_musd": "Tagged value, US$ millions.", "correct_musd": "Value printed in the filing, US$ millions.",
         "reason": "What is wrong with the tag."}),
}

CONCEPTS = {
    "capex": "Cash purchases of property and equipment",
    "fin_lease_principal": "Finance-lease principal repayments",
    "da": "Depreciation and amortisation", "depreciation": "Depreciation only",
    "ocf": "Operating cash flow", "revenue": "Revenue", "operating_income": "Operating income",
    "net_income": "Net income", "impairment": "Impairments", "ppe_net": "Net property and equipment",
    "op_lease_liab": "Operating-lease liabilities", "fin_lease_liab": "Finance-lease liabilities",
    "lt_debt": "Total debt", "debt_issued": "Debt issued in the period", "cash": "Cash and equivalents",
    "marketable_securities": "Marketable securities", "rpo": "Remaining performance obligations",
    "purchase_commitments": "Purchase commitments",
    "fin_lease_rou_added": "Finance-lease assets taken on", "op_lease_rou_added": "Operating-lease assets taken on",
    "sbc": "Stock-based compensation", "interest_expense": "Interest expense (expensed)", "deferred_tax": "Deferred income taxes (cash-flow add-back)",
}


def published() -> list:
    """Published CSVs, in the order of FILES (panels first); files not yet in FILES go last."""
    order = {n: i for i, n in enumerate(FILES)}
    key = lambda p: (order.get(p.name, len(order)), p.name)
    return sorted(PROCESSED.glob("*.csv"), key=key) + sorted(REFERENCE.glob("*.csv"), key=key)


def describe(name: str, col: str) -> str | None:
    doc = FILES.get(name)
    if doc and doc.columns and col in doc.columns:
        return doc.columns[col]
    if col.endswith("_n") and col[:-2] in COMMON:
        return f"Number of companies in `{col[:-2]}`."
    return COMMON.get(col)


def dictionary() -> pd.DataFrame:
    rows = []
    for p in published():
        df = pd.read_csv(p, low_memory=False)
        for c in df.columns:
            rows.append(dict(folder=p.parent.name, file=p.name, column=c, dtype=str(df[c].dtype),
                             non_null=int(df[c].notna().sum()), description=describe(p.name, c)))
    return pd.DataFrame(rows)


def missing() -> list[str]:
    """Published files or columns with no description (the test asserts this is empty)."""
    out = [f"file {p.name}" for p in published() if p.name not in FILES]
    d = dictionary()
    out += [f"{r.file}: {r.column}" for r in d[d.description.isna()].itertuples()]
    out += [f"listed but not published: {n}" for n in FILES if not any(p.name == n for p in published())]
    return out


# Parquet the pipeline writes itself, with proper types: never overwrite these from the CSV.
NATIVE_PARQUET = {"panel_quarterly", "panel_annual", "funding_annual", "ratios_company", "ratios_group", "telecom_annual"}


def write_parquet() -> None:
    for p in published():
        if p.stem in NATIVE_PARQUET:
            continue
        pd.read_csv(p, low_memory=False).to_parquet(p.with_suffix(".parquet"), index=False)


# ------------------------------------------------------------------ markdown
CONVENTIONS = """\
- **Money** is in **US$ millions** unless the column name says otherwise: `_musd` = US$ millions, `_busd` = US$ billions.
  The macro series (`macro_*.csv`) are in **US$ billions at seasonally adjusted annual rates**, and
  `treasury_10y_pct` is a percentage.
- **Ratios are fractions**: 0.97 means 97%. Capex ÷ operating cash flow above 1 means a company spends more on
  capex than its operations bring in.
- **Headline capex** (`capex_incl_leases`) = cash capex + finance-lease assets taken on (`fin_lease_rou_added`);
  lease principal repaid (`capex_incl_principal`) and cash-only capex (`capex`, `capex_cash_*`) are kept as sensitivities.
- **Quarters** are calendar quarters (`2026Q3`). Fiscal quarters are mapped to the calendar quarter holding most of
  them (Microsoft's year ends in June, Oracle's in May, Nvidia's in late January).
- **Every value read from a filing** in `data/reference/` has a `source_url` and a `source_note` (or the filing's
  accession number), and most have the quoted sentence or statement line (`quote`), checked automatically against the
  filing text. `commitments_latest.csv` summarises cited rows of `commitments.csv`.
- **Reported vs filed**: a few figures (AI labs' revenue, some deal sizes) come from company statements or news,
  not filings. They are marked in `disclosure` / `source_kind` and labelled wherever they appear.
"""


def _file_table(folder: str, link: bool) -> str:
    lines = ["| File | What one row is | Rows | Contents |", "|---|---|---:|---|"]
    for p in published():
        if p.parent.name != folder:
            continue
        doc = FILES[p.name]
        n = len(pd.read_csv(p, low_memory=False))
        stem = p.stem
        if link:
            breakable = p.name.replace("_", "_<wbr>")  # break at underscores, not mid-word
            name = (f'**{doc.title}**<br><a href="{RAW_URL}/{folder}/{p.name}"><code class="wrap">{breakable}</code></a>'
                    f" · [Parquet]({RAW_URL}/{folder}/{stem}.parquet)")
        else:
            name = f"**{doc.title}**<br>[`{p.name}`](data/{folder}/{p.name}) · [Parquet](data/{folder}/{stem}.parquet)"
        lines.append(f"| {name} | {doc.grain} | {n:,} | {doc.about} |")
    return "\n".join(lines)


def _columns_md(heading: str) -> str:
    d = dictionary()
    out = []
    for p in published():
        doc = FILES[p.name]
        out.append(f"{heading} `{p.name}` — {doc.title}\n")
        out.append(f"{doc.about}\n\n*One row:* {doc.grain}. *Source:* {doc.source} *Used in:* {doc.section}.\n")
        out.append("| Column | Type | Description |\n|---|---|---|")
        for r in d[d.file == p.name].itertuples():
            out.append(f"| `{r.column}` | {r.dtype} | {r.description} |")
        out.append("")
    return "\n".join(out)


def _concepts_md() -> str:
    return "| Concept | Meaning |\n|---|---|\n" + "\n".join(f"| `{k}` | {v} |" for k, v in CONCEPTS.items())


CITE = f"""\
> Pospisil, J. (2026). *Building Ahead of Demand: Is the AI Capex Boom a Bubble?* Data and code, version {VERSION}.
> {REPO}

Each release is archived on Zenodo; [10.5281/zenodo.25309993](https://doi.org/10.5281/zenodo.25309993) always points to the latest version. Citation metadata: [`CITATION.cff`]({REPO}/blob/main/CITATION.cff).
"""

LICENCE = f"""\
- **Data** in `data/processed/` and `data/reference/`: [CC BY 4.0]({REPO}/blob/main/data/LICENSE). Use, share and
  adapt with credit.
- **Code**: [MIT]({REPO}/blob/main/LICENSE).
- **Sources**: SEC EDGAR filings are public records; BEA, Census and US Treasury data are public domain; ECB
  reference rates are free to reuse with attribution.
- Raw SEC downloads (`data/raw/`) and intermediate tables (`data/interim/`) are not published. Rebuild them with
  `make ingest build`.
"""

SOURCES = """\
| Source | Used for |
|---|---|
| SEC EDGAR XBRL companyfacts API and filing XBRL instances | Company panel (14 companies, 2015-2026) |
| SEC EDGAR 10-K, 10-Q, 20-F, 8-K, 6-K, 424B filings (text) | Useful lives, commitments, deals, bonds, server assets, AI revenue disclosures |
| SEC EDGAR 10-K filings, 1996-2003 | Telecom panel (18 companies, 1995-2002) |
| BEA NIPA bulk files | Investment and GDP |
| US Treasury daily par yield curve | 10-year Treasury yield |
| Census construction spending (C30) | Private data-centre construction |
| ECB euro foreign exchange reference rates | Converting non-dollar bonds |
| Company statements and news reports (flagged `reported`) | AI labs' revenue, some deal sizes |
"""


def data_md() -> str:
    return f"""# Data

Data behind *Building Ahead of Demand: Is the AI Capex Boom a Bubble?*
Report: https://johnpospisil.github.io/ai-capex-bubble/ · Version {VERSION}.

Every file comes as CSV and Parquet. The column dictionary is also in machine-readable form:
[`data/dictionary.csv`](data/dictionary.csv). This file is generated by `python -m acb.build.data_dictionary`;
do not edit it by hand.

## Conventions

{CONVENTIONS}
## Files

### `data/processed/` — built by the code

{_file_table("processed", link=False)}

### `data/reference/` — hand-curated, every value cited

{_file_table("reference", link=False)}

## Concepts in the company panel

{_concepts_md()}

## Sources

{SOURCES}
## Licence

{LICENCE}
## How to cite

{CITE}
## Column dictionary

{_columns_md("###")}"""


def data_qmd() -> str:
    return f"""---
title: "Data"
description: "Every file behind the report: download, dictionary, sources, licence and how to cite."
---

<!-- Generated by `python -m acb.build.data_dictionary`; do not edit by hand. -->

Every number in the report comes from the files below. Each file is available as CSV and Parquet, under a
CC BY 4.0 licence. The code that builds them is in the [repository]({REPO}).

- **Download everything**: [zip of the repository]({REPO}/archive/refs/heads/main.zip) (data in `data/processed/` and `data/reference/`).
- **Column dictionary, machine-readable**: [`dictionary.csv`]({RAW_URL}/dictionary.csv).
- **Rebuild from source**: see [Reproduce](#reproduce) below.

## Conventions

{CONVENTIONS}
## Built by the code (`data/processed/`)

{_file_table("processed", link=True)}

## Hand-curated, every value cited (`data/reference/`)

{_file_table("reference", link=True)}

## Concepts in the company panel

{_concepts_md()}

## Sources

{SOURCES}
## Licence

{LICENCE}
## How to cite

{CITE}
## Reproduce {{#reproduce}}

Two routes. Both need [uv](https://docs.astral.sh/uv/) and [Quarto](https://quarto.org/).

**From the published data** (no downloads): rebuilds the charts and the report, and runs the tests
(tests that re-read the SEC filings are skipped).

```bash
git clone {REPO}.git && cd ai-capex-bubble
make setup
make offline        # figures -> test -> report
```

**From the SEC filings** (full rebuild, about 1-2 GB of downloads, cached in `data/raw/`). The SEC asks every
automated client to identify itself, so put your own contact in `.env` first:

```bash
cp .env.example .env    # set SEC_USER_AGENT="Your Name your@email"
make setup
make all            # ingest -> build -> models -> qa -> figures -> test -> report
```

## Column dictionary

Every column of every file. Money in US$ millions and ratios as fractions unless stated.

{_columns_md("###")}"""


def build() -> pd.DataFrame:
    gaps = missing()
    if gaps:
        raise SystemExit("Undescribed published data:\n  " + "\n  ".join(gaps))
    write_parquet()
    d = dictionary()
    d.to_csv(ROOT / "data" / "dictionary.csv", index=False)
    (ROOT / "DATA.md").write_text(data_md())
    (ROOT / "report" / "data.qmd").write_text(data_qmd())
    return d


if __name__ == "__main__":
    d = build()
    print(f"{d.file.nunique()} files, {len(d)} columns described -> DATA.md, report/data.qmd, data/dictionary.csv")
