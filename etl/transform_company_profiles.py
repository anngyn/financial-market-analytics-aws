"""
transform_company_profiles.py
Bronze → Silver transformation for company profile data.
Reads flat CSV, validates, cleans, and writes Parquet to Silver layer.
"""

import logging
from pathlib import Path

import pandas as pd

import config

logging.basicConfig(level=config.LOG_LEVEL)
logger = logging.getLogger(__name__)

REQUIRED_COLUMNS = ["ticker", "company_name", "sector", "industry", "exchange"]


def read_bronze(bronze_path: str) -> pd.DataFrame:
    """Read company_profiles CSV from Bronze layer."""
    csv_path = Path(bronze_path) / "company_profiles.csv"
    if not csv_path.exists():
        raise FileNotFoundError(f"Company profiles not found: {csv_path}")
    df = pd.read_csv(csv_path)
    logger.info("Loaded %d company profiles from Bronze", len(df))
    return df


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Validate required columns, normalise strings, drop nulls on ticker."""
    missing = set(REQUIRED_COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"Missing columns: {missing}")

    df = df[REQUIRED_COLUMNS].copy()
    # Drop null tickers BEFORE string conversion so None/NaN are caught
    before = len(df)
    df = df.dropna(subset=["ticker"])
    df["ticker"] = df["ticker"].astype(str).str.upper().str.strip()
    df = df[df["ticker"] != ""]
    df["exchange"] = df["exchange"].astype(str).str.upper().str.strip()

    for col in ["company_name", "sector", "industry"]:
        df[col] = df[col].astype(str).str.strip()
    df = df.drop_duplicates(subset=["ticker"], keep="last")
    dropped = before - len(df)
    if dropped:
        logger.warning("Dropped %d invalid/duplicate company profile rows", dropped)

    return df


def write_silver(df: pd.DataFrame, silver_path: str) -> None:
    """Write cleaned profiles to Silver as Parquet."""
    out = Path(silver_path)
    out.mkdir(parents=True, exist_ok=True)
    file_path = out / "company_profiles.parquet"
    df.to_parquet(file_path, index=False)
    logger.info("Silver company profiles: %d rows → %s", len(df), file_path)


def run() -> pd.DataFrame:
    """Execute Bronze → Silver transform for company profiles."""
    logger.info("=== transform_company_profiles: START ===")
    df = read_bronze(config.BRONZE_COMPANY_PROFILES)
    df = clean(df)
    write_silver(df, config.SILVER_COMPANY_PROFILES)
    logger.info("=== transform_company_profiles: DONE ===")
    return df


if __name__ == "__main__":
    run()
