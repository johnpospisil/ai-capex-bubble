# P26: Distribution kit

Drafts for posting the report. Every number here is from the report as of version 1.1 (twelve months to September 2026) and is checked by `make qa` or stated in the report's "In short" box. Re-check the numbers against the live report before posting if a later refresh has been merged.

- Report: https://johnpospisil.github.io/ai-capex-bubble/
- Data and code (DOI, always the latest version): https://doi.org/10.5281/zenodo.25309993
- GitHub: https://github.com/johnpospisil/ai-capex-bubble

House rules for every post:

- Ratios, history and scenarios only. No buy/sell views, no price targets, no "crash coming".
- Say which way each number moved (rose, fell).
- Say that the review was AI-assisted, not a review by a finance professional, wherever the format allows more than a few lines.
- You are the author: say so on Reddit and Hacker News.

## Images

| File | Size | Use for | Alt text |
|---|---|---|---|
| `report/figures/p26_cash_flow_wide.png` | 1600×900 | Bluesky, X, newsletter, LinkedIn | Line chart. Capex as a share of operating cash flow, by years from each boom's start. The five hyperscalers rose from 43% in 2023 to 100% in the twelve months to September 2026. The telecom carriers were at 126% at the same stage (1999) and peaked at 141% in 2000. |
| `report/figures/p26_cash_flow_tall.png` | 1080×1350 | Reddit, mobile | Same as above. |
| `report/figures/p26_bonds_wide.png` | 1600×900 | Bluesky, X, newsletter | Bar chart of bonds issued by Microsoft, Alphabet, Amazon, Meta and Oracle each year. Up to $43B a year in 2015–2024 (none in 2018–19), then $108B in 2025 and $286B in 2026 to November, more than the $254B issued in 2015–2024 combined. |
| `report/figures/p26_bonds_tall.png` | 1080×1350 | Reddit, mobile | Same as above. |
| `report/figures/p26_fragile_end_wide.png` | 1600×900 | Bluesky, X | Line chart of capex ÷ revenue. Neoclouds (CoreWeave, Nebius) at 3.8 times revenue in the twelve months to September 2026; the telecom fibre and CLEC builders peaked at 2.0 times in 2000. |
| `report/figures/p26_fragile_end_tall.png` | 1080×1350 | Reddit, mobile | Same as above. |
| `report/figures/social_card.png` | 1200×630 | Link previews (set in the site's metadata already) | Headline 100% beside a small version of the cash-flow chart. |

Hacker News takes no images; the link preview is the social card.

## Bluesky (thread, each post ≤ 300 characters)

**1/5** (image: cash_flow_wide)

> Is the AI capex boom a bubble? I read the SEC filings of Microsoft, Alphabet, Amazon, Meta and Oracle and compared them with the telecom boom of 1996–2002.
>
> Their capex has risen to 100% of operating cash flow, up from 43% in 2023. Telecom carriers were at 126% at the same stage.

**2/5**

> Today's cash flow is flattered by add-backs the telecom era didn't have. Without stock pay, capex is 115% of cash flow; also without deferred taxes, 135%, inside the carriers' range.
>
> Against revenue they already spend more than the carriers at their peak: 38% vs 28%.

**3/5** (image: bonds_wide)

> The funding is shifting to debt. The five issued $286B of bonds in 2026 to November, more than in 2015–24 combined, and up from $108B in 2025.
>
> They have also signed $1.35 trillion of leases that have not started yet.

**4/5** (image: fragile_end_wide)

> The fragile end looks most like telecom. Neoclouds (CoreWeave, Nebius) spend 3.8× their revenue on capex; the fibre builders peaked at 2.0×.
>
> Unlike the fibre builders, they make positive EBITDA, but CoreWeave's covers its interest only 2.5 times.

**5/5**

> Every number is from filings, with the code and data open (CC BY). No predictions, no investment advice; the review was AI-assisted.
>
> Report: johnpospisil.github.io/ai-capex-bubble
> Data: doi.org/10.5281/zenodo.25309993

## X (thread, each post ≤ 280 characters)

**1/5** (image: cash_flow_wide)

> Is the AI capex boom a bubble? I compared Big Tech's SEC filings with the 1996–2002 telecom boom.
>
> Microsoft, Alphabet, Amazon, Meta and Oracle now spend 100% of operating cash flow on capex, up from 43% in 2023. Telecom carriers: 126% at the same stage.

**2/5**

> Take out stock pay and capex is 115% of their cash flow. Also take out deferred taxes: 135%, inside the carriers' range.
>
> Against revenue they already beat the carriers' peak: 38% vs 28%.

**3/5** (image: bonds_wide)

> Bonds: $286B issued in 2026 to November, more than in 2015–24 combined, up from $108B in 2025.
>
> Plus $1.35 trillion of signed leases that haven't started yet.

**4/5** (image: fragile_end_wide)

> The fragile end: neoclouds (CoreWeave, Nebius) spend 3.8× their revenue on capex. Telecom fibre builders peaked at 2.0×.
>
> They have positive EBITDA, unlike the fibre builders, but CoreWeave's covers interest only 2.5×.

**5/5**

> All from filings; code and data open. No predictions, not investment advice.
>
> Report: https://johnpospisil.github.io/ai-capex-bubble/
> Data (DOI): https://doi.org/10.5281/zenodo.25309993

## r/investing

Check the subreddit's rules on the day: self-promotion and blog links are often limited, and a text post with the findings in the body is usually safer than a bare link. Post as a text post; add the tall cash-flow image if image posts are allowed, otherwise link it.

**Title:** I compared Big Tech's AI capex with the 1990s telecom boom using SEC filings: capex has risen to 100% of operating cash flow (telecom carriers were at 126% at the same stage)

**Body:**

> I built an open dataset from 10-K/10-Q filings (XBRL) for Microsoft, Alphabet, Amazon, Meta and Oracle, plus neoclouds, chip makers and data-centre REITs. I compared it with 18 telecom-era companies (WorldCom, Qwest, Level 3, Global Crossing, Lucent and others), whose 1995–2002 numbers I read by hand from their 10-Ks.
>
> What the filings show (twelve months to September 2026):
>
> - **Capex ÷ operating cash flow rose to 100%**, from 43% in 2023 and 74% in 2025. The telecom carriers were at 126% at the same stage of their boom (1999) and peaked at 141% in 2000 (162% on WorldCom's and Qwest's restated figures). Against EBITDA: 102% now, against the carriers' 90% (1999) and 109% (2000).
> - **Cash flow now includes add-backs.** Excluding stock-based pay ($95B a year), capex is 115% of cash flow. Also excluding the deferred taxes added back after the 2025 tax law, it is 135%, inside the carriers' range.
> - **Capex ÷ revenue is already above the telecom peak:** 38%, against 28%.
> - **Funding is moving to debt.** Bond issuance rose to $286B in 2026 (to November), from $108B in 2025, which is more than in 2015–24 combined. Leases signed but not yet started rose to $1.35T. Counting leases, net debt is 1.6× EBITDA, against the carriers' 2.0× in 1999.
> - **Accounting:** longer server lives raised reported operating income by $35.8B (7%) over the last year.
> - **Revenue needed:** on central assumptions (half the spend on 5-year servers, half on 20-year buildings, 50% margin), the capex so far needs about $259B a year of revenue. The range is $110B–$700B across 108 scenarios. That is less than the revenue they have *added* since 2022 ($416B), but about four times the AI revenue they disclose separately ($62B). There's a calculator in the report to try your own assumptions.
> - **Weakest link:** neoclouds spend 3.8× their revenue on capex; the telecom fibre builders peaked at 2.0×. Unlike those builders, they have positive EBITDA, but CoreWeave's covers its interest only 2.5×.
>
> What this is not: a prediction or investment advice. It's ratios and history. The analysis had an AI-assisted review, not a review by a finance professional, so I'd welcome corrections from people who read filings for a living.
>
> Report: https://johnpospisil.github.io/ai-capex-bubble/
> Data and code (CC BY / MIT, DOI): https://doi.org/10.5281/zenodo.25309993
>
> Disclosure: I made this.

## r/stocks

Different angle from r/investing (company-level, less method), and post on a different day. Check the rules (some weeks require stock-specific posts in the daily thread).

**Title:** Which AI spenders look most like the 1990s telecom builders? Company-level numbers from the filings (Oracle, CoreWeave, Meta, Microsoft…)

**Body:**

> I put the AI build-out side by side with the telecom boom using SEC filings. Group totals are in the report; here are the company-level points that stood out (twelve months to September 2026 unless noted):
>
> - **The five hyperscalers together** now spend 100% of their operating cash flow on capex, up from 43% in 2023. The telecom carriers (WorldCom, Qwest, AT&T, Sprint) were at 126% at the same stage.
> - **Interest coverage (EBITDA ÷ interest):** hyperscalers 39× as a group, Oracle 6.6×, CoreWeave 2.5×. Coverage fell at Alphabet (247× → 60×) and Meta (203× → 40×) since 2022, from very high levels.
> - **Debt due within three years:** CoreWeave $13.4B, about 4.2× its cash. Oracle $22.9B, against $31.9B of cash. For the others it is 4–15% of cash.
> - **Neoclouds (CoreWeave, Nebius)** spend 3.8× their revenue on capex; the telecom fibre builders peaked at 2.0×. Counting equipment financed by suppliers (not paid in cash), CoreWeave's 2025 capex was about twice its cash capex.
> - **Bond issuance** by the five rose to $286B in 2026 to November, from $108B in 2025. Microsoft's November issue was its first bond since 2017.
> - **Off the balance sheet:** $1.35T of leases signed but not yet started, mostly Microsoft, Alphabet, Amazon and Meta (up from $191B to $1,016B in two years for those four).
> - **Circular money:** OpenAI has committed about $710B to compute suppliers, roughly 35× its end-2025 revenue run rate. Nvidia guarantees $105B of leases for its customers.
>
> Ratios and history only, not a call on any stock. Every number links back to a filing; the review was AI-assisted, not by a finance professional.
>
> Report: https://johnpospisil.github.io/ai-capex-bubble/
> Data (DOI): https://doi.org/10.5281/zenodo.25309993
>
> Disclosure: I made this.

## Hacker News

Post as a Show HN with the report URL. Titles (pick one; HN allows 80 characters):

1. `Show HN: Is the AI capex boom a bubble? SEC filings vs. the 1990s telecom boom` (78)
2. `Show HN: AI capex vs. the telecom bubble, from SEC filings (open data and code)` (79)
3. `Show HN: Big Tech now spends all its operating cash flow on capex` (65)

Option 1 is the plainest. HN dislikes clickbait, so leave out the 100% unless you use option 3.

**First comment (post right after submitting):**

> Author here. I wanted to check the "AI is the new telecom bubble" claim against the filings rather than vibes. The pipeline pulls XBRL from SEC EDGAR for 14 companies, standardises the tags into a quarterly panel, and compares it with 18 telecom-era companies whose 1995–2002 numbers I extracted by hand from 10-Ks, each with a quoted statement line.
>
> Short version: the hyperscalers' capex has risen to about 100% of operating cash flow, against 126% for the telecom carriers at the same stage. Their bond issuance rose to $286B in 2026, and the neoclouds (CoreWeave, Nebius) spend 3.8× their revenue on capex, more than the fibre builders' 2.0× peak. The required-revenue estimate depends heavily on assumptions, so there's an in-page calculator (Observable JS, no server).
>
> Things that were harder than expected: deriving discrete quarters from year-to-date XBRL facts across odd fiscal years; filers tagging one line of a table as the total; EDGAR listing a filing-fee exhibit as a prospectus's main document. A quarterly GitHub Action re-pulls the data and opens a PR with a changelog of every number that moved.
>
> The review was AI-assisted, not by a finance professional, so corrections are very welcome. Code MIT, data CC BY 4.0: https://github.com/johnpospisil/ai-capex-bubble

## Newsletter pitch

For finance, data and tech newsletters that feature reader projects or data sets. Send to one editor at a time, personalised; keep it under 150 words.

**Subject:** Open data: AI capex vs. the telecom boom, from SEC filings

> Hi [name],
>
> I've published an open analysis comparing the AI infrastructure build-out with the 1996–2002 telecom boom, built from SEC filings, that might suit [newsletter].
>
> Three findings:
>
> - Microsoft, Alphabet, Amazon, Meta and Oracle now spend 100% of their operating cash flow on capex, up from 43% in 2023. Telecom carriers were at 126% at the same stage.
> - Their bond issuance rose to $286B in 2026 (to November), more than in 2015–24 combined.
> - Neoclouds such as CoreWeave spend 3.8× their revenue on capex; the telecom fibre builders peaked at 2.0×.
>
> Everything is cited to filings, with an interactive revenue calculator and open data (CC BY 4.0, DOI). No predictions or investment advice.
>
> Report: https://johnpospisil.github.io/ai-capex-bubble/
> Data: https://doi.org/10.5281/zenodo.25309993
>
> Happy to send a chart sized for your layout.
>
> [your name]

## Posting checklist

- [ ] Numbers still match the live report (a refresh may have been merged since).
- [ ] Links open: report, DOI, GitHub.
- [ ] Link preview shows the social card (check in each app's composer before posting).
- [ ] Alt text added to every image.
- [ ] Reddit: rules re-read on the day; "I made this" disclosure; r/investing and r/stocks on different days with different text.
- [ ] Hacker News: Show HN, first comment posted at once; reply to corrections and log any errors as issues.
- [ ] Any error found after posting: fix it in the repo, then edit or reply to the post with the correction.
