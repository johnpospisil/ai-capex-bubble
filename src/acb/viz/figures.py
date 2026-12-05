"""Report figures. Each function writes PNG (static) + HTML (interactive) to report/figures/."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go

from acb.companies import COMPANIES, GROUP_ORDER
from acb.config import FIGURES, INTERIM
from acb.viz.theme import LIGHT, NEUTRAL, SEQ_BLUE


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


if __name__ == "__main__":
    for p in tag_availability_heatmap():
        print(p)
