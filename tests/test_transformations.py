"""
test_transformations.py
Unit tests for Bronze → Silver transformation logic:
schema validation, type casting, deduplication, quality filters,
and Silver Parquet output for all three entity types.
"""

import tempfile
from pathlib import Path

import pandas as pd
import pytest

from etl.transform_stock_prices import (
    apply_quality_filters,
    cast_types,
    deduplicate,
    validate_schema,
    write_silver,
)
from etl.transform_company_profiles import clean as clean_profiles
from etl.transform_portfolio_holdings import clean as clean_holdings


# ── Helpers ────────────────────────────────────────────────────────────

def make_valid_price_row(**overrides) -> dict:
    base = {
        "ticker": "FPT",
        "trading_date": "2024-01-01",
        "open": 95_000.0,
        "high": 96_000.0,
        "low":  94_000.0,
        "close": 95_500.0,
        "volume": 1_000_000,
    }
    base.update(overrides)
    return base


def make_prices_df(rows: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(rows)


# ══════════════════════════════════════════════════════════════════════
# Stock Prices Transform
# ══════════════════════════════════════════════════════════════════════

class TestValidateSchema:
    def test_passes_valid_df(self):
        df = make_prices_df([make_valid_price_row()])
        result = validate_schema(df)
        assert set(result.columns) == {"ticker", "trading_date", "open", "high", "low", "close", "volume"}

    def test_raises_on_missing_required_column(self):
        df = pd.DataFrame([{"ticker": "FPT", "close": 95_000.0}])
        with pytest.raises(ValueError, match="missing columns"):
            validate_schema(df)

    def test_drops_extra_columns(self):
        df = make_prices_df([make_valid_price_row(extra_col="junk")])
        result = validate_schema(df)
        assert "extra_col" not in result.columns

    def test_all_required_cols_present_in_output(self):
        df = make_prices_df([make_valid_price_row()])
        result = validate_schema(df)
        for col in ["ticker", "trading_date", "open", "high", "low", "close", "volume"]:
            assert col in result.columns


class TestCastTypes:
    def test_ticker_uppercased(self):
        df = make_prices_df([make_valid_price_row(ticker="fpt")])
        result = cast_types(df)
        assert result.iloc[0]["ticker"] == "FPT"

    def test_ticker_stripped(self):
        df = make_prices_df([make_valid_price_row(ticker="  FPT  ")])
        result = cast_types(df)
        assert result.iloc[0]["ticker"] == "FPT"

    def test_numeric_coercion_of_string_close(self):
        df = make_prices_df([make_valid_price_row(close="95500")])
        result = cast_types(df)
        assert result.iloc[0]["close"] == pytest.approx(95_500.0)

    def test_invalid_close_string_dropped(self):
        rows = [make_valid_price_row(close="not_a_number"), make_valid_price_row()]
        df = make_prices_df(rows)
        result = cast_types(df)
        assert len(result) == 1

    def test_volume_cast_to_int(self):
        df = make_prices_df([make_valid_price_row(volume="1500000")])
        result = cast_types(df)
        assert result.dtypes["volume"] == "int64"

    def test_trading_date_normalised_to_date_string(self):
        df = make_prices_df([make_valid_price_row(trading_date="2024-01-01T00:00:00")])
        result = cast_types(df)
        assert result.iloc[0]["trading_date"] == "2024-01-01"

    def test_null_close_row_dropped(self):
        rows = [make_valid_price_row(close=None), make_valid_price_row()]
        df = make_prices_df(rows)
        result = cast_types(df)
        assert len(result) == 1


class TestApplyQualityFilters:
    def test_clean_row_passes(self):
        df = make_prices_df([make_valid_price_row()])
        result = apply_quality_filters(df)
        assert len(result) == 1

    def test_removes_zero_close(self):
        rows = [make_valid_price_row(close=0.0), make_valid_price_row()]
        df = make_prices_df(rows)
        result = apply_quality_filters(df)
        assert len(result) == 1

    def test_removes_negative_open(self):
        rows = [make_valid_price_row(open=-100.0), make_valid_price_row()]
        df = make_prices_df(rows)
        result = apply_quality_filters(df)
        assert len(result) == 1

    def test_removes_high_lt_low(self):
        rows = [make_valid_price_row(high=90_000.0, low=95_000.0), make_valid_price_row()]
        df = make_prices_df(rows)
        result = apply_quality_filters(df)
        assert len(result) == 1

    def test_removes_negative_volume(self):
        rows = [make_valid_price_row(volume=-1), make_valid_price_row()]
        df = make_prices_df(rows)
        result = apply_quality_filters(df)
        assert len(result) == 1

    def test_zero_volume_passes(self):
        df = make_prices_df([make_valid_price_row(volume=0)])
        result = apply_quality_filters(df)
        assert len(result) == 1

    def test_all_filters_combined(self):
        rows = [
            make_valid_price_row(close=-1.0),      # fails positive close
            make_valid_price_row(high=80_000.0, low=95_000.0),  # fails high>=low
            make_valid_price_row(),                # clean
        ]
        df = make_prices_df(rows)
        result = apply_quality_filters(df)
        assert len(result) == 1


class TestDeduplicate:
    def test_no_dups_unchanged(self):
        df = make_prices_df([
            make_valid_price_row(ticker="FPT", trading_date="2024-01-01"),
            make_valid_price_row(ticker="FPT", trading_date="2024-01-02"),
        ])
        result = deduplicate(df)
        assert len(result) == 2

    def test_removes_exact_dup(self):
        df = make_prices_df([
            make_valid_price_row(ticker="FPT", trading_date="2024-01-01", close=95_000.0),
            make_valid_price_row(ticker="FPT", trading_date="2024-01-01", close=96_000.0),
        ])
        result = deduplicate(df)
        assert len(result) == 1

    def test_keeps_last_on_dup(self):
        df = make_prices_df([
            make_valid_price_row(ticker="FPT", trading_date="2024-01-01", close=95_000.0),
            make_valid_price_row(ticker="FPT", trading_date="2024-01-01", close=99_000.0),
        ])
        result = deduplicate(df)
        assert result.iloc[0]["close"] == 99_000.0

    def test_diff_tickers_same_date_not_deduped(self):
        df = make_prices_df([
            make_valid_price_row(ticker="FPT", trading_date="2024-01-01"),
            make_valid_price_row(ticker="VNM", trading_date="2024-01-01"),
        ])
        result = deduplicate(df)
        assert len(result) == 2


class TestWriteSilver:
    def test_creates_parquet_files(self):
        df = make_prices_df([
            make_valid_price_row(ticker="FPT"),
            make_valid_price_row(ticker="VNM"),
        ])
        df = cast_types(df)
        with tempfile.TemporaryDirectory() as tmpdir:
            write_silver(df, tmpdir)
            parquet_files = list(Path(tmpdir).rglob("*.parquet"))
            assert len(parquet_files) == 2  # one per ticker

    def test_parquet_content_matches_input(self):
        df = make_prices_df([make_valid_price_row(ticker="FPT", close=95_500.0)])
        df = cast_types(df)
        with tempfile.TemporaryDirectory() as tmpdir:
            write_silver(df, tmpdir)
            loaded = pd.read_parquet(Path(tmpdir) / "ticker=FPT" / "data.parquet")
            assert loaded.iloc[0]["close"] == pytest.approx(95_500.0)

    def test_partitioned_by_ticker(self):
        tickers = ["FPT", "VNM", "HPG"]
        rows = [make_valid_price_row(ticker=t) for t in tickers]
        df = cast_types(make_prices_df(rows))
        with tempfile.TemporaryDirectory() as tmpdir:
            write_silver(df, tmpdir)
            subdirs = [p.name for p in Path(tmpdir).iterdir() if p.is_dir()]
            for t in tickers:
                assert f"ticker={t}" in subdirs


# ══════════════════════════════════════════════════════════════════════
# Company Profiles Transform
# ══════════════════════════════════════════════════════════════════════

class TestCleanProfiles:
    def make_row(self, **overrides) -> dict:
        base = {
            "ticker": "FPT",
            "company_name": "FPT Corporation",
            "sector": "Technology",
            "industry": "IT Services",
            "exchange": "HOSE",
        }
        base.update(overrides)
        return base

    def test_clean_row_passes(self):
        df = pd.DataFrame([self.make_row()])
        result = clean_profiles(df)
        assert len(result) == 1

    def test_ticker_uppercased(self):
        df = pd.DataFrame([self.make_row(ticker="fpt")])
        result = clean_profiles(df)
        assert result.iloc[0]["ticker"] == "FPT"

    def test_exchange_uppercased(self):
        df = pd.DataFrame([self.make_row(exchange="hose")])
        result = clean_profiles(df)
        assert result.iloc[0]["exchange"] == "HOSE"

    def test_null_ticker_dropped(self):
        df = pd.DataFrame([self.make_row(ticker=None), self.make_row()])
        result = clean_profiles(df)
        assert len(result) == 1

    def test_deduplication_keeps_last(self):
        df = pd.DataFrame([
            self.make_row(ticker="FPT", company_name="Old Name"),
            self.make_row(ticker="FPT", company_name="New Name"),
        ])
        result = clean_profiles(df)
        assert len(result) == 1
        assert result.iloc[0]["company_name"] == "New Name"

    def test_raises_on_missing_columns(self):
        df = pd.DataFrame([{"ticker": "FPT"}])
        with pytest.raises(ValueError, match="Missing columns"):
            clean_profiles(df)


# ══════════════════════════════════════════════════════════════════════
# Portfolio Holdings Transform
# ══════════════════════════════════════════════════════════════════════

class TestCleanHoldings:
    def make_row(self, **overrides) -> dict:
        base = {
            "portfolio_id": "p1",
            "ticker": "FPT",
            "quantity": 100,
            "average_cost": 90_000.0,
            "purchase_date": "2024-01-01",
        }
        base.update(overrides)
        return base

    def test_clean_row_passes(self):
        df = pd.DataFrame([self.make_row()])
        result = clean_holdings(df)
        assert len(result) == 1

    def test_ticker_uppercased(self):
        df = pd.DataFrame([self.make_row(ticker="fpt")])
        result = clean_holdings(df)
        assert result.iloc[0]["ticker"] == "FPT"

    def test_zero_quantity_dropped(self):
        df = pd.DataFrame([self.make_row(quantity=0), self.make_row()])
        result = clean_holdings(df)
        assert len(result) == 1

    def test_negative_quantity_dropped(self):
        df = pd.DataFrame([self.make_row(quantity=-10), self.make_row()])
        result = clean_holdings(df)
        assert len(result) == 1

    def test_zero_average_cost_dropped(self):
        df = pd.DataFrame([self.make_row(average_cost=0.0), self.make_row()])
        result = clean_holdings(df)
        assert len(result) == 1

    def test_quantity_cast_to_int64(self):
        df = pd.DataFrame([self.make_row(quantity="200")])
        result = clean_holdings(df)
        assert result.dtypes["quantity"] == "int64"

    def test_duplicate_portfolio_ticker_deduped(self):
        df = pd.DataFrame([
            self.make_row(average_cost=90_000.0),
            self.make_row(average_cost=95_000.0),
        ])
        result = clean_holdings(df)
        assert len(result) == 1
        assert result.iloc[0]["average_cost"] == 95_000.0

    def test_raises_on_missing_columns(self):
        df = pd.DataFrame([{"ticker": "FPT"}])
        with pytest.raises(ValueError, match="Missing columns"):
            clean_holdings(df)
