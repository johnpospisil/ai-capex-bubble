# P11 — Deal map (2026-12-10)

Code: [src/acb/build/deals.py](../src/acb/build/deals.py)

Outputs:
- [data/reference/deals.csv](../data/reference/deals.csv): 49 deals (39 at P11; Anthropic's IPO prospectus added 13 and replaced 3 on 2026-12-20, see below).
- [data/reference/ai_lab_revenue.csv](../data/reference/ai_lab_revenue.csv): reported AI-lab revenue run-rates, cited.
- Chart 4 v1: `report/figures/p11_deal_network.{png,html}`, with an edge table in `p11_deal_network_edges.csv`.

## Rules
- **Two kinds of source, flagged in the `disclosure` column:**
  - "disclosed in filing" (39 deals): the figure appears in a panel company's 10-K, 10-Q, 20-F or 6-K, or in Anthropic's IPO prospectus (424B4). The deal row stores a verbatim quote, and the build fails if that quote isn't found in the filing's cached text.
  - "reported" (10 deals): the figure comes from a company announcement or a media report. The outlet is named in `source_kind` and the article is linked.
- **Sizes are the headline amounts as stated.** `size_basis` records whether a figure is stated, "up to", "at least", "not disclosed", "plan", or "derived" (the IPO placement net of rows counted elsewhere) (Stargate, and Nvidia's $100B letter of intent). Amounts are not discounted, and contract terms differ.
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

## Update 2026-12-20: Anthropic's prospectus

Anthropic's IPO prospectus (424B4, 19 Nov 2026) discloses its compute contracts and the financing its suppliers provide. It **replaced three earlier rows**:

| Old row | Was | Now |
|---|---|---|
| ANTHROPIC-AZURE-30 | $30B (Microsoft's announcement) | ANTHROPIC-AZURE-47: at least $47.2B, up to $49.2B |
| ANTHROPIC-GOOGLE-TPU | size not disclosed (announcement) | ANTHROPIC-GOOGLE-121: at least $121.3B |
| ANTHROPIC-AWS-100 | more than $100B (Amazon's 10-Q) | ANTHROPIC-AWS-110: at least $110.0B |

**New rows:**

- **Compute:** Broadcom equipment leases $161.2B, xAI up to $120.5B, Nscale up to $44.6B, Lambda $41.3B, and AMD Helios systems of more than $20B (no fixed amount).
- **Financing from suppliers:**
  - Google: $10.0B of Series G-2 preferred stock, plus a $20.0B note facility.
  - Broadcom: a $42.0B note facility to finance the lease rent.
  - AMD: a commitment to buy up to $5.0B of Anthropic's stock.
  - Other suppliers in the IPO's concurrent private placement: $13.5B.

**Avoiding double counting:**

- **The IPO placement:** suppliers bought $26.0B of shares in the IPO's private placement. Google's $10.0B of that comes out of its note facility, and AMD's $2.5B counts against its $5.0B commitment. So the placement row is shown net, at $13.5B, for Nvidia, Broadcom, Micron, Microsoft and TSMC.
- **Amazon:** its $15.0B note facility plus its $5.0B of G-2 shares match the $20.0B facility already in the map (AMZN-ANTHROPIC-FACILITY, from Amazon's 10-Q). So no Amazon facility row was added.
- **Excluded:** Google's further $125–150B of TPU compute from 2028 has no fixed amount, so it is left out.

**Result:** Anthropic's eight named compute contracts total about $666B, against OpenAI's $710B. Its stated total, including other agreements, is $900.9B (see docs/s3_ai_labs.md). The network chart adds three nodes (Nscale, Lambda, "Other suppliers (Anthropic IPO)"). Its title now gives both labs' totals.
