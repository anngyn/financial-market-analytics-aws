"""
data_source_adapter.py
Pluggable data source interface for stock market data.
Primary: vnstock3 (Vietnamese market, VCI/TCBS source).
Fallback: sample_data_generator mock when vnstock is unavailable or rate-limited.
"""

import logging
from abc import ABC, abstractmethod

import pandas as pd

import config

logger = logging.getLogger(__name__)

# Expected columns from any adapter
REQUIRED_OHLCV_COLUMNS = {"ticker", "trading_date", "open", "high", "low", "close", "volume"}


class BaseDataSourceAdapter(ABC):
    """Abstract adapter — swap implementations without changing ingestion logic."""

    @abstractmethod
    def fetch_stock_prices(
        self,
        tickers: list[str],
        start_date: str,
        end_date: str,
    ) -> pd.DataFrame:
        """Fetch OHLCV data for given tickers and date range."""

    @abstractmethod
    def fetch_company_profiles(self, tickers: list[str]) -> pd.DataFrame:
        """Fetch company metadata for given tickers."""

    def validate_ohlcv(self, df: pd.DataFrame) -> pd.DataFrame:
        """Assert required columns present; return df unchanged."""
        missing = REQUIRED_OHLCV_COLUMNS - set(df.columns)
        if missing:
            raise ValueError(f"Missing OHLCV columns: {missing}")
        return df


class VnstockAdapter(BaseDataSourceAdapter):
    """Fetch Vietnamese stock market data using vnstock3 library."""

    def __init__(self, source: str = config.VNSTOCK_SOURCE) -> None:
        self.source = source

    def fetch_stock_prices(
        self,
        tickers: list[str],
        start_date: str,
        end_date: str,
    ) -> pd.DataFrame:
        """Fetch OHLCV from vnstock3 for each ticker and combine."""
        try:
            from vnstock import Vnstock  # type: ignore
        except ImportError as exc:
            raise ImportError("vnstock not installed. Run: pip install vnstock>=3.0.0") from exc

        frames: list[pd.DataFrame] = []
        for ticker in tickers:
            logger.info("Fetching %s from vnstock3 (%s)", ticker, self.source)
            try:
                stock = Vnstock().stock(symbol=ticker, source=self.source)
                raw = stock.quote.history(
                    start=start_date,
                    end=end_date,
                    interval="1D",
                )
                # vnstock3 returns: time, open, high, low, close, volume
                df = raw.rename(columns={"time": "trading_date"})
                df["ticker"] = ticker
                df["trading_date"] = pd.to_datetime(df["trading_date"]).dt.date.astype(str)
                frames.append(df[list(REQUIRED_OHLCV_COLUMNS)])
            except Exception as exc:
                logger.warning("Failed to fetch %s: %s", ticker, exc)

        if not frames:
            raise RuntimeError("No data fetched from vnstock3 for any ticker.")

        combined = pd.concat(frames, ignore_index=True)
        return self.validate_ohlcv(combined)

    def fetch_company_profiles(self, tickers: list[str]) -> pd.DataFrame:
        """Return static profiles — vnstock3 company API is rate-limited."""
        from ingestion.sample_data_generator import COMPANY_PROFILES
        df = pd.DataFrame(COMPANY_PROFILES)
        return df[df["ticker"].isin(tickers)].reset_index(drop=True)


class MockDataAdapter(BaseDataSourceAdapter):
    """Generate synthetic data — used when vnstock3 is offline or for CI/CD."""

    def fetch_stock_prices(
        self,
        tickers: list[str],
        start_date: str,
        end_date: str,
    ) -> pd.DataFrame:
        """Generate mock OHLCV for all tickers."""
        from ingestion.sample_data_generator import generate_ohlcv
        frames = [generate_ohlcv(t, start_date, end_date) for t in tickers]
        return pd.concat(frames, ignore_index=True)

    def fetch_company_profiles(self, tickers: list[str]) -> pd.DataFrame:
        """Return static company metadata."""
        from ingestion.sample_data_generator import COMPANY_PROFILES
        df = pd.DataFrame(COMPANY_PROFILES)
        return df[df["ticker"].isin(tickers)].reset_index(drop=True)


def get_adapter() -> BaseDataSourceAdapter:
    """
    Return appropriate adapter based on config.
    Tries VnstockAdapter first; falls back to MockDataAdapter if USE_MOCK_FALLBACK=true.
    """
    if not config.USE_MOCK_FALLBACK:
        logger.info("Using VnstockAdapter (no fallback)")
        return VnstockAdapter()

    # Try vnstock import — fall back to mock if unavailable
    try:
        import vnstock  # noqa: F401
        logger.info("vnstock3 available — using VnstockAdapter with mock fallback")
        return VnstockAdapterWithFallback()
    except ImportError:
        logger.warning("vnstock not installed — using MockDataAdapter")
        return MockDataAdapter()


class VnstockAdapterWithFallback(VnstockAdapter):
    """VnstockAdapter that falls back to mock on any fetch error."""

    def fetch_stock_prices(
        self,
        tickers: list[str],
        start_date: str,
        end_date: str,
    ) -> pd.DataFrame:
        """Try vnstock; on failure fall back to mock data."""
        try:
            return super().fetch_stock_prices(tickers, start_date, end_date)
        except Exception as exc:
            logger.warning("vnstock3 fetch failed (%s) — falling back to mock data", exc)
            mock = MockDataAdapter()
            return mock.fetch_stock_prices(tickers, start_date, end_date)
