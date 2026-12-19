# P25: Quarterly refresh

The workflow `.github/workflows/quarterly_refresh.yml` runs on the 5th of March, June, September and December at 12:00 UTC, and can also be started by hand. It never merges and never releases.

## Steps

1. `make ingest` runs with `ACB_REFRESH_SINCE` set to the run's start time. Files that change over time are fetched again, once per run: company facts, submissions, the ticker list, BEA, Census, and the current and previous year of Treasury yields. Filings never change once filed, so they are never fetched again. They are cached under `data/raw/` (an Actions cache in CI) and kept to the SEC's 10 requests a second.
2. `make build` rebuilds the panels and the reference tables.
3. `python -m acb.build.refresh window` moves `TTM_END_DEFAULT` in `src/acb/config.py` to the latest calendar quarter for which all five hyperscalers have reported both capex and operating cash flow. It only moves forward.
4. `make models`, `make qa`, `make docs figures`, then pytest, with the output saved to `refresh_tests.log`. QA and test failures do not stop the run; they are reported in the pull request.
5. `python -m acb.build.refresh changelog` writes `refresh_changelog.md`. It covers:
   - the window, before and after;
   - new quarters by company;
   - revised history (more than 0.5% and $1M, the 15 largest);
   - hyperscaler and neocloud headline ratios, before and after;
   - the required-revenue central case, with its direction;
   - failing QA claims;
   - test results;
   - the checklist of hand-curated tables.

   This file becomes the pull request's description.

## One analysis window

Every "twelve months to …" figure ends at `TTM_END` (`config.py`; `ACB_TTM_END` overrides it for one run). A filing for a quarter after the window is kept in the panel, but its numbers are not used until all five hyperscalers reach that quarter.

The test is `config.in_window`. It uses the panel's own rule: a fiscal quarter counts as the calendar quarter that holds its end date minus 45 days. So Nvidia's quarter to late October and Oracle's quarter to August both count as Q3; Oracle's quarter to November does not.

The local trial on 2026-12-18 found several places that took each company's latest filing rather than the window. Oracle's 10-Q for the quarter to Nov 2026 had arrived after the window. It had moved hyperscaler capex ÷ OCF down from 100.3% to 95.3% and the commitments total down from $1.35T to $1.33T, and broken a lookup. Those places now use the window:

- `ratios.ai_flows` (twelve-month sums and full calendar years);
- `ratios.ai_balances` and `build/debt.py` (year-end balances);
- `leases.build` (latest commitments and capex);
- `hero._hyperscaler_financing`;
- `followups.debt_maturities`;
- the QA check of Nvidia revenue against its customers' capex, which now pairs Nvidia's four quarters with the same calendar quarters of capex instead of assuming a one-quarter lag.

With the window unchanged, the rebuilt outputs then matched v1.0, apart from revisions the filings themselves made.

## Filer tagging errors

The same 10-Q (accession 0001193125-26-497485) tagged Oracle's "Cloud and software" stock-pay line ($151M for the quarter to Nov 2025, $138M for the quarter to Nov 2026) without a dimension, so it read as total stock pay. Total stock pay was $1,156M and $1,140M. The panel would have rebuilt the quarter to Aug 2025 as $2,280M − $151M = $2,129M instead of the $1,124M Oracle reported.

Such facts now go in `data/reference/xbrl_fact_exclusions.csv`, each with the filing's quote. `standardise_tags.load_facts` drops them. The changelog's revised-history table is where new cases show up, and the checklist asks for each one to be checked against the printed table.

## What the trial produced (not committed; the first workflow run will propose it)

- New quarters:
  - Nvidia and Broadcom moved from 2026Q2 to 2026Q3; their quarters ending in October and November now line up with the window.
  - Oracle reached 2026Q4, which is held back until the other hyperscalers report it.
- Revisions (14 values): Oracle recast its 2025–26 depreciation and lease additions slightly, and Broadcom's filled quarters changed after its fiscal-2026 figures arrived.
- Headline ratios and the $259B central case unchanged; all 31 QA claims hold; 170 tests pass.

## Before the first run

- Repository secret `SEC_USER_AGENT` (set 2026-12-18).
- Settings → Actions → General → Workflow permissions: allow GitHub Actions to create pull requests.
- A pull request opened by GitHub Actions does not trigger the Tests workflow. The refresh runs the tests itself and puts the results in the pull request.
