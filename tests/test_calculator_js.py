"""P20: the browser calculator (report/js/calculator.js) reproduces the Python model (P17)."""
import json
import shutil
import subprocess

import pandas as pd
import pytest

from acb.config import PROCESSED, ROOT
from acb.models.required_revenue import (
    HYPERSCALERS,
    PRESETS,
    TTM_END,
    ai_capex,
    required_run_rate,
    treasury_latest,
)

JS = ROOT / "report" / "js" / "calculator.js"
INPUTS = ROOT / "report" / "data" / "required_revenue_inputs.json"

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")


def run_js(params: list[dict]) -> list[list[dict]]:
    script = (
        f"import {{ required }} from {json.dumps(JS.as_uri())};"
        f"import {{ readFileSync }} from 'node:fs';"
        f"const inputs = JSON.parse(readFileSync({json.dumps(str(INPUTS))}, 'utf8'));"
        f"const ps = {json.dumps(params)};"
        "console.log(JSON.stringify(ps.map(p => required(inputs, p))));"
    )
    out = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@pytest.fixture(scope="module")
def grid():
    return pd.read_csv(PROCESSED / "required_revenue_quarterly.csv")


def _python(p: dict) -> pd.Series:
    """Hyperscaler requirement from the Python model for any parameters."""
    ai = ai_capex()[list(HYPERSCALERS)].sum(axis=1)
    r = treasury_latest()[0] + p["spread"]
    v = required_run_rate(ai.to_numpy() * p["ai_share"], p["life"], r, p["margin"])
    return pd.Series(v, index=ai.index.astype(str))


def test_every_preset_matches_python():
    names = list(PRESETS)
    res = run_js([dict(PRESETS[n], neoclouds=False, leases=False) for n in names])
    for n, rows in zip(names, res, strict=True):
        py = _python(PRESETS[n])
        for r in rows:
            assert r["hyperscalers"] == pytest.approx(py[r["quarter"]], rel=1e-4, abs=0.5), (n, r["quarter"])


def test_central_matches_published_grid(grid):
    rows = run_js([dict(PRESETS["P17 central case"], neoclouds=False, leases=False)])[0]
    g = grid[grid.is_central].set_index("quarter").required_hyperscalers_musd
    for r in rows:
        assert r["hyperscalers"] == pytest.approx(g[r["quarter"]], rel=1e-4, abs=0.1)


def test_neocloud_and_lease_layers_match(grid):
    latest = pd.read_csv(PROCESSED / "required_revenue_latest.csv")
    c = latest[latest.is_central].iloc[0]
    rows = run_js([dict(PRESETS["P17 central case"], neoclouds=True, leases=True)])[0]
    last = next(r for r in rows if r["quarter"] == TTM_END)
    assert last["neoclouds"] == pytest.approx(c.required_neoclouds_musd, rel=1e-4)
    assert last["leases"] == pytest.approx(c.required_leases_musd, rel=1e-3)


def test_bull_margin_scales_inversely():
    a, b = run_js([dict(PRESETS["Bull"], neoclouds=False, leases=False),
                   dict(PRESETS["Bull"], margin=0.325, neoclouds=False, leases=False)])
    la, lb = (next(r for r in x if r["quarter"] == TTM_END) for x in (a, b))
    assert lb["hyperscalers"] == pytest.approx(2 * la["hyperscalers"], rel=1e-9)


def test_projection_flat_and_growing():
    flat, grow = run_js([dict(PRESETS["P17 central case"], growth=0.0, to="2028Q4"),
                         dict(PRESETS["P17 central case"], growth=0.3, to="2028Q4")])
    assert flat[-1]["quarter"] == "2028Q4" and flat[-1]["projected"]
    assert flat[-1]["cloud_ttm"] is None  # no revenue forecast
    i = next(k for k, r in enumerate(flat) if r["quarter"] == TTM_END)
    # flat capex keeps adding vintages, so the requirement still rises; growth raises it further
    assert flat[-1]["hyperscalers"] > flat[i]["hyperscalers"]
    assert grow[-1]["hyperscalers"] > flat[-1]["hyperscalers"]
    assert grow[i]["hyperscalers"] == pytest.approx(flat[i]["hyperscalers"])  # history unchanged
