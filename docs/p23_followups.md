# P23 follow-ups: neocloud EBITDA and incurred capex, returns on capital, interest coverage, Alphabet caveat

_14 December 2026._ Four of the AI-assisted reviewers' suggestions (see [p23_method_changes.md](p23_method_changes.md)), chosen by the author because they use data already in the project. Code: `src/acb/models/followups.py` (`make models`) → `data/processed/followup_*.csv`; chart `report/figures/p23_returns_and_coverage.png`. QA claims (`make qa`, prompt "P23+") recompute four of the figures from the quarterly panel.

New panel concept: `interest_expense` (`InterestExpenseNonoperating | InterestExpense | InterestExpenseDebt`), expensed interest only.

## 1. Neoclouds on EBITDA and incurred capex

| Measure | Neoclouds (12 months to Sep 2026) | Fibre & CLEC builders |
|---|---|---|
| EBITDA ÷ revenue | 47% | −27% (1999), −53% (2000) |
| Capex ÷ EBITDA | 8.1× | not defined: EBITDA negative every year 1996–2002 |
| (OCF − EBITDA) ÷ revenue | 54% (customer prepayments) | 48% (2000; partly upfront IRU sales) |

- **Incurred capex.** `CapitalExpendituresIncurredButNotYetPaid` is used by some filers for a year-end balance and by others for the year's non-cash additions; CoreWeave's label does not say which. Both readings give about the same answer:
  - CoreWeave 2025: $20.9B (balance reading) to $21.8B (flow reading), against $10.3B cash capex; increase of about 2×.
  - Nebius 2025: $5.3B against $4.1B cash.
  - Neocloud capex ÷ revenue 2025: 2.6× cash basis → 4.6× / 4.8× incurred. The fibre builders' 2.0× peak is cash-basis (their unpaid equipment was not extracted), so this is not like-for-like; it shows how far the cash measure understates the neocloud build.
- **Reading:** on EBITDA the neoclouds look *better* than the fibre builders (positive margins); on incurred capex they look *worse*. Both groups' cash flow ran well above EBITDA on upfront customer money.

## 2. Returns on capital deployed

EBITDA added since the year before the boom ÷ capex spent since (capex incl. finance-lease assets taken on):

| Group | Window | EBITDA added | Capex | Return | Counting only capex a year or more old |
|---|---|---|---|---|---|
| Hyperscalers | 2022 → 12 months to Sep 2026 | $417B | $1,454B | **29%** | 57% |
| Telecom carriers (AT&T, Sprint, WorldCom) | 1996 → 1999 (same stage) | $20.0B | $59.3B | 34% | 66% |
| Telecom carriers | 1996 → 2000 (peak) | $18.4B | $93.4B | 20% | 31% |

- On operating income instead: hyperscalers 22% (43% lagged); carriers 16% to 1999 and 4% to 2000. Hyperscaler operating income is raised by $35.8B by longer server lives (P16).
- EBITDA added ÷ rise in net PP&E (2022Q4 → 2026Q3): 37%.
- **Caveats:** credits all profit growth to the capex, including non-AI growth such as Meta's ads (generous to the hyperscalers); telecom profit includes companies bought (WorldCom–MCI 1998, AT&T–TCI 1999, AT&T–MediaOne 2000), so the telecom figures are upper bounds. Qwest is left out because its 10-Ks start in 1997.

## 3. Interest coverage and debt maturities

EBITDA ÷ expensed interest (interest capitalised into construction is excluded, so coverage is higher than on interest incurred):

| Company | 2022 | 12 months to Sep 2026 |
|---|---|---|
| Microsoft | 49× | 64× |
| Alphabet | 247× | 60× (decrease) |
| Amazon | 23× | 41× |
| Meta | none expensed | 40× |
| Oracle (to Aug) | 6.2× | 6.6× |
| Hyperscalers (2022 without Meta) | 33× | 39× |
| CoreWeave | — | 2.5× (operating income −$0.08B vs interest $2.1B) |
| Nebius | EBITDA negative | EBITDA negative |

- Twelve-month interest is built from each filing's own figures (last fiscal year + year to date − same period a year earlier), because Meta tags no stand-alone first quarter. The quarterly-panel sums match for Oracle and CoreWeave (QA).
- **Maturities** (latest 10-K schedule; Nebius tags none):
  - Oracle (May 2026): $22.9B due within three years vs $31.9B cash and securities and $32.0B a year of operating cash flow; $130.1B scheduled in all.
  - CoreWeave (Dec 2025): $13.4B due within three years vs $3.2B cash and $3.1B a year of operating cash flow (4.2×). Its debt has since risen from $21B to $47B, so the schedule understates what is now due.
  - Microsoft, Alphabet, Amazon, Meta: debt due within three years is 4–15% of cash and securities.
- No telecom comparison: interest expense was not extracted from the 1990s 10-Ks.

## 4. Alphabet caveat

Alphabet's $924.4B of "material purchase commitments" (10-Q, Sep 2026) include $802.1B of multi-year commitments "for technical infrastructure and inventory, energy take-or-pay contracts, and content licenses" and a remainder that "primarily consists of open purchase orders". Its supply agreements are stated "at the maximum contractual limits of the current contracts". The report now says its 6.6× commitments ÷ a year of capex is an upper bound for AI.
