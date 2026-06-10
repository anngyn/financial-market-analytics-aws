-- create_external_tables.sql
-- Creates Athena external tables pointing to Gold layer Parquet files in S3.
-- Run once after CDK deployment or whenever S3 paths change.
-- Replace ${S3_BUCKET} with actual bucket name before executing.

-- ── Database ───────────────────────────────────────────────────────────

CREATE DATABASE IF NOT EXISTS financial_market_db
COMMENT 'Vietnamese stock market analytics — VN30 basket';

-- ── Silver: stock_prices ───────────────────────────────────────────────

CREATE EXTERNAL TABLE IF NOT EXISTS financial_market_db.silver_stock_prices (
    ticker          STRING,
    trading_date    STRING,
    open            DOUBLE,
    high            DOUBLE,
    low             DOUBLE,
    close           DOUBLE,
    volume          BIGINT
)
PARTITIONED BY (ticker_partition STRING)
STORED AS PARQUET
LOCATION 's3://${S3_BUCKET}/silver/stock_prices/'
TBLPROPERTIES (
    'parquet.compress' = 'SNAPPY',
    'classification'   = 'parquet'
);

MSCK REPAIR TABLE financial_market_db.silver_stock_prices;

-- ── Silver: company_profiles ───────────────────────────────────────────

CREATE EXTERNAL TABLE IF NOT EXISTS financial_market_db.silver_company_profiles (
    ticker          STRING,
    company_name    STRING,
    sector          STRING,
    industry        STRING,
    exchange        STRING
)
STORED AS PARQUET
LOCATION 's3://${S3_BUCKET}/silver/company_profiles/'
TBLPROPERTIES ('parquet.compress' = 'SNAPPY');

-- ── Silver: portfolio_holdings ─────────────────────────────────────────

CREATE EXTERNAL TABLE IF NOT EXISTS financial_market_db.silver_portfolio_holdings (
    portfolio_id    STRING,
    ticker          STRING,
    quantity        BIGINT,
    average_cost    DOUBLE,
    purchase_date   STRING
)
STORED AS PARQUET
LOCATION 's3://${S3_BUCKET}/silver/portfolio_holdings/'
TBLPROPERTIES ('parquet.compress' = 'SNAPPY');

-- ── Gold: stock_daily_features ─────────────────────────────────────────

CREATE EXTERNAL TABLE IF NOT EXISTS financial_market_db.stock_daily_features (
    ticker                  STRING,
    trading_date            STRING,
    open                    DOUBLE,
    high                    DOUBLE,
    low                     DOUBLE,
    close                   DOUBLE,
    volume                  BIGINT,
    daily_return            DOUBLE,
    log_return              DOUBLE,
    moving_average_7d       DOUBLE,
    moving_average_20d      DOUBLE,
    moving_average_50d      DOUBLE,
    volatility_20d          DOUBLE,
    volume_change_pct       DOUBLE,
    price_momentum_7d       DOUBLE,
    price_momentum_20d      DOUBLE,
    rolling_max_close       DOUBLE,
    drawdown                DOUBLE
)
PARTITIONED BY (ticker_partition STRING)
STORED AS PARQUET
LOCATION 's3://${S3_BUCKET}/gold/stock_daily_features/'
TBLPROPERTIES (
    'parquet.compress' = 'SNAPPY',
    'classification'   = 'parquet'
);

MSCK REPAIR TABLE financial_market_db.stock_daily_features;

-- ── Gold: portfolio_performance ────────────────────────────────────────

CREATE EXTERNAL TABLE IF NOT EXISTS financial_market_db.portfolio_performance (
    trading_date            STRING,
    portfolio_daily_value   DOUBLE,
    total_cost_basis        DOUBLE,
    portfolio_daily_return  DOUBLE,
    cumulative_return       DOUBLE,
    rolling_max_value       DOUBLE,
    max_drawdown            DOUBLE,
    portfolio_volatility    DOUBLE,
    sharpe_ratio            DOUBLE,
    portfolio_id            STRING
)
STORED AS PARQUET
LOCATION 's3://${S3_BUCKET}/gold/portfolio_performance/'
TBLPROPERTIES ('parquet.compress' = 'SNAPPY');

-- ── Gold: market_summary ───────────────────────────────────────────────

CREATE EXTERNAL TABLE IF NOT EXISTS financial_market_db.market_summary (
    ticker              STRING,
    snapshot_date       STRING,
    close               DOUBLE,
    moving_average_20d  DOUBLE,
    moving_average_50d  DOUBLE,
    volatility_20d      DOUBLE,
    drawdown            DOUBLE,
    price_momentum_7d   DOUBLE,
    price_momentum_20d  DOUBLE,
    volume              BIGINT,
    volume_change_pct   DOUBLE
)
STORED AS PARQUET
LOCATION 's3://${S3_BUCKET}/gold/market_summary/'
TBLPROPERTIES ('parquet.compress' = 'SNAPPY');

-- ── Gold: data_quality_report ──────────────────────────────────────────

CREATE EXTERNAL TABLE IF NOT EXISTS financial_market_db.data_quality_report (
    rule            STRING,
    dimension       STRING,
    column          STRING,
    rows_checked    BIGINT,
    rows_passed     BIGINT,
    rows_failed     BIGINT,
    pass_rate       DOUBLE,
    status          STRING,
    details         STRING
)
ROW FORMAT DELIMITED
FIELDS TERMINATED BY ','
LINES TERMINATED BY '\n'
STORED AS TEXTFILE
LOCATION 's3://${S3_BUCKET}/gold/'
TBLPROPERTIES ('skip.header.line.count' = '1');
