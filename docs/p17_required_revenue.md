# P17 — Required-revenue model

> **Revised 2026-12-14 (P23 review).** The central case changed (author's choice): half of AI capex over the server life and half over 20 years, a 21% tax gross-up, and a 50% margin, on capex including finance-lease assets taken on. Central requirement $259B a year (was $439B); grid of 108 scenarios $110B–$703B (margins 35/50/65%). Neocloud layer $26B, lease layer $148B. The steps between the two are in `data/processed/p23_method_changes.csv`. See [p23_method_changes.md](p23_method_changes.md). The figures below are as first built.

How much AI revenue would the AI capital already deployed need, every year, to pay back its cost plus a normal return? This is a version of Sequoia's 2024 "AI's $600B question", built from the filings.

Code: [models/required_revenue.py](../src/acb/models/required_revenue.py) · Chart 5: [p17_required_revenue](../report/figures/p17_required_revenue.png) · Calculator inputs: [report/data/required_revenue_inputs.json](../report/data/required_revenue_inputs.json)

## Method (decisions confirmed 2026-12-12)

1. **AI capital.**
   - For each hyperscaler, the AI capex is the quarterly capex (including finance-lease principal) above that company's average 2022 quarter.
   - That amount is multiplied by an **AI share** of 50%, 75% or 100%. No company reports what share of its capex is for AI, so this is a scenario, not a fact.
   - Neoclouds (CoreWeave, Nebius) are pure AI clouds, so all their capex counts. They form a separate layer.
2. **Annual capital charge.**
   - Each quarter's AI capex is a vintage. It must earn back its cost plus a cost of capital over its useful life *L*.
   - The level annual charge is capex × r ÷ (1 − (1 + r)<sup>−L</sup>), the capital recovery factor. This is depreciation plus cost of capital, spread evenly over the life.
   - The spec's simple form, capital × (1/L + r), charges interest on the full original cost every year. It gives a higher answer: **$494B instead of $439B** in the central case. The model uses the lower, levelised figure.
3. **Required revenue** = the charges of all vintages still within their life ÷ **margin**.
   - Margin here is what is left of AI revenue after running costs (power, staff, other operating costs) but *before* depreciation and the cost of capital.
4. **Scenario grid (108 cases):**
   - useful life 3 / 4 / 5 / 6 years;
   - cost of capital = 10-yr Treasury (4.76%, 2026 Q3) + 2 / 4 / 6 points;
   - margin 25 / 35 / 45%;
   - AI share 50 / 75 / 100%.

   **Central case:** 5 years, +4 points (8.8%), 35% margin, 75% AI share.
5. **Leases signed but not yet started** (P10, $1.35T) form a third layer, counted once they start.
   - The annual payment is taken as 7.2% of the committed total. That rate comes from Amazon's own schedule in its Sep 2026 10-Q: $12.0B a year in years 2–5 out of $164.9B.
   - Each company's AI share applies to its leases; CoreWeave's count in full.

### What the requirement is compared with

| Comparison | Source | Notes |
|---|---|---|
| **Cloud revenue**, last 12 months | XBRL segment facts in each 10-Q/10-K: Microsoft Cloud, Google Cloud, AWS, Oracle Cloud Infrastructure | Microsoft moved to new segments in its Sep 2026 10-Q, so Intelligent Cloud stops in Jun 2026. "Microsoft Cloud" is the only series that runs continuously from 2020 to Sep 2026, and like Google Cloud it includes productivity software. Oracle tags OCI on its own only from fiscal 2024; that year is spread evenly over its quarters. |
| **Revenue added since 2022** (the generous comparison) | Cloud revenue minus calendar 2022, plus Meta's total revenue minus 2022 | This credits *all* cloud growth and *all* of Meta's growth to AI. Meta has no cloud, so its AI pays back through ads. Oracle's baseline is fiscal 2024 (its first OCI year), which understates its growth by a few $B. |
| **AI revenue run rates disclosed in filings** | 8-K Ex. 99.1 earnings releases; quotes checked against the cached exhibit; [ai_revenue_disclosed.csv](../data/reference/ai_revenue_disclosed.csv) | Microsoft "AI business": $13B (Dec 2024 quarter) and $37B (Mar 2026 quarter). AWS AI business: more than $25B (Jun 2026 quarter). Alphabet, Meta and Oracle give no figure; Alphabet's "tens of billions" is from its earnings call. |
| **AI labs' run rates** | [ai_lab_revenue.csv](../data/reference/ai_lab_revenue.csv) (press reports, not filings) | Not additive to cloud revenue: much of the labs' revenue is spent on these clouds. |

## Findings (twelve months to Sep 2026)

| | Required, central case | Cloud revenue | Revenue added since 2022 (cloud + Meta) |
|---|---|---|---|
| End 2023 | $14B | $248B | $59B |
| End 2024 | $59B | $311B | $144B |
| End 2025 | $197B | $390B | $260B |
| **Sep 2026** | **$439B** | **$506B** | **$416B** |

- **The requirement has risen much faster than the revenue.** In the year to Sep 2026:
  - the central-case requirement **tripled** (up 3.0×);
  - revenue added since 2022 rose 1.9×;
  - cloud revenue rose 1.4×.

  In Sep 2026 the requirement passed revenue added since 2022 for the first time.
- **The scenarios split roughly in half.** For the hyperscalers' AI capex alone:
  - **39 of 108** scenarios need no more than the revenue added since 2022;
  - **57 of 108** need no more than *all* cloud revenue.

  With neoclouds and committed leases added, only **18 of 108** stay below all cloud revenue. The full range is **$186B to $1,278B** a year.
- **Disclosed AI revenue is a small fraction of the requirement.** Microsoft's $37B and AWS's $25B total $62B, about **14%** of the central $439B. Microsoft's figure rose 2.8× in 15 months. The labs' run rates (OpenAI $20B at end-2025, Anthropic $65B by Jul 2026) are of the same order. They are largely revenue *to* the clouds, not on top of it.
- **What drives the range** (median requirement across the other assumptions):

  | Assumption | Range tested | Median requirement |
  |---|---|---|
  | Useful life | 3 → 6 years | $661B → $377B |
  | Margin | 25% → 45% | $658B → $366B |
  | AI share | 50% → 100% | $339B → $677B (proportional) |

  Cost of capital matters least. At the central life, cost of capital and AI share, the margin needed just to match revenue added since 2022 is **37%**; to match all cloud revenue it is 30%.
- **By company** (central case, against each company's own cloud revenue added since 2022):

  | Company | Required | Revenue added since 2022 |
  |---|---|---|
  | Microsoft | $105B | $128B (Microsoft Cloud) |
  | Alphabet | $109B | $67B (Google Cloud) |
  | Amazon | $112B | $81B (AWS) |
  | Meta | $62B | $125B (all revenue) |
  | Oracle | $51B | about $15B (OCI added since fiscal 2024; OCI's total is only $22B) |
  | CoreWeave | $33B | — |
  | Nebius | $15B | — |

  Oracle's requirement is the largest relative to its cloud revenue.
- **The leases still to come are large.** At the central case they add **$211B a year** of required revenue once they start, roughly half the current hyperscaler requirement. Microsoft ($365B committed) and Meta ($356B) account for most of it.

## Caveats

- **The AI share and the 2022 baseline are assumptions.** Capex above 2022 also covers non-AI growth (ordinary cloud, retail logistics at Amazon), and some 2022 capex was already for AI. The 50–100% share brackets both.
- **Construction in progress counts from the quarter the money is spent.** That makes the latest quarters a little high: buildings take one to two years to go live.
- **Leases already in service are not counted.** Operating-lease costs on data centres already in use are not part of `capex_incl_leases`, so the hyperscaler figure is low on that score.
- **The layers overlap.** Neoclouds sell much of their capacity to Microsoft, Google and OpenAI. Leases not yet started may include capacity rented from neoclouds. The bottom panel's total ($698B) therefore counts some capital twice; treat it as an upper reading.
- **Nebius capex before 2025 is not in the panel** (only 6-K quarters from 2025). This understates the neocloud layer by a little.
- **Run rates are annualised single months or quarters,** not booked annual revenue, and each company defines "AI business" in its own way.
- **This is not a forecast.** The chart shows what revenue the capital already bought would need under stated assumptions, set beside the revenue reported so far. It does not predict whether that revenue will arrive.

## Outputs

- `data/processed/required_revenue_quarterly.csv`: every scenario × quarter (2019 Q1 – 2026 Q3), hyperscaler and neocloud layers.
- `data/processed/required_revenue_latest.csv`: the grid at 2026 Q3, with the lease layer and comparisons.
- `data/processed/required_revenue_comparators.csv`: cloud revenue (last 12 months) and revenue added since 2022, by quarter.
- `data/processed/cloud_revenue_quarterly.csv`: segment revenue by company and quarter, with source accession numbers.
- `data/reference/ai_revenue_disclosed.csv`: disclosed AI run rates, each with its quote, URL and note.
- `report/data/required_revenue_inputs.json`: inputs for the P20 calculator. These are AI capex above 2022 by quarter and company, neocloud capex, leases, the comparisons, the grid and the central case.
