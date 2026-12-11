# P11 — Deal map (2026-12-10)

Code: [src/acb/build/deals.py](../src/acb/build/deals.py)

Outputs:
- [data/reference/deals.csv](../data/reference/deals.csv): 39 deals.
- [data/reference/ai_lab_revenue.csv](../data/reference/ai_lab_revenue.csv): reported AI-lab revenue run-rates, cited.
- Chart 4 v1: `report/figures/p11_deal_network.{png,html}`, with an edge table in `p11_deal_network_edges.csv`.

## Rules
- **Two kinds of source, flagged in the `disclosure` column:**
  - "disclosed in filing" (27 deals): the figure appears in a panel company's 10-K, 10-Q, 20-F or 6-K. The deal row stores a verbatim quote, and the build fails if that quote isn't found in the filing's cached text.
  - "reported" (12 deals): the figure comes from a company announcement or a media report. The outlet is named in `source_kind` and the article is linked.
- **Sizes are the headline amounts as stated.** `size_basis` records whether a figure is stated, "up to", "not disclosed" or "plan" (Stargate, and Nvidia's $100B letter of intent). Amounts are not discounted, and contract terms differ.
- **Size relative to revenue:**
  - `size_x_payer_revenue` and `size_x_payee_revenue` divide the deal size by the annual revenue of the party paying or receiving.
  - For panel companies, revenue is the last four quarters from the XBRL panel.
  - For AI labs, it is the latest reported annualized run-rate at or before the deal date: OpenAI $20B (end-2025, from its CFO); Anthropic $9B (end-2025) and $65B (July 2026). Run-rates are not audited revenue.
  - Deals that come before the first cited lab figure get no ratio.
- **Dates:** where a filing dates a deal only to a quarter, `date` is that quarter's last month.

## Findings
- **OpenAI has committed about $710B to compute suppliers.** That's about 35× its annualized revenue at the end of 2025 ($20B):

  | Supplier | Commitment |
  |---|---|
  | Oracle (reported) | $300B |
  | Microsoft Azure (disclosed by Microsoft) | $250B |
  | AWS | $138B |
  | CoreWeave | $22B |

  The Broadcom (10 GW) and AMD (6 GW) chip deals come on top; their sizes aren't disclosed.
- **Money flows both ways between the same parties (circularity):**
  - **Amazon and OpenAI:** Amazon invests $50B in OpenAI's equity; OpenAI commits $138B to AWS.
  - **Amazon and Anthropic:** Amazon has put $13B into Anthropic's notes and stock and offers a $20B financing facility; Anthropic commits more than $100B to AWS.
  - **Microsoft and OpenAI:** Microsoft has committed $13B in funding; OpenAI commits $250B to Azure.
  - **Nvidia and its customers:** Nvidia invests in CoreWeave ($2B), Nebius ($2B), Anthropic (up to $10B) and OpenAI ($30B, reported). It also rents back capacity built on its own chips ($30B of cloud commitments).
- **Vendor financing similar to Lucent and Nortel in 2000:**
  - Nvidia guarantees up to $105B of lease obligations for the Ohio campus that hosts OpenAI.
  - Nvidia must buy CoreWeave capacity that goes unsold (about $6.3B, reported).
  - Broadcom's $35B "AI XPV" vehicle finances its own accelerators for a lab customer.
  - AMD pays OpenAI in penny warrants for buying its GPUs: up to 160M shares, about 10% of AMD. Meta has a warrant of the same kind; its size isn't quoted here.
  - Amazon provides a $20B facility to Anthropic.
  - Meta backstops Nebius capacity that goes unsold (up to $15B).
- **Data centres kept off the balance sheet:** Meta's joint ventures carry $27B (Louisiana) and $14B (Texas) of development costs. Meta leases the campuses back and guarantees their residual value.

## Caveats
- **Headline sizes are maximums and are not comparable with each other.** "Up to" contracts depend on delivery; letters of intent and plans aren't contracts. Multi-year contracts are shown at full value, and `term_years` is given where known.
- **"Reported" figures can't be checked against filings.** Oracle doesn't name OpenAI in its filings: the $300B comes from the WSJ. Oracle's own RPO (XBRL) did rise from $137.8B (May 2025) to $455.3B (August 2025), up $317.5B in the quarter the deal was reported.
- **The list is selective,** limited to large deals involving panel companies or the main AI labs. Smaller neocloud and sovereign deals are excluded.
