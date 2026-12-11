# P10 — Leases, commitments, RPO (2026-12-10)

Code: [src/acb/build/leases.py](../src/acb/build/leases.py)

Outputs:
- [data/reference/commitments.csv](../data/reference/commitments.csv): one row per company × quarter-end × item, with the sentence quoted and the filing URL.
- [data/reference/commitments_latest.csv](../data/reference/commitments_latest.csv): the latest value of each item per company, next to capex for the last 12 months.

## Items
| Item | What it is | Source |
|---|---|---|
| `leases_not_commenced` | Future payments (undiscounted) on leases already signed that have not started yet, so they are not yet on the balance sheet | Text of the lease note. Amazon: its commitments table. Oracle: "additional lease commitments". |
| `purchase_commitments` | Non-cancelable purchase commitments, as the company states its own total | Text for Alphabet, Meta, Nvidia, Amazon and CoreWeave; the XBRL tag for Apple, AMD, Broadcom, Oracle and Super Micro |
| `construction_commitments` | Contracted construction or equipment spending not yet recorded | Amazon "Property and equipment" row (from Q3 2026), Digital Realty construction contracts, Equinix unaccrued capex commitments, CoreWeave construction |
| `rpo` | Remaining performance obligations: contracted revenue not yet recognised. This is the demand side, set against the commitments. | XBRL (panel) |

How the text extraction works:
- Each value is parsed from the quoted sentence itself, so `source_note` is the citation.
- Where a company splits a figure, the parts are added: Microsoft's operating + finance leases before mid-2025, and Alphabet's short-term + long-term leases.
- The parsing rules are pinned in `tests/test_leases.py`, along with 12 values checked against the filings.

## Findings (latest filings, mostly September 2026)
- **Leases signed but not yet started have grown about fivefold in two years.** For Microsoft, Alphabet, Amazon and Meta together they rose from $191B (September 2024) to $1,016B. Adding Oracle ($288B) and CoreWeave ($47B) brings the total to **$1.35 trillion**.
  - Microsoft's figure fell slightly through 2024–25, from $117B to $93B, then rose to **$365B**.
  - Meta's rose from $6B in mid-2024 to **$356B**.
- **Off-balance-sheet commitments compared with the last 12 months of capex (including finance leases):**

  | Company | Commitments | Times a year of capex |
  |---|---|---|
  | Meta | $810B | 7.8× |
  | Alphabet | $1,055B | 6.6× |
  | Oracle | $322B | 4.3× |
  | Microsoft (leases only) | $365B | 2.7× |
  | Amazon | $419B | 1.9× |
  | CoreWeave | $51B | 1.9× |
  | Equinix | $6B | 1.1× |
  | Digital Realty | $4B | 1.0× |

  The landlords' commitments are construction contracts only, so they are much closer to their current spending.
- **Contracted revenue (RPO) has also risen sharply:** Microsoft $683B, Oracle $664B, Amazon $578B, Alphabet $568B, Broadcom $179B, CoreWeave $132B. P17 compares this demand side with the commitments.

## Caveats
- **Definitions differ by company.**
  - Alphabet's purchase commitments ($924B) include multi-year technical-infrastructure and cloud-capacity contracts.
  - Meta's ($455B) include third-party cloud capacity and energy contracts.
  - Microsoft states no purchase-commitment total, so its figure is understated.
- **Amazon changed how it presents commitments in Q3 2026.** "Property and equipment" became its own row, so its unconditional purchase obligations went down ($130B → $95B) while the combined total went up.
- **Some series have breaks or gaps.**
  - AMD's leases not yet commenced fell from $4.5B to $0.2B in Q3 2026, as printed; the leases probably started.
  - Broadcom's XBRL purchase commitments rose from about $0.1B to $128B in fiscal 2026. Its 10-Q table confirms $128.1B, mostly inventory.
  - There is no total for Nebius.
  - Oracle's text series starts in 2025.
  - Amazon's lease row starts in 2020.
- **The vendor and control companies (Apple, AMD, Broadcom, Nvidia, Super Micro) have no commitments-to-capex ratio.** Their purchase commitments are supply contracts for inventory, not their own build-out.
- **All amounts are undiscounted future payments** over terms of up to about 20 years, while capex is one year's spending. The ratio measures scale only; it is not a funding gap.
