# P12 — Debt, bond issuance and how capex is funded

> **Revised 2026-12-14 (P23 review).** Headline capex now counts finance-lease assets when taken on, not principal repaid, so hyperscaler capex ÷ OCF for the 12 months to Sep 2026 rises from 97% to 100%, and cash flow covers 99.7% of capex rather than 103%. Microsoft's 2026 Q2–Q3 lease liabilities were corrected (Q3 total $10.8B → $98.5B). Lease-adjusted net debt ÷ EBITDA is 0.42×, and 1.6× counting the present value of leases not yet started. See [p23_method_changes.md](p23_method_changes.md). The figures below are as first built.

Built 2026-12-10 by `src/acb/build/bonds.py` and `src/acb/build/debt.py` (both run by `make build`).

## Outputs

| File | What it holds |
|---|---|
| `data/reference/bond_issues.csv` | 155 bond issues since 2015 by the 14 panel companies, $991B in total (154 and $990B at v1.0; the Dec 2026 refresh added Equinix's notes of 8 Dec 2026). One row per issue, with the tranches, currency, principal (local and US$), filing, URL, the cover or 8-K text it was read from (`quote`), and the FX source. |
| `data/reference/equity_offerings.csv` | Equity and mandatory-convertible-preferred prospectuses (no sizes: see caveats). |
| `data/reference/noncash_ppe.csv` | Property and equipment added but not paid in cash in the year (XBRL `CapitalExpendituresIncurredButNotYetPaid`), next to cash capex. |
| `data/processed/funding_annual.csv` / `.parquet` | Company × calendar year: operating cash flow, capex, finance-lease principal, capex incl. leases, cash flow left after capex, capex ÷ OCF, bonds issued, total debt, cash + securities, net debt. |
| Panel `lt_debt` | Finished: per-company composites (see below). It now means **total debt at carrying value, including the current portion**. |

## How bond issues are found

1. **Registered offerings:** the final prospectus supplement (424B2/424B5). The cover page lists every tranche, for example "$3,250,000,000 5.850% Senior Notes due 2031". Preliminary supplements ("subject to completion") are skipped. So is the registration-fee table that precedes some covers, because it reads fees as tranches.
2. **Unregistered issues (Rule 144A / Reg S) and converts:** 8-Ks with Item 2.03, plus Meta's August 2022 8-K (Item 8.01). The parser looks for "… aggregate principal amount of … X% … Notes due YYYY". It drops debt exchange offers, tenders, and references to notes issued earlier.
3. **Hand entries (4):** Nebius's convertible notes, taken from its 6-K financial statements. Every quote is checked against the cached filing.
   - One correction: CoreWeave's 14 April 2026 8-K prints "$1,750,000" for its 9.750% 2031 notes. That is a typo; the 21 April 8-K gives "$1,750,000,000".
   - Reopenings are kept as separate issues: the same note with a different amount, such as CoreWeave's extra $1.0B of the 2031 notes.
4. **Non-dollar issues** (30 in euros, plus Canadian dollars, sterling, yen and Swiss francs) are converted at the ECB euro reference rate on the issue date.

**Cross-check against cash-flow statements.** For Amazon, Meta and Nvidia, the yearly bond totals for 2020–2025 match XBRL "proceeds from issuance of long-term debt" within 1–6%. Amazon’s 2026 proceeds ($115B for January–September) are larger than its bonds ($92B). Alphabet, Broadcom and CoreWeave report more proceeds than bonds, because they also borrow through loans and commercial paper.

## Findings (direction stated)

- **Bond issuance rose sharply.**
  - The five hyperscalers (Microsoft, Alphabet, Amazon, Meta, Oracle) issued about $14–43B a year in 2015–2024 (none in 2018–19).
  - That rose to $108B in 2025 and $286B in 2026 through November.
  - In 2026, Amazon issued $92B, Alphabet $84B, Meta $50B, Oracle $35B and Microsoft $25B. Microsoft's November issue was its first bond since 2017.
  - With the neoclouds (CoreWeave $10.3B, Nebius $10.1B in 2026), the builders' total was $307B in 2026, up from $116B in 2025.
- **Capex caught up with operating cash flow.**
  - The five hyperscalers' capex (incl. finance-lease principal) rose to 97% of their operating cash flow in the 12 months to September 2026, up from 70% in 2025 and 51% in 2024.
  - Cash flow left after capex is now negative at:
    - Amazon: −$63B, January–September 2026
    - Oracle: −$19B
    - Alphabet: −$7B
  - It is still positive at Meta (+$11B) and Microsoft (+$51B).
- **Net cash turned into net debt.**
  - Amazon went from $54B net cash at the end of 2025 to $67B net debt at September 2026, as total debt rose from $69B to $181B.
  - Meta went from $22B net cash to about zero (net debt $1B).
  - Oracle's net debt rose to $88B.
  - Alphabet stays net cash ($139B), helped by equity raised in 2026 (see below).
- **Neoclouds fund almost all of their capex externally.**
  - CoreWeave's capex was 4.2× its operating cash flow in January–September 2026, and its debt rose from $21B to $47B in nine months.
  - Nebius's capex was 3.6× its operating cash flow; it raised $14.3B in convertibles in 2025–26.
- **Vendor-financed equipment (lead from P06).**
  - CoreWeave's PP&E added in 2025 but not paid in cash was $11.15B, which CoreWeave describes as "liabilities related to property and equipment additions, including OEM financed additions". That is 1.08× its $10.3B cash capex, so cash capex understates its build by about half. The line mixes vendor (OEM) financing with ordinary unpaid invoices and CoreWeave does not split them, so not all of it is vendor financing (P23 review).
  - For the hyperscalers the same tag is 13–21% of cash capex. There it is mostly unpaid invoices at year-end, not vendor financing.
- **Equity was raised as well as debt in 2026:**
  - Alphabet: up-to-$40B at-the-market programmes and mandatory convertible preferred
  - Oracle: up-to-$20B programmes, mandatory convertible preferred and an 86M-share offering
  - Meta: 40M forward-sale shares and 250M mandatory-convertible depositary shares
  - Also Super Micro, CoreWeave and Digital Realty
  - Listed in `equity_offerings.csv` without sizes.

## Total debt (`lt_debt`) rules

| Company | Rule (first that is available for the quarter) |
|---|---|
| Default | `LongTermDebt` (incl. current) → noncurrent + current → `LongTermNotesAndLoans` → `DebtInstrumentCarryingAmount` |
| Apple | + commercial paper |
| Alphabet | noncurrent + current (its `LongTermDebt` is annual only) |
| Oracle | notes payable current + long-term notes and loans |
| CoreWeave | recourse + non-recourse debt, current + non-current (`crwv:` extension tags from Q4 2025); earlier noncurrent + current |
| Digital Realty | senior notes + secured + unsecured term loans + line of credit, **from 2021 only** (before 2021 its notes sat inside `UnsecuredDebt`, and the composites double count) |
| Equinix | senior notes (non-current + current) + loans payable; its `LongTermDebt` tag shows $686M at end-2025 (a tagging slip) |
| Super Micro | convertible notes + bank debt; from 2025 only the convertibles are tagged, so bank debt (about $0.2B) is missing |
| Meta | zero before its first bond (August 2022) |

## Caveats

- Bonds only. Loans are not in `bond_issues.csv`:
  - CoreWeave's GPU-backed delayed-draw term loans (its largest funding source)
  - Nebius's $3.5B Citi bridge facility and $775M term loan
  - Broadcom's acquisition term loans
  - Commercial paper
  
  Total debt and net debt include all of these.
- Equity offering sizes are not given. At-the-market programmes are capacity ("up to"), not proceeds, and share offerings need the offering price.
- Off-balance-sheet project debt is not here: for example, the Meta Hyperion JV bonds issued by the Blue Owl vehicle (see P11).
- 2026 flows cover January–September (Broadcom and Nvidia: two calendar quarters, because their fiscal quarters end later). Bonds are counted through 23 November 2026.
- Nebius files a 20-F. Its bond rows come from 6-K text, and its 2025 September issue is derived: $4.16B (June + September) minus the $1.0B June issue.
