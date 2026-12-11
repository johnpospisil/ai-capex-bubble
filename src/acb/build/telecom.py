"""Telecom-boom comparison panel, 1995–2002, read from each company's 10-K.

Every value is a line quoted from a financial statement in the company's own annual report
(plain-text EDGAR filings of the period; the full submission includes the Exhibit 13 annual
report where the 10-K incorporates the financials by reference).

Pass 1 (`first`): the value as first reported, current-year column of the 10-K for that fiscal year.
Pass 2 (`check`): an independent re-read of the same figure from a different document, the
comparative (prior-year) column of the next year's 10-K. Differences are logged in
data/reference/telecom_discrepancies.csv with a reason (restatement, reclassification,
discontinued operations, pooling of interests, extraction error fixed).
WorldCom and Qwest restated 2000–2001 (fraud/accounting restatements): their restated values come
from the 2002 10-Ks filed in 2004/2003 and are kept as basis="restated" next to "as_reported".

Outputs
  data/reference/telecom_financials.csv  long: company, fiscal_year, metric, value_musd, basis, quote, source…
  data/reference/telecom_discrepancies.csv
  data/processed/telecom_annual.csv      wide: one row per company-year (as reported) + derived ratios
"""
from __future__ import annotations

import gzip
import re
from dataclasses import dataclass
from functools import lru_cache

import lxml.html
import pandas as pd

from acb.ingest.edgar_text import ARCHIVES, Filing, annual_reports, full_text
from acb.ingest.filing_text import html_to_text
from acb.ingest.sec_client import SEC_CACHE

TEXT = SEC_CACHE / "text" / "telecom"

# company -> (group, CIKs, fiscal-year-end month)
PANEL: dict[str, tuple[str, tuple[int, ...], int]] = {
    "WorldCom": ("Carrier", (723527,), 12),
    "Qwest": ("Carrier", (1037949,), 12),
    "AT&T": ("Carrier", (5907,), 12),
    "Sprint": ("Carrier", (101830,), 12),
    "Level 3": ("Fibre / CLEC", (794323,), 12),
    "Global Crossing": ("Fibre / CLEC", (1061322,), 12),
    "Williams Communications": ("Fibre / CLEC", (1044583,), 12),
    "XO (Nextlink)": ("Fibre / CLEC", (1015126, 1111634), 12),
    "McLeodUSA": ("Fibre / CLEC", (919943,), 12),
    "Metromedia Fiber": ("Fibre / CLEC", (1043533,), 12),
    "Genuity": ("Fibre / CLEC", (1110794,), 12),
    "PSINet": ("Fibre / CLEC", (940716,), 12),
    "Winstar": ("Fibre / CLEC", (868797,), 12),
    "Teligent": ("Fibre / CLEC", (1047021,), 12),
    "Exodus": ("Data centres", (1013740,), 12),
    "Lucent": ("Vendor", (1006240,), 9),
    "Nortel": ("Vendor", (72911,), 12),
    "Cisco": ("Vendor", (858877,), 7),
}
GROUP_ORDER = ["Carrier", "Fibre / CLEC", "Data centres", "Vendor"]
YEARS = range(1995, 2003)
METRICS = ["revenue", "operating_income", "d_and_a", "operating_cash_flow", "capex", "total_debt", "cash", "impairments"]

# Restated figures published after the frauds/accounting reviews (fiscal year of the filing).
RESTATED_FILINGS = {"WorldCom": "0001193125-04-039709", "Qwest": "0001047469-03-033514"}


# Annual reports whose financial statements are only in an amendment (Exhibit 13 filed later).
SOURCE_FILING: dict[tuple[str, int], tuple[str, str, str]] = {  # (company, fy) -> (accession, form, filed)
    ("AT&T", 1998): ("0000005907-99-000024", "10-K/A", "1999-07-12"),
    ("AT&T", 1999): ("0000005907-01-000002", "10-K/A", "2001-01-26"),
}


# Years with no 10-K of their own (before the first 10-K, or skipped in bankruptcy): taken from the
# comparative columns of the next 10-K that shows them, and checked against the one after.
COMPARATIVE_YEARS: dict[str, tuple[int, ...]] = {
    "Global Crossing": (2001,),            # no FY2001 10-K (Chapter 11, January 2002)
    "Nortel": (1998, 1999),                # filed 40-F annual reports in Canada before 2000
    "Williams Communications": (1997, 1998),  # IPO October 1999
    "Genuity": (1999,),                    # IPO June 2000 (spun out of GTE)
    "Exodus": (1997,),
}


def fiscal_year(report_date: str, fye: int) -> int:
    """Fiscal year label = calendar year in which the fiscal year ends (Cisco FY2000 ends July 2000)."""
    y, m = int(report_date[:4]), int(report_date[5:7])
    return y if m >= 3 or fye >= 3 else y - 1  # 52/53-week years ending early Jan belong to the prior year


def filings() -> pd.DataFrame:
    rows = []
    for co, (group, ciks, fye) in PANEL.items():
        for cik in ciks:
            for f in annual_reports(cik, "1996-01-01", "2004-03-31", forms=("10-K", "10-K405")):
                fy = fiscal_year(f.report_date, fye)
                if fy > 2002:
                    continue
                accn, form, filed = SOURCE_FILING.get((co, fy), (f.accession, f.form, f.filing_date))
                rows.append(dict(company=co, group=group, cik=cik, fiscal_year=fy, form=form,
                                 filed=filed, accn=accn, report_date=f.report_date))
    return pd.DataFrame(rows).sort_values(["company", "fiscal_year"]).reset_index(drop=True)


def index_url(cik: int, accn: str) -> str:
    return f"{ARCHIVES}/{cik}/{accn.replace('-', '')}/{accn}-index.htm"


DOC = re.compile(r"<DOCUMENT>(.*?)</DOCUMENT>", re.DOTALL | re.IGNORECASE)


def html_rows(html: str) -> str:
    """HTML to text with every table row on one line, cells joined by ' | ' (cells often hold <p>/<div>)."""
    root = lxml.html.fromstring(html.encode("latin-1", "replace"))
    for tr in list(root.iter("tr")):
        cells = [re.sub(r"\s+", " ", td.text_content().replace("\xa0", " ")).strip()
                 for td in tr if isinstance(td.tag, str) and td.tag.lower() in ("td", "th")]
        line = " | ".join(c for c in cells if c)
        line = re.sub(r"\s*\|\s*\)", ")", line)            # "(35 | )"  -> "(35)"
        line = re.sub(r"\$\s*\|\s*", "$ ", line)            # "$ | 32,202" -> "$ 32,202"
        line = re.sub(r"\(\s*\|\s*", "(", line)
        tail = tr.tail
        for child in list(tr):
            tr.remove(child)
        tr.text = line
        tr.tail = tail
    return html_to_text(lxml.html.tostring(root))


def text(cik: int, accn: str) -> str:
    """Whole submission as plain text: HTML documents flattened with ' | ' between table cells."""
    path = TEXT / f"{accn}.txt.gz"
    if path.exists():
        return gzip.decompress(path.read_bytes()).decode("utf-8")
    f = Filing(cik, accn, "", "", "")
    raw = full_text(f)
    parts = []
    for doc in DOC.findall(raw) or [raw]:
        body = re.search(r"<TEXT>(.*)</TEXT>", doc, re.DOTALL | re.IGNORECASE)
        body = body.group(1) if body else doc
        if re.search(r"<(html|table|p|div)\b", body[:20000], re.IGNORECASE):
            try:
                body = html_rows(body)
            except Exception:  # noqa: BLE001, S112 - binary/uuencoded attachments
                continue
        elif re.match(r"\s*begin \d{3} ", body):  # uuencoded graphic/PDF
            continue
        parts.append(body)
    out = "\n".join(parts).replace("\r", "")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(out.encode("utf-8"), 6))
    return out


# ---------------------------------------------------------------------------- number parsing
NUM = re.compile(r"\(?\$?\s*\(?\s*(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?\s*\)?|(?<![\w.-])(?:--|—|–|-)(?![\w.-])")


def numbers(line: str) -> list[float]:
    """Numeric columns on a statement line, after the label. '(1,234)' -> -1234, '--' -> 0."""
    m = re.search(r"[.\s|]{2,}|\|", line)  # label ends at dot leaders, spacing or a table cell
    unlabelled = re.match(r"\s*[($]*\s*\d", line)  # a total row with no label
    tail = line if unlabelled or not m else line[m.start():]
    out = []
    for mm in NUM.finditer(tail):
        tok = mm.group(0).strip()
        if mm.group(1) is None:
            out.append(0.0)
            continue
        v = float(mm.group(1).replace(",", "") + ("." + mm.group(2) if mm.group(2) else ""))
        out.append(-v if tok.startswith("(") or tok.endswith(")") else v)
    return out


@dataclass
class Hit:
    line_no: int
    line: str
    values: list[float]
    start: int = 0  # first line of the statement block the line sits in


def _tabular(lines: list[str], i: int, ahead: int = 40, need: int = 6) -> bool:
    """A real statement heading is followed closely by many numeric rows (a contents-page entry is not)."""
    return sum(len(numbers(ln)) >= 2 for ln in lines[i + 1:i + 1 + ahead]) >= need


# ---------------------------------------------------------------------------- extraction rules
UNIT = re.compile(r"in 000'?s|\(000'?s|in \$000|in thousands|thousands of (u\.s\. )?dollars|\(000'?s?\)|000'?s omitted|\$000|dollars in thousands"
                  r"|\(thousands|thousands,? except"
                  r"|(?P<m>in millions|millions of (u\.s\. )?dollars|dollars in millions|\$ ?millions|\(millions"
                  r"|millions,? except)", re.IGNORECASE)


@dataclass
class Rule:
    label: str               # regex for the statement line
    section: str | None = None  # IS / CF / BS (or a heading regex); None = whole filing
    col: int | None = None   # value column; None = the column headed by the fiscal year (else 0)
    nth: int = 0             # which matching line (0 = first)
    within: int = 250        # lines after the section heading
    sign: int = 1            # multiply (components that are subtracted)
    scale: float | None = None  # force units (1 = $ millions, 0.001 = $ thousands)
    min_values: int | None = None  # numbers the line must carry (default 2: this year and a comparative)
    sum_all: bool = False    # add every matching line of the first block that has one (debt components)
    optional: bool = False   # a term that may be absent (counts as zero), e.g. short-term debt
    note: str = ""           # what the line is, when its label does not say (e.g. an unlabelled total row)
    cols: tuple[int, ...] | None = None  # add these fixed columns (fresh-start years: predecessor + successor)
    skip_values: int = 0     # numbers inside the label to ignore ("net of proceeds of $414, $354 and $198")
    allow_pct: bool = False  # accept a line containing '%' (debt described by its coupon)
    max_values: int | None = None  # at most this many numbers (balance sheets: excludes maturity/obligation tables)
    label_only: bool = False  # reject sentences (notes text) that happen to contain the label words
    main_cf: bool = False  # only the first cash-flow statement, up to its operating-cash-flow total


# metric -> terms that are added; each term is a list of alternative rules tried in order.
DEFAULT: dict[str, list[list[Rule]]] = {
    "revenue": [[Rule(r"^\W*net operating revenues|^\W*total net sales|^\W*total (net )?sales\b|^\W*net revenues?\b|^\W*(total )?(operating )?revenues?\W*$|^\W*(total )?(operating )?revenues?\s*[.\s|$\d(]"
                     r"|^\W*net sales|^\W*total (net )?revenues?|^\W*revenues?,? net", "IS")]],
    "operating_income": [[Rule(r"^\W*(total )?operating (income|loss|profit)|^\W*income \(loss\) from operations"
                              r"|^\W*(loss|income|earnings) from operations|^\W*operating income \(loss\)|^\W*earnings \(loss\) from operations"
                              r"|^\W*operating earnings|^\W*(loss|income) from continuing operations before", "IS")]],
    # D&A: the cash-flow add-back (total non-cash D&A, incl. goodwill amortization), else the income-statement line.
    "d_and_a": [[Rule(r"^\W*depreciation,? (and|&) amortization|^\W*depreciation, amortization|^\W*amortization and depreciation",
                      "CF"),
                 Rule(r"^\W*depreciation,? (and|&) amortization", "IS"),
                 Rule(r"^\W*depreciation", "CF")]],
    "operating_cash_flow": [[Rule(r"^\W*net cash.{0,60}operating activities|^\W*cash (provided|generated).{0,30}operating "
                                  r"activities", "CF"),
                             Rule(r"^\W*net cash.{0,60}operat|^\W*cash (provided|generated).{0,30}operat", "CF")]],
    "capex": [[Rule(r"^\W*(capital expenditures|purchases? of (property|plant|fixed)|additions to (property|plant|fixed)"
                   r"|expenditures for (property|plant)|capital expended"
                   r"|capital additions|acquisitions? of property|purchases? of equipment)", "CF")]],
    "total_debt": [[Rule(r"^\W*(short-term (debt|borrowings|notes)|notes payable|commercial paper|loans payable"
                        r"|current (portion|maturities|installments) of (long[- ]term )?(debt|obligations|notes|capital lease)"
                        r"|debt maturing within one year|bank loans)", "BS", sum_all=True, optional=True, max_values=4)],
                   [Rule(r"^\W*(long[- ]term (debt|obligations|borrowings)|senior (secured |subordinated )?(discount )?notes"
                        r"|(convertible )?subordinated (notes|debentures)|capital lease obligations|obligations under capital"
                        r"|notes payable, (less|net of) current|debt and capital lease obligations"
                        r"|long-term debt and capital lease)", "BS", sum_all=True, max_values=4)]],
    "cash": [[Rule(r"^\W*cash and (cash )?equivalents|^\W*cash and temporary", "BS", max_values=4)]],
    # Non-cash impairments and write-downs of operating assets (goodwill, intangibles, property, network),
    # added back in the cash-flow statement. Impairments of investments sit below operating income: excluded.
    "impairments": [[Rule(r"^(?!.*\b(investments?|securities|marketable|equity (method|investees?)|affiliates?)\b)"
                          r"\W*.*\b(impairments?|write[- ]?downs?)\b", "CF", sum_all=True, optional=True,
                          label_only=True, main_cf=True)]],
}


HEAD = re.compile(r"statements? of (consolidated |combined )?(operations|income|earnings|cash flows?)|balance sheets?"
                  r"|statements? of financial position", re.IGNORECASE)
KIND = {"CF": re.compile(r"cash flow", re.IGNORECASE), "BS": re.compile(r"balance|position", re.IGNORECASE)}


def _kind(line: str) -> str:
    return next((k for k, rx in KIND.items() if rx.search(line)), "IS")


def sections(lines: list[str]) -> list[tuple[str, int, int, int]]:
    """(kind, first line, end line, level) of every statement-like block: a heading followed by numeric rows.

    `level` ranks blocks: consolidated statements (heading "Consolidated Statements of Cash Flows") rank
    above combined statements (tracking groups, carve-outs), which rank above anything else; an upper-case
    heading ranks above a mixed-case one (selected-data tables reuse the mixed-case wording).
    """
    def split(i: int) -> bool:  # "Consolidated Statements of" / "Operations", or "CONSOLIDATED" / "BALANCE SHEETS"
        ln = lines[i].strip()
        return i + 1 < len(lines) and (ln.endswith(" of") or ln.upper() in ("CONSOLIDATED", "COMBINED")
                                       or bool(re.search(r"statements? of cash$", ln, re.IGNORECASE)))

    def heading(i: int) -> str:
        ln = lines[i].strip()
        return f"{ln} {lines[i + 1].strip()}" if split(i) else ln

    heads = [i for i, ln in enumerate(lines) if len(ln.strip()) < 140 and HEAD.search(heading(i))
             and not (i and split(i - 1)) and _tabular(lines, i, 40, 8)]
    out = []
    for k, i in enumerate(heads):
        end = min(len(lines), i + 160, heads[k + 1] if k + 1 < len(heads) else len(lines))
        head = heading(i)
        level = 0  # 2 = consolidated statements, 1 = combined (tracking groups, carve-outs), 0 = other blocks
        m = re.search(r"(CONSOLIDATED|COMBINED)\s+(STATEMENTS?|BALANCE)", head, re.IGNORECASE)
        if (m and len(head) < 90 and not re.search(r"CONSOLIDATING|CONDENSED", head.upper())
                and not head.endswith((".", ":"))
                and head[:m.start()] == head[:m.start()].upper()  # no prose before it ("we have audited the ...")
                and sum(len(numbers(ln)) >= 2 for ln in lines[i + 1:end]) >= 6):  # a table, not a contents entry
            level = (2 if m.group(1).upper() == "CONSOLIDATED" else 1) + (2 if m.group(0).isupper() else 0)
        out.append((_kind(head), i, end, level))
    return out


def _scale(lines: list[str], i: int, default: float | None, start: int | None = None) -> float | None:
    """Units of a statement line: from the block's own header if it states them, else the nearest above."""
    if start is not None:
        for j in range(max(0, start - 4), i):
            m = UNIT.search(lines[j])
            if m:
                return 1.0 if m.group("m") else 0.001
    for j in range(i, max(-1, i - 250), -1):
        m = UNIT.search(lines[j])
        if m:
            return 1.0 if m.group("m") else 0.001
    return default


@lru_cache(maxsize=8)
def _parsed(txt: str) -> tuple[list[str], list[tuple[str, int, int, int]]]:
    lines = txt.split("\n")
    return lines, sections(lines)


def hits(txt: str, rule: Rule) -> list[Hit]:
    lines, secs_all = _parsed(txt)
    need = rule.min_values or 2
    if rule.section in ("IS", "CF", "BS"):
        secs = [(a, b, lv) for k, a, b, lv in secs_all if k == rule.section]
        # the highest-ranked blocks the filing has: consolidated statements, else combined, else any
        top = max((lv for _, _, lv in secs), default=0)
        spans = [(a, b) for a, b, lv in secs if lv == top]
        if rule.main_cf:  # blocks up to the first one with the operating total (a statement may split in two)
            ends = [k for k, (a, b) in enumerate(spans) if any(OCF_TOTAL.search(" ".join(lines[i:i + 2])) for i in range(a, b))]
            spans = spans[:ends[0] + 1] if ends else spans[:1]
    elif rule.section:  # a sub-heading inside a statement, e.g. "Long-term debt (Note 10):"
        rx = re.compile(rule.section, re.IGNORECASE)
        spans = [(i, min(len(lines), i + rule.within)) for i, ln in enumerate(lines) if rx.search(ln)]
    else:
        spans = [(0, len(lines))]
    rx = re.compile(rule.label, re.IGNORECASE)
    out, seen = [], set()
    starts = [a for _, a, _, lv in secs_all if lv > 0] if rule.section not in (None, "IS", "CF", "BS") else []
    for a, b in spans:
        block = max((x for x in starts if x <= a), default=a)  # where the column headings are
        for i, row in rows(lines, a, b):
            if i in seen:
                continue
            # the label may have wrapped over several lines; it may also follow an unpunctuated sub-heading,
            # so try the row from each of its lines
            for k in range(len(row)):
                if k and row[k].strip()[:1].islower():
                    continue  # the continuation of a wrapped label, not a label of its own
                ln = " ".join(x.strip() for x in row[k:])
                if rx.search(ln):
                    vals = numbers(ln)
                    if (len(vals) >= need and (rule.max_values is None or len(vals) <= rule.max_values)
                            and (rule.allow_pct or "%" not in ln) and not PROSE.search(ln)
                            and not (rule.label_only and (SENTENCE.search(ln) or NOTE_HEAD.match(ln)))):
                        seen.add(i)
                        out.append(Hit(i + k, ln, vals, block if starts else a))
                    break
    return out


NOTE_HEAD = re.compile(r"^\W*\(?[a-z0-9]{1,2}\)\s*\|")  # "(l) | Impairment of ..." in the notes
OCF_TOTAL = re.compile(r"^\W*(net )?cash.{0,60}operat", re.IGNORECASE)
SENTENCE = re.compile(r"\.\s+[A-Za-z]|\b(the|is|was|were|are|if|when|no|which|its)\b", re.IGNORECASE)
PROSE = re.compile(r"\b(million|billion)\b", re.IGNORECASE)  # a sentence, not a statement line
SEPARATOR = re.compile(r"^[\s\-=_|.]*$")


def rows(lines: list[str], a: int, b: int, max_wrap: int = 4) -> list[tuple[int, list[str]]]:
    """Statement rows: label lines (up to max_wrap, wrapped labels) ending in a line that carries values."""
    out, buf, start = [], [], a
    for i in range(a, b):
        ln = lines[i]
        if SEPARATOR.match(ln):
            buf = []
            continue
        if numbers(ln):
            out.append((start if buf else i, buf + [ln]))
            buf = []
            continue
        if ln.rstrip().endswith(":"):
            buf = []
            continue
        if not buf:
            start = i
        buf.append(ln)
        if len(buf) > max_wrap:
            buf.pop(0)
            start += 1
    return out


YEAR = re.compile(r"\b(?:19|20)\d{2}\b")


def year_columns(lines: list[str], a: int, i: int) -> list[int]:
    """Column years of a statement: the last header row between the block start and line i."""
    best: list[int] = []
    for ln in lines[max(0, a - 3):i]:
        ys = [int(y) for y in YEAR.findall(ln)]
        rest = YEAR.sub("", ln)
        if len(ys) >= 2 and len(set(ys)) == len(ys) and len(re.findall(r"\d", rest)) <= 6:
            best = ys
    return best


def apply(txt: str, rule: Rule, fy: int | None = None, default_scale: float | None = None, prior: bool = False
          ) -> tuple[float, str, float] | None:
    """(value in $M, quoted line(s), scale) for one rule, or None.

    The column is the one headed by `fy`. With prior=True (pass 2, reading a later filing's
    comparative column) a line whose header lacks `fy` is skipped instead of falling back to column 0.
    """
    lines = txt.split("\n")
    valid = []
    for h in hits(txt, rule):
        vals = h.values[rule.skip_values:]
        if rule.cols is not None:
            if max(rule.cols) >= len(vals):
                continue
            v = sum(vals[c] for c in rule.cols)
        else:
            col = rule.col
            if col is None:
                ys = year_columns(lines, h.start, h.line_no)
                if fy in ys:
                    col = ys.index(fy)
                elif prior:
                    continue
                else:
                    col = 0
            if col >= len(vals) or col < -len(vals):
                continue
            v = vals[col]
        scale = rule.scale or _scale(lines, h.line_no, default_scale, h.start)
        if scale is not None:
            valid.append((h, scale, v))
    if not rule.sum_all:
        if len(valid) <= rule.nth:
            return None
        h, scale, v = valid[rule.nth]
        return rule.sign * v * scale, h.line, scale
    blocks = list(dict.fromkeys(h.start for h, _, _ in valid))
    if len(blocks) <= rule.nth:
        return None
    part = [(h, sc, v) for h, sc, v in valid if h.start == blocks[rule.nth]]
    return rule.sign * sum(v * sc for _, sc, v in part), " || ".join(h.line for h, _, _ in part), part[0][1]


# ---------------------------------------------------------------------------- per-company rules
# Keyed (company, None) for every filing of a company or (company, accession) for one filing. A metric
# maps to terms (added) of alternatives (first that matches), as in DEFAULT.
_SPLIT_YEAR = "fresh-start year: reorganized period (Apr 17-Dec 31, 2002) + predecessor period (Jan 1-Apr 16, 2002)"
_MCLEOD_99_CF = ("the 1999 cash-flow statement is headed '(IN THOUSANDS)' but its figures are in millions, as in the "
                 "income statement and balance sheet of the same filing and the 2000 10-K")
OVERRIDES: dict[tuple, dict[str, list[list[Rule]]]] = {
    # WorldCom 1999-2000: Embratel and undersea-cable capex shown on a second line.
    ("WorldCom", None): {"capex": [DEFAULT["capex"][0],
                                   [Rule(r"^\W*capital expenditures,? embratel", "CF", optional=True,
                                         note="plus the separate 'Capital expenditures, Embratel and undersea cables' line")]]},
    ("AT&T", "0000005907-96-000010"): {"capex": [[Rule(r"^\W*capital expenditures, net of proceeds", "CF", skip_values=3,
                                                       note="capex net of proceeds from disposals ($414M in 1995)")]]},
    ("Qwest", "0000927356-98-000349"): {"revenue": [[Rule(r"^\W*696,703\b", "IS", min_values=3,
                                                          note="total revenue: the unlabelled total row under 'Revenue:' "
                                                               "(carrier, commercial and network construction services)")]]},
    # Global Crossing: subsea-cable construction is its own investing line before 2000.
    ("Global Crossing", None): {"capex": [
        [Rule(r"^\W*cash paid for construction", "CF", optional=True,
              note="cash paid for construction in progress and capacity available for sale (subsea systems)")],
        [Rule(r"^\W*purchases of property", "CF", optional=True)]]},
    ("Williams Communications", None): {"total_debt": [
        [Rule(r"^\W*(Affiliates|Other)\b", r"^\W*Long-term debt due within one year \(Note", within=4, sum_all=True,
              optional=True, note="long-term debt due within one year: affiliates + other")],
        [Rule(r"^\W*(Affiliates|Other|The Williams Companies)\b", r"^\W*Long-term debt( \(Note \d+\))?:\s*$", within=4,
              sum_all=True, note="long-term debt: owed to affiliates/The Williams Companies + other"),
         *DEFAULT["total_debt"][1]]]},
    ("McLeodUSA", "0000928385-00-000983"): {
        **{m: [[Rule(r.label, r.section, scale=1.0, note=_MCLEOD_99_CF) for r in DEFAULT[m][0] if r.section == "CF"]]
           for m in ("operating_cash_flow", "capex")},
        "d_and_a": [[DEFAULT["d_and_a"][0][1]]]},  # the cash-flow statement splits depreciation and amortization
    ("McLeodUSA", "0001047469-03-011275", 2002): {
        "revenue": [[Rule(r"^\W*Revenues \|", "IS", cols=(0, 1), note=_SPLIT_YEAR)]],
        "operating_income": [[Rule(r"^\W*Operating loss \|", "IS", cols=(0, 1), note=_SPLIT_YEAR)]],
        "d_and_a": [[Rule(r"^\W*Depreciation and amortization \|", "IS", cols=(0, 1), note=_SPLIT_YEAR)]],
        "operating_cash_flow": [[Rule(r"^\W*Net cash provided by \(used in\) operating", "CF", cols=(0, 1), note=_SPLIT_YEAR)]],
        "capex": [[Rule(r"^\W*Purchases of property", "CF", cols=(0, 1), note=_SPLIT_YEAR)]],
        # The reorganized balance sheet has one column; later tables repeat the labels for Dec 2001, so the
        # rows are pinned by their printed values.
        "cash": [[Rule(r"^\W*Cash and cash equivalents \| \$ 170\.6\s*$", None, col=0, min_values=1, scale=1.0,
                       note="reorganized company balance sheet, December 31, 2002 (single column)")]],
        "total_debt": [[Rule(r"^\W*Current maturities of long-term debt \| \$ 15\.0\s*$", None, col=0, min_values=1, scale=1.0,
                             note="reorganized company balance sheet, December 31, 2002 (single column)")],
                       [Rule(r"^\W*Long-term debt less current maturities \| 704\.9\s*$", None, col=0, min_values=1, scale=1.0)]]},
    # Winstar: 'Operating revenues' is a header over its components; use the total line.
    ("Winstar", None): {"revenue": [[Rule(r"^\W*Total operating revenues", "IS")]]},
    # Winstar FY1996 10-K: columns run oldest first (FY Feb-1995, unaudited ten months 1994, ten months to
    # Dec-1995, year 1996) and the balance sheet adds a pro forma column after Dec-1996.
    ("Winstar", "0000912057-97-011219", 1996): {
        **{m: [[Rule(r.label, r.section, col=-1, note="year ended Dec 31, 1996 (last column; columns run oldest first)")
                for r in term] for term in (DEFAULT[m] if m != "revenue" else [[Rule(r"^\W*Total operating revenues", "IS")]])]
           for m in ("revenue", "operating_income", "d_and_a", "operating_cash_flow", "capex")},
        **{m: [[Rule(r.label, r.section, col=1, sum_all=r.sum_all, optional=r.optional,
                     note="December 31, 1996 historical (column 1; column 2 is pro forma)") for r in term] for term in DEFAULT[m]]
           for m in ("total_debt", "cash")}},
    ("Nortel", "0000950144-01-003499"): {"operating_income": [[Rule(
        r"^\W*\(3,065\)\s+79\s+\(765\)", "IS", min_values=3,
        note="operating earnings (loss): the unlabelled subtotal of revenues less all operating expenses, "
             "after 'Gain on sale of businesses'")]]},
    ("XO (Nextlink)", "0000950133-03-000857", 2002): {
        "cash": [[Rule(DEFAULT["cash"][0][0].label, "BS", col=1, note="December 31, 2002 actual (column 1 is pro forma)")]]},
    ("PSINet", "0000912057-01-509042"): {"revenue": [[Rule(r"^\W*995\.5\s+534\.1", "IS", min_values=3,
                                                           note="total revenue: the unlabelled total row under 'Revenue:'")]]},
    ("Teligent", "0001047021-99-000002", 1998): {"total_debt": [[Rule(r"Senior Notes, due 2007|Discount Notes, due 2008", "BS", col=-2,
                                                                sum_all=True, allow_pct=True,
                                                                note="11 1/2% Senior Notes + 11 1/2% Series B Discount Notes")]]},
    ("Teligent", "0001047021-99-000002", 1997): {"total_debt": [[Rule(r"Senior Notes, due 2007|Discount Notes, due 2008", "BS",
                                                                      col=-1, sum_all=True, allow_pct=True,
                                                                      note="11 1/2% Senior Notes (+ Discount Notes, nil)")]]},
    ("Teligent", "0000950133-01-500354"): {"revenue": [[Rule(r"^\W*Communication services", "IS",
                                                             note="revenues: the only line under 'REVENUES:'")]]},
    # Lucent FY1996 was a nine-month transition period; use the twelve months to Sep 30, 1996 shown in the
    # FY1997 10-K (second column) so the year is comparable.
    ("Lucent", "0000950123-97-010554", 1996): {
        m: [[Rule(r.label, r.section, cols=(1,), note="twelve months ended Sep 30, 1996 (FY1996 was a 9-month "
                                                       "transition period)") for r in DEFAULT[m][0] if r.section != "BS"]]
        for m in ("revenue", "operating_income", "d_and_a", "operating_cash_flow", "capex")},
}
# Fiscal years whose own 10-K is not used: the figures come from the next 10-K's comparative columns.
DROP_OWN: dict[tuple[str, int], str] = {
    ("Lucent", 1996): "the FY1996 10-K covers a nine-month transition period (January-September 1996)",
    ("Metromedia Fiber", 1997): "the FY1997 statements are in whole dollars with typesetting breaks inside figures",
    ("Teligent", 1997): "the FY1997 statements are in whole dollars",
}
# First fiscal year in scope: Level 3 was Peter Kiewit Sons' (construction and mining) until the 1998 split-off.
SCOPE_START = {"Level 3": 1998}
# (company, fiscal_year, metric) -> why there is no comparable value
NOT_AVAILABLE: dict[tuple[str, int, str], str] = {
    **{(co, fy, "total_debt"): "in Chapter 11 at year end: pre-petition debt sits inside 'liabilities subject to "
                               "compromise', not in debt lines" for co, fy in (("WorldCom", 2002), ("XO (Nextlink)", 2002),
                                                                              ("Global Crossing", 2002))},
    ("Nortel", 1998, "total_debt"): "the FY2000 10-K (first 10-K) shows two balance-sheet years only",
    ("Nortel", 1998, "cash"): "the FY2000 10-K (first 10-K) shows two balance-sheet years only",
    ("Williams Communications", 1997, "total_debt"): "first 10-K (FY1999) shows two balance-sheet years only",
    ("Williams Communications", 1997, "cash"): "first 10-K (FY1999) shows two balance-sheet years only",
}
# Fiscal years with no usable later comparative column to check against.
NO_CHECK: dict[tuple[str, int], str] = {
    ("McLeodUSA", 2001): "the FY2002 10-K is a fresh-start filing that re-presents 2001 for discontinued operations "
                         "in separate predecessor schedules; no like-for-like comparative column",
}
# Balance sheets with no borrowings at all (value 0).
NO_DEBT: dict[str, str] = {"Cisco": "no short- or long-term debt on the consolidated balance sheet (fiscal 1996-2002)"}
POSITIVE = {"capex", "d_and_a", "impairments"}
NO_LINE = {"impairments": "no impairment or write-down line in the cash-flow statement (taken as zero)"}  # outflows/expenses stored as positive amounts


def spec(company: str, accn: str, fy: int, metric: str) -> list[list[Rule]]:
    for key in ((company, accn, fy), (company, accn), (company, None)):
        if metric in OVERRIDES.get(key, {}):
            return OVERRIDES[key][metric]
    return DEFAULT[metric]


def extract(txt: str, company: str, accn: str, fy: int, metric: str, prior: bool = False
            ) -> tuple[float, str, str] | None:
    """Value ($M), quoted statement line(s) and rule notes for one metric of one filing, or None."""
    total, quotes, notes = 0.0, [], []
    for term in spec(company, accn, fy, metric):
        got = next(((g, r) for g, r in ((apply(txt, r, fy, prior=prior), r) for r in term) if g is not None), None)
        if got is None:
            if all(r.optional for r in term):
                continue
            return None
        (val, quote, _), rule = got
        total += val
        quotes.append(quote)
        if rule.note:
            notes.append(rule.note)
    if not quotes:
        return (0.0, "", NO_LINE[metric]) if metric in NO_LINE else None
    return (abs(total) if metric in POSITIVE else total), " || ".join(quotes), "; ".join(notes)


def passes() -> pd.DataFrame:
    """Pass 1 (filing for the year) and pass 2 (a later filing's comparative column) for every value."""
    fl = filings()
    rows = []
    for co, grp in fl.groupby("company", sort=False):
        grp = grp.set_index("fiscal_year").sort_index()
        years = sorted(set(grp.index) | set(COMPARATIVE_YEARS.get(co, ())) | {y for c, y in DROP_OWN if c == co})
        years = [y for y in years if y >= SCOPE_START.get(co, 0) and y in YEARS]
        for fy in years:
            later = [grp.loc[y] for y in grp.index if y > fy]
            if fy in grp.index and (co, fy) not in DROP_OWN:
                src, chk, basis = grp.loc[fy], (later[0] if later else None), "as_reported"
            else:  # comparative-only year
                src, chk, basis = later[0], (later[1] if len(later) > 1 else None), "as_reported_comparative"
            txt = text(src.cik, src.accn)
            if (co, fy) in NO_CHECK:
                chk = None
            ctxt = text(chk.cik, chk.accn) if chk is not None else None
            for m in METRICS:
                if (co, fy, m) in NOT_AVAILABLE:
                    p1 = p2 = None
                elif m == "total_debt" and co in NO_DEBT:
                    p1 = p2 = (0.0, "", NO_DEBT[co])
                else:
                    p1 = extract(txt, co, src.accn, fy, m, prior=basis != "as_reported")
                    p2 = extract(ctxt, co, chk.accn, fy, m, prior=True) if ctxt is not None else None
                rows.append(dict(company=co, group=src.group, fiscal_year=fy, metric=m, basis=basis,
                                 value_musd=None if p1 is None else round(p1[0], 1), quote=None if p1 is None else p1[1],
                                 rule_note=(p1[2] if p1 else NOT_AVAILABLE.get((co, fy, m), "")),
                                 basis_note=DROP_OWN.get((co, fy), ""),
                                 form=src.form, accession=src.accn, filing_date=src.filed,
                                 source_url=index_url(src.cik, src.accn),
                                 check_value_musd=None if p2 is None else round(p2[0], 1),
                                 check_quote=None if p2 is None else p2[1],
                                 check_accession=None if chk is None else chk.accn,
                                 check_url=None if chk is None else index_url(chk.cik, chk.accn)))
    return pd.DataFrame(rows)


def restated() -> pd.DataFrame:
    """Restated prior years from the post-fraud 10-Ks (WorldCom FY2002 filed 2004, Qwest FY2002 filed 2003)."""
    fl = filings()
    rows = []
    for co, accn in RESTATED_FILINGS.items():
        src = fl[(fl.company == co) & (fl.accn == accn)].iloc[0]
        txt = text(src.cik, accn)
        for fy in (src.fiscal_year - 1, src.fiscal_year - 2):
            for m in METRICS:
                got = extract(txt, co, accn, fy, m, prior=True)
                if got is None:
                    continue
                rows.append(dict(company=co, group=src.group, fiscal_year=fy, metric=m, basis="restated",
                                 value_musd=round(got[0], 1), quote=got[1], rule_note=got[2],
                                 basis_note=f"restated in the FY{src.fiscal_year} 10-K (filed {src.filed})"
                                 + ("; Dex directories shown as discontinued operations" if co == "Qwest" else ""),
                                 form=src.form, accession=accn, filing_date=src.filed,
                                 source_url=index_url(src.cik, accn)))
    return pd.DataFrame(rows)


# Why the later filing's comparative column differs from the value first reported.
# Keyed (company, fiscal_year) or (company, fiscal_year, metric); the most specific key wins.
_DISC = "discontinued operations re-presented in the later 10-K"
_POOL = "pooling-of-interests merger: the later 10-K restates prior years to include the merged company"
REASONS: dict[tuple, str] = {
    ("AT&T", 1995): f"{_DISC}: Lucent and NCR (spun off 1996)",
    ("AT&T", 1997): f"{_POOL} (Teleport Communications Group, 1998)",
    ("AT&T", 2000): f"{_DISC}: AT&T Wireless (split off July 2001)",
    ("AT&T", 2001): f"{_DISC}: AT&T Broadband (spun off November 2002)",
    ("Cisco", 1998): f"{_POOL} (Cisco's fiscal 1999 acquisitions)",
    ("Cisco", 1999): f"{_POOL} (Cisco's fiscal 2000 acquisitions)",
    ("Global Crossing", 2000): "re-presented in the FY2002 10-K, filed after Chapter 11 and the SEC investigation "
                               "(no FY2001 10-K was filed): discontinued operations and reclassifications",
    ("Lucent", 1998): f"{_POOL} (Ascend Communications, 1999)",
    ("Lucent", 1999): f"{_DISC}: Avaya (spun off September 2000)",
    ("Lucent", 2000): f"{_DISC}: Agere Systems (spun off 2002) and other businesses",
    ("Lucent", 2001): f"{_DISC}: Agere Systems (spun off 2002)",
    ("Nortel", 1999): f"{_DISC}: access-solutions businesses exited in 2001",
    ("Nortel", 2000): f"{_DISC}: access-solutions businesses exited in 2001",
    ("Qwest", 1999): "Qwest/US WEST merger (June 2000) accounted as a reverse acquisition: the FY2000 10-K's 1999 "
                     "column is US WEST, the accounting acquirer",
    ("Qwest", 2001): "restated in the FY2002 10-K (filed October 2003) after Qwest's accounting review "
                     "(capacity swaps and other revenue recognition); the Dex directory business is also shown as "
                     "discontinued operations there",
    ("AT&T", 1996, "cash"): "the FY1997 10-K prints a dash for December 1996 cash (re-presented balance sheet)",
    ("Teligent", 1999): "reclassified in the FY2000 10-K: about $80M moved from operating cash flow to purchases of "
                        "property and equipment (operating outflow lower, capex higher by the same amount)",
    ("Williams Communications", 1998): f"{_DISC}: Williams Communications Solutions (sold 2001)",
    ("Williams Communications", 1999): f"{_DISC}: Williams Communications Solutions (sold 2001)",
    ("WorldCom", 1997): f"{_POOL} (Brooks Fiber Properties, 1998)",
    ("WorldCom", 1998): f"{_POOL} (SkyTel Communications, 1999)",
    ("WorldCom", 2001): "restated in the FY2002 10-K (filed March 2004) after the accounting fraud: line costs "
                        "improperly capitalized and other adjustments",
}


def _tolerance(v: float) -> float:
    return max(1.5, abs(v) * 0.002)


_IMPAIRMENT = ("the later 10-K shows the non-cash charge on a different line (separately, or combined with "
               "restructuring or special charges) from the first filing")
_RESTATED = {("WorldCom", 2001), ("Qwest", 2001)}


def _reason(r) -> str:
    if (r.company, r.fiscal_year, r.metric) in REASONS:
        return REASONS[(r.company, r.fiscal_year, r.metric)]
    if r.metric == "impairments" and (r.company, r.fiscal_year) not in _RESTATED:
        return _IMPAIRMENT
    return REASONS.get((r.company, r.fiscal_year), _generic(r))


def _generic(r) -> str:
    share = abs(r.difference_musd) / max(abs(r.value_musd), 1e-9)
    if share < 0.03:
        return "minor reclassification in the later 10-K (under 3% of the value)"
    return "re-presented in the later 10-K; the filing gives no single cause (reclassification)"


def discrepancies(df: pd.DataFrame) -> pd.DataFrame:
    d = df[df.value_musd.notna() & df.check_value_musd.notna()].copy()
    d = d[(d.check_value_musd - d.value_musd).abs() > d.value_musd.map(_tolerance)]
    d["difference_musd"] = (d.check_value_musd - d.value_musd).round(1)
    d["direction"] = d.difference_musd.map(lambda x: "later filing higher" if x > 0 else "later filing lower")
    d["reason"] = [_reason(r) for r in d.itertuples()]
    cols = ["company", "fiscal_year", "metric", "value_musd", "check_value_musd", "difference_musd", "direction",
            "reason", "quote", "check_quote", "accession", "check_accession", "source_url", "check_url"]
    return d[cols].reset_index(drop=True)


def long_table(df: pd.DataFrame, rs: pd.DataFrame) -> pd.DataFrame:
    out = pd.concat([df, rs], ignore_index=True)
    out["source_note"] = [
        f"{r.form} for fiscal {r.fiscal_year} filed {r.filing_date}, accession {r.accession}; consolidated "
        + {"revenue": "income statement", "operating_income": "income statement", "d_and_a": "cash-flow statement "
           "(or income statement)", "operating_cash_flow": "cash-flow statement", "capex": "cash-flow statement",
           "total_debt": "balance sheet", "cash": "balance sheet", "impairments": "cash-flow statement"}[r.metric]
        + ("; current-year column" if r.basis == "as_reported" else "; prior-year column")
        + "; line(s) quoted in `quote`" for r in out.itertuples()]
    out["checked"] = [("restated basis: not re-checked" if r.basis == "restated" else
                       "no later filing to check against" if pd.isna(r.check_accession) else
                       "matches later filing" if pd.notna(r.value_musd) and pd.notna(r.check_value_musd)
                       and abs(r.check_value_musd - r.value_musd) <= _tolerance(r.value_musd) else
                       "differs: see telecom_discrepancies.csv" if pd.notna(r.value_musd) and pd.notna(r.check_value_musd)
                       else "not checked (value missing in one filing)") for r in out.itertuples()]
    order = {m: i for i, m in enumerate(METRICS)}
    out = out.sort_values(["company", "fiscal_year", "basis", "metric"], key=lambda s: s.map(order) if s.name == "metric"
                          else s).reset_index(drop=True)
    return out[["company", "group", "fiscal_year", "metric", "basis", "value_musd", "quote", "rule_note", "basis_note",
                "form", "accession", "filing_date", "source_url", "source_note", "checked", "check_value_musd",
                "check_quote", "check_accession", "check_url"]]


def wide_table(long: pd.DataFrame) -> pd.DataFrame:
    """One row per company, fiscal year and basis (as_reported, restated) with derived ratios."""
    t = long.assign(basis=long.basis.replace({"as_reported_comparative": "as_reported"}))
    w = t.pivot_table(index=["company", "group", "fiscal_year", "basis"], columns="metric", values="value_musd",
                      aggfunc="first").reset_index()
    w.columns.name = None
    for m in METRICS:
        if m not in w:
            w[m] = float("nan")
    w["ebitda"] = w.operating_income + w.d_and_a
    w["ebitda_before_impairments"] = w.ebitda + w.impairments.fillna(0)
    w["net_debt"] = w.total_debt - w.cash
    w["free_cash_flow"] = w.operating_cash_flow - w.capex
    w["capex_to_revenue"] = (w.capex / w.revenue).where(w.revenue > 0)
    w["capex_to_ocf"] = (w.capex / w.operating_cash_flow).where(w.operating_cash_flow > 0)
    w["net_debt_to_ebitda"] = (w.net_debt / w.ebitda).where(w.ebitda > 0)
    w["net_debt_to_ebitda_before_impairments"] = (w.net_debt / w.ebitda_before_impairments).where(
        w.ebitda_before_impairments > 0)
    w["group"] = pd.Categorical(w.group, GROUP_ORDER, ordered=True)
    w = w.sort_values(["group", "company", "fiscal_year", "basis"]).reset_index(drop=True)
    w["group"] = w.group.astype(str)
    num = [c for c in w.columns if c not in ("company", "group", "fiscal_year", "basis")]
    w[num] = w[num].round(4)
    return w[["company", "group", "fiscal_year", "basis", *METRICS, "ebitda", "ebitda_before_impairments", "net_debt",
              "free_cash_flow", "capex_to_revenue", "capex_to_ocf", "net_debt_to_ebitda",
              "net_debt_to_ebitda_before_impairments"]]


def build() -> None:
    from acb.config import PROCESSED, REFERENCE
    df = passes()
    long = long_table(df, restated())
    REFERENCE.mkdir(parents=True, exist_ok=True)
    long.to_csv(REFERENCE / "telecom_financials.csv", index=False)
    disc = discrepancies(df)
    disc.to_csv(REFERENCE / "telecom_discrepancies.csv", index=False)
    wide = wide_table(long)
    PROCESSED.mkdir(parents=True, exist_ok=True)
    wide.to_csv(PROCESSED / "telecom_annual.csv", index=False)
    wide.to_parquet(PROCESSED / "telecom_annual.parquet", index=False)
    n = long[long.basis != "restated"]
    print(f"{n.value_musd.notna().sum()}/{len(n)} as-reported values, {len(long) - len(n)} restated; "
          f"{(n.checked == 'matches later filing').sum()} match the later filing, {len(disc)} differ "
          f"({disc.reason.str.startswith('re-presented in the later 10-K; the filing').sum()} without a named cause)")


if __name__ == "__main__":
    build()
