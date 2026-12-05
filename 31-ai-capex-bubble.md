# Project 31: Is the AI Capex Boom a Bubble?

**Backlog ID:** FI-2 · **Difficulty:** Medium (financial statements) · **Data access:** Open (SEC EDGAR, no key) · **Estimated time:** 6 weeks

**Working title:** *Building Ahead of Demand: AI Capital Spending, Depreciation and Revenue, Compared with the Telecom Boom*

**One-sentence pitch:** Using SEC XBRL filings, track the largest AI spenders' capital expenditure, depreciation, lease commitments, debt and cloud revenue quarter by quarter, and compare the ratios with the 1996–2001 telecom fibre boom to see where today's build-out is similar and where it isn't.

---

## 0. Day-one access check
- [ ] Pull the SEC XBRL company facts API (`data.sec.gov/api/xbrl/companyfacts/CIK##########.json`) for Microsoft, Alphabet, Amazon, Meta and Oracle (set a descriptive User-Agent with contact info, as the SEC requires).
- [ ] Confirm the tags you need exist: `PaymentsToAcquirePropertyPlantAndEquipment`, `Depreciation...`, finance and operating lease liabilities, segment revenue (segments are often only in the filing text or in custom tags).
- [ ] Locate 10-K filings for 3 telecom-era companies (1998–2001) in EDGAR full-text and check that capex and revenue can be extracted by hand.

## 1. The question

**Primary:** How large is AI-related capital spending relative to the revenue, cash flow and balance sheets of the companies doing it, and how do those ratios compare with the telecom boom's peak?

**Secondary:**
- **Depreciation choices:** several hyperscalers lengthened the assumed useful lives of servers in recent years (and at least one shortened them in 2025). How much do those choices change reported earnings? **Check each company's disclosed changes.**
- **Off-balance-sheet commitments:** leases signed but not yet commenced, data-centre joint ventures and special-purpose vehicles. How big are they relative to on-balance-sheet capex?
- **Debt:** the shift from paying for capex out of cash flow to bond issuance.
- **Circularity:** vendor-financing-like arrangements (chip makers investing in customers that buy their chips, cloud contracts with AI labs). Build a cited map of the major deals and the size of each relative to the revenue involved.
- **Revenue gap:** how much AI revenue is needed to earn a normal return on the capital being deployed? (A version of "AI's $600B question", Sequoia, 2024.)

**A finding that would be wrong if:** capex/revenue and capex/operating cash flow ratios stay well below telecom-era peaks, and financing remains mostly internal cash flow.

## 2. Why now
- The largest tech companies' combined capex has grown to several hundred billion dollars a year, mostly for AI data centres. **Check the latest guidance and reported figures.** Debates about a bubble, depreciation accounting and circular financing were among the biggest finance stories of 2025–26.
- It connects to your grid project (Project 3): the same build-out, seen from the financial side.
- All the data is free and authoritative (SEC filings).

## 3. Data sources

| Source | What it gives you | Grain | Where |
|---|---|---|---|
| **SEC XBRL company facts / frames** | Capex, D&A, PP&E, leases, debt, revenue, operating cash flow | company × quarter | data.sec.gov (open) |
| **10-K / 10-Q text** | Segment revenue, useful-life changes, lease commitments not yet commenced, purchase commitments | filing | EDGAR full-text search |
| **8-K and press releases** | Major deals (chip investments, cloud contracts, data-centre JVs) | deal | EDGAR; company IR sites (cited) |
| **Telecom-era filings** | Capex, revenue, debt for 1996–2002 carriers and fibre builders | company × year | EDGAR (pre-XBRL, extract by hand) |
| **FRED** | Interest rates, BEA investment in information processing equipment and data centres (structures) | quarter | fred.stlouisfed.org |
| **Bond issuance** | Large tech bond deals | issue | FINRA TRACE (limited), company filings |

## 4. Building the dataset

1. **Company panel:** quarterly XBRL facts for ~10 companies (the five hyperscalers plus CoreWeave, Nvidia and other key players); standardise tags across companies.
2. **Text extraction:** useful-life policy changes and their disclosed earnings effects; lease commitments not yet commenced; remaining performance obligations (RPO).
3. **Deal map:** cited table of major AI deals with parties, size, structure and date.
4. **Telecom comparison:** annual capex, revenue, operating cash flow and debt for 10–15 telecom-era companies, hand-extracted and cited.
5. **Checks:** XBRL values vs the filed statements for a sample; consistent fiscal-year alignment (Microsoft's fiscal year ends in June).

## 5. Method

- **Ratios over time:** capex/revenue, capex/operating cash flow, free cash flow after capex, D&A growth vs revenue growth, net debt/EBITDA.
- **Depreciation sensitivity:** recompute earnings under the old useful lives; estimate the effect on operating income.
- **Required-revenue model:** annualised capital deployed × (depreciation rate + cost of capital) = revenue needed at given margins; compare with reported AI revenue (where disclosed) and with cloud revenue growth.
- **Telecom comparison:** align on years from boom start; plot the same ratios.

### What you won't claim
A prediction of a crash. Present ratios, scenarios and historical comparisons; let readers judge.

## 6. Charts

| # | Chart | Purpose |
|---|---|---|
| **Hero** | **Capex as % of operating cash flow: hyperscalers 2015–today vs telecom carriers 1995–2002** (aligned timelines) | The headline comparison |
| 2 | Quarterly capex by company (stacked bars) | Scale |
| 3 | Earnings effect of useful-life changes (bar per company) | Accounting angle |
| 4 | Deal network diagram (who invests in whom, who buys from whom) | Circularity |
| 5 | Required AI revenue vs reported cloud/AI revenue (scenario fan chart) | The gap |
| 6 | Bond issuance and lease commitments over time | Financing shift |

**Interactive:** scenario calculator: change useful life, margin and cost of capital, and see required revenue.

## 7. Repo skeleton

```
ai-capex-bubble/
  README.md, DATA.md, Makefile, pyproject.toml, uv.lock
  src/acb/
    ingest/sec_companyfacts.py, edgar_text.py, fred.py
    build/standardise_tags.py, useful_life.py, leases.py, deals.py, telecom.py
    models/ratios.py, depreciation_sensitivity.py, required_revenue.py
    viz/theme.py, figures.py
  data/reference/deals.csv (cited), telecom_financials.csv (cited)
  tests/          # XBRL vs filed values, fiscal alignment, pinned ratios
  report/index.qmd
  app/
  .github/workflows/quarterly_refresh.yml
```

## 8. Milestones

| Week | Deliverable |
|---|---|
| 1 | XBRL ingest; tag standardisation |
| 2 | Text extraction (useful lives, leases, RPO); deal map |
| 3 | Telecom-era data; ratios; hero chart v1 |
| 4 | Depreciation sensitivity; required-revenue model |
| 5 | Article + scenario calculator |
| 6 | Review by a finance professional; publish; quarterly refresh |

## 9. Distribution
- Finance Twitter/Bluesky, r/investing, r/stocks, Hacker News, business newsletters; update after each earnings season (quarterly updates bring repeat attention).

## 10. Risks and mitigations

| Risk | Mitigation |
|---|---|
| AI revenue not disclosed separately | Use cloud segments and explicit company statements; label clearly |
| Telecom data hand-extracted | Cite each number; double-check |
| Market-moving claims | Stick to disclosed facts and transparent scenarios; no investment advice |

## 11. Stretch goals
- Add data-centre construction spending (Census construction spending, private data-centre category).
- Track GPU rental prices as a demand signal.
- Earnings-season tracker.
