# S3: The AI labs (OpenAI, Anthropic, xAI)

Built by `src/acb/build/ai_labs.py` (`make build`), with archived web pages from `src/acb/ingest/web_archive.py`. Chart: `viz/figures.py: ai_labs()`. Tests: `tests/test_ai_labs.py`. QA claims: `models/qa.py: ai_lab_checks()` (4 claims, S3).

## What changed since the prompt was written

S3 was planned as "private AI labs, from non-filing sources". By December 2026, two of the three file with the SEC:

| Lab | Status | Main sources |
|---|---|---|
| Anthropic | Listed 19 Nov 2026 (424B4) | IPO prospectus: audited 2023–25 and unaudited Jan–Sep 2026 statements, commitments by supplier, funding history |
| xAI | Merged into SpaceX 2 Feb 2026; SpaceX listed Jun 2026 | SpaceX prospectus (424B4) and Q3 10-Q, "AI" (later "SI") segment. **The segment also includes X (formerly Twitter) and its advertising.** |
| OpenAI | Private | Microsoft's 10-Q (equity stake, revenue from OpenAI); suppliers' filings (deals.csv); OpenAI's own announcements; press reports |

So the tables use filings wherever they exist, and every row says which kind of source it is (`source_kind`: SEC filing / company announcement / press report).

The labs are **not** added to the 14-company panel or the headline ratios. They are buyers of the hyperscalers' and neoclouds' capacity, so adding them would double-count spending already in the panel.

## Sources and checks

- **Filing quotes** are checked against the cached filing text (`data/raw/sec/text/`), as for deals and bonds.
- **Web quotes** (OpenAI's announcements, TechCrunch, Reuters via US News) are checked against an **Internet Archive copy** of the page. The archived URL is the citation, so the text cannot change under it. Copies are cached in `data/raw/web/`.
- `verify()` also checks that each row's number appears in its quote as a whole number. A planted wrong value (42 for 41, 1,300 for 1,382) is caught; this is tested.
- **Left out:** OpenAI's reported $11B first close at a $1.25T valuation (Reuters/Bloomberg, 6 Nov 2026), because no archived copy of any report of it exists. Also left out: every figure found only in analysts' or aggregators' write-ups (e.g. "$750B" or "$614B" OpenAI commitment estimates).

## Findings (filings to 22 Oct 2026 for SpaceX and 19 Nov 2026 for Anthropic)

| | Anthropic | OpenAI | xAI (SpaceX AI segment) |
|---|---|---|---|
| Revenue, annualised | $68B (Q3 2026 × 4, filed) | ~$50B (Sep 2026 run rate, reported, one source) | $30B (Q3 2026 × 4, filed) |
| Compute commitments | $900.9B (filed), to 2045 | ~$1.4T (CEO, Nov 2025); $410B in suppliers' filings | $37.8B (SpaceX company-wide, incl. spectrum) |
| Commitments ÷ revenue | 13.3× | 28× (CEO figure); 8.2× (filed part) | 1.3× |
| Capex, Jan–Sep 2026 | $0.9B (rents and leases) | not disclosed | $40.0B, 3.7× revenue |
| Operating income, Jan–Sep 2026 | −$1.3B (loss) | not disclosed | −$3.3B (loss); Q3 +$0.4B |
| Raised since 2024 | $232B incl. IPO ($104.8B net) | $169B announced | $130B incl. SpaceX IPO ($74.4B) and SpaceX Notes ($25B) |

- **Anthropic's revenue rose about twelvefold in a year**, from $1.4B in Q3 2025 to $17.0B in Q3 2026. $70.7B of its commitments fall due in the 12 months after September 2026, about one year of revenue at the Q3 pace. Before the IPO it held $131.8B of cash and short-term investments.
- **Anthropic's commitments by supplier** (prospectus): Broadcom TPU equipment leases $161.2B, Google $121.3B (plus an estimated $125–150B of further TPU compute from 2028 that is not in the total), xAI up to $120.5B, Amazon $110.0B, Microsoft $47.2–49.2B, Nscale up to $44.6B, Lambda $41.3B, and AMD more than $20B (no fixed amount). $34.9B of the Lambda commitment is currently terminable by either party, and the xAI agreements can be cancelled on 90 days' notice after early 2027.
- **xAI builds rather than rents.** Its capex was $0.5B in 2023, $5.6B in 2024 and $12.7B in 2025, then $40.0B in January–September 2026. That is 3.7× its revenue, against the neoclouds' 3.8× (12 months to Sep 2026) and the fibre builders' 2000 peak of 2.0×. The segment lost $6.4B in 2025 and made a small operating profit ($0.4B) in Q3 2026.
- **The labs trade with each other.** SpaceX's unnamed "Customer B" (all AI segment) was 34.5% of its Q3 2026 revenue: about $5.0B, or two-thirds (67%) of the AI segment's revenue. SpaceX does not name the customer. Anthropic's filing shows it agreed to buy up to $120.5B of compute from xAI, about $3.1B a month once all capacity is delivered (expected December 2026). **The report does not say Customer B is Anthropic.**
- **OpenAI:** Microsoft (about 24% owner) booked $10.0B of revenue from OpenAI in Q3 2026, including revenue-sharing payments. That is close to the ~$12.5B a quarter that OpenAI's reported run rate implies, so much of OpenAI's revenue may flow on to Microsoft. This is an inference, not a disclosed figure.

## Caveats

- Run rates are not revenue: Anthropic's own definition annualises 28 days of usage fees (×13) plus monthly subscriptions (×12). The tables use GAAP quarterly revenue × 4 for Anthropic and xAI.
- Commitments are multi-year and partly conditional. None of this predicts whether they will be met.
- xAI's money raised in 2026 is SpaceX's, which funds all of SpaceX's businesses.
- Anthropic reports large non-cash losses from changes in the fair value of convertible notes and derivatives (net loss $104.0B in Jan–Sep 2026). The tables use operating income, which excludes them.

## Refresh

`build/ai_labs.py` is hand-curated (`HAND_CURATED` in `build/refresh.py`). Each quarter, add Anthropic's and SpaceX's new 10-Q figures and any new OpenAI announcement, with quotes, and archive any web page before citing it.
