"""
transform_stock_prices.py
Bronze → Silver transformation for stock price data.
Reads partitioned CSV from Bronze, validates schema, deduplicates,
casts types, and writes clean Parquet to Silver layer.
"""

import logging
from pathlib import Path

import pandas as pd

import config

logging.basicConfig(level=config.LOG_LEVEL)
logger = logging.getLogger(__name__)

SCHEMA: dict[str, str] = {
    "ticker": "string",
    "trading_date": "string",
    "open": "float64",
    "high": "float64",
    "low": "float64",
    "close": "float64",
    "volume": "int64",
}


def read_bronze(bronze_root: str) -> pd.DataFrame:
    """Recursively read all CSV files from Bronze stock_prices partition tree."""
    root = Path(bronze_root)
    if not root.exists():
        raise FileNotFoundError(f"Bronze path not found: {bronze_root}")

    csv_files = list(root.rglob("*.csv"))
    if not csv_files:
        raise FileNotFoundError(f"No CSV files found under: {bronze_root}")

    logger.info("Reading %d CSV files from Bronze", len(csv_files))
    frames = [pd.read_csv(f) for f in csv_files]
    df = pd.concat(frames, ignore_index=True)
    logger.info("Bronze rows loaded: %d", len(df))
    return df


def validate_schema(df: pd.DataFrame) -> pd.DataFrame:
    """Drop rows missing required columns; warn on unexpected columns."""
    required = set(SCHEMA.keys())
    missing_cols = required - set(df.columns)
    if missing_cols:
        raise ValueError(f"Bronze data missing columns: {missing_cols}")

    extra_cols = set(df.columns) - required
    if extra_cols:
        logger.warning("Extra columns in Bronze (dropping): %s", extra_cols)

    return df[list(required)]


def cast_types(df: pd.DataFrame) -> pd.DataFrame:
    """Cast columns to expected types; coerce errors to NaN then drop."""
    df = df.copy()

    for col in ["open", "high", "low", "close"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    df["volume"] = pd.to_numeric(df["volume"], errors="coerce").fillna(0).astype("int64")
    df["ticker"] = df["ticker"].astype(str).str.upper().str.strip()
    df["trading_date"] = pd.to_datetime(df["trading_date"], errors="coerce").dt.date.astype(str)

    before = len(df)
    df = df.dropna(subset=["ticker", "trading_date", "open", "high", "low", "close"])
    dropped = before - len(df)
    if dropped:
        logger.warning("Dropped %d rows with null values after type casting", dropped)

    return df


def apply_quality_filters(df: pd.DataFrame) -> pd.DataFrame:
    """Remove rows that violate basic OHLCV integrity rules."""
    before = len(df)

    df = df[(df["open"] > 0) & (df["high"] > 0) & (df["low"] > 0) & (df["close"] > 0)]
    df = df[df["high"] >= df["low"]]
    df = df[df["volume"] >= 0]

    dropped = before - len(df)
    if dropped:
        logger.warning("Quality filter dropped %d rows", dropped)

    return df


def deduplicate(df: pd.DataFrame) -> pd.DataFrame:
    """Keep last occurrence of duplicate (ticker, trading_date) pairs."""
    before = len(df)
    df = df.drop_duplicates(subset=["ticker", "trading_date"], keep="last")
    dropped = before - len(df)
    if dropped:
        logger.info("Deduplication removed %d rows", dropped)
    return df


def write_silver(df: pd.DataFrame, silver_path: str) -> None:
    """Write clean DataFrame to Silver as Parquet, partitioned by ticker."""
    out = Path(silver_path)
    out.mkdir(parents=True, exist_ok=True)

    for ticker, group in df.groupby("ticker"):
        ticker_path = out / f"ticker={ticker}"
        ticker_path.mkdir(parents=True, exist_ok=True)
        file_path = ticker_path / "data.parquet"
        group.sort_values("trading_date").to_parquet(file_path, index=False)

    logger.info("Silver written: %d rows, %d tickers → %s", len(df), df["ticker"].nunique(), silver_path)


def run() -> pd.DataFrame:
    """Execute full Bronze → Silver transform for stock prices."""
    logger.info("=== transform_stock_prices: START ===")

    df = read_bronze(config.BRONZE_STOCK_PRICES)
    df = validate_schema(df)
    df = cast_types(df)
    df = apply_quality_filters(df)
    df = deduplicate(df)
    write_silver(df, config.SILVER_STOCK_PRICES)

    logger.info("=== transform_stock_prices: DONE — %d rows ===", len(df))
    return df


if __name__ == "__main__":
    run()
