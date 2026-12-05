# Building Ahead of Demand: Is the AI Capex Boom a Bubble?

Using SEC XBRL filings, this project tracks the largest AI spenders' capital expenditure, depreciation, lease commitments, debt and cloud revenue quarter by quarter, and compares the ratios with the 1996–2001 telecom fibre boom.

**Report:** https://johnpospisil.github.io/ai-capex-bubble/ (work in progress)

> Not investment advice. The report presents disclosed figures, ratios, scenarios and historical comparisons; it does not predict a crash.

## Companies

| Group | Companies |
|---|---|
| Hyperscalers | Microsoft, Alphabet, Amazon, Meta, Oracle |
| Neoclouds | CoreWeave, Nebius |
| Chips & servers | Nvidia, AMD, Broadcom, Super Micro |
| Data-centre landlords | Equinix, Digital Realty |
| Control | Apple |
| Telecom era (1995–2002) | 12–15 carriers, fibre builders and equipment vendors |

## Reproduce

```bash
cp .env.example .env   # then put your contact email in SEC_USER_AGENT (SEC requirement)
make setup
make all               # ingest -> build -> models -> figures -> test -> report
```

Requires [uv](https://docs.astral.sh/uv/) and [Quarto](https://quarto.org/).

## Layout

```
src/acb/ingest   SEC XBRL, filing text, FRED downloads (cached in data/raw, not committed)
src/acb/build    tag standardisation, useful lives, leases, deals, telecom data
src/acb/models   ratios, depreciation sensitivity, required-revenue model
src/acb/viz      chart theme and figures
data/processed   published panels (CSV + Parquet)
data/reference   hand-curated, cited tables
report/          Quarto website (GitHub Pages)
```

## Licence

Code: MIT ([LICENSE](LICENSE)). Data in `data/processed` and `data/reference`: CC BY 4.0 ([data/LICENSE](data/LICENSE)). Underlying SEC filings are public records.
