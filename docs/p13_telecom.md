# P13 — Telecom-boom panel, 1995–2002

Code: `src/acb/build/telecom.py` (`make build`, or `uv run python -m acb.build.telecom`).
Tests: `tests/test_telecom.py`.

## Outputs

| File | What it holds |
|---|---|
| `data/reference/telecom_financials.csv` | Long table, one row per company × fiscal year × metric × basis. Columns: the value (US$ millions), the statement line(s) quoted from the filing, a rule note, the filing (form, accession, date, EDGAR index URL), `source_note` (statement and column), and the second-pass check (value, quote, filing). Replaces the P03 pilot rows. |
| `data/reference/telecom_discrepancies.csv` | Every value where the second pass differs from the first by more than 0.2% (and more than $1.5M), with the direction and a reason. |
| `data/processed/telecom_annual.csv` / `.parquet` | Wide table, one row per company × fiscal year × basis (`as_reported`, `restated`). Adds EBITDA (operating income + D&A), net debt, free cash flow (OCF − capex), capex/revenue, capex/OCF and net debt/EBITDA. Ratios are left blank when the denominator is zero or negative. |
| `report/figures/p13_telecom_capex.png` / `.html` / `.csv` | Capex and capex as a share of revenue by company, 1995–2002. |

Metrics: revenue, operating income, D&A, operating cash flow, capex, total debt and cash.
- **Capex** is purchases of property and equipment from the cash-flow statement, stored as a positive amount. Global Crossing adds its separate subsea-construction line, and WorldCom adds its "Embratel and undersea cables" line.
- **Total debt** is short-term borrowings plus the current portion of long-term debt plus long-term debt and capital-lease obligations. It excludes preferred securities.
- **D&A** is the cash-flow add-back, including goodwill amortization.

Figures are as printed: US$ millions, fiscal years (Lucent's year ends in September, Cisco's in July, all others in December). Nortel reports in US dollars.

## Method

1. **Pass 1: as reported.**
   - The current-year column of the 10-K for that fiscal year, read from the full EDGAR submission.
   - Where the 10-K incorporates the annual report by reference, the submission includes Exhibit 13. AT&T 1998–99 come from 10-K/As.
   - Statement blocks are found by heading and ranked: consolidated over combined; upper-case headings over mixed-case, because selected-data tables reuse the wording.
   - Within a block, the line is matched by label. Wrapped labels are joined. The column is chosen by the year printed in the header, since some filers print the oldest year first.
   - Units (thousands or millions) are read from the statement header.
2. **Comparative-only years.** Some years come from the prior-year column of the next 10-K:
   - years before a company's first 10-K: Nortel 1998–99, Williams 1997–98, Genuity 1999, Exodus 1997;
   - years with no 10-K of their own: Global Crossing 2001, during Chapter 11;
   - years whose own 10-K is unusable: Lucent's nine-month 1996 transition period (twelve months to September 1996 used instead), and Metromedia Fiber and Teligent 1997, whose statements are in whole dollars.

   These rows carry `basis = as_reported_comparative`.
3. **Pass 2: independent check.** The same figure is read again from a different document: the prior-year column of the next 10-K. Every difference is logged with a reason.
4. **Restated basis.** These rows carry `basis = restated` and sit beside the as-reported values; they are not re-checked.
   - WorldCom 2000–2001 come from its FY2002 10-K, filed March 2004 after the fraud.
   - Qwest 2000–2001 come from its FY2002 10-K, filed October 2003. That filing also shows the Dex directory business as discontinued operations.
5. **Per-filing overrides.** A handful of filings need a rule of their own, each with a note in the data (`OVERRIDES` in the code):
   - unlabelled total rows: Qwest 1997, Nortel 2000, PSINet 2000;
   - a cash-flow header in the McLeodUSA 1999 10-K that says thousands while the figures are millions;
   - fresh-start columns: McLeodUSA 2002 adds the reorganized and predecessor periods;
   - pro forma columns: XO 2002, Winstar 1996.

## Coverage

- **Values:** 693 of 700 company-year-metric values were found, plus 26 restated values.
- **Missing values (7), each with a note:**
  - total debt for WorldCom, XO and Global Crossing at end-2002: in Chapter 11, debt sits inside "liabilities subject to compromise";
  - Nortel 1998 debt and cash, and Williams 1997 debt and cash: the first 10-K shows only two balance-sheet years.
- **Out of scope:** Level 3 before 1998, because until the split-off the registrant was Peter Kiewit Sons' (construction and mining).
- **Companies per year:** the panel grows from 3 companies in 1995 (EDGAR 10-Ks start with fiscal 1995) to 18 in 1999, then shrinks to 11 in 2002 as companies failed or stopped filing. Totals across the panel mix these changes. Like-for-like figures are quoted below where they matter.

## Second-pass results

| Check outcome | Values |
|---|---|
| Matches the later 10-K | 344 |
| Differs (logged in `telecom_discrepancies.csv`) | 174 |
| No later 10-K to check against (last filing, or the company stopped filing) | 140 |
| Not checked: the later filing does not show that item | 42 |

**Causes of the 174 differences.** The reading errors the check turned up were fixed (see below). The 174 differences that remain are the later filing printing a different number, and both quoted lines are in the data:
- discontinued operations re-presented:
  - AT&T: Lucent and NCR, AT&T Wireless, AT&T Broadband;
  - Lucent: Avaya, Agere;
  - Nortel: access solutions;
  - Williams: Solutions;
- pooling-of-interests mergers that restate prior years: WorldCom (Brooks Fiber, SkyTel), AT&T (TCG), Lucent (Ascend), Cisco;
- the Qwest/US WEST reverse acquisition, where the 1999 comparative is US WEST;
- the WorldCom and Qwest fraud and accounting restatements;
- 30 minor reclassifications under 3%;
- 25 larger re-presentations where the filing names no single cause.

**Reading errors the check found and fixed:**
- a wrapped label read twice (Sprint 2001 debt);
- a prose sentence read as a revenue line (XO);
- "Long term debt" without the hyphen (Global Crossing 1998);
- a debt-maturity table read as the balance sheet (Lucent 2001–02);
- headings split over two lines (Lucent, XO);
- columns printed oldest-first (Winstar 1996).

## Findings (as reported; direction in words)

- **Capex rose about sixfold from 1996 to 2000, then fell by three-quarters by 2002.**
  - Across the panel, capex rose from $11B in 1996 to $68B in 2000, then fell to $17B in 2002.
  - Like for like, the 7 companies filing in both 1996 and 2000 raised capex from $11.2B to $40.4B, an increase of 3.6×.
- **Fibre and CLEC builders spent more than their whole revenue on capex.**
  - Their combined capex rose to 199% of revenue in 2000, up from 36% in 1997.
  - Their combined operating cash flow was negative every year (cash out of operations), so all of the capex was funded from outside.
  - Their combined debt rose from $0.35B (1996) to $34B (2000).
  - Individual peaks: Teligent 97× revenue (1998), Metromedia Fiber 912% (2000), Level 3 667% (1999).
- **Carrier capex rose above operating cash flow.**
  - WorldCom, Qwest, AT&T and Sprint combined: capex rose from 63% of operating cash flow in 1995 to 141% in 2000, then fell to 65% in 2002.
  - Their debt rose from $18B (1996) to $125B (2001).
  - For comparison, P12 found hyperscaler capex at 97% of operating cash flow in the 12 months to September 2026.
- **Restatements raise the carrier ratios.** WorldCom's as-reported capex was 99% of operating cash flow in 2001. On the restated figures it was 227%: restated capex is lower ($6.5B vs $7.9B), but restated operating cash flow is far lower ($2.8B vs $8.0B). Qwest 2001 rises from 212% to 278%. The as-reported series is what investors saw at the time; the restated series is closer to the economics.
- **Vendors kept capex low relative to sales.** Lucent, Nortel and Cisco spent 3–14% of revenue on capex. Their exposure to the boom was through customers' spending and vendor financing (cf. P11), not through their own capex.

## Caveats

- These are first-reported figures. Later 10-Ks restate many of them; `telecom_discrepancies.csv` gives both values and the reason.
- 1995 covers only WorldCom, AT&T and Sprint, and AT&T 1995 still includes Lucent and NCR.
- Operating income includes impairment charges. WorldCom's restated 2000 operating loss of $49B is mostly impairments, so EBITDA and net debt/EBITDA for 2000–2002 failure years should be read with that in mind (P14).
- Survivorship: the panel deliberately includes failures (WorldCom, Global Crossing, Winstar, Teligent, PSINet, Metromedia Fiber, McLeodUSA, XO, Exodus, Genuity, Williams). 360networks was dropped because it filed no 10-K.
- Source locations are the quoted statement line plus the filing accession. Plain-text filings of the period have no stable page numbers, so the quote is the locator; `test_quotes_in_filing_text` checks that each quote appears in the cached filing.

## Addendum (P14): impairments

P14 added an eighth metric, `impairments`: the impairment and write-down add-back lines of the consolidated cash-flow statement, quoted and checked like the others. With it the panel holds 793 of 800 as-reported values and 30 restated values. The second pass now finds 415 matches and 183 differences; 9 of those differences are impairment lines that the later 10-K presents differently. See docs/p14_ratios.md.
