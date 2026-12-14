# P22 — Polish (2026-12-13)

## Accessibility
- **Link colour**: Flatly's #18bc9c is 2.41:1 on white (fails WCAG AA 4.5:1) → #117a65, 5.26:1 (`report/styles.scss`).
- Calculator secondary text #666 → #595959 (`.calc-muted`); body text 15.4:1; navbar 7.8:1; code 7.8:1.
- Visible focus ring on links, inputs and `<details>` summaries.
- All 11 report images have alt text (checked in the browser audit); sliders and checkboxes have labels;
  the calculator has a table view.
- Light theme only: the 16 chart PNGs are light, so the dark toggle was removed.

## Mobile (390 px)
| Page | Page width before | After |
|---|---:|---:|
| Report | 425 px | 390 px |
| Methods | 392 px | 390 px |
| QA | 473 px | 390 px |
| Data | 827 px | 390 px |

- Tables scroll inside their own box; inline code wraps; the site title truncates so the search button stays on
  screen.
- Calculator chart follows the column width (was a fixed 900 px, scaled down to unreadable text); end labels are
  pushed at least 15 px apart (they overlapped under the Bear preset) and hidden on narrow screens, where the legend
  and tooltip carry them; disclosed AI revenue points moved into a note under the chart.
- Data page file names break at underscores, not mid-word.

## Social card, favicon
- `report/figures/social_card.png` (1200 × 630), built by `acb.viz.figures.social_card()`; Open Graph and
  `summary_large_image` tags set in `report/_quarto.yml`.
- `report/favicon.svg` (the 404 on page load was the missing favicon).

## Links and citations (`make links` → `docs/p22_link_check.csv`)
922 URLs: every external link on the rendered site, every internal link and anchor, and every `*_url` in
`data/reference/`. SEC requests at 5 a second with the SEC User-Agent.

- First pass: 912 ok, 6 dead, 3 blocked. Fixed:
  - "View source" links on all four pages (Quarto needed `repo-subdir: report`);
  - Treasury link in the sources list (page moved);
  - `noncash_ppe.csv` URLs now point at each filing's `-index.htm` page (one bare folder URL timed out).
- Second pass: **919 ok, 0 dead, 3 blocked**. The 3 blocked are Bloomberg articles (403 to automated
  requests), cited for two deals and one AI-lab revenue figure; all three are labelled "reported" in the data.
  They need a check by hand in a browser.
