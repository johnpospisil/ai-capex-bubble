# CLAUDE.md — Project 31: Is the AI Capex Boom a Bubble?

Spec: [31-ai-capex-bubble.md](31-ai-capex-bubble.md). This file holds the decisions, data-size estimate, and the prompt checklist to finish the project.

## Working rules for Claude

- Run one prompt at a time. When a prompt is done, tick it as `- [x] ✅ DONE! **Pxx: …** _Done YYYY-MM-DD: one-line result._` and add "✅ DONE" to the phase heading once every item in it is done.
- **After every prompt, give the user links to every visual made in that prompt**: the local file (`report/figures/…`) and, once Pages is live, the URL `https://johnpospisil.github.io/ai-capex-bubble/…`. Also add them under the prompt's `Visuals:` line below and in the [Visuals log](#visuals-log).
- At the end of each prompt, ask any questions that block the next prompt.
- SEC User-Agent comes from `SEC_USER_AGENT` in `.env` (git-ignored). Never commit the contact email or print it in logs, figures or the report. In CI it is a GitHub Actions secret.
- Respect SEC limits: ≤10 requests/s, cache every response under `data/raw/` and never re-download what's cached.
- Every hand-entered number (telecom data, deals, useful-life changes, lease commitments) needs a `source_url` + `source_note` (filing, page/section). No uncited numbers.
- No investment advice, no crash predictions: ratios, scenarios, historical comparisons.
- **Keep direction clear** (user, 2026-12-06): always say whether a figure is an increase or a decrease (capex up/down, depreciation lower/higher, income raised/lowered). Plain words are fine; +/− notation is not required.
- Charts follow the `dataviz` skill; one shared theme in `src/acb/viz/theme.py`. Save each chart as PNG (static) + HTML (interactive) in `report/figures/`.

## Decisions (2026-12-05)

| Topic | Decision |
|---|---|
| Company panel (14) | **Hyperscalers:** MSFT, GOOGL, AMZN, META, ORCL · **Neoclouds:** CoreWeave (CRWV), Nebius (NBIS, IFRS/20-F) · **Chips/servers:** NVDA, AMD, AVGO, SMCI · **DC landlords:** EQIX, DLR · **Control:** AAPL |
| Telecom panel (18, approved 2026-12-05) | **Carriers:** WorldCom, Qwest, AT&T, Sprint · **Fibre/CLEC:** Level 3, Global Crossing, Williams Comms, XO/Nextlink, McLeodUSA, Metromedia Fiber, Genuity, PSINet, Winstar, Teligent · **Data centres:** Exodus · **Vendors:** Lucent, Nortel, Cisco. 1995–2002, hand-extracted from EDGAR 10-Ks; CIKs and years available in `docs/p03_telecom_access_check.md`. 360networks dropped (no 10-K). |
| Report | Quarto website on GitHub Pages (`johnpospisil/ai-capex-bubble`, public). Scenario calculator in Observable JS inside the report, so no server. |
| Data publication | Processed data (CSV + Parquet) in the repo under `data/processed/` and `data/reference/`, linked from a Data page; tagged release archived on **Zenodo** for a DOI. Code MIT, data CC BY 4.0. Raw SEC downloads are not published. |
| Capex definition (decided 2026-12-05) | Show both: `capex` = cash purchases of PP&E, and `capex_incl_leases` = capex + finance-lease principal payments. **Headline ratios (hero chart, capex/OCF, capex/revenue) use `capex_incl_leases`**, because telecom builders bought fibre outright; cash-only shown as sensitivity. |
| Caveats to carry | Nebius files a 20-F with US-GAAP tags, annual only in XBRL (quarters only in 6-K press releases); SMCI had late filings/restatement in 2024–25; CoreWeave XBRL starts at its 2025 IPO (2022–24 from S-1); REIT capex is "development"/"improvements" and their FFO doesn't map to capex/OCF cleanly; Microsoft FY ends June, Oracle May, NVDA late January. |

## Data size estimate

| Data | Count | Raw size (local, git-ignored) | Processed (published) |
|---|---|---|---|
| XBRL companyfacts JSON | 14 companies | **49 MB actual** (P02; est. 80–150 MB) | long panel ~30k rows → **5–15 MB** Parquet/CSV |
| EDGAR submissions index | 14 + ~15 telecom | < 20 MB | — |
| 10-K/10-Q main documents (2015–2026, no exhibits) | ~14 × 45 ≈ 600 filings | 0.6–1.5 GB HTML (or ~150 MB if only extracted sections are kept) | useful-life, lease, RPO tables: < 1 MB |
| 8-Ks / press releases for deals, bond 424B prospectuses | ~200–400 docs | 30–80 MB | `deals.csv`, `bond_issues.csv`: ~100–300 rows each, < 1 MB |
| Telecom-era 10-Ks (1996–2002) | ~90–100 filings | 50–100 MB | `telecom_financials.csv`: ~100 rows, < 100 KB |
| FRED + Census construction spending | ~10 series | < 2 MB | < 1 MB |
| **Total** | | **≈ 1–2 GB raw** | **< 20 MB published** |

Small enough for laptop pandas/DuckDB; no database or cloud storage needed. Published data fits easily in the git repo and on Zenodo.

---

## Prompts

### Phase 0 — Setup & day-one access check ✅ DONE

- [x] ✅ DONE! **P01: Repo scaffold.** _Done 2026-12-05: uv package (Python 3.13) + Quarto site + Pages workflow; public repo github.com/johnpospisil/ai-capex-bubble; placeholder live at johnpospisil.github.io/ai-capex-bubble. User sets SEC_USER_AGENT in .env by hand (privacy hook blocks Claude writing the email)._ Scaffold the repo per spec §7 with uv (`pyproject.toml`, `src/acb/`, `tests/`, `Makefile`, `.gitignore` covering `data/raw/` and `.env`, `.env.example`), a Quarto website skeleton in `report/` with a placeholder index and a Data page, `LICENSE` (MIT) + `data/LICENSE` (CC BY 4.0), README stub. `git init`, create the public GitHub repo `ai-capex-bubble`, add a GitHub Actions workflow that renders Quarto and deploys to Pages, push, and confirm the placeholder site is live.
  Visuals: none (placeholder site URL only).
- [x] ✅ DONE! **P02: SEC access check.** _Done 2026-12-05: 14 CIKs, 49 MB raw; core concepts quarterly for 13/14 (Nebius 20-F annual, US GAAP not IFRS); 24 stale-tag gaps listed in docs/p02_access_check.md for P05._ Write `src/acb/ingest/sec_client.py` (User-Agent from `.env`, rate limit, retry, disk cache). Resolve CIKs for all 14 companies, pull companyfacts, and build a tag-availability matrix: for each company × concept (capex, D&A, OCF, revenue, operating/finance lease liabilities, debt, RPO, segment revenue), which tags exist, from when, and at what frequency. Note the IFRS tags for Nebius. Report actual downloaded size vs the estimate above.
  Visuals: tag-availability heatmap (company × concept) — `report/figures/p02_tag_availability.png` · https://johnpospisil.github.io/ai-capex-bubble/figures/p02_tag_availability.html
- [x] ✅ DONE! **P03: Telecom access check.** _Done 2026-12-05: 10-K text extraction works; FY2000 pilot for WorldCom/Level 3/Global Crossing (capex/OCF 150%/594%/471%) in telecom_financials.csv; 18-company panel approved._ Use EDGAR full-text/company search to locate 1997–2002 10-Ks for 3 telecom companies (e.g. WorldCom, Level 3, Global Crossing); extract capex, revenue, OCF, total debt by hand for one year each with citations. Then confirm which of the candidate telecom companies have usable filings and finalise the 12–15 list (ask me to approve).
  Visuals: none.

### Phase 1 — XBRL ingest & standardisation (Week 1) ✅ DONE

- [x] ✅ DONE! **P04: Companyfacts ingest.** _Done 2026-12-05: 169,123 facts (14 cos, 2,360 tags) → facts_long.parquet (2.2 MB) with latest + first-reported values and restatement flag; spot checks MSFT/GOOGL/AMZN capex match filings; 4 unit tests._ `ingest/sec_companyfacts.py`: flatten companyfacts into a long table (cik, ticker, taxonomy, tag, unit, value, start, end, fy, fp, form, filed, accn), keep latest-filed value per period, write `data/interim/facts_long.parquet`. Add `make ingest`.
  Visuals: none.
- [x] ✅ DONE! **P05: Tag standardisation.** _Done 2026-12-05: panels built (9.3k quarterly / 2.7k annual rows) from companyfacts + 571 parsed filing instances + cited Nebius 6-K table; core series complete 2015–2026Q3; quarters reconcile to FY for all company-years except 4 documented restatements; notes in docs/p05_panel_notes.md._ `build/standardise_tags.py`: map tags → canonical concepts (capex incl. `PaymentsToAcquireProductiveAssets` and finance-lease principal variants, D&A, OCF, revenue, op/fin lease liabilities, total debt, cash, RPO, EBITDA inputs); derive discrete quarters from YTD figures (Q4 = FY − 9M); add calendar-quarter alignment for odd fiscal years; hand-extract Nebius quarters from its 6-K earnings releases into `data/reference/nebius_quarterly.csv` with citations (user chose option b, 2026-12-05); close the 24 stale-tag gaps in `docs/p02_access_check.md` (incl. parsing DLR's Q2–Q3 2026 10-Q XBRL, missing from companyfacts). Output `data/processed/panel_quarterly.parquet` + `.csv` and `panel_annual`.
  Visuals: Chart 2 v0 — quarterly capex by company, stacked bars — `report/figures/p05_capex_quarterly.png` · https://johnpospisil.github.io/ai-capex-bubble/figures/p05_capex_quarterly.html (table: `report/figures/p05_capex_quarterly.csv`)
- [x] ✅ DONE! **P06: Validation tests.** _Done 2026-12-05: 22 values verified against the filings' printed statement rows (`make verify`, docs/p06_verification.csv) incl. ORCL mis-tag year, DLR API-gap quarter, MSFT recast vs first-reported; synthetic tests for every quarter-derivation rule, fiscal→calendar alignment (MSFT/ORCL/NVDA/AVGO/AAPL/AMD), signs, coverage; 34 tests pass._
  Visuals: none.
- [x] ✅ DONE! **P07: Macro ingest.** _Done 2026-12-05: FRED unreachable from this machine (timeouts), so pulled from agencies directly (`ingest/macro.py`): BEA NIPA bulk (GDP, equipment, computers, software, communication equipment), Treasury 10-yr, Census data-centre construction → macro_quarterly/annual.csv 1995–2026Q3. No Baa yield (FRED-only) → P17 uses Treasury + spread scenarios. Finding: computers & peripherals 1.55% of GDP (2026Q3) > communication-equipment telecom peak 1.24% (2000Q4)._
  Visuals: macro context chart — `report/figures/p07_macro_context.png` · https://johnpospisil.github.io/ai-capex-bubble/figures/p07_macro_context.html

### Phase 2 — Text extraction, deals, financing (Week 2) ✅ DONE

- [x] ✅ DONE! **P08: Filing text ingest.** _Done 2026-12-05: `ingest/filing_text.py` caches 576 filings as gzip text (40 MB) and extracts 10,489 topic passages (useful life, leases not yet commenced, purchase commitments, RPO, segments, financing arrangements) → data/interim/filing_passages.parquet; leases not yet commenced: MSFT \$364.6B, GOOGL \$130.5B (Sep 2026), META \$103.8B (Dec 2025)._ (XBRL instances incl. extension tags and segment facts already parsed in P05 via `ingest/xbrl_instance.py`.) `ingest/edgar_text.py`: download 10-K/10-Q main documents 2015–present for the 14 companies (cached), convert to text, and pull out sections: PP&E/depreciation policy, leases, commitments, RPO, segment notes. Store only extracted sections to keep raw size down.
  Visuals: none.
- [x] ✅ DONE! **P09: Useful-life changes.** _Done 2026-12-06: 16 changes (MSFT, GOOGL, AMZN, META, ORCL, NVDA, CRWV, NBIS), 33 effect rows, each quote auto-checked against the cached filing text → data/reference/useful_life_changes.csv; first-year boosts ≈3–5% of operating income; Amazon alone shortened (2025, citing AI pace); notes in docs/p09_useful_life.md._ `build/useful_life.py`: find every server/network-equipment useful-life change (MSFT, GOOGL, AMZN incl. 2025 shortening, META, ORCL, others), with effective date, old→new life, disclosed effect on operating income/net income, and citation. Write `data/reference/useful_life_changes.csv`; I'll verify a sample.
  Visuals: none yet (feeds Chart 3).
- [x] ✅ DONE! **P10: Leases, commitments, RPO.** _Done 2026-12-10: `build/leases.py` → data/reference/commitments.csv (every value with its quoted sentence + filing URL) and commitments_latest.csv; leases signed but not yet started at MSFT+GOOGL+AMZN+META up from $191B to $1,016B in two years ($1.35T with ORCL, CRWV); off-balance-sheet commitments 1.0× a year of capex (DLR) up to 7.8× (META); notes in docs/p10_commitments.md._ `build/leases.py`: leases signed but not yet commenced, purchase commitments, RPO, and EQIX/DLR development pipelines over time, cited. Compare off-balance-sheet commitments to on-balance-sheet capex.
  Visuals: commitments vs capex — `report/figures/p10_commitments_vs_capex.png` · https://johnpospisil.github.io/ai-capex-bubble/figures/p10_commitments_vs_capex.html (table: `p10_commitments_vs_capex.csv`); leases not yet commenced over time — `report/figures/p10_leases_not_commenced.png` · https://johnpospisil.github.io/ai-capex-bubble/figures/p10_leases_not_commenced.html (table: `p10_leases_not_commenced.csv`)
- [x] ✅ DONE! **P11: Deal map.** _Done 2026-12-10: `build/deals.py` → data/reference/deals.csv, 39 deals (27 disclosed in filings with quotes auto-checked, 12 reported and flagged) + ai_lab_revenue.csv; OpenAI has committed ~$710B to compute suppliers (≈35× its end-2025 $20B run-rate); vendor financing mapped (Nvidia $105B lease guarantees, Broadcom $35B XPV, AMD warrants); notes in docs/p11_deals.md._ (Lead from P06: CoreWeave OEM-financed equipment — vendor financing, cf. Lucent/Nortel.) `build/deals.py` + `data/reference/deals.csv`: major AI deals 2019–present (chip-maker equity stakes in customers, cloud contracts with AI labs, DC JVs/SPVs, GPU-backed loans) with parties, size, structure, date, and source URL; size relative to the revenue involved. Flag where figures are reported vs disclosed in filings.
  Visuals: Chart 4 v1 — deal network — `report/figures/p11_deal_network.png` · https://johnpospisil.github.io/ai-capex-bubble/figures/p11_deal_network.html (edges table: `p11_deal_network_edges.csv`)
- [x] ✅ DONE! **P12: Debt & bond issuance.** _Done 2026-12-10: `build/bonds.py` → data/reference/bond_issues.csv (154 issues, $990B, from 424B covers, 8-K Item 2.03 and Nebius 6-Ks, quotes checked; non-USD at ECB rates); `build/debt.py` → funding_annual.csv + noncash_ppe.csv; `lt_debt` finished (CRWV/ORCL/DLR/EQIX/SMCI composites, META zero pre-2022). Hyperscaler bonds rose from ~$14–43B a year (2015–24) to $108B (2025) and $286B (2026 to Nov); capex rose to 97% of their operating cash flow (12 months to Sep 2026, up from 70% in 2025); Amazon moved from $54B net cash to $67B net debt; CoreWeave's vendor-financed PP&E additions ($11.2B) exceeded its cash capex; notes in docs/p12_debt.md._ Include non-cash, vendor-financed PP&E additions (CoreWeave FY2025: $11.2B 'liabilities related to property and equipment additions, including OEM financed additions' vs $10.3B cash capex — found in P06). Debt and net debt from XBRL (finish `lt_debt`: DLR/GOOGL/SMCI/CRWV composites, META zero-debt pre-2022 — see docs/p05_panel_notes.md); large bond issues from 8-K/424B filings into `data/reference/bond_issues.csv` (cited). Show the shift from cash-flow funding to debt.
  Visuals: Chart 6 — bonds issued and leases not yet commenced — `report/figures/p12_bonds_and_leases.png` · https://johnpospisil.github.io/ai-capex-bubble/figures/p12_bonds_and_leases.html (table: `p12_bonds_and_leases.csv`); hyperscaler funding gap (OCF vs capex vs bonds) — `report/figures/p12_funding_gap.png` · https://johnpospisil.github.io/ai-capex-bubble/figures/p12_funding_gap.html (table: `p12_funding_gap.csv`)

### Phase 3 — Telecom comparison & ratios (Week 3) ✅ DONE

- [x] ✅ DONE! **P13: Telecom dataset.** _Done 2026-12-11: `build/telecom.py` reads 693/700 values from 18 companies' 10-Ks (statement lines quoted) + 26 restated (WorldCom, Qwest 2000–01); second pass against the next 10-K: 344 match, 174 differ (restatements, spin-offs, poolings, each with a reason in telecom_discrepancies.csv); fibre/CLEC capex rose to 199% of revenue in 2000, carrier capex rose to 141% of operating cash flow; WorldCom 2001 capex/OCF rises from 99% as reported to 227% restated; notes in docs/p13_telecom.md._ `build/telecom.py` + `data/reference/telecom_financials.csv`: annual capex, revenue, OCF, D&A, total debt, cash, EBITDA for the approved 18 companies, 1995–2002 (as-reported and, for WorldCom, restated), each value cited (filing + page). Then a second, independent pass re-reading the filings to double-check every number; log discrepancies.
  Visuals: telecom capex and capex/revenue by company — `report/figures/p13_telecom_capex.png` · https://johnpospisil.github.io/ai-capex-bubble/figures/p13_telecom_capex.html (table: `p13_telecom_capex.csv`)
- [x] ✅ DONE! **P14: Ratios.** _Done 2026-12-11: `models/ratios.py` → ratios_company / ratios_group (both panels, telecom as reported + restated-where-available, EBITDA as reported and before impairments; impairments added to the XBRL panel and the telecom 10-K extraction); hyperscaler capex rose to 97% of OCF (2026 TTM) vs carriers 99–101% in 1997–98 and 141% in 2000 (162% restated); hyperscaler FCF after capex fell to 1% of revenue; D&A growing 17 points faster than revenue; notes in docs/p14_ratios.md._ `models/ratios.py`: build `capex_incl_leases` (see Decisions; headline uses it, cash-only as sensitivity); capex/revenue, capex/OCF, FCF after capex, D&A growth vs revenue growth, net debt/EBITDA for both panels, with pinned tests. Group views: hyperscalers, neoclouds, landlords, chip vendors, telecom carriers, telecom vendors.
  Visuals: ratio small multiples (one row per ratio, AI vs telecom, lines per group) — `report/figures/p14_ratio_small_multiples.png` · https://johnpospisil.github.io/ai-capex-bubble/figures/p14_ratio_small_multiples.html (table: `p14_ratio_small_multiples.csv`)
- [x] ✅ DONE! **P15: Hero chart v1.** _Done 2026-12-11: `models/hero.py` aligns hyperscalers (year 0 = 2023) and telecom carriers (year 0 = 1996); hyperscaler capex rose to 97% of OCF at year 3 vs the carriers' 126% at year 3 and 141% peak (162% restated); sensitivity gaps 26/28 give 141%/101%; spec's wrong-if test: capex/OCF below peak and financing internal hold, capex/revenue (36% vs 28% peak) does not, so the finding is not ruled out; notes in docs/p15_hero.md._ Capex as % of OCF: hyperscalers 2015–today vs telecom carriers 1995–2002, aligned on years from boom start (state the alignment choice and show a sensitivity). Include the "finding would be wrong if" test from spec §1 explicitly.
  Visuals: Hero chart — `report/figures/p15_hero_capex_to_ocf.png` · https://johnpospisil.github.io/ai-capex-bubble/figures/p15_hero_capex_to_ocf.html (table: `p15_hero_capex_to_ocf.csv`); alignment sensitivity — `report/figures/p15_hero_alignment_sensitivity.png` · https://johnpospisil.github.io/ai-capex-bubble/figures/p15_hero_alignment_sensitivity.html (table: `p15_hero_alignment_sensitivity.csv`)

### Phase 4 — Models (Week 4) ✅ DONE

- [x] ✅ DONE! **P16: Depreciation sensitivity.** _Done 2026-12-11: `build/server_assets.py` reads each company's server/network PP&E class (XBRL or quoted 10-K row, 75 year-ends) → quarterly vintage model in `models/depreciation_sensitivity.py`; model matches disclosed first-year effects at median 1.11×; longer lives raised hyperscaler operating income by $32.6B (6%) in the 12 months to Sep 2026, up from $3.6B in 2020; a 3-year life (upper bound) would lower it by $34.2B, Oracle by 19%, and deepen CoreWeave's operating loss from −$0.08B to −$2.9B; notes in docs/p16_depreciation.md._ `models/depreciation_sensitivity.py`: recompute depreciation and operating income under the old useful lives (and under a 3-year GPU life scenario); compare with companies' disclosed effects.
  Visuals: Chart 3 — earnings effect of useful-life changes — `report/figures/p16_depreciation_effect.png` · https://johnpospisil.github.io/ai-capex-bubble/figures/p16_depreciation_effect.html (table: `p16_depreciation_effect.csv`); model vs disclosed first-year effects — `report/figures/p16_model_check.png` · https://johnpospisil.github.io/ai-capex-bubble/figures/p16_model_check.html (table: `p16_model_check.csv`)
- [x] ✅ DONE! **P17: Required-revenue model.** _Done 2026-12-12: `models/required_revenue.py` (levelised capital charge on capex above 2022 × AI share ÷ pre-depreciation margin, 108 scenarios); central case (5 yrs, 8.8%, 35%, 75%) needs $439B a year, up 3.0× in a year, vs cloud revenue $506B and revenue added since 2022 $416B (now passed); 39/108 scenarios at or below that; disclosed AI run rates (MSFT $37B, AWS $25B, 8-K quotes checked) ≈14% of it; neoclouds +$48B, leases once started +$211B; calculator inputs in report/data/required_revenue_inputs.json; notes in docs/p17_required_revenue.md._ (Cost of capital: 10-yr Treasury from macro_quarterly + explicit spread scenarios; no Baa series — see P07.) `models/required_revenue.py`: capital deployed × (depreciation rate + cost of capital) ÷ margin = required revenue, with scenario grid (useful life, WACC, margin); compare with reported cloud/AI revenue and growth. Export the scenario inputs as JSON for the calculator.
  Visuals: Chart 5 — required AI revenue vs reported cloud/AI revenue — `report/figures/p17_required_revenue.png` · https://johnpospisil.github.io/ai-capex-bubble/figures/p17_required_revenue.html (table: `p17_required_revenue.csv`)
- [x] ✅ DONE! **P18: Analysis QA.** _Done 2026-12-12: `models/qa.py` (`make qa`) recomputes all 20 headline claims independently (all verified) and writes qa_*.csv; hyperscaler capex/OCF stays below every telecom variant (hyperscalers 88–112% incl. leave-one-out and OCF less $94.6B stock comp; carriers 129–162% incl. survivors-only); Nvidia DC revenue = 46% of hyperscaler+neocloud capex, OpenAI commitments = 35% of its suppliers' RPO (never summed); restatements move ratios <1 pt; margins 55%/65% lower the P17 central requirement from $439B to $280B/$237B; validation report in report/methods_notes.md._ Run a `data:validate-data` style review of all findings: methodology, double-counting (e.g. NVDA revenue vs hyperscaler capex), fiscal alignment, survivorship in the telecom panel, robustness checks. Write `report/methods_notes.md`.
  Visuals: robustness of the headline findings — `report/figures/p18_robustness.png` · https://johnpospisil.github.io/ai-capex-bubble/figures/p18_robustness.html (table: `p18_robustness.csv`)

### Phase 5 — Report & calculator (Week 5)

- [x] ✅ DONE! **P19: Report draft.** _Done 2026-12-12: report/index.qmd full article (in-short box, 10 sections, 14 charts embedded with alt text + interactive/data links; leads with 97% capex/OCF and 112% without stock pay beside it) + new fragile-end section (neoclouds 3.7× capex/revenue vs fibre/CLEC peak 2.0×); report/methods.qmd; navbar Report · Methods · QA · Data; all local links resolve; calculator placeholder for P20._ `report/index.qmd`: full article — question, headline finding, hero chart, scale, accounting, off-balance-sheet, debt, circularity, revenue gap, telecom comparison, what we don't claim, methods, sources. Plus `report/methods.qmd`.
  Visuals: rendered draft — https://johnpospisil.github.io/ai-capex-bubble/ · methods — https://johnpospisil.github.io/ai-capex-bubble/methods.html; new chart, fragile end (neoclouds vs fibre/CLECs) — `report/figures/p19_fragile_end.png` · https://johnpospisil.github.io/ai-capex-bubble/figures/p19_fragile_end.html (table: `p19_fragile_end.csv`)
- [x] ✅ DONE! **P20: Scenario calculator.** _Done 2026-12-13: `report/js/calculator.js` (same formula as P17, Node parity tests within 0.01% for every preset) + OJS calculator in report/index.qmd#calculator: sliders for margin, life, AI share, cost of capital, capex growth to 2028Q4; neocloud and lease layers; presets central/company guidance/telecom-like/bear/bull; central needs \$439B now, rising to \$1,372B by end-2028 at flat capex; Bear \$1,278B, 2.5× cloud revenue; checked live in a browser, no errors._ Observable JS calculator in the report: sliders for useful life, margin, cost of capital, capex growth; outputs required revenue vs actual, with presets (company guidance, telecom-like, bear, bull).
  Visuals: calculator — https://johnpospisil.github.io/ai-capex-bubble/#calculator · screenshot `report/figures/p20_calculator.png`
- [x] ✅ DONE! **P21: Data page & docs.** _Done 2026-12-13: `build/data_dictionary.py` (`make docs`) describes all 39 published files and 502 columns → DATA.md, report/data.qmd (download links), data/dictionary.csv, a Parquet copy of every CSV; a test fails if any file or column is undescribed; CITATION.cff (v0.9.0, no ORCID); README with two reproduce routes (`make offline` from published data, `make all` from SEC); 12 source-dependent tests skip cleanly in a fresh clone; new CI test workflow; noncash_ppe.csv gained filing URLs._ `DATA.md` + `report/data.qmd`: data dictionary for every published file, sources, licence, how to cite, download links; `CITATION.cff`; README with reproduce steps (`make all`).
  Visuals: none (Data page — https://johnpospisil.github.io/ai-capex-bubble/data.html).
- [ ] **P22: Polish.** Accessibility (contrast, alt text), mobile layout, social card image, design critique pass, check every link and every citation URL resolves.
  Visuals: social card; before/after screenshots.

### Phase 6 — Review, publish, refresh (Week 6)

- [ ] **P23: Reviewer packet.** Produce a short review packet for a finance professional (key claims, numbers, methods, open questions) and a feedback checklist. After I return the feedback, apply it.
  Visuals: link to the packet.
- [ ] **P24: Publish v1.0.** Final render and Pages deploy; tag `v1.0.0` release with processed data attached; set up Zenodo (I'll link Zenodo to GitHub once) and add the DOI badge to README, report and CITATION.cff.
  Visuals: final report URL.
- [ ] **P25: Quarterly refresh.** `.github/workflows/quarterly_refresh.yml`: after each earnings season, re-pull XBRL, rebuild panel, run tests, re-render, open a PR with a changelog of changed numbers (SEC User-Agent as an Actions secret). Hand-curated tables get a reminder checklist in the PR.
  Visuals: none.
- [ ] **P26: Distribution kit.** Draft posts for Bluesky/X, r/investing, r/stocks, a Hacker News title, and a newsletter pitch, each linking the report and the data DOI.
  Visuals: per-platform chart crops.

### Stretch

- [ ] **S1: GPU rental prices** as a demand signal (public price trackers, cited).
- [ ] **S2: Earnings-season tracker page** showing latest-quarter capex vs guidance.
- [ ] **S3: Private AI labs** (OpenAI, Anthropic, xAI) reported funding and compute commitments, clearly labelled as non-filing sources.

---

## Visuals log

| Prompt | Visual | Local file | Pages URL |
|---|---|---|---|
| P01 | Placeholder report site | `report/_site/index.html` | https://johnpospisil.github.io/ai-capex-bubble/ |
| P02 | Tag-availability heatmap | `report/figures/p02_tag_availability.png` | https://johnpospisil.github.io/ai-capex-bubble/figures/p02_tag_availability.html |
| P05 | Chart 2 v0: quarterly capex stacked | `report/figures/p05_capex_quarterly.png` | https://johnpospisil.github.io/ai-capex-bubble/figures/p05_capex_quarterly.html |
| P07 | Macro context: investment % GDP + data-centre construction | `report/figures/p07_macro_context.png` | https://johnpospisil.github.io/ai-capex-bubble/figures/p07_macro_context.html |
| P10 | Off-balance-sheet commitments vs a year of capex | `report/figures/p10_commitments_vs_capex.png` | https://johnpospisil.github.io/ai-capex-bubble/figures/p10_commitments_vs_capex.html |
| P10 | Leases signed but not yet commenced, over time | `report/figures/p10_leases_not_commenced.png` | https://johnpospisil.github.io/ai-capex-bubble/figures/p10_leases_not_commenced.html |
| P11 | Chart 4 v1: deal network (who pays whom) | `report/figures/p11_deal_network.png` | https://johnpospisil.github.io/ai-capex-bubble/figures/p11_deal_network.html |
| P12 | Chart 6: bonds issued + leases not yet commenced | `report/figures/p12_bonds_and_leases.png` | https://johnpospisil.github.io/ai-capex-bubble/figures/p12_bonds_and_leases.html |
| P12 | Hyperscaler funding gap: OCF vs capex vs bonds | `report/figures/p12_funding_gap.png` | https://johnpospisil.github.io/ai-capex-bubble/figures/p12_funding_gap.html |
| P13 | Telecom capex and capex/revenue by company, 1995–2002 | `report/figures/p13_telecom_capex.png` | https://johnpospisil.github.io/ai-capex-bubble/figures/p13_telecom_capex.html |
| P14 | Ratio small multiples: AI build-out vs telecom boom, by group | `report/figures/p14_ratio_small_multiples.png` | https://johnpospisil.github.io/ai-capex-bubble/figures/p14_ratio_small_multiples.html |
| P15 | Hero: capex as % of OCF, hyperscalers vs telecom carriers, years from boom start | `report/figures/p15_hero_capex_to_ocf.png` | https://johnpospisil.github.io/ai-capex-bubble/figures/p15_hero_capex_to_ocf.html |
| P15 | Hero alignment sensitivity (start-year gap 26/27/28) | `report/figures/p15_hero_alignment_sensitivity.png` | https://johnpospisil.github.io/ai-capex-bubble/figures/p15_hero_alignment_sensitivity.html |
| P16 | Chart 3: earnings effect of useful-life changes, by company | `report/figures/p16_depreciation_effect.png` | https://johnpospisil.github.io/ai-capex-bubble/figures/p16_depreciation_effect.html |
| P16 | Model vs disclosed first-year effects of each life change | `report/figures/p16_model_check.png` | https://johnpospisil.github.io/ai-capex-bubble/figures/p16_model_check.html |
| P17 | Chart 5: required AI revenue (scenario fan) vs cloud and AI revenue | `report/figures/p17_required_revenue.png` | https://johnpospisil.github.io/ai-capex-bubble/figures/p17_required_revenue.html |
| P18 | Robustness: capex/OCF variants (leave-one-out, survivors, stock comp) and required-revenue variants | `report/figures/p18_robustness.png` | https://johnpospisil.github.io/ai-capex-bubble/figures/p18_robustness.html |
| P19 | Report draft (all charts embedded) | `report/index.qmd` | https://johnpospisil.github.io/ai-capex-bubble/ |
| P19 | Fragile end: neoclouds vs telecom fibre & CLEC builders, capex ÷ revenue | `report/figures/p19_fragile_end.png` | https://johnpospisil.github.io/ai-capex-bubble/figures/p19_fragile_end.html |
| P20 | Scenario calculator (screenshot, central case) | `report/figures/p20_calculator.png` | https://johnpospisil.github.io/ai-capex-bubble/#calculator |
