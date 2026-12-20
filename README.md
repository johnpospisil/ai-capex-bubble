# Building Ahead of Demand: Is the AI Capex Boom a Bubble?

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25309993.svg)](https://doi.org/10.5281/zenodo.25309993)

Using SEC filings, this project tracks the capital spending, depreciation, lease commitments, debt and cloud revenue of the largest AI spenders quarter by quarter. It then compares their ratios with those of the 1995–2002 telecom boom.

**Report:** https://johnpospisil.github.io/ai-capex-bubble/ · **Data:** [DATA.md](DATA.md) and the [Data page](https://johnpospisil.github.io/ai-capex-bubble/data.html) · **Scenario calculator:** [in the report](https://johnpospisil.github.io/ai-capex-bubble/#calculator)

> Not investment advice. The report presents disclosed figures, ratios, scenarios and historical comparisons. It does not predict a crash.

## Headline

In the twelve months to September 2026, the five hyperscalers spent **100% of their operating cash flow on capex** (capex including assets taken on through finance leases), up from 43% in 2023, and 102% of their EBITDA. On reported cash flow that is below the telecom carriers at the same stage (126% in 1999) and at their 2000 peak (141%, or 162% using restated figures). Taking stock pay and deferred-tax add-backs out of cash flow raises it to 135%, within the carriers' range. Capex relative to revenue (38%) is already above the carriers' peak (28%). The report was checked by an AI-assisted review, not by a finance professional. Details, caveats and robustness checks are in the report and the [QA page](https://johnpospisil.github.io/ai-capex-bubble/methods_notes.html).

## Companies

| Group | Companies |
|---|---|
| Hyperscalers | Microsoft, Alphabet, Amazon, Meta, Oracle |
| Neoclouds | CoreWeave, Nebius |
| Chips & servers | Nvidia, AMD, Broadcom, Super Micro |
| Data-centre landlords | Equinix, Digital Realty |
| Control | Apple |
| Telecom era (1995–2002) | WorldCom, Qwest, AT&T, Sprint · Level 3, Global Crossing, Williams Communications, XO/Nextlink, McLeodUSA, Metromedia Fiber, Genuity, PSINet, Winstar, Teligent · Exodus · Lucent, Nortel, Cisco |

## Data

All published data is in [`data/processed/`](data/processed) (built by the code) and [`data/reference/`](data/reference) (hand-curated, every value cited). Each file is available as CSV and Parquet. [DATA.md](DATA.md) describes every file and column, and [`data/dictionary.csv`](data/dictionary.csv) has the same information in machine-readable form.

## Reproduce

Requirements: [uv](https://docs.astral.sh/uv/), [Quarto](https://quarto.org/), and Node.js (for the calculator tests; those tests are skipped without Node).

**1. From the published data (no downloads, a few minutes).** This route rebuilds every chart and the report, and runs the tests. Tests that re-read the SEC filings are skipped, with a reason given.

```bash
git clone https://github.com/johnpospisil/ai-capex-bubble.git
cd ai-capex-bubble
make setup
make offline          # figures -> test -> report (site in report/_site)
```

**2. From the SEC filings (full rebuild).** This route downloads about 1–2 GB, cached in `data/raw/` and never fetched twice. The SEC asks every automated client to identify itself, so first put your own contact details in `.env`. The client keeps to the SEC's limit of 10 requests a second.

```bash
cp .env.example .env  # set SEC_USER_AGENT="Your Name your@email.example"
make setup
make all              # ingest -> build -> models -> qa -> docs -> figures -> test -> report
```

**3. Quarterly refresh.** `.github/workflows/quarterly_refresh.yml` runs on the 5th of March, June, September and December (or by hand from the Actions tab). It downloads the new filings, moves the twelve-month window to the latest quarter all five hyperscalers have reported, rebuilds everything, and opens a pull request. The pull request's description lists new quarters, revised history, the headline ratios before and after, any claim that no longer matches, the test results, and a checklist of hand-curated tables to update. Nothing is merged or released automatically. To run the same refresh locally:

```bash
export ACB_REFRESH_SINCE=$(date +%s)   # fetch company facts and macro series again, once; filings are never re-fetched
make ingest build && uv run python -m acb.build.refresh window
make models qa docs figures && uv run pytest -q > refresh_tests.log
uv run python -m acb.build.refresh changelog   # writes refresh_changelog.md
```

Useful single steps: `make models` (ratios and scenario models), `make qa` (recompute every headline claim), `make docs` (regenerate DATA.md, the Data page and the Parquet copies), `make verify` (check pinned values against the filings' printed statements), `make help` (all targets).

## Layout

```
src/acb/ingest   SEC XBRL, filing text, BEA/Treasury/Census downloads (cached in data/raw, not published)
src/acb/build    tag standardisation, useful lives, leases, deals, bonds, debt, telecom data, data dictionary
src/acb/models   ratios, hero chart, depreciation sensitivity, required-revenue model, QA
src/acb/viz      chart theme and figures
data/processed   published panels and model outputs (CSV + Parquet)
data/reference   hand-curated, cited tables (CSV + Parquet)
docs/            working notes for each step (p02 ... p17)
report/          Quarto website (GitHub Pages), incl. the scenario calculator (report/js/calculator.js)
tests/           pytest suite, incl. JS-vs-Python parity tests for the calculator
```

## How to cite

See [CITATION.cff](CITATION.cff) (GitHub's "Cite this repository" button uses it). Each release is archived on Zenodo; [10.5281/zenodo.25309993](https://doi.org/10.5281/zenodo.25309993) always points to the latest version.

> Pospisil, J. (2026). *Building Ahead of Demand: Is the AI Capex Boom a Bubble?* Data and code, version 1.2.0. Zenodo. https://doi.org/10.5281/zenodo.25309993

## Licence

Code: MIT ([LICENSE](LICENSE)). Data in `data/processed/` and `data/reference/`: CC BY 4.0 ([data/LICENSE](data/LICENSE)). SEC filings are public records; BEA, Census and Treasury data are public domain.
