"""Large bond issues by the panel companies, 2015-present -> data/reference/bond_issues.csv.

Three sources, all SEC filings:
  1. Registered offerings: the final prospectus supplement (424B2/424B5). The cover page lists every tranche
     ("$3,250,000,000 5.850% Senior Notes due 2031"); preliminary supplements ("subject to completion") are skipped.
  2. Unregistered (Rule 144A / Reg S) offerings and converts: 8-Ks with Item 2.03 (creation of a direct financial
     obligation), parsed for "... aggregate principal amount of ... X% ... Notes due YYYY". Exchanges, tenders and
     references to notes issued earlier are dropped.
  3. HAND: a few issues only described in other filings (Nebius 6-Ks, Meta's 2022 8-K), each with a quote that is
     checked against the cached filing text.

Every tranche keeps the cover/8-K text it was read from (`quote`). Non-dollar issues are converted at the ECB euro
reference rate on the issue date (USD per unit = USD/EUR / CCY/EUR), cited per row.
Equity and mandatory-convertible-preferred offerings are listed separately (kind = "equity") without a size: their
dollar size needs the offering price, and at-the-market programmes are capacity, not proceeds.
"""
from __future__ import annotations

import gzip
import io
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import pandas as pd
import requests

from acb.companies import COMPANIES
from acb.config import RAW, REFERENCE
from acb.ingest import edgar_text, sec_client
from acb.ingest.edgar_text import ARCHIVES
from acb.ingest.filing_text import TEXT_CACHE, fetch_text

SINCE = "2015-01-01"
MIN_MUSD = 250  # drop small tranches/issues below this (none of the AI-era issues are that small)

CUR = r"(?:US\$|C\$|A\$|\$|€|£|CHF|¥)"
CCY = {"$": "USD", "US$": "USD", "€": "EUR", "£": "GBP", "C$": "CAD", "A$": "AUD", "CHF": "CHF", "¥": "JPY"}
AMOUNT = rf"(?P<cur>{CUR})\s?(?P<amt>\d{{1,3}}(?:,\d{{3}})+(?:\.\d+)?|\d+(?:\.\d+)?)\s*(?P<unit>billion|million)?"
NOTE = r"(?P<desc>(?:Floating Rate|\d{1,2}\.\d{1,3}%)\s+(?:[A-Za-z-]+\s+){0,3}?(?:Notes|Debentures)\s+due\s+(?:\w+\s+\d{1,2},\s*)?(?P<yr>\d{4}))"
# Cover line: amount, optional issuer name (no digits or currency signs), then the note.
COVER_TRANCHE = re.compile(rf"{AMOUNT}\s+(?:aggregate principal amount of\s+)?(?:[A-Z][^$€£¥\d]{{0,60}}?\s)?{NOTE}", re.IGNORECASE)
CANADIAN = re.compile(rf"(?P<amt>\d{{1,3}}(?:,\d{{3}})+)\s+Canadian dollars[^%]{{0,40}}?of our\s+{NOTE}", re.IGNORECASE)
# 8-K sentence: amount ... aggregate principal amount of [its|the Company's ...] note.
EIGHTK_TRANCHE = re.compile(
    rf"{AMOUNT}\s+(?:in\s+)?(?:aggregate\s+)?(?:original\s+)?principal amount of\s+(?:(?:its|our|the Company’s|the Company's|"
    rf"additional|dollar-denominated|euro-denominated)\s+){{0,3}}{NOTE}", re.IGNORECASE)
EXCLUDE_BEFORE = re.compile(r"tender|exchange offer|in exchange for|redeem|redemption|repurchas|holders of|outstanding|"
                            r"previously issued|of CA, Inc|Broadcom Corporation’s|indebtedness of", re.IGNORECASE)
EXCHANGE_8K = re.compile(r"accepted for exchange|validly tendered", re.IGNORECASE)  # debt exchange offers: no new money
MIN_RAW = 1e8  # an amount printed in full dollars below $100M is a fee or a typo, not a tranche
EXCLUDE_AFTER = re.compile(r"^.{0,160}(?:Existing Notes|initial notes|issued by CA|previously issued)", re.IGNORECASE)
PRELIM = re.compile(r"SUBJECT TO COMPLETION|not complete and may be changed", re.IGNORECASE)
EQUITY = re.compile(r"shares of (?:our )?(?:Class [A-C] )?common stock|Common Stock|Depositary Shares|ordinary shares", re.IGNORECASE)

ECB = "https://data-api.ecb.europa.eu/service/data/EXR/D.{ccy}.EUR.SP00.A?format=csvdata&startPeriod=2014-12-01"
ECB_PAGE = "https://data.ecb.europa.eu/data/datasets/EXR/EXR.D.{ccy}.EUR.SP00.A"


@dataclass
class Hand:
    """An issue described outside a prospectus cover or Item 2.03 8-K; `quote` is checked against the filing."""

    ticker: str
    issued: str  # YYYY-MM-DD
    instrument: str
    principal_musd: float
    accn: str
    doc: str
    quote: str
    note: str = ""


HAND = [
    Hand("NBIS", "2025-06-05", "convertible notes", 1_000, "0001104659-25-056817", "tm2517269d1_6k.htm",
         "senior unsecured convertible notes in an aggregate principal amount of $1 billion, in two tranches"),
    Hand("NBIS", "2025-09-30", "convertible notes", 3_160, "0001104659-26-126238", "nbis-20261112x6k.htm",
         "The Company had previously issued convertible notes in an aggregate original principal amount of $4.16 billion "
         "in June 2025 and September 2025",
         "September 2025 = $4.16B (June + September) minus the $1.0B June issue; month-end date (day not stated)"),
    Hand("NBIS", "2026-03-20", "convertible notes", 4_340, "0001104659-26-126238", "nbis-20261112x6k.htm",
         "On March 20, 2026, the Group completed an offering, pursuant to Rule 144A under the Securities Act of 1933, as "
         "amended, of $4.34 billion aggregate original principal amount of senior unsecured convertible notes"),
    Hand("NBIS", "2026-08-24", "convertible notes", 5_750, "0001104659-26-126238", "nbis-20261112x6k.htm",
         "On August 24, 2026, the Group completed an offering, pursuant to Rule 144A under the Securities Act of 1933, as "
         "amended, of $5.75 billion aggregate original principal amount of senior unsecured convertible notes"),
]

# The 8-K for CoreWeave's 14 April 2026 notes prints "$1,750,000" (a typo, dropped by MIN_RAW); its 21 April 8-K
# gives the full figure. {accession: [(tranche, $M, accession quoted, quote)]}
CORRECTIONS = {
    "0001769628-26-000164": [(
        "9.750% Senior Notes due 2031", 1_750, "0001769628-26-000183",
        "on April 14, 2026, CoreWeave issued $1,750,000,000 aggregate principal amount of 9.750% Senior Notes due 2031")],
}
# 8-Ks that report a 144A issue under Item 8.01 rather than 2.03.
EXTRA_8K = [("META", "8-K", "2022-08-09", "0000950103-22-013830", "dp178427_8k.htm")]


def _norm(s: str) -> str:
    s = s.replace("’", "'").replace("“", '"').replace("”", '"').replace("\xa0", " ")
    return re.sub(r"\s+", " ", s).strip().lower()


def _text(ticker: str, cik: int, accn: str, doc: str) -> str:
    return fetch_text(ticker, cik, accn, doc)


def _flat(s: str) -> str:
    return re.sub(r"\s+", " ", s)


def _musd(amt: str, unit: str | None) -> float:
    v = float(amt.replace(",", ""))
    if unit:
        return v * (1000 if unit.lower() == "billion" else 1)
    return v / 1e6


def main_document(cik: int, accn: str, doc: str) -> str:
    """The prospectus itself. EDGAR's submissions list sometimes names the filing-fee exhibit
    (e.g. d37885dexfilingfees.htm) as a 424B2's primary document; then take the prospectus from the filing's
    index: the .htm named like the form (424b2/424b5), else the largest .htm that is not an exhibit."""
    if "fee" not in doc.lower():
        return doc
    import json
    nodash = accn.replace("-", "")
    idx = json.loads(sec_client.fetch(f"{ARCHIVES}/{cik}/{nodash}/index.json",
                                      sec_client.SEC_CACHE / "filing_index" / f"{accn}.json"))
    items = [i for i in idx["directory"]["item"] if i["name"].lower().endswith(".htm")
             and "fee" not in i["name"].lower() and "index" not in i["name"].lower()]
    named = [i["name"] for i in items if re.search(r"424b[25]", i["name"], re.IGNORECASE)]
    if named:
        return named[0]
    rest = [i for i in items if not re.search(r"(?i)(^|[_-]|d\d+d)ex", i["name"])]
    if not rest:
        raise RuntimeError(f"{accn}: no prospectus document besides {doc}")
    return max(rest, key=lambda i: int(i.get("size") or 0))["name"]


def filing_index() -> pd.DataFrame:
    tickers = sec_client.company_tickers()
    rows = []
    for t in COMPANIES:
        f = edgar_text.filings(tickers[t])
        f = f[f["filingDate"] >= SINCE]
        is_pros = f["form"].isin(["424B2", "424B5"])
        is_8k = (f["form"] == "8-K") & f["items"].fillna("").str.contains("2.03")
        for kind, sub in (("prospectus", f[is_pros]), ("8-K 2.03", f[is_8k])):
            rows += [dict(ticker=t, cik=tickers[t], source=kind, form=r.form, filed=r.filingDate,
                          accn=r.accessionNumber,
                          doc=main_document(tickers[t], r.accessionNumber, r.primaryDocument) if kind == "prospectus"
                          else r.primaryDocument) for r in sub.itertuples()]
    rows += [dict(ticker=t, cik=tickers[t], source="8-K 2.03", form=form, filed=filed, accn=accn, doc=doc)
             for t, form, filed, accn, doc in EXTRA_8K]
    return pd.DataFrame(rows)


def cover_tranches(text: str) -> tuple[str, list[dict]]:
    """('notes'|'equity'|'prelim'|'other', tranches) from a prospectus supplement."""
    if PRELIM.search(text[:3000]):
        return "prelim", []
    # The cover starts at "PROSPECTUS SUPPLEMENT (To Prospectus dated ...)", after any registration-fee table.
    m = (re.search(r"PROSPECTUS\s+SUPPLEMENT\s*\(\s*To\s+Prospectus", text[:20000], re.IGNORECASE)
         or re.search(r"PROSPECTUS\s+SUPPLEMENT", text[:15000], re.IGNORECASE))
    cover = _flat(text[m.end() if m else 0:][:4000])
    stop = re.search(r"\b(?:We are|is|are) offering\b|\bWe will pay interest\b|\bThe \S+ notes due\b", cover)
    head = cover[: stop.start()] if stop and stop.start() > 40 else cover
    found = [dict(cur=CCY[m["cur"].upper()], musd_local=_musd(m["amt"], m["unit"]), desc=m["desc"], quote=m.group(0))
             for m in COVER_TRANCHE.finditer(head) if _big(m)]
    if not found:  # e.g. "We are offering 2,500,000,000 Canadian dollars ... of our 2.513% Notes due 2024"
        found = [dict(cur="CAD", musd_local=_musd(m["amt"], None), desc=m["desc"], quote=m.group(0))
                 for m in CANADIAN.finditer(cover)]
    if not found:  # amounts only in the offering sentence (some single-tranche covers)
        found = [dict(cur=CCY[m["cur"].upper()], musd_local=_musd(m["amt"], m["unit"]), desc=m["desc"], quote=m.group(0))
                 for m in EIGHTK_TRANCHE.finditer(cover[:2500]) if _big(m)]
    if found:
        return "notes", _dedupe(found)
    return ("equity" if EQUITY.search(cover[:600]) else "other"), []


def _big(m: re.Match) -> bool:
    return bool(m["unit"]) or float(m["amt"].replace(",", "")) >= MIN_RAW


def eightk_tranches(text: str) -> list[dict]:
    flat = _flat(text)
    if EXCHANGE_8K.search(flat):
        return []
    out = []
    for m in EIGHTK_TRANCHE.finditer(flat):
        if not _big(m):
            continue
        before, after = flat[max(0, m.start() - 160): m.start()], flat[m.end(): m.end() + 200]
        if EXCLUDE_BEFORE.search(before) or EXCLUDE_AFTER.search(after):
            continue
        out.append(dict(cur=CCY[m["cur"].upper()], musd_local=_musd(m["amt"], m["unit"]), desc=m["desc"],
                        quote=m.group(0)))
    return _dedupe(out)


def _key(desc: str) -> str:
    d = desc.lower().replace("guaranteed ", "").replace("senior ", "").replace("convertible ", "convertible ")
    return re.sub(r"\s+", " ", d)


def _dedupe(tr: list[dict]) -> list[dict]:
    seen, out = set(), []
    for t in tr:
        k = _key(t["desc"])
        if k not in seen:
            seen.add(k)
            out.append(t)
    return out


def _instrument(descs: list[str]) -> str:
    j = " ".join(descs).lower()
    return "convertible notes" if "convertible" in j else ("floating and fixed-rate notes" if "floating" in j
                                                           else "senior notes")


def scan(workers: int = 4) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Tranche-level rows (notes) and equity offering rows."""
    idx = filing_index()

    def one(r):
        text = _text(r.ticker, r.cik, r.accn, r.doc)
        if r.source == "prospectus":
            kind, tr = cover_tranches(text)
        else:
            kind, tr = ("notes", eightk_tranches(text))
        return r, kind, tr

    with ThreadPoolExecutor(workers) as pool:
        results = list(pool.map(one, idx.itertuples()))
    rows, equity = [], []
    for r, kind, tr in results:
        url = f"{ARCHIVES}/{r.cik}/{r.accn.replace('-', '')}/{r.doc}"
        if kind == "equity":
            equity.append(dict(ticker=r.ticker, issued=r.filed, form=r.form, accn=r.accn, source_url=url))
        tr = [{**t, "quote_accn": r.accn} for t in tr]
        tr += [dict(cur="USD", musd_local=m, desc=d, quote=q, quote_accn=qa) for d, m, qa, q in CORRECTIONS.get(r.accn, [])]
        for t in tr:
            rows.append(dict(ticker=r.ticker, issued=r.filed, source=r.source, form=r.form, accn=r.accn,
                             quote_accn=t["quote_accn"], source_url=url, currency=t["cur"],
                             principal_local_m=t["musd_local"], tranche=t["desc"], quote=t["quote"]))
    return pd.DataFrame(rows), pd.DataFrame(equity)


def fx_usd_per_unit(ccys: set[str]) -> dict[str, pd.Series]:
    """USD per unit of each currency, daily, from ECB euro reference rates (cached)."""
    def ecb(ccy: str) -> pd.Series:
        path = RAW / "ecb" / f"exr_{ccy}_eur.csv"
        if not path.exists():
            r = requests.get(ECB.format(ccy=ccy), headers={"User-Agent": "acb-research-client"}, timeout=60)
            r.raise_for_status()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(r.content)
        d = pd.read_csv(io.BytesIO(path.read_bytes()), usecols=["TIME_PERIOD", "OBS_VALUE"])
        return d.set_index(pd.to_datetime(d["TIME_PERIOD"]))["OBS_VALUE"].astype(float).sort_index()

    usd = ecb("USD")
    out = {"USD": None}
    for c in ccys - {"USD"}:
        out[c] = (usd / (1.0 if c == "EUR" else ecb(c))).dropna()
    return out


def _rate(series: pd.Series, day: str) -> tuple[float, str]:
    s = series.loc[: pd.Timestamp(day)]
    return float(s.iloc[-1]), s.index[-1].strftime("%Y-%m-%d")


def verify_hand() -> None:
    tickers = sec_client.company_tickers()
    bad = []
    for h in HAND:
        txt = _norm(_text(h.ticker, tickers[h.ticker], h.accn, h.doc))
        if _norm(h.quote) not in txt:
            bad.append((h.ticker, h.issued))
    for accn, fixes in CORRECTIONS.items():
        for _, _, qaccn, quote in fixes:
            path = TEXT_CACHE / "CRWV" / f"{qaccn}.txt.gz"
            txt = _norm(gzip.decompress(path.read_bytes()).decode()) if path.exists() else ""
            if _norm(quote) not in txt:
                bad.append(("correction", accn))
    if bad:
        raise ValueError(f"quotes not found in filings: {bad}")


def build() -> tuple[pd.DataFrame, pd.DataFrame]:
    tranches, equity = scan()
    tickers = sec_client.company_tickers()
    # Same tranche and amount reported in both a prospectus and an 8-K (or two 8-Ks) within 30 days: keep one.
    # A reopening (same note, different amount) is a new issue and stays.
    tranches["key"] = tranches["tranche"].map(_key) + "|" + tranches["principal_local_m"].round(1).astype(str)
    tranches["d"] = pd.to_datetime(tranches["issued"])
    tranches = tranches.sort_values(["ticker", "key", "source", "d"], ascending=[True, True, False, True])
    keep = []
    for (_, _), g in tranches.groupby(["ticker", "key"], sort=False):
        last = None
        for r in g.sort_values(["d", "source"], ascending=[True, False]).itertuples():
            if last is not None and abs((r.d - last).days) <= 30:
                continue
            keep.append(r.Index)
            last = r.d
    tranches = tranches.loc[keep]

    verify_hand()
    hand = pd.DataFrame([dict(ticker=h.ticker, issued=h.issued, source="hand", form="6-K",
                              accn=h.accn, quote_accn=h.accn,
                              source_url=f"{ARCHIVES}/{tickers[h.ticker]}/{h.accn.replace('-', '')}/{h.doc}",
                              currency="USD", principal_local_m=h.principal_musd, tranche=h.instrument, quote=h.quote,
                              note=h.note) for h in HAND])
    tranches = pd.concat([tranches.drop(columns=["key", "d"]), hand], ignore_index=True)

    fx = fx_usd_per_unit(set(tranches["currency"]))
    rate, rate_day = [], []
    for r in tranches.itertuples():
        if r.currency == "USD":
            rate.append(1.0)
            rate_day.append("")
        else:
            v, d = _rate(fx[r.currency], r.issued)
            rate.append(v)
            rate_day.append(d)
    tranches["usd_per_unit"] = rate
    tranches["fx_date"] = rate_day
    tranches["principal_musd"] = (tranches["principal_local_m"] * tranches["usd_per_unit"]).round(1)

    # One row per issue (filing): sum the tranches.
    agg = (tranches.groupby(["ticker", "issued", "accn"], sort=False)
           .agg(source=("source", "first"), form=("form", "first"),
                currency=("currency", lambda s: "+".join(dict.fromkeys(s))),
                n_tranches=("tranche", "size"), tranches=("tranche", lambda s: "; ".join(s)),
                principal_local_m=("principal_local_m", "sum"), usd_per_unit=("usd_per_unit", "first"),
                fx_date=("fx_date", "first"), principal_musd=("principal_musd", "sum"),
                source_url=("source_url", "first"), quote_accn=("quote_accn", "first"),
                quote=("quote", lambda s: " | ".join(s)), note=("note", lambda s: "; ".join(x for x in s if
                                                                                     isinstance(x, str) and x)))
           .reset_index())
    agg = agg[agg["principal_musd"] >= MIN_MUSD].copy()
    agg["instrument"] = agg.apply(lambda r: r["tranches"] if r["source"] == "hand" else
                                  _instrument(r["tranches"].split("; ")), axis=1)
    agg["registered"] = agg["source"].map({"prospectus": "registered (424B prospectus)",
                                           "8-K 2.03": "8-K Item 2.03 (mostly Rule 144A/Reg S)",
                                           "hand": "8-K/6-K text"})
    agg["fx_source"] = agg["currency"].map(lambda c: " ; ".join(
        ECB_PAGE.format(ccy=x) for x in ["USD"] + [y for y in c.split("+") if y not in ("USD", "EUR")]) if c != "USD" else "")
    agg.loc[agg["currency"].str.contains(r"\+"), "usd_per_unit"] = float("nan")  # mixed: see per-tranche quote
    agg["source_note"] = agg.apply(lambda r: (
        f"{r['form']} filed {r['issued']} (accession {r['accn']}): "
        + ("prospectus supplement cover page, tranche lines" if r["source"] == "prospectus" else
           "Item 2.03 text" if r["source"] == "8-K 2.03" else "issue described in text")
        + (f"; non-USD converted at ECB reference rate of {r['fx_date']}" if r["currency"] != "USD" else "")
        + (f"; {r['note']}" if r["note"] else "")), axis=1)
    agg["year"] = agg["issued"].str[:4].astype(int)
    cols = ["ticker", "issued", "year", "instrument", "n_tranches", "tranches", "currency", "principal_local_m",
            "usd_per_unit", "fx_date", "principal_musd", "registered", "form", "accn", "source_url", "source_note",
            "fx_source", "quote", "quote_accn"]
    agg = agg[cols].sort_values(["issued", "ticker"]).reset_index(drop=True)

    equity = equity.assign(year=equity["issued"].str[:4].astype(int)).sort_values(["issued", "ticker"])
    REFERENCE.mkdir(parents=True, exist_ok=True)
    agg.to_csv(REFERENCE / "bond_issues.csv", index=False)
    equity.to_csv(REFERENCE / "equity_offerings.csv", index=False)
    return agg, equity


if __name__ == "__main__":
    b, e = build()
    print(f"{len(b)} bond issues, ${b['principal_musd'].sum() / 1000:,.0f}B; {len(e)} equity prospectuses")
    print(b.pivot_table(index="year", columns="ticker", values="principal_musd", aggfunc="sum").fillna(0).round(0)
          .astype(int).to_string())
