"""Map raw XBRL tags to canonical concepts and build the quarterly and annual panels.

Rules
- Each concept has an ordered tag list (default + per-company overrides). For every period
  the highest-priority tag that has a value wins. Quarters are derived within one tag only,
  so definitions never mix inside a single number.
- Duration concepts: a 3-month fact is used directly; otherwise the quarter is the
  difference of consecutive year-to-date facts sharing a start date (Q4 = FY - 9M).
- Instant concepts (balances): value at each quarter-end the company reports.
- Calendar alignment: a period is assigned to the calendar quarter containing its midpoint
  (end - 45 days), so NVDA's quarter ending late January counts as calendar Q4.
- Nebius quarters come from the hand-extracted, cited data/reference/nebius_quarterly.csv.

Outputs (data/processed/): panel_quarterly.{parquet,csv}, panel_annual.{parquet,csv}
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass

import pandas as pd

from acb.companies import COMPANIES
from acb.config import INTERIM, PROCESSED, REFERENCE


@dataclass(frozen=True)
class Concept:
    name: str
    label: str
    kind: str  # "duration" | "instant"
    tags: tuple[str, ...]  # "taxonomy:Tag", priority order
    overrides: dict | None = None  # ticker -> tags tuple
    sign: int = 1  # multiply raw value (e.g. capex reported as positive payments)

    def tags_for(self, ticker: str) -> tuple[str, ...]:
        return (self.overrides or {}).get(ticker, self.tags)


G = "us-gaap:"
# Tag grammar (each entry of a priority tuple is one "series"):
#   "A|B"      one series under renamed tags (same line item); earlier name wins on overlap
#   "A+B"      sum of components, only for periods every component reports
#   "expr@10-K" alternative restricted to facts last reported on that form
CAPEX_STD = G + "PaymentsToAcquirePropertyPlantAndEquipment|" + G + "PaymentsToAcquireProductiveAssets"
CONCEPTS = [
    Concept("capex", "Capital expenditure (purchases of PP&E)", "duration", (CAPEX_STD,),
            {
                # AMZN: gross purchases. 2017 presentation change; H1-2017 gross sits under
                # PaymentsForProceedsFromProductiveAssets. Pre-2017 quarters may be net of incentives.
                "AMZN": (G + "PaymentsToAcquireProductiveAssets|" + G + "PaymentsForProceedsFromProductiveAssets|"
                         + G + "PaymentsToAcquirePropertyPlantAndEquipment",),
                "NVDA": (G + "PaymentsToAcquireProductiveAssets|nvda:PurchasesOfPropertyAndEquipmentAndIntangibleAssets|"
                         + G + "PaymentsToAcquirePropertyPlantAndEquipment",),
                "EQIX": (G + "PaymentsToAcquireOtherPropertyPlantAndEquipment|" + G + "PaymentsToAcquireProductiveAssets|"
                         + G + "PaymentsToAcquirePropertyPlantAndEquipment",),
                # DLR: improvements/development of data centres; excludes acquisitions of operating properties
                "DLR": (G + "PaymentsToDevelopRealEstateAssets",),
                "NBIS": ("manual:capex|" + G + "PaymentsToAcquirePropertyPlantAndEquipment@20-F",),
            }),
    Concept("fin_lease_principal", "Finance lease principal payments", "duration",
            (G + "FinanceLeasePrincipalPayments",)),
    # P23 review: leased assets taken on in the period (supplemental cash-flow disclosure), stock pay and
    # deferred-tax add-backs (OCF quality).
    # Before ASC 842 (2019) the same item was "capital lease obligations incurred" (Amazon: $9.6B in 2017).
    Concept("fin_lease_rou_added", "Assets taken on under new finance (capital) leases", "duration",
            (G + "RightOfUseAssetObtainedInExchangeForFinanceLeaseLiability|" + G + "CapitalLeaseObligationsIncurred",)),
    Concept("op_lease_rou_added", "Right-of-use assets obtained for new operating lease liabilities", "duration",
            (G + "RightOfUseAssetObtainedInExchangeForOperatingLeaseLiability",)),
    Concept("sbc", "Stock-based compensation (cash-flow add-back)", "duration",
            (G + "ShareBasedCompensation", G + "AllocatedShareBasedCompensationExpense")),
    Concept("deferred_tax", "Deferred income taxes (cash-flow add-back)", "duration",
            (G + "DeferredIncomeTaxExpenseBenefit|" + G + "DeferredIncomeTaxesAndTaxCredits",)),
    # P23 follow-up: interest coverage. Expensed interest only (capitalised interest on construction is excluded).
    Concept("interest_expense", "Interest expense (expensed, excl. capitalised interest)", "duration",
            (G + "InterestExpenseNonoperating|" + G + "InterestExpense|" + G + "InterestExpenseDebt",)),
    Concept("da", "Depreciation & amortization (cash-flow statement)", "duration",
            (G + "DepreciationDepletionAndAmortization|" + G + "DepreciationAmortizationAndAccretionNet|"
             + G + "DepreciationAndAmortization",),
            {
                "MSFT": ("msft:DepreciationAmortizationAndOther|" + G + "DepreciationDepletionAndAmortization",),
                # Alphabet: depreciation of P&E (custom tags pre-2023); excludes small intangible amortization
                "GOOGL": (G + "Depreciation|googl:DepreciationAndImpairmentOnDispositionOfPropertyAndEquipment|"
                          "googl:DepreciationandImpairmentonDispositionofPropertyandEquipment",),
                # Oracle and Broadcom report depreciation and intangible amortization on separate lines
                "ORCL": (G + "Depreciation+" + G + "AmortizationOfIntangibleAssets", G + "Depreciation"),
                "AVGO": (G + "Depreciation+avgo:Amortizationofacquisitionrelatedintangibleassetscostofproductssold"
                         "+avgo:Amortizationofacquisitionrelatedintangibleassetsoperatingexpenses",
                         G + "DepreciationDepletionAndAmortization"),
                # AMD: 10-Qs tag total D&A in one line; 10-Ks split it into D&A + acquisition amortization
                "AMD": (G + "DepreciationDepletionAndAmortization@10-Q|" + G + "OtherDepreciationAndAmortization@10-Q|"
                        + G + "OtherDepreciationAndAmortization+" + G + "AdjustmentForAmortization@10-K|"
                        + G + "OtherDepreciationAndAmortization@10-K",
                        G + "DepreciationDepletionAndAmortization|" + G + "DepreciationAndAmortization"),
                "CRWV": (G + "DepreciationDepletionAndAmortization", G + "Depreciation"),
                "NBIS": ("manual:da|" + G + "DepreciationAndAmortization@20-F",),
            }),
    Concept("depreciation", "Depreciation of PP&E", "duration", (G + "Depreciation",)),
    # Impairments of operating assets (goodwill, intangibles, property, leases), for EBITDA before impairments.
    # Tags overlap (a total and its parts), so one tag per period in priority order; investment impairments
    # (below operating income) are not included.
    Concept("impairment", "Impairment of goodwill, intangibles, property and leases", "duration",
            tuple(G + t for t in ("AssetImpairmentCharges", "GoodwillAndIntangibleAssetImpairment",
                                  "ImpairmentOfLongLivedAssetsHeldForUse", "TangibleAssetImpairmentCharges",
                                  "GoodwillImpairmentLoss", "ImpairmentOfIntangibleAssetsFinitelived",
                                  "OperatingLeaseImpairmentLoss", "ImpairmentOfRealEstate"))),
    Concept("ocf", "Operating cash flow", "duration",
            (G + "NetCashProvidedByUsedInOperatingActivities|"
             + G + "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",),
            {"NBIS": ("manual:ocf|" + G + "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations@20-F",)}),
    Concept("revenue", "Revenue", "duration",
            (G + "Revenues|" + G + "RevenueFromContractWithCustomerExcludingAssessedTax|"
             + G + "RevenueFromContractWithCustomerIncludingAssessedTax|" + G + "SalesRevenueNet",),
            {"NBIS": ("manual:revenue|" + G + "Revenues@20-F|" + G + "RevenueFromContractWithCustomerExcludingAssessedTax@20-F",)}),
    Concept("operating_income", "Operating income", "duration", (G + "OperatingIncomeLoss",),
            {"NBIS": ("manual:operating_income|" + G + "OperatingIncomeLoss@20-F",)}),
    Concept("net_income", "Net income", "duration", (G + "NetIncomeLoss|" + G + "ProfitLoss",)),
    Concept("debt_issued", "Proceeds from debt issuance", "duration",
            (G + "ProceedsFromIssuanceOfLongTermDebt", G + "ProceedsFromIssuanceOfSeniorLongTermDebt",
             G + "ProceedsFromIssuanceOfDebt", G + "ProceedsFromIssuanceOfUnsecuredDebt",
             G + "ProceedsFromIssuanceOfSecuredDebt", G + "ProceedsFromDebtNetOfIssuanceCosts",
             G + "ProceedsFromDebtMaturingInMoreThanThreeMonths")),
    Concept("ppe_net", "Net PP&E", "instant",
            (G + "PropertyPlantAndEquipmentNet",
             G + "PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetAfterAccumulatedDepreciationAndAmortization",
             G + "RealEstateInvestmentPropertyNet")),
    Concept("cash", "Cash & cash equivalents", "instant", (G + "CashAndCashEquivalentsAtCarryingValue",),
            {"NBIS": ("manual:cash", G + "CashAndCashEquivalentsAtCarryingValue")}),
    Concept("marketable_securities", "Marketable securities (current)", "instant",
            (G + "MarketableSecuritiesCurrent", G + "AvailableForSaleSecuritiesDebtSecuritiesCurrent",
             G + "ShortTermInvestments")),
    # Total debt at carrying value: long-term incl. current portion (+ commercial paper where a company carries it).
    # Per-company composites (P12) follow each balance sheet's own debt lines; Meta had no debt before Aug 2022
    # (zero-filled in build/debt.py).
    Concept("lt_debt", "Total debt (carrying value, incl. current portion)", "instant",
            (G + "LongTermDebt", G + "LongTermDebtNoncurrent+" + G + "LongTermDebtCurrent",
             G + "LongTermNotesAndLoans", G + "DebtInstrumentCarryingAmount", G + "LongTermDebtNoncurrent"),
            {"NBIS": ("manual:total_debt", G + "LongTermDebt", G + "LongTermDebtNoncurrent"),
             "AAPL": (G + "LongTermDebt+" + G + "CommercialPaper",
                      G + "LongTermDebtNoncurrent+" + G + "LongTermDebtCurrent+" + G + "CommercialPaper",
                      G + "LongTermDebt", G + "LongTermDebtNoncurrent+" + G + "LongTermDebtCurrent"),
             "EQIX": (G + "SeniorLongTermNotes+" + G + "SeniorNotesCurrent+" + G + "NotesAndLoansPayable",
                      G + "LongTermDebt"),
             "GOOGL": (G + "LongTermDebtNoncurrent+" + G + "LongTermDebtCurrent", G + "LongTermDebt",
                       G + "LongTermDebtNoncurrent"),
             "ORCL": (G + "NotesPayableCurrent+" + G + "LongTermNotesAndLoans",
                      G + "DebtCurrent+" + G + "LongTermNotesAndLoans", G + "LongTermNotesPayable",
                      G + "LongTermNotesAndLoans"),
             "DLR": tuple("+".join(G + t for t in parts) for parts in (
                 ("SeniorNotes", "SecuredDebt", "UnsecuredDebt", "LineOfCredit"),
                 ("SeniorNotes", "SecuredDebt", "UnsecuredDebt"), ("SeniorNotes", "SecuredDebt", "LineOfCredit"),
                 ("SeniorNotes", "SecuredDebt"))),
             "CRWV": ("+".join("crwv:" + t for t in ("RecourseDebtCurrent", "RecourseDebtNonCurrent",
                                                "NonRecourseDebtCurrent", "NonRecourseDebtNonCurrent")),
                      G + "LongTermDebtNoncurrent+" + G + "LongTermDebtCurrent", G + "LongTermDebt"),
             "SMCI": ("+".join(G + t for t in ("ConvertibleLongTermNotesPayable",
                                                "ShortTermDebtAndLongTermDebtCurrentMaturities",
                                                "LongTermDebtExcludingConvertibleNotesAndCurrentMaturities")),
                      G + "ConvertibleLongTermNotesPayable+" + G + "ShortTermDebtAndLongTermDebtCurrentMaturities",
                      G + "ShortTermDebtAndLongTermDebtCurrentMaturities+" + G + "LongTermDebtNoncurrent",
                      G + "ShortTermBorrowings+" + G + "LongTermDebtNoncurrent",
                      G + "ShortTermBorrowings+" + G + "LongTermDebt",
                      G + "ConvertibleLongTermNotesPayable")}),
    Concept("op_lease_liab", "Operating lease liabilities", "instant",
            (G + "OperatingLeaseLiability", G + "OperatingLeaseLiabilityNoncurrent")),
    Concept("fin_lease_liab", "Finance lease liabilities", "instant",
            (G + "FinanceLeaseLiability", G + "FinanceLeaseLiabilityNoncurrent")),
    Concept("rpo", "Remaining performance obligations", "instant", (G + "RevenueRemainingPerformanceObligation",)),
    Concept("purchase_commitments", "Unrecorded purchase commitments", "instant",
            (G + "UnrecordedUnconditionalPurchaseObligationBalanceSheetAmount", G + "PurchaseObligation")),
]
CONCEPT_BY_NAME = {c.name: c for c in CONCEPTS}
# Periods before these dates are dropped: the tags change meaning (DLR tagged notes inside UnsecuredDebt until 2020,
# so no composite adds up without double counting).
DATE_FLOOR = {("DLR", "lt_debt"): "2021-01-01"}

Q_MIN, Q_MAX = 80, 100
FY_MIN, FY_MAX = 350, 380


# ---------------------------------------------------------------- inputs
def load_facts() -> pd.DataFrame:
    """Non-dimensional USD facts from companyfacts + filing instances, plus manual Nebius rows."""
    f = pd.read_parquet(INTERIM / "facts_long.parquet")
    if "dims" in f:
        f = f[f["dims"].fillna("") == ""]
    f = f[f["unit"] == "USD"]
    f = f.assign(key=f["taxonomy"] + ":" + f["tag"])[["ticker", "key", "start", "end", "val", "val_first", "accn",
                                                      "form", "filed"]]
    # Filer tagging errors, each checked against the filing's printed table (cited in the file).
    x = pd.read_csv(REFERENCE / "xbrl_fact_exclusions.csv", parse_dates=["start", "end"])
    drop = pd.MultiIndex.from_frame(x[["ticker", "tag", "start", "end", "accn"]])
    keyed = pd.MultiIndex.from_frame(f[["ticker", "key", "start", "end", "accn"]])
    f = f[~keyed.isin(drop)]
    m = pd.read_csv(REFERENCE / "nebius_quarterly.csv", parse_dates=["start", "end"])
    m = pd.DataFrame({
        "ticker": m["ticker"], "key": "manual:" + m["concept"], "start": m["start"], "end": m["end"],
        "val": m["value_musd"] * 1e6, "val_first": m["value_musd"] * 1e6, "accn": m["accn"], "form": m["form"],
        "filed": pd.to_datetime(m["filed"]),
    })
    return pd.concat([f, m], ignore_index=True)


def _component_sum(facts: pd.DataFrame, ticker: str, expr: str) -> pd.DataFrame:
    parts = expr.split("+")
    frames = [facts[(facts["ticker"] == ticker) & (facts["key"] == k)] for k in parts]
    if any(f.empty for f in frames):
        return frames[0].iloc[0:0]
    merged = frames[0][["start", "end", "val", "val_first", "accn", "form", "filed"]]
    for f in frames[1:]:
        merged = merged.merge(f[["start", "end", "val", "val_first", "filed"]], on=["start", "end"], how="inner",
                              suffixes=("", "_b"))
        merged["filed"] = merged[["filed", "filed_b"]].min(axis=1)
        merged = merged.drop(columns="filed_b")
        merged["val"] = merged["val"] + merged.pop("val_b")
        merged["val_first"] = merged["val_first"] + merged.pop("val_first_b")
    return merged


def _series(facts: pd.DataFrame, ticker: str, key: str) -> pd.DataFrame:
    """Facts for one series spec (see tag grammar above CONCEPTS)."""
    out = []
    for rank, alt in enumerate(key.split("|")):
        expr, _, form = alt.partition("@")
        s = _component_sum(facts, ticker, expr)
        if form:
            s = s[s["form"].str.startswith(form)]
        out.append(s[["start", "end", "val", "val_first", "accn", "form", "filed"]].assign(rank=rank))
    s = pd.concat(out, ignore_index=True).sort_values("rank", kind="stable")
    s = s.drop_duplicates(["start", "end"], keep="first").drop(columns="rank")
    return s.sort_values(["start", "end"]).assign(ticker=ticker, key=key)


# ---------------------------------------------------------------- quarterisation
def quarters_from_durations(d: pd.DataFrame) -> pd.DataFrame:
    """Discrete quarters for ONE series of duration facts.

    Candidates for each quarter: the direct 3-month fact, YTD(k) - YTD(k-1), and for the first
    quarter of a year YTD(6M) - Q2. When candidates disagree, the one resting on the most recent
    filing wins, so recast years stay internally consistent. Returns start, end, val, derived, accn.
    """
    d = d.dropna(subset=["start"]).copy()
    d["days"] = (d["end"] - d["start"]).dt.days
    if "filed" not in d:
        d["filed"] = pd.Timestamp("1900-01-01")
    d["filed"] = d["filed"].fillna(pd.Timestamp("1900-01-01"))
    out: dict = {}

    def offer(start, end, val, derived, accn, filed):
        cur = out.get(end)
        if cur is None or filed > cur[5] or (filed == cur[5] and cur[3] and not derived):
            out[end] = (start, end, val, derived, accn, filed)

    direct = d[d["days"].between(Q_MIN, Q_MAX)]
    # Guard against filer tagging slips: a "3-month" fact equal to the 12-month value for the same
    # end date (e.g. Oracle FY2020 revenue) is a mis-dated annual figure; drop it.
    annual = d[d["days"].between(FY_MIN, FY_MAX)].set_index("end")["val"]
    annual = annual[~annual.index.duplicated()]
    mis = direct["end"].map(annual).sub(direct["val"]).abs() <= 0.001 * direct["val"].abs()
    direct = direct[~mis.fillna(False).astype(bool)]
    q_by_end = {}
    for r in direct.itertuples():
        offer(r.start, r.end, r.val, False, r.accn, r.filed)
        q_by_end[r.end] = r
    ytd = d[d["days"].between(Q_MIN, FY_MAX)].sort_values(["start", "end"])
    for _, chain in ytd.groupby("start"):
        chain = list(chain.drop_duplicates("end", keep="last").itertuples())
        for prev, r in itertools.pairwise(chain):
            if Q_MIN <= (r.end - prev.end).days <= Q_MAX and Q_MIN <= r.days - prev.days <= Q_MAX:
                offer(prev.end + pd.Timedelta(days=1), r.end, r.val - prev.val, True, r.accn, min(r.filed, prev.filed))
        # First quarter backed out of the 6-month YTD and a (newer) direct second quarter.
        if (len(chain) >= 2 and chain[0].days <= Q_MAX and 170 <= chain[1].days <= 190
                and chain[1].end in q_by_end):
            q2 = q_by_end[chain[1].end]
            offer(chain[0].start, chain[0].end, chain[1].val - q2.val, True, chain[1].accn,
                  min(chain[1].filed, q2.filed))
    return pd.DataFrame([v[:5] for v in out.values()], columns=["start", "end", "val", "derived", "accn"])


def annual_from_durations(d: pd.DataFrame, fye_month: int | None = None) -> pd.DataFrame:
    """Fiscal-year facts. 12-month periods not ending at the fiscal year-end (e.g. Amazon's
    trailing-twelve-month disclosures in 10-Qs) are excluded."""
    d = d.dropna(subset=["start"])
    days = (d["end"] - d["start"]).dt.days
    a = d[days.between(FY_MIN, FY_MAX)]
    if fye_month is not None:
        a = a[a["end"].dt.month.isin([fye_month, fye_month % 12 + 1])]
    a = a.drop_duplicates("end", keep="last")
    cols = [c for c in ("start", "end", "val", "val_first", "accn") if c in a]
    return a[cols].assign(derived=False)


def _pick(frames: list[tuple[int, str, pd.DataFrame]]) -> pd.DataFrame:
    """Combine per-tag series: for each period end, keep the highest-priority tag."""
    frames = [f.assign(priority=p, tag=t) for p, t, f in frames if len(f)]
    if not frames:
        return pd.DataFrame()
    allf = pd.concat(frames, ignore_index=True)
    allf["end_key"] = allf["end"].dt.to_period("M")  # tolerate a few days' drift between tags
    allf = allf.sort_values(["end_key", "priority"])
    return allf.drop_duplicates("end_key", keep="first").drop(columns=["end_key"])


def concept_series(facts: pd.DataFrame, ticker: str, c: Concept) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(quarterly, annual) for one company and concept."""
    qf, af = [], []
    tags = c.tags_for(ticker)
    for p, key in enumerate(tags):
        s = _series(facts, ticker, key)
        if s.empty:
            continue
        if c.kind == "duration":
            qf.append((p, key, quarters_from_durations(s)))
            af.append((p, key, annual_from_durations(s, COMPANIES[ticker][2])))
        else:
            inst = s[s["start"].isna()].drop_duplicates("end", keep="last").sort_values("end")
            # A balance dated the 1st right after a period-end (e.g. 2019-01-01) is a standard-adoption
            # opening balance, not a quarter-end; 52/53-week quarters can legitimately end on the 1st.
            gap = inst["end"].diff().dt.days
            inst = inst[~((inst["end"].dt.day == 1) & (gap <= 3))]
            inst = inst[["end", "val", "accn"]].assign(start=pd.NaT, derived=False)
            qf.append((p, key, inst))
    q = _pick(qf)
    if c.kind == "instant" and len(q):
        q = q.sort_values("end")
        q = q[~((q["end"].dt.day == 1) & (q["end"].diff().dt.days <= 3))]  # opening balances across tags
    return q, _pick(af)


# ---------------------------------------------------------------- calendar & assembly
def calendar_quarter(end: pd.Series) -> tuple[pd.Series, pd.Series]:
    mid = end - pd.Timedelta(days=45)
    return mid.dt.year, mid.dt.quarter


# Lease liability = undiscounted payments due - imputed interest (the maturity table in every lease note).
LEASE_IDENTITY = {
    "fin_lease_liab": (G + "FinanceLeaseLiabilityPaymentsDue", G + "FinanceLeaseLiabilityUndiscountedExcessAmount"),
    "op_lease_liab": (G + "LesseeOperatingLeaseLiabilityPaymentsDue",
                      G + "LesseeOperatingLeaseLiabilityUndiscountedExcessAmount"),
}
LEASE_SHORTFALL = 0.9


def fix_lease_totals(q: pd.DataFrame, facts: pd.DataFrame) -> pd.DataFrame:
    """Replace a lease-liability total that is far below the maturity-table identity.

    Microsoft's FY2026 10-K and Q1 FY2027 10-Q put only the current portion under the total
    tags (FinanceLeaseLiability $4.3B vs $66.6B in the filing's own lease note). Across the panel
    the identity matches the tagged total within 2% everywhere else, so a value below 90% of it is a
    tagging slip; the identity is used instead and the row's source_tag says so.
    """
    q = q.copy()
    for concept, (due, excess) in LEASE_IDENTITY.items():
        d = facts[facts["key"] == due].drop_duplicates(["ticker", "end"], keep="last").set_index(["ticker", "end"])
        x = facts[facts["key"] == excess].drop_duplicates(["ticker", "end"], keep="last").set_index(["ticker", "end"])
        ident = (d["val"] - x["val"]).dropna()
        accn = d["accn"]
        for i in q.index[q["concept"] == concept]:
            k = (q.at[i, "ticker"], q.at[i, "end"])
            if k in ident.index and q.at[i, "val"] < LEASE_SHORTFALL * ident[k]:
                q.at[i, "val"] = ident[k]
                if "val_first" in q:
                    q.at[i, "val_first"] = ident[k]
                q.at[i, "tag"] = f"{due}-{excess.split(':')[1]}"
                q.at[i, "accn"] = accn[k]
    return q


def build() -> tuple[pd.DataFrame, pd.DataFrame]:
    facts = load_facts()
    q_rows, a_rows = [], []
    for ticker, (name, group, _) in COMPANIES.items():
        for c in CONCEPTS:
            q, a = concept_series(facts, ticker, c)
            floor = DATE_FLOOR.get((ticker, c.name))
            if floor:
                q = q[q["end"] >= floor] if len(q) else q
                a = a[a["end"] >= floor] if len(a) else a
            meta = dict(ticker=ticker, company=name, group=group, concept=c.name, kind=c.kind)
            if len(q):
                q_rows.append(q.assign(**meta))
            if len(a):
                a_rows.append(a.assign(**meta))
    q = pd.concat(q_rows, ignore_index=True)
    a = pd.concat(a_rows, ignore_index=True)
    q = fix_lease_totals(q, facts)

    # Instants: keep only balances at the company's own quarter-ends (from its duration quarters).
    qends = q[q["kind"] == "duration"].groupby("ticker")["end"].apply(set).to_dict()
    near = lambda r, ends: any(abs((r["end"] - e).days) <= 7 for e in ends.get(r["ticker"], ()))
    q = q[(q["kind"] == "duration") | q.apply(lambda r: near(r, qends), axis=1)].reset_index(drop=True)
    is_inst = q["kind"] == "instant"
    # Annual instants = quarter-end balances at fiscal-year ends.
    fy_ends = a.groupby("ticker")["end"].apply(set).to_dict()
    inst_a = q[is_inst & q.apply(lambda r: near(r, fy_ends), axis=1)]
    a = pd.concat([a, inst_a], ignore_index=True)

    for df in (q, a):
        df["value_musd"] = (df["val"] / 1e6).round(3)
        if "val_first" in df:
            df["value_first_musd"] = (df["val_first"] / 1e6).round(3)
        df["cal_year"], df["cal_quarter"] = calendar_quarter(df["end"])
        df["source_tag"] = df.pop("tag")
    q["cal_period"] = q["cal_year"].astype(str) + "Q" + q["cal_quarter"].astype(str)
    # Rare tagging slips give one quarter two end dates a day apart; keep the later filing's.
    q = q.sort_values("end").drop_duplicates(["ticker", "concept", "cal_period"], keep="last")
    # Fiscal-year label = year in which the fiscal year ends (how every panel company names it,
    # e.g. NVDA FY2026 ends Jan 2026, MSFT FY2025 ends Jun 2025).
    a["fiscal_year"] = a["end"].dt.year
    cols_q = ["ticker", "company", "group", "concept", "kind", "start", "end", "cal_year", "cal_quarter",
              "cal_period", "value_musd", "derived", "source_tag", "accn"]
    cols_a = ["ticker", "company", "group", "concept", "kind", "fiscal_year", "start", "end", "cal_year",
              "value_musd", "value_first_musd", "source_tag", "accn"]
    q = fill_flows(q[cols_q], a)
    q = q[cols_q].sort_values(["ticker", "concept", "end"]).reset_index(drop=True)
    a = a[cols_a].sort_values(["ticker", "concept", "end"]).reset_index(drop=True)
    return q, a


# Flows some companies tag only annually or without a 6-month figure (P23): missing quarters are filled from the
# annual total so twelve-month sums are complete; filled rows have derived=True and source_tag "filled:...".
FILLED = ("fin_lease_rou_added", "op_lease_rou_added", "sbc", "deferred_tax")


def filled_quarters(q: pd.DataFrame, a: pd.DataFrame, concept: str) -> pd.DataFrame:
    """Quarterly values of a flow that some companies tag only annually or without a 6-month figure (P23).

    Within a fiscal year, quarters without a value share the annual total less the tagged quarters equally.
    Quarters after the last annual figure with no value take a quarter of the last fiscal year (flagged in the
    notes: Meta tags finance-lease additions only in its 10-K). Returns ticker, cal_year, cal_quarter, value."""
    grid = q[q.concept == "capex"][["ticker", "end", "cal_year", "cal_quarter"]]
    have = q[q.concept == concept][["ticker", "end", "value_musd"]]
    g = grid.merge(have, on=["ticker", "end"], how="left")
    ann = a[(a.concept == concept)][["ticker", "start", "end", "value_musd"]]
    for t, gg in g.groupby("ticker"):
        at = ann[ann.ticker == t].sort_values("end")
        if at.empty:
            continue
        for r in at.itertuples():
            idx = gg.index[(gg.end > r.start) & (gg.end <= r.end + pd.Timedelta(days=7))]
            if len(idx) != 4:
                continue
            miss = [i for i in idx if pd.isna(g.at[i, "value_musd"])]
            if miss:
                rest = r.value_musd - g.loc[idx, "value_musd"].sum()
                g.loc[miss, "value_musd"] = rest / len(miss)
        last = at.iloc[-1]
        after = gg.index[(gg.end > last.end + pd.Timedelta(days=7)) & g.loc[gg.index, "value_musd"].isna()]
        g.loc[after, "value_musd"] = last.value_musd / 4
    return g.dropna(subset=["value_musd"])[["ticker", "end", "cal_year", "cal_quarter", "value_musd"]]



def fill_flows(q: pd.DataFrame, a: pd.DataFrame) -> pd.DataFrame:
    meta = q.drop_duplicates(["ticker"])[["ticker", "company", "group"]]
    add = []
    for c in FILLED:
        f = filled_quarters(q, a, c)
        have = set(zip(q[q.concept == c].ticker, q[q.concept == c].end, strict=True))
        f = f[[(t, e) not in have for t, e in zip(f.ticker, f.end, strict=True)]]
        if len(f):
            add.append(f.merge(meta, on="ticker").assign(
                concept=c, kind="duration", start=pd.NaT, derived=True, source_tag=f"filled:{c} (annual residual)",
                accn=None, cal_period=lambda d: d.cal_year.astype(str) + "Q" + d.cal_quarter.astype(str)))
    return pd.concat([q, *add], ignore_index=True) if add else q


def write(q: pd.DataFrame, a: pd.DataFrame) -> None:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    for name, df in (("panel_quarterly", q), ("panel_annual", a)):
        df.to_parquet(PROCESSED / f"{name}.parquet", index=False)
        df.to_csv(PROCESSED / f"{name}.csv", index=False, float_format="%.3f")


def coverage(q: pd.DataFrame, since: str = "2015-01-01") -> pd.DataFrame:
    """Quarters present per ticker x concept since `since`."""
    s = q[q["end"] >= since]
    return s.pivot_table(index="concept", columns="ticker", values="value_musd", aggfunc="size").fillna(0).astype(int)


if __name__ == "__main__":
    q, a = build()
    write(q, a)
    print(f"quarterly rows {len(q):,}; annual rows {len(a):,}")
    print(coverage(q).to_string())
