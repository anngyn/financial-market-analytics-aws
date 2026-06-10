"""
lambda_handler.py
AWS Lambda entry point for daily stock data ingestion.
Runs locally via `python -m ingestion.lambda_handler` or as a Lambda function.
Fetches OHLCV + company profiles + portfolio holdings → writes to Bronze layer.
"""

import json
import logging
from datetime import date
from pathlib import Path

import pandas as pd

import config
from ingestion.data_source_adapter import get_adapter

logging.basicConfig(level=config.LOG_LEVEL)
logger = logging.getLogger(__name__)


def _write_bronze_stock_prices(df: pd.DataFrame) -> int:
    """
    Partition OHLCV DataFrame by year/month/day and write CSV files.
    Returns number of partitions written.
    """
    partitions_written = 0
    for trading_date_str, group in df.groupby("trading_date"):
        d = date.fromisoformat(str(trading_date_str))
        partition_path = (
            f"{config.BRONZE_STOCK_PRICES}"
            f"/year={d.year}/month={d.month:02d}/day={d.day:02d}"
        )
        Path(partition_path).mkdir(parents=True, exist_ok=True)

        # One file per trading date (all tickers)
        out_file = f"{partition_path}/stock_prices.csv"
        group.to_csv(out_file, index=False)
        partitions_written += 1

    return partitions_written


def _write_bronze_flat(df: pd.DataFrame, dest: str, filename: str) -> None:
    """Write a flat CSV to a Bronze directory."""
    Path(dest).mkdir(parents=True, exist_ok=True)
    df.to_csv(f"{dest}/{filename}", index=False)
    logger.info("Wrote %d rows to %s/%s", len(df), dest, filename)


def _validate_stock_prices(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """
    Apply Bronze-layer validation rules.
    Returns (clean_df, list_of_warnings).
    """
    warnings: list[str] = []
    original_len = len(df)

    # Required not-null
    for col in ["ticker", "trading_date", "close"]:
        nulls = df[col].isna().sum()
        if nulls:
            warnings.append(f"{col}: {nulls} null rows")
    df = df.dropna(subset=["ticker", "trading_date", "close"])

    # Positive OHLCV prices
    price_cols = ["open", "high", "low", "close"]
    for col in price_cols:
        if col in df.columns:
            bad = (df[col] <= 0).sum()
            if bad:
                warnings.append(f"{col}: {bad} non-positive values")
            df = df[df[col] > 0]

    # high >= low
    if "high" in df.columns and "low" in df.columns:
        bad = (df["high"] < df["low"]).sum()
        if bad:
            warnings.append(f"high < low: {bad} rows")
        df = df[df["high"] >= df["low"]]

    # Non-negative volume
    if "volume" in df.columns:
        bad = (df["volume"] < 0).sum()
        if bad:
            warnings.append(f"volume negative: {bad} rows")
        df = df[df["volume"] >= 0]

    # Dedup
    before_dedup = len(df)
    df = df.drop_duplicates(subset=["ticker", "trading_date"])
    deduped = before_dedup - len(df)
    if deduped:
        warnings.append(f"Removed {deduped} duplicate (ticker, trading_date) rows")

    dropped = original_len - len(df)
    if dropped:
        logger.warning("Dropped %d invalid rows from %d total", dropped, original_len)

    return df, warnings


def ingest(
    tickers: list[str] | None = None,
    start_date: str | None = None,
    end_date: str | None = None,
) -> dict:
    """
    Run ingestion: fetch data, validate, write to Bronze.
    Returns summary dict suitable for Lambda response or CLI output.
    """
    tickers = tickers or config.TICKERS
    start_date = start_date or config.HISTORY_START_DATE
    end_date = end_date or config.HISTORY_END_DATE

    logger.info("Ingestion start | tickers=%s | %s → %s", tickers, start_date, end_date)

    adapter = get_adapter()
    summary: dict = {"tickers": tickers, "start_date": start_date, "end_date": end_date}

    # ── Stock prices ──────────────────────────────────────────────────
    logger.info("Fetching stock prices...")
    prices_df = adapter.fetch_stock_prices(tickers, start_date, end_date)
    prices_df, price_warnings = _validate_stock_prices(prices_df)
    partitions = _write_bronze_stock_prices(prices_df)
    summary["stock_prices"] = {
        "rows": len(prices_df),
        "partitions": partitions,
        "warnings": price_warnings,
    }
    logger.info("Stock prices: %d rows → %d partitions", len(prices_df), partitions)

    # ── Company profiles ──────────────────────────────────────────────
    logger.info("Fetching company profiles...")
    profiles_df = adapter.fetch_company_profiles(tickers)
    _write_bronze_flat(profiles_df, config.BRONZE_COMPANY_PROFILES, "company_profiles.csv")
    summary["company_profiles"] = {"rows": len(profiles_df)}

    # ── Portfolio holdings (static — read from sample_data if exists) ─
    holdings_path = config.SAMPLE_DATA_DIR / "portfolio_holdings.csv"
    if holdings_path.exists():
        holdings_df = pd.read_csv(holdings_path)
        _write_bronze_flat(holdings_df, config.BRONZE_PORTFOLIO_HOLDINGS, "portfolio_holdings.csv")
        summary["portfolio_holdings"] = {"rows": len(holdings_df)}
        logger.info("Portfolio holdings: %d rows", len(holdings_df))
    else:
        logger.warning("No portfolio_holdings.csv found in sample_data/ — skipping")
        summary["portfolio_holdings"] = {"rows": 0, "warning": "sample_data/portfolio_holdings.csv not found"}

    summary["status"] = "success"
    logger.info("Ingestion complete: %s", json.dumps(summary, default=str))
    return summary


def handler(event: dict, context: object) -> dict:
    """AWS Lambda entry point."""
    tickers = event.get("tickers", config.TICKERS)
    start_date = event.get("start_date", config.HISTORY_START_DATE)
    end_date = event.get("end_date", config.HISTORY_END_DATE)

    try:
        result = ingest(tickers=tickers, start_date=start_date, end_date=end_date)
        return {"statusCode": 200, "body": json.dumps(result, default=str)}
    except Exception as exc:
        logger.error("Ingestion failed: %s", exc, exc_info=True)
        return {"statusCode": 500, "body": json.dumps({"error": str(exc)})}


if __name__ == "__main__":
    result = ingest()
    print(json.dumps(result, indent=2, default=str))
