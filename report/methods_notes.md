---
title: "Analysis QA"
date: 2026-12-14
---

This is the validation review of every finding in the report. It started as the P18 review (12 December 2026) and was updated on 14 December 2026 after the reviewer round (P23). The checks are re-run by [`src/acb/models/qa.py`](https://github.com/johnpospisil/ai-capex-bubble/blob/main/src/acb/models/qa.py) (`make qa`); each writes a `data/processed/qa_*.csv` table. The build stops if any headline number no longer recomputes.

## Changes after the reviewer round (P23)

The [reviewer packet](review.qmd) was read by two independent AI reviewers, briefed as a credit analyst and as an academic economist. This was an **AI-assisted review, not a review by a finance professional**. It led to four error fixes and six method changes. Each change is computed beside the earlier figure in [`p23_method_changes.csv`](https://github.com/johnpospisil/ai-capex-bubble/blob/main/data/processed/p23_method_changes.csv), and the reasons are in [`docs/p23_method_changes.md`](https://github.com/johnpospisil/ai-capex-bubble/blob/main/docs/p23_method_changes.md).

| Change | Before | After |
|---|---|---|
| Headline capex: finance-lease **assets taken on** instead of lease principal repaid | capex ÷ OCF 97% | **100%** |
| Capex ÷ EBITDA added as a second headline | — | **102%** (carriers 90% in 1999, 109% in 2000) |
| Microsoft lease liabilities, 2026 Q2–Q3: lease-note totals instead of a tag holding only the current portion | $10.8B (Q3) | $98.5B (Q3) |
| Required revenue: 50% margin; half of capex over 20 years; 21% tax | $439B | **$259B** |
| Macro comparison made like-for-like (computers + communication equipment in both years) | 1.55% vs 1.24% of GDP | 2.22% vs 2.24% |
| Lease-adjusted net debt ÷ EBITDA added | −0.02× | 0.42× with lease liabilities; 1.6× also counting leases not yet started |

**Follow-up checks** (also suggested by the reviewers; [`docs/p23_followups.md`](https://github.com/johnpospisil/ai-capex-bubble/blob/main/docs/p23_followups.md)):

- **Neoclouds:** EBITDA is positive (47% of revenue), unlike the fibre builders (−53% in 2000), and capex is 8.1× EBITDA. Counted when incurred rather than paid, their 2025 capex is 4.6–4.8× revenue, against 2.6× in cash.
- **Returns on capital:** hyperscaler EBITDA added since 2022 is 29% of the capex spent since 2023 (57% counting only capex a year or more old). The carriers were at 34% at the same stage (an upper bound, because it includes profit bought through mergers) and 20% by 2000.
- **Interest coverage:** hyperscalers 39× (37× in 2022), Oracle 6.6×, CoreWeave 2.5×. Expensed interest only.
- **Maturities:** CoreWeave had $13.4B due within three years at the end of 2025, 4.2× its cash. Oracle had $22.9B, against $31.9B of cash.
- **Alphabet:** its 6.6× commitments ratio includes energy, content and open purchase orders, so it is an upper bound for AI.

## Overall assessment: share with the caveats below

- **The ratio findings are sound, but the headline gap to telecom is narrower than first reported.**
  - On reported cash flow, the hyperscalers (100%) are below the carriers at the same stage (126%) and at their peak (141%).
  - On cash flow less stock pay and the deferred-tax add-back (135%), they reach the carriers' range. Telecom-era cash flow had neither add-back, so this stress case is a fair like-for-like reading.
  - On EBITDA, the hyperscalers (102%) are above the carriers at the same stage (90%) and a little below their 2000 level (109%).
- **The revenue-requirement finding (P17) is a scenario result, not a measurement.** It must always be shown with its assumptions and its range.
- **All 31 headline claims recompute**, by an independent route, to the figure stated.

## Methodology review

| Area | Assessment |
|---|---|
| **Question framing** | The project asks whether the AI build-out *looks like* the telecom boom on the measures that went wrong then. It does not forecast a crash, and the notes keep to ratios, scenarios and historical comparisons. |
| **Data selection** | **AI side:** SEC XBRL, plus each filing's own instance where companyfacts lagged. **Telecom side:** hand-read 10-Ks. Every hand-entered number has a quote, which is checked against the cached filing in P09–P13 and P17. |
| **Population** | AI panel: 14 companies chosen by role, plus Apple as a control. Telecom panel: 18 companies chosen *with hindsight* (see survivorship below). |
| **Metric definitions** | Headline capex = cash capex + finance-lease assets taken on (`capex_incl_leases`). Lease principal repaid and cash-only capex are shown as sensitivities. Operating cash flow is as reported, with stock pay and deferred tax taken out as sensitivities. |
| **Comparison** | Eras are compared on ratios only, never on dollar sizes, so inflation and scale don't distort them. Dollar figures are nominal. The hero chart aligns years from boom start (2023 for AI, 1996 for telecom). A rule based on the data (the latest run of 3+ years of capex growth above 30%) gives 2024 and 1997, the same 27-year gap. |
| **Pre-set test** | Thresholds fixed in P15, when the comparison was first built, and not changed since. Under the adopted capex definition two of the three conditions fail, so the "boom like telecom" reading is not ruled out. |

## Issues found

1. **High: the revenue requirement depends on undisclosed assumptions.**
   - No company reports what share of its capex is for AI, or the margin it earns on AI.
   - Across the 108 scenarios (life 3–6 years, spread 2/4/6 points, margin 35/50/65%, AI share 50/75/100%) the requirement runs from **$110B to $703B a year**, median $276B.
   - How many scenarios need no more than the yardsticks, by margin (`qa_margin_extension.csv`):

     | Margin | At or below revenue added since 2022 ($416B) | At or below cloud revenue ($506B) |
     |---|---|---|
     | 35% | 21 of 36 | 28 of 36 |
     | 45% | 30 of 36 | 34 of 36 |
     | 50% | 32 of 36 | 36 of 36 |
     | 55% | 34 of 36 | 36 of 36 |
     | 65% | 36 of 36 | 36 of 36 |

   - **A margin-free check:** the pre-tax capital charge in the central case is about $130B a year, against $417B of EBITDA the hyperscalers have added since 2022.
   - **Required handling:** always show the range and name the assumptions, as Chart 5 does. The calculator lets readers set them.
2. **High: the telecom panel was chosen with hindsight (survivorship).**
   - **Fibre/CLEC group:** firms drop out as they fail. Membership falls from 10 companies (1999) to 9 (2000), 6 (2001) and 4 (2002). Winstar never filed a 10-K for 2000.
   - So the group's 2001–02 ratios cover survivors only. They must not be read as a trend.
   - **Carriers (the hero comparison group):** the same four companies are present every year from 1997. Qwest is missing in 1995–96.
   - **At the same stage (1999):** the three carriers present throughout (AT&T, Sprint, WorldCom) were at 118%; AT&T and Sprint alone at 150%.
   - **At the 2000 peak:** the constant three were at 135%, and AT&T and Sprint alone at **129%**, against 141% for all four.
   - Picking famous failures could overstate telecom-era extremes. These tests show the carrier comparison does not depend on that choice. (`qa_survivorship.csv`)
3. **High: today's operating cash flow includes add-backs that telecom-era cash flow did not.**
   - Hyperscalers added back **$94.6B** of stock compensation in the 12 months to Sep 2026. Telecom-era options were not expensed, so there was no equivalent add-back then.
   - After the 2025 tax law (bonus depreciation, R&D expensing), they also added back **$90.3B** of deferred tax.
   - Capex ÷ OCF rises from **100%** to **115%** without stock pay, and to **135%** without both. The second figure is inside the carriers' range (118–162%).
   - Capex ÷ EBITDA (102%) uses neither add-back, which is why it is now shown beside the headline. It is not perfectly like-for-like: AI-era EBITDA is after stock pay expense, while telecom-era options were not expensed.
4. **Medium: the same dollars appear in more than one place.** None of these is summed in the report (`qa_double_counting.csv`):

   | Overlap | Size | Handling |
   |---|---|---|
   | Nvidia's data-centre revenue (Oct 2025–Jul 2026) vs hyperscaler + neocloud capex in the same calendar quarters | $278B vs $635B (**44%**) | Supplier revenue is never added to buyer capex. |
   | CoreWeave revenue from Microsoft (67% of 2025 revenue, quote checked in CoreWeave's 10-K) | $3.4B, a third of CoreWeave's 2025 cash capex | It is Microsoft's operating cost, not its capex, so the capex totals don't count it twice. The capacity is resold inside Microsoft Cloud, so P17 shows the neocloud layer separately. |
   | OpenAI's compute commitments vs the RPO of Microsoft, Oracle, Amazon and CoreWeave | $710B vs $2.06T (**35%**) | Shown side by side, never added. This is a concentration on one customer with a $20B run rate. |
   | P17 layers (neoclouds + leases not yet started) | 67% on top of the hyperscaler layer | The headline uses the hyperscaler layer only. Once the leases start, finance leases enter `capex_incl_leases` as assets taken on, so the quarterly refresh must drop them from the lease layer. |
   | Finance leases in capex and in lease-adjusted debt | Assets taken on are 5% of cash capex | Capex counts leased assets when taken on (a flow); lease-adjusted net debt counts the liability outstanding (a stock). They are never added together. |
5. **Medium: fiscal calendars differ.** (`qa_fiscal_alignment.csv`)
   - Each fiscal quarter is assigned to the calendar quarter that holds most of it. No company has a gap or a duplicate quarter.
   - **Oracle's** "Sep 2026" twelve months end on 31 Aug 2026.
   - **Nvidia's and Broadcom's** latest quarters map to calendar Q2 2026, so the chip-vendor group's last twelve months end one quarter earlier than the hyperscalers'.
   - **Required handling:** label these windows in the report, as Chart 3 does for Nvidia.
6. **Medium: company ratios are spread widely.** Oracle is at 173% of its cash flow and Amazon at 131%; Alphabet, Microsoft and Meta are at 79–91% (median 91%). Dropping one hyperscaler at a time moves the group ratio from 100% to:
   - 91% without Amazon;
   - 95% without Oracle;
   - 108% without Microsoft.

   The report names Oracle and Amazon beside the group total.
7. **Medium: the latest quarter runs above the twelve-month figure.** Capex was 121% of cash flow in 2026 Q3 alone, up from 102% in Q2. There is no quarterly telecom panel to set beside it, so the headline stays on twelve months.
8. **Low: restatements barely matter.** On first-reported instead of latest-filed values, the hyperscaler capex ÷ OCF ratio changes by at most **1.1 points** in any fiscal year 2015–2025 (2015). (`qa_first_vs_latest.csv`)
9. **Low: known data gaps, none in the headline window for hyperscalers or neoclouds.**
   - Broadcom quarters start in fiscal 2017, when the current company became the filer.
   - Equinix has one negative capex quarter, in 2012, outside the 2015+ window.
   - Nebius capex before 2025 is not in the panel (P17 caveat).
   - CoreWeave's quarters start in 2024.
   - Quarters without a tagged value for finance-lease assets, stock pay or deferred tax share the annual figure's remainder; quarters after the last annual figure take a quarter of it. Each filled row is marked `derived`.
   - The quarterly panel has no duplicate rows. (`qa_data_quality.csv`)
10. **Low: the AI panel is made of today's biggest spenders.**
    - Choosing the five largest hyperscalers selects strong balance sheets, which is the mirror image of the telecom hindsight problem.
    - The AI-era counterpart of the fibre/CLEC builders is the neoclouds (CoreWeave, Nebius). Their ratios are much more stretched than the hyperscalers', and the report shows them separately.

## Calculation spot-checks

Each claim was recomputed by plain sums over the processed or reference tables, not by the code that first produced it (`qa_claims.csv`). All are **verified** within rounding:

| Claim (prompt) | Stated | Recomputed |
|---|---|---|
| Hyperscaler capex incl. finance-lease assets ÷ OCF, 12 months to Sep 2026 (P23) | 100% | 100.3% |
| …with finance-lease principal instead (P14–P22 headline) | 97% | 97.2% |
| …with OCF less stock pay (P23) | 115% | 115.4% |
| Hyperscaler capex ÷ EBITDA (P23) | 102% | 101.9% |
| Carriers' capex ÷ EBITDA, 1999 / 2000 (P23) | 90% / 109% | 89.7% / 109.0% |
| Hyperscaler free cash flow after capex ÷ revenue (P14) | 0% | −0.1% |
| Hyperscaler capex ÷ revenue (P15) | 38% | 37.6% |
| Carriers' capex ÷ OCF, 2000: as reported / restated (P13/P15) | 141% / 162% | 140.7% / 162.0% |
| Carriers' capex ÷ OCF, 1999, i.e. year 3 (P15) | 126% | 126.4% |
| Carriers' capex ÷ revenue, 2000 (P15) | 28% | 28.1% |
| Leases not yet started: four hyperscalers / plus Oracle and CoreWeave (P10) | $1,016B / $1.35T | $1,015.8B / $1.351T |
| Bond issues: count, total, hyperscalers 2025, hyperscalers 2026 (P12) | 154, $990B, $108B, $286B | 154, $990.3B, $107.9B, $286.4B |
| OpenAI compute commitments, and multiple of run rate (P11) | $710B, 35× | $710.4B, 35.5× |
| Longer server lives raised hyperscaler operating income (P16) | $35.8B | $35.76B |
| Computers + communication equipment ÷ GDP, 2026 Q3 vs 2000 Q4 (P23, like-for-like) | 2.22% vs 2.24% | same |
| Required AI revenue, central case (P17/P23), recomputed by a plain loop | $259B | $259.2B |
| Cloud revenue, 12 months to Sep 2026 (P17) | $506B | $505.9B |
| Neocloud capex ÷ EBITDA (P23 follow-up) | 8.05× | 8.05× |
| Hyperscaler EBITDA added since 2022 ÷ capex since 2023 (P23 follow-up) | 29% | 28.7% |
| Oracle / CoreWeave EBITDA ÷ interest expense (P23 follow-up) | 6.65× / 2.46× | 6.65× / 2.46× |

## Robustness

The full table is in `qa_robustness.csv`; see the chart `figures/p18_robustness.png`.

**Hyperscaler capex ÷ OCF** (12 months to Sep 2026):

| Variant | Value |
|---|---|
| Headline (finance-lease assets taken on) | 100% |
| Lease principal instead (P14–P22) | 97% |
| Cash capex only | 95% |
| Leave-one-out | 91–108% |
| With neoclouds | 105% |
| OCF less stock pay | 115% |
| OCF less stock pay and deferred tax (stress) | 135% |
| Latest quarter alone (2026 Q3) | 121% |

**Telecom carriers' capex ÷ OCF:**

| Variant | 1999 (same stage) | 2000 (peak) |
|---|---|---|
| Four carriers, as reported | 126% | 141% |
| WorldCom and Qwest restated | 126% | 162% |
| Constant three (AT&T, Sprint, WorldCom) | 118% | 135% |
| AT&T and Sprint only | 150% | 129% |
| Leave-one-out | — | 135–161% |

**On reported twelve-month cash flow, every hyperscaler variant is below every telecom variant.** Two other readings are not. The latest quarter alone (121%) is above the constant-three carriers at the same stage (118%). The stress case (135%) is above the four carriers at the same stage (126%) and the survivors' 2000 peak (129%), and level with the constant three's 2000 peak (135%).

**Required AI revenue, central case** ($259B a year):

| Change (one at a time) | Required |
|---|---|
| 35% margin (P17–P22 central) | $370B |
| 65% margin | $199B |
| No asset split (all capex over the server life) | $356B |
| No tax gross-up | $239B |
| 6-year life | $237B |
| 3-year life | $344B |
| 50% AI share | $173B |
| 100% AI share | $346B |
| Baseline year 2021 | $286B |
| Baseline year 2023 | $262B |
| Simple formula, capital × (1/L + r), no split or tax | $379B |
| Most favourable combination (6 years, +2%, 65% margin, 50% AI share) | $110B |

## Visualization review

- **Chart 5 (P17):** the bars start at zero, and the bar axis covers cloud revenue.
- **Hero chart (P15):** two panels, capex ÷ OCF and capex ÷ EBITDA, both eras on one axis of years from boom start. The alignment choice and the pre-set test result are stated on the chart; the sensitivity is its own figure.
- **Ratio small multiples (P14):** rows have their own scales because the ratios differ in kind. Across the AI and telecom columns in each row, the scales are shared.
- **Robustness chart (P18):** telecom variants are shown at both the same stage (1999) and the peak (2000).

## Required caveats for readers

- The revenue requirement is a set of scenarios. None of its inputs (AI share of capex, margin on AI, asset mix) is disclosed by the companies.
- The telecom panel was chosen with hindsight. The carrier comparison holds on survivors alone; the fibre/CLEC group's 2001–02 figures cover survivors only.
- Operating cash flow adds back stock pay and, since 2025, large deferred taxes. Without them hyperscaler capex is 115–135% of cash flow, not 100%.
- Supplier revenue (Nvidia), customer commitments (OpenAI) and suppliers' backlogs (RPO) overlap. They are shown side by side, never added.
- The twelve-month windows end in Aug 2026 for Oracle, in Jul–Aug 2026 for Nvidia and Broadcom (calendar Q2), and in Sep 2026 for the others.
- AI revenue run rates are annualised figures the companies chose to disclose. AI labs' figures come from press reports.
- Nothing here predicts a crash or is investment advice.
