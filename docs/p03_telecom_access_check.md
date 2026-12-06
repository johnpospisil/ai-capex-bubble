# P03 — Telecom-era EDGAR access check (2026-12-05)

## Result

Hand extraction from 1990s/2000s 10-K text works. Statements are plain text with dot leaders, so values are unambiguous once the right statement is found. Pilot values for FY2000 are in [data/reference/telecom_financials.csv](../data/reference/telecom_financials.csv), each with its accession number, statement and line label.

| FY2000 ($M) | Revenue | Op. cash flow | Capex | Total debt | Capex / OCF | Capex / revenue |
|---|---|---|---|---|---|---|
| WorldCom | 39,090 | 7,666 | 11,484 | 24,896 | 150% | 29% |
| Level 3 | 1,185 | 1,000 | 5,944 | 7,318 (LT) | 594% | 502% |
| Global Crossing | 3,789 | 911 | 4,289 | 7,271 | 471% | 113% |

Caveats already visible, which P13 must carry:
- **WorldCom** figures are as originally reported. The 2002 restatement moved about $3.8B of line costs (2001–Q1 2002) out of capex. Keep both "as reported" and "restated" where available.
- **Level 3** and **Global Crossing** operating cash flow is boosted by upfront cash from capacity/IRU sales (Level 3: +$585M deferred revenue). Global Crossing's capacity swaps were later investigated. This is a direct parallel to today's questions about circular deals.
- **Global Crossing** has no FY2001 10-K (bankruptcy, Jan 2002); FY2001 comparatives come from the FY2002 10-K.

## Filing availability (10-K / 10-K405, filed 1996–2003)

| Company | CIK | Fiscal years available | Role |
|---|---|---|---|
| WorldCom (MCI) | 723527 | 1995–2001 | Long-haul carrier |
| Qwest | 1037949 | 1997–2002 | Fibre builder → carrier |
| AT&T | 5907 | 1995–2002 | Incumbent carrier |
| Sprint | 101830 | 1995–2002 | Incumbent carrier |
| Level 3 | 794323 | 1995–2002 | Fibre builder |
| Global Crossing | 1061322 | 1998–2000, 2002 | Undersea fibre builder |
| Williams Communications | 1044583 | 1999–2001 | Fibre builder |
| XO / Nextlink | 1015126, 1111634 | 1998–2002 | CLEC / fibre |
| McLeodUSA | 919943 | 1996–2002 | CLEC |
| Metromedia Fiber Network | 1043533 | 1997–2000 | Metro fibre |
| Genuity | 1110794 | 2000–2001 | Internet backbone |
| Broadwing | 1060490 | 2000–2002 | Fibre / carrier |
| Exodus Communications | 1013740 | 1998–2000 | **Data centres / hosting** |
| PSINet | 940716 | 1996–2000 | ISP / backbone |
| Winstar | 868797 | 1996–1999 | Fixed wireless CLEC |
| Teligent | 1047021 | 1997–2000 | Fixed wireless CLEC |
| Lucent | 1006240 | 1996–2003 | **Equipment vendor (vendor financing)** |
| Nortel | 72911 | 2000–2002 (10-K; earlier years 40-F) | **Equipment vendor (vendor financing)** |
| Cisco | 858877 | 1996–2003 | Equipment vendor |
| 360networks | — | no 10-K on EDGAR | dropped |
