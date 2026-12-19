"""Debt, net debt and how capex is funded -> data/processed/funding_annual.csv, data/reference/noncash_ppe.csv.

funding_annual: one row per company x calendar year (2015 on), built from the quarterly panel and bond_issues.csv:
  ocf, capex, fin_lease_principal, fin_lease_rou_added, capex_incl_leases (= capex + finance-lease assets taken on,
  the headline from P23), fcf_after_capex (= ocf - capex_incl_leases),
  capex_to_ocf, bonds_issued (bond_issues.csv, by issue date), total_debt / cash_and_securities / net_debt at the
  last quarter-end in the year, n_quarters (flows cover 4 quarters except the current year).
Meta had no debt before its first bond in August 2022: its debt is set to zero before that.

noncash_ppe: property and equipment added in the year but not paid in cash in it, as each company tags it
(us-gaap CapitalExpendituresIncurredButNotYetPaid, fiscal years). For most filers this is the year-end balance of
unpaid capex (a payables timing item); CoreWeave labels it "liabilities related to property and equipment additions,
including OEM financed additions": unpaid equipment, part of it financed by its vendors (the split is not disclosed).
"""
from __future__ import annotations

import pandas as pd

from acb.companies import COMPANIES
from acb.config import INTERIM, PROCESSED, REFERENCE, TTM_END

FLOWS = ("ocf", "capex", "fin_lease_principal", "fin_lease_rou_added")
BALANCES = ("lt_debt", "cash", "marketable_securities")
META_FIRST_DEBT = "2022-08-01"
NONCASH_TAG = "CapitalExpendituresIncurredButNotYetPaid"
CRWV_LABEL = "liabilities related to property and equipment additions, including OEM financed additions"


def funding_annual(since: int = 2015) -> pd.DataFrame:
    q = pd.read_parquet(PROCESSED / "panel_quarterly.parquet")
    q = q[q.cal_period <= TTM_END]  # quarters after the analysis window wait for the next refresh
    q = q[q["cal_year"] >= since]
    flows = (q[q["concept"].isin(FLOWS)]
             .pivot_table(index=["ticker", "cal_year", "cal_quarter"], columns="concept", values="value_musd")
             .reset_index())
    flows = flows.reindex(columns=[*flows.columns.drop(["fin_lease_principal", "fin_lease_rou_added"], errors="ignore"),
                                   "fin_lease_principal", "fin_lease_rou_added"])
    flows[["fin_lease_principal", "fin_lease_rou_added"]] = flows[["fin_lease_principal", "fin_lease_rou_added"]].fillna(0)
    flows = flows.dropna(subset=["ocf", "capex"])
    f = flows.groupby(["ticker", "cal_year"]).agg(
        ocf=("ocf", "sum"), capex=("capex", "sum"), fin_lease_principal=("fin_lease_principal", "sum"),
        fin_lease_rou_added=("fin_lease_rou_added", "sum"),
        n_quarters=("cal_quarter", "nunique")).reset_index()

    bal = q[q["concept"].isin(BALANCES)].sort_values("end")
    bal = (bal.groupby(["ticker", "cal_year", "concept"]).tail(1)
           .pivot_table(index=["ticker", "cal_year"], columns="concept", values="value_musd").reset_index())
    meta_pre = (bal["ticker"] == "META") & (bal["cal_year"] < int(META_FIRST_DEBT[:4]))
    bal.loc[meta_pre, "lt_debt"] = 0.0

    bonds = pd.read_csv(REFERENCE / "bond_issues.csv")
    b = bonds.groupby(["ticker", "year"])["principal_musd"].sum().rename("bonds_issued").reset_index()
    b = b.rename(columns={"year": "cal_year"})

    d = f.merge(bal, on=["ticker", "cal_year"], how="outer").merge(b, on=["ticker", "cal_year"], how="left")
    d["bonds_issued"] = d["bonds_issued"].fillna(0.0)
    d["capex_incl_leases"] = d["capex"] + d["fin_lease_rou_added"]
    d["fcf_after_capex"] = d["ocf"] - d["capex_incl_leases"]
    d["capex_to_ocf"] = (d["capex_incl_leases"] / d["ocf"]).where(d["ocf"] > 0).round(3)
    d["cash_and_securities"] = d["cash"].fillna(0) + d["marketable_securities"].fillna(0)
    d.loc[d["cash"].isna(), "cash_and_securities"] = float("nan")
    d = d.rename(columns={"lt_debt": "total_debt"})
    d["net_debt"] = d["total_debt"] - d["cash_and_securities"]
    d["company"] = d["ticker"].map(lambda t: COMPANIES[t][0])
    d["group"] = d["ticker"].map(lambda t: COMPANIES[t][1])
    cols = ["ticker", "company", "group", "cal_year", "n_quarters", "ocf", "capex", "fin_lease_principal",
            "fin_lease_rou_added", "capex_incl_leases", "fcf_after_capex", "capex_to_ocf", "bonds_issued", "total_debt",
            "cash_and_securities", "net_debt"]
    d = d[cols].sort_values(["ticker", "cal_year"]).reset_index(drop=True)
    num = d.select_dtypes("number").columns.drop(["cal_year", "n_quarters", "capex_to_ocf"])
    d[num] = d[num].round(1)
    return d


def noncash_ppe() -> pd.DataFrame:
    f = pd.read_parquet(INTERIM / "facts_long.parquet",
                        columns=["ticker", "cik", "tag", "dims", "unit", "start", "end", "val", "form", "accn"])
    f = f[(f["tag"] == NONCASH_TAG) & (f["dims"] == "") & (f["unit"] == "USD") & f["start"].notna()]
    f = f[(f["end"] - f["start"]).dt.days.between(350, 380)].drop_duplicates(["ticker", "end"], keep="last")
    a = pd.read_parquet(PROCESSED / "panel_annual.parquet")
    capex = a[a["concept"] == "capex"][["ticker", "end", "value_musd"]].rename(columns={"value_musd": "capex_cash"})
    f = f.merge(capex, on=["ticker", "end"], how="left")
    out = pd.DataFrame({
        "ticker": f["ticker"], "fiscal_year_end": f["end"].dt.strftime("%Y-%m-%d"),
        "noncash_ppe_additions": (f["val"] / 1e6).round(1), "capex_cash": f["capex_cash"].round(1),
    })
    out["noncash_to_cash_capex"] = (out["noncash_ppe_additions"] / out["capex_cash"]).round(3)
    out["meaning"] = out["ticker"].map(lambda t: CRWV_LABEL if t == "CRWV" else
                                       "capex incurred but not yet paid (company tag CapitalExpendituresIncurredButNotYetPaid)")
    out["source_note"] = ("XBRL us-gaap:" + NONCASH_TAG + ", supplemental cash-flow disclosure, fiscal year; accession "
                          + f["accn"].values)
    out["source_url"] = [f"https://www.sec.gov/Archives/edgar/data/{int(c)}/{a.replace('-', '')}/{a}-index.htm"
                         for c, a in zip(f["cik"], f["accn"], strict=True)]
    out = out[out["capex_cash"].notna()]  # drops Amazon's trailing-12-month (non-fiscal-year) disclosures
    return out[out["fiscal_year_end"] >= "2015"].sort_values(["ticker", "fiscal_year_end"]).reset_index(drop=True)


def build() -> tuple[pd.DataFrame, pd.DataFrame]:
    d = funding_annual()
    n = noncash_ppe()
    d.to_csv(PROCESSED / "funding_annual.csv", index=False)
    d.to_parquet(PROCESSED / "funding_annual.parquet", index=False)
    n.to_csv(REFERENCE / "noncash_ppe.csv", index=False)
    return d, n


if __name__ == "__main__":
    d, n = build()
    pd.set_option("display.width", 220)
    print(d[d["cal_year"] >= 2023].round(0).to_string(index=False))
    print(n[n["fiscal_year_end"] >= "2024"].to_string(index=False))
