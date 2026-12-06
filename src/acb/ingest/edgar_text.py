"""EDGAR filing lookup and document download (cached).

Works for pre-XBRL filings too: the submissions API lists old filings in its
`filings.files` pages, and each filing's full submission text is at
/Archives/edgar/data/<cik>/<accession>.txt.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import quote_plus

import pandas as pd
from bs4 import BeautifulSoup

from acb.ingest import sec_client
from acb.ingest.sec_client import SEC_CACHE

ARCHIVES = "https://www.sec.gov/Archives/edgar/data"


def search_company(name: str, form: str = "10-K") -> list[tuple[int, str]]:
    """EDGAR company-name search -> [(cik, name)]. Includes defunct registrants."""
    slug = re.sub(r"[^a-z0-9]+", "_", name.lower())
    url = (
        "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&company="
        f"{quote_plus(name)}&type={form}&dateb=&owner=include&count=40&output=atom"
    )
    xml = sec_client.fetch(url, SEC_CACHE / "company_search" / f"{slug}_{form or 'any'}.xml")
    soup = BeautifulSoup(xml, "xml")
    info = soup.find("company-info")
    if info and info.find("cik"):  # a unique match returns that company's own feed
        nm = info.find("conformed-name") or info.find("name")
        return [(int(info.find("cik").text), nm.text.strip() if nm else name)]
    out = []
    for entry in soup.find_all("entry"):
        cik = entry.find("cik")
        nm = entry.find("name")
        if cik and nm:
            out.append((int(cik.text), nm.text.strip()))
    return out


def filings(cik: int) -> pd.DataFrame:
    """All filings for a CIK (recent + older pages)."""
    sub = sec_client.submissions(cik)
    frames = [pd.DataFrame(sub["filings"]["recent"])]
    for f in sub["filings"].get("files", []):
        page = sec_client.fetch_json(
            f"https://data.sec.gov/submissions/{f['name']}", SEC_CACHE / "submissions" / f["name"]
        )
        frames.append(pd.DataFrame(page))
    df = pd.concat(frames, ignore_index=True)
    df["cik"] = cik
    df["entity"] = sub.get("name")
    return df


@dataclass
class Filing:
    cik: int
    accession: str
    form: str
    filing_date: str
    report_date: str

    @property
    def nodash(self) -> str:
        return self.accession.replace("-", "")

    @property
    def index_url(self) -> str:
        return f"{ARCHIVES}/{self.cik}/{self.nodash}/{self.accession}-index.htm"

    @property
    def txt_url(self) -> str:
        return f"{ARCHIVES}/{self.cik}/{self.nodash}/{self.accession}.txt"


def annual_reports(cik: int, start: str, end: str, forms=("10-K", "10-K405", "10-K/A", "10-K405/A")) -> list[Filing]:
    df = filings(cik)
    df = df[df["form"].isin(forms) & (df["filingDate"] >= start) & (df["filingDate"] <= end)]
    return [
        Filing(cik, r.accessionNumber, r.form, r.filingDate, r.reportDate)
        for r in df.sort_values("filingDate").itertuples()
    ]


def full_text(f: Filing) -> str:
    """The complete submission text (all documents), cached."""
    raw = sec_client.fetch(f.txt_url, SEC_CACHE / "filings" / str(f.cik) / f"{f.accession}.txt")
    return raw.decode("latin-1")


def plain_text(f: Filing) -> str:
    """Full submission with HTML stripped (old filings are mostly plain text already)."""
    txt = full_text(f)
    if "<html" in txt.lower()[:200000]:
        txt = BeautifulSoup(txt, "lxml").get_text("\n")
    return txt
