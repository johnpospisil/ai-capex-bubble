.PHONY: help setup ingest build models qa figures report preview verify test lint all clean

help:  ## Show targets
	@grep -E '^[a-z]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

setup:  ## Install dependencies
	uv sync

ingest:  ## Download SEC XBRL + filing text, BEA/Treasury/Census macro (cached in data/raw)
	uv run python -m acb.build.tag_availability
	uv run python -m acb.ingest.xbrl_instance
	uv run python -m acb.ingest.sec_companyfacts
	uv run python -m acb.ingest.macro
	uv run python -m acb.ingest.filing_text

build:  ## Standardise tags, build panels and reference tables
	uv run python -m acb.build.standardise_tags
	uv run python -m acb.build.useful_life
	uv run python -m acb.build.leases
	uv run python -m acb.build.deals
	uv run python -m acb.build.bonds
	uv run python -m acb.build.debt
	uv run python -m acb.build.telecom
	uv run python -m acb.build.server_assets

models:  ## Ratios (P14), hero (P15), depreciation sensitivity (P16), required revenue (P17)
	uv run python -m acb.models.ratios
	uv run python -m acb.models.hero
	uv run python -m acb.models.depreciation_sensitivity
	uv run python -m acb.models.required_revenue

qa:  ## Analysis QA (P18): recompute every headline claim, double counting, survivorship, robustness
	uv run python -m acb.models.qa

figures:  ## Render all charts to report/figures
	uv run python -m acb.viz.figures

report:  ## Render the Quarto site to report/_site
	cd report && uv run quarto render

preview:  ## Live-preview the report
	cd report && uv run quarto preview

verify:  ## Check pinned panel values against the filings' printed statements (network)
	uv run python -m acb.build.verify_filed

test:  ## Run tests
	uv run pytest -q

lint:  ## Lint
	uv run ruff check src tests

all: ingest build models qa figures test report  ## Full pipeline

clean:  ## Remove rendered site and interim data
	rm -rf report/_site data/interim/*.parquet
