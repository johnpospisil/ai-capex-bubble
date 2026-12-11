# P09 — Useful-life changes (2026-12-06)

Code: [src/acb/build/useful_life.py](../src/acb/build/useful_life.py) · Output: [data/reference/useful_life_changes.csv](../data/reference/useful_life_changes.csv) (16 changes, 33 cited effect rows)

## Method
1. Candidate sentences came from the P08 `useful_life` passages of all 576 filings. They were screened for verbs such as "extend", "increase", "change" or "shorten" near "useful life".
2. Every change and every number was entered by hand with the filing's own wording. Each row stores a verbatim quote, and `build()` checks that quote against the cached text of the cited filing. The tests also check that the entered value appears in the quote.
3. A row is **expected** when it is the forecast given before the year began (Amazon only gives these), and **actual** when the filing reports the effect afterwards.
4. **Sign convention: every value is the effect on income.** **+** means the change *raised* income because depreciation fell. **−** means it *lowered* income because depreciation rose. A $3.9B cut in depreciation is therefore recorded as **+$3,900M**. The CSV spells this out in `income_effect` ("raises income" / "lowers income") and `value_label` ("+$3,900M"). Only Amazon's 2025 rows are negative.

## The changes

| Effective | Company | Server life | First-year effect on income (actual, unless marked expected) | Share of that year's operating income |
|---|---|---|---|---|
| Jan 2020 | Amazon | 3 → 4 y | **+$2.3B** (expected) | — |
| Jul 2020 | Microsoft | 3 → 4 y (network 2 → 4) | **+$2.7B** operating income | +3.9% |
| Jan 2021 | Alphabet | 3 → 4 y (network 3 → 5) | **+$2.6B** (depreciation $2.6B lower) | +3.3% |
| 2021 | Meta | 3 → 4 y (selected cohorts) | **+$0.62B** (depreciation lower) | +1.3% |
| Jan 2022 | Amazon | 4 → 5 y (network 5 → 6) | **+$3.1B** (expected) | — |
| Apr / Oct 2022 | Meta | 4 → 4.5 → 5 y | **+$0.86B** (depreciation lower) | +3.0% |
| Jun 2022 | Oracle | 4 → 5 y | **+$0.43B** (operating expense lower) | +3.3% |
| Jul 2022 | Microsoft | 4 → 6 y | **+$3.7B** operating income | +4.2% |
| Jan 2023 | Alphabet | 4 → 6 y (network 5 → 6) | **+$3.9B** (depreciation lower) | +4.6% |
| Jan 2023 | CoreWeave | 5 → 6 y | **+$20M** (expenses lower) | operating loss shrank from about −$34M to −$14M |
| Jan 2023 | Nvidia | 3 → 4–5 y | **+$135M** operating income | +0.4% |
| Jan 2024 | Amazon | 5 → 6 y | **+$3.1B** (expected) | — |
| Jun 2024 | Oracle | 5 → 6 y | **+$0.73B** (operating expense lower) | +4.1% |
| Jan 2025 | Meta | 5 → 5.5 y | **+$2.92B** (depreciation lower) | +3.5% |
| Jan 2025 | **Amazon** | **6 → 5 y (subset), shortened** | **−$0.7B** (expected), plus accelerated depreciation of **−$0.92B** (Q4 2024) and **−$0.6B** (2025, expected) | — |
| Jan 2026 | Nebius | 4 → 5 y | **+$129M** (depreciation lower, 9M 2026) | — |

Findings:
- **Every hyperscaler lengthened server lives at least twice between 2020 and 2025.** Each change **raised** that year's operating income by roughly +3–5% in its first year.
- **Amazon is the only company to reverse.** From January 2025 it shortened the life of a subset of servers back to five years, citing "an increased pace of technology development, particularly in the area of artificial intelligence and machine learning".
- **None of the panel companies has changed lives since then,** apart from Nebius extending its lives in 2026.
- AAPL, AMD, AVGO, SMCI, EQIX and DLR made no server-life changes since 2015 and so have no rows. Equinix revised some asset lives in Q4 2014, which is outside the window and not about servers.
- Microsoft's current 10-K gives a range ("two to six years") rather than a single life.

## Caveats
- **First-year effects understate the cumulative effect.** Each change lowers depreciation on the whole stock of affected assets until they are fully written off. P16 estimates the running total.
- **Effects are measured differently across companies:** operating income, depreciation, operating expense or net income, as each disclosed it. They are comparable in size but not identical.
- **Amazon only gives expected effects,** based on assets held at the prior year-end. Actual effects are larger when capex grows.
- **Alphabet's 2021 EPS figure ($2.98) is before its 2022 20-for-1 split.**
- **Nvidia's new life is a range (4–5 years);** the table uses the midpoint, 4.5.
- **Nebius figures are in $ millions,** from its 6-K interim statements.
