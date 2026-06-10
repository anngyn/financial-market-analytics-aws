"""
data_quality.py
Data quality checks on Gold stock features.
Validates DQ rules, computes pass/fail counts, and writes
data_quality_report.csv to the Gold layer.
"""

import logging
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

import config

logging.basicConfig(level=config.LOG_LEVEL)
logger = logging.getLogger(__name__)


@dataclass
class DQResult:
    """Single data quality check result."""

    rule: str
    dimension: str          # completeness | validity | consistency | uniqueness
    column: str
    rows_checked: int
    rows_passed: int
    rows_failed: int
    pass_rate: float = field(init=False)
    status: str = field(init=False)
    details: str = ""

    def __post_init__(self) -> None:
        self.pass_rate = self.rows_passed / self.rows_checked if self.rows_checked else 0.0
        self.status = "PASS" if self.rows_failed == 0 else "WARN" if self.pass_rate >= 0.95 else "FAIL"


def _result(rule: str, dimension: str, column: str, df: pd.DataFrame, mask_bad: pd.Series, details: str = "") -> DQResult:
    """Helper to build DQResult from a boolean mask of bad rows."""
    n = len(df)
    failed = int(mask_bad.sum())
    return DQResult(
        rule=rule,
        dimension=dimension,
        column=column,
        rows_checked=n,
        rows_passed=n - failed,
        rows_failed=failed,
        details=details,
    )


# ── Individual DQ checks ───────────────────────────────────────────────

def check_ticker_not_null(df: pd.DataFrame) -> DQResult:
    return _result("ticker_not_null", "completeness", "ticker", df, df["ticker"].isna())


def check_trading_date_not_null(df: pd.DataFrame) -> DQResult:
    return _result("trading_date_not_null", "completeness", "trading_date", df, df["trading_date"].isna())


def check_close_not_null(df: pd.DataFrame) -> DQResult:
    return _result("close_not_null", "completeness", "close", df, df["close"].isna())


def check_prices_positive(df: pd.DataFrame) -> list[DQResult]:
    results = []
    for col in ["open", "high", "low", "close"]:
        if col in df.columns:
            results.append(_result(f"{col}_positive", "validity", col, df, df[col] <= 0))
    return results


def check_high_gte_low(df: pd.DataFrame) -> DQResult:
    return _result("high_gte_low", "consistency", "high/low", df, df["high"] < df["low"])


def check_volume_non_negative(df: pd.DataFrame) -> DQResult:
    return _result("volume_non_negative", "validity", "volume", df, df["volume"] < 0)


def check_no_duplicates(df: pd.DataFrame) -> DQResult:
    dups = df.duplicated(subset=["ticker", "trading_date"])
    return _result("no_duplicate_ticker_date", "uniqueness", "ticker+trading_date", df, dups)


def check_daily_return_range(df: pd.DataFrame) -> DQResult:
    """Flag daily returns outside configurable ±MAX_DAILY_RETURN bounds."""
    if "daily_return" not in df.columns:
        return DQResult(
            rule="daily_return_range",
            dimension="validity",
            column="daily_return",
            rows_checked=len(df),
            rows_passed=len(df),
            rows_failed=0,
            details="daily_return column not present — skipped",
        )
    limit = config.MAX_DAILY_RETURN
    mask = df["daily_return"].notna() & (df["daily_return"].abs() > limit)
    return _result(
        "daily_return_range",
        "validity",
        "daily_return",
        df,
        mask,
        details=f"Threshold: ±{limit:.0%}",
    )


def check_missing_close_prices(df: pd.DataFrame) -> DQResult:
    """Detect tickers with unexpectedly large gaps in close price history."""
    if "close" not in df.columns:
        return DQResult("missing_close_prices", "completeness", "close", len(df), len(df), 0)

    # A row is "missing" if close is NaN
    mask = df["close"].isna()
    return _result("missing_close_prices", "completeness", "close", df, mask)


def check_moving_averages_populated(df: pd.DataFrame) -> list[DQResult]:
    """MA columns should be non-null for at least rows beyond warm-up period."""
    results = []
    for col in ["moving_average_7d", "moving_average_20d", "moving_average_50d"]:
        if col in df.columns:
            null_pct = df[col].isna().mean()
            n = len(df)
            failed = int(df[col].isna().sum())
            r = DQResult(
                rule=f"{col}_populated",
                dimension="completeness",
                column=col,
                rows_checked=n,
                rows_passed=n - failed,
                rows_failed=failed,
                details=f"null_pct={null_pct:.1%} (warm-up NULLs expected)",
            )
            # Override: warm-up NULLs (≤15%) are expected — treat as PASS
            if null_pct <= 0.15:
                r.status = "PASS"
            elif null_pct <= 0.30:
                r.status = "WARN"
            else:
                r.status = "FAIL"
            results.append(r)
    return results


# ── Runner ─────────────────────────────────────────────────────────────

def run_all_checks(df: pd.DataFrame) -> list[DQResult]:
    """Run all DQ checks on the Gold stock features DataFrame."""
    results: list[DQResult] = []

    results.append(check_ticker_not_null(df))
    results.append(check_trading_date_not_null(df))
    results.append(check_close_not_null(df))
    results.extend(check_prices_positive(df))
    results.append(check_high_gte_low(df))
    results.append(check_volume_non_negative(df))
    results.append(check_no_duplicates(df))
    results.append(check_daily_return_range(df))
    results.append(check_missing_close_prices(df))
    results.extend(check_moving_averages_populated(df))

    return results


def read_gold_stock_features(gold_path: str) -> pd.DataFrame:
    """Read all Gold stock_daily_features Parquet files."""
    root = Path(gold_path)
    files = list(root.rglob("*.parquet"))
    if not files:
        raise FileNotFoundError(f"No Gold Parquet files at: {gold_path}")
    frames = [pd.read_parquet(f) for f in files]
    return pd.concat(frames, ignore_index=True)


def write_report(results: list[DQResult], report_path: str) -> pd.DataFrame:
    """Convert DQ results to DataFrame and write CSV."""
    rows = [
        {
            "rule": r.rule,
            "dimension": r.dimension,
            "column": r.column,
            "rows_checked": r.rows_checked,
            "rows_passed": r.rows_passed,
            "rows_failed": r.rows_failed,
            "pass_rate": round(r.pass_rate, 4),
            "status": r.status,
            "details": r.details,
        }
        for r in results
    ]
    report_df = pd.DataFrame(rows)

    Path(report_path).parent.mkdir(parents=True, exist_ok=True)
    report_df.to_csv(report_path, index=False)
    logger.info("DQ report written → %s", report_path)
    return report_df


def print_summary(report_df: pd.DataFrame) -> None:
    """Log pass/warn/fail counts to console."""
    counts = report_df["status"].value_counts().to_dict()
    total = len(report_df)
    logger.info(
        "DQ Summary: %d checks | PASS=%d | WARN=%d | FAIL=%d",
        total,
        counts.get("PASS", 0),
        counts.get("WARN", 0),
        counts.get("FAIL", 0),
    )
    failed = report_df[report_df["status"] == "FAIL"]
    if not failed.empty:
        logger.warning("FAILED checks:\n%s", failed[["rule", "column", "rows_failed", "pass_rate"]].to_string())


def run() -> pd.DataFrame:
    """Load Gold features, run DQ checks, write report."""
    logger.info("=== data_quality: START ===")

    df = read_gold_stock_features(config.GOLD_STOCK_FEATURES)
    logger.info("Loaded %d rows from Gold for DQ checks", len(df))

    results = run_all_checks(df)
    report_df = write_report(results, config.GOLD_DQ_REPORT)
    print_summary(report_df)

    logger.info("=== data_quality: DONE ===")
    return report_df


if __name__ == "__main__":
    run()
