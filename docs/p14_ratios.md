# P14 — Ratios for both booms

> **Revised 2026-12-14 (P23 review).** Headline capex now counts finance-lease assets when taken on (`fin_lease_rou_added`), not principal repaid. Hyperscaler capex ÷ OCF, 12 months to Sep 2026: 100% (was 97%); capex ÷ revenue 38% (was 36%); FCF margin about 0% (was 1%). New ratios: capex ÷ EBITDA (102%), capex ÷ D&A (392%), capex ÷ OCF less stock pay (115%) and less deferred tax too (135%), lease-adjusted net debt ÷ EBITDA (0.42×). See [p23_method_changes.md](p23_method_changes.md). The figures below are as first built.

Code: `src/acb/models/ratios.py` (`make models`). Tests: `tests/test_ratios.py`.
Chart: `report/figures/p14_ratio_small_multiples.{png,html,csv}`.

## Decisions applied

- **Telecom headline: as reported** (what investors saw at the time). The decision was made 2026-12-11. The sensitivity is `restated_where_available`: WorldCom and Qwest 2000–2001 restated, every other company as reported.
- **Two EBITDA versions** (decided 2026-12-11):
  - `ebitda` = operating income + D&A, as reported;
  - `ebitda_before_impairments` = the same plus impairments of goodwill, intangibles, property and leases.

  Net debt/EBITDA is given on both.
- **Capex for the headline ratios is `capex_incl_leases`** (cash capex + finance-lease principal), with cash-only capex as a sensitivity (`capex_cash_to_revenue`, `capex_cash_to_ocf`). For telecom the two are equal, because the builders bought their networks outright.

## Outputs

| File | Rows |
|---|---|
| `data/processed/ratios_company.{csv,parquet}` | One per company × period × basis: the levels used and every ratio. |
| `data/processed/ratios_group.{csv,parquet}` | One per group × period × basis. Each ratio is the sum of its numerator over the sum of its denominator across the group's companies that report both; `<ratio>_n` gives how many companies that is. Growth rates compare the same companies in both years. |

**Ratios:**
- capex ÷ revenue;
- capex ÷ operating cash flow;
- free cash flow after capex (and as a share of revenue);
- D&A growth minus revenue growth, in percentage points (above zero means depreciation is growing faster than revenue);
- net debt ÷ EBITDA, on both EBITDA versions.

A ratio is left blank when its denominator is zero or negative. That rule hides every fibre-builder capex/OCF and net-debt/EBITDA, because their operating cash flow and EBITDA were negative throughout the boom.

**Groups:**
- AI panel: hyperscalers, neoclouds, chip & server vendors, data-centre landlords, and Apple as the control;
- telecom panel: carriers, fibre & CLECs, data centres (Exodus), and vendors.

## Periods

- **AI panel: calendar years from 2015.**
  - A year is built from the company's discrete fiscal quarters mapped to calendar quarters, and needs all four.
  - December year-end companies fall back to the 10-K figure where quarters are incomplete (CoreWeave before its 2025 IPO).
  - The current year is the twelve months to 2026 Q3 (`2026 TTM`). Nvidia and Broadcom's latest fiscal quarters map to calendar Q2, so their TTM ends one quarter earlier; the `ttm_end` column records this.
  - A `2025 TTM` row exists only for the TTM growth rates, so its balance-sheet fields are blank.
- **Nebius starts in 2022.** Nebius Group was Yandex N.V. until the 2024 divestiture, and its earlier filings describe the search business.
- **Telecom panel: fiscal years 1995–2002** (P13).

## Impairments (new in P14)

- **AI panel:** a new XBRL concept `impairment` in `build/standardise_tags.py`.
  - It covers the tags for asset, goodwill, intangible, long-lived-asset, lease and real-estate impairments. Impairments of investments are excluded, because they sit below operating income.
  - The tags overlap (a total and its parts), so one tag is used per period, in priority order.
  - Many companies tag impairments only in the 10-K. In those cases the part of the fiscal-year total not found in the quarters is placed in the fiscal year's last quarter.
  - Largest charges: Microsoft $6.2B (FY2012, aQuantive) and $7.5B (FY2015, Nokia phones); Meta $2.2B and $2.4B (2022–23, office consolidation); Amazon $1.1B (2022) and $1.3B (2025).
- **Telecom panel:** a new metric `impairments` in `build/telecom.py`.
  - It reads the impairment and write-down add-back lines in the consolidated cash-flow statement, quoted and checked like the other metrics (100 values: 20 above zero; 71 match the later 10-K; 9 differ).
  - The differences are mostly the later filing moving the charge to a different line, or folding it into restructuring or "special charges".
  - Combined lines are taken as printed. Examples: Lucent's "non-cash portion of business restructuring charges and asset impairments" ($9.3B, 2001); McLeodUSA's "restructuring, asset impairment and other charges" ($2.9B, 2001); Nortel's "non-cash portion of special charges and related asset write downs" ($13.5B, 2001).
  - A filing with no such line reads zero. As first reported, WorldCom's 2001 shows none; the restatement shows $12.8B.

## Findings (direction stated in words)

- **Hyperscalers are close to the telecom carriers' 1997–98 level.**
  - Their combined capex rose to 97% of operating cash flow in the twelve months to Q3 2026, up from 70% in 2025 and 28% in 2015.
  - The telecom carriers were at 99% (1997) and 101% (1998). They then rose to 141% in 2000 as reported, or 162% with WorldCom and Qwest restated.
- **Hyperscaler free cash flow after capex fell to 1% of revenue** (2026 TTM), down from 11% in 2025 and 21% in 2015.
- **Two hyperscalers already spend more than their operating cash flow:** Oracle (162%) and Amazon (129%, 2026 TTM). Oracle's capex also exceeds its revenue (106%).
- **Depreciation is growing faster than revenue.** Hyperscaler D&A rose 36% while revenue rose 19% (2026 TTM), a gap of 17 points, up from 5 points in 2024. Telecom carriers ran 18–38 points in 1997–2001; fibre builders reached 166 points in 2000.
- **Leverage: the hyperscalers still hold more cash than debt as a group, but the gap is closing.**
  - Net debt ÷ EBITDA rose from −1.3× (2018, net cash) to −0.02× (2026 TTM), close to zero.
  - The telecom carriers were at 2.0–3.4× in 1999–2001 as reported, and 4.0–4.2× before impairments with the restatements.
  - Neoclouds are at 8.7× and data-centre landlords at 5.7×.
- **Impairments matter mainly in the bust years.** The carriers' 2002 net debt ÷ EBITDA is 42× as reported and 2.5× before impairments. Restated WorldCom 2000 EBITDA is −$40.6B as reported and $6.6B before impairments.
- **Chip & server vendors look the opposite of a capex boom:** capex is 2–4% of revenue. As with Lucent, Nortel and Cisco, their exposure runs through customers' spending, not their own.

## Caveats

- Cash definitions differ by panel:
  - AI panel: cash, equivalents and current marketable securities;
  - telecom panel: cash and equivalents only, which makes telecom net debt higher than a like-for-like measure would. `net_debt_cash_only` gives the AI panel on the telecom definition.
- Total debt excludes lease liabilities in both panels. Leases signed but not yet commenced are in P10.
- REITs (Equinix, Digital Realty): capex is development spending and operating cash flow is before dividends, so capex/OCF above 100% is normal for them.
- Group totals change as companies enter or leave. `n_companies` and `<ratio>_n` show this; the telecom panel grows to 18 companies by 1999 and shrinks after 2000.
- Survivorship: the telecom panel includes the failures, but a company that stopped filing drops out of later years, so 2001–2002 group totals describe the survivors.
