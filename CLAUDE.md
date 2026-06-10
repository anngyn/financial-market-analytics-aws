# CLAUDE.md — Financial Market Analytics Platform on AWS

## Project Context

Portfolio project for Data & AI Engineer CV. End-to-end AWS ETL pipeline for Vietnamese stock market data.
Target roles: ML/AI Engineer, Data Engineer, Finance Tech.

## Key Decisions

| Decision | Choice | Reason |
|---|---|---|
| Data source | vnstock3 (>=3.0) | Vietnamese market, real data |
| Tickers | VN30 basket (FPT, VNM, VIC, HPG, VHM, TCB, BID, VCB, MWG, SSI) | Vietnamese market |
| Exchange | HOSE / HNX | Vietnam Stock Exchange |
| Currency | VND | Vietnamese Dong |
| Date range | 2 years historical | Enough for 50d MA, volatility |
| Fallback | Mock generator | When vnstock offline/rate-limit |
| Container | docker-compose | Streamlit + pipeline demo |
| Data format | Parquet (Silver/Gold), CSV/JSON (Bronze) | Standard lakehouse pattern |
| Infrastructure | AWS CDK (Python) | IaC, not deployed unless approved |

## Architecture

```
vnstock3 / Mock Generator
    ↓
ingestion/lambda_handler.py  (or run locally)
    ↓
data/bronze/  (raw CSV/JSON, partitioned by year/month/day)
    ↓
etl/transform_stock_prices.py
    ↓
data/silver/  (clean Parquet)
    ↓
etl/financial_metrics.py
    ↓
data/gold/    (metrics Parquet + data_quality_report.csv)
    ↓
Athena SQL views  (sql/)
    ↓
Streamlit dashboard  (dashboard/streamlit_app.py)
```

## S3 / Local Path Structure

```
data/bronze/stock_prices/year=YYYY/month=MM/day=DD/
data/bronze/company_profiles/
data/bronze/portfolio_holdings/

data/silver/stock_prices/
data/silver/company_profiles/
data/silver/portfolio_holdings/

data/gold/stock_daily_features/
data/gold/portfolio_performance/
data/gold/market_summary/
data/gold/data_quality_report.csv
```

## Vietnamese Tickers (VN30 basket subset)

```python
DEFAULT_TICKERS = ["FPT", "VNM", "VIC", "HPG", "VHM", "TCB", "BID", "VCB", "MWG", "SSI"]
RISK_FREE_RATE = 0.045  # ~4.5% Vietnam gov bond rate
```

## Local Mode vs AWS Mode

- `LOCAL_MODE=true` (default) → read/write `data/` folder
- `LOCAL_MODE=false` → read/write `s3://financial-market-data-lake/`
- Switch via `.env` or env var
- All path logic centralized in `config.py`

## vnstock3 API Pattern

```python
from vnstock import Vnstock
stock = Vnstock().stock(symbol='FPT', source='VCI')
df = stock.quote.history(start='2023-01-01', end='2025-01-01', interval='1D')
# Columns: time, open, high, low, close, volume
```

## Coding Conventions

- Type hints on all functions
- Docstrings on public functions (one-line summary max)
- No hardcoded paths — use `config.py`
- Config via `.env` + `python-dotenv`
- Logging via `logging` module, not `print`
- PySpark-compatible Pandas operations where possible (avoid Pandas-only APIs)
- pytest for all tests

## Running Locally

```bash
# Setup
make setup

# Generate sample data
make generate-data

# Run full pipeline
make run-pipeline

# Launch dashboard
make dashboard

# Run tests
make test
```

## File Batch Plan

| Batch | Files | Status |
|---|---|---|
| 1 | README, requirements, .gitignore, .env.example, Makefile, docker-compose | DONE |
| 2 | sample_data_generator, data_source_adapter, lambda_handler | DONE |
| 3 | ETL scripts, financial_metrics, data_quality | DONE |
| 4 | SQL files | DONE |
| 5 | Streamlit dashboard | DONE |
| 6 | Tests | DONE |
| 7 | CDK infrastructure | DONE |
| 8 | Docs, CV bullets, sample CSVs | DONE |

## AWS CDK — DO NOT DEPLOY

CDK code is local-only until user explicitly approves deployment.
Deployment commands documented in README but never run automatically.

## Memory

See: `C:/Users/NGUYENAN/.claude/projects/D--An-Project-AWS-ETL/memory/`
