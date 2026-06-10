"""
transform_portfolio_holdings.py
Bronze → Silver transformation for portfolio holdings data.
Reads flat CSV, validates schema, casts types, and writes Parquet to Silver layer.
"""

import logging
from pathlib import Path

import pandas as pd

import config

logging.basicConfig(level=config.LOG_LEVEL)
logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = ["portfolio_id", "ticker", "quantity", "average_cost", "purchase_date"]


def read_bronze(bronze_path: str) -> pd.DataFrame:
    """Read portfolio_holdings CSV from Bronze layer."""
    csv_path = Path(bronze_path) / "portfolio_holdings.csv"
    if not csv_path.exists():
        raise FileNotFoundError(f"Portfolio holdings not found: {csv_path}")
    df = pd.read_csv(csv_path)
    logger.info("Loaded %d portfolio holdings from Bronze", len(df))
    return df


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Validate, cast types, and remove invalid holdings."""
    missing = set(REQUIRED_COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"Missing columns: {missing}")

    df = df[REQUIRED_COLUMNS].copy()
    df["ticker"] = df["ticker"].astype(str).str.upper().str.strip()
    df["portfolio_id"] = df["portfolio_id"].astype(str).str.strip()
    df["quantity"] = pd.to_numeric(df["quantity"], errors="coerce")
    df["average_cost"] = pd.to_numeric(df["average_cost"], errors="coerce")
    df["purchase_date"] = pd.to_datetime(df["purchase_date"], errors="coerce").dt.date.astype(str)

    before = len(df)
    df = df.dropna(subset=["portfolio_id", "ticker", "quantity", "average_cost", "purchase_date"])
    df = df[df["quantity"] > 0]
    df = df[df["average_cost"] > 0]
    df = df.drop_duplicates(subset=["portfolio_id", "ticker"], keep="last")

    dropped = before - len(df)
    if dropped:
        logger.warning("Dropped %d invalid portfolio holding rows", dropped)

    df["quantity"] = df["quantity"].astype("int64")
    return df


def write_silver(df: pd.DataFrame, silver_path: str) -> None:
    """Write cleaned holdings to Silver as Parquet."""
    out = Path(silver_path)
    out.mkdir(parents=True, exist_ok=True)
    file_path = out / "portfolio_holdings.parquet"
    df.to_parquet(file_path, index=False)
    logger.info("Silver portfolio holdings: %d rows → %s", len(df), file_path)


def run() -> pd.DataFrame:
    """Execute Bronze → Silver transform for portfolio holdings."""
    logger.info("=== transform_portfolio_holdings: START ===")
    df = read_bronze(config.BRONZE_PORTFOLIO_HOLDINGS)
    df = clean(df)
    write_silver(df, config.SILVER_PORTFOLIO_HOLDINGS)
    logger.info("=== transform_portfolio_holdings: DONE ===")
    return df


if __name__ == "__main__":
    run()
