# P15 — Hero chart: capex as a share of operating cash flow

> **Revised 2026-12-14 (P23 review).** Under the adopted capex definition the hyperscalers are at 100% of OCF at year 3 (was 97%) and 102% of EBITDA; the chart now has a capex ÷ EBITDA panel. The pre-set test's thresholds are unchanged, but two of its three conditions now fail (capex ÷ revenue 38% vs 28%; cash flow covers 99.7% of capex). Its thresholds were set here, in P15, not "before the data was in". A data-dated rule gives starts of 2024/1997, the same 27-year gap. See [p23_method_changes.md](p23_method_changes.md). The figures below are as first built.

Code: `src/acb/models/hero.py` (`make models`); charts in `src/acb/viz/figures.py` (`hero_capex_to_ocf`, `hero_alignment_sensitivity`). Tests: `tests/test_hero.py`.

## What is compared

- **Hyperscalers:** Microsoft, Alphabet, Amazon, Meta and Oracle, 2015 to the twelve months to Q3 2026. Group totals as reported.
  - Capex includes finance-lease principal. Cash-only capex is shown as a dotted line.
  - Calendar years, with fiscal quarters mapped to calendar quarters.
- **Telecom carriers:** WorldCom, Qwest, AT&T and Sprint, 1995–2002, fiscal years, as reported. A dotted line shows WorldCom and Qwest restated (P13–P14).

## Alignment (decided 2026-12-11)

- **Year 0 is 2023 for the AI build-out,** the first full year after ChatGPT, when hyperscaler capex began its sharp rise.
- **Year 0 is 1996 for telecom,** the year of the Telecommunications Act (February 1996).
- **Sensitivity:** only the gap between the two start years matters. The headline gap is 27 years; the sensitivity chart also shows 26 and 28, which covers AI starts of 2022 or 2024 and telecom starts of 1995 or 1997.

| Gap | Same as | Carriers at the stage hyperscalers are at now (2026 TTM: 97%) |
|---|---|---|
| 26 | AI 2022 = telecom 1996, or AI 2023 = telecom 1997 | 141% (2000) |
| **27** | **AI 2023 = telecom 1996** | **126% (1999)** |
| 28 | AI 2024 = telecom 1996, or AI 2023 = telecom 1995 | 101% (1998) |

Whichever start years are used, hyperscaler capex/OCF is below the carriers' level at the same stage. The margin ranges from 4 points (gap 28) to 44 points (gap 26).

## Findings (direction in words)

- **The rise:** hyperscaler capex rose from 28% of operating cash flow in 2015 to 43% in 2023 (year 0), then to 97% in the twelve months to Q3 2026 (year 3).
- **The carriers at the same stage:** 79% at year 0 (1996), 126% at year 3 (1999). They peaked at 141% in 2000 as reported, or 162% with WorldCom and Qwest restated, then fell to 65% in 2002.
- **Cash-only capex:** excluding finance leases changes the hyperscaler line little, about 96% instead of 97% in the latest twelve months.

## The spec's test: "a finding that would be wrong if…"

The spec (§1) says the finding would be wrong *if capex/revenue and capex/operating cash flow ratios stay well below telecom-era peaks, and financing remains mostly internal cash flow.*

**Terms, fixed in `hero.py` before the comparison:**
- **"well below"** means under 75% of the telecom carriers' peak;
- **"mostly internal"** means operating cash flow covers at least all of capex, *and* net debt rose by less than half of capex over the same twelve months.

The finding is ruled out only if all three conditions hold.

| Condition | Hyperscalers (12 months to Q3 2026) | Telecom carriers' peak | Holds? |
|---|---|---|---|
| Capex ÷ operating cash flow well below the peak | 97% | 141% (2000); 162% restated | **Yes**: 69% of the peak (60% restated) |
| Capex ÷ revenue well below the peak | 36% | 28% (2000); 29% restated | **No**: above the peak (130%) |
| Financing mostly internal | Operating cash flow covers 103% of capex ($724B vs $703B); net debt rose $96B (14% of capex) | — | **Yes** |

**Result:** not all conditions hold, so the finding is not ruled out. The hyperscalers spend a larger share of their revenue on capex than the telecom carriers did at their peak. Measured against cash flow, they are still below the carriers' peak, and their capex is still covered by operating cash flow.

**Context for the financing row:** gross debt rose $309B and bonds issued were $285B (40% of capex) over the same twelve months. Most of that borrowing was matched by larger cash and securities holdings, which is why net debt rose by only $96B.

## Caveats

- **Business mix:** capex/revenue mixes businesses. Hyperscaler revenue includes advertising and software with little capital in them; carrier revenue was almost all network services. The ratio is a measure of how much of each revenue dollar goes back into capex, not of network intensity.
- **Small group:** the carrier group has four companies. Fibre builders (capex at 199% of revenue in 2000, operating cash flow negative) are in P14's small multiples, not in the hero chart.
- **Restatements:** WorldCom's as-reported operating cash flow was inflated by capitalized line costs. The restated line shows the carriers at 162% in 2000.
- **Partial year:** the hyperscalers' latest point is twelve months, not a calendar year. The 2026 calendar year will be complete with the Q4 reports.
- **No forecast:** nothing here says where the hyperscaler line goes next.
