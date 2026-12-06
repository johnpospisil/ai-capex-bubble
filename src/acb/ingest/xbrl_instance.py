"""Parse XBRL instance documents straight from each filing.

Why: SEC companyfacts (a) omits company-specific extension tags (e.g. Microsoft's
"Depreciation, amortization, and other"), (b) omits dimensional facts such as segment
revenue (AWS, Google Cloud, Intelligent Cloud), and (c) can lag behind recent filings
(Digital Realty's Q2-Q3 2026 10-Qs were missing at P02).

Each filing's instance is downloaded, parsed into a compact Parquet file under
data/raw/sec/instances/<ticker>/<accession>.parquet, and the XML is discarded.
Facts with no dimensions, or exactly one dimension (segment-style breakdowns), are kept.
"""
from __future__ import annotations

import io
import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed

import pandas as pd
from lxml import etree

from acb.companies import COMPANIES
from acb.ingest import sec_client
from acb.ingest.edgar_text import ARCHIVES, filings
from acb.ingest.sec_client import SEC_CACHE

INSTANCES = SEC_CACHE / "instances"
FORMS = ("10-K", "10-Q", "20-F")
XBRLI = "{http://www.xbrl.org/2003/instance}"
XBRLDI = "{http://xbrl.org/2006/xbrldi}"
STD_NS = {"fasb.org/us-gaap": "us-gaap", "xbrl.sec.gov/dei": "dei", "fasb.org/srt": "srt",
          "xbrl.ifrs.org": "ifrs-full"}
SKIP_FILES = re.compile(r"(_cal|_def|_lab|_pre|FilingSummary|MetaLinks)\.xml$|^R\d+\.xml$", re.IGNORECASE)

COLUMNS = ["ticker", "cik", "taxonomy", "tag", "unit", "start", "end", "val", "dims", "decimals", "fy", "fp",
           "form", "filed", "accn"]


def _taxonomy(ns: str, ticker: str) -> str:
    for key, prefix in STD_NS.items():
        if key in ns:
            return prefix
    return ticker.lower()


def parse_instance(xml: bytes, ticker: str, cik: int, form: str, filed: str, accn: str) -> pd.DataFrame:
    root = etree.parse(io.BytesIO(xml), etree.XMLParser(huge_tree=True, recover=True)).getroot()
    contexts: dict[str, tuple] = {}
    for ctx in root.iter(f"{XBRLI}context"):
        period = ctx.find(f"{XBRLI}period")
        inst = period.findtext(f"{XBRLI}instant")
        start, end = (None, inst) if inst else (period.findtext(f"{XBRLI}startDate"),
                                                period.findtext(f"{XBRLI}endDate"))
        members = [f"{m.get('dimension')}={(m.text or '').strip()}" for m in ctx.iter(f"{XBRLDI}explicitMember")]
        typed = list(ctx.iter(f"{XBRLDI}typedMember"))
        contexts[ctx.get("id")] = (start, end, "|".join(members), len(members) + len(typed))
    units: dict[str, str] = {}
    for u in root.iter(f"{XBRLI}unit"):
        measures = [m.text.split(":")[-1] for m in u.iter(f"{XBRLI}measure")]
        units[u.get("id")] = "/".join(measures)

    fy = fp = None
    rows = []
    for el in root:
        if not isinstance(el.tag, str) or el.get("contextRef") is None:
            continue
        ns, _, tag = el.tag[1:].partition("}")
        tax = _taxonomy(ns, ticker)
        if tax == "dei" and tag == "DocumentFiscalYearFocus":
            fy = (el.text or "").strip()
        if tax == "dei" and tag == "DocumentFiscalPeriodFocus":
            fp = (el.text or "").strip()
        unit_ref = el.get("unitRef")
        if unit_ref is None or el.get("{http://www.w3.org/2001/XMLSchema-instance}nil") == "true":
            continue
        ctx = contexts.get(el.get("contextRef"))
        if ctx is None or ctx[3] > 1:
            continue
        try:
            val = float((el.text or "").strip())
        except ValueError:
            continue
        rows.append((ticker, cik, tax, tag, units.get(unit_ref, unit_ref), ctx[0], ctx[1], val, ctx[2],
                     el.get("decimals"), fy, fp, form, filed, accn))
    df = pd.DataFrame(rows, columns=COLUMNS)
    df["fy"] = fy
    df["fp"] = fp
    # A fact can repeat inside one instance (same context, different presentation); keep one.
    return df.drop_duplicates(["taxonomy", "tag", "unit", "start", "end", "dims"])


def _instance_url(cik: int, accn: str) -> str | None:
    nodash = accn.replace("-", "")
    idx = json.loads(sec_client.fetch(f"{ARCHIVES}/{cik}/{nodash}/index.json",
                                      SEC_CACHE / "filing_index" / f"{accn}.json"))
    names = [i["name"] for i in idx["directory"]["item"]]
    htm_xml = [n for n in names if n.endswith("_htm.xml")]
    if htm_xml:
        return f"{ARCHIVES}/{cik}/{nodash}/{htm_xml[0]}"
    plain = [n for n in names if n.endswith(".xml") and not SKIP_FILES.search(n)]
    return f"{ARCHIVES}/{cik}/{nodash}/{plain[0]}" if plain else None


def fetch_filing(ticker: str, cik: int, form: str, filed: str, accn: str, refresh: bool = False) -> pd.DataFrame:
    out = INSTANCES / ticker / f"{accn}.parquet"
    if out.exists() and not refresh:
        return pd.read_parquet(out)
    url = _instance_url(cik, accn)
    if url is None:
        df = pd.DataFrame(columns=COLUMNS)
    else:
        tmp = SEC_CACHE / "tmp" / f"{accn}.xml"
        xml = sec_client.fetch(url, tmp, refresh=True)
        df = parse_instance(xml, ticker, cik, form, filed, accn)
        tmp.unlink(missing_ok=True)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out, index=False)
    return df


def filing_list(since: str = "2015-01-01") -> pd.DataFrame:
    tickers = sec_client.company_tickers()
    frames = []
    for t in COMPANIES:
        f = filings(tickers[t])
        f = f[f["form"].isin(FORMS) & (f["filingDate"] >= since) & (f["isXBRL"] == 1)]
        frames.append(f.assign(ticker=t)[["ticker", "cik", "form", "filingDate", "accessionNumber", "reportDate"]])
    return pd.concat(frames, ignore_index=True)


def build(since: str = "2015-01-01", workers: int = 4) -> pd.DataFrame:
    todo = filing_list(since)
    frames = []
    with ThreadPoolExecutor(workers) as pool:
        futs = {pool.submit(fetch_filing, r.ticker, r.cik, r.form, r.filingDate, r.accessionNumber): r
                for r in todo.itertuples()}
        for i, fut in enumerate(as_completed(futs), 1):
            r = futs[fut]
            try:
                frames.append(fut.result())
            except Exception as e:  # noqa: BLE001 - keep going; report at the end
                print(f"FAILED {r.ticker} {r.form} {r.accessionNumber}: {e}")
            if i % 50 == 0:
                print(f"{i}/{len(futs)} filings")
    return pd.concat([f for f in frames if len(f)], ignore_index=True)


if __name__ == "__main__":
    df = build()
    print(f"{len(df):,} facts from {df.accn.nunique()} filings")
