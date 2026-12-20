"""Report figures. Each function writes PNG (static) + HTML (interactive) to report/figures/."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from acb.companies import COMPANIES, GROUP_ORDER
from acb.config import FIGURES, PROCESSED, REFERENCE, TTM_END, ttm_label, ttm_month
from acb.viz.theme import CATEGORICAL, GROUP_COLORS, LIGHT, NEUTRAL, SEQ_BLUE


def save(fig: go.Figure, name: str, width: int = 1100, height: int = 700) -> list[Path]:
    FIGURES.mkdir(parents=True, exist_ok=True)
    html, png = FIGURES / f"{name}.html", FIGURES / f"{name}.png"
    fig.write_html(html, include_plotlyjs="cdn", full_html=True)
    fig.write_image(png, width=width, height=height, scale=2)
    return [png, html]


STATUS_STYLE = {  # ordinal: none < annual < quarterly
    "Not in XBRL": (NEUTRAL, LIGHT["ink2"]),
    "Annual only": (SEQ_BLUE[250], LIGHT["ink"]),
    "Quarterly": (SEQ_BLUE[550], "#ffffff"),
}


def tag_availability_heatmap(stale_before: str = "2026-06-01") -> list[Path]:
    df = pd.read_csv(PROCESSED / "tag_availability.csv", parse_dates=["first_end", "last_end"])
    tickers = sorted(COMPANIES, key=lambda t: (GROUP_ORDER.index(COMPANIES[t][1]), list(COMPANIES).index(t)))
    concepts = list(dict.fromkeys(df["concept"]))
    df = df.set_index(["concept", "ticker"])
    code = {s: i for i, s in enumerate(STATUS_STYLE)}

    z, text, hover = [], [], []
    for c in concepts:
        zr, tr, hr = [], [], []
        for t in tickers:
            r = df.loc[(c, t)]
            zr.append(code[r.status])
            if r.status == "Not in XBRL":
                tr.append("–")
                hr.append(f"<b>{COMPANIES[t][0]} · {c}</b><br>No standard us-gaap tag in companyfacts")
            else:
                stale = r.status == "Quarterly" and r.last_end < pd.Timestamp(stale_before)
                tr.append(f"{r.first_end.year}{'*' if stale else ''}")
                hr.append(
                    f"<b>{COMPANIES[t][0]} · {c}</b><br>{r.status}, {r.first_end:%Y-%m} → {r.last_end:%Y-%m}"
                    f"<br>{r.n_facts} facts · forms {r.forms}<br>tags: {r.tags.replace('|', '<br>  ')}"
                )
        z.append(zr), text.append(tr), hover.append(hr)

    n = len(STATUS_STYLE)
    colorscale = []
    for i, (fill, _) in enumerate(STATUS_STYLE.values()):
        colorscale += [[i / n, fill], [(i + 1) / n, fill]]

    fig = go.Figure(
        go.Heatmap(
            z=z, x=[COMPANIES[t][0] for t in tickers], y=concepts, zmin=-0.5, zmax=n - 0.5,
            colorscale=colorscale, showscale=False, xgap=2, ygap=2,
            customdata=hover, hovertemplate="%{customdata}<extra></extra>",
        )
    )
    # Cell labels: first year with data; ink chosen per fill for contrast.
    for yi, c in enumerate(concepts):
        for xi, t in enumerate(tickers):
            fill, ink = list(STATUS_STYLE.values())[z[yi][xi]]
            fig.add_annotation(x=xi, y=yi, text=text[yi][xi], showarrow=False, font=dict(size=11, color=ink))
    # Legend via invisible marker traces (identity never colour-alone: cells also carry text).
    for status, (fill, _) in STATUS_STYLE.items():
        fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", name=status,
                                 marker=dict(size=14, symbol="square", color=fill)))
    # Group labels above the columns.
    for g in GROUP_ORDER:
        idx = [i for i, t in enumerate(tickers) if COMPANIES[t][1] == g]
        fig.add_annotation(x=(idx[0] + idx[-1]) / 2, y=1.0, yref="paper", yanchor="bottom", text=g,
                           showarrow=False, font=dict(size=12, color=LIGHT["ink2"]))
    fig.update_layout(
        title=dict(text="Which numbers can be pulled straight from SEC XBRL?"
                        "<br><sup>Standard us-gaap tags by company and concept. Cell = first year with data;"
                        " * = quarterly series with no data after 2026-Q1 (tag changed or SEC API gap)</sup>"),
        xaxis=dict(side="bottom", showgrid=False, tickangle=-30),
        yaxis=dict(autorange="reversed", showgrid=False),
        legend=dict(orientation="h", x=0, y=-0.18, title=None),
        margin=dict(l=200, r=20, t=110, b=110),
        plot_bgcolor=LIGHT["surface"],
    )
    return save(fig, "p02_tag_availability", width=1200, height=760)


# Chart 2: the AI build-out buyers. Chips/servers and Apple are excluded: their capex is not
# AI-infrastructure spending, and including suppliers would double-count the build-out.
CAPEX_SERIES = [  # (label, tickers) in fixed categorical-slot order; colour follows the entity
    ("Microsoft", ["MSFT"]), ("Alphabet", ["GOOGL"]), ("Amazon", ["AMZN"]), ("Meta", ["META"]),
    ("Oracle", ["ORCL"]), ("Neoclouds (CoreWeave, Nebius)", ["CRWV", "NBIS"]),
    ("DC landlords (Equinix, Digital Realty)", ["EQIX", "DLR"]),
]


def capex_stacked(since: str = "2015Q1") -> list[Path]:
    q = pd.read_parquet(PROCESSED / "panel_quarterly.parquet")
    q = q[(q.concept == "capex") & (q.cal_period >= since)]
    periods = sorted(q.cal_period.unique())
    table = pd.DataFrame(index=periods)
    for label, tickers in CAPEX_SERIES:
        table[label] = q[q.ticker.isin(tickers)].groupby("cal_period").value_musd.sum().reindex(periods) / 1e3
    table = table.fillna(0).round(2)
    table["Total"] = table.sum(axis=1).round(2)
    table.index.name = "calendar_quarter"
    FIGURES.mkdir(parents=True, exist_ok=True)
    table.to_csv(FIGURES / "p05_capex_quarterly.csv")  # table view (contrast relief + accessibility)

    fig = go.Figure()
    for i, (label, _) in enumerate(CAPEX_SERIES):
        fig.add_trace(go.Bar(
            x=periods, y=table[label], name=label, marker=dict(color=CATEGORICAL[i], line=dict(width=1, color=LIGHT["surface"])),
            customdata=table["Total"], hovertemplate=f"<b>{label}</b><br>%{{x}}: &#36;%{{y:.1f}}B"
                                                     "<br>All buyers: &#36;%{customdata:.1f}B<extra></extra>",
        ))
    # Direct labels at the right edge for the five hyperscalers (large segments).
    last = table.iloc[-1]
    cum = 0.0
    for label, _ in CAPEX_SERIES:
        h = last[label]
        if h >= 8:
            fig.add_annotation(x=periods[-1], y=cum + h / 2, text=label.split(" (")[0], xanchor="left", xshift=14,
                               showarrow=False, font=dict(size=11, color=LIGHT["ink2"]))
        cum += h
    fig.add_annotation(x=periods[-1], y=last["Total"], text=f"<b>&#36;{last['Total']:.0f}B</b> in {periods[-1]}",
                       yanchor="bottom", xanchor="right", yshift=6, showarrow=False,
                       font=dict(size=12, color=LIGHT["ink"]))
    first_year = table.loc[[p for p in periods if p.startswith(periods[0][:4])], "Total"].sum()
    fig.update_layout(
        barmode="stack", bargap=0.18,
        title=dict(text="Quarterly capital spending by the AI build-out's buyers"
                        "<br><sup>Purchases of property &amp; equipment, US&#36; billions per calendar quarter."
                        " Excludes finance leases. Hyperscaler totals include non-AI capex (e.g. Amazon warehouses)."
                        f" Full-year {periods[0][:4]}: &#36;{first_year:.0f}B.</sup>"),
        yaxis=dict(title="US&#36; billions per quarter", rangemode="tozero"),
        xaxis=dict(tickmode="array", tickvals=[p for p in periods if p.endswith("Q1")],
                   ticktext=[p[:4] for p in periods if p.endswith("Q1")], showgrid=False),
        legend=dict(orientation="h", x=0, y=1.0, yanchor="bottom", traceorder="normal"),
        margin=dict(l=70, r=110, t=140, b=90),
    )
    fig.add_annotation(text="Source: SEC EDGAR XBRL filings; Nebius from 6-K filings (hand-extracted, cited)."
                            " Calendar quarter = quarter containing the fiscal period's midpoint.",
                       xref="paper", yref="paper", x=0, y=-0.1, yanchor="top", showarrow=False, xanchor="left",
                       font=dict(size=10, color=LIGHT["ink2"]))
    return save(fig, "p05_capex_quarterly", width=1200, height=680)


MACRO_LINES = [  # (column, label) -> categorical slots 1-3 (validated all-pairs)
    ("computers_and_peripherals", "Computers & peripherals"),
    ("communication_equipment", "Communication equipment"),
    ("software", "Software"),
]


def macro_context() -> list[Path]:
    m = pd.read_csv(PROCESSED / "macro_quarterly.csv")
    m["date"] = pd.PeriodIndex(m["quarter"], freq="Q").to_timestamp(how="end").normalize()
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.12, row_heights=[0.6, 0.4],
                        subplot_titles=("US private investment by type, % of GDP",
                                        "US private data-centre construction, US&#36; billions (annual rate)"))
    for i, (col, label) in enumerate(MACRO_LINES):
        pct = m[col] / m["gdp"] * 100
        fig.add_trace(go.Scatter(x=m["date"], y=pct, name=label, mode="lines",
                                 line=dict(color=CATEGORICAL[i], width=2),
                                 hovertemplate=f"<b>{label}</b><br>%{{x|%Y Q%q}}: %{{y:.2f}}% of GDP<extra></extra>"),
                      row=1, col=1)
        fig.add_annotation(x=m["date"].iloc[-1], y=pct.iloc[-1], text=label, xanchor="left", xshift=6,
                           showarrow=False, font=dict(size=11, color=LIGHT["ink2"]), row=1, col=1)
    # Like-for-like total (P23 review): computers + communication equipment, the comparison the text makes.
    tot = (m["computers_and_peripherals"] + m["communication_equipment"]) / m["gdp"] * 100
    fig.add_trace(go.Scatter(x=m["date"], y=tot, name="Computers + communication", mode="lines",
                             line=dict(color=LIGHT["ink"], width=2.5, dash="dot"),
                             hovertemplate="<b>Computers + communication</b><br>%{x|%Y Q%q}: %{y:.2f}% of GDP"
                                           "<extra></extra>"),
                  row=1, col=1)
    fig.add_annotation(x=m["date"].iloc[-1], y=tot.iloc[-1], text="Computers + communication", xanchor="left",
                       xshift=6, showarrow=False, font=dict(size=11, color=LIGHT["ink"]), row=1, col=1)
    dc = m.dropna(subset=["data_center_construction"])
    fig.add_trace(go.Scatter(x=dc["date"], y=dc["data_center_construction"], name="Data-centre construction",
                             mode="lines", line=dict(color=CATEGORICAL[6], width=2), fill="tozeroy",
                             fillcolor="rgba(106,76,226,0.12)",
                             hovertemplate="<b>Data-centre construction</b><br>%{x|%Y Q%q}: &#36;%{y:.1f}B<extra></extra>"),
                  row=2, col=1)
    fig.add_annotation(x=dc["date"].iloc[-1], y=dc["data_center_construction"].iloc[-1],
                       text=f"&#36;{dc['data_center_construction'].iloc[-1]:.0f}B", xanchor="left", xshift=6,
                       showarrow=False, font=dict(size=11, color=LIGHT["ink"]), row=2, col=1)
    for row in (1, 2):  # telecom boom band
        fig.add_vrect(x0="1996-01-01", x1="2001-12-31", fillcolor=NEUTRAL, opacity=0.6, line_width=0,
                      layer="below", row=row, col=1)
    fig.add_annotation(x="1999-01-01", y=1.0, yref="y domain", text="Telecom boom 1996–2001", showarrow=False,
                       yanchor="bottom", font=dict(size=11, color=LIGHT["ink2"]), row=1, col=1)
    fig.update_xaxes(range=["1995-01-01", (m["date"].iloc[-1] + pd.Timedelta(days=200)).strftime("%Y-%m-%d")])
    fig.update_yaxes(ticksuffix="%", rangemode="tozero", row=1, col=1)
    fig.update_yaxes(rangemode="tozero", row=2, col=1)
    fig.update_layout(
        title=dict(text="Computers and communication gear together are back to about their 2000 share of GDP"
                        "<br><sup>2.22% in Q3 2026 vs 2.24% in Q4 2000, now led by computers rather than communication equipment."
                        "<br>Quarterly, seasonally adjusted annual rates. Data-centre construction is reported from 2014.</sup>"),
        showlegend=False,  # every series is direct-labelled; panel B's single series is named by its title
        margin=dict(l=70, r=200, t=150, b=80), height=790,
    )
    fig.add_annotation(text="Sources: BEA NIPA (Table 5.3.5 and underlying detail), U.S. Census Bureau C30 construction "
                            "spending. Pulled from the agencies directly.",
                       xref="paper", yref="paper", x=0, y=-0.08, yanchor="top", showarrow=False, xanchor="left",
                       font=dict(size=10, color=LIGHT["ink2"]))
    return save(fig, "p07_macro_context", width=1200, height=790)

BUILDERS = ["MSFT", "GOOGL", "AMZN", "META", "ORCL", "CRWV", "EQIX", "DLR"]  # firms whose commitments are own build-out
COMMIT_TYPES = [  # stacked in this order; one hue, dark -> light (the types are parts of one total)
    ("leases_not_commenced", "Leases signed, not yet started", SEQ_BLUE[650]),
    ("purchase_commitments", "Purchase commitments", SEQ_BLUE[400]),
    ("construction_commitments", "Construction / equipment commitments", SEQ_BLUE[200]),
]


def commitments_vs_capex() -> list[Path]:
    from acb.config import REFERENCE
    w = pd.read_csv(REFERENCE / "commitments_latest.csv").set_index("ticker").loc[BUILDERS]
    w = w.sort_values("off_balance_commitments")
    names = [COMPANIES[t][0] for t in w.index]
    table = pd.DataFrame({"company": names, "as_of": w.as_of.values})
    for col, label, _ in COMMIT_TYPES:
        table[label + " (US$B)"] = (w[col] / 1e3).round(1).values
    table["Off-balance-sheet total (US$B)"] = (w.off_balance_commitments / 1e3).round(1).values
    table["Capex, last 12 months incl. finance leases (US$B)"] = (w.capex_incl_leases_ttm / 1e3).round(1).values
    table["Commitments ÷ capex"] = w.commitments_to_capex.values
    table.iloc[::-1].to_csv(FIGURES / "p10_commitments_vs_capex.csv", index=False)

    fig = go.Figure()
    for col, label, color in COMMIT_TYPES:
        v = w[col].fillna(0) / 1e3
        fig.add_trace(go.Bar(
            y=names, x=v, orientation="h", name=label,
            marker=dict(color=color, line=dict(width=1, color=LIGHT["surface"])),
            customdata=w["as_of"], hovertemplate=f"<b>%{{y}}</b><br>{label}: &#36;%{{x:,.1f}}B"
                                                 "<br>as of %{customdata}<extra></extra>"))
    capex = w.capex_incl_leases_ttm / 1e3
    fig.add_trace(go.Scatter(
        y=names, x=capex, mode="markers", name="Capex, last 12 months",
        marker=dict(symbol="line-ns", size=22, line=dict(width=3, color=LIGHT["ink"])),
        hovertemplate="<b>%{y}</b><br>Capex in the last 12 months (incl. finance leases): &#36;%{x:,.1f}B<extra></extra>"))
    for name, tot, ratio in zip(names, w.off_balance_commitments / 1e3, w.commitments_to_capex):
        fig.add_annotation(y=name, x=tot, text=f"&#36;{tot:,.0f}B · <b>{ratio:.1f}×</b> a year of capex",
                           xanchor="left", xshift=8, showarrow=False, font=dict(size=11, color=LIGHT["ink"]))
    fig.update_layout(
        barmode="stack", bargap=0.35,
        title=dict(text="Commitments signed but not yet on the balance sheet: about 1× a year of capex at the landlords,"
                        " 7–8× at Alphabet and Meta"
                        "<br><sup>Latest filing (Sep 2026 for most; Oracle Aug 2026). US&#36; billions, undiscounted."
                        " Tick = capex in the last 12 months incl. finance-lease assets taken on.</sup>"),
        xaxis=dict(rangemode="tozero", range=[0, w.off_balance_commitments.max() / 1e3 * 1.32], tickprefix="&#36;",
                   ticksuffix="B"),
        yaxis=dict(showgrid=False),
        legend=dict(orientation="h", x=0, y=1.0, yanchor="bottom", traceorder="normal"),
        margin=dict(l=110, r=40, t=140, b=110),
    )
    fig.add_annotation(
        text="Each figure is the company's own total as printed in its 10-K/10-Q (data/reference/commitments.csv cites the"
             " sentence). Microsoft discloses no purchase-commitment total. Definitions differ: Alphabet's and Meta's"
             "<br>purchase commitments include cloud-capacity and energy contracts; Amazon splits property &amp; equipment"
             " from other purchase obligations (from Q3 2026); landlords' figures are construction contracts only.",
        xref="paper", yref="paper", x=0, y=-0.1, yanchor="top", showarrow=False, xanchor="left", align="left",
        font=dict(size=10, color=LIGHT["ink2"]))
    return save(fig, "p10_commitments_vs_capex", width=1200, height=680)


LEASE_SERIES = [("MSFT", 0), ("GOOGL", 1), ("AMZN", 2), ("META", 3), ("ORCL", 4), ("CRWV", 5)]  # entity colour slots


def leases_not_commenced(since: str = "2019-01-01") -> list[Path]:
    from acb.config import REFERENCE
    d = pd.read_csv(REFERENCE / "commitments.csv", parse_dates=["period_end"])
    d = d[(d.item == "leases_not_commenced") & (d.period_end >= since)]
    table = d.pivot_table(index="period_end", columns="ticker", values="value_musd")[[t for t, _ in LEASE_SERIES]] / 1e3
    table.round(1).rename(columns=lambda t: COMPANIES[t][0] + " (US$B)").to_csv(
        FIGURES / "p10_leases_not_commenced.csv", date_format="%Y-%m-%d")

    fig = go.Figure()
    ends = []
    for t, slot in LEASE_SERIES:
        s = table[t].dropna()
        name = COMPANIES[t][0]
        fig.add_trace(go.Scatter(x=s.index, y=s.values, name=name, mode="lines+markers",
                                 line=dict(color=CATEGORICAL[slot], width=2),
                                 marker=dict(size=8, line=dict(width=2, color=LIGHT["surface"])),
                                 hovertemplate=f"<b>{name}</b><br>%{{x|%b %Y}}: &#36;%{{y:,.1f}}B<extra></extra>"))
        ends.append([s.values[-1], s.index[-1], name])
    # Direct end labels, nudged apart so they don't collide.
    ends.sort(key=lambda e: e[0])
    gap, prev = table.max().max() * 0.045, None
    for v, _, name in ends:
        y = v if prev is None else max(v, prev + gap)
        prev = y
        fig.add_annotation(x=table.index.max(), y=y, text=f"{name} &#36;{v:,.0f}B", xanchor="left", xshift=12,
                           showarrow=False, font=dict(size=11, color=LIGHT["ink"]))
    # Headline growth: the four hyperscalers that disclose throughout, latest vs two years earlier.
    big4 = table[["MSFT", "GOOGL", "AMZN", "META"]].dropna()
    now, then = big4.index.max(), big4.index.max() - pd.DateOffset(years=2)
    v_now, v_then = big4.loc[now].sum(), big4.loc[big4.index <= then].iloc[-1].sum()
    v_all = sum(e[0] for e in ends)
    fig.update_layout(
        title=dict(text=f"Leases signed but not yet started: Microsoft, Alphabet, Amazon and Meta went from "
                        f"&#36;{v_then:,.0f}B to &#36;{v_now:,.0f}B in two years ({v_now / v_then:.0f}×)"
                        "<br><sup>Future lease payments (undiscounted) for leases signed but not yet commenced, so not yet"
                        " on the balance sheet. US&#36; billions, at each quarter-end filing."
                        f" All six companies shown: &#36;{v_all / 1e3:,.2f} trillion.</sup>"),
        yaxis=dict(title="US&#36; billions", rangemode="tozero"),
        xaxis=dict(showgrid=False, range=[pd.Timestamp(since), table.index.max() + pd.Timedelta(days=330)]),
        legend=dict(orientation="h", x=0, y=1.0, yanchor="bottom"),
        margin=dict(l=70, r=40, t=140, b=90),
    )
    fig.add_annotation(
        text="Source: each company's 10-K/10-Q lease note (Amazon: commitments table; Oracle: \"additional lease commitments\")."
             "<br>Where a company splits the figure (operating + finance, or short- + long-term leases) the parts are added."
             " Oracle from 2025; CoreWeave from its 2025 IPO.",
        xref="paper", yref="paper", x=0, y=-0.1, yanchor="top", showarrow=False, xanchor="left", align="left",
        font=dict(size=10, color=LIGHT["ink2"]))
    return save(fig, "p10_leases_not_commenced", width=1200, height=680)


DEAL_TYPES = [  # fixed categorical slot order
    ("compute_contract", "Compute / cloud contract"),
    ("equity_investment", "Equity investment"),
    ("chip_supply_with_warrant", "Chip supply paid partly in supplier stock (warrant)"),
    ("jv_spv", "Joint venture / special-purpose vehicle"),
    ("vendor_financing", "Vendor financing / guarantee / backstop"),
]
NODE_ALIAS = {"xAI (via SPV)": "xAI", "Blue Owl-led investors": "DC JV investors\n(Blue Owl etc.)",
              "JV investors": "DC JV investors\n(Blue Owl etc.)", "Financial partners": "Broadcom XPV\nfinanciers",
              "SoftBank, OpenAI, Oracle, MGX": "Stargate\n(SoftBank, OpenAI,\nOracle, MGX)",
              "Cloud providers": "Cloud providers\n(Nvidia rent-back)",
              "Other suppliers (IPO placement)": "Other suppliers\n(Anthropic IPO)"}
NODE_POS = {  # labs in the middle; buyers/clouds left, chips right, neoclouds bottom, financiers top
    "OpenAI": (0.0, 0.18), "Anthropic": (0.05, -0.42), "xAI": (0.55, 0.62),
    "Microsoft": (-1.0, 0.45), "Amazon": (-1.05, -0.1), "Alphabet": (-0.85, -0.62), "Oracle": (-0.55, 0.9),
    "Meta": (-0.35, -1.0),
    "CoreWeave": (0.35, -1.05), "Nebius": (-0.05, -1.25), "IREN": (-1.15, -0.95),
    "Nvidia": (1.05, 0.25), "AMD": (0.95, -0.4), "Broadcom": (0.85, 0.85), "Intel": (1.35, 0.7),
    "Stargate\n(SoftBank, OpenAI,\nOracle, MGX)": (0.0, 1.2), "DC JV investors\n(Blue Owl etc.)": (-1.15, -1.35),
    "Broadcom XPV\nfinanciers": (1.3, 1.2), "Cloud providers\n(Nvidia rent-back)": (1.35, -0.85),
    "Nscale": (1.05, -1.2), "Lambda": (0.6, -1.45), "Other suppliers\n(Anthropic IPO)": (1.4, -0.2),
}


def _curve(p0, p1, bend=0.18, n=30):
    """Quadratic Bezier from p0 to p1 bending to the left of travel, so A->B and B->A separate."""
    import numpy as np
    (x0, y0), (x1, y1) = p0, p1
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    dx, dy = x1 - x0, y1 - y0
    cx, cy = mx - dy * bend, my + dx * bend
    t = np.linspace(0, 1, n)
    xs = (1 - t) ** 2 * x0 + 2 * (1 - t) * t * cx + t ** 2 * x1
    ys = (1 - t) ** 2 * y0 + 2 * (1 - t) * t * cy + t ** 2 * y1
    return xs, ys


def deal_network() -> list[Path]:
    import numpy as np

    from acb.config import REFERENCE
    d = pd.read_csv(REFERENCE / "deals.csv")
    d = d[d.id != "NVDA-OPENAI-LOI"]  # superseded by the 2026 equity investment (kept in deals.csv)
    d["src"] = d.payer.map(lambda x: NODE_ALIAS.get(x, x))
    d["dst"] = d.payee.map(lambda x: NODE_ALIAS.get(x, x))
    edges = (d.groupby(["src", "dst", "deal_type", "disclosure"], sort=False)
             .agg(size=("size_musd", lambda v: v.sum(min_count=1)), n=("id", "size"),
                  detail=("id", lambda v: list(v))).reset_index())
    by_id = d.set_index("id")
    table = edges.assign(size_usd_bn=(edges["size"] / 1e3).round(1)).drop(columns=["size"])
    table.to_csv(FIGURES / "p11_deal_network_edges.csv", index=False)

    fig = go.Figure()
    slot = {t: i for i, (t, _) in enumerate(DEAL_TYPES)}
    label = dict(DEAL_TYPES)
    pair_count: dict[frozenset, int] = {}
    plans = set(d.loc[d.size_basis == "plan", "src"] + "|" + d.loc[d.size_basis == "plan", "dst"])
    for e in edges.itertuples():
        p0, p1 = NODE_POS[e.src], NODE_POS[e.dst]
        k = pair_count.get(frozenset((e.src, e.dst)), 0)
        pair_count[frozenset((e.src, e.dst))] = k + 1
        xs, ys = _curve(p0, p1, bend=0.18 + 0.14 * k)  # parallel deals between one pair fan out
        undisclosed = pd.isna(e.size) or f"{e.src}|{e.dst}" in plans  # plans are not contracts: thin line
        width = 1.5 if undisclosed else 1.2 + 9 * np.sqrt(e.size / 400_000)
        dash = "dot" if undisclosed else ("dash" if e.disclosure == "reported" else "solid")
        color = CATEGORICAL[slot[e.deal_type]]
        lines = []
        for i in e.detail:
            r = by_id.loc[i]
            size = "size not disclosed" if pd.isna(r.size_musd) else f"&#36;{r.size_musd / 1e3:,.1f}B ({r.size_basis})"
            lines.append(f"{r.date} · {size}<br>  {r.structure[:90]}")
        hover = (f"<b>{e.src.replace(chr(10), ' ')} → {e.dst.replace(chr(10), ' ')}</b><br>{label[e.deal_type]} · "
                 f"{e.disclosure}<br>" + "<br>".join(lines))
        fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", line=dict(color=color, width=width, dash=dash),
                                 opacity=0.8, hoverinfo="skip", legendgroup=e.deal_type, showlegend=False,
                                 name=label[e.deal_type]))
        # hover target at the curve midpoint, bigger than the line
        fig.add_trace(go.Scatter(x=[xs[15]], y=[ys[15]], mode="markers", marker=dict(size=14, color=color, opacity=0.01),
                                 hovertext=hover, hoverinfo="text", showlegend=False, legendgroup=e.deal_type))
        # arrowhead near the payee: money flows payer -> payee
        fig.add_annotation(x=xs[-4], y=ys[-4], ax=xs[-8], ay=ys[-8], xref="x", yref="y", axref="x", ayref="y",
                           showarrow=True, arrowhead=2, arrowsize=1, arrowwidth=max(1.2, min(width, 4)),
                           arrowcolor=color, text="")
    # Colour key (solid swatches, independent of each edge's line style)
    for t, name in DEAL_TYPES:
        fig.add_trace(go.Scatter(x=[None], y=[None], mode="lines", line=dict(color=CATEGORICAL[slot[t]], width=4),
                                 name=name, legendgroup=t, legendrank=slot[t]))
    # Line-style key
    for name, dash in (("Disclosed in a filing", "solid"), ("Reported (announcement / media)", "dash"),
                       ("Size not disclosed", "dot")):
        fig.add_trace(go.Scatter(x=[None], y=[None], mode="lines", line=dict(color=LIGHT["ink2"], width=2, dash=dash),
                                 name=name, legendgroup="style", legendrank=100))
    # Nodes: size by total deal value touching the node
    tot = pd.concat([d[["src", "size_musd"]].rename(columns={"src": "node"}),
                     d[["dst", "size_musd"]].rename(columns={"dst": "node"})]).groupby("node").size_musd.sum()
    names = list(NODE_POS)
    xs = [NODE_POS[n][0] for n in names]
    ys = [NODE_POS[n][1] for n in names]
    sizes = [14 + 30 * np.sqrt(tot.get(n, 0) / tot.max()) for n in names]
    fig.add_trace(go.Scatter(
        x=xs, y=ys, mode="markers+text", text=[f"<b>{n}</b>".replace("\n", "<br>") for n in names],
        textposition="top center", textfont=dict(size=12, color=LIGHT["ink"]),
        marker=dict(size=sizes, color=LIGHT["ink2"], line=dict(width=2, color=LIGHT["surface"])),
        hovertext=[f"<b>{n.replace(chr(10), ' ')}</b><br>Deals touching this party: &#36;{tot.get(n, 0) / 1e3:,.0f}B"
                   " (disclosed sizes)" for n in names], hoverinfo="text", showlegend=False))
    openai_out = d[(d.payer == "OpenAI")].size_musd.sum() / 1e3
    anthropic_out = d[(d.payer == "Anthropic")].size_musd.sum() / 1e3
    fig.update_layout(
        title=dict(text=f"Who pays whom in the AI build-out: OpenAI has committed about &#36;{openai_out:,.0f}B to its"
                        f" compute suppliers, and Anthropic about &#36;{anthropic_out:,.0f}B"
                        "<br><sup>Arrows point from the party paying (or investing, or guaranteeing) to the party"
                        " receiving. Line width = deal size. Major deals 2023–2026; hover for terms and sources.</sup>"),
        xaxis=dict(visible=False, range=[-1.6, 1.75]), yaxis=dict(visible=False, range=[-1.55, 1.45], scaleanchor="x"),
        legend=dict(orientation="v", x=1.0, y=1.0, xanchor="left", tracegroupgap=6),
        margin=dict(l=20, r=300, t=110, b=70), hoverlabel=dict(align="left"),
    )
    fig.add_annotation(
        text="Sources: data/reference/deals.csv. Solid = figure in a 10-K/10-Q/20-F/6-K or prospectus (quote verified); dashed = company"
             " announcement or media report; dotted = size not disclosed, or a plan rather than a contract (Stargate,"
             "<br>&#36;500B over four years). 'Up to' amounts drawn at stated value. Not shown: Nvidia's 2025 &#36;100B letter"
             " of intent to OpenAI, superseded by the &#36;30B equity investment (2026); it remains in deals.csv.",
        xref="paper", yref="paper", x=0, y=-0.03, yanchor="top", showarrow=False, xanchor="left", align="left",
        font=dict(size=10, color=LIGHT["ink2"]))
    return save(fig, "p11_deal_network", width=1400, height=1000)


BUILDERS_P12 = [("MSFT", "Microsoft", 0), ("GOOGL", "Alphabet", 1), ("AMZN", "Amazon", 2), ("META", "Meta", 3),
                ("ORCL", "Oracle", 4), ("NEO", "Neoclouds (CoreWeave, Nebius)", 5)]  # entity colour slots


def _neo(t: str) -> str:
    return "NEO" if t in ("CRWV", "NBIS") else t


def bonds_and_leases(since: int = 2015) -> list[Path]:
    """Chart 6: bonds issued per year (top) and leases signed but not yet commenced (bottom), same companies."""
    from acb.config import REFERENCE
    b = pd.read_csv(REFERENCE / "bond_issues.csv")
    b = b[b["year"] >= since].assign(who=lambda d: d["ticker"].map(_neo))
    last_issue = pd.to_datetime(b["issued"]).max()
    bonds = b.pivot_table(index="year", columns="who", values="principal_musd", aggfunc="sum").reindex(
        range(since, last_issue.year + 1)).fillna(0) / 1e3
    c = pd.read_csv(REFERENCE / "commitments.csv", parse_dates=["period_end"])
    c = c[c["item"] == "leases_not_commenced"].assign(who=lambda d: d["ticker"].map(_neo), year=lambda d: d.period_end.dt.year)
    c = c.sort_values("period_end").groupby(["ticker", "year"]).tail(1)  # last disclosure in each year
    leases = c.pivot_table(index="year", columns="who", values="value_musd", aggfunc="sum").reindex(
        range(since, last_issue.year + 1)) / 1e3
    last_lease = c["period_end"].max()
    who = [w for w, _, _ in BUILDERS_P12]
    bonds, leases = bonds.reindex(columns=who).fillna(0), leases.reindex(columns=who)
    out = pd.concat({"bonds_issued_usd_bn": bonds, "leases_not_commenced_usd_bn": leases}, axis=1).round(1)
    out.to_csv(FIGURES / "p12_bonds_and_leases.csv")

    labels = [str(y) for y in bonds.index]
    labels[-1] = f"{bonds.index[-1]} (to {last_issue:%b})"
    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.12,
                        subplot_titles=("Bonds issued in the year (US&#36; billions)",
                                        (f"Leases signed but not yet commenced, last disclosure in the year (US&#36; billions;"
                                        f" {last_lease.year}: {last_lease:%b})")))
    for w, name, slot in BUILDERS_P12:
        for row, tab, unit in ((1, bonds, "issued"), (2, leases, "of leases not yet started")):
            fig.add_trace(go.Bar(x=labels, y=[None if pd.isna(v) else float(v) for v in tab[w]], name=name, legendgroup=w, showlegend=row == 1,
                                 marker=dict(color=CATEGORICAL[slot], line=dict(color=LIGHT["surface"], width=1)),
                                 hovertemplate=f"<b>{name}</b><br>%{{x}}: &#36;%{{y:,.1f}}B {unit}<extra></extra>"),
                          row=row, col=1)
    tb = bonds.sum(axis=1)
    tl = leases.sum(axis=1, min_count=1)
    for i, y in enumerate(bonds.index):
        if tb[y] >= 20:
            fig.add_annotation(x=i, y=tb[y], text=f"&#36;{tb[y]:,.0f}B", yshift=10, showarrow=False,
                               font=dict(size=11, color=LIGHT["ink"]), row=1, col=1)
        if pd.notna(tl[y]) and tl[y] >= 50:
            fig.add_annotation(x=i, y=tl[y], text=f"&#36;{tl[y]:,.0f}B", yshift=10, showarrow=False,
                               font=dict(size=11, color=LIGHT["ink"]), row=2, col=1)
    y0, y1 = bonds.index[-1] - 1, bonds.index[-1]
    pre = tb.loc[since:2024].mean()
    fig.update_layout(
        barmode="stack", bargap=0.25,
        title=dict(text=f"The builders borrowed &#36;{tb[y1]:,.0f}B in bonds in {y1} so far, up from &#36;{tb[y0]:,.0f}B in {y0}"
                        f" and about &#36;{pre:,.0f}B a year in {since}–2024"
                        "<br><sup>Bond issues by the five hyperscalers and the two listed neoclouds, and the leases they have signed"
                        " that have not started yet (also off the balance sheet).</sup>",
                   yref="container", y=0.98, yanchor="top"),
        legend=dict(orientation="h", x=0, y=1.07, yanchor="bottom", traceorder="normal"),
        margin=dict(l=70, r=30, t=170, b=110),
    )
    fig.update_yaxes(rangemode="tozero", title_text=None)
    fig.update_xaxes(showgrid=False, type="category")
    for a in fig.layout.annotations[:2]:
        a.update(x=0, xanchor="left", font=dict(size=13, color=LIGHT["ink2"]))
    fig.add_annotation(
        text="Sources: bonds from each issuer's final prospectus supplement (424B2/424B5) cover page or 8-K (Item 2.03; Rule 144A"
             " issues and converts), Nebius from its 6-K reports;<br>non-dollar issues at the ECB reference rate on the issue"
             " date. Leases from the 10-K/10-Q lease notes (P10); Oracle from 2025, CoreWeave from its 2025 IPO."
             " Loans (e.g. CoreWeave's GPU-backed term loans) not included.",
        xref="paper", yref="paper", x=0, y=-0.1, yanchor="top", xanchor="left", align="left", showarrow=False,
        font=dict(size=10, color=LIGHT["ink2"]))
    return save(fig, "p12_bonds_and_leases", width=1200, height=820)


HYPERSCALERS = ["MSFT", "GOOGL", "AMZN", "META", "ORCL"]


def funding_gap(since: int = 2015) -> list[Path]:
    """Five hyperscalers combined: operating cash flow vs capex (incl. finance leases), and bonds issued."""
    from acb.config import REFERENCE
    f = pd.read_csv(PROCESSED / "funding_annual.csv")
    f = f[f["ticker"].isin(HYPERSCALERS) & (f["cal_year"] >= since)]
    nq = f.groupby("cal_year")["n_quarters"].min()
    last = int(nq.index.max())
    full = nq[nq == 4].index
    g = f[f["cal_year"].isin(full)].groupby("cal_year")[["ocf", "capex_incl_leases"]].sum() / 1e3
    b = pd.read_csv(REFERENCE / "bond_issues.csv")
    b = b[b["ticker"].isin(HYPERSCALERS)]
    g["bonds"] = b.groupby("year")["principal_musd"].sum().reindex(g.index).fillna(0) / 1e3
    # The current year is partial: show the trailing twelve months to the latest quarter instead.
    q = pd.read_parquet(PROCESSED / "panel_quarterly.parquet")
    q = q[q["ticker"].isin(HYPERSCALERS) & q["concept"].isin(["ocf", "capex", "fin_lease_rou_added"])]
    q["qi"] = q["cal_year"] * 4 + q["cal_quarter"] - 1
    end_qi = last * 4 + int(nq[last]) - 1
    t = q[q["qi"].between(end_qi - 3, end_qi)].groupby("concept")["value_musd"].sum() / 1e3
    end = pd.Timestamp(year=last, month=int(nq[last]) * 3, day=1) + pd.offsets.MonthEnd(0)
    start = end - pd.DateOffset(years=1)
    bt = b[(pd.to_datetime(b["issued"]) > start) & (pd.to_datetime(b["issued"]) <= end)]["principal_musd"].sum() / 1e3
    ttm_label = f"12 months to {end:%b %Y}"
    g.loc[ttm_label] = [t["ocf"], t["capex"] + t.get("fin_lease_rou_added", 0), bt]
    g["capex_to_ocf"] = g["capex_incl_leases"] / g["ocf"]
    g.round(3).rename(columns=lambda c: c + ("" if c == "capex_to_ocf" else "_usd_bn")).to_csv(
        FIGURES / "p12_funding_gap.csv", index_label="period")
    labels = [str(y) for y in g.index]
    labels[-1] = f"12 months<br>to {end:%b %Y}"

    fig = go.Figure()
    fig.add_trace(go.Bar(x=labels, y=g["bonds"], name="Bonds issued", marker=dict(color=SEQ_BLUE[250]),
                         hovertemplate="%{x}: &#36;%{y:,.0f}B of bonds<extra></extra>"))
    fig.add_trace(go.Scatter(x=labels, y=g["ocf"], name="Operating cash flow", mode="lines+markers",
                             line=dict(color=CATEGORICAL[6], width=2),
                             marker=dict(size=8, line=dict(width=2, color=LIGHT["surface"])),
                             hovertemplate="%{x}: operating cash flow &#36;%{y:,.0f}B<extra></extra>"))
    fig.add_trace(go.Scatter(x=labels, y=g["capex_incl_leases"], name="Capex incl. finance leases", mode="lines+markers",
                             line=dict(color=CATEGORICAL[7], width=2),
                             marker=dict(size=8, line=dict(width=2, color=LIGHT["surface"])),
                             hovertemplate="%{x}: capex incl. finance leases &#36;%{y:,.0f}B<extra></extra>"))
    lk = g.index[-1]
    for col, name in (("ocf", "Operating cash flow"), ("capex_incl_leases", "Capex")):
        up = g.loc[lk, col] >= g.loc[lk, "ocf" if col == "capex_incl_leases" else "capex_incl_leases"]
        fig.add_annotation(x=labels[-1], y=g.loc[lk, col], text=f"{name} &#36;{g.loc[lk, col]:,.0f}B",
                           xanchor="left", xshift=14, yshift=10 if up else -10, showarrow=False,
                           font=dict(size=11, color=LIGHT["ink"]))
    r_prev, r_last = g.loc[full.max(), "capex_to_ocf"], g.loc[lk, "capex_to_ocf"]
    fig.update_layout(
        title=dict(text=f"Hyperscaler capex rose to {r_last:.0%} of operating cash flow in the 12 months to {end:%b %Y}"
                        f" (up from {r_prev:.0%} in {full.max()}), and bond issuance rose to &#36;{g.loc[lk, 'bonds']:,.0f}B"
                        f"<br><sup>Microsoft, Alphabet, Amazon, Meta and Oracle combined, calendar years; US&#36; billions."
                        f" The last point is the trailing 12 months (it overlaps {full.max()} by one quarter).</sup>"),
        yaxis=dict(title="US&#36; billions", rangemode="tozero"),
        xaxis=dict(showgrid=False, type="category"),
        legend=dict(orientation="h", x=0, y=1.0, yanchor="bottom"),
        margin=dict(l=70, r=150, t=130, b=90),
    )
    fig.add_annotation(
        text="Sources: operating cash flow, capex and finance-lease assets taken on from 10-K/10-Q XBRL (panel_quarterly);"
             " bonds from prospectus supplements and 8-Ks (bond_issues.csv).<br>Fiscal quarters mapped to calendar quarters"
             " (Microsoft FY ends June, Oracle May).",
        xref="paper", yref="paper", x=0, y=-0.12, yanchor="top", xanchor="left", align="left", showarrow=False,
        font=dict(size=10, color=LIGHT["ink2"]))
    return save(fig, "p12_funding_gap", width=1200, height=680)


def _ratio_text(r: float) -> str:
    return "" if pd.isna(r) else f"{r:.0%}" if r < 10 else f"{r:,.0f}×"


def telecom_capex() -> list[Path]:
    """Telecom boom, 1995-2002: capex ($B) and capex as a share of revenue, one row per company (as reported)."""
    from acb.build.telecom import GROUP_ORDER as TG
    w = pd.read_csv(PROCESSED / "telecom_annual.csv")
    w = w[w.basis == "as_reported"]
    years = list(range(1995, 2003))
    peak = w.groupby("company").capex.max()
    first = w.groupby("company").group.first()
    cos = sorted(peak.index, key=lambda c: (TG.index(first[c]), -peak[c]))
    cap = w.pivot(index="company", columns="fiscal_year", values="capex").reindex(index=cos, columns=years) / 1e3
    rev = w.pivot(index="company", columns="fiscal_year", values="revenue").reindex(index=cos, columns=years)
    ratio = w.pivot(index="company", columns="fiscal_year", values="capex_to_revenue").reindex(index=cos, columns=years)
    out = pd.concat({"capex_usd_bn": cap.round(3), "revenue_usd_bn": (rev / 1e3).round(3),
                     "capex_to_revenue": ratio.round(4)}, axis=1)
    out.to_csv(FIGURES / "p13_telecom_capex.csv")

    labels = [f"{c} · {first[c]}" for c in cos]
    fig = make_subplots(rows=1, cols=2, shared_yaxes=True, horizontal_spacing=0.03,
                        subplot_titles=("Capex, US$ billions", "Capex as a share of revenue"))
    blues = [[0, SEQ_BLUE[100]], [0.5, SEQ_BLUE[400]], [1, SEQ_BLUE[700]]]

    cap_txt = [[("" if pd.isna(v) else f"{v:,.1f}" if v >= 0.05 else "<0.1") for v in r] for r in cap.values]
    fig.add_trace(go.Heatmap(z=cap.values, x=years, y=labels, colorscale=blues, zmin=0, zmax=float(cap.max().max()),
                             xgap=2, ygap=2, colorbar=dict(orientation="h", x=0.235, xanchor="center", y=-0.07,
                                                           yanchor="top", len=0.35, thickness=10,
                                                           title=dict(text="capex, US$B", side="top")),
                             customdata=[[f"revenue {'n/a' if pd.isna(v) else f'&#36;{v / 1e3:,.1f}B'}" for v in r]
                                         for r in rev.values],
                             hovertemplate="<b>%{y}</b>, %{x}<br>capex &#36;%{z:,.2f}B, %{customdata}<extra></extra>"),
                  row=1, col=1)
    capped = ratio.clip(upper=1.5)
    fig.add_trace(go.Heatmap(z=capped.values, x=years, y=labels, colorscale=blues, zmin=0, zmax=1.5, xgap=2, ygap=2,
                             colorbar=dict(orientation="h", x=0.765, xanchor="center", y=-0.07, yanchor="top", len=0.35,
                                           thickness=10, title=dict(text="capex ÷ revenue", side="top"),
                                           tickvals=[0, 0.5, 1, 1.5], ticktext=["0%", "50%", "100%", "150% or more"]),
                             customdata=[[_ratio_text(v) for v in r] for r in ratio.values],
                             hovertemplate="<b>%{y}</b>, %{x}<br>capex = %{customdata} of revenue<extra></extra>"),
                  row=1, col=2)
    zmax = float(cap.max().max())
    for yi, c in enumerate(labels):
        for xi, y in enumerate(years):
            v = cap.iloc[yi, xi]
            if not pd.isna(v):
                fig.add_annotation(x=y, y=c, text=cap_txt[yi][xi], showarrow=False, xref="x", yref="y",
                                   font=dict(size=10, color="#ffffff" if v > zmax * 0.45 else LIGHT["ink"]))
            r = ratio.iloc[yi, xi]
            if not pd.isna(r):
                fig.add_annotation(x=y, y=c, text=_ratio_text(r), showarrow=False, xref="x2", yref="y2",
                                   font=dict(size=10, color="#ffffff" if min(r, 1.5) > 0.7 else LIGHT["ink"]))
    tot = w[w.fiscal_year.isin([1996, 2000, 2002])].groupby("fiscal_year").capex.sum() / 1e3
    fig.update_layout(
        title=dict(text=f"Telecom capex across the panel rose from &#36;{tot[1996]:,.0f}B in 1996 to "
                        f"&#36;{tot[2000]:,.0f}B in 2000, then fell to &#36;{tot[2002]:,.0f}B in 2002"
                        "<br><sup>As reported in each company's 10-K (fiscal years; Lucent ends September, Cisco July)."
                        " Blank = not yet public, not in scope, or no longer filing."
                        "<br>Many fibre builders spent more than their whole revenue on capex.</sup>",
                   yref="container", y=0.98, yanchor="top"),
        yaxis=dict(autorange="reversed", showgrid=False, ticks=""),
        yaxis2=dict(autorange="reversed", showgrid=False, ticks="", showticklabels=False),
        xaxis=dict(showgrid=False, dtick=1, ticks="", side="top"), xaxis2=dict(showgrid=False, dtick=1, ticks="", side="top"),
        margin=dict(l=250, r=30, t=150, b=200), plot_bgcolor=LIGHT["surface"],
    )
    fig.update_annotations(selector=dict(text="Capex, US$ billions"), yshift=26)
    fig.update_annotations(selector=dict(text="Capex as a share of revenue"), yshift=26)
    fig.add_annotation(
        text="Sources: telecom_financials.csv, statement lines quoted from EDGAR 10-K filings, each checked against the "
             "next 10-K's comparative column.<br>Capex = purchases of property and equipment (Global Crossing adds "
             "subsea-cable construction). WorldCom and Qwest are as originally reported;<br>their restated "
             "2000-2001 figures are in the data. Ratios of 1,000% or more are shown as multiples (Teligent 1998: 97×).",
        xref="paper", yref="paper", x=0, y=-0.2, yanchor="top", xanchor="left", align="left", showarrow=False,
        font=dict(size=10, color=LIGHT["ink2"]))
    return save(fig, "p13_telecom_capex", width=1300, height=860)


# P14 small multiples: (column, label, y range, tick format, unit for labels)
RATIO_ROWS = [
    ("capex_to_revenue", "Capex ÷ revenue", (0, 3), ".0%"),
    ("capex_to_ocf", "Capex ÷ operating cash flow", (0, 4.5), ".0%"),
    ("fcf_margin", "Free cash flow after capex ÷ revenue", (-3.5, 0.6), ".0%"),
    ("da_minus_revenue_growth", "D&A growth minus revenue growth (percentage points)", (-1, 1.8), "+.0%"),
    ("net_debt_to_ebitda", "Net debt ÷ EBITDA", (-2, 10), ".1f"),
]


def _fmt(v: float, fmt: str) -> str:
    if fmt == ".1f":
        return f"{v:,.1f}×"
    return f"{v * 100:+,.0f} pp" if fmt.startswith("+") else f"{v:,.0%}"


def ratio_small_multiples() -> list[Path]:
    """Group ratios: AI panel (2015 to the latest twelve months) beside the telecom panel (1995-2002)."""
    from acb.models.ratios import AI_GROUPS, TELECOM_GROUPS
    g = pd.read_csv(PROCESSED / "ratios_group.csv")
    g = g[(g.basis == "as_reported") & ~((g.is_ttm) & (g.period != g[g.is_ttm].period.max()))]
    ai_periods = list(dict.fromkeys(g[g.panel == "AI"].sort_values(["is_ttm", "year"]).period))
    t_periods = [str(y) for y in range(1995, 2003)]
    xpos = {p: int(p[:4]) for p in ai_periods + t_periods}  # numeric x; the TTM sits at its year
    cols = ["period", "group", *[r[0] for r in RATIO_ROWS], "net_debt_to_ebitda_before_impairments"]
    g[cols].to_csv(FIGURES / "p14_ratio_small_multiples.csv", index=False)

    titles = []
    for _, label, _, _ in RATIO_ROWS:
        titles += [f"{label} · AI build-out", f"{label} · telecom boom"]
    fig = make_subplots(rows=len(RATIO_ROWS), cols=2, shared_yaxes=True, horizontal_spacing=0.04,
                        vertical_spacing=0.065, subplot_titles=titles, column_widths=[0.6, 0.4])
    for ri, (col, label, (lo, hi), fmt) in enumerate(RATIO_ROWS, start=1):
        for ci, (groups, periods) in enumerate(((AI_GROUPS, ai_periods), (TELECOM_GROUPS, t_periods)), start=1):
            for grp in groups:
                d = g[g.group == grp].set_index("period").reindex(periods)
                variants = [(col, "solid")]
                if col == "net_debt_to_ebitda":
                    variants.append(("net_debt_to_ebitda_before_impairments", "dot"))
                for vcol, dash in variants:
                    v = d[vcol]
                    if v.notna().sum() == 0:
                        continue
                    y = v.clip(lo, hi)
                    off = v.notna() & ((v < lo) | (v > hi))
                    color = GROUP_COLORS[grp]
                    name = grp + ("" if dash == "solid" else " (before impairments)")
                    fig.add_trace(go.Scatter(
                        x=[xpos[p] for p in periods], y=y, mode="lines+markers", name=grp, legendgroup=grp,
                        showlegend=ri == 1 and dash == "solid",
                        line=dict(color=color, width=2, dash="dash" if grp.startswith("Control") else dash),
                        marker=dict(size=[10 if o else 6 for o in off], color=color,
                                    symbol=["triangle-up" if (o and val > hi) else "triangle-down" if o else "circle"
                                            for o, val in zip(off, v.fillna(0), strict=True)],
                                    line=dict(width=1, color=LIGHT["surface"])),
                        customdata=[_fmt(x, fmt) if pd.notna(x) else "" for x in v],
                        text=periods,
                        hovertemplate=f"<b>{name}</b>, %{{text}}<br>{label}: %{{customdata}}<extra></extra>"),
                        row=ri, col=ci)
                    for p, val in v[off].items():
                        fig.add_annotation(x=xpos[p], y=hi if val > hi else lo, text=_fmt(val, fmt), showarrow=False,
                                           yshift=11 if val > hi else -11, font=dict(size=9, color=LIGHT["ink2"]),
                                           row=ri, col=ci)
        fig.update_yaxes(range=[lo - (hi - lo) * 0.16, hi + (hi - lo) * 0.12], tickformat=fmt if fmt != ".1f" else ".0f",
                         ticksuffix="×" if fmt == ".1f" else "", zeroline=True, zerolinecolor=LIGHT["axis"],
                         row=ri, col=1)
        fig.update_yaxes(zeroline=True, zerolinecolor=LIGHT["axis"], row=ri, col=2)
    for ri in range(1, len(RATIO_ROWS) + 1):
        fig.update_xaxes(tickvals=[xpos[p] for p in ai_periods], ticktext=ai_periods,
                         range=[xpos[ai_periods[0]] - 0.5, xpos[ai_periods[-1]] + 0.6], row=ri, col=1)
        fig.update_xaxes(tickvals=list(range(1995, 2003)), range=[1994.5, 2002.5], row=ri, col=2)
    fig.update_xaxes(showgrid=False, tickfont=dict(size=10))
    fig.update_annotations(selector=dict(text=titles[0]), font=dict(size=12))
    for t in titles:
        fig.update_annotations(selector=dict(text=t), font=dict(size=12, color=LIGHT["ink"]), xanchor="left",
                               x=0 if "AI" in t else 0.6 + 0.04)
    h = g[(g.group == "Hyperscalers")].set_index("period")
    c = g[(g.group == "Telecom carriers")].set_index("period")
    last = ai_periods[-1]
    fig.update_layout(
        title=dict(text=f"Hyperscaler capex has risen to {h.loc[last, 'capex_to_ocf']:.0%} of operating cash flow,"
                        f" near the telecom carriers' 1997–98 level;<br>the carriers went on to "
                        f"{c.loc['2000', 'capex_to_ocf']:.0%} in 2000"
                        f"<br><sup>Group totals (each item summed across the group's companies, as reported). Left: calendar"
                        f" years, last point = twelve months to {last[:4]} Q3 ({last}). Carriers: "
                        f"{c.loc['1997', 'capex_to_ocf']:.0%} in 1997, {c.loc['1998', 'capex_to_ocf']:.0%} in 1998."
                        "<br>Right: fiscal years. Same scale across each row; ▲▼ marks values beyond it, labelled.</sup>",
                   yref="container", y=0.99, yanchor="top"),
        legend=dict(orientation="h", x=0, y=1.025, yanchor="bottom", font=dict(size=11)),
        margin=dict(l=70, r=30, t=210, b=110), hovermode="closest",
    )
    fig.add_annotation(
        text="Capex includes finance-lease assets taken on (telecom builders bought networks outright). Ratios blank where"
             " the group denominator is zero or negative (fibre builders' operating cash flow and EBITDA were negative)."
             "<br>Net debt ÷ EBITDA: solid = EBITDA as reported, dotted = before impairments; negative = more cash than"
             " debt. Sources: ratios_group.csv (XBRL panel, P05/P12; telecom 10-Ks, P13).",
        xref="paper", yref="paper", x=0, y=-0.06, yanchor="top", xanchor="left", align="left", showarrow=False,
        font=dict(size=10, color=LIGHT["ink2"]))
    return save(fig, "p14_ratio_small_multiples", width=1300, height=1600)


def _hero_line(fig, x, y, text, name, color, dash="solid", width=3, show=True, row=None, col=None, size=9,
               what="operating cash flow"):
    kw = dict(row=row, col=col) if row else {}
    fig.add_trace(go.Scatter(
        x=x, y=y, text=text, name=name, mode="lines+markers", showlegend=show,
        line=dict(color=color, width=width, dash=dash),
        marker=dict(size=size if dash == "solid" else 6, color=color, line=dict(width=2, color=LIGHT["surface"])),
        hovertemplate=f"<b>{name}</b>, %{{text}}<br>capex = %{{y:.0%}} of {what}<extra></extra>"), **kw)


def hero_capex_to_ocf() -> list[Path]:
    """Hero: capex ÷ operating cash flow and capex ÷ EBITDA (second headline, P23), hyperscalers vs telecom
    carriers, on years from boom start."""
    from acb.models.hero import AI_START, TELECOM_START, aligned, verdict, wrong_if_test
    a, t = aligned(), wrong_if_test()
    a.to_csv(FIGURES / "p15_hero_capex_to_ocf.csv", index=False)
    h = a[a.series == "Hyperscalers"].sort_values("year")
    c = a[(a.series == "Telecom carriers") & (a.basis == "as_reported")].sort_values("year")
    cr = a[(a.series == "Telecom carriers") & (a.basis == "restated_where_available")].sort_values("year")
    blue, purple = GROUP_COLORS["Hyperscalers"], GROUP_COLORS["Telecom carriers"]
    hl = [f"{p} (year {y:+d})" for p, y in zip(h.period, h.year_from_start, strict=True)]
    cl = [f"{p} (year {y:+d})" for p, y in zip(c.period, c.year_from_start, strict=True)]
    hz = h.iloc[-1]
    same = c[c.year_from_start == hz.year_from_start].iloc[0]
    cz = c.loc[c.capex_to_ocf.idxmax()]
    # EBITDA panel: telecom 2002 is off the scale (write-downs wiped out EBITDA), shown as a note
    ce = c[c.year <= 2001]

    fig = make_subplots(rows=1, cols=2, shared_xaxes=False, horizontal_spacing=0.08, subplot_titles=(
        (f"<b>Capex ÷ operating cash flow</b><br><sup>hyperscalers {hz.capex_to_ocf:.0%} · carriers"
        f" {same.capex_to_ocf:.0%} at the same stage, {cz.capex_to_ocf:.0%} at the peak</sup>"),
        (f"<b>Capex ÷ EBITDA</b> (before tax, no cash-flow add-backs)<br><sup>hyperscalers"
        f" {hz.capex_to_ebitda:.0%} · carriers {same.capex_to_ebitda:.0%} at the same stage,"
        f" {c.set_index('year').loc[2000, 'capex_to_ebitda']:.0%} in 2000</sup>")))
    xr = [h.year_from_start.min() - 0.4, max(h.year_from_start.max(), c.year_from_start.max()) + 0.6]
    for col in (1, 2):
        fig.add_hline(y=1, line=dict(color=LIGHT["axis"], width=1.5, dash="dash"), row=1, col=col)
        fig.add_vline(x=0, line=dict(color=LIGHT["axis"], width=1), row=1, col=col)
        fig.update_xaxes(title="Years from boom start", dtick=1, zeroline=False, showgrid=False, range=xr,
                         row=1, col=col)
        fig.update_yaxes(tickformat=".0%", range=[0, 1.8], row=1, col=col)
    fig.update_yaxes(title="Share of the year's cash flow or earnings", row=1, col=1)
    fig.add_annotation(x=h.year_from_start.min(), y=1, text="capex = OCF", xanchor="left", yanchor="bottom",
                       showarrow=False, font=dict(size=11, color=LIGHT["ink2"]), row=1, col=1)
    fig.add_annotation(x=0, y=0.05, text=f"year 0: {AI_START} (AI) · {TELECOM_START} (telecom)", xanchor="left",
                       xshift=4, showarrow=False, font=dict(size=11, color=LIGHT["ink2"]), row=1, col=1)
    # left: capex ÷ OCF
    _hero_line(fig, cr.year_from_start, cr.capex_to_ocf, [f"{p} restated" for p in cr.period],
               "Telecom carriers, WorldCom & Qwest restated", purple, dash="dot", width=2, row=1, col=1)
    _hero_line(fig, h.year_from_start, h.capex_to_ocf_less_sbc, hl, "Hyperscalers, OCF less stock pay", blue,
               dash="dot", width=2, row=1, col=1)
    _hero_line(fig, c.year_from_start, c.capex_to_ocf, cl, "Telecom carriers (WorldCom, Qwest, AT&T, Sprint)", purple,
               row=1, col=1)
    _hero_line(fig, h.year_from_start, h.capex_to_ocf, hl, "Hyperscalers (Microsoft, Alphabet, Amazon, Meta, Oracle)",
               blue, row=1, col=1)
    # right: capex ÷ EBITDA
    _hero_line(fig, ce.year_from_start, ce.capex_to_ebitda, [f"{p} (year {y:+d})" for p, y in
                                                             zip(ce.period, ce.year_from_start, strict=True)],
               "Telecom carriers", purple, show=False, row=1, col=2, what="EBITDA")
    _hero_line(fig, h.year_from_start, h.capex_to_ebitda, hl, "Hyperscalers", blue, show=False, row=1, col=2,
               what="EBITDA")
    fig.add_annotation(x=hz.year_from_start, y=hz.capex_to_ocf, text=f"<b>{hz.capex_to_ocf:.0%}</b>", xanchor="left",
                       xshift=8, yanchor="top", yshift=-6, showarrow=False, font=dict(size=12, color=blue), row=1, col=1)
    # EBITDA panel: the telecom line crosses the point, so the label sits below-right with a leader line.
    fig.add_annotation(x=hz.year_from_start, y=hz.capex_to_ebitda, text=f"<b>{hz.capex_to_ebitda:.0%}</b>",
                       showarrow=True, arrowhead=0, arrowwidth=1, arrowcolor=blue, ax=55, ay=70, xanchor="left",
                       font=dict(size=12, color=blue), row=1, col=2)
    fig.add_annotation(x=cz.year_from_start, y=cz.capex_to_ocf, text=f"<b>{cz.capex_to_ocf:.0%}</b><br>({int(cz.year)})",
                       xanchor="center", yanchor="top", yshift=-24, showarrow=False,
                       font=dict(size=12, color=purple), row=1, col=1)
    rz = cr.loc[cr.capex_to_ocf.idxmax()]
    fig.add_annotation(x=rz.year_from_start, y=rz.capex_to_ocf, text=f"restated {rz.capex_to_ocf:.0%}",
                       yanchor="bottom", yshift=8, showarrow=False, font=dict(size=11, color=LIGHT["ink2"]), row=1, col=1)
    m98 = c.set_index("year").loc[1998]
    fig.add_annotation(x=m98.year_from_start, y=m98.capex_to_ebitda, text="1998: merger charges<br>cut EBITDA",
                       yanchor="bottom", yshift=8, showarrow=False, font=dict(size=10, color=LIGHT["ink2"]),
                       row=1, col=2)
    lines = [f"{'✓' if r.holds else '✗'} {r.condition}: {'holds' if r.holds else 'does not hold'} — "
             f"{r.reading.replace('$', '&#36;')}" for r in t[t.basis == "as_reported"].itertuples()]
    fig.update_layout(
        title=dict(text=f"{['Zero', 'One', 'Two', 'Three', 'Four', 'Five'][int(hz.year_from_start)]} years into the AI"
                        " build-out, hyperscaler capex has risen to about all"
                        " of its operating cash flow and EBITDA;<br>telecom carriers at the same stage spent more than"
                        " their cash flow but less than their EBITDA"
                        "<br><sup>Capex incl. finance-lease assets taken on; group totals, as reported."
                        f" Years from boom start: AI year 0 = {AI_START}, telecom year 0 = {TELECOM_START}"
                        " (a data-dated start, 2024 and 1997, gives the same pairing).<br>"
                        f"Last hyperscaler point = twelve months to Q3 {hz.year}. Telecom 2002 EBITDA is off the"
                        " scale (write-downs).</sup>",
                   yref="container", y=0.98, yanchor="top"),
        legend=dict(orientation="h", x=0, y=-0.15, yanchor="top", font=dict(size=11)),
        margin=dict(l=80, r=40, t=200, b=260), hovermode="closest",
    )
    fig.add_annotation(
        text="<b>Would the finding be wrong?</b> The spec's test (thresholds set in P15, unchanged): it is wrong if"
             " capex/revenue and capex/OCF stay well below (under 75% of) telecom-era peaks <i>and</i> financing stays"
             " mostly internal.<br><b>Result: " + verdict(t) + ".</b><br>" + "<br>".join(lines) +
             "<br>Note: capex/revenue = capex/OCF × the cash margin, so the first two conditions are linked."
             "<br>Sources: hero_aligned.csv, wrong_if_test.csv (XBRL panel P05/P12; telecom 10-Ks P13; ratios P14, P23).",
        xref="paper", yref="paper", x=0, y=-0.27, yanchor="top", xanchor="left", align="left", showarrow=False,
        font=dict(size=10, color=LIGHT["ink2"]))
    return save(fig, "p15_hero_capex_to_ocf", width=1400, height=960)


def hero_alignment_sensitivity() -> list[Path]:
    """The hero comparison under three alignments: only the gap between the two start years matters."""
    from acb.models.hero import AI_START, GAPS, aligned
    a = aligned()
    h = a[a.series == "Hyperscalers"].sort_values("year")
    c = a[(a.series == "Telecom carriers") & (a.basis == "as_reported")].sort_values("year")
    blue, purple = GROUP_COLORS["Hyperscalers"], GROUP_COLORS["Telecom carriers"]
    hz = h.iloc[-1]
    titles, rows = [], []
    for gap in GAPS:
        tel = c[c.year == hz.year - gap]
        v = float(tel.capex_to_ocf.iloc[0]) if len(tel) else float("nan")
        rows.append(dict(gap=gap, ai_start_if_telecom_1996=1996 + gap, telecom_start_if_ai_2023=AI_START - gap,
                         hyperscalers=hz.capex_to_ocf, telecom_same_year=v, telecom_year=hz.year - gap))
        tag = " (headline)" if gap == 27 else ""
        titles.append(f"AI {1996 + gap} = telecom 1996{tag}<br><sup>same as AI 2023 = telecom {AI_START - gap};"
                      f" at {hz.period}: carriers {v:.0%} ({hz.year - gap})</sup>")
    pd.DataFrame(rows).round(4).to_csv(FIGURES / "p15_hero_alignment_sensitivity.csv", index=False)
    fig = make_subplots(rows=1, cols=3, shared_yaxes=True, subplot_titles=titles, horizontal_spacing=0.04)
    for k, gap in enumerate(GAPS, start=1):
        fig.add_hline(y=1, line=dict(color=LIGHT["axis"], width=1, dash="dash"), row=1, col=k)
        _hero_line(fig, c.year + gap, c.capex_to_ocf, [f"{y}" for y in c.year], "Telecom carriers", purple,
                   show=k == 1, row=1, col=k, width=2.5, size=7)
        _hero_line(fig, h.year, h.capex_to_ocf, list(h.period), "Hyperscalers", blue, show=k == 1, row=1, col=k,
                   width=2.5, size=7)
        fig.update_xaxes(range=[2014.5, 2031.5], dtick=2, showgrid=False, title="AI calendar year", row=1, col=k)
    fig.update_yaxes(tickformat=".0%", range=[0, 1.6], row=1, col=1, title="Capex ÷ operating cash flow")
    fig.update_annotations(font=dict(size=12))
    fig.update_layout(
        title=dict(text="Whichever start years are used, hyperscaler capex/OCF is at or below the carriers' level at"
                        " the same stage<br><sup>Capex incl. finance-lease assets taken on. Only the gap between the two start years matters: telecom carriers"
                        " shifted forward by 26, 27 or 28 years onto the AI calendar. As reported.</sup>",
                   yref="container", y=0.97, yanchor="top"),
        legend=dict(orientation="h", x=0, y=-0.2, yanchor="top"), margin=dict(l=80, r=30, t=150, b=110),
    )
    return save(fig, "p15_hero_alignment_sensitivity", width=1400, height=560)


DEP_COMPANIES = ["MSFT", "GOOGL", "AMZN", "META", "ORCL", "NVDA", "CRWV", "NBIS"]
DEP_SERIES = [  # (column, $ label, % label, legend name, categorical slot)
    ("boost_vs_old", "boost_vs_old", "boost_pct_oi", "Longer lives since 2020 raised operating income by", 0),
    ("cut_3y", "cut_3y", "cut_3y_pct_oi", "A 3-year life (upper bound) would lower operating income by", 1),
]


def depreciation_effect(year: str | None = None) -> list[Path]:
    """Chart 3: earnings effect of server useful-life changes, by company (vintage model, P16)."""
    year = year or ttm_label()
    y = pd.read_csv(PROCESSED / "depreciation_sensitivity.csv")
    w = y[(y.year == year) & y.ticker.isin(DEP_COMPANIES)].set_index("ticker").loc[DEP_COMPANIES]
    w = w.sort_values("boost_vs_old")
    hs = y[(y.year == year) & (y.ticker == "Hyperscalers")].iloc[0]
    prev = y[(y.year == "2025") & (y.ticker == "Hyperscalers")].iloc[0]
    names = [COMPANIES[t][0] for t in w.index]
    table = pd.DataFrame({
        "company": names, "period": year,
        "Operating income, reported (US$B)": (w.operating_income / 1e3).round(2).values,
        "Server depreciation, modelled at actual lives (US$B)": (w.dep_actual / 1e3).round(2).values,
        "Income raised by longer lives vs pre-2020 lives (US$B)": (w.boost_vs_old / 1e3).round(2).values,
        "…as % of operating income": w.boost_pct_oi.round(4).values,
        "Income lowered under a 3-year life (US$B)": (w.cut_3y / 1e3).round(2).values,
        "…as % of operating income ": w.cut_3y_pct_oi.round(4).values,
        "Operating income under a 3-year life (US$B)": (w.op_inc_3y / 1e3).round(2).values,
    })
    table.iloc[::-1].to_csv(FIGURES / "p16_depreciation_effect.csv", index=False)

    fig = make_subplots(rows=1, cols=2, shared_yaxes=True, horizontal_spacing=0.05,
                        subplot_titles=["US&#36; billions", "% of operating income"])
    for col, _, pct, label, slot in DEP_SERIES:
        v = w[col] / 1e3
        fig.add_trace(go.Bar(
            y=names, x=v, orientation="h", name=label, legendgroup=col, offsetgroup=col,
            marker=dict(color=CATEGORICAL[slot], line=dict(width=1, color=LIGHT["surface"])),
            text=[f"&#36;{x:,.1f}B" for x in v], textposition="outside", textfont=dict(size=10, color=LIGHT["ink"]),
            cliponaxis=False,
            hovertemplate=f"<b>%{{y}}</b><br>{label} &#36;%{{x:,.2f}}B<extra></extra>"), row=1, col=1)
        pv = w[pct]
        fig.add_trace(go.Bar(
            y=names, x=pv.fillna(0), orientation="h", name=label, legendgroup=col, offsetgroup=col, showlegend=False,
            marker=dict(color=CATEGORICAL[slot], line=dict(width=1, color=LIGHT["surface"])),
            text=[f"{x:.0%}" if pd.notna(x) else "" for x in pv], textposition="outside",
            textfont=dict(size=10, color=LIGHT["ink"]), cliponaxis=False,
            hovertemplate=f"<b>%{{y}}</b><br>{label} %{{x:.1%}} of operating income<extra></extra>"), row=1, col=2)
    for t, name in zip(w.index, names):
        if not (w.at[t, "operating_income"] > 0):
            fig.add_annotation(y=name, x=0, xref="x2", text="operating loss: no %", xanchor="left", xshift=4,
                               showarrow=False, font=dict(size=10, color=LIGHT["ink2"]))
    xmax = max(w.boost_vs_old.max(), w.cut_3y.max()) / 1e3
    fig.update_xaxes(range=[0, xmax * 1.25], tickprefix="&#36;", ticksuffix="B", row=1, col=1)
    fig.update_xaxes(range=[0, max(w.boost_pct_oi.max(), w.cut_3y_pct_oi.max()) * 1.3], tickformat=".0%",
                     row=1, col=2)
    fig.update_yaxes(showgrid=False)
    fig.update_annotations(selector=dict(text="US&#36; billions"), font=dict(size=12))
    fig.update_annotations(selector=dict(text="% of operating income"), font=dict(size=12))
    fig.update_layout(
        barmode="group", bargap=0.3, bargroupgap=0.08,
        title=dict(text=f"Longer server lives raised hyperscaler operating income by &#36;{hs.boost_vs_old / 1e3:,.1f}B"
                        f" ({hs.boost_pct_oi:.0%}) in the last 12 months, up from &#36;{prev.boost_vs_old / 1e3:,.1f}B"
                        " in 2025"
                        f"<br><sup>Twelve months to {ttm_month()} (Nvidia one quarter earlier). Modelled server and network-equipment"
                        " depreciation at the pre-2020 lives (3 years; Oracle, Nebius 4; CoreWeave 5) and at a 3-year"
                        " life,<br>compared with the lives in force. Where the pre-2020 life was 3 years the two bars"
                        " are the same.</sup>", yref="container", y=0.97, yanchor="top"),
        legend=dict(orientation="h", x=0, y=-0.07, yanchor="top", traceorder="normal"),
        margin=dict(l=110, r=40, t=150, b=150),
    )
    fig.add_annotation(
        text="Quarterly vintage model: server additions = capex incl. finance-lease assets taken on × servers' share of gross"
             " PP&amp;E (each company's PP&amp;E note, data/reference/server_assets.csv); straight-line, life changes"
             "<br>applied prospectively. The 3-year case applies to all servers and network gear, so it is an upper"
             " bound for a GPU-like life. Model vs disclosed first-year effects: median 1.1×"
             " (see p16_model_check).",
        xref="paper", yref="paper", x=0, y=-0.15, yanchor="top", showarrow=False, xanchor="left", align="left",
        font=dict(size=10, color=LIGHT["ink2"]))
    return save(fig, "p16_depreciation_effect", width=1300, height=720)


def model_check() -> list[Path]:
    """Model first-year effect of each useful-life change beside the company's own disclosed figure."""
    c = pd.read_csv(PROCESSED / "useful_life_model_check.csv")
    c["label"] = [f"{COMPANIES[t][0]} {p}: {o:g}→{n:g} years" + (" (some servers)" if t == "AMZN" and n < o else "")
                  for t, p, o, n in zip(c.ticker, c.period, c.old_years, c.new_years)]
    c = c.iloc[::-1].reset_index(drop=True)
    c.drop(columns=["source_url"]).to_csv(FIGURES / "p16_model_check.csv", index=False)
    fig = go.Figure()
    for lbl, d, m in zip(c.label, c.disclosed_musd / 1e3, c.model_musd / 1e3):
        fig.add_trace(go.Scatter(x=[d, m], y=[lbl, lbl], mode="lines", showlegend=False, hoverinfo="skip",
                                 line=dict(color=LIGHT["axis"], width=2)))
    basis = c.basis.map({"actual": "actual", "expected": "expected (Amazon's forecast)"})
    fig.add_trace(go.Scatter(
        x=c.disclosed_musd / 1e3, y=c.label, mode="markers", name="Disclosed by the company",
        marker=dict(size=11, color=CATEGORICAL[0], line=dict(width=2, color=LIGHT["surface"])),
        customdata=pd.concat([c.metric.str.replace("_", " "), basis], axis=1),
        hovertemplate="<b>%{y}</b><br>Disclosed: &#36;%{x:,.2f}B (%{customdata[0]}, %{customdata[1]})<extra></extra>"))
    fig.add_trace(go.Scatter(
        x=c.model_musd / 1e3, y=c.label, mode="markers", name="Model",
        marker=dict(size=11, color=CATEGORICAL[1], symbol="diamond", line=dict(width=2, color=LIGHT["surface"])),
        customdata=c.model_to_disclosed,
        hovertemplate="<b>%{y}</b><br>Model: &#36;%{x:,.2f}B (%{customdata:.2f}× disclosed)<extra></extra>"))
    for lbl, d, m, r in zip(c.label, c.disclosed_musd / 1e3, c.model_musd / 1e3, c.model_to_disclosed):
        fig.add_annotation(x=max(d, m), y=lbl, text=f"{r:.2f}×", xanchor="left", xshift=10, showarrow=False,
                           font=dict(size=10, color=LIGHT["ink"]))
    med = c[~c.note.fillna("").str.startswith("calibrated")].model_to_disclosed.median()
    fig.update_layout(
        title=dict(text=f"The model reproduces most companies' own first-year effects (median {med:.2f}× disclosed)"
                        "<br><sup>First-year effect on income of each useful-life change, US&#36; billions. Positive ="
                        " income raised (depreciation lower); Amazon 2025 is a shortening, so income was lowered."
                        "<br>Meta 2021–22 moved only some server cohorts and the model moves all, so it overstates"
                        " them; Amazon 2025 is calibrated to Amazon's figure.</sup>",
                   yref="container", y=0.97, yanchor="top"),
        xaxis=dict(tickvals=[-1, 0, 1, 2, 3, 4], ticktext=["−&#36;1B", "&#36;0B", "&#36;1B", "&#36;2B", "&#36;3B", "&#36;4B"],
                   range=[-1.1, 4.7], zeroline=True, zerolinecolor=LIGHT["axis"]),
        yaxis=dict(showgrid=False),
        legend=dict(orientation="h", x=0, y=1.0, yanchor="bottom"),
        margin=dict(l=280, r=60, t=140, b=60),
    )
    return save(fig, "p16_model_check", width=1200, height=720)


def _q_end(q) -> pd.Timestamp:
    return pd.Period(str(q), "Q").end_time.normalize()


def required_revenue_fan(since: str = "2022Q1") -> list[Path]:
    """Chart 5: revenue the AI capex needs (scenario fan) vs reported cloud and AI revenue (P17)."""
    from acb.models.required_revenue import (
        CENTRAL,
        DISCLOSED,
        LEASE_PAYMENT_SHARE,
        LONG_LIFE,
        SHORT_SHARE,
        TAX,
        TTM_END,
    )
    s = pd.read_csv(PROCESSED / "required_revenue_quarterly.csv")
    s = s[s.quarter >= since]
    comp = pd.read_csv(PROCESSED / "required_revenue_comparators.csv")
    comp = comp[comp.quarter >= since]
    latest = pd.read_csv(PROCESSED / "required_revenue_latest.csv")
    labs = pd.read_csv(REFERENCE / "ai_lab_revenue.csv")
    band = s.groupby("quarter").required_hyperscalers_musd.agg(["min", "max"]) / 1e3
    cen = s[s.is_central].set_index("quarter").required_hyperscalers_musd / 1e3
    x = [_q_end(q) for q in band.index]
    xc = [_q_end(q) for q in comp.quarter]
    c = latest[latest.is_central].iloc[0]
    blue, orange, green = CATEGORICAL[0], CATEGORICAL[1], CATEGORICAL[2]

    table = pd.DataFrame({
        "quarter": band.index,
        "Required AI revenue, central case (US$B a year)": cen.reindex(band.index).round(1).values,
        "Required, most favourable assumptions (US$B)": band["min"].round(1).values,
        "Required, least favourable assumptions (US$B)": band["max"].round(1).values,
    }).merge(comp[["quarter", "cloud_ttm", "added_since_2022"]].assign(
        cloud_ttm=lambda d: (d.cloud_ttm / 1e3).round(1), added_since_2022=lambda d: (d.added_since_2022 / 1e3).round(1)
    ).rename(columns={"cloud_ttm": "Cloud revenue, last 12 months (US$B)",
                      "added_since_2022": "Revenue added since 2022: cloud + Meta (US$B)"}), on="quarter", how="left")
    table.to_csv(FIGURES / "p17_required_revenue.csv", index=False)

    fig = make_subplots(rows=2, cols=1, row_heights=[0.64, 0.36], vertical_spacing=0.17,
                        subplot_titles=["",
                                        f"Twelve months to {TTM_END[:4]} Q{TTM_END[-1]}, central case, US&#36; billions"])
    # fan: full scenario range
    fig.add_trace(go.Scatter(x=x, y=band["max"], mode="lines", line=dict(width=0), hoverinfo="skip",
                             showlegend=False), row=1, col=1)
    fig.add_trace(go.Scatter(
        x=x, y=band["min"], mode="lines", line=dict(width=0), fill="tonexty", fillcolor="rgba(37,125,224,0.16)",
        name="Required: range across 108 scenarios", customdata=band["max"],
        hovertemplate="%{x|%b %Y}: scenarios &#36;%{y:,.0f}B to &#36;%{customdata:,.0f}B<extra></extra>"), row=1, col=1)
    fig.add_trace(go.Scatter(
        x=x, y=cen.reindex(band.index), mode="lines+markers", name="Required AI revenue, central case",
        line=dict(color=blue, width=3), marker=dict(size=8, color=blue, line=dict(width=2, color=LIGHT["surface"])),
        hovertemplate="%{x|%b %Y}: required &#36;%{y:,.0f}B a year (central)<extra></extra>"), row=1, col=1)
    fig.add_trace(go.Scatter(
        x=xc, y=comp.cloud_ttm / 1e3, mode="lines+markers", name="Cloud revenue (Microsoft Cloud, Google Cloud, AWS, OCI)",
        line=dict(color=orange, width=2), marker=dict(size=8, color=orange, line=dict(width=2, color=LIGHT["surface"])),
        hovertemplate="%{x|%b %Y}: cloud revenue &#36;%{y:,.0f}B (last 12 months)<extra></extra>"), row=1, col=1)
    fig.add_trace(go.Scatter(
        x=xc, y=comp.added_since_2022 / 1e3, mode="lines+markers", name="Revenue added since 2022 (cloud + all of Meta's)",
        line=dict(color=green, width=2), marker=dict(size=8, color=green, line=dict(width=2, color=LIGHT["surface"])),
        hovertemplate="%{x|%b %Y}: revenue added since 2022 &#36;%{y:,.0f}B<extra></extra>"), row=1, col=1)
    names = {"MSFT": "Microsoft", "AMZN": "AWS"}
    fig.add_trace(go.Scatter(
        x=[_q_end(d.quarter) for d in DISCLOSED], y=[d.run_rate_musd / 1e3 for d in DISCLOSED], mode="markers",
        name="AI revenue run rate disclosed in 8-K releases (Microsoft, AWS)", text=[f"{names[d.ticker]} AI &#36;{d.run_rate_musd / 1e3:.0f}B"
                                                                   for d in DISCLOSED],
        marker=dict(symbol="diamond", size=10, color=LIGHT["ink"], line=dict(width=2, color=LIGHT["surface"])),
        hovertemplate="%{text} (annual run rate)<extra></extra>"), row=1, col=1)
    lab_x = [pd.Period(a, "M").end_time.normalize() for a in labs.as_of]
    keep = [xx >= _q_end(since) for xx in lab_x]
    fig.add_trace(go.Scatter(
        x=[xx for xx, k in zip(lab_x, keep) if k], y=labs.annualized_revenue_musd[keep] / 1e3, mode="markers",
        name="AI labs' run rate (OpenAI, Anthropic; reported, not filed)",
        text=[f"{p} &#36;{v / 1e3:.0f}B" for p, v in zip(labs.party[keep], labs.annualized_revenue_musd[keep])],
        marker=dict(symbol="circle-open", size=9, color=LIGHT["ink2"], line=dict(width=2)),
        hovertemplate="%{text} (annualised, press reports)<extra></extra>"), row=1, col=1)
    # direct labels at the line ends
    lx = x[-1]
    added_last = comp.added_since_2022.iloc[-1] / 1e3
    up = 9 if cen.iloc[-1] >= added_last else -9
    for y, txt, dy in ((cen.iloc[-1], f"<b>Required</b> &#36;{cen.iloc[-1]:,.0f}B", up),
                       (comp.cloud_ttm.iloc[-1] / 1e3, f"Cloud &#36;{comp.cloud_ttm.iloc[-1] / 1e3:,.0f}B", 0),
                       (added_last, f"Added since 2022 &#36;{added_last:,.0f}B", -up)):
        fig.add_annotation(x=lx, y=y, text=txt, xanchor="left", xshift=10, yshift=dy, showarrow=False, row=1, col=1,
                           font=dict(size=11, color=LIGHT["ink"]))
    ymax = 800
    top = band["max"].iloc[-1]
    fig.add_annotation(x=lx, y=min(top, ymax), text=f"least favourable &#36;{top:,.0f}B" + (" ↑ (off scale)" if top > ymax
                       else ""), xanchor="left", xshift=10, yanchor="top", showarrow=False, row=1, col=1,
                       font=dict(size=10, color=LIGHT["ink2"]))
    fig.add_annotation(x=lx, y=band["min"].iloc[-1], text=f"most favourable &#36;{band['min'].iloc[-1]:,.0f}B",
                       xanchor="left", xshift=10, yshift=-4, showarrow=False, row=1, col=1,
                       font=dict(size=10, color=LIGHT["ink2"]))

    # bottom: the latest twelve months, layers
    msft = max((d for d in DISCLOSED if d.ticker == "MSFT"), key=lambda d: d.quarter)
    amzn = max((d for d in DISCLOSED if d.ticker == "AMZN"), key=lambda d: d.quarter)
    lab_latest = labs.sort_values("as_of").groupby("party").tail(1)
    rows = ["Required: hyperscalers + neoclouds + leases once they start", "Cloud revenue",
            "Revenue added since 2022 (cloud + Meta)", "AI run rates disclosed (Microsoft + AWS)",
            "AI labs' run rates (OpenAI + Anthropic)"]
    segs = [
        (rows[0], c.required_hyperscalers_musd, "Hyperscalers' AI capex", dict(color=blue)),
        (rows[0], c.required_neoclouds_musd, "Neoclouds' capex (CoreWeave, Nebius)", dict(color=SEQ_BLUE[300])),
        (rows[0], c.required_leases_musd, "Leases signed, not yet started",
         dict(color=SEQ_BLUE[100], pattern=dict(shape="/", fgcolor=SEQ_BLUE[300], size=8))),
        (rows[1], c.cloud_ttm_musd, "Cloud revenue", dict(color=orange)),
        (rows[2], c.added_since_2022_musd, "Revenue added since 2022", dict(color=green)),
        (rows[3], msft.run_rate_musd + amzn.run_rate_musd, "Disclosed AI run rates", dict(color=LIGHT["ink"])),
        (rows[4], lab_latest.annualized_revenue_musd.sum(), "AI labs", dict(color="#8a8a8a")),
    ]
    for row, v, label, mk in segs:
        fig.add_trace(go.Bar(
            y=[row], x=[v / 1e3], orientation="h", name=label, showlegend=False,
            marker=dict(**mk, line=dict(width=2, color=LIGHT["surface"])),
            text=[f"&#36;{v / 1e3:,.0f}B"], textposition="inside" if v / 1e3 > 40 else "outside",
            insidetextanchor="middle",
            textfont=dict(size=11, color=LIGHT["ink"] if mk["color"] in (SEQ_BLUE[100], SEQ_BLUE[300]) else "#ffffff"),
            hovertemplate=f"<b>{label}</b>: &#36;%{{x:,.0f}}B a year<extra></extra>"), row=2, col=1)
    fig.update_traces(selector=dict(type="bar"), cliponaxis=False)
    total = c.required_all_layers_musd / 1e3
    fig.add_annotation(x=total, y=rows[0], text=f"<b>&#36;{total:,.0f}B</b>", xanchor="left", xshift=6, showarrow=False,
                       row=2, col=1, font=dict(size=11, color=LIGHT["ink"]))
    fig.update_yaxes(autorange="reversed", showgrid=False, row=2, col=1, tickfont=dict(size=11, color=LIGHT["ink"]))
    fig.update_xaxes(tickprefix="&#36;", ticksuffix="B", row=2, col=1,
                     range=[0, max(total, c.cloud_ttm_musd / 1e3) * 1.12])
    fig.update_yaxes(tickprefix="&#36;", ticksuffix="B", row=1, col=1, range=[0, ymax],
                     title=dict(text="Revenue a year (last 12 months or run rate)", font=dict(size=12)))
    fig.update_xaxes(showgrid=False, row=1, col=1, range=[x[0] - pd.Timedelta(days=30), x[-1] + pd.Timedelta(days=170)],
                     dtick="M6", tickformat="%b %Y")
    fig.update_layout(barmode="stack", bargap=0.35)
    fig.update_annotations(selector=dict(xref="paper", yref="paper"), font=dict(size=12))

    r = c.cost_of_capital
    fig.update_layout(
        title=dict(text=f"The AI capex bought so far would need about &#36;{cen.iloc[-1]:,.0f}B a year of revenue in the"
                        f" central case;<br>cloud revenue is &#36;{c.cloud_ttm_musd / 1e3:,.0f}B, of which"
                        f" &#36;{(comp.cloud_added_since_2022.iloc[-1]) / 1e3:,.0f}B was added since 2022"
                        "<br><sup>Revenue needed to recover the hyperscalers' AI capex (capex above each company's 2022"
                        " level) plus a cost of capital, out of the margin left after running costs.<br>Central case:"
                        f" {CENTRAL['ai_share']:.0%} of the extra capex is AI; {SHORT_SHARE:.0%} servers over"
                        f" {CENTRAL['life']} years, the rest over {LONG_LIFE}; cost of capital {r:.1%}"
                        f" (10-yr Treasury + {CENTRAL['spread']:.0%}) grossed up for {TAX:.0%} tax;"
                        f" {CENTRAL['margin']:.0%} margin before depreciation.<br>Band: server lives 3–6 years,"
                        " +2–6% spread, 35–65% margin, 50–100% AI share.</sup>",
                   yref="container", y=0.985, yanchor="top"),
        legend=dict(orientation="h", x=0, y=1.0, yanchor="bottom", font=dict(size=11), traceorder="normal"),
        margin=dict(l=90, r=190, t=235, b=170), hovermode="closest",
    )
    fig.update_yaxes(automargin=True, row=2, col=1)
    fig.add_annotation(
        text="Required = [servers' share × capex bought in the last L years × charge(L) + the rest × capex bought in the"
             " last 20 years × charge(20)] ÷ margin; charge(L) = (r ÷ (1 − (1+r)<sup>−L</sup>) − tax ÷ L) ÷ (1 − tax)."
             "<br>Capex incl. finance-lease assets taken on; capital counts from the quarter it is spent."
             f"<br>Leases signed but not yet started (P10) enter at {LEASE_PAYMENT_SHARE:.1%} a year of the committed"
             " total (Amazon's own payment schedule). Layers overlap: neoclouds rent much of their"
             "<br>capacity to the hyperscalers and AI labs, and the labs' revenue is largely spent on these clouds."
             " Meta has no cloud segment; its AI pays back through ads, so all its revenue growth"
             "<br>since 2022 is counted in green. Oracle OCI is tagged only from fiscal 2024 (its 2022 baseline is fiscal"
             " 2024). Sources: required_revenue_*.csv, cloud_revenue_quarterly.csv,"
             "<br>ai_revenue_disclosed.csv (8-K quotes, checked), ai_lab_revenue.csv (press reports).",
        xref="paper", yref="paper", x=-0.2, y=-0.07, yanchor="top", xanchor="left", align="left", showarrow=False,
        font=dict(size=10, color=LIGHT["ink2"]))
    return save(fig, "p17_required_revenue", width=1300, height=1150)


def robustness() -> list[Path]:
    """P18: headline findings under alternative definitions, company sets and assumptions."""
    r = pd.read_csv(PROCESSED / "qa_robustness.csv")
    r = r[~r.note.fillna("").str.startswith("first-reported")]
    latest = pd.read_csv(PROCESSED / "required_revenue_latest.csv").iloc[0]
    cloud, added = latest.cloud_ttm_musd / 1e3, latest.added_since_2022_musd / 1e3
    r.to_csv(FIGURES / "p18_robustness.csv", index=False)
    hyp = r[r.test.str.startswith("Hyperscaler")]
    same = r[r.test.str.contains("same stage")]
    tel = r[r.test.str.startswith("Telecom") & ~r.test.str.contains("same stage")]
    req = r[r.test.str.startswith("Required")].iloc[::-1]
    blue, purple = GROUP_COLORS["Hyperscalers"], GROUP_COLORS["Telecom carriers"]

    fig = make_subplots(rows=1, cols=2, horizontal_spacing=0.27, column_widths=[0.5, 0.5],
                        subplot_titles=["Capex ÷ operating cash flow", "Required AI revenue, US&#36; billions a year"])
    # distinct labels per group (the same variant name can appear in two telecom groups)
    tel = tel.assign(variant="2000: " + tel.variant)
    same = same.assign(variant="1999: " + same.variant)
    rows_l = list(tel.variant.iloc[::-1]) + list(same.variant.iloc[::-1]) + list(hyp.variant.iloc[::-1])
    for d, col, name, open_ in ((tel, purple, "Telecom carriers, 2000 (peak)", False),
                                (same, purple, "Telecom carriers, 1999 (same stage)", True),
                                (hyp, blue, f"Hyperscalers, 12 months to {ttm_month()}", False)):
        head = d.variant.str.contains("Headline|Four carriers")
        fig.add_trace(go.Scatter(
            x=d.value, y=d.variant, mode="markers+text", name=name,
            marker=dict(size=[13 if h else 9 for h in head], color=LIGHT["surface"] if open_ else col,
                        symbol=["diamond" if h else "circle" for h in head],
                        line=dict(width=2, color=col if open_ else LIGHT["surface"])),
            text=[f"{v:.0%}" for v in d.value], textposition="middle right", textfont=dict(size=10, color=LIGHT["ink"]),
            hovertemplate="%{y}: %{x:.1%}<extra></extra>"), row=1, col=1)
    fig.add_vline(x=1, line=dict(color=LIGHT["axis"], dash="dash", width=1.5), row=1, col=1)
    fig.update_yaxes(categoryorder="array", categoryarray=rows_l, row=1, col=1, showgrid=False)
    fig.update_xaxes(tickformat=".0%", range=[0.6, 1.8], row=1, col=1)

    head = req.variant.str.startswith("Central")
    fig.add_trace(go.Scatter(
        x=req.value, y=req.variant, mode="markers+text", name=f"Required AI revenue (hyperscalers), {ttm_month()}",
        marker=dict(size=[13 if h else 9 for h in head], color=blue,
                    symbol=["diamond" if h else "circle" for h in head], line=dict(width=2, color=blue)),
        text=[f"&#36;{v:,.0f}B" for v in req.value], textposition="middle right",
        textfont=dict(size=10, color=LIGHT["ink"]), hovertemplate="%{y}: &#36;%{x:,.0f}B<extra></extra>"), row=1, col=2)
    for x, lab, dash in ((cloud, f"cloud revenue &#36;{cloud:,.0f}B", "dash"),
                         (added, f"added since 2022 &#36;{added:,.0f}B", "dot")):
        fig.add_vline(x=x, line=dict(color=LIGHT["ink2"], dash=dash, width=1.5), row=1, col=2)
        fig.add_annotation(x=x, y=0.0, xref="x2", yref="y2 domain", text=lab, showarrow=False, yanchor="bottom",
                           xanchor="left" if x == cloud else "right", xshift=4 if x == cloud else -4,
                           bgcolor=LIGHT["surface"], font=dict(size=10, color=LIGHT["ink2"]))
    fig.update_yaxes(categoryorder="array", categoryarray=list(req.variant), row=1, col=2, showgrid=False)
    fig.update_xaxes(tickprefix="&#36;", ticksuffix="B", range=[0, max(620, cloud * 1.2)], row=1, col=2)
    fig.update_layout(
        title=dict(text="Hyperscaler capex ÷ OCF is below the telecom carriers' in the headline and most variants,"
                        " but reaches their range<br>once stock pay and deferred tax come out of cash flow; the revenue"
                        " requirement swings with its assumptions"
                        "<br><sup>Left: capex incl. finance-lease assets taken on. Hyperscaler variants (blue) against"
                        " the telecom carriers at the same stage (1999, open circles) and at the peak (2000).<br>Right:"
                        " the central case (half of capex servers at 5 years, half long-lived at 20; 50% margin; 21% tax)"
                        " and one-at-a-time changes.</sup>",
                   yref="container", y=0.97, yanchor="top"),
        legend=dict(orientation="h", x=0, y=-0.1, yanchor="top", font=dict(size=11)),
        margin=dict(l=360, r=60, t=150, b=130), hovermode="closest",
    )
    fig.add_annotation(
        text="Diamonds = headline values. Leave-one-out drops one company from the group total. Sources: qa_robustness.csv"
             " (P18), ratios from the XBRL panel (P05/P14) and telecom 10-Ks (P13), required revenue from P17.",
        xref="paper", yref="paper", x=-0.25, y=-0.2, yanchor="top", xanchor="left", showarrow=False, align="left",
        font=dict(size=10, color=LIGHT["ink2"]))
    return save(fig, "p18_robustness", width=1400, height=960)


def fragile_end() -> list[Path]:
    """P19: the fragile end of each boom: neoclouds vs the telecom fibre & CLEC builders, capex ÷ revenue by
    years from boom start (AI year 0 = 2023, telecom year 0 = 1996, as in the hero chart)."""
    from acb.models.hero import AI_START, TELECOM_START
    g = pd.read_parquet(PROCESSED / "ratios_group.parquet")
    g = g[g.basis == "as_reported"]
    neo = g[(g.group == "Neoclouds") & ~((g.is_ttm) & (g.period != ttm_label()))].copy()
    neo = neo[neo.year >= AI_START]
    neo.loc[neo.period == ttm_label(), "year"] = int(TTM_END[:4])
    neo["x"] = neo.year - AI_START
    fib = g[(g.group == "Telecom fibre & CLECs") & ~g.is_ttm].copy()
    fib["x"] = fib.year - TELECOM_START
    table = pd.concat([
        neo.assign(series="Neoclouds (CoreWeave, Nebius)")[["series", "period", "x", "n_companies", "revenue",
                                                             "capex_incl_leases", "ocf", "capex_to_revenue"]],
        fib.assign(series="Telecom fibre & CLEC builders")[["series", "period", "x", "n_companies", "revenue",
                                                              "capex_incl_leases", "ocf", "capex_to_revenue"]],
    ]).rename(columns={"x": "years_from_boom_start"})
    table.to_csv(FIGURES / "p19_fragile_end.csv", index=False)
    ymax = 5.0
    orange, pink = GROUP_COLORS["Neoclouds"], GROUP_COLORS["Telecom fibre & CLECs"]
    fig = go.Figure()
    fig.add_hline(y=1, line=dict(color=LIGHT["axis"], width=1.5, dash="dash"))
    fig.add_annotation(x=-0.3, y=1, text="capex = revenue", xanchor="left", yanchor="bottom", showarrow=False,
                       font=dict(size=11, color=LIGHT["ink2"]))
    for d, col, name, sym in ((fib, pink, "Telecom fibre & CLEC builders (as reported)", "circle"),
                              (neo, orange, "Neoclouds: CoreWeave, Nebius", "circle")):
        y = d.capex_to_revenue.clip(upper=ymax)
        lab = [f"{p}, {n} companies, OCF {'negative' if o < 0 else 'positive'}" for p, n, o in
               zip(d.period, d.n_companies, d.ocf, strict=True)]
        fig.add_trace(go.Scatter(
            x=d.x, y=y, mode="lines+markers", name=name, customdata=np.stack([d.capex_to_revenue, lab], axis=1),
            line=dict(color=col, width=3), marker=dict(size=9, color=col, symbol=sym,
                                                       line=dict(width=2, color=LIGHT["surface"])),
            hovertemplate="%{customdata[1]}<br>capex = %{customdata[0]:.0%} of revenue<extra></extra>"))
    for d in (fib, neo):
        for r in d.itertuples():
            if r.capex_to_revenue > ymax:
                fig.add_annotation(x=r.x, y=ymax, text=f"{r.capex_to_revenue:.1f}× ↑ off scale ({r.period}: start-up,"
                                   f" revenue &#36;{r.revenue / 1e3:.1f}B)", yanchor="bottom", xanchor="left", xshift=-6,
                                   yshift=8, showarrow=False, font=dict(size=10, color=LIGHT["ink2"]))
    pk, nl = fib.loc[fib.capex_to_revenue.idxmax()], neo.iloc[-1]
    fig.add_annotation(x=pk.x, y=pk.capex_to_revenue, text=f"<b>Fibre & CLECs</b> peak {pk.capex_to_revenue:.1f}×"
                       f" ({pk.period})", xanchor="left", xshift=10, showarrow=False, font=dict(size=12, color=LIGHT["ink"]))
    fig.add_annotation(x=nl.x, y=nl.capex_to_revenue, text=f"<b>Neoclouds</b> {nl.capex_to_revenue:.1f}×"
                       f"<br>(12 months to {ttm_month()})", xanchor="left", xshift=10, showarrow=False, align="left",
                       font=dict(size=12, color=LIGHT["ink"]))
    fig.update_layout(
        title=dict(text="At the fragile end, today's neoclouds spend more on capex relative to revenue than the fibre"
                        " builders did at their peak<br><sup>Capex (incl. finance-lease assets taken on) ÷ revenue, group"
                        f" totals. Years from boom start: AI year 0 = {AI_START}, telecom year 0 = {TELECOM_START}."
                        "<br>The fibre builders' operating cash flow was negative every year; the neoclouds' is positive,"
                        " helped by customer prepayments, and 98% of CoreWeave's revenue is under committed contracts.</sup>",
                   yref="container", y=0.97, yanchor="top"),
        xaxis=dict(title="Years from boom start", dtick=1, showgrid=False, range=[-0.5, 6.9]),
        yaxis=dict(title="Capex ÷ revenue", tickformat=".0%", range=[0, ymax * 1.08]),
        legend=dict(orientation="h", x=0, y=-0.15, yanchor="top"),
        margin=dict(l=80, r=40, t=140, b=150), hovermode="closest",
    )
    fig.add_annotation(
        text="Fibre & CLECs: Level 3, Global Crossing, Williams Communications, XO, McLeodUSA, Metromedia Fiber, Genuity,"
             " PSINet, Winstar, Teligent (members file in different years; bankrupt firms drop out, so 2001–02 cover"
             "<br>survivors only). Neoclouds: CoreWeave from 2023 (S-1), Nebius from 2023 (AI business after the Yandex"
             " split). Sources: ratios_group.csv (P13 telecom 10-Ks; P05 XBRL panel).",
        xref="paper", yref="paper", x=0, y=-0.27, yanchor="top", xanchor="left", align="left", showarrow=False,
        font=dict(size=10, color=LIGHT["ink2"]))
    return save(fig, "p19_fragile_end", width=1200, height=720)


def returns_and_coverage() -> list[Path]:
    """P23 follow-ups: EBITDA added ÷ capex spent (both eras) and EBITDA ÷ interest expense by company."""
    r = pd.read_csv(PROCESSED / "followup_returns.csv")
    r = r[r.measure == "ebitda"]
    ic = pd.read_csv(PROCESSED / "followup_interest_coverage.csv")
    blue, purple, orange = GROUP_COLORS["Hyperscalers"], GROUP_COLORS["Telecom carriers"], GROUP_COLORS["Neoclouds"]
    ink, ink2 = LIGHT["ink"], LIGHT["ink2"]
    fig = make_subplots(rows=1, cols=2, horizontal_spacing=0.2, column_widths=[0.45, 0.55], subplot_titles=(
        "<b>Profit added ÷ capex spent</b><br><sup>EBITDA added since the year before the boom ÷ capex since</sup>",
        "<b>Interest coverage</b><br><sup>EBITDA ÷ interest expense (log scale)</sup>"))
    labels = {("Hyperscalers", ttm_label()): f"Hyperscalers<br>2022 → 12 mo. to {ttm_month()}",
              ("Telecom carriers (AT&T, Sprint, WorldCom)", "1999"): "Telecom carriers<br>1996 → 1999 (same stage)",
              ("Telecom carriers (AT&T, Sprint, WorldCom)", "2000"): "Telecom carriers<br>1996 → 2000 (peak)"}
    rows = [dict(label=labels[(g, str(e))], color=blue if g == "Hyperscalers" else purple, all=v, lag=lv, cap=c)
            for g, e, v, lv, c in zip(r.group, r.end_period, r.return_on_capex, r.return_lagged, r.capex_musd)]
    rows = rows[::-1]
    y = [d["label"] for d in rows]
    for key, name, open_ in (("lag", "only capex spent a year or more earlier", True),
                             ("all", "all capex spent since", False)):
        fig.add_trace(go.Scatter(
            x=[d[key] for d in rows], y=y, mode="markers+text", name=name, showlegend=False, cliponaxis=False,
            marker=dict(size=13, color=[LIGHT["surface"] if open_ else d["color"] for d in rows],
                        line=dict(width=2.5, color=[d["color"] if open_ else LIGHT["surface"] for d in rows])),
            text=[f"{d[key]:.0%}" for d in rows], textposition="top center", textfont=dict(size=11, color=ink),
            hovertemplate="%{y}<br>" + name + ": %{x:.0%}<extra></extra>"), row=1, col=1)
    for d in rows:
        fig.add_shape(type="line", x0=d["all"], x1=d["lag"], y0=d["label"], y1=d["label"],
                      line=dict(color=d["color"], width=2), layer="below", row=1, col=1)
    fig.update_xaxes(tickformat=".0%", range=[0, 0.8], dtick=0.2, row=1, col=1)
    fig.add_annotation(xref="x domain", yref="y domain", x=0, y=-0.2, xanchor="left", showarrow=False, align="left",
                       text="● all capex spent since   ○ only capex spent a year or more earlier (in service)<br>"
                            "Telecom profit includes companies bought (MCI, TCI, MediaOne), so it is an upper bound.",
                       font=dict(size=11, color=ink2))
    # coverage dumbbells
    ic = ic[ic.ticker != "NBIS"].copy()
    order = ["CRWV", "ORCL", "HYP", "AMZN", "META", "GOOGL", "MSFT"]
    names = {"HYP": "<b>Hyperscalers</b>", "CRWV": "CoreWeave"}
    for t in order:
        d = ic[ic.ticker == t].set_index("period").ebitda_to_interest
        name = names.get(t, ic[ic.ticker == t].company.iloc[0])
        col = orange if t == "CRWV" else blue
        a, b = d.get("2022"), d.get(ttm_label())
        if pd.notna(a) and pd.notna(b):
            fig.add_shape(type="line", x0=a, x1=b, y0=name, y1=name, line=dict(color=col, width=2), layer="below",
                          row=1, col=2)
        rising = pd.isna(a) or pd.isna(b) or b >= a
        for v, open_, lab in ((a, True, "2022"), (b, False, f"12 months to {ttm_month()}")):
            if pd.isna(v):
                continue
            # labels sit outside the pair: earlier value on its far side, latest on the other
            pos = ("middle left" if open_ else "middle right") if rising else ("middle right" if open_ else "middle left")
            fig.add_trace(go.Scatter(
                x=[v], y=[name], mode="markers+text", showlegend=False, cliponaxis=False,
                marker=dict(size=13, color=LIGHT["surface"] if open_ else col,
                            line=dict(width=2.5, color=col if open_ else LIGHT["surface"])),
                text=[f" {v:.1f}× " if v < 10 else f" {v:.0f}× "], textposition=pos,
                textfont=dict(size=11, color=ink),
                hovertemplate=f"{name}<br>{lab}: %{{x:.1f}}×<extra></extra>"), row=1, col=2)
    fig.update_xaxes(type="log", range=[0, 2.6], tickvals=[1, 2, 5, 10, 20, 50, 100, 200],
                     ticktext=["1×", "2×", "5×", "10×", "20×", "50×", "100×", "200×"], row=1, col=2)
    fig.update_yaxes(categoryorder="array", categoryarray=[names.get(t, ic[ic.ticker == t].company.iloc[0])
                                                           for t in order], row=1, col=2)
    fig.add_annotation(xref="x2 domain", yref="y2 domain", x=0, y=-0.2, xanchor="left", showarrow=False,
                       align="left", font=dict(size=11, color=ink2),
                       text=f"○ 2022   ● 12 months to {ttm_month()} (Oracle to Aug)<br>Expensed interest only; interest capitalised "
                            "into construction<br>is left out.")
    fig.update_layout(
        title=dict(text="Each dollar of hyperscaler capex since 2023 has come with about 29 cents of extra yearly EBITDA, "
                        "near the carriers' 34% at the same stage;<br>interest is small next to EBITDA for most, but "
                        "CoreWeave's EBITDA covers its interest only 2.5 times",
                   font=dict(size=17)),
        margin=dict(l=210, r=90, t=150, b=140), height=640,
        annotations=list(fig.layout.annotations) + [dict(
            xref="paper", yref="paper", x=0, y=-0.32, xanchor="left", showarrow=False, align="left",
            font=dict(size=10, color=ink2),
            text="Sources: followup_returns.csv, followup_interest_coverage.csv (XBRL panel; telecom 10-Ks P13). "
                 "Capex incl. finance-lease assets taken on. Profit growth is credited wholly to the capex.")])
    pd.concat([r.assign(chart="returns"), ic.assign(chart="coverage")]).to_csv(
        FIGURES / "p23_returns_and_coverage.csv", index=False)
    return save(fig, "p23_returns_and_coverage", width=1300, height=640)


GPU_LAUNCH = {"A100 80GB": "Nov 2020", "H100 SXM": "Mar 2023", "B200": "2025"}  # first cloud availability


def gpu_rental_prices() -> list[Path]:
    """S1: on-demand GPU rental list prices by provider, one panel per GPU generation."""
    d = pd.read_csv(REFERENCE / "gpu_rental_prices.csv")
    d["date"] = pd.to_datetime(d.month + "-15")
    gpus = ["A100 80GB", "H100 SXM", "B200"]
    provs = {"CoreWeave": CATEGORICAL[1], "Lambda": CATEGORICAL[2], "RunPod": CATEGORICAL[3]}
    d[d.gpu.isin(gpus)].to_csv(FIGURES / "s1_gpu_rental_prices.csv", index=False)
    fig = make_subplots(rows=1, cols=3, shared_yaxes=True, horizontal_spacing=0.035,
                        subplot_titles=[f"<b>{g}</b> (in clouds from {GPU_LAUNCH[g]})" for g in gpus])
    for c, g in enumerate(gpus, start=1):
        ends = d[d.gpu == g].sort_values("date").groupby("provider").usd_per_gpu_hour.last().sort_values()
        shift, prev = {}, None
        for prov, v in ends.items():  # end labels closer than $0.45: push the higher one up
            shift[prov] = 0 if prev is None or v - prev[1] > 0.45 else shift[prev[0]] + 14
            prev = (prov, v)
        for prov, col in provs.items():
            x = d[(d.gpu == g) & (d.provider == prov)].set_index("date").usd_per_gpu_hour.sort_index()
            if x.empty:
                continue
            full = x.reindex(pd.date_range(x.index.min(), x.index.max(), freq="MS") + pd.Timedelta(days=14))
            fig.add_trace(go.Scatter(
                x=full.index, y=full.values, mode="lines", line=dict(color=col, width=2.5, shape="hv"),
                name=prov, legendgroup=prov, showlegend=c == 1, connectgaps=False,
                hovertemplate=f"{prov} · {g}<br>%{{x|%b %Y}}: $%{{y:.2f}} per GPU-hour<extra></extra>"), row=1, col=c)
            fig.add_trace(go.Scatter(x=[x.index[-1]], y=[x.iloc[-1]], mode="markers+text", text=[f"${x.iloc[-1]:.2f}"],
                                     textposition="middle right", textfont=dict(size=11, color=LIGHT["ink"]),
                                     marker=dict(size=8, color=col, line=dict(width=2, color=LIGHT["surface"])),
                                     showlegend=False, hoverinfo="skip", cliponaxis=False), row=1, col=c)
            if shift.get(prov):
                fig.data[-1].text = [""]
                fig.add_annotation(x=x.index[-1], y=x.iloc[-1], text=f"${x.iloc[-1]:.2f}", showarrow=False,
                                   xanchor="left", xshift=8, yshift=shift[prov], font=dict(size=11, color=LIGHT["ink"]),
                                   row=1, col=c)
        fig.update_xaxes(range=["2022-06-01", "2027-04-01"], dtick="M12", tickformat="%Y", showgrid=False, row=1, col=c)
    fig.update_yaxes(title="US$ per GPU-hour, on-demand list price", tickprefix="$", range=[0, 15.5], row=1, col=1)
    fig.update_layout(
        title=dict(text="GPU rental list prices rose in 2026 at all three clouds, for six-year-old A100s as well as new"
                        " chips<br><sup>On-demand list price per GPU-hour, read from Internet Archive copies of each"
                        " cloud's price page, one a month. CoreWeave 2022–24 includes the CPU and memory its 2025 node"
                        " gives each GPU.<br>List prices for hourly capacity, the marginal market: most AI capacity"
                        " is sold on multi-year contracts at prices that are not public. Gaps: months the archive"
                        " kept no price.</sup>", yref="container", y=0.97, yanchor="top"),
        legend=dict(orientation="h", x=0, y=-0.12, yanchor="top"), margin=dict(l=80, r=60, t=125, b=100),
        hovermode="closest")
    return save(fig, "s1_gpu_rental_prices", width=1400, height=620)


def _fy_label(t: str, fy: int) -> str:
    return f"FY{fy} (to May)" if t == "ORCL" else str(fy)


def capex_vs_guidance() -> list[Path]:
    """S2: latest quarter's capex vs the average a quarter the rest of the year must run at to meet written guidance."""
    d = pd.read_csv(PROCESSED / "capex_tracker.csv")
    d = d[d.implied_per_quarter_busd.notna()].sort_values("implied_vs_latest").reset_index(drop=True)
    d.to_csv(FIGURES / "s2_capex_vs_guidance.csv", index=False)
    up, down = CATEGORICAL[0], CATEGORICAL[1]
    fig = go.Figure()
    for i, r in d.iterrows():
        y = f"<b>{r.company}</b><br><span style='font-size:11px'>{_fy_label(r.ticker, r.fiscal_year)} · "\
            f"{4 - r.quarters_reported} quarter{'s' if 4 - r.quarters_reported > 1 else ''} left · guidance of "\
            f"{pd.Timestamp(r.guidance_filed):%-d %b %Y}</span>"
        col = up if r.implied_vs_latest > 0 else down
        fig.add_trace(go.Scatter(x=[r.latest_quarter_busd, r.implied_per_quarter_busd], y=[y, y], mode="lines",
                                 line=dict(color=LIGHT["axis"], width=2), showlegend=False, hoverinfo="skip"))
        fig.add_trace(go.Scatter(
            x=[r.latest_quarter_busd], y=[y], mode="markers", name="Latest quarter reported",
            marker=dict(size=12, color=LIGHT["surface"], line=dict(color=LIGHT["ink2"], width=2.5)),
            showlegend=i == 0, legendgroup="latest",
            hovertemplate=f"{r.company}: latest quarter (to {r.latest_quarter_end}) ${r.latest_quarter_busd:.1f}B"
                          "<extra></extra>"))
        lo, hi = r.implied_per_quarter_low_busd, r.implied_per_quarter_high_busd
        fig.add_trace(go.Scatter(
            x=[r.implied_per_quarter_busd], y=[y], mode="markers",
            name=("Needed a quarter for the rest of the year: more than the latest" if r.implied_vs_latest > 0 else
                  "Needed a quarter for the rest of the year: less than the latest") + " (midpoint; bar: range)",
            marker=dict(size=13, color=col, line=dict(color=LIGHT["surface"], width=2)),
            error_x=dict(type="data", symmetric=False, array=[hi - r.implied_per_quarter_busd],
                         arrayminus=[r.implied_per_quarter_busd - lo], color=col, thickness=2, width=6),
            showlegend=bool(i == 0 or (r.implied_vs_latest > 0) != (d.implied_vs_latest.iloc[i - 1] > 0)),
            legendgroup=f"implied{r.implied_vs_latest > 0}",
            hovertemplate=(f"{r.company}: guidance ${r.guide_low_busd:g}–{r.guide_high_busd:g}B for the year, "
                           f"${r.ytd_busd:.1f}B spent so far<br>needs ${r.implied_per_quarter_busd:.1f}B a quarter "
                           f"(${lo:.1f}–{hi:.1f}B)<extra></extra>")))
        word = "up" if r.implied_vs_latest > 0 else "down"
        fig.add_annotation(x=max(r.latest_quarter_busd, hi), y=y, xanchor="left", xshift=14, showarrow=False,
                           text=f"&#36;{r.latest_quarter_busd:.1f}B → &#36;{r.implied_per_quarter_busd:.1f}B, "
                                f"<b>{word} {abs(r.implied_vs_latest):.0%}</b>",
                           font=dict(size=12, color=LIGHT["ink"]))
    fig.update_xaxes(title="US$ billion of capex a quarter", tickprefix="$", rangemode="tozero",
                     range=[0, d[["latest_quarter_busd", "implied_per_quarter_high_busd"]].max().max() * 1.45])
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_layout(
        title=dict(text="To meet their written guidance, Meta, CoreWeave and Nebius must spend more a quarter for the"
                        " rest of the year; Amazon and Oracle can spend less<br><sup>Latest quarter's capex (ring) vs"
                        " the average a quarter the rest of the fiscal year must run at to reach the latest full-year"
                        " guidance in an earnings release (dot).<br>Each company's own capex basis: Meta includes"
                        " finance-lease principal; Amazon is net of proceeds and incentives. Guidance given only on"
                        " earnings calls is not included, so some figures may since have been raised.</sup>",
                   yref="container", y=0.97, yanchor="top"),
        legend=dict(orientation="h", x=0, y=-0.15, yanchor="top", traceorder="normal"), margin=dict(l=330, r=40, t=130, b=130),
        hovermode="closest")
    return save(fig, "s2_capex_vs_guidance", width=1300, height=640)


def guidance_history() -> list[Path]:
    """S2: every written full-year capex guidance statement, by company and fiscal year, with the actual."""
    g = pd.read_csv(REFERENCE / "capex_guidance.csv", parse_dates=["filed"])
    va = pd.read_csv(PROCESSED / "capex_guidance_vs_actual.csv")
    order = [t for t in ["META", "GOOGL", "AMZN", "ORCL", "CRWV", "NBIS"] if t in set(g.ticker)]
    years = sorted(g.fiscal_year.unique())
    ycol = {y: CATEGORICAL[i] for i, y in enumerate(years)}
    g.to_csv(FIGURES / "s2_guidance_history.csv", index=False)
    fig = make_subplots(rows=2, cols=3, subplot_titles=[f"<b>{COMPANIES[t][0]}</b>" for t in order],
                        horizontal_spacing=0.07, vertical_spacing=0.17)
    shown = set()
    for k, t in enumerate(order):
        row, col = k // 3 + 1, k % 3 + 1
        for fy, s in g[g.ticker == t].groupby("fiscal_year"):
            c = ycol[fy]
            lab = _fy_label(t, fy) if t == "ORCL" else str(fy)
            fig.add_trace(go.Scatter(
                x=s.filed, y=s.mid_busd, mode="lines+markers", line=dict(color=c, width=2),
                marker=dict(size=9, color=c, line=dict(color=LIGHT["surface"], width=2)),
                error_y=dict(type="data", symmetric=False, array=s.high_busd - s.mid_busd,
                             arrayminus=s.mid_busd - s.low_busd, color=c, thickness=2, width=4),
                name=f"Guidance for {fy}", legendgroup=str(fy), showlegend=fy not in shown,
                customdata=np.c_[s.low_busd, s.high_busd, s.change],
                hovertemplate=f"{COMPANIES[t][0]} {lab}<br>%{{x|%-d %b %Y}}: $%{{customdata[0]:g}}–%{{customdata[1]:g}}B"
                              " (%{customdata[2]})<extra></extra>"), row=row, col=col)
            shown.add(fy)
            a = va[(va.ticker == t) & (va.fiscal_year == fy)]
            if len(a):
                fye = COMPANIES[t][2]
                x = pd.Timestamp(year=fy, month=fye, day=1) + pd.offsets.MonthEnd(0) + pd.Timedelta(days=35)
                v = float(a.actual_busd.iloc[0])
                fig.add_trace(go.Scatter(
                    x=[x], y=[v], mode="markers+text", text=[f"${v:.0f}B"], textposition="middle right",
                    textfont=dict(size=10, color=LIGHT["ink"]),
                    marker=dict(symbol="diamond", size=11, color=LIGHT["surface"], line=dict(color=c, width=2.5)),
                    name="Actual for the year", legendgroup="actual", showlegend=False,
                    hovertemplate=f"{COMPANIES[t][0]} {lab} actual: ${v:.1f}B<extra></extra>", cliponaxis=False),
                    row=row, col=col)
        fig.update_yaxes(tickprefix="$", ticksuffix="B", rangemode="tozero", row=row, col=col)
        fig.update_xaxes(range=["2022-12-01", "2027-03-31"], dtick="M12", tickformat="%Y", showgrid=False,
                         ticklabelstandoff=8, row=row, col=col)
    fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", name="Actual for the year (colour of its year)",
                             marker=dict(symbol="diamond", size=11, color=LIGHT["surface"],
                                         line=dict(color=LIGHT["ink2"], width=2.5)), legendgroup="actual"), row=1, col=1)
    fig.update_layout(
        title=dict(text="Meta raised its written capex guidance at all 10 updates in 2024–2026, after cutting it in"
                        " 2023, and spent above its first range in 2024 and 2025<br><sup>Full-year capex guidance in each earnings release"
                        " (dot: midpoint; bar: range) and the year's actual (diamond), US$ billion, each company's own"
                        " basis; Oracle's fiscal years end in May.<br>Only guidance written in SEC filings; companies also update guidance on earnings"
                        " calls (Microsoft only there), which is not shown.</sup>",
                   yref="container", y=0.97, yanchor="top"),
        legend=dict(orientation="h", x=0, y=-0.1, yanchor="top"), margin=dict(l=60, r=50, t=135, b=90),
        hovermode="closest")
    return save(fig, "s2_guidance_history", width=1400, height=820)


def ai_labs() -> list[Path]:
    """S3: the AI labs' revenue, money raised, compute commitments and capex; Anthropic's revenue vs commitments due."""
    s = pd.read_csv(PROCESSED / "ai_labs_summary.csv").set_index("lab")
    fin = pd.read_csv(REFERENCE / "ai_lab_financials.csv")
    labs = ["Anthropic", "OpenAI", "xAI"]
    measures = [  # (column, label, colour)
        ("annual_revenue_musd", "Revenue, annualised", CATEGORICAL[0]),
        ("capex_9m2026_musd", "Capex, Jan–Sep 2026", CATEGORICAL[3]),
        ("raised_since_2024_musd", "Money raised since 2024", CATEGORICAL[1]),
        ("commitments_musd", "Compute commitments", CATEGORICAL[2]),
    ]
    filed = {  # is the value from an SEC filing?
        ("OpenAI", "annual_revenue_musd"): False, ("OpenAI", "raised_since_2024_musd"): False,
        ("OpenAI", "commitments_musd"): False,
    }
    rows = []
    for lab in labs:
        for col, label, colour in measures:
            v = s.loc[lab, col]
            rows.append(dict(lab=lab, measure=label, value_busd=None if pd.isna(v) else v / 1000,
                             from_filing=filed.get((lab, col), True), colour=colour))
    d = pd.DataFrame(rows)
    q = fin[(fin.lab == "Anthropic") & (fin.metric == "revenue") & fin.period.str.match(r"^\d{4}Q\d$")].copy()
    due_q = s.loc["Anthropic", "commitments_next_12m_musd"] / 4 / 1000
    out = pd.concat([d.drop(columns="colour"), q.assign(measure="Anthropic quarterly revenue",
                                                        value_busd=q.value_musd / 1000, from_filing=True)
                     [["lab", "measure", "period", "value_busd", "from_filing"]]], ignore_index=True)
    out.to_csv(FIGURES / "s3_ai_labs.csv", index=False)

    fig = make_subplots(rows=1, cols=2, column_widths=[0.6, 0.4], horizontal_spacing=0.1,
                        subplot_titles=["<b>Revenue, money raised, capex and commitments</b> (US$ billion)",
                                        "<b>Anthropic: revenue a quarter vs commitments due</b>"])
    for col, label, colour in measures:
        sub = d[d.measure == label]
        y = [[r.lab for r in sub.itertuples()], [label] * len(sub)]
        fig.add_trace(go.Bar(
            x=sub.value_busd, y=y, orientation="h", name=label, marker_color=colour,
            marker_line=dict(color=colour, width=1),
            marker_pattern=dict(shape=["" if f else "/" for f in sub.from_filing], fgcolor=LIGHT["surface"],
                                fillmode="overlay", solidity=0.4, size=8),
            hovertemplate="%{y}: $%{x:,.1f}B<extra></extra>"), row=1, col=1)
    oai_filed = s.loc["OpenAI", "commitments_in_filings_musd"] / 1000
    fig.add_trace(go.Bar(x=[oai_filed], y=[["OpenAI"], ["Compute commitments"]], orientation="h",
                         marker_color=CATEGORICAL[2], showlegend=False,
                         hovertemplate=f"OpenAI: ${oai_filed:,.0f}B disclosed in its suppliers' filings<extra></extra>"),
                  row=1, col=1)
    fig.add_trace(go.Bar(x=[0], y=[["Anthropic"], ["Revenue, annualised"]], name="Hatched: not from an SEC filing "
                         "(company statement or press report)", marker_color=LIGHT["ink2"], hoverinfo="skip",
                         marker_pattern=dict(shape="/", fgcolor=LIGHT["surface"], fillmode="overlay", solidity=0.4,
                                             size=8)), row=1, col=1)
    text = {
        ("Anthropic", "Revenue, annualised"): f"&#36;{s.loc['Anthropic', 'annual_revenue_musd'] / 1000:.0f}B (Q3 × 4)",
        ("Anthropic", "Capex, Jan–Sep 2026"): f"&#36;{s.loc['Anthropic', 'capex_9m2026_musd'] / 1000:.1f}B: rents "
                                               "and leases its compute",
        ("Anthropic", "Compute commitments"): f"&#36;{s.loc['Anthropic', 'commitments_musd'] / 1000:.0f}B, "
                                              f"<b>{s.loc['Anthropic', 'commitments_x_revenue']:.0f}×</b> revenue",
        ("OpenAI", "Revenue, annualised"): f"&#36;{s.loc['OpenAI', 'annual_revenue_musd'] / 1000:.0f}B (Sep run rate, "
                                           "reported)",
        ("OpenAI", "Capex, Jan–Sep 2026"): "not disclosed",
        ("OpenAI", "Compute commitments"): f"&#36;{s.loc['OpenAI', 'commitments_musd'] / 1e6:.1f}T (CEO, Nov 2025), "
                                           f"<b>{s.loc['OpenAI', 'commitments_x_revenue']:.0f}×</b>; solid: "
                                           f"&#36;{oai_filed:.0f}B in suppliers' filings, "
                                           f"<b>{s.loc['OpenAI', 'commitments_in_filings_x_revenue']:.0f}×</b>",
        ("xAI", "Revenue, annualised"): f"&#36;{s.loc['xAI', 'annual_revenue_musd'] / 1000:.0f}B (AI segment, Q3 × 4)",
        ("xAI", "Capex, Jan–Sep 2026"): f"&#36;{s.loc['xAI', 'capex_9m2026_musd'] / 1000:.0f}B, "
                                        f"<b>{s.loc['xAI', 'capex_x_revenue_9m2026']:.1f}×</b> its revenue",
        ("xAI", "Compute commitments"): f"&#36;{s.loc['xAI', 'commitments_musd'] / 1000:.0f}B (SpaceX, all "
                                        "businesses): builds rather than rents",
    }
    for r in d.itertuples():
        v = 0 if pd.isna(r.value_busd) else r.value_busd
        t = text.get((r.lab, r.measure), f"&#36;{v:,.0f}B")
        fig.add_trace(go.Scatter(x=[v], y=[[r.lab], [r.measure]], mode="text", text=[t],
                                 textposition="middle right", textfont=dict(size=11, color=LIGHT["ink"]),
                                 showlegend=False, hoverinfo="skip", cliponaxis=False), row=1, col=1)
    fig.update_xaxes(range=[0, 2150], tickprefix="$", ticksuffix="B", row=1, col=1)
    fig.update_yaxes(autorange="reversed", showgrid=False, tickfont=dict(size=12), row=1, col=1)

    qlab = [p.replace("Q", " Q") for p in q.period]
    fig.add_trace(go.Bar(x=qlab, y=q.value_musd / 1000, marker_color=CATEGORICAL[0], showlegend=False,
                         text=[f"&#36;{v / 1000:.1f}B" for v in q.value_musd], textposition="outside",
                         textfont=dict(size=11, color=LIGHT["ink"]), cliponaxis=False,
                         hovertemplate="%{x}: revenue $%{y:.1f}B<extra></extra>"), row=1, col=2)
    fig.add_hline(y=due_q, line=dict(color=CATEGORICAL[2], width=2, dash="dash"), row=1, col=2)
    fig.add_annotation(x=0, y=due_q, xref="x2 domain", yref="y2", xanchor="left", yanchor="bottom", showarrow=False,
                       text=f"Commitments due in the 12 months after Sep 2026:<br>&#36;{due_q * 4:.1f}B, or "
                            f"&#36;{due_q:.1f}B a quarter on average", align="left",
                       font=dict(size=11, color=LIGHT["ink"]))
    fig.update_yaxes(tickprefix="$", ticksuffix="B", range=[0, 24], row=1, col=2)
    fig.update_layout(
        barmode="overlay", bargap=0.25,
        title=dict(text="Anthropic's compute commitments are 13 times its annualised revenue and OpenAI's 8 to 28 "
                        "times; xAI spent 3.7 times its revenue on capex this year<br><sup>Anthropic and xAI (inside "
                        "SpaceX) now file with the SEC; OpenAI's figures are its own statements and press reports "
                        "(hatched), except the $410B its suppliers disclose.<br>Commitments are multi-year (Anthropic"
                        "'s run to 2045); revenue is the latest quarter × 4 or the latest reported run rate. xAI's "
                        "segment also holds X (formerly Twitter).</sup>", yref="container", y=0.97, yanchor="top"),
        legend=dict(orientation="h", x=0, y=-0.1, yanchor="top"), margin=dict(l=300, r=40, t=135, b=95),
        hovermode="closest")
    return save(fig, "s3_ai_labs", width=1600, height=720)


def social_card() -> list[Path]:
    """Social card (1200 x 630, Open Graph / X): the headline number beside a compact hero chart."""
    from acb.models.hero import AI_START, TELECOM_START, aligned
    a = aligned()
    h = a[a.series == "Hyperscalers"].sort_values("year")
    c = a[(a.series == "Telecom carriers") & (a.basis == "as_reported")].sort_values("year")
    blue, purple = GROUP_COLORS["Hyperscalers"], GROUP_COLORS["Telecom carriers"]
    hz, cz = h.iloc[-1], c.loc[c.capex_to_ocf.idxmax()]
    ink, ink2 = LIGHT["ink"], LIGHT["ink2"]

    fig = go.Figure()
    fig.add_hline(y=1, line=dict(color=LIGHT["axis"], width=1.5, dash="dash"))
    for d, color, name in ((c, purple, "Telecom carriers"), (h, blue, "Hyperscalers")):
        fig.add_trace(go.Scatter(x=d.year_from_start, y=d.capex_to_ocf, mode="lines+markers", name=name,
                                 line=dict(color=color, width=4),
                                 marker=dict(size=10, color=color, line=dict(width=2, color=LIGHT["surface"]))))
    fig.add_annotation(x=hz.year_from_start, y=hz.capex_to_ocf, text=f"<b>Hyperscalers</b><br>{hz.capex_to_ocf:.0%}",
                       xanchor="left", yanchor="top", xshift=10, yshift=-6, showarrow=False, align="left",
                       font=dict(size=17, color=ink))
    fig.add_annotation(x=cz.year_from_start, y=cz.capex_to_ocf, text=f"<b>Telecom carriers</b> {cz.capex_to_ocf:.0%}"
                       f" ({int(cz.year)})", xanchor="center", yanchor="bottom", yshift=10, showarrow=False,
                       font=dict(size=17, color=ink))
    fig.add_annotation(x=h.year_from_start.min(), y=1, text="capex = operating cash flow", xanchor="left",
                       yanchor="bottom", showarrow=False, font=dict(size=14, color=ink2))
    left = dict(xref="paper", yref="paper", x=-(560 - 64) / (1200 - 560 - 110), xanchor="left", showarrow=False, align="left")
    fig.add_annotation(**left, y=1.0, yanchor="top", text="<b>Building Ahead of Demand</b>",
                       font=dict(size=30, color=ink))
    fig.add_annotation(**left, y=0.83, yanchor="top", text="Is the AI capex boom a bubble?", font=dict(size=22, color=ink2))
    fig.add_annotation(**left, y=0.62, yanchor="top", text=f"<b>{hz.capex_to_ocf:.0%}</b>", font=dict(size=110, color=blue))
    fig.add_annotation(**left, y=0.24, yanchor="top",
                       text=f"of operating cash flow spent on capex<br>by Microsoft, Alphabet, Amazon, Meta<br>"
                            f"and Oracle in the 12 months to Sep {hz.year}.<br>Telecom carriers peaked at {cz.capex_to_ocf:.0%} in "
                            f"{int(cz.year)}.", font=dict(size=19, color=ink))
    fig.add_annotation(**left, y=-0.2, yanchor="bottom", text="johnpospisil.github.io/ai-capex-bubble · "
                       "data from SEC filings", font=dict(size=15, color=ink2))
    fig.update_layout(
        showlegend=False, width=1200, height=630, margin=dict(l=560, r=110, t=70, b=110),
        xaxis=dict(title=dict(text=f"Years from boom start (AI {AI_START} · telecom {TELECOM_START} = 0)",
                              font=dict(size=15)), dtick=2, showgrid=False, tickfont=dict(size=14), zeroline=False,
                   range=[h.year_from_start.min() - 0.5, c.year_from_start.max() + 0.6]),
        yaxis=dict(tickformat=".0%", range=[0, 1.65], dtick=0.5, tickfont=dict(size=14)),
    )
    png = FIGURES / "social_card.png"
    fig.write_image(png, width=1200, height=630, scale=1)
    return [png]


if __name__ == "__main__":
    for fn in (social_card, tag_availability_heatmap, capex_stacked, macro_context, commitments_vs_capex, leases_not_commenced, deal_network,
               bonds_and_leases, funding_gap, telecom_capex, ratio_small_multiples,
               hero_capex_to_ocf, hero_alignment_sensitivity, depreciation_effect, model_check,
               required_revenue_fan, robustness, fragile_end, returns_and_coverage, gpu_rental_prices,
               capex_vs_guidance, guidance_history, ai_labs):
        for p in fn():
            print(p)
