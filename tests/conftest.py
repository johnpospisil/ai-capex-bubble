"""Shared test setup.

Tests marked `sources` re-read the SEC filings or the unpublished interim tables (data/raw, data/interim). Those are
not in the repository, so in a fresh clone (or CI) the tests are skipped with a reason; after `make ingest build`
they run.
"""

import pytest

from acb.config import INTERIM, RAW

SOURCES_PRESENT = (INTERIM / "facts_long.parquet").exists() and any(p.name != ".gitkeep" for p in RAW.iterdir())


def pytest_configure(config):
    config.addinivalue_line("markers", "sources: needs SEC downloads in data/raw and data/interim (make ingest build)")


def pytest_collection_modifyitems(config, items):
    if SOURCES_PRESENT:
        return
    skip = pytest.mark.skip(reason="needs SEC sources: run `make ingest build` (data/raw, data/interim not published)")
    for item in items:
        if "sources" in item.keywords:
            item.add_marker(skip)
