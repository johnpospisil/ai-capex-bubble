# P05 — Tag standardisation: decisions and caveats (2026-12-05)

Code: [src/acb/build/standardise_tags.py](../src/acb/build/standardise_tags.py) · Output: `data/processed/panel_quarterly.{csv,parquet}`, `panel_annual.{csv,parquet}`

## Sources combined
1. **SEC companyfacts API** (standard taxonomies).
2. **Each filing's own XBRL instance** (571 10-K/10-Q/20-F filings since 2015, [xbrl_instance.py](../src/acb/ingest/xbrl_instance.py)). This adds company extension tags (e.g. `msft:DepreciationAmortizationAndOther`), one-dimension facts (segment revenue, for P17), and filings the API lagged on (DLR Q2–Q3 2026).
3. **Nebius 6-K interim statements**, hand-extracted with citations: [data/reference/nebius_quarterly.csv](../data/reference/nebius_quarterly.csv) (2025-Q1 to 2026-Q3; Q4 2025 = 20-F FY − 9M).

## Rules
- **Latest filing wins** for any period. The first-reported value is kept (`value_first_musd` in the annual panel) so restatements stay visible.
- **Mis-dated facts are dropped:** a 10-Q fact more than 380 days, or a 10-K fact more than 1,150 days, before the filing's own period of report. Example: Equinix's Q1-2025 revenue tagged with 2023 dates.
- **Quarters:** the direct 3-month fact, YTD differences (Q4 = FY − 9M) and Q1 = 6M − Q2 are all candidates. When they disagree, the candidate resting on the **most recent filing** wins, so recast years stay internally consistent (e.g. MSFT FY2025 D&A).
- A "3-month" fact equal to the 12-month value for the same end date is treated as a mis-dated annual figure and dropped (Oracle FY2018–22 revenue).
- **Fiscal year** = the year the fiscal year ends (how every panel company labels it). **Calendar quarter** = the quarter containing the fiscal period's midpoint (NVDA's quarter ending late January → calendar Q4).
- Balances dated the 1st right after a period-end are standard-adoption opening balances and are dropped. 52/53-week quarters that end on the 1st (AAPL, AMD) are kept.

## Concept definitions (choices that matter)
| Concept | Choice |
|---|---|
| capex | Cash purchases of PP&E. **Excludes finance leases** (shown separately as `fin_lease_principal`). Meta's $37.3B 2024 matches "purchases of property and equipment"; its $39.2B headline adds finance-lease principal. |
| capex — Amazon | Gross purchases. Amazon changed presentation in 2017; H1-2017 gross sits under `PaymentsForProceedsFromProductiveAssets`. **Pre-2017 quarters may be net of incentives.** |
| capex — Nvidia | "Purchases related to property and equipment and intangible assets" (10-K uses the extension tag `nvda:PurchasesOfPropertyAndEquipmentAndIntangibleAssets`). |
| capex — DLR, EQIX | Development and improvement spending; **excludes acquisitions of operating properties.** |
| da | Cash-flow-statement D&A. Oracle, Broadcom and AMD (post-2022) = depreciation + acquisition-intangible amortization lines. **Alphabet = depreciation of P&E only** (its intangible amortization is small and tagged inconsistently). |
| revenue | Total revenue; one series across the 2018 ASC 606 tag change. |

## Known exceptions (quarters ≠ fiscal year, documented in tests)
| Company · year | Reason |
|---|---|
| MSFT FY2016 revenue | ASC 606 full retrospective adoption recast FY2016; restated quarters never filed |
| AMD FY2016 revenue | ASC 606 full retrospective: 4,319 restated vs 4,272 as reported |
| MSFT FY2015 OCF | Later cash-flow recast; 0.2% gap |
| SMCI FY2015 revenue | 2019 restatement of FY2015–17 after audit-committee investigation |

## Coverage gaps carried forward
- **Not yet filed:** NVDA (fiscal Q3 FY2027 10-Q) and AVGO (fiscal Q4 FY2026 10-K) for calendar 2026-Q3.
- **AVGO** quarters start mid-FY2017 (current registrant). **CoreWeave** quarters start 2024 (FY2023 annual only).
- **Debt (`lt_debt`)** is incomplete for DLR, GOOGL, SMCI, CRWV and META (no debt before 2022). This is fixed in **P12**.
- **Leases not yet commenced, useful lives, segment revenue:** from filing text and dimensional facts in P08–P10 and P17.

## Spot checks (pinned in tests/test_panel.py)
MSFT FY2025 capex 64,551 · GOOGL 2024 52,535 · AMZN 2024 82,999 · META 2024 37,256 · AMZN 2017 11,955 ($M). Quarter sums reconcile to the fiscal-year value for all 675 company × concept × fiscal-year checks since 2015 (capex, D&A, OCF, revenue, operating income), apart from the four documented exceptions.
