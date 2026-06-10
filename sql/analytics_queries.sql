-- analytics_queries.sql
-- Ready-to-run Athena analytics queries for business insights.
-- All queries target the Gold views created in create_athena_views.sql.
-- Set Athena output location to s3://${ATHENA_OUTPUT_BUCKET}/results/

-- ══════════════════════════════════════════════════════════════════════
-- 1. TOP 10 GAINERS — highest price momentum over last 30 days
-- ══════════════════════════════════════════════════════════════════════

SELECT
    ticker,
    company_name,
    sector,
    close,
    ROUND(price_momentum_20d * 100, 2)  AS momentum_20d_pct,
    ROUND(price_momentum_7d  * 100, 2)  AS momentum_7d_pct,
    ROUND(drawdown           * 100, 2)  AS current_drawdown_pct
FROM
    financial_market_db.vw_latest_snapshot
WHERE
    price_momentum_20d IS NOT NULL
ORDER BY
    price_momentum_20d DESC
LIMIT 10;

-- ══════════════════════════════════════════════════════════════════════
-- 2. TOP 10 MOST VOLATILE STOCKS — highest annualised 20-day volatility
-- ══════════════════════════════════════════════════════════════════════

SELECT
    ticker,
    company_name,
    sector,
    ROUND(volatility_20d * 100, 2)     AS volatility_20d_annualised_pct,
    ROUND(price_momentum_20d * 100, 2) AS momentum_20d_pct,
    close
FROM
    financial_market_db.vw_latest_snapshot
WHERE
    volatility_20d IS NOT NULL
ORDER BY
    volatility_20d DESC
LIMIT 10;

-- ══════════════════════════════════════════════════════════════════════
-- 3. MA CROSSOVER — stocks above BOTH 20d and 50d moving averages
-- ══════════════════════════════════════════════════════════════════════

SELECT
    ticker,
    trading_date,
    close,
    ROUND(moving_average_20d, 0) AS ma_20d,
    ROUND(moving_average_50d, 0) AS ma_50d,
    ROUND((close - moving_average_50d) / moving_average_50d * 100, 2) AS pct_above_ma50,
    trend_signal
FROM
    financial_market_db.vw_ma_crossover
WHERE
    trading_date = (SELECT MAX(trading_date) FROM financial_market_db.stock_daily_features)
    AND trend_signal = 'BULLISH'
ORDER BY
    pct_above_ma50 DESC;

-- ══════════════════════════════════════════════════════════════════════
-- 4. SECTOR PERFORMANCE — average return and volatility by sector
--    over the last 30 trading days
-- ══════════════════════════════════════════════════════════════════════

SELECT
    sector,
    ticker_count,
    ROUND(AVG(avg_daily_return)  * 100, 3) AS avg_daily_return_pct,
    ROUND(AVG(avg_volatility)    * 100, 2) AS avg_volatility_pct,
    ROUND(AVG(avg_momentum_20d)  * 100, 2) AS avg_momentum_20d_pct,
    SUM(total_volume)                       AS total_30d_volume
FROM
    financial_market_db.vw_sector_performance
WHERE
    trading_date >= DATE_ADD('day', -30, CURRENT_DATE)
GROUP BY
    sector,
    ticker_count
ORDER BY
    avg_daily_return_pct DESC;

-- ══════════════════════════════════════════════════════════════════════
-- 5. LARGEST DRAWDOWNS — stocks furthest below their all-time high
-- ══════════════════════════════════════════════════════════════════════

SELECT
    ticker,
    company_name,
    sector,
    close,
    ROUND(rolling_max_close, 0)        AS all_time_high,
    ROUND(drawdown * 100, 2)           AS drawdown_pct,
    ROUND(price_momentum_20d * 100, 2) AS momentum_20d_pct
FROM
    financial_market_db.vw_latest_snapshot
WHERE
    drawdown IS NOT NULL
ORDER BY
    drawdown ASC   -- most negative first
LIMIT 10;

-- ══════════════════════════════════════════════════════════════════════
-- 6. ABNORMAL VOLUME EVENTS — volume spikes > 2x previous day
-- ══════════════════════════════════════════════════════════════════════

SELECT
    ticker,
    trading_date,
    company_name,
    sector,
    volume,
    ROUND(volume_change_pct * 100, 1)  AS volume_change_pct,
    close,
    ROUND(daily_return * 100, 2)       AS daily_return_pct
FROM
    financial_market_db.vw_abnormal_volume
WHERE
    trading_date >= DATE_ADD('day', -30, CURRENT_DATE)
    AND volume_change_pct > 1.0   -- >100% increase = more than doubled
ORDER BY
    volume_change_pct DESC
LIMIT 20;

-- ══════════════════════════════════════════════════════════════════════
-- 7. PORTFOLIO CUMULATIVE RETURN — daily portfolio value and return
-- ══════════════════════════════════════════════════════════════════════

SELECT
    trading_date,
    portfolio_id,
    ROUND(portfolio_daily_value / 1e6, 2)   AS portfolio_value_millions_vnd,
    ROUND(portfolio_daily_return * 100, 3)  AS daily_return_pct,
    ROUND(cumulative_return * 100, 2)       AS cumulative_return_pct,
    ROUND(max_drawdown * 100, 2)            AS max_drawdown_pct,
    ROUND(sharpe_ratio, 3)                  AS sharpe_ratio,
    ROUND(portfolio_volatility * 100, 2)    AS volatility_pct
FROM
    financial_market_db.vw_portfolio_summary
ORDER BY
    trading_date DESC
LIMIT 90;

-- ══════════════════════════════════════════════════════════════════════
-- 8. PORTFOLIO MAX DRAWDOWN — worst peak-to-trough period
-- ══════════════════════════════════════════════════════════════════════

SELECT
    trading_date,
    ROUND(portfolio_daily_value / 1e6, 2) AS portfolio_value_millions_vnd,
    ROUND(max_drawdown * 100, 2)          AS max_drawdown_pct,
    ROUND(sharpe_ratio, 3)                AS sharpe_ratio
FROM
    financial_market_db.vw_portfolio_summary
WHERE
    max_drawdown = (
        SELECT MIN(max_drawdown)
        FROM financial_market_db.portfolio_performance
    );

-- ══════════════════════════════════════════════════════════════════════
-- 9. DATA QUALITY SUMMARY — overall pipeline health
-- ══════════════════════════════════════════════════════════════════════

SELECT
    status,
    COUNT(*)                           AS check_count,
    ROUND(AVG(pass_rate) * 100, 1)    AS avg_pass_rate_pct,
    ARRAY_JOIN(ARRAY_AGG(rule), ', ') AS rules
FROM
    financial_market_db.data_quality_report
GROUP BY
    status
ORDER BY
    CASE status WHEN 'FAIL' THEN 1 WHEN 'WARN' THEN 2 ELSE 3 END;

-- ══════════════════════════════════════════════════════════════════════
-- 10. ROLLING SHARPE RATIO — 30-day window per ticker
--     (useful baseline before SageMaker ML extension)
-- ══════════════════════════════════════════════════════════════════════

WITH daily_stats AS (
    SELECT
        ticker,
        trading_date,
        daily_return,
        AVG(daily_return) OVER (
            PARTITION BY ticker
            ORDER BY trading_date
            ROWS BETWEEN 29 PRECEDING AND CURRENT ROW
        ) AS avg_30d_return,
        STDDEV(daily_return) OVER (
            PARTITION BY ticker
            ORDER BY trading_date
            ROWS BETWEEN 29 PRECEDING AND CURRENT ROW
        ) AS std_30d_return
    FROM financial_market_db.stock_daily_features
    WHERE daily_return IS NOT NULL
)
SELECT
    ticker,
    trading_date,
    ROUND(
        (avg_30d_return - (0.045 / 252)) / NULLIF(std_30d_return, 0) * SQRT(252),
        3
    ) AS sharpe_30d
FROM daily_stats
WHERE trading_date = (SELECT MAX(trading_date) FROM financial_market_db.stock_daily_features)
ORDER BY sharpe_30d DESC;
