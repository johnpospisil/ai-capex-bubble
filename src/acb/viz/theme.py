"""Shared chart theme: the dataviz skill's validated reference palette.

Categorical slots are assigned in fixed order and follow the entity, never its rank.
"""
from __future__ import annotations

import plotly.graph_objects as go
import plotly.io as pio

FONT = 'system-ui, -apple-system, "Segoe UI", sans-serif'

LIGHT = {
    "surface": "#ffffff",
    "page": "#f9f9f9",
    "ink": "#191919",
    "ink2": "#666666",
    "grid": "#e7e7e7",
    "axis": "#c2c2c2",
}

CATEGORICAL = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]

SEQ_BLUE = {
    100: "#cce3fd", 150: "#b6d5f8", 200: "#9dc8f7", 250: "#84b9f3", 300: "#6aabf1", 350: "#519ced",
    400: "#338ced", 450: "#257de0", 500: "#2370cd", 550: "#1b64be", 600: "#1757ac", 650: "#0f4a96",
    700: "#0e3d7e",
}
NEUTRAL = "#efefef"

# Company groups across both eras get the eight categorical slots in fixed order; Apple, the control,
# is a neutral reference line (grey, dashed), not a ninth hue.
GROUP_COLORS = {
    "Hyperscalers": CATEGORICAL[0],
    "Neoclouds": CATEGORICAL[1],
    "Chip & server vendors": CATEGORICAL[2],
    "Data-centre landlords": CATEGORICAL[3],
    "Telecom fibre & CLECs": CATEGORICAL[4],
    "Telecom data centres": CATEGORICAL[5],
    "Telecom carriers": CATEGORICAL[6],
    "Telecom vendors": CATEGORICAL[7],
    "Control (Apple)": "#8a8a8a",
}

TEMPLATE = go.layout.Template(
    layout=go.Layout(
        font=dict(family=FONT, color=LIGHT["ink"], size=13),
        paper_bgcolor=LIGHT["surface"],
        plot_bgcolor=LIGHT["surface"],
        colorway=CATEGORICAL,
        title=dict(font=dict(size=18), x=0, xanchor="left"),
        xaxis=dict(gridcolor=LIGHT["grid"], linecolor=LIGHT["axis"], tickfont=dict(color=LIGHT["ink2"]),
                   zeroline=False),
        yaxis=dict(gridcolor=LIGHT["grid"], linecolor=LIGHT["axis"], tickfont=dict(color=LIGHT["ink2"]),
                   zeroline=False),
        legend=dict(font=dict(color=LIGHT["ink2"])),
        hoverlabel=dict(font=dict(family=FONT)),
        margin=dict(l=60, r=30, t=80, b=60),
    )
)
pio.templates["acb"] = TEMPLATE
pio.templates.default = "acb"
