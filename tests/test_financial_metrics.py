"""
test_financial_metrics.py
Unit tests for all stock-level and portfolio-level metric calculations
in etl/financial_metrics.py.
"""

import numpy as np
import pandas as pd
import pytest

from etl.financial_metrics import (
    compute_daily_return,
    compute_drawdown,
    compute_log_return,
    compute_momentum,
    compute_moving_averages,
    compute_portfolio_performance,
    compute_stock_features,
    compute_volatility,
    compute_volume_change,
)


# ── Fixtures ───────────────────────────────────────────────────────────

def make_prices(closes: list[float], ticker: str = "FPT") -> pd.DataFrame:
    """Build minimal OHLCV DataFrame from a list of close prices."""
    n = len(closes)
    dates = pd.date_range("2024-01-01", periods=n, freq="B").strftime("%Y-%m-%d").tolist()
    return pd.DataFrame({
        "ticker": ticker,
        "trading_date": dates,
        "open":   closes,
        "high":   [c * 1.01 for c in closes],
        "low":    [c * 0.99 for c in closes],
        "close":  closes,
        "volume": [1_000_000] * n,
    })


def make_multi_ticker(n: int = 60) -> pd.DataFrame:
    """Build multi-ticker DataFrame for integration-style tests."""
    frames = []
    base_prices = {"FPT": 95_000, "VNM": 75_000, "HPG": 28_000}
    rng = np.random.default_rng(42)
    for ticker, base in base_prices.items():
        returns = rng.normal(0.001, 0.015, size=n)
        closes = base * np.exp(np.cumsum(returns))
        frames.append(make_prices(closes.tolist(), ticker=ticker))
    return pd.concat(frames, ignore_index=True)


# ── daily_return ───────────────────────────────────────────────────────

class TestDailyReturn:
    def test_first_row_is_nan(self):
        df = make_prices([100.0, 110.0, 105.0])
        result = compute_daily_return(df)
        assert pd.isna(result.iloc[0]["daily_return"])

    def test_simple_increase(self):
        df = make_prices([100.0, 110.0])
        result = compute_daily_return(df)
        assert pytest.approx(result.iloc[1]["daily_return"], rel=1e-6) == 0.10

    def test_simple_decrease(self):
        df = make_prices([100.0, 90.0])
        result = compute_daily_return(df)
        assert pytest.approx(result.iloc[1]["daily_return"], rel=1e-6) == -0.10

    def test_flat_price_zero_return(self):
        df = make_prices([50_000.0, 50_000.0, 50_000.0])
        result = compute_daily_return(df)
        assert result.iloc[1]["daily_return"] == pytest.approx(0.0)
        assert result.iloc[2]["daily_return"] == pytest.approx(0.0)

    def test_per_ticker_isolation(self):
        """Returns computed independently per ticker — no cross-contamination."""
        df = pd.concat([
            make_prices([100.0, 200.0], ticker="FPT"),
            make_prices([50.0, 60.0],   ticker="VNM"),
        ], ignore_index=True)
        result = compute_daily_return(df)
        fpt = result[result["ticker"] == "FPT"].iloc[1]["daily_return"]
        vnm = result[result["ticker"] == "VNM"].iloc[1]["daily_return"]
        assert pytest.approx(fpt, rel=1e-6) == 1.0   # +100%
        assert pytest.approx(vnm, rel=1e-6) == 0.20  # +20%


# ── log_return ─────────────────────────────────────────────────────────

class TestLogReturn:
    def test_first_row_nan(self):
        df = make_prices([100.0, 110.0])
        result = compute_log_return(compute_daily_return(df))
        assert pd.isna(result.iloc[0]["log_return"])

    def test_value_matches_formula(self):
        closes = [100.0, 105.0]
        df = make_prices(closes)
        result = compute_log_return(compute_daily_return(df))
        expected = np.log(105.0 / 100.0)
        assert pytest.approx(result.iloc[1]["log_return"], rel=1e-6) == expected

    def test_symmetry_up_down(self):
        """log_return(up) + log_return(down) should equal 0 for same magnitude."""
        df = make_prices([100.0, 110.0, 100.0])
        result = compute_log_return(compute_daily_return(df))
        total = result["log_return"].dropna().sum()
        assert pytest.approx(total, abs=1e-10) == 0.0


# ── moving_averages ────────────────────────────────────────────────────

class TestMovingAverages:
    def test_columns_created(self):
        df = make_prices([float(i) for i in range(1, 60)])
        result = compute_moving_averages(compute_daily_return(df))
        for col in ["moving_average_7d", "moving_average_20d", "moving_average_50d"]:
            assert col in result.columns

    def test_ma7_value(self):
        closes = [float(i * 1000) for i in range(1, 20)]
        df = make_prices(closes)
        result = compute_moving_averages(compute_daily_return(df))
        expected_ma7 = np.mean(closes[6:13])  # window ending at index 12
        actual = result.iloc[12]["moving_average_7d"]
        assert pytest.approx(actual, rel=1e-4) == expected_ma7

    def test_warmup_rows_are_nan(self):
        df = make_prices([float(i) for i in range(1, 60)])
        result = compute_moving_averages(compute_daily_return(df))
        # First 49 rows should have NaN for MA50
        assert result.iloc[:49]["moving_average_50d"].isna().all()

    def test_ma7_lte_ma50_for_monotone_series(self):
        """For strictly increasing prices MA7 > MA20 > MA50 (recency bias)."""
        closes = [float(i * 1000) for i in range(1, 100)]
        df = make_prices(closes)
        result = compute_moving_averages(compute_daily_return(df))
        last = result.dropna(subset=["moving_average_50d"]).iloc[-1]
        assert last["moving_average_7d"] > last["moving_average_20d"]
        assert last["moving_average_20d"] > last["moving_average_50d"]


# ── volatility ─────────────────────────────────────────────────────────

class TestVolatility:
    def test_column_created(self):
        df = make_multi_ticker(60)
        df = compute_daily_return(df)
        result = compute_volatility(df)
        assert "volatility_20d" in result.columns

    def test_constant_price_zero_volatility(self):
        df = make_prices([100.0] * 30)
        df = compute_daily_return(df)
        result = compute_volatility(df)
        non_null = result["volatility_20d"].dropna()
        assert (non_null.abs() < 1e-10).all()

    def test_higher_variance_ticker_has_higher_vol(self):
        n = 80
        rng = np.random.default_rng(0)
        low_var  = (100_000 * np.exp(np.cumsum(rng.normal(0, 0.005, n)))).tolist()
        high_var = (100_000 * np.exp(np.cumsum(rng.normal(0, 0.030, n)))).tolist()
        df = pd.concat([
            make_prices(low_var,  ticker="LOW"),
            make_prices(high_var, ticker="HIGH"),
        ], ignore_index=True)
        df = compute_daily_return(df)
        result = compute_volatility(df)
        avg_low  = result[result["ticker"] == "LOW"]["volatility_20d"].dropna().mean()
        avg_high = result[result["ticker"] == "HIGH"]["volatility_20d"].dropna().mean()
        assert avg_high > avg_low

    def test_annualisation(self):
        """vol_20d should be annualised (multiplied by sqrt(252))."""
        closes = 100_000 * np.exp(np.cumsum(np.full(40, 0.01)))
        df = make_prices(closes.tolist())
        df = compute_daily_return(df)
        result = compute_volatility(df)
        # daily std of 0.01 → annualised ≈ 0.01 * sqrt(252) ≈ 0.1587
        daily_std = df["close"].pct_change().std()
        expected_annualised = daily_std * np.sqrt(252)
        actual = result["volatility_20d"].dropna().iloc[-1]
        assert pytest.approx(actual, rel=0.1) == expected_annualised


# ── drawdown ───────────────────────────────────────────────────────────

class TestDrawdown:
    def test_columns_created(self):
        df = make_prices([100.0] * 10)
        df = compute_daily_return(df)
        result = compute_drawdown(df)
        assert "rolling_max_close" in result.columns
        assert "drawdown" in result.columns

    def test_all_time_high_drawdown_zero(self):
        """At new all-time high, drawdown == 0."""
        closes = [float(i * 1000) for i in range(1, 11)]
        df = make_prices(closes)
        df = compute_daily_return(df)
        result = compute_drawdown(df)
        assert (result["drawdown"].abs() < 1e-10).all()

    def test_drawdown_negative(self):
        """After a peak, drawdown must be ≤ 0."""
        closes = [100.0, 120.0, 80.0]
        df = make_prices(closes)
        df = compute_daily_return(df)
        result = compute_drawdown(df)
        assert result.iloc[2]["drawdown"] < 0

    def test_drawdown_magnitude(self):
        closes = [100.0, 120.0, 60.0]
        df = make_prices(closes)
        df = compute_daily_return(df)
        result = compute_drawdown(df)
        expected = (60.0 - 120.0) / 120.0  # -0.5
        assert pytest.approx(result.iloc[2]["drawdown"], rel=1e-6) == expected

    def test_rolling_max_monotone(self):
        """Rolling max should never decrease."""
        df = make_multi_ticker(60)
        df = compute_daily_return(df)
        result = compute_drawdown(df)
        for ticker in result["ticker"].unique():
            sub = result[result["ticker"] == ticker]["rolling_max_close"]
            diffs = sub.diff().dropna()
            assert (diffs >= -1e-6).all(), f"{ticker}: rolling max decreased"


# ── momentum ───────────────────────────────────────────────────────────

class TestMomentum:
    def test_columns_created(self):
        df = make_prices([float(i) for i in range(1, 30)])
        df = compute_daily_return(df)
        result = compute_momentum(df)
        assert "price_momentum_7d"  in result.columns
        assert "price_momentum_20d" in result.columns

    def test_7d_momentum_value(self):
        closes = [100.0] * 7 + [110.0]  # 10% rise after 7 days
        df = make_prices(closes)
        df = compute_daily_return(df)
        result = compute_momentum(df)
        assert pytest.approx(result.iloc[7]["price_momentum_7d"], rel=1e-6) == 0.10


# ── volume_change ──────────────────────────────────────────────────────

class TestVolumeChange:
    def test_column_created(self):
        df = make_prices([100.0] * 5)
        df = compute_daily_return(df)
        result = compute_volume_change(df)
        assert "volume_change_pct" in result.columns

    def test_doubled_volume(self):
        n = 5
        dates = pd.date_range("2024-01-01", periods=n, freq="B").strftime("%Y-%m-%d").tolist()
        df = pd.DataFrame({
            "ticker": "FPT",
            "trading_date": dates,
            "open": [100.0] * n, "high": [101.0] * n,
            "low": [99.0] * n, "close": [100.0] * n,
            "volume": [1_000_000, 2_000_000, 2_000_000, 2_000_000, 2_000_000],
        })
        df = compute_daily_return(df)
        result = compute_volume_change(df)
        assert pytest.approx(result.iloc[1]["volume_change_pct"], rel=1e-6) == 1.0


# ── compute_stock_features (integration) ──────────────────────────────

class TestComputeStockFeatures:
    def test_all_feature_columns_present(self):
        df = make_multi_ticker(100)
        result = compute_stock_features(df)
        expected_cols = {
            "daily_return", "log_return",
            "moving_average_7d", "moving_average_20d", "moving_average_50d",
            "volatility_20d", "volume_change_pct",
            "price_momentum_7d", "price_momentum_20d",
            "rolling_max_close", "drawdown",
        }
        assert expected_cols.issubset(set(result.columns))

    def test_row_count_preserved(self):
        df = make_multi_ticker(60)
        result = compute_stock_features(df)
        assert len(result) == len(df)

    def test_sorted_by_ticker_date(self):
        df = make_multi_ticker(60)
        result = compute_stock_features(df)
        for ticker in result["ticker"].unique():
            sub = result[result["ticker"] == ticker]["trading_date"]
            assert list(sub) == sorted(sub.tolist())


# ── portfolio_performance ──────────────────────────────────────────────

class TestPortfolioPerformance:
    @pytest.fixture()
    def stock_features(self):
        return compute_stock_features(make_multi_ticker(120))

    @pytest.fixture()
    def holdings(self):
        return pd.DataFrame({
            "portfolio_id": ["p1", "p1", "p1"],
            "ticker":       ["FPT", "VNM", "HPG"],
            "quantity":     [100, 200, 300],
            "average_cost": [90_000.0, 70_000.0, 25_000.0],
            "purchase_date": ["2024-01-01", "2024-01-01", "2024-01-01"],
        })

    def test_columns_present(self, stock_features, holdings):
        result = compute_portfolio_performance(stock_features, holdings)
        for col in ["portfolio_daily_value", "cumulative_return", "max_drawdown"]:
            assert col in result.columns

    def test_portfolio_value_positive(self, stock_features, holdings):
        result = compute_portfolio_performance(stock_features, holdings)
        assert (result["portfolio_daily_value"] > 0).all()

    def test_cumulative_return_starts_near_zero(self, stock_features, holdings):
        result = compute_portfolio_performance(stock_features, holdings)
        assert pytest.approx(result.iloc[0]["cumulative_return"], abs=1e-6) == 0.0

    def test_max_drawdown_non_positive(self, stock_features, holdings):
        result = compute_portfolio_performance(stock_features, holdings)
        dd = result["max_drawdown"].dropna()
        assert (dd <= 0.0 + 1e-9).all()

    def test_sharpe_ratio_computed(self, stock_features, holdings):
        result = compute_portfolio_performance(stock_features, holdings)
        sharpe_vals = result["sharpe_ratio"].dropna()
        assert len(sharpe_vals) > 0
