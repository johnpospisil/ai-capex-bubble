# P23 — Reviewer round: errors fixed and method changes

_14 December 2026._ No human reviewer was available, so the reviewer packet (`report/review.qmd`) was reviewed by two independent AI reviewers, briefed as a credit analyst and an academic economist. Label this as an **AI-assisted review**, never as a review by a finance professional. Their answers: `docs/p23_feedback_ai_credit.csv`, `docs/p23_feedback_ai_econ.csv`, merged in `docs/p23_feedback.csv` (with the action taken for each item).

Every change below is computed beside the earlier figure by `src/acb/models/p23_review.py` → `data/processed/p23_method_changes.csv` (`make models`). Figures are for the five hyperscalers, 12 months to September 2026.

## 1. Errors fixed

| Error | Fix | Effect |
|---|---|---|
| Microsoft's lease liabilities for 2026 Q2–Q3 were taken from a tag holding only the current portion | `standardise_tags.fix_lease_totals`: when a lease total is below 90% of the lease-note identity (undiscounted payments − imputed interest), use the identity. 420 of 424 company-quarters already match it within ±2%; only the 4 Microsoft rows change | Finance-lease liability Q3 $5.0B → $71.0B (increase); operating $5.8B → $27.5B (increase) |
| The macro sentence compared computers alone (2026) with communication equipment alone (2000) | Compare the two together in both years | 2.22% of GDP (2026Q3) vs 2.24% (2000Q4): about level, slightly lower today |
| The $130B "most favourable" case was shown as the grid's lower end; it lay outside the grid | Text states the grid range and the extra case separately | — |
| The depreciation model-check median (1.11×) did not say it left out the calibration row | Text states both (1.11× without, 1.095× with, before the method changes; 1.11× both ways after) | — |
| CoreWeave's $11.2B of unpaid PP&E additions was called vendor-financed | The filing's line includes OEM-financed additions *and* ordinary unpaid invoices and does not split them; text says so | — |

## 2. Method changes (author's choices, 14 December 2026)

### 2.1 Headline capex counts finance-lease assets when taken on

- **Before (P14–P22):** cash capex + finance-lease principal repaid.
- **After:** cash capex + `fin_lease_rou_added` (`RightOfUseAssetObtainedInExchangeForFinanceLeaseLiability`; before 2019 `CapitalLeaseObligationsIncurred`).
- **Why:** the telecom builders' capex counted fibre when it was built. Principal repayments trail the asset by years, so they understate a fast-growing lease book. Finance-lease assets taken on were $34.8B against $12.4B of principal repaid.
- **Effect:** capex ÷ OCF 97.2% → **100.3%** (increase). Capex in 2015 rises from $26B to $31B (Amazon's $4.7B of capital leases).
- Quarters with no tagged value share the annual figure's remainder; quarters after the last annual figure take a quarter of it (`standardise_tags.fill_flows`, marked `derived`).

### 2.2 Capex ÷ EBITDA as a second headline

- Not affected by stock pay or deferred-tax add-backs in cash flow.
- Hyperscalers **102%**; telecom carriers 90% (1999, same stage), 109% (2000), 126% in 1998 (WorldCom/MCI and Qwest/LCI merger charges cut EBITDA). AI-era EBITDA is after stock pay; telecom's was not.
- Capex ÷ D&A: hyperscalers 392%, carriers' peak 208%. Longer server lives lower D&A, which raises the AI ratio.

### 2.3 Cash-flow quality sensitivities

- OCF less stock pay ($94.6B): capex ÷ OCF **115%** (increase from 100%).
- OCF less stock pay and the deferred-tax add-back ($90.3B, after the 2025 tax law's bonus depreciation and R&D expensing): **135%**, a stress case, AI side only (telecom deferred taxes were not extracted).
- Latest quarter alone: 2026Q3 121%, 2026Q2 102%. There is no quarterly telecom panel to compare.

### 2.4 Required revenue: asset split, tax and a 50% margin

| Step | Required, US$B a year |
|---|---|
| Before (principal capex, all over 5 years, 35% margin, no tax) | 439 |
| Finance-lease assets taken on instead of principal | 481 |
| + half of capex over 20 years (buildings, power) | 342 |
| + 21% tax on the return | 370 |
| + 50% margin (adopted central) | **259** |

- Formula: charge = (CRF(*r*, *L*) − tax ÷ *L*) ÷ (1 − tax), on the server half over *L* and the other half over 20 years; required revenue = charges ÷ margin. `required_revenue.required_mixed`; the calculator (`report/js/calculator.js`) uses the same formula and matches within 0.01%.
- Sensitivities: margin 45% $288B, 55% $236B; buildings charged a year after the spend $207B; servers 60% of capex $279B; 3-year server life $344B.
- Grid (108 scenarios, margins 35/50/65%): **$110B–$703B**, median $276B; 89 of 108 at or below the revenue added since 2022 ($416B).
- Servers were 43% of the rise in gross PP&E since 2023. That is a lower bound (retired servers leave the total), so the true share could be above the assumed 50%; at 60% the central case rises to $279B.
- Margin-free check: the pre-tax capital charge is $130B a year, against $417B of EBITDA added since 2022 ($296B → $712B).
- Layers: neoclouds $26B, leases not yet started $148B; with both, $433B.

### 2.5 Lease-adjusted leverage

| Measure | Net debt ÷ EBITDA |
|---|---|
| Net debt as before | −0.02× |
| + lease liabilities on the balance sheet ($310B) | 0.42× |
| + present value of leases not yet started ($1,304B × 0.65) | **1.60×** |
| Telecom carriers, 1999 / 2000 | 2.00× / 3.28× |
| Oracle alone (with leases) | 2.6× (3.9×) |

The 0.65 factor discounts Amazon's disclosed payment schedule at 5.5%; other companies don't give a schedule.

### 2.6 Data-dated boom start

- Rule: year 0 = start of the latest run of three or more straight years of capex growth above 30%.
- Hyperscalers 2024 (an earlier run began in 2016, the first cloud build-out); telecom carriers 1997. Gap 27, the same as the event-dated pairing (2023/1996), so the headline alignment is kept.

## 3. The pre-set test

- Thresholds were fixed in P15, when the comparison was first built, not before any data was seen. The earlier text "before the data was in" overstated this, and is corrected.
- The thresholds were **not** changed. Under the adopted definition:
  - capex ÷ OCF: 100% = 71% of the 141% peak → holds;
  - capex ÷ revenue: 38% = 134% of the 28% peak → fails;
  - financing internal: OCF covers 99.7% of capex ($724B vs $726B) → fails narrowly. Net debt rose $96B (13% of capex); gross debt rose $309B; bonds issued $285B (39% of capex).
- Verdict: the "boom like telecom" reading is **not ruled out**; two conditions now fail, against one before.

## 4. Wording changes

- "needs" → "would need" for the revenue requirement.
- "a shift from cash-flow funding to debt" → more borrowing, while net debt rose by only 13% of capex.
- Neocloud cash flow: positive, but much of it is customer prepayments.
- "a pace never seen in corporate history" and "looks more like 2000" softened.

## 5. Not done (reviewer suggestions for later)

Valuation measures (market values, Tobin's q, implied growth, equity issuance); realised returns on capital deployed; interest coverage and debt maturities (Oracle, CoreWeave); OpenAI's share of suppliers' backlog as a counterparty risk; market signals (credit spreads); demand evidence (GPU rental prices, utilisation).
