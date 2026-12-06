import pandas as pd

from acb.ingest.sec_companyfacts import collapse, flatten

FACTS = {
    "facts": {
        "us-gaap": {
            "PaymentsToAcquirePropertyPlantAndEquipment": {
                "units": {
                    "USD": [
                        # FY2023 capex: first in 10-K 2024, re-reported (restated) in 10-K 2025
                        {"start": "2023-01-01", "end": "2023-12-31", "val": 100, "fy": 2023, "fp": "FY",
                         "form": "10-K", "filed": "2024-02-01", "accn": "a1", "frame": "CY2023"},
                        {"start": "2023-01-01", "end": "2023-12-31", "val": 110, "fy": 2024, "fp": "FY",
                         "form": "10-K", "filed": "2025-02-01", "accn": "a2"},
                        # Same-day amendment wins over the original
                        {"start": "2024-01-01", "end": "2024-03-31", "val": 30, "fy": 2024, "fp": "Q1",
                         "form": "10-Q", "filed": "2024-05-01", "accn": "b1"},
                        {"start": "2024-01-01", "end": "2024-03-31", "val": 31, "fy": 2024, "fp": "Q1",
                         "form": "10-Q/A", "filed": "2024-05-01", "accn": "b2"},
                    ]
                }
            },
            "LongTermDebt": {
                "units": {"USD": [{"end": "2023-12-31", "val": 500, "fy": 2023, "fp": "FY", "form": "10-K",
                                   "filed": "2024-02-01", "accn": "a1"}]}
            },
        },
        "dei": {"EntityCommonStockSharesOutstanding": {"units": {"shares": [
            {"end": "2024-01-15", "val": 7, "form": "10-K", "filed": "2024-02-01", "accn": "a1"}]}}},
    }
}


def test_flatten_counts_every_observation():
    raw = flatten("TEST", 1, FACTS)
    assert len(raw) == 6
    assert set(raw.taxonomy) == {"us-gaap", "dei"}


def test_collapse_keeps_latest_and_first_reported():
    out = collapse(flatten("TEST", 1, FACTS)).set_index(["tag", "end"])
    fy = out.loc[("PaymentsToAcquirePropertyPlantAndEquipment", pd.Timestamp("2023-12-31"))]
    assert fy.val == 110 and fy.val_first == 100 and fy.n_reports == 2 and fy.restated
    assert fy.duration_days == 364


def test_collapse_amendment_beats_original_same_day():
    out = collapse(flatten("TEST", 1, FACTS)).set_index(["tag", "end"])
    q1 = out.loc[("PaymentsToAcquirePropertyPlantAndEquipment", pd.Timestamp("2024-03-31"))]
    assert q1.val == 31 and q1.accn == "b2"


def test_instant_facts_survive_collapse():
    out = collapse(flatten("TEST", 1, FACTS))
    debt = out[out.tag == "LongTermDebt"].iloc[0]
    assert pd.isna(debt.start) and debt.val == 500 and not debt.restated
    assert out.duplicated(["ticker", "taxonomy", "tag", "unit", "start", "end"]).sum() == 0
