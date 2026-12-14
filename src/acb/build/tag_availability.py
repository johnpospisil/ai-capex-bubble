"""Day-one check: which XBRL tags exist for each company x concept, from when, at what frequency."""
from __future__ import annotations

import pandas as pd

from acb.companies import COMPANIES
from acb.config import PROCESSED
from acb.ingest import sec_client

# Candidate us-gaap tags per canonical concept, in rough priority order.
# P05 turns this into the real standardisation map.
CONCEPT_TAGS: dict[str, list[str]] = {
    "Capex": [
        "PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets",
        "PaymentsForProceedsFromProductiveAssets", "PaymentsToAcquireRealEstate",
        "PaymentsToDevelopRealEstateAssets", "PaymentsToAcquireOtherPropertyPlantAndEquipment",
    ],
    "D&A": [
        "DepreciationDepletionAndAmortization", "DepreciationAndAmortization",
        "DepreciationAmortizationAndAccretionNet", "Depreciation",
    ],
    "Operating cash flow": [
        "NetCashProvidedByUsedInOperatingActivities",
        "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations",
    ],
    "Revenue": [
        "Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
        "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet",
    ],
    "Operating income": ["OperatingIncomeLoss"],
    "Net PP&E": [
        "PropertyPlantAndEquipmentNet",
        "PropertyPlantAndEquipmentAndFinanceLeaseRightOfUseAssetAfterAccumulatedDepreciationAndAmortization",
        "RealEstateInvestmentPropertyNet",
    ],
    "Operating lease liability": ["OperatingLeaseLiability", "OperatingLeaseLiabilityNoncurrent"],
    "Finance lease liability": ["FinanceLeaseLiability", "FinanceLeaseLiabilityNoncurrent"],
    "Finance lease principal paid": ["FinanceLeasePrincipalPayments"],
    "Long-term debt": ["LongTermDebt", "LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations",
                       "LongTermNotesAndLoans"],
    "Debt issued": [
        "ProceedsFromIssuanceOfLongTermDebt", "ProceedsFromIssuanceOfDebt",
        "ProceedsFromIssuanceOfSeniorLongTermDebt", "ProceedsFromIssuanceOfUnsecuredDebt",
        "ProceedsFromIssuanceOfSecuredDebt", "ProceedsFromDebtMaturingInMoreThanThreeMonths",
        "ProceedsFromDebtNetOfIssuanceCosts",
    ],
    "Cash & equivalents": ["CashAndCashEquivalentsAtCarryingValue"],
    "RPO (backlog)": ["RevenueRemainingPerformanceObligation"],
    "Purchase commitments": [
        "UnrecordedUnconditionalPurchaseObligationBalanceSheetAmount", "PurchaseObligation",
    ],
    # Checked for completeness; expected to need filing text (P08-P10).
    "Leases not yet commenced": [],
    "Server useful life": ["PropertyPlantAndEquipmentUsefulLifeMaximum", "PropertyPlantAndEquipmentUsefulLife"],
    "Segment revenue": [],  # dimensional; companyfacts carries no segment axis
}

QUARTERLY_FORMS = {"10-Q", "10-Q/A", "6-K"}


def availability() -> pd.DataFrame:
    tickers = sec_client.company_tickers()
    rows = []
    for ticker, (name, group, _) in COMPANIES.items():
        facts = sec_client.companyfacts(tickers[ticker])["facts"].get("us-gaap", {})
        for concept, candidates in CONCEPT_TAGS.items():
            present = [t for t in candidates if t in facts]
            obs = [
                (t, unit, f)
                for t in present
                for unit, vals in facts[t]["units"].items()
                for f in vals
            ]
            if obs:
                ends = pd.to_datetime([f["end"] for _, _, f in obs])
                forms = {f["form"] for _, _, f in obs}
                quarterly = bool(forms & QUARTERLY_FORMS)
                status = "Quarterly" if quarterly else "Annual only"
                first, last = ends.min(), ends.max()
            else:
                status, first, last, forms = "Not in XBRL", pd.NaT, pd.NaT, set()
            rows.append(
                dict(
                    ticker=ticker, company=name, group=group, concept=concept, status=status,
                    tags="|".join(present), n_facts=len(obs), first_end=first, last_end=last,
                    forms="|".join(sorted(forms)),
                )
            )
    return pd.DataFrame(rows)


def main() -> pd.DataFrame:
    df = availability()
    PROCESSED.mkdir(parents=True, exist_ok=True)
    df.to_csv(PROCESSED / "tag_availability.csv", index=False)
    return df


if __name__ == "__main__":
    out = main()
    print(out.pivot(index="concept", columns="ticker", values="status").to_string())
