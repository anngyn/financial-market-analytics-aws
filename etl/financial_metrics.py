"""
financial_metrics.py
Silver → Gold transformation.
Computes stock-level features (MA, volatility, momentum, drawdown) and
portfolio-level metrics (PnL, Sharpe ratio, max drawdown, cumulative return).
Writes Gold Parquet for stock_daily_features, portfolio_performance, market_summary.
"""

import logging
from pathlib import Path

import numpy as np
import pandas as pd

import config

logging.basicConfig(level=config.LOG_LEVEL)
logger = logging.getLogger(__name__)

TRADING_DAYS_PER_YEAR = 252


# ── Stock-level metrics ────────────────────────────────────────────────

def compute_daily_return(df: pd.DataFrame) -> pd.DataFrame:
    """Add daily_return = (close - prev_close) / prev_close, per ticker."""
    df = df.sort_values(["ticker", "trading_date"])
    df["daily_return"] = df.groupby("ticker")["close"].pct_change()
    return df


def compute_log_return(df: pd.DataFrame) -> pd.DataFrame:
    """Add log_return = ln(close / prev_close), per ticker."""
    df["log_return"] = df.groupby("ticker")["close"].transform(
        lambda x: np.log(x / x.shift(1))
    )
    return df


def compute_moving_averages(df: pd.DataFrame) -> pd.DataFrame:
    """Add 7d, 20d, 50d simple moving averages of close price."""
    for window in [7, 20, 50]:
        col = f"moving_average_{window}d"
        df[col] = df.groupby("ticker")["close"].transform(
            lambda x, w=window: x.rolling(window=w, min_periods=w).mean()
        )
    return df


def compute_volatility(df: pd.DataFrame) -> pd.DataFrame:
    """Add volatility_20d = 20-day rolling std of daily_return, annualised."""
    df["volatility_20d"] = df.groupby("ticker")["daily_return"].transform(
        lambda x: x.rolling(window=20, min_periods=10).std() * np.sqrt(TRADING_DAYS_PER_YEAR)
    )
    return df


def compute_volume_change(df: pd.DataFrame) -> pd.DataFrame:
    """Add volume_change_pct = (volume - prev_volume) / prev_volume."""
    df["volume_change_pct"] = df.groupby("ticker")["volume"].transform(
        lambda x: x.pct_change()
    )
    return df


def compute_momentum(df: pd.DataFrame) -> pd.DataFrame:
    """Add price_momentum_7d and price_momentum_20d."""
    for window in [7, 20]:
        col = f"price_momentum_{window}d"
        df[col] = df.groupby("ticker")["close"].transform(
            lambda x, w=window: x.pct_change(periods=w)
        )
    return df


def compute_drawdown(df: pd.DataFrame) -> pd.DataFrame:
    """Add rolling_max_close and drawdown = (close - rolling_max) / rolling_max."""
    df["rolling_max_close"] = df.groupby("ticker")["close"].transform(
        lambda x: x.expanding().max()
    )
    df["drawdown"] = (df["close"] - df["rolling_max_close"]) / df["rolling_max_close"]
    return df


def compute_stock_features(prices_df: pd.DataFrame) -> pd.DataFrame:
    """Apply all stock-level metric computations in sequence."""
    logger.info("Computing stock-level features for %d rows", len(prices_df))
    df = prices_df.copy()
    df = df.sort_values(["ticker", "trading_date"]).reset_index(drop=True)

    df = compute_daily_return(df)
    df = compute_log_return(df)
    df = compute_moving_averages(df)
    df = compute_volatility(df)
    df = compute_volume_change(df)
    df = compute_momentum(df)
    df = compute_drawdown(df)

    logger.info("Stock features computed: %d rows, %d columns", len(df), len(df.columns))
    return df


# ── Portfolio-level metrics ────────────────────────────────────────────

def compute_portfolio_performance(
    stock_features: pd.DataFrame,
    holdings: pd.DataFrame,
) -> pd.DataFrame:
    """
    Compute daily portfolio value, PnL, cumulative return, Sharpe, max drawdown.
    Joins holdings with daily close prices then aggregates across tickers.
    """
    logger.info("Computing portfolio performance")

    # Keep only latest close per ticker per date
    prices = stock_features[["ticker", "trading_date", "close", "daily_return"]].copy()

    # Join holdings
    merged = holdings.merge(prices, on="ticker", how="inner")
    merged["market_value"] = merged["quantity"] * merged["close"]
    merged["cost_basis"] = merged["quantity"] * merged["average_cost"]
    merged["unrealized_pnl"] = merged["market_value"] - merged["cost_basis"]
    merged["unrealized_pnl_pct"] = merged["unrealized_pnl"] / merged["cost_basis"]

    # Daily portfolio aggregates
    daily = (
        merged.groupby("trading_date")
        .agg(
            portfolio_daily_value=("market_value", "sum"),
            total_cost_basis=("cost_basis", "sum"),
        )
        .reset_index()
        .sort_values("trading_date")
    )

    daily["portfolio_daily_return"] = daily["portfolio_daily_value"].pct_change()

    # Cumulative return from first day
    first_value = daily["portfolio_daily_value"].iloc[0]
    daily["cumulative_return"] = (daily["portfolio_daily_value"] / first_value) - 1

    # Rolling max drawdown
    daily["rolling_max_value"] = daily["portfolio_daily_value"].expanding().max()
    daily["max_drawdown"] = (
        (daily["portfolio_daily_value"] - daily["rolling_max_value"])
        / daily["rolling_max_value"]
    )

    # Portfolio volatility (annualised)
    daily["portfolio_volatility"] = (
        daily["portfolio_daily_return"]
        .rolling(window=20, min_periods=10)
        .std() * np.sqrt(TRADING_DAYS_PER_YEAR)
    )

    # Sharpe ratio (rolling 252-day window)
    daily_rf = config.RISK_FREE_RATE / TRADING_DAYS_PER_YEAR
    daily["sharpe_ratio"] = (
        (daily["portfolio_daily_return"] - daily_rf)
        .rolling(window=TRADING_DAYS_PER_YEAR, min_periods=60)
        .mean()
        / daily["portfolio_daily_return"]
        .rolling(window=TRADING_DAYS_PER_YEAR, min_periods=60)
        .std()
        * np.sqrt(TRADING_DAYS_PER_YEAR)
    )

    # Ticker-level contribution columns (appended as separate detail df)
    daily["portfolio_id"] = holdings["portfolio_id"].iloc[0] if len(holdings) else "unknown"

    logger.info("Portfolio performance: %d trading days", len(daily))
    return daily


def compute_market_summary(stock_features: pd.DataFrame) -> pd.DataFrame:
    """
    Aggregate latest snapshot per ticker: last close, 30d return, avg volatility, max drawdown.
    Used for Market Overview page and Athena analytics queries.
    """
    logger.info("Computing market summary")
    latest_date = stock_features["trading_date"].max()

    # Latest values per ticker
    latest = stock_features[stock_features["trading_date"] == latest_date].copy()

    # 30-day momentum from features
    summary = latest[[
        "ticker", "trading_date", "close",
        "moving_average_20d", "moving_average_50d",
        "volatility_20d", "drawdown",
        "price_momentum_7d", "price_momentum_20d",
        "volume", "volume_change_pct",
    ]].copy()

    summary = summary.rename(columns={"trading_date": "snapshot_date"})
    logger.info("Market summary: %d tickers as of %s", len(summary), latest_date)
    return summary


# ── I/O helpers ────────────────────────────────────────────────────────

def read_silver_stock_prices(silver_path: str) -> pd.DataFrame:
    """Read all Silver stock price Parquet files."""
    root = Path(silver_path)
    parquet_files = list(root.rglob("*.parquet"))
    if not parquet_files:
        raise FileNotFoundError(f"No Parquet files in Silver: {silver_path}")
    frames = [pd.read_parquet(f) for f in parquet_files]
    df = pd.concat(frames, ignore_index=True)
    logger.info("Silver stock prices loaded: %d rows", len(df))
    return df


def read_silver_holdings(silver_path: str) -> pd.DataFrame:
    """Read portfolio holdings Parquet from Silver."""
    p = Path(silver_path) / "portfolio_holdings.parquet"
    if not p.exists():
        raise FileNotFoundError(f"Silver holdings not found: {p}")
    return pd.read_parquet(p)


def write_gold(df: pd.DataFrame, gold_path: str, filename: str) -> None:
    """Write Gold Parquet, partitioned by ticker if column exists."""
    out = Path(gold_path)
    out.mkdir(parents=True, exist_ok=True)

    if "ticker" in df.columns:
        for ticker, group in df.groupby("ticker"):
            ticker_dir = out / f"ticker={ticker}"
            ticker_dir.mkdir(parents=True, exist_ok=True)
            group.to_parquet(ticker_dir / filename, index=False)
    else:
        df.to_parquet(out / filename, index=False)

    logger.info("Gold written → %s/%s (%d rows)", gold_path, filename, len(df))


# ── Entry point ────────────────────────────────────────────────────────

def run() -> dict[str, pd.DataFrame]:
    """Compute all Gold metrics from Silver data."""
    logger.info("=== financial_metrics: START ===")

    # Stock features
    prices = read_silver_stock_prices(config.SILVER_STOCK_PRICES)
    stock_features = compute_stock_features(prices)
    write_gold(stock_features, config.GOLD_STOCK_FEATURES, "data.parquet")

    # Portfolio performance
    holdings = read_silver_holdings(config.SILVER_PORTFOLIO_HOLDINGS)
    portfolio_perf = compute_portfolio_performance(stock_features, holdings)
    Path(config.GOLD_PORTFOLIO_PERFORMANCE).mkdir(parents=True, exist_ok=True)
    portfolio_perf.to_parquet(
        Path(config.GOLD_PORTFOLIO_PERFORMANCE) / "data.parquet", index=False
    )
    logger.info("Portfolio performance written → %s", config.GOLD_PORTFOLIO_PERFORMANCE)

    # Market summary
    market_summary = compute_market_summary(stock_features)
    Path(config.GOLD_MARKET_SUMMARY).mkdir(parents=True, exist_ok=True)
    market_summary.to_parquet(
        Path(config.GOLD_MARKET_SUMMARY) / "data.parquet", index=False
    )
    logger.info("Market summary written → %s", config.GOLD_MARKET_SUMMARY)

    logger.info("=== financial_metrics: DONE ===")
    return {
        "stock_features": stock_features,
        "portfolio_performance": portfolio_perf,
        "market_summary": market_summary,
    }


if __name__ == "__main__":
    run()
