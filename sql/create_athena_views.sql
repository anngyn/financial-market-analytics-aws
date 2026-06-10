-- create_athena_views.sql
-- Creates Athena views on top of Gold external tables.
-- Views join stock features with company profiles for sector-enriched analytics.
-- Run after create_external_tables.sql.

-- ── View: enriched stock features (joined with sector metadata) ────────

CREATE OR REPLACE VIEW financial_market_db.vw_stock_features_enriched AS
SELECT
    f.ticker,
    f.trading_date,
    f.open,
    f.high,
    f.low,
    f.close,
    f.volume,
    f.daily_return,
    f.log_return,
    f.moving_average_7d,
    f.moving_average_20d,
    f.moving_average_50d,
    f.volatility_20d,
    f.volume_change_pct,
    f.price_momentum_7d,
    f.price_momentum_20d,
    f.rolling_max_close,
    f.drawdown,
    c.company_name,
    c.sector,
    c.industry,
    c.exchange,
    -- Derived signal flags
    CASE WHEN f.close > f.moving_average_20d THEN 1 ELSE 0 END AS above_ma20,
    CASE WHEN f.close > f.moving_average_50d THEN 1 ELSE 0 END AS above_ma50,
    CASE WHEN f.volume_change_pct > 1.0     THEN 1 ELSE 0 END AS abnormal_volume
FROM
    financial_market_db.stock_daily_features f
LEFT JOIN
    financial_market_db.silver_company_profiles c
    ON f.ticker = c.ticker;

-- ── View: latest snapshot per ticker ──────────────────────────────────

CREATE OR REPLACE VIEW financial_market_db.vw_latest_snapshot AS
SELECT *
FROM financial_market_db.vw_stock_features_enriched
WHERE trading_date = (
    SELECT MAX(trading_date)
    FROM financial_market_db.stock_daily_features
);

-- ── View: sector daily performance ────────────────────────────────────

CREATE OR REPLACE VIEW financial_market_db.vw_sector_performance AS
SELECT
    trading_date,
    sector,
    COUNT(DISTINCT ticker)              AS ticker_count,
    AVG(daily_return)                   AS avg_daily_return,
    AVG(volatility_20d)                 AS avg_volatility,
    AVG(price_momentum_20d)             AS avg_momentum_20d,
    SUM(volume)                         AS total_volume
FROM
    financial_market_db.vw_stock_features_enriched
WHERE
    sector IS NOT NULL
    AND daily_return IS NOT NULL
GROUP BY
    trading_date,
    sector;

-- ── View: MA crossover signals ─────────────────────────────────────────

CREATE OR REPLACE VIEW financial_market_db.vw_ma_crossover AS
SELECT
    ticker,
    trading_date,
    close,
    moving_average_20d,
    moving_average_50d,
    above_ma20,
    above_ma50,
    CASE
        WHEN above_ma20 = 1 AND above_ma50 = 1 THEN 'BULLISH'
        WHEN above_ma20 = 0 AND above_ma50 = 0 THEN 'BEARISH'
        ELSE 'MIXED'
    END AS trend_signal
FROM
    financial_market_db.vw_stock_features_enriched
WHERE
    moving_average_20d IS NOT NULL
    AND moving_average_50d IS NOT NULL;

-- ── View: abnormal volume events ───────────────────────────────────────

CREATE OR REPLACE VIEW financial_market_db.vw_abnormal_volume AS
SELECT
    ticker,
    trading_date,
    volume,
    volume_change_pct,
    close,
    daily_return,
    company_name,
    sector
FROM
    financial_market_db.vw_stock_features_enriched
WHERE
    abnormal_volume = 1
ORDER BY
    volume_change_pct DESC;

-- ── View: portfolio performance with cumulative metrics ────────────────

CREATE OR REPLACE VIEW financial_market_db.vw_portfolio_summary AS
SELECT
    trading_date,
    portfolio_id,
    portfolio_daily_value,
    portfolio_daily_return,
    cumulative_return,
    max_drawdown,
    portfolio_volatility,
    sharpe_ratio,
    ROUND(cumulative_return * 100, 2)    AS cumulative_return_pct,
    ROUND(max_drawdown * 100, 2)         AS max_drawdown_pct,
    ROUND(portfolio_volatility * 100, 2) AS volatility_pct
FROM
    financial_market_db.portfolio_performance
ORDER BY
    trading_date;
