---
title: "Methods notes and analysis QA"
date: 2026-12-12
---

This is the P18 validation review of every finding from P05–P17, done before the report is drafted. The checks are re-run by [`src/acb/models/qa.py`](https://github.com/johnpospisil/ai-capex-bubble/blob/main/src/acb/models/qa.py) (`make qa`); each writes a `data/processed/qa_*.csv` table. The build stops if any headline number no longer recomputes.

## Overall assessment: share with the caveats below

- **The ratio findings are sound.** The finance-side findings hold under every alternative definition and company set tested:
  - capex vs operating cash flow;
  - debt-funded spending;
  - leases signed but not yet started;
  - longer server lives.
- **The revenue-requirement finding (P17) is a scenario result, not a measurement.** It must always be shown with its assumptions and its range.
- **No calculation errors were found.** All 20 headline numbers recompute, by an independent route, to the figure stated in the notes.

## Methodology review

| Area | Assessment |
|---|---|
| **Question framing** | The project asks whether the AI build-out *looks like* the telecom boom on the measures that went wrong then. It does not forecast a crash, and the notes keep to ratios, scenarios and historical comparisons. |
| **Data selection** | **AI side:** SEC XBRL, plus each filing's own instance where companyfacts lagged. **Telecom side:** hand-read 10-Ks. Every hand-entered number has a quote, which is checked against the cached filing in P09–P13 and P17. |
| **Population** | AI panel: 14 companies chosen by role, plus Apple as a control. Telecom panel: 18 companies chosen *with hindsight* (see survivorship below). |
| **Metric definitions** | Headline capex = cash capex + finance-lease principal (`capex_incl_leases`), with cash-only shown as a sensitivity. Operating cash flow is as reported. |
| **Comparison** | Eras are compared on ratios only, never on dollar sizes, so inflation and scale don't distort them. Dollar figures are nominal. The hero chart aligns years from boom start (2023 for AI, 1996 for telecom); P15 shows that moving the start-year gap from 26 to 28 years does not change the conclusion. |

## Issues found

1. **High: the revenue requirement depends on undisclosed assumptions.**
   - No company reports what share of its capex is for AI, or the margin it earns on AI.
   - Across the original 108 scenarios the requirement runs from **$186B to $1,278B a year**. Adding margins of 55% and 65% (asked for on 2026-12-12) lowers the bottom of the range to **$129B**.
   - Effect on the central case (5 years, Treasury + 4%, 75% AI share): a 55% margin lowers it from $439B to **$280B**, and a 65% margin to **$237B**.
   - How many scenarios need no more than all cloud revenue, by margin:

     | Margin | Scenarios at or below cloud revenue |
     |---|---|
     | 25% | 9 of 36 |
     | 35% | 20 of 36 |
     | 45% | 28 of 36 |
     | 55% | 33 of 36 |
     | 65% | 36 of 36 |

     (`qa_margin_extension.csv`)
   - **Required handling:** always show the range and name the assumptions, as Chart 5 does. The report should present margin as the main open question, and the calculator should let readers set it.
2. **High: the telecom panel was chosen with hindsight (survivorship).**
   - **Fibre/CLEC group:** firms drop out as they fail. Membership falls from 10 companies (1999) to 9 (2000), 6 (2001) and 4 (2002). Winstar never filed a 10-K for 2000.
   - So the group's 2001–02 ratios cover survivors only. They must not be read as a trend.
   - **Carriers (the hero comparison group):** the same four companies are present every year from 1997. Qwest is missing in 1995–96.
   - **On the panel's three survivors (AT&T, Sprint, WorldCom), constant every year:** the 2000 peak is 135%, against 141% for all four carriers.
   - **On AT&T and Sprint only (the carriers that survived intact):** the peak is still **129%**.
   - Picking famous failures could overstate telecom-era extremes. These tests show the carrier comparison does not depend on that choice. (`qa_survivorship.csv`)
3. **Medium: operating cash flow includes stock-based compensation added back.**
   - Hyperscalers added back **$94.6B** of stock compensation in the 12 months to Sep 2026.
   - Measured against OCF *less* stock compensation, capex rises from **97% to 112%**.
   - Telecom-era options were not expensed, so there was no equivalent add-back then.
   - Even at 112%, the hyperscaler ratio stays below every telecom variant (lowest: 129%). The report should still show both forms.
4. **Medium: the same dollars appear in more than one place.** None of these is summed in the report (`qa_double_counting.csv`):

   | Overlap | Size | Handling |
   |---|---|---|
   | Nvidia's data-centre revenue (Oct 2025–Jul 2026) vs hyperscaler + neocloud capex in the same calendar quarters | $278B vs $609B (**46%**) | Supplier revenue is never added to buyer capex. |
   | CoreWeave revenue from Microsoft (67% of 2025 revenue, quote checked in CoreWeave's 10-K) | $3.4B, a third of CoreWeave's 2025 capex | It is Microsoft's operating cost, not its capex, so the capex totals don't count it twice. The capacity is resold inside Microsoft Cloud, so P17 shows the neocloud layer separately. |
   | OpenAI's compute commitments vs the RPO of Microsoft, Oracle, Amazon and CoreWeave | $710B vs $2.06T (**35%**) | Shown side by side, never added. This is a concentration on one customer with a $20B run rate. |
   | P17 layers (neoclouds + leases not yet started) | 59% on top of the hyperscaler layer | The headline uses the hyperscaler layer only. Once the leases start, their principal enters `capex_incl_leases`, so the quarterly refresh must drop them from the lease layer. |
   | Finance leases in capex and in debt | Principal is 1.8% of cash capex | `lt_debt` is borrowings only, so no lease is counted twice. |
5. **Medium: fiscal calendars differ.** (`qa_fiscal_alignment.csv`)
   - Each fiscal quarter is assigned to the calendar quarter that holds most of it. No company has a gap or a duplicate quarter.
   - **Oracle's** "Sep 2026" twelve months end on 31 Aug 2026.
   - **Nvidia's and Broadcom's** latest quarters map to calendar Q2 2026, so the chip-vendor group's last twelve months end one quarter earlier than the hyperscalers'.
   - **Required handling:** label these windows in the report, as P16's Chart 3 already does for Nvidia.
6. **Medium: one company moves the group ratio by up to 10 points.** Dropping one hyperscaler at a time moves capex ÷ OCF from 97% to:
   - 88% without Amazon, the heaviest spender relative to its cash flow;
   - 107% without Microsoft.

   Every case stays below all telecom variants. The report should say the group total is weighted toward Amazon.
7. **Low: restatements barely matter.** On first-reported instead of latest-filed values, the hyperscaler capex ÷ OCF ratio changes by less than **1 point** in every fiscal year 2015–2025 (largest: 0.9 points in 2015). (`qa_first_vs_latest.csv`)
8. **Low: known data gaps, none in the headline window for hyperscalers or neoclouds.**
   - Broadcom quarters start in fiscal 2017, when the current company became the filer.
   - Equinix has one negative capex quarter, in 2012, outside the 2015+ window.
   - Nebius capex before 2025 is not in the panel (P17 caveat).
   - CoreWeave's quarters start in 2024.
   - The quarterly panel has no duplicate rows. (`qa_data_quality.csv`)
9. **Low: the AI panel is made of today's biggest spenders.**
   - Choosing the five largest hyperscalers selects strong balance sheets, which is the mirror image of the telecom hindsight problem.
   - The AI-era counterpart of the fibre/CLEC builders is the neoclouds (CoreWeave, Nebius). Their ratios are much more stretched than the hyperscalers'; they are reported separately and should be in the report.

## Calculation spot-checks

Each claim was recomputed by plain sums over the processed or reference tables, not by the code that first produced it (`qa_claims.csv`). All are **verified** within rounding:

| Claim (prompt) | Stated | Recomputed |
|---|---|---|
| Hyperscaler capex ÷ OCF, 12 months to Sep 2026 (P12/P14) | 97% | 97.2% |
| Hyperscaler free cash flow after capex ÷ revenue (P14) | 1% | 1.05% |
| Hyperscaler capex ÷ revenue (P15) | 36% | 36.5% |
| Carriers' capex ÷ OCF, 2000: as reported / restated (P13/P15) | 141% / 162% | 140.7% / 162.0% |
| Carriers' capex ÷ OCF, 1999, i.e. year 3 (P15) | 126% | 126.4% |
| Leases not yet started: four hyperscalers / plus Oracle and CoreWeave (P10) | $1,016B / $1.35T | $1,015.8B / $1.351T |
| Bond issues: count, total, hyperscalers 2025, hyperscalers 2026 (P12) | 154, $990B, $108B, $286B | 154, $990.3B, $107.9B, $286.4B |
| OpenAI compute commitments, and multiple of run rate (P11) | $710B, 35× | $710.4B, 35.5× |
| Longer server lives raised hyperscaler operating income (P16) | $32.6B | $32.58B |
| Computers ÷ GDP 2026 Q3 vs communication equipment ÷ GDP 2000 Q4 (P07) | 1.55% vs 1.24% | same |
| Required AI revenue, central case (P17), recomputed by a plain loop | $439B | $439.3B |
| Cloud revenue, 12 months to Sep 2026 (P17) | $506B | $505.9B |

## Robustness

The full table is in `qa_robustness.csv`; see the chart `figures/p18_robustness.png`.

**Hyperscaler capex ÷ OCF** (12 months to Sep 2026):

| Variant | Value |
|---|---|
| Headline | 97% |
| Cash capex only | 95% |
| Leave-one-out | 88–107% |
| With neoclouds | 102% |
| OCF less stock compensation | 112% |

**Telecom carriers in 2000**:

| Variant | Value |
|---|---|
| As reported | 141% |
| Restated | 162% |
| Leave-one-out | 135–161% |
| AT&T and Sprint only | 129% |

**Every hyperscaler variant stays below every telecom variant**, so the headline gap does not depend on any one definition or company.

**Required AI revenue, central case** ($439B a year):

| Change (one at a time) | Required |
|---|---|
| 45% margin | $342B |
| 55% margin | $280B |
| 65% margin | $237B |
| 6-year life | $381B |
| 3-year life | $661B |
| 50% AI share | $293B |
| 100% AI share | $586B |
| Baseline year 2021 | $496B |
| Baseline year 2023 | $455B |
| Simple formula, capital × (1/L + r) | $494B |
| Most favourable combination (6 years, +2%, 65% margin, 50% AI share) | $129B |

## Visualization review

- **Chart 5 (P17):** the y-axis is capped at $800B so the central case stays readable; the off-scale top of the range is labelled with its value. The bars start at zero.
- **Hero chart (P15):** both eras are on one axis, years from boom start. The alignment choice is stated on the chart, with the sensitivity as its own figure.
- **Ratio small multiples (P14):** rows have their own scales because the ratios differ in kind. Across the AI and telecom columns in each row, the scales are shared.
- **To fix in P22:** check every chart for the windows from issue 5 (Oracle to Aug, Nvidia and Broadcom to Jul/Aug), and add text alternatives.

## Suggested improvements (for P19–P23)

1. In the report, present capex ÷ OCF both as reported and less stock compensation (issue 3).
2. Put the neoclouds beside the fibre/CLEC builders: it is the closer like-for-like comparison for the fragile end (issue 9).
3. Make margin the first slider in the calculator, with presets of 35% (central) and 55–65% (mature cloud).
4. Ask the finance reviewer (P23) to judge the margin range and the AI share. These are the two assumptions the result depends on most.

## Required caveats for readers

- The revenue requirement is a set of scenarios. None of its inputs (AI share of capex, margin on AI) is disclosed by the companies.
- The telecom panel was chosen with hindsight. The carrier comparison holds on survivors alone; the fibre/CLEC group's 2001–02 figures cover survivors only.
- OCF adds back stock compensation. Without it, hyperscaler capex is 112% of cash flow, not 97%.
- Supplier revenue (Nvidia), customer commitments (OpenAI) and suppliers' backlogs (RPO) overlap. They are shown side by side, never added.
- The twelve-month windows end in Aug 2026 for Oracle, in Jul–Aug 2026 for Nvidia and Broadcom (calendar Q2), and in Sep 2026 for the others.
- AI revenue run rates are annualised figures the companies chose to disclose. AI labs' figures come from press reports.
- Nothing here predicts a crash or is investment advice.
