"""Off-balance-sheet commitments over time: leases signed but not yet commenced, purchase
commitments, data-centre construction commitments, plus RPO (contracted revenue not yet recognised).

Text items are read from every cached 10-K/10-Q/20-F (data/raw/sec/text, built by
ingest/filing_text.py). Each spec below names the sentence (or table row) that carries the figure;
the value is parsed from that sentence and stored with the sentence itself (`quote`), the filing's
accession and its URL, so every number is cited. Where a company tags the item in XBRL and states
no broader figure in text, the XBRL value (panel) is used and the citation is the tagged filing.

Output: data/reference/commitments.csv (long: ticker, period_end, item, value_musd, method, quote,
accn, source_url) and data/reference/commitments_latest.csv (latest value per company x item,
next to trailing-twelve-month capex).
"""
from __future__ import annotations

import gzip
import re
from dataclasses import dataclass

import pandas as pd

from acb.companies import COMPANIES
from acb.config import INTERIM, PROCESSED, REFERENCE, in_window
from acb.ingest import sec_client
from acb.ingest.edgar_text import ARCHIVES
from acb.ingest.filing_text import TEXT_CACHE

AMOUNT = r"\$\s?([\d,]+(?:\.\d+)?)\s*(billion|million)"


@dataclass(frozen=True)
class Spec:
    item: str
    sentence: str  # regex the sentence must match
    amount: str = AMOUNT  # regex with (number, unit) groups, searched inside the sentence
    tickers: tuple[str, ...] = ()  # empty = all companies
    exclude: str = ""  # sentences matching this are skipped
    table_row: bool = False  # sentence is a table row: "Label | v1| v2| ...| total" in $ millions
    lease_rule: bool = False  # pick the amount tied to the "not yet commenced" phrase (see _lease_amount)


LEASE_WORDS = r"(?:not yet commenced|have not commenced|had not commenced|has not commenced|have not yet commenced)"
SPECS = [
    # Leases signed but not yet commenced (undiscounted future payments).
    Spec("leases_not_commenced", r"^Leases not yet commenced\s*\|", tickers=("AMZN",), table_row=True),
    Spec("leases_not_commenced", r"of additional lease commitments", r"\$\s?([\d,.]+)\s*(billion|million) of additional",
         tickers=("ORCL",)),
    Spec("leases_not_commenced", r"aggregate amount of estimated future undiscounted lease payments associated with such",
         tickers=("CRWV",)),
    Spec("leases_not_commenced", rf"leases?\b[^.]*{LEASE_WORDS}|{LEASE_WORDS}[^.]*leases?\b",
         tickers=("MSFT", "GOOGL", "META", "AAPL", "AMD", "NVDA", "AVGO", "NBIS", "ORCL", "AMZN"),
         exclude=r"terminat|exposure|amortiz|we recorded|sublicense|intangible|letters? of credit|prepayment"
                 r"|total fixed lease payment obligation",
         lease_rule=True),
    # Purchase commitments (non-cancelable / unconditional), as each company states its total.
    Spec("purchase_commitments", r"material purchase commitments|the total for these commitments was", tickers=("GOOGL",),
         exclude=r"due within|of the total"),
    Spec("purchase_commitments", r"non-cancel+able contractual commitments", tickers=("META",),
         exclude=r"due in"),
    Spec("purchase_commitments", r"purchase and long-term supply and capacity obligations balance",
         r"obligations balance was \$\s?([\d,.]+)\s*(billion|million)", tickers=("NVDA",)),
    Spec("purchase_commitments", r"^Unconditional purchase obligations(?: \(\d\))?\s*\|", tickers=("AMZN",),
         table_row=True),
    Spec("purchase_commitments", r"commitments of approximately \$[\d.,]+ (?:billion|million) associated with agreements "
         r"that are enforceable", tickers=("CRWV",)),
    # Contracted construction / equipment spend not yet on the balance sheet.
    Spec("construction_commitments", r"^Property and equipment(?: \(\d\))?\s*\|", tickers=("AMZN",), table_row=True),
    Spec("construction_commitments", r"related to construction contracts of approximately",
         r"construction contracts of approximately \$\s?([\d,.]+)\s*(billion|million)", tickers=("DLR",)),
    Spec("construction_commitments", r"unaccrued capital expenditure contractual commitments", tickers=("EQIX",)),
    Spec("construction_commitments", r"contractual commitments of approximately [^.]*for future construction",
         tickers=("CRWV",)),
]
# Where the text gives no total, the XBRL tag UnrecordedUnconditionalPurchaseObligationBalanceSheetAmount
# (or PurchaseObligation) from the panel is used for purchase commitments.
XBRL_PURCHASE = ("AAPL", "AMD", "AVGO", "ORCL", "SMCI")

BUILDER_GROUPS = ("Hyperscaler", "Neocloud", "DC landlord")

SPLIT = re.compile(r"(?<=[.;])\s+(?=[A-Z•(])|\n")


def _musd(num: str, unit: str) -> float:
    v = float(num.replace(",", "").rstrip("."))
    return v * 1000 if unit.lower() == "billion" else v


def _row_total(row: str) -> float | None:
    nums = re.findall(r"\|\s*\$?\s*\|?\s*([\d,]+)\s*(?=\||$)", row)
    return float(nums[-1].replace(",", "")) if nums else None


def _lease_amount(s: str, nxt: str) -> float | None:
    """Amount belonging to the 'not yet commenced' phrase in sentence s.

    - "... not yet commenced of $6.0 billion and $99.4 billion, respectively" (operating + finance) or
      "... short-term and long-term lease payments of $606 million and $5.2 billion": the pair is summed.
    - otherwise the first amount after the phrase, unless another commitment is named in between
      ("... not yet commenced and investment commitments of up to $5.1 billion");
    - otherwise the last amount before it ("$523 million of ... leases ... that had not yet commenced");
    - if the sentence has no amount, the next sentence's first amount when it is about the same leases
      (Meta 2026: "These lease obligations were approximately $278.99 billion ...").
    """
    m = re.search(LEASE_WORDS, s, re.IGNORECASE)
    if not m:
        return None
    after, before = s[m.end():], s[:m.start()]
    pair = re.search(AMOUNT + r",?\s+and\s+" + AMOUNT, after, re.IGNORECASE)
    if pair and not re.search(r"commitment|investment", after[:pair.start()], re.IGNORECASE):
        return _musd(pair.group(1), pair.group(2)) + _musd(pair.group(3), pair.group(4))
    a = re.search(AMOUNT, after, re.IGNORECASE)
    if a and not re.search(r"commitment|investment", after[:a.start()], re.IGNORECASE):
        return _musd(a.group(1), a.group(2))
    b = re.findall(AMOUNT, before, re.IGNORECASE)
    if b:
        return _musd(*b[-1])
    if not re.search(AMOUNT, s, re.IGNORECASE) and re.match(r"(?:These|The|Such) (?:lease|aggregate)", nxt):
        a = re.search(AMOUNT, nxt, re.IGNORECASE)
        return _musd(a.group(1), a.group(2)) if a else None
    return None


def extract(text: str, ticker: str) -> list[tuple[str, float, str]]:
    """(item, value_musd, quote): the first match of the highest-priority spec per item."""
    sents = [s.strip() for s in SPLIT.split(text) if s.strip()]
    out: dict[str, tuple[float, str]] = {}
    for spec in SPECS:
        if spec.item in out or (spec.tickers and ticker not in spec.tickers):
            continue
        rx = re.compile(spec.sentence, re.IGNORECASE)
        for i, s in enumerate(sents):
            if not rx.search(s) or (spec.exclude and re.search(spec.exclude, s, re.IGNORECASE)):
                continue
            nxt = sents[i + 1] if i + 1 < len(sents) else ""
            if spec.lease_rule:
                v = _lease_amount(s, nxt)
                if v and not re.search(AMOUNT, s, re.IGNORECASE):
                    s = s + " " + nxt
            elif spec.table_row:
                v = _row_total(s)
            else:
                m = re.search(spec.amount, s, re.IGNORECASE)
                v = _musd(m.group(1), m.group(2)) if m else None
            if v:
                out[spec.item] = (v, s[:600])
                break
    return [(item, v, q) for item, (v, q) in out.items()]


def text_items() -> pd.DataFrame:
    meta = (pd.read_parquet(INTERIM / "filing_passages.parquet",
                            columns=["ticker", "form", "filed", "report_date", "accn", "source_url"])
            .drop_duplicates("accn"))
    rows = []
    for r in meta.itertuples():
        p = TEXT_CACHE / r.ticker / f"{r.accn}.txt.gz"
        if not p.exists():
            continue
        text = gzip.decompress(p.read_bytes()).decode("utf-8")
        for item, v, q in extract(text, r.ticker):
            rows.append(dict(ticker=r.ticker, period_end=r.report_date, item=item, value_musd=v, method="text",
                             quote=q, form=r.form, filed=r.filed, accn=r.accn, source_url=r.source_url))
    df = pd.DataFrame(rows)
    # Several filings can restate the same period-end (10-K and a later 10-Q comparative): keep the latest filed.
    return df.sort_values("filed").drop_duplicates(["ticker", "period_end", "item"], keep="last")


def xbrl_items() -> pd.DataFrame:
    q = pd.read_parquet(PROCESSED / "panel_quarterly.parquet")
    q = q[((q.concept == "purchase_commitments") & q.ticker.isin(XBRL_PURCHASE)) | (q.concept == "rpo")]
    q = q[q.end >= "2015-01-01"]
    urls = (pd.read_parquet(INTERIM / "filing_passages.parquet", columns=["accn", "form", "filed", "source_url"])
            .drop_duplicates("accn").set_index("accn"))
    out = q.assign(period_end=q.end.dt.strftime("%Y-%m-%d"), item=q.concept, method="xbrl",
                   quote="XBRL " + q.source_tag)[["ticker", "period_end", "item", "value_musd", "method", "quote",
                                                    "accn"]]
    out = out.join(urls, on="accn")
    # A few tagged facts come from filings outside the text set (amendments, pre-2015): cite the filing folder.
    ciks = sec_client.company_tickers()
    miss = out.source_url.isna()
    out.loc[miss, "source_url"] = [f"{ARCHIVES}/{ciks[t]}/{a.replace('-', '')}/"
                                   for t, a in zip(out.ticker[miss], out.accn[miss])]
    out["form"] = out["form"].fillna("filing")
    out["filed"] = out["filed"].fillna("n/a")
    return out


def ttm_capex() -> pd.DataFrame:
    """Trailing-four-quarter cash capex and capex incl. finance-lease assets taken on (the P23 headline), by ticker
    and quarter end."""
    q = pd.read_parquet(PROCESSED / "panel_quarterly.parquet")
    w = q[q.concept.isin(["capex", "fin_lease_rou_added"])].pivot_table(
        index=["ticker", "end"], columns="concept", values="value_musd").reset_index().sort_values(["ticker", "end"])
    w = w.reindex(columns=[*w.columns.drop("fin_lease_rou_added", errors="ignore"), "fin_lease_rou_added"])
    w["fin_lease_rou_added"] = w["fin_lease_rou_added"].fillna(0)
    g = w.groupby("ticker")
    w["capex_ttm"] = g["capex"].transform(lambda s: s.rolling(4).sum())
    w["capex_incl_leases_ttm"] = w["capex_ttm"] + g["fin_lease_rou_added"].transform(lambda s: s.rolling(4).sum())
    return w[["ticker", "end", "capex_ttm", "capex_incl_leases_ttm"]]


def build() -> tuple[pd.DataFrame, pd.DataFrame]:
    df = pd.concat([text_items(), xbrl_items()], ignore_index=True)
    df["company"] = df.ticker.map(lambda t: COMPANIES[t][0])
    df["source_note"] = df.form + " for period ending " + df.period_end + " (filed " + df.filed + '): "' + df.quote + '"'
    df = df[["ticker", "company", "period_end", "item", "value_musd", "method", "form", "filed", "accn",
             "source_url", "source_note"]].sort_values(["ticker", "item", "period_end"]).reset_index(drop=True)

    # "Latest" means latest inside the analysis window, so a quarter reported after it waits for the next refresh.
    latest = df[in_window(df.period_end)].sort_values("period_end").groupby(["ticker", "item"]).tail(1)
    wide = latest.pivot(index="ticker", columns="item", values="value_musd")
    wide["as_of"] = latest.groupby("ticker").period_end.max()
    cap = ttm_capex()
    cap = cap[in_window(cap.end)]
    cap = cap[cap.end == cap.groupby("ticker").end.transform("max")].set_index("ticker")
    wide = wide.join(cap[["end", "capex_ttm", "capex_incl_leases_ttm"]].rename(columns={"end": "capex_ttm_to"}))
    wide["capex_ttm_to"] = wide.capex_ttm_to.dt.strftime("%Y-%m-%d")
    off = wide.reindex(columns=["leases_not_commenced", "purchase_commitments", "construction_commitments"])
    wide["off_balance_commitments"] = off.sum(axis=1, min_count=1)
    # Only for companies whose commitments are for their own build-out. Chip/server vendors' purchase
    # commitments are mostly inventory supply contracts, and Apple is the control: not comparable to capex.
    builders = wide.index.map(lambda t: COMPANIES[t][1] in BUILDER_GROUPS)
    wide["commitments_to_capex"] = (wide.off_balance_commitments / wide.capex_ttm).round(1).where(builders)
    wide.insert(0, "company", wide.index.map(lambda t: COMPANIES[t][0]))

    REFERENCE.mkdir(parents=True, exist_ok=True)
    df.to_csv(REFERENCE / "commitments.csv", index=False)
    wide.reset_index().to_csv(REFERENCE / "commitments_latest.csv", index=False)
    return df, wide


if __name__ == "__main__":
    df, wide = build()
    print(df.groupby(["item", "method"]).ticker.nunique().to_string())
    pd.set_option("display.width", 220)
    print((wide.drop(columns="company").round(0)).to_string())
