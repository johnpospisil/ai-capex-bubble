"""Report figures. Each function writes PNG (static) + HTML (interactive) to report/figures/."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from acb.companies import COMPANIES, GROUP_ORDER
from acb.config import FIGURES, INTERIM, PROCESSED
from acb.viz.theme import CATEGORICAL, LIGHT, NEUTRAL, SEQ_BLUE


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
    df = pd.read_csv(INTERIM / "tag_availability.csv", parse_dates=["first_end", "last_end"])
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
        title=dict(text="Computer investment is now a larger share of GDP than telecom gear was at the 2000 peak"
                        "<br><sup>Quarterly, seasonally adjusted annual rates. Data-centre construction is reported from 2014.</sup>"),
        showlegend=False,  # every series is direct-labelled; panel B's single series is named by its title
        margin=dict(l=70, r=170, t=120, b=80), height=760,
    )
    fig.add_annotation(text="Sources: BEA NIPA (Table 5.3.5 and underlying detail), U.S. Census Bureau C30 construction "
                            "spending. Pulled from the agencies directly.",
                       xref="paper", yref="paper", x=0, y=-0.08, yanchor="top", showarrow=False, xanchor="left",
                       font=dict(size=10, color=LIGHT["ink2"]))
    return save(fig, "p07_macro_context", width=1200, height=760)


if __name__ == "__main__":
    for fn in (tag_availability_heatmap, capex_stacked, macro_context):
        for p in fn():
            print(p)
