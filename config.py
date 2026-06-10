"""
Centralized configuration. All paths and env vars resolved here.
Local mode: data/ folder mirrors S3 structure.
AWS mode:   s3://BUCKET_NAME/...
"""

import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

# ── Project root ───────────────────────────────────────────────────────
ROOT_DIR = Path(__file__).parent

# ── Mode ───────────────────────────────────────────────────────────────
LOCAL_MODE: bool = os.getenv("LOCAL_MODE", "true").lower() == "true"

# ── Tickers ────────────────────────────────────────────────────────────
_raw_tickers = os.getenv("TICKERS", "FPT,VNM,VIC,HPG,VHM,TCB,BID,VCB,MWG,SSI")
TICKERS: list[str] = [t.strip().upper() for t in _raw_tickers.split(",") if t.strip()]

VNSTOCK_SOURCE: str = os.getenv("VNSTOCK_SOURCE", "VCI")
USE_MOCK_FALLBACK: bool = os.getenv("USE_MOCK_FALLBACK", "true").lower() == "true"

# ── Date range ─────────────────────────────────────────────────────────
HISTORY_START_DATE: str = os.getenv("HISTORY_START_DATE", "2023-01-01")
HISTORY_END_DATE: str = os.getenv("HISTORY_END_DATE", "2025-01-01")

# ── Financial params ───────────────────────────────────────────────────
RISK_FREE_RATE: float = float(os.getenv("RISK_FREE_RATE", "0.045"))
MAX_DAILY_RETURN: float = float(os.getenv("MAX_DAILY_RETURN", "0.20"))

# ── Portfolio ──────────────────────────────────────────────────────────
PORTFOLIO_ID: str = os.getenv("PORTFOLIO_ID", "portfolio_01")

# ── Paths ──────────────────────────────────────────────────────────────
LOCAL_DATA_ROOT = ROOT_DIR / os.getenv("LOCAL_DATA_ROOT", "data")

S3_BUCKET: str = os.getenv("S3_BUCKET_NAME", "financial-market-data-lake")
AWS_REGION: str = os.getenv("AWS_REGION", "ap-southeast-1")


def _local(rel: str) -> str:
    return str(LOCAL_DATA_ROOT / rel)


def _s3(rel: str) -> str:
    return f"s3://{S3_BUCKET}/{rel}"


def path(rel: str) -> str:
    """Return local or S3 path based on LOCAL_MODE."""
    return _local(rel) if LOCAL_MODE else _s3(rel)


# Bronze
BRONZE_STOCK_PRICES = path("bronze/stock_prices")
BRONZE_COMPANY_PROFILES = path("bronze/company_profiles")
BRONZE_PORTFOLIO_HOLDINGS = path("bronze/portfolio_holdings")

# Silver
SILVER_STOCK_PRICES = path("silver/stock_prices")
SILVER_COMPANY_PROFILES = path("silver/company_profiles")
SILVER_PORTFOLIO_HOLDINGS = path("silver/portfolio_holdings")

# Gold
GOLD_STOCK_FEATURES = path("gold/stock_daily_features")
GOLD_PORTFOLIO_PERFORMANCE = path("gold/portfolio_performance")
GOLD_MARKET_SUMMARY = path("gold/market_summary")
GOLD_DQ_REPORT = path("gold/data_quality_report.csv")

# Sample data
SAMPLE_DATA_DIR = ROOT_DIR / "sample_data"

# ── Athena ─────────────────────────────────────────────────────────────
ATHENA_DATABASE: str = os.getenv("ATHENA_DATABASE", "financial_market_db")
ATHENA_OUTPUT_BUCKET: str = os.getenv("ATHENA_OUTPUT_BUCKET", "financial-market-athena-output")

# ── Logging ────────────────────────────────────────────────────────────
LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
