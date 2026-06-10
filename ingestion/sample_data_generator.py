"""
sample_data_generator.py
Generates realistic mock Vietnamese stock market data (OHLCV, company profiles,
portfolio holdings) and writes to Bronze layer. Used when vnstock3 is unavailable.
"""

import logging
import random
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

import config

logging.basicConfig(level=config.LOG_LEVEL)
logger = logging.getLogger(__name__)

# Seed for reproducibility
RANDOM_SEED = 42

# Base prices in VND (approximate real values)
BASE_PRICES: dict[str, float] = {
    "FPT": 95_000,
    "VNM": 75_000,
    "VIC": 45_000,
    "HPG": 28_000,
    "VHM": 40_000,
    "TCB": 35_000,
    "BID": 42_000,
    "VCB": 85_000,
    "MWG": 55_000,
    "SSI": 30_000,
}

COMPANY_PROFILES: list[dict] = [
    {"ticker": "FPT", "company_name": "FPT Corporation", "sector": "Technology", "industry": "IT Services", "exchange": "HOSE"},
    {"ticker": "VNM", "company_name": "Vinamilk", "sector": "Consumer Staples", "industry": "Food & Beverage", "exchange": "HOSE"},
    {"ticker": "VIC", "company_name": "Vingroup", "sector": "Real Estate", "industry": "Diversified Real Estate", "exchange": "HOSE"},
    {"ticker": "HPG", "company_name": "Hoa Phat Group", "sector": "Materials", "industry": "Steel", "exchange": "HOSE"},
    {"ticker": "VHM", "company_name": "Vinhomes", "sector": "Real Estate", "industry": "Residential", "exchange": "HOSE"},
    {"ticker": "TCB", "company_name": "Techcombank", "sector": "Financials", "industry": "Banking", "exchange": "HOSE"},
    {"ticker": "BID", "company_name": "BIDV", "sector": "Financials", "industry": "Banking", "exchange": "HOSE"},
    {"ticker": "VCB", "company_name": "Vietcombank", "sector": "Financials", "industry": "Banking", "exchange": "HOSE"},
    {"ticker": "MWG", "company_name": "Mobile World Group", "sector": "Consumer Discretionary", "industry": "Retail", "exchange": "HOSE"},
    {"ticker": "SSI", "company_name": "SSI Securities", "sector": "Financials", "industry": "Securities", "exchange": "HOSE"},
]


def _trading_days(start: str, end: str) -> list[date]:
    """Return list of weekday dates between start and end inclusive."""
    start_dt = date.fromisoformat(start)
    end_dt = date.fromisoformat(end)
    days = []
    current = start_dt
    while current <= end_dt:
        if current.weekday() < 5:  # Mon–Fri
            days.append(current)
        current += timedelta(days=1)
    return days


def generate_ohlcv(
    ticker: str,
    start: str,
    end: str,
    daily_vol: float = 0.015,
    trend: float = 0.0002,
) -> pd.DataFrame:
    """Generate synthetic OHLCV data using geometric Brownian motion."""
    rng = np.random.default_rng(RANDOM_SEED + hash(ticker) % 1000)
    days = _trading_days(start, end)
    n = len(days)

    base = BASE_PRICES.get(ticker, 50_000)
    returns = rng.normal(loc=trend, scale=daily_vol, size=n)
    close_prices = base * np.exp(np.cumsum(returns))

    # Occasional volume spikes (news events)
    base_volume = rng.integers(500_000, 3_000_000)
    volumes = rng.integers(
        int(base_volume * 0.5), int(base_volume * 1.5), size=n
    ).astype(float)
    spike_idx = rng.choice(n, size=max(1, n // 30), replace=False)
    volumes[spike_idx] *= rng.uniform(2.0, 5.0, size=len(spike_idx))

    rows = []
    for i, d in enumerate(days):
        c = close_prices[i]
        intraday_range = c * rng.uniform(0.005, 0.025)
        high = c + intraday_range * rng.uniform(0.3, 1.0)
        low = c - intraday_range * rng.uniform(0.3, 1.0)
        open_ = low + (high - low) * rng.uniform(0.1, 0.9)
        rows.append({
            "ticker": ticker,
            "trading_date": d.isoformat(),
            "open": round(open_, 0),
            "high": round(high, 0),
            "low": round(low, 0),
            "close": round(c, 0),
            "volume": int(volumes[i]),
        })

    return pd.DataFrame(rows)


def generate_portfolio_holdings(tickers: list[str], portfolio_id: str) -> pd.DataFrame:
    """Generate sample portfolio with random positions across tickers."""
    rng = random.Random(RANDOM_SEED)
    rows = []
    start_dt = date.fromisoformat(config.HISTORY_START_DATE)
    for ticker in tickers:
        base_price = BASE_PRICES.get(ticker, 50_000)
        qty = rng.randint(100, 2000)
        cost = base_price * rng.uniform(0.85, 1.15)
        days_offset = rng.randint(0, 180)
        purchase_date = (start_dt + timedelta(days=days_offset)).isoformat()
        rows.append({
            "portfolio_id": portfolio_id,
            "ticker": ticker,
            "quantity": qty,
            "average_cost": round(cost, 0),
            "purchase_date": purchase_date,
        })
    return pd.DataFrame(rows)


def write_bronze_stock_prices(df: pd.DataFrame) -> None:
    """Partition and write OHLCV data to Bronze layer by year/month/day."""
    for _, group in df.groupby("trading_date"):
        row = group.iloc[0]
        d = date.fromisoformat(str(row["trading_date"]))
        partition = (
            f"{config.BRONZE_STOCK_PRICES}"
            f"/year={d.year}/month={d.month:02d}/day={d.day:02d}"
        )
        Path(partition).mkdir(parents=True, exist_ok=True)
        ticker = row["ticker"]
        out_path = f"{partition}/{ticker}.csv"
        group.to_csv(out_path, index=False)


def write_bronze_flat(df: pd.DataFrame, dest: str, filename: str) -> None:
    """Write flat CSV to Bronze layer."""
    Path(dest).mkdir(parents=True, exist_ok=True)
    df.to_csv(f"{dest}/{filename}", index=False)


def run() -> None:
    """Generate all mock data and write to Bronze layer."""
    logger.info("Starting mock data generation")
    logger.info("Tickers: %s", config.TICKERS)
    logger.info("Date range: %s → %s", config.HISTORY_START_DATE, config.HISTORY_END_DATE)

    # Stock prices — one ticker at a time to partition correctly
    all_price_dfs = []
    for ticker in config.TICKERS:
        logger.info("Generating OHLCV for %s", ticker)
        df = generate_ohlcv(
            ticker,
            config.HISTORY_START_DATE,
            config.HISTORY_END_DATE,
        )
        write_bronze_stock_prices(df)
        all_price_dfs.append(df)
    logger.info("Stock prices written to %s", config.BRONZE_STOCK_PRICES)

    # Company profiles
    profiles_df = pd.DataFrame(COMPANY_PROFILES)
    profiles_df = profiles_df[profiles_df["ticker"].isin(config.TICKERS)]
    write_bronze_flat(profiles_df, config.BRONZE_COMPANY_PROFILES, "company_profiles.csv")
    logger.info("Company profiles written to %s", config.BRONZE_COMPANY_PROFILES)

    # Portfolio holdings
    holdings_df = generate_portfolio_holdings(config.TICKERS, config.PORTFOLIO_ID)
    write_bronze_flat(holdings_df, config.BRONZE_PORTFOLIO_HOLDINGS, "portfolio_holdings.csv")
    logger.info("Portfolio holdings written to %s", config.BRONZE_PORTFOLIO_HOLDINGS)

    # Also write static sample_data/ CSVs for reference
    combined_prices = pd.concat(all_price_dfs, ignore_index=True)
    Path(config.SAMPLE_DATA_DIR).mkdir(parents=True, exist_ok=True)
    combined_prices.head(500).to_csv(config.SAMPLE_DATA_DIR / "stock_prices.csv", index=False)
    profiles_df.to_csv(config.SAMPLE_DATA_DIR / "company_profiles.csv", index=False)
    holdings_df.to_csv(config.SAMPLE_DATA_DIR / "portfolio_holdings.csv", index=False)
    logger.info("Sample CSVs written to %s", config.SAMPLE_DATA_DIR)

    logger.info("Mock data generation complete")


if __name__ == "__main__":
    run()
