# S1: GPU rental prices as a demand signal

Built 2026-12-20 by `src/acb/ingest/gpu_prices.py` (`make ingest`) and `src/acb/build/gpu_prices.py` (`make build`). The chart comes from `viz/figures.py: gpu_rental_prices` and the QA claims from `models/qa.py` (S1).

## Source

Public price pages of three GPU clouds, read from **Internet Archive (Wayback Machine) copies**, one capture a month:

| Cloud | Page | Months |
|---|---|---|
| Lambda | lambdalabs.com/service/gpu-cloud, then lambda.ai/pricing | 2020-02 to 2026-11 (prices for A100 80GB from 2022-07) |
| CoreWeave | coreweave.com/gpu-cloud-pricing (Aug 2022 to Dec 2024), www.coreweave.com/pricing | 2022-08 to 2026-12 |
| RunPod | runpod.io/gpu-instance/pricing, then runpod.io/pricing | 2023-08 to 2026-12, with gaps |

Each price in `data/reference/gpu_rental_prices.csv` has:

- the archive URL showing the page on that day;
- the text the price was read from;
- how it was converted.

There are 310 prices for A100 80GB, H100 SXM, H200 and B200.

Why archived pages rather than a price index: the indexes (Silicon Data, Ornn and others) are licensed or paywalled. An archived page can be opened by anyone and cited exactly.

## How each price is read (on-demand list price, US$ per GPU-hour)

- **Lambda:** the 8-GPU instance row. Until Oct 2024 the page priced the whole machine (e.g. "8x NVIDIA H100 SXM … $20.72 / hr"), so the price is divided by 8 ($2.59). From Nov 2024 it gives a per-GPU price. Reserved rows are skipped.
- **CoreWeave:** from 2025 the page prices 8-GPU nodes ("NVIDIA HGX H100 8 80 128 2,048 61.44 $49.24"), divided by 8 ($6.16). From Aug 2022 to Dec 2024 the page priced *à la carte*: a GPU component ($4.76) plus $0.01 per vCPU and $0.005 per GB of RAM. The 2025 node gives each GPU 16 vCPUs and 256 GB, so those are added: $4.76 + $0.16 + $1.28 = **$6.20**, against $6.16 for the node in 2025. Without this step the series would show a false 29% rise in January 2025.
- **RunPod:** the Secure Cloud (data-centre) on-demand price of a 1-GPU pod. From Jul 2025 to May 2026 the page drew prices with JavaScript, so the archive kept none for those months. A rule stops a card with no price taking the next card's price; this happened for the B200 in Aug 2026.

## Findings (to December 2026)

| GPU | Cloud | A year earlier | Latest | Change |
|---|---|---|---|---|
| H100 SXM | CoreWeave | $6.16 (Dec 2025) | $8.07 (Dec 2026) | up 31% |
| H100 SXM | Lambda | $2.99 (Nov 2025) | $3.99 (Nov 2026) | up 33% |
| H100 SXM | RunPod | $2.99 (Jun 2025) | $4.39 (Dec 2026) | up 47% |
| A100 80GB | CoreWeave | $2.70 | $4.24 | up 57% |
| A100 80GB | Lambda | $1.79 | $2.79 | up 56% |
| A100 80GB | RunPod | $1.89 (Jun 2025) | $2.19 | up 16% |
| B200 | CoreWeave / Lambda / RunPod | $8.60 / $4.99 / $6.39 | $14.38 / $6.69 / $8.99 | up 67% / 34% / 41% |
| H200 | CoreWeave / RunPod | $6.30 / $3.99 | $8.14 / $5.29 | up 29% / 33% |

For RunPod, "a year earlier" is the last month the archive kept a price, at least a year back.

- **Every series rose over the latest twelve months, by 16% to 67%.**
- **The A100, in clouds since late 2020, rents above its first archived price at all three clouds:**
  - CoreWeave: up 16% on the comparable basis, from Aug 2022;
  - Lambda: up 123%, from Jul 2022;
  - RunPod: up 19%, from Aug 2023.
- **The H100 is back at or above its 2023 launch-era list prices:**
  - CoreWeave: up 30%;
  - Lambda: up 54%;
  - RunPod: down 2%.
- **Prices can fall fast too.** RunPod's H100 fell from $4.69 (Jun 2024) to $2.99 (Oct 2024), down 36% in four months, as supply caught up. Lambda's rose from $2.59 to $3.49 in early 2024, then fell back to $2.99.

## How this bears on the report

- **Depreciation (section 3):** the report's bear case assumes a 3-year life for servers. On today's rental market, six-year-old chips still earn more than they did when newer. That supports the companies' 5- and 6-year lives *for now*; it does not prove them for the next six years.
- **Demand:** rising list prices for every generation at the same time as record capex suggest demand for hourly capacity outran supply in 2026. That is a description of the marginal market, not of contract prices.

## Caveats

- These are list prices for capacity rented by the hour. Most AI capacity is sold on multi-year contracts at prices that are not public; 98% of CoreWeave's revenue is under committed contracts.
- Three clouds, not the market. Hyperscaler prices for the same chips (AWS, Google, Azure) are not included. Their price pages are drawn by JavaScript and poorly archived.
- A list price can stay unchanged while discounts change.
- A chip's earning power also depends on utilisation and power costs, which these pages do not show.

## Refresh

`make ingest` lists new archive captures during a quarterly refresh (the capture list is re-read when `ACB_REFRESH_SINCE` is set) and downloads only new months. `make build` re-reads every price. The QA claims tagged S1 flag the report text when the latest prices move.
