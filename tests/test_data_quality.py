"""
test_data_quality.py
Unit tests for all DQ check functions in etl/data_quality.py.
Verifies pass/fail/warn detection, row counts, and report generation.
"""

import tempfile
from pathlib import Path

import pandas as pd
import pytest

from etl.data_quality import (
    DQResult,
    check_close_not_null,
    check_daily_return_range,
    check_high_gte_low,
    check_missing_close_prices,
    check_moving_averages_populated,
    check_no_duplicates,
    check_prices_positive,
    check_ticker_not_null,
    check_trading_date_not_null,
    check_volume_non_negative,
    run_all_checks,
    write_report,
)


# ── Fixtures ───────────────────────────────────────────────────────────

def clean_row(**overrides) -> dict:
    base = {
        "ticker": "FPT",
        "trading_date": "2024-01-01",
        "open": 95_000.0,
        "high": 96_000.0,
        "low":  94_000.0,
        "close": 95_500.0,
        "volume": 1_000_000,
        "daily_return": 0.005,
        "moving_average_7d": 95_000.0,
        "moving_average_20d": 94_500.0,
        "moving_average_50d": 93_000.0,
    }
    base.update(overrides)
    return base


def make_df(rows: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(rows)


def make_clean_df(n: int = 10) -> pd.DataFrame:
    rows = []
    for i in range(n):
        rows.append(clean_row(
            trading_date=f"2024-01-{i+1:02d}",
            close=95_000.0 + i * 100,
        ))
    return make_df(rows)


# ── DQResult dataclass ─────────────────────────────────────────────────

class TestDQResult:
    def test_pass_rate_calculated(self):
        r = DQResult("rule", "completeness", "col", rows_checked=100, rows_passed=90, rows_failed=10)
        assert r.pass_rate == pytest.approx(0.9)

    def test_status_pass(self):
        r = DQResult("rule", "completeness", "col", rows_checked=100, rows_passed=100, rows_failed=0)
        assert r.status == "PASS"

    def test_status_warn(self):
        r = DQResult("rule", "completeness", "col", rows_checked=100, rows_passed=96, rows_failed=4)
        assert r.status == "WARN"

    def test_status_fail(self):
        r = DQResult("rule", "completeness", "col", rows_checked=100, rows_passed=80, rows_failed=20)
        assert r.status == "FAIL"

    def test_zero_rows_checked_pass_rate_zero(self):
        r = DQResult("rule", "completeness", "col", rows_checked=0, rows_passed=0, rows_failed=0)
        assert r.pass_rate == 0.0


# ── Null checks ────────────────────────────────────────────────────────

class TestNullChecks:
    def test_ticker_not_null_passes_clean(self):
        df = make_clean_df()
        r = check_ticker_not_null(df)
        assert r.status == "PASS"
        assert r.rows_failed == 0

    def test_ticker_not_null_detects_null(self):
        df = make_df([clean_row(ticker=None), clean_row()])
        r = check_ticker_not_null(df)
        assert r.rows_failed == 1

    def test_trading_date_not_null_passes_clean(self):
        df = make_clean_df()
        r = check_trading_date_not_null(df)
        assert r.status == "PASS"

    def test_trading_date_not_null_detects_null(self):
        df = make_df([clean_row(trading_date=None)])
        r = check_trading_date_not_null(df)
        assert r.rows_failed == 1

    def test_close_not_null_passes_clean(self):
        df = make_clean_df()
        r = check_close_not_null(df)
        assert r.status == "PASS"

    def test_close_not_null_detects_null(self):
        df = make_df([clean_row(close=None)])
        r = check_close_not_null(df)
        assert r.rows_failed == 1


# ── Price validity ─────────────────────────────────────────────────────

class TestPricesPositive:
    def test_all_positive_passes(self):
        df = make_clean_df()
        results = check_prices_positive(df)
        for r in results:
            assert r.status == "PASS"

    def test_zero_close_fails(self):
        df = make_df([clean_row(close=0.0), clean_row()])
        results = {r.column: r for r in check_prices_positive(df)}
        assert results["close"].rows_failed == 1

    def test_negative_open_fails(self):
        df = make_df([clean_row(open=-1.0), clean_row()])
        results = {r.column: r for r in check_prices_positive(df)}
        assert results["open"].rows_failed == 1

    def test_all_four_price_cols_checked(self):
        df = make_clean_df()
        results = check_prices_positive(df)
        cols = {r.column for r in results}
        assert cols == {"open", "high", "low", "close"}


# ── high >= low ────────────────────────────────────────────────────────

class TestHighGteLow:
    def test_passes_when_high_gte_low(self):
        df = make_clean_df()
        r = check_high_gte_low(df)
        assert r.status == "PASS"

    def test_fails_when_high_lt_low(self):
        df = make_df([clean_row(high=90_000.0, low=95_000.0)])
        r = check_high_gte_low(df)
        assert r.rows_failed == 1

    def test_equal_high_low_passes(self):
        df = make_df([clean_row(high=95_000.0, low=95_000.0)])
        r = check_high_gte_low(df)
        assert r.rows_failed == 0


# ── Volume ─────────────────────────────────────────────────────────────

class TestVolumeNonNegative:
    def test_passes_clean(self):
        df = make_clean_df()
        r = check_volume_non_negative(df)
        assert r.status == "PASS"

    def test_fails_negative_volume(self):
        df = make_df([clean_row(volume=-1)])
        r = check_volume_non_negative(df)
        assert r.rows_failed == 1

    def test_zero_volume_passes(self):
        df = make_df([clean_row(volume=0)])
        r = check_volume_non_negative(df)
        assert r.rows_failed == 0


# ── Duplicates ─────────────────────────────────────────────────────────

class TestNoDuplicates:
    def test_no_dups_passes(self):
        df = make_df([
            clean_row(ticker="FPT", trading_date="2024-01-01"),
            clean_row(ticker="FPT", trading_date="2024-01-02"),
            clean_row(ticker="VNM", trading_date="2024-01-01"),
        ])
        r = check_no_duplicates(df)
        assert r.status == "PASS"
        assert r.rows_failed == 0

    def test_detects_duplicate_pair(self):
        df = make_df([
            clean_row(ticker="FPT", trading_date="2024-01-01"),
            clean_row(ticker="FPT", trading_date="2024-01-01"),  # dup
        ])
        r = check_no_duplicates(df)
        assert r.rows_failed == 1

    def test_same_date_diff_ticker_not_dup(self):
        df = make_df([
            clean_row(ticker="FPT", trading_date="2024-01-01"),
            clean_row(ticker="VNM", trading_date="2024-01-01"),
        ])
        r = check_no_duplicates(df)
        assert r.rows_failed == 0


# ── daily_return range ─────────────────────────────────────────────────

class TestDailyReturnRange:
    def test_passes_normal_returns(self):
        df = make_df([clean_row(daily_return=0.05), clean_row(daily_return=-0.03)])
        r = check_daily_return_range(df)
        assert r.status == "PASS"

    def test_flags_extreme_return(self):
        df = make_df([clean_row(daily_return=0.50)])  # 50% — above MAX_DAILY_RETURN=0.20
        r = check_daily_return_range(df)
        assert r.rows_failed == 1

    def test_flags_extreme_negative_return(self):
        df = make_df([clean_row(daily_return=-0.50)])
        r = check_daily_return_range(df)
        assert r.rows_failed == 1

    def test_nan_return_not_flagged(self):
        """NaN daily_return (warm-up row) must not be flagged as extreme."""
        import math
        df = make_df([clean_row(daily_return=float("nan"))])
        r = check_daily_return_range(df)
        assert r.rows_failed == 0

    def test_missing_column_returns_pass(self):
        df = make_df([{"ticker": "FPT", "trading_date": "2024-01-01", "close": 95_000.0}])
        r = check_daily_return_range(df)
        assert r.rows_failed == 0


# ── missing close prices ───────────────────────────────────────────────

class TestMissingClosePrices:
    def test_passes_no_nulls(self):
        df = make_clean_df()
        r = check_missing_close_prices(df)
        assert r.status == "PASS"

    def test_detects_null_close(self):
        df = make_df([clean_row(close=None), clean_row()])
        r = check_missing_close_prices(df)
        assert r.rows_failed == 1


# ── MA populated ───────────────────────────────────────────────────────

class TestMAPopulated:
    def test_no_nulls_passes(self):
        df = make_clean_df(30)
        results = check_moving_averages_populated(df)
        for r in results:
            assert r.status == "PASS"

    def test_warmup_nulls_acceptable(self):
        """<15% null rate still PASS (expected during warm-up period)."""
        rows = [clean_row(moving_average_7d=None)] + [clean_row()] * 10
        df = make_df(rows)
        results = {r.column: r for r in check_moving_averages_populated(df)}
        assert results["moving_average_7d"].status == "PASS"

    def test_high_null_rate_fails(self):
        # 20/25 = 80% null → FAIL (threshold: >30%)
        rows = [clean_row(moving_average_50d=None)] * 20 + [clean_row()] * 5
        df = make_df(rows)
        results = {r.column: r for r in check_moving_averages_populated(df)}
        assert results["moving_average_50d"].status == "FAIL"

    def test_moderate_null_rate_warns(self):
        # 5/25 = 20% null → WARN (threshold: 15%–30%)
        rows = [clean_row(moving_average_50d=None)] * 5 + [clean_row()] * 20
        df = make_df(rows)
        results = {r.column: r for r in check_moving_averages_populated(df)}
        assert results["moving_average_50d"].status == "WARN"


# ── run_all_checks + write_report ──────────────────────────────────────

class TestRunAllChecks:
    def test_returns_list_of_dqresult(self):
        df = make_clean_df(20)
        results = run_all_checks(df)
        assert isinstance(results, list)
        assert all(isinstance(r, DQResult) for r in results)

    def test_clean_data_all_pass(self):
        df = make_clean_df(50)
        results = run_all_checks(df)
        statuses = {r.status for r in results}
        # WARN is OK (warm-up NULLs in MA columns), FAIL is not
        assert "FAIL" not in statuses

    def test_dirty_data_has_failures(self):
        rows = [
            clean_row(ticker=None),
            clean_row(close=-1.0),
            clean_row(high=80_000.0, low=95_000.0),
            clean_row(daily_return=0.99),
        ]
        df = make_df(rows)
        results = run_all_checks(df)
        statuses = [r.status for r in results]
        assert "FAIL" in statuses or "WARN" in statuses

    def test_write_report_creates_csv(self):
        df = make_clean_df(10)
        results = run_all_checks(df)
        with tempfile.TemporaryDirectory() as tmpdir:
            report_path = str(Path(tmpdir) / "dq_report.csv")
            report_df = write_report(results, report_path)
            assert Path(report_path).exists()
            loaded = pd.read_csv(report_path)
            assert len(loaded) == len(results)
            assert "status" in loaded.columns
            assert "pass_rate" in loaded.columns
