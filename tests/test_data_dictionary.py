"""Every published file and column is described, and the generated docs are current."""
import pandas as pd

from acb.build import data_dictionary as dd
from acb.config import ROOT


def test_every_published_file_and_column_described():
    assert dd.missing() == []


def test_every_csv_has_a_parquet_twin():
    assert [p.name for p in dd.published() if not p.with_suffix(".parquet").exists()] == []


def test_generated_docs_are_current():
    assert (ROOT / "DATA.md").read_text() == dd.data_md()
    assert (ROOT / "report" / "data.qmd").read_text() == dd.data_qmd()
    d = pd.read_csv(ROOT / "data" / "dictionary.csv")
    assert len(d) == len(dd.dictionary())


def test_reference_values_cited():
    for p in dd.published():
        if p.parent.name != "reference" or p.name == "commitments_latest.csv":
            continue
        cols = set(pd.read_csv(p, nrows=0).columns)
        assert "source_url" in cols, p.name
        assert cols & {"source_note", "accession", "accn"}, p.name
