# P16 — Depreciation sensitivity (2026-12-11)

> **Revised 2026-12-14 (P23 review).** With finance-lease assets taken on in capex, longer server lives raised hyperscaler operating income by $35.8B (7%) in the 12 months to Sep 2026 (was $32.6B), up from $4.3B in 2020; a 3-year life would lower it by $37.6B (7%), Oracle's by 21%, and CoreWeave's loss would deepen to about $3.0B. Model check: median 1.11× with or without the calibration row (range 0.49×–3.26×). See [p23_method_changes.md](p23_method_changes.md). The figures below are as first built.

Code:
- [src/acb/build/server_assets.py](../src/acb/build/server_assets.py) (asset base)
- [src/acb/models/depreciation_sensitivity.py](../src/acb/models/depreciation_sensitivity.py) (model)

Outputs:
- [data/reference/server_assets.csv](../data/reference/server_assets.csv)
- `data/processed/depreciation_sensitivity.csv` (calendar years and 2026 TTM)
- `depreciation_sensitivity_quarterly.csv`
- `useful_life_model_check.csv`

Scenario chosen by the user (option A): **3 years for all servers and network equipment, as an upper bound.**

## Method

### 1. Asset base (`server_assets.csv`, 75 company year-ends)
From each company's property-and-equipment note, the gross cost of the class that holds servers and network gear, and total gross PP&E.

**Sources:**
- XBRL instance members where tagged.
- Otherwise the 10-K table row, stored as a quote with the filing URL:
  - Microsoft and Oracle throughout;
  - Amazon 2020–23;
  - Alphabet 2024–25;
  - Meta's totals after 2020.
- Text-read totals are tested against the XBRL totals.

**Class definitions by company:**

| Company | Class used | Adjustment |
|---|---|---|
| Microsoft | "Computer equipment and software", renamed "Servers, network equipment, and software" in FY2026 | Includes software |
| Oracle | "Computer, network, machinery and equipment" | None. The 10-K footnote says it is "primarily servers and networking equipment" |
| Amazon | "Servers and networking equipment" from 2024 | Before 2024 only "Equipment" is shown; it is scaled by 51.7%, the servers' share of Equipment in 2024 |
| Alphabet | "Information technology assets" to 2023; "technical infrastructure" from 2024 | 2024 on: × 60%, the 10-K's own footnote ("approximately 60% … servers and network equipment") |
| Meta | Servers and network assets | None |
| Nvidia | Computer equipment, later "equipment, compute hardware, and software" | None. The class includes test equipment |
| CoreWeave, Nebius | "Technology equipment" | None |

**Server share of gross PP&E at the latest year-end:**
- Microsoft 50%
- Oracle 49%
- Meta 42%
- Alphabet 35%
- Amazon 32%
- Nvidia 74%
- CoreWeave 62%
- Nebius 50%

### 2. Vintage model, quarterly
- **Server additions:** each quarter's capex including finance-lease principal (the panel's headline capex) × the server share, interpolated between year-ends.
- **When depreciation starts:** each quarter's additions start depreciating, straight-line, the quarter after purchase.
- **Life changes:** applied prospectively, as the accounting standard requires. The remaining book value is spread over the remaining new life. If a shortening means the new life has already run out, the book value is written off at once.
- **Timing of fiscal-year changes:** changes effective at a fiscal-year start are placed in the calendar quarter that holds the company's first fiscal quarter.
- **Years reported only annually:** CoreWeave 2023 and Nebius 2022–24 are spread evenly over the year's quarters.

### 3. Life paths
- **Actual:** the P09 lives. Meta 2022 runs in two steps: 4.5 years from Q2, then 5 years from Q4.
- **Old:** the life before the first change. 3 years for Microsoft, Alphabet, Amazon, Meta and Nvidia; 4 for Oracle and Nebius; 5 for CoreWeave.
- **3-year:** all servers and network gear at 3 years.

### 4. Amazon's 2025 shortening (6 → 5 years)
This applied to "a subset" of servers. The subset is sized at **11.9%** of Amazon's servers, so that the model reproduces Amazon's own expected 2025 figure: operating income **$0.7B lower**, computed on assets held at the end of 2024. Amazon's separate early retirement of some servers is not modelled.

## Check against the companies' own figures (`p16_model_check`)
The model's first-year effect of each change was compared with the figure the company disclosed.

**Close (10 of 15 non-calibrated changes within 0.75–1.35×):**

| Change | Model ÷ disclosed |
|---|---|
| Amazon 2020 (expected) | 0.81× |
| Microsoft FY2021 | 0.88× |
| Alphabet 2021 | 1.11× |
| Amazon 2022 (expected) | 1.04× |
| Oracle FY2023 | 1.11× |
| Microsoft FY2023 | 1.08× |
| CoreWeave 2023 | 1.31× |
| Alphabet 2023 | 1.08× |
| Amazon 2024 (expected) | 1.28× |
| Oracle FY2025 | 1.03× |

**Outliers:**

| Change | Model ÷ disclosed | Reason |
|---|---|---|
| Meta 2021 | 3.33× | Meta moved only "selected cohorts"; the model moves all servers |
| Meta 2022 | 1.73× | Meta moved "the majority" of servers; the model moves all |
| Meta 2025 | 0.50× | The model understates Meta's base. Possible reasons: servers held as components at suppliers, and the timing of when servers go into service |
| Nvidia FY2024 | 2.44× | The class includes equipment on other lives |
| Nebius 9M 2026 | 1.54× | — |

**Median: 1.11×** across the 15 changes not used for calibration (range 0.50×–3.33×); 1.095× across all 16 including the calibrated Amazon 2025 row.

## Findings (twelve months to Sep 2026; Nvidia to Jul 2026)

| Company | Income raised by longer lives vs pre-2020 lives | % of operating income | Income lowered under a 3-year life | % |
|---|---|---|---|---|
| Microsoft | $9.7B | 6% | $9.7B | 6% |
| Alphabet | $7.7B | 5% | $7.7B | 5% |
| Amazon | $6.4B | 6% | $6.4B | 6% |
| Meta | $6.0B | 8% | $6.0B | 8% |
| Oracle | $2.8B | 12% | $4.4B | 19% |
| **Hyperscalers** | **$32.6B** | **6%** | **$34.2B** | **6%** |
| Nvidia | $0.5B | 0.3% | $0.5B | 0.3% |
| CoreWeave | $0.6B | operating loss | $2.8B | operating loss deepens from −$0.08B to −$2.9B |
| Nebius | $0.2B | operating loss | $0.5B | operating loss deepens from −$0.5B to −$1.0B |

- **The boost has grown every year.** Longer lives raised hyperscaler operating income by:
  - $3.6B (2.1%) in 2020;
  - $12.7B (5.9%) in 2022;
  - $22.3B (4.9%) in 2025;
  - $32.6B (6.2%) in the latest twelve months.

  In dollars it is rising with capex, while operating income has grown about as fast, so the share is steady at 5–6%.
- **Going back to a 3-year life is the same scenario as reverting to the pre-2020 lives** for Microsoft, Alphabet, Amazon, Meta and Nvidia, because their life before the first change was 3 years. For these companies the "3-year GPU life" upper bound would lower operating income by about 5–8%.
- **Oracle and the neoclouds are the most sensitive:**
  - At Oracle, a 3-year life would lower operating income by 19%, against 12% for reverting to its old 4-year life.
  - At CoreWeave it would deepen a near-break-even operating result (−$0.08B) to a loss of about $2.9B. This is the case most like the telecom builders, whose income depended on long asset lives.
- **The effect lags capex.** Most hyperscaler servers were bought in the last two years and are early in their lives. If capex stays at today's level, the dollar gap between 3-year and 6-year depreciation keeps widening for several years.

## Caveats
- **Upper bound:**
  - Only part of the server and network class is GPU servers. Networking gear, CPUs and storage plausibly last longer.
  - Microsoft's class includes software, and Nvidia's includes test equipment.
- **The server share is a share of the gross stock, not of each quarter's capex.**
  - Servers retire sooner than buildings, so the stock share probably understates servers' share of recent capex. That would make the model too low, as for Meta 2025.
  - On the other side, it counts capex on construction in progress as if already in service.
- **Asset base:** capex including finance-lease principal is the project's headline measure. Finance-lease assets that are acquired but not yet paid for enter only as principal is repaid.
- **Effects are pre-tax** and compared with reported operating income. They are not an estimate of "true" earnings. They show how much reported income depends on the life assumption.
