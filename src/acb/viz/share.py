"""P26: share images for the distribution kit. One message per image, large text, in two formats:

- wide  1600 x 900 (16:9): X, Bluesky, LinkedIn, the newsletter
- tall  1080 x 1350 (4:5): Reddit and mobile feeds

Written to report/figures/p26_<card>_<format>.png. Same theme, data and numbers as the report's charts.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go

from acb.config import FIGURES, PROCESSED, TTM_END, ttm_label, ttm_month
from acb.viz.theme import GROUP_COLORS, LIGHT

SITE = "johnpospisil.github.io/ai-capex-bubble"
DOI = "doi.org/10.5281/zenodo.25309993"
FORMATS = {"wide": (1600, 900), "tall": (1080, 1350)}
INK, INK2 = LIGHT["ink"], LIGHT["ink2"]


def _frame(fig: go.Figure, fmt: str, title: str, subtitle: str, note: str = "") -> go.Figure:
    """Title, subtitle and source footer at fixed pixel positions; text sizes per format."""
    w, h = FORMATS[fmt]
    big = fmt == "wide"
    nt, ns = title.count("<br>") + 1, subtitle.count("<br>") + 1
    ts, ss, fs = (44, 24, 19) if big else (46, 25, 20)
    pad = 36
    top = pad + nt * ts * 1.25 + 18 + ns * ss * 1.35 + 40
    nf = 1 + bool(note)
    bottom = 110 + nf * fs * 1.4
    left, right = (110, 60) if big else (100, 50)
    ph, pw = h - top - bottom, w - left - right
    fig.update_layout(width=w, height=h, showlegend=False, margin=dict(l=left, r=right, t=top, b=bottom),
                      font=dict(size=22), hovermode=False)
    x0 = -(left - 50) / pw
    fig.add_annotation(text=f"<b>{title}</b>", xref="paper", yref="paper", x=x0, y=1 + (top - pad) / ph,
                       xanchor="left", yanchor="top", align="left", showarrow=False, font=dict(size=ts, color=INK))
    fig.add_annotation(text=subtitle, xref="paper", yref="paper", x=x0, y=1 + (top - pad - nt * ts * 1.25 - 18) / ph,
                       xanchor="left", yanchor="top", align="left", showarrow=False, font=dict(size=ss, color=INK2))
    foot = f"{SITE} · data: SEC filings · {DOI}" + (f"<br>{note}" if note else "")
    fig.add_annotation(text=foot, xref="paper", yref="paper", x=x0, y=-(bottom - 24) / ph, yanchor="bottom",
                       xanchor="left", showarrow=False, align="left", font=dict(size=fs, color=INK2))
    return fig


def _save(fig: go.Figure, name: str, fmt: str) -> Path:
    w, h = FORMATS[fmt]
    p = FIGURES / f"p26_{name}_{fmt}.png"
    fig.write_image(p, width=w, height=h, scale=1)
    return p


def cash_flow(fmt: str) -> Path:
    """Hyperscaler capex ÷ operating cash flow vs the telecom carriers, years from boom start."""
    from acb.models.hero import AI_START, TELECOM_START, aligned
    a = aligned()
    h = a[(a.series == "Hyperscalers") & (a.year_from_start >= -3)].sort_values("year")
    c = a[(a.series == "Telecom carriers") & (a.basis == "as_reported")].sort_values("year")
    blue, purple = GROUP_COLORS["Hyperscalers"], GROUP_COLORS["Telecom carriers"]
    hz = h.iloc[-1]
    same = c[c.year_from_start == hz.year_from_start].iloc[0]
    pk = c.loc[c.capex_to_ocf.idxmax()]
    big = fmt == "wide"
    fig = go.Figure()
    fig.add_hline(y=1, line=dict(color=LIGHT["axis"], width=2, dash="dash"))
    fig.add_annotation(x=-3, y=1, text="capex = operating cash flow", xanchor="left", yanchor="bottom",
                       showarrow=False, font=dict(size=20, color=INK2))
    for d, col in ((c, purple), (h, blue)):
        fig.add_trace(go.Scatter(x=d.year_from_start, y=d.capex_to_ocf, mode="lines+markers",
                                 line=dict(color=col, width=5),
                                 marker=dict(size=14, color=col, line=dict(width=3, color=LIGHT["surface"]))))
    fig.add_annotation(x=hz.year_from_start, y=hz.capex_to_ocf, showarrow=False, xanchor="left", yanchor="top",
                       xshift=14, yshift=-12 if big else -70, align="left", font=dict(size=24, color=INK),
                       text=f"<b>Hyperscalers {hz.capex_to_ocf:.0%}</b><br>12 months to" + (" " if big else "<br>") + ttm_month())
    fig.add_annotation(x=pk.year_from_start, y=pk.capex_to_ocf, showarrow=False, yanchor="bottom", yshift=14,
                       font=dict(size=24, color=INK), text=f"<b>Telecom carriers</b> {pk.capex_to_ocf:.0%} ({int(pk.year)})")
    fig.add_annotation(x=same.year_from_start, y=same.capex_to_ocf, showarrow=True, arrowhead=0, arrowwidth=2,
                       arrowcolor=purple, ax=-90, ay=-60, xanchor="right", font=dict(size=20, color=INK),
                       text=f"{same.capex_to_ocf:.0%} at the same stage ({int(same.year)})")
    fig.update_xaxes(title=dict(text=f"Years from boom start (AI {AI_START} = 0 · telecom {TELECOM_START} = 0)",
                                font=dict(size=21), standoff=14), dtick=1, showgrid=False, tickfont=dict(size=20),
                     range=[-3.4, c.year_from_start.max() + 0.5])
    fig.update_yaxes(tickformat=".0%", range=[0, 1.7], dtick=0.5, tickfont=dict(size=20))
    _frame(fig, fmt,
           "Big Tech now spends about all its operating<br>cash flow on capex" if big else
           "Big Tech now spends about<br>all its operating cash flow<br>on capex",
           ("Capex ÷ operating cash flow: Microsoft, Alphabet, Amazon, Meta and Oracle vs<br>"
            "WorldCom, Qwest, AT&T and Sprint in the telecom boom. Capex includes finance-lease assets.") if big else
           ("Capex ÷ operating cash flow: Microsoft, Alphabet,<br>Amazon, Meta and Oracle vs WorldCom, Qwest,<br>"
            "AT&T and Sprint in the telecom boom.<br>Capex includes finance-lease assets."))
    return _save(fig, "cash_flow", fmt)


def bonds(fmt: str) -> Path:
    """Bonds issued by the five hyperscalers, by calendar year."""
    f = pd.read_csv(PROCESSED / "funding_annual.csv")
    b = (f[f.group == "Hyperscaler"].groupby("cal_year").bonds_issued.sum() / 1e3).loc[2015:]
    last = int(b.index.max())
    big = fmt == "wide"
    blue = GROUP_COLORS["Hyperscalers"]
    fig = go.Figure(go.Bar(x=b.index, y=b.values, marker=dict(color=blue, cornerradius=4)))
    fig.update_layout(bargap=0.18)
    for y in (last - 1, last):
        lab = f"<b>${b[y]:,.0f}B</b>" + (" (to Nov)" if y == last else "")
        fig.add_annotation(x=y, y=b[y], text=lab.replace("$", "&#36;"), showarrow=False, yanchor="bottom", yshift=6,
                           font=dict(size=24, color=INK))
    for y in (2018, 2019):
        fig.add_annotation(x=y, y=0, text="none", showarrow=False, yanchor="bottom", yshift=4,
                           font=dict(size=17, color=INK2))
    fig.update_xaxes(dtick=1 if big else 2, tickfont=dict(size=20), showgrid=False)
    fig.update_yaxes(title=dict(text="US$ billions", font=dict(size=21)), tickfont=dict(size=20),
                     range=[0, b.max() * 1.15])
    _frame(fig, fmt,
           f"Big Tech issued more bonds in {last} than in 2015–{last - 2} combined" if big else
           f"Big Tech issued more bonds<br>in {last} than in 2015–{last - 2}<br>combined",
           (f"Bonds issued by Microsoft, Alphabet, Amazon, Meta and Oracle: &#36;{b[last]:,.0f}B in {last} to November,"
            f" against &#36;{b.loc[:last - 2].sum():,.0f}B<br>in the ten years 2015–{last - 2- 2000}."
            " They also signed &#36;1.35 trillion of leases that have not yet started.") if big else
           (f"Bonds issued by Microsoft, Alphabet, Amazon,<br>Meta and Oracle: &#36;{b[last]:,.0f}B in {last} to November,<br>"
            f"against &#36;{b.loc[:last - 2].sum():,.0f}B in the ten years 2015–{last - 2 - 2000}.<br>"
            "They also signed &#36;1.35 trillion of leases<br>that have not yet started."),
           note="Read from 424B prospectuses and 8-K filings.")
    return _save(fig, "bonds", fmt)


def fragile_end(fmt: str) -> Path:
    """Neoclouds vs the telecom fibre & CLEC builders, capex ÷ revenue, years from boom start."""
    from acb.models.hero import AI_START, TELECOM_START
    g = pd.read_parquet(PROCESSED / "ratios_group.parquet")
    g = g[g.basis == "as_reported"]
    neo = g[(g.group == "Neoclouds") & ~(g.is_ttm & (g.period != ttm_label()))].copy()
    neo = neo[neo.year >= AI_START]
    neo.loc[neo.period == ttm_label(), "year"] = int(TTM_END[:4])
    neo["x"] = neo.year - AI_START
    fib = g[(g.group == "Telecom fibre & CLECs") & ~g.is_ttm].copy()
    fib["x"] = fib.year - TELECOM_START
    orange, pink = GROUP_COLORS["Neoclouds"], GROUP_COLORS["Telecom fibre & CLECs"]
    ymax = 5.0
    neo_plot = neo[neo.capex_to_revenue <= ymax]  # 2023 start-up year (13×, revenue $0.2B) is left out
    big = fmt == "wide"
    fig = go.Figure()
    fig.add_hline(y=1, line=dict(color=LIGHT["axis"], width=2, dash="dash"))
    fig.add_annotation(x=-0.3, y=1, text="capex = revenue", xanchor="left", yanchor="bottom", showarrow=False,
                       font=dict(size=20, color=INK2))
    for d, col in ((fib, pink), (neo_plot, orange)):
        fig.add_trace(go.Scatter(x=d.x, y=d.capex_to_revenue, mode="lines+markers", line=dict(color=col, width=5),
                                 marker=dict(size=14, color=col, line=dict(width=3, color=LIGHT["surface"]))))
    pk, nl = fib.loc[fib.capex_to_revenue.idxmax()], neo.iloc[-1]
    fig.add_annotation(x=nl.x, y=nl.capex_to_revenue, showarrow=False, xanchor="left", xshift=16, align="left",
                       font=dict(size=24, color=INK),
                       text=f"<b>Neoclouds {nl.capex_to_revenue:.1f}×</b><br>12 months to {ttm_month()}")
    fig.add_annotation(x=pk.x, y=pk.capex_to_revenue, showarrow=False, yanchor="bottom", yshift=14,
                       font=dict(size=24, color=INK), text=f"<b>Fibre builders</b> peak {pk.capex_to_revenue:.1f}× ({pk.period})")
    fig.update_xaxes(title=dict(text=f"Years from boom start (AI {AI_START} = 0 · telecom {TELECOM_START} = 0)",
                                font=dict(size=21), standoff=14), dtick=1, showgrid=False, tickfont=dict(size=20),
                     range=[-0.4, 6.4 if big else 6.9])
    fig.update_yaxes(tickvals=list(range(6)), ticktext=[f"{v}×" for v in range(6)], range=[0, ymax * 1.05],
                     tickfont=dict(size=20))
    _frame(fig, fmt,
           "The fragile end: neoclouds outspend the<br>telecom fibre builders at their peak" if big else
           "The fragile end: neoclouds<br>outspend the telecom fibre<br>builders at their peak",
           ("Capex ÷ revenue: CoreWeave and Nebius vs Level 3, Global Crossing, Williams, XO and other fibre<br>"
            "and CLEC builders. Unlike them, the neoclouds have positive EBITDA.") if big else
           ("Capex ÷ revenue: CoreWeave and Nebius vs Level 3,<br>Global Crossing, Williams, XO and other fibre<br>"
            "and CLEC builders. Unlike them, the neoclouds<br>have positive EBITDA."),
           note=f"Neoclouds' start-up year {AI_START} (13× on $0.2B of revenue) is left out.".replace("$", "&#36;"))
    return _save(fig, "fragile_end", fmt)


def build() -> list[Path]:
    return [card(fmt) for card in (cash_flow, bonds, fragile_end) for fmt in FORMATS]


if __name__ == "__main__":
    for p in build():
        print(p)
