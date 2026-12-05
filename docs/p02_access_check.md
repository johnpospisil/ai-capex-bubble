# P02 — SEC XBRL access check (2026-12-05)

Full table: [tag_availability.csv](tag_availability.csv) · Chart: [p02_tag_availability.png](../report/figures/p02_tag_availability.png)

## Result

- All 14 CIKs resolved; companyfacts + submissions downloaded. **Raw size: 49 MB** (estimate was 80–150 MB).
- Core concepts (capex, D&A, OCF, revenue, operating income, net PP&E, cash, operating leases, long-term debt, debt issued) exist **quarterly for 13 of 14 companies**.
- **Nebius** files a 20-F (annual) with **US GAAP** tags, not IFRS. Quarterly figures exist only in 6-K press releases (no XBRL).
- **CoreWeave** XBRL starts with FY2023 comparatives (2025 IPO).
- **Not in companyfacts for anyone:** leases not yet commenced, segment revenue (dimensional), and server useful lives (only ORCL/NVDA/DLR tag a range, annually). These come from filing text in P08–P10.

## Tag mapping found during the check

| Company | Concept | Tag |
|---|---|---|
| MSFT | Debt issued | `ProceedsFromDebtMaturingInMoreThanThreeMonths` |
| GOOGL | Debt issued | `ProceedsFromDebtNetOfIssuanceCosts` |
| ORCL | Long-term debt (quarterly) | `LongTermNotesAndLoans` |
| DLR | Capex | `PaymentsToDevelopRealEstateAssets` + `PaymentsToAcquireRealEstate` |
| AMZN | Capex net of incentives | `PaymentsForProceedsFromProductiveAssets` (also gross `PaymentsToAcquireProductiveAssets`) |

## Gaps for P05 (quarterly series with no data after 2026-Q1)

| Company | Concepts | Likely cause / fix |
|---|---|---|
| DLR | all concepts | SEC companyfacts has no facts from the Q2/Q3 2026 10-Qs (filed 2026-07-31, 2026-10-30). Parse the filings' own XBRL instance. |
| DLR | Long-term debt (2012) | Uses `UnsecuredDebt`, `SeniorNotes`, etc. Map to a total. |
| AMD | D&A | Tag changed after FY2025; find the new one. |
| AVGO | Operating/finance lease liability | Tag changed in FY2025. |
| META | Finance lease liability | Tag changed after FY2025. |
| ORCL | Debt issued, finance lease principal | Find the current tags. |
| CRWV | Long-term debt | Uses a different debt tag after Q1 2026. |
| SMCI | Long-term debt, finance lease principal | Check after the 2024–25 late filings. |
| AMZN | RPO (2020), purchase commitments (2024) | Disclosed in text only after these dates. |
| GOOGL, NVDA | Purchase commitments | Annual disclosure tagged in 10-K only. |
