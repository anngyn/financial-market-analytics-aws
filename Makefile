# Makefile
# Description: Task runner for the Financial Market Analytics pipeline.
#              Orchestrates setup, data ingestion, ETL transforms, dashboard, tests,
#              and CDK infrastructure commands for local development.

.PHONY: setup install generate-data ingest transform compute-metrics \
        run-pipeline dashboard test test-cov lint clean help

PYTHON := python
PYTEST := pytest

# ── Setup ──────────────────────────────────────────────────────────────
setup: install
	cp -n .env.example .env || true
	mkdir -p data/bronze data/silver data/gold
	mkdir -p sample_data
	@echo "✓ Setup complete. Edit .env then run: make run-pipeline"

install:
	pip install -r requirements.txt

# ── Data pipeline stages ───────────────────────────────────────────────
generate-data:
	$(PYTHON) -m ingestion.sample_data_generator

ingest:
	$(PYTHON) -m ingestion.lambda_handler

transform:
	$(PYTHON) -m etl.transform_stock_prices
	$(PYTHON) -m etl.transform_company_profiles
	$(PYTHON) -m etl.transform_portfolio_holdings

compute-metrics:
	$(PYTHON) -m etl.financial_metrics
	$(PYTHON) -m etl.data_quality

# Run full pipeline end-to-end (local mock data)
run-pipeline: generate-data transform compute-metrics
	@echo "✓ Pipeline complete. Gold data ready in data/gold/"

# ── Dashboard ──────────────────────────────────────────────────────────
dashboard:
	streamlit run dashboard/streamlit_app.py

# ── Testing ────────────────────────────────────────────────────────────
test:
	$(PYTEST) tests/ -v

test-cov:
	$(PYTEST) tests/ -v --cov=. --cov-report=html
	@echo "Coverage report: htmlcov/index.html"

# ── Infrastructure (CDK) ───────────────────────────────────────────────
cdk-synth:
	cd infrastructure/cdk && pip install -r requirements.txt && cdk synth

# cdk-deploy intentionally not in default targets — requires explicit approval
cdk-deploy:
	@echo "WARNING: This deploys real AWS resources and incurs costs."
	@echo "Run manually: cd infrastructure/cdk && cdk deploy"

# ── Utilities ──────────────────────────────────────────────────────────
lint:
	python -m flake8 ingestion/ etl/ dashboard/ tests/ --max-line-length=100 --ignore=E501

clean:
	rm -rf data/bronze/* data/silver/* data/gold/*
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -name "*.pyc" -delete 2>/dev/null || true
	@echo "✓ Cleaned data layers and Python cache"

help:
	@echo ""
	@echo "Financial Market Analytics — Local Pipeline"
	@echo "============================================"
	@echo "  make setup           Install deps + create folders + copy .env"
	@echo "  make generate-data   Generate mock Vietnamese stock data → Bronze"
	@echo "  make ingest          Fetch real data via vnstock3 → Bronze"
	@echo "  make transform       Bronze → Silver (clean Parquet)"
	@echo "  make compute-metrics Silver → Gold (financial metrics)"
	@echo "  make run-pipeline    Full pipeline (generate-data + transform + metrics)"
	@echo "  make dashboard       Launch Streamlit dashboard"
	@echo "  make test            Run pytest"
	@echo "  make test-cov        Run pytest with coverage report"
	@echo "  make cdk-synth       Synthesize CDK (no deploy)"
	@echo "  make clean           Remove data/ contents"
	@echo ""
