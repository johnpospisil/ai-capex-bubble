"""Quarterly refresh (P25): move the analysis window forward and write a changelog of changed numbers.

Used by .github/workflows/quarterly_refresh.yml, after the SEC data has been pulled again and the panel rebuilt:

    uv run python -m acb.build.refresh window      # set TTM_END to the latest quarter all hyperscalers reported
    ... make models qa docs figures test ...
    uv run python -m acb.build.refresh changelog   # compare with the committed files -> refresh_changelog.md

"Before" is the version of each file in the last commit (git HEAD); "after" is the file on disk. Nothing here
downloads anything.
"""

from __future__ import annotations

import io
import re
import subprocess
import sys

import pandas as pd

from acb.config import PROCESSED, ROOT, TTM_END_DEFAULT

HYP = ("MSFT", "GOOGL", "AMZN", "META", "ORCL")
CONFIG = ROOT / "src" / "acb" / "config.py"
CHANGELOG = ROOT / "refresh_changelog.md"

HAND_CURATED = [
    ("data/reference/nebius_quarterly.csv", ("Nebius quarters from its 6-K earnings releases (no quarterly XBRL); "
     "add the new quarter and its 6-K to `EXTRA_DOCS` in `ingest/filing_text.py`.")),
    ("models/required_revenue.py: DISCLOSED", "AI revenue run rates from 8-K earnings releases (Microsoft, AWS)."),
    ("data/reference/ai_lab_revenue.csv", "AI labs' reported revenue run rates (press; label as reported)."),
    ("data/reference/deals.csv", "New AI deals: parties, size, structure, filed or reported."),
    ("data/reference/bond_issues.csv", "New bond issues from 424B prospectuses, 8-K Item 2.03 and 6-Ks."),
    ("data/reference/commitments.csv", ("Leases not yet commenced and purchase commitments: check every company's "
     "latest filing was picked up and its quote checked.")),
    ("data/reference/useful_life_changes.csv", "Any new server useful-life change (10-K/10-Q depreciation notes)."),
    ("data/reference/server_assets.csv", "Server and network PP&E class at the new year-end (10-K only)."),
    ("data/reference/noncash_ppe.csv", "Non-cash PP&E additions, at a new fiscal year-end."),
    ("data/reference/xbrl_fact_exclusions.csv", ("Filer tagging errors found in the revised history above "
     "(checked against the printed table, quoted).")),
    ("build/capex_guidance.py: GUIDANCE", ("Capex guidance in the new earnings releases: see the section above; "
     "add each statement with its quote, then check the tracker page text.")),
    ("build/ai_labs.py", ("AI labs: Anthropic's and SpaceX's new 10-Qs (revenue, AI-segment capex, commitments), "
     "OpenAI's announcements and suppliers' filings; quote each, archive web pages (`ingest/web_archive.py`).")),
    ("models/qa.py: claims()", "Update each changed headline claim's stated value once the text is updated."),
    ("tests/", "Update pinned values in tests that fail only because a number moved."),
    ("report/ text, README.md, chart titles", ("Prose numbers and dates, and chart titles with "
     "literal numbers in `viz/figures.py` and `viz/share.py`; the posts in `docs/p26_distribution.md`.")),
]


# ---------------------------------------------------------------- helpers
def _head_csv(rel: str) -> pd.DataFrame | None:
    """The committed version of a CSV, or None if it is new."""
    r = subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=ROOT, capture_output=True, check=False)
    return pd.read_csv(io.BytesIO(r.stdout)) if r.returncode == 0 else None


def _now_csv(rel: str) -> pd.DataFrame | None:
    p = ROOT / rel
    return pd.read_csv(p) if p.exists() else None


def _fmt(v: float, unit: str = "") -> str:
    if pd.isna(v):
        return "–"
    if unit == "ratio":
        return f"{v:.1%}"
    if unit in ("US$B", "US$T", "×", "x"):
        return f"{v:,.2f}"
    return f"{v:,.4g}"


def _qi(q: str) -> int:
    return int(q[:4]) * 4 + int(q[-1]) - 1


# ---------------------------------------------------------------- 1. window
def latest_common_quarter(panel: pd.DataFrame | None = None) -> str:
    """Latest calendar quarter for which all five hyperscalers report capex and operating cash flow."""
    q = panel if panel is not None else pd.read_parquet(PROCESSED / "panel_quarterly.parquet")
    q = q[q.ticker.isin(HYP) & q.concept.isin(["capex", "ocf"])]
    have = q.groupby(["ticker", "cal_period"]).concept.nunique()
    have = have[have == 2].reset_index()
    return min(have.groupby("ticker").cal_period.max())


def set_window(new: str) -> bool:
    """Rewrite TTM_END_DEFAULT in config.py. Only ever moves forward. Returns True if it changed."""
    if _qi(new) <= _qi(TTM_END_DEFAULT):
        return False
    s = CONFIG.read_text()
    s2, n = re.subn(r'TTM_END_DEFAULT = "\d{4}Q[1-4]"', f'TTM_END_DEFAULT = "{new}"', s)
    if n != 1:
        raise RuntimeError("TTM_END_DEFAULT not found exactly once in config.py")
    CONFIG.write_text(s2)
    return True


# ---------------------------------------------------------------- 2. changelog sections
def new_quarters() -> pd.DataFrame:
    before, after = _head_csv("data/processed/panel_quarterly.csv"), _now_csv("data/processed/panel_quarterly.csv")
    if before is None or after is None:
        return pd.DataFrame()
    b = before.groupby("ticker").cal_period.max().rename("before")
    a = after.groupby("ticker").cal_period.max().rename("after")
    d = pd.concat([b, a], axis=1).reset_index()
    return d[d.before != d.after]


def revisions(min_pct: float = 0.005, min_musd: float = 1.0, top: int = 15) -> tuple[int, pd.DataFrame]:
    """Values already in the panel that changed (restatements, recasts, corrected tags)."""
    before, after = _head_csv("data/processed/panel_quarterly.csv"), _now_csv("data/processed/panel_quarterly.csv")
    if before is None or after is None:
        return 0, pd.DataFrame()
    k = ["ticker", "concept", "cal_period"]
    m = before[[*k, "value_musd"]].merge(after[[*k, "value_musd"]], on=k, suffixes=("_before", "_after"))
    m["change"] = m.value_musd_after - m.value_musd_before
    big = m[(m.change.abs() > min_musd)
            & (m.change.abs() > min_pct * m.value_musd_before.abs().clip(lower=1))]
    return len(big), big.reindex(big.change.abs().sort_values(ascending=False).index).head(top)


def claims() -> pd.DataFrame:
    """Headline claims whose recomputed value no longer matches the stated (published) value."""
    after = _now_csv("data/processed/qa_claims.csv")
    if after is None:
        return pd.DataFrame()
    return after[~after.ok.astype(bool)]


def group_ratios() -> pd.DataFrame:
    """Hyperscaler and neocloud headline ratios: committed latest period vs refreshed latest period."""
    cols = ["capex_to_ocf", "capex_to_ebitda", "capex_to_revenue", "capex_to_ocf_less_sbc", "fcf_margin",
            "net_debt_to_ebitda"]
    rows = []
    for which, df in (("before", _head_csv("data/processed/ratios_group.csv")),
                      ("after", _now_csv("data/processed/ratios_group.csv"))):
        if df is None:
            continue
        df = df[(df.panel == "AI") & df.group.isin(["Hyperscalers", "Neoclouds"]) & (df.basis == "as_reported")]
        for g, d in df.groupby("group"):
            last = d.sort_values(["year", "is_ttm"]).iloc[-1]
            rows.append(dict(group=g, which=which, period=last.period, **{c: last.get(c) for c in cols}))
    return pd.DataFrame(rows)


def required_central() -> tuple[float | None, float | None, str, str]:
    out = []
    for df in (_head_csv("data/processed/required_revenue_latest.csv"),
               _now_csv("data/processed/required_revenue_latest.csv")):
        if df is None or "is_central" not in df:
            out.append((None, ""))
            continue
        c = df[df.is_central.astype(bool)].iloc[0]
        out.append((c.required_hyperscalers_musd / 1e3, c.quarter))
    return out[0][0], out[1][0], out[0][1], out[1][1]


# ---------------------------------------------------------------- 3. markdown
def guidance_section() -> list[str]:
    """Capex guidance sentences in new earnings releases that `build/capex_guidance.py` does not list yet."""
    from acb.build import capex_guidance
    try:
        new = capex_guidance.scan()
    except Exception as e:  # noqa: BLE001 - the changelog must still be written
        return ["### New capex guidance", "", f"Scan failed: {e}", ""]
    L = ["### New capex guidance in earnings releases", ""]
    if new.empty:
        return L + ["No guidance sentence outside `GUIDANCE` in `build/capex_guidance.py`.", ""]
    L += [(f"{len(new)} sentences look like capex guidance and are not in `GUIDANCE` yet: add each that is (quote, "
          "range, fiscal year), then rebuild the tracker."), "", "| Company | Filed | Sentence |", "|---|---|---|"]
    return L + [f"| {r.ticker} | {r.filed} | {r.sentence.replace('|', '/')[:300]} |" for r in new.itertuples()] + [""]


def changelog(window_before: str, window_after: str, tests: str = "") -> str:
    L = ["## Quarterly refresh", "",
         ("Automated pull of the latest SEC filings. Review the changes below, update the hand-curated tables "
         "and the report text, then merge. Merging redeploys the site."), ""]
    L += ["### Analysis window", "",
          f"Twelve-month window: **{window_before} → {window_after}**"
          + (" (unchanged: not every hyperscaler has reported a newer quarter)" if window_before == window_after
             else ""), ""]

    nq = new_quarters()
    L += ["### New quarters in the panel", ""]
    if nq.empty:
        L += ["None.", ""]
    else:
        L += ["| Company | Latest quarter before | after |", "|---|---|---|"]
        L += [f"| {r.ticker} | {r.before} | {r.after}"
              + (" (after the window: used once all five hyperscalers reach it)" if _qi(r.after) > _qi(window_after)
                 else "") + " |" for r in nq.itertuples()] + [""]

    n, rv = revisions()
    L += ["### Revised history (restatements, recasts)", "", f"{n} existing values changed by more than 0.5%."]
    if n:
        L += ["", "| Company | Concept | Quarter | Before, US$M | After, US$M |", "|---|---|---|---|---|"]
        L += [f"| {r.ticker} | {r.concept} | {r.cal_period} | {r.value_musd_before:,.0f} | {r.value_musd_after:,.0f} |"
              for r in rv.itertuples()]
        L += ["", ("A large move with no restatement in the filing is usually a tagging error (one line of a table "
                   "tagged as the total). Check the printed table; if it is wrong, add the fact to "
                   "`data/reference/xbrl_fact_exclusions.csv` with its quote.")]
    L += [""]

    gr = group_ratios()
    L += ["### Headline ratios", ""]
    if not gr.empty:
        cols = [c for c in gr.columns if c not in ("group", "which", "period")]
        L += ["| Group | | Period | " + " | ".join(cols) + " |", "|---|---|---|" + "---|" * len(cols)]
        for r in gr.sort_values(["group", "which"], ascending=[True, False]).itertuples():
            L += [f"| {r.group} | {r.which} | {r.period} | "
                  + " | ".join(_fmt(getattr(r, c), "ratio" if c != "net_debt_to_ebitda" else "x") for c in cols)
                  + " |"]
    b, a, qb, qa_ = required_central()
    if a is not None:
        direction = "" if b is None else (" (increase)" if a > b else " (decrease)" if a < b else " (unchanged)")
        L += ["", (f"Required AI revenue, central case: {f'{b:,.0f}B' if b else '–'} ({qb}) → "
                  f"**{a:,.0f}B** ({qa_}){direction}")]
    L += [""]

    cl = claims()
    L += ["### Headline claims to update", ""]
    if cl.empty:
        L += ["Every published claim still recomputes within its tolerance.", ""]
    else:
        L += [(f"{len(cl)} published claims no longer match. Update the report text, then the stated value in "
              "`models/qa.py`."), "", "| Claim | Published | Now | Where |", "|---|---|---|---|"]
        L += [f"| {r.claim} | {_fmt(r.stated, r.unit)} | {_fmt(r.recomputed, r.unit)} | {r.doc} |"
              for r in cl.itertuples()] + [""]

    L += guidance_section()

    if tests:
        L += ["### Tests", "", "```", tests.strip()[-3000:], "```", ""]

    L += ["### Hand-curated tables and text (check by hand)", ""]
    L += [f"- [ ] `{p}`: {why}" for p, why in HAND_CURATED]
    L += ["- [ ] Every hand-entered number has `source_url` and `source_note`.",
          "- [ ] Re-run `make links` and `make verify` locally.",
          "- [ ] After merging: cut a release (`vX.Y.0`) so Zenodo archives the new version.", ""]
    return "\n".join(L)


def main(argv: list[str]) -> None:
    cmd = argv[1] if len(argv) > 1 else ""
    if cmd == "window":
        new = latest_common_quarter()
        changed = set_window(new)
        print(f"window {TTM_END_DEFAULT} -> {new if changed else TTM_END_DEFAULT}")
    elif cmd == "changelog":
        before = _head_text_window()
        tests = (ROOT / "refresh_tests.log").read_text() if (ROOT / "refresh_tests.log").exists() else ""
        CHANGELOG.write_text(changelog(before, TTM_END_DEFAULT, tests))
        print(f"wrote {CHANGELOG.name}")
    else:
        sys.exit("usage: python -m acb.build.refresh window|changelog")


def _head_text_window() -> str:
    """TTM_END_DEFAULT as committed (before the refresh moved it)."""
    r = subprocess.run(["git", "show", "HEAD:src/acb/config.py"], cwd=ROOT, capture_output=True, text=True, check=False)
    m = re.search(r'TTM_END_DEFAULT = "(\d{4}Q[1-4])"', r.stdout)
    return m.group(1) if m else TTM_END_DEFAULT  # first refresh after P25: the window was not in config yet


if __name__ == "__main__":
    main(sys.argv)
