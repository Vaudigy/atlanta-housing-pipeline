# Run `make help` to see every target.
PY ?= python
DBT = cd transform && dbt

.PHONY: help install sample live transform charts test lint all clean

help:  ## show this help
	@grep -E '^[a-z]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

install:  ## install pinned dependencies
	$(PY) -m pip install -r requirements.txt

sample:  ## extract + load synthetic sample data (no network)
	$(PY) -m pipeline run --sample

live:  ## extract + load the real Redfin and FRED data
	$(PY) -m pipeline run

transform:  ## build dbt models and run every data test (failing rows are saved for reporting)
	$(DBT) build --profiles-dir . --store-failures

charts:  ## render README charts and docs/index.html dashboard
	$(PY) -m viz.charts

test:  ## unit + end-to-end tests
	$(PY) -m pytest -q

lint:  ## ruff lint + format check
	ruff check pipeline viz tests scripts && ruff format --check pipeline viz tests scripts

all: live transform charts  ## full real-data run

clean:  ## remove generated data, warehouse and dbt artifacts
	rm -rf data warehouse transform/target transform/logs
