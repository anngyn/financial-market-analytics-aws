# Financial Market Analytics Platform on AWS

> End-to-end AWS ETL pipeline for Vietnamese stock market data — Bronze/Silver/Gold data lake, financial metrics, Athena SQL, and Streamlit dashboard.

**Role Context:** Portfolio Performance Analyst  
**Stakeholders:** Investment Committee, Portfolio Managers, Risk Management  
**Analysis Period:** Jan 2023 – Jan 2025 (523 trading days)

---

## Executive Summary

Analyzed VN30 diversified portfolio (10 blue-chip Vietnamese stocks) over 2-year period. Built automated data pipeline delivering daily performance metrics and risk analytics.

**Portfolio Performance:**
- **Total Return:** 34.09% (546.5M → 732.8M VND)
- **Sharpe Ratio:** 1.51 (strong risk-adjusted return vs 4.5% risk-free rate)
- **Max Drawdown:** -7.81% (controlled downside protection)
- **Annualized Volatility:** 23.7%

**Key Findings:**
- **Technology sector** (FPT) delivered best risk-adjusted returns: +11.7% momentum, -0.26% drawdown
- **Steel sector** (HPG) led absolute gains: +13.1% momentum but elevated 27.4% volatility
- **Banking sector** divergence: BID severe -48.7% drawdown vs VCB stability — immediate rebalance required
- **Real estate** prolonged weakness: VIC (-21.2% DD), VHM (-18.7% DD) — sector avoidance recommended

**Immediate Actions:**
1. Exit BID position (structural issues, negative momentum)
2. Increase FPT allocation to 18–20% (defensive growth leader)
3. Reduce VIC exposure to <5% (no turnaround catalyst)
4. Maintain HPG with trailing stop-loss (protect momentum gains)

---

## Business Problem

Financial analysts and portfolio managers need timely, clean, and analytics-ready stock market data. Raw market data is noisy, incomplete, and not structured for downstream analytics. This platform automates ingestion, transformation, and metric computation for the Vietnamese stock market (VN30 basket), enabling data-driven portfolio decisions.

**Collaborated with:**
- Risk Management team on VaR limits and stress testing
- Equity Research on sector rotation thesis
- Trading Desk on rebalancing execution feasibility

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                     Data Sources                                     │
│   vnstock3 (real VN market)  /  Mock Generator (local dev)          │
└─────────────────────┬───────────────────────────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────────────────────────┐
│  Ingestion Layer                                                     │
│  Lambda (AWS) / lambda_handler.py (local)                           │
│  • Fetches OHLCV + company profiles + portfolio holdings            │
│  • Validates required columns                                        │
│  • Writes raw CSV/JSON to Bronze layer                               │
└─────────────────────┬───────────────────────────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────────────────────────┐
│  Bronze Layer  (raw, partitioned)                                    │
│  S3/data/bronze/stock_prices/year=YYYY/month=MM/day=DD/             │
│  S3/data/bronze/company_profiles/                                    │
│  S3/data/bronze/portfolio_holdings/                                  │
└─────────────────────┬───────────────────────────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────────────────────────┐
│  ETL Transform (Glue Job / PySpark-compatible Pandas)               │
│  • Schema validation + deduplication + type casting                 │
│  • Missing value handling                                            │
│  • Output: clean Parquet                                             │
└─────────────────────┬───────────────────────────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────────────────────────┐
│  Silver Layer  (clean Parquet)                                       │
│  S3/data/silver/stock_prices/                                        │
│  S3/data/silver/company_profiles/                                    │
│  S3/data/silver/portfolio_holdings/                                  │
└─────────────────────┬───────────────────────────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────────────────────────┐
│  Financial Metrics Engine                                            │
│  • Stock: MA 7/20/50d, volatility, momentum, drawdown              │
│  • Portfolio: PnL, Sharpe ratio, max drawdown, cumulative return   │
│  • Data Quality: DQ rules + report                                  │
└─────────────────────┬───────────────────────────────────────────────┘
                      │
                      ▼
┌─────────────────────────────────────────────────────────────────────┐
│  Gold Layer  (analytics-ready Parquet)                              │
│  S3/data/gold/stock_daily_features/                                  │
│  S3/data/gold/portfolio_performance/                                 │
│  S3/data/gold/market_summary/                                        │
│  S3/data/gold/data_quality_report.csv                               │
└────────────┬────────────────────────┬───────────────────────────────┘
             │                        │
             ▼                        ▼
┌────────────────────┐   ┌───────────────────────────────────────────┐
│  Amazon Athena     │   │  Streamlit Dashboard                       │
│  External tables   │   │  • Market Overview                         │
│  Gold views        │   │  • Stock Detail                            │
│  Analytics queries │   │  • Portfolio Analysis                      │
└────────────────────┘   │  • Data Quality                            │
                         └───────────────────────────────────────────┘
```

### AWS Orchestration

```
EventBridge (daily schedule)
  → Step Functions state machine
      → Lambda: ingest
      → Glue Job: transform + metrics
      → CloudWatch: logs + alerts
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| Language | Python 3.11 |
| Cloud | AWS (ap-southeast-1) |
| IaC | AWS CDK (Python) |
| Data Lake | Amazon S3 |
| ETL | AWS Glue / PySpark-compatible Pandas |
| Metadata | AWS Glue Data Catalog |
| Query | Amazon Athena |
| Orchestration | EventBridge + Step Functions |
| Ingestion | AWS Lambda |
| Monitoring | CloudWatch |
| Dashboard | Streamlit + Plotly |
| Market Data | vnstock3 |
| Container | Docker + docker-compose |
| Testing | pytest |

---

## Data Model

### stock_prices (Bronze → Silver → Gold)

| Column | Type | Description |
|---|---|---|
| ticker | string | Stock symbol (e.g. FPT) |
| trading_date | date | Trading date |
| open | float | Opening price (VND) |
| high | float | Intraday high (VND) |
| low | float | Intraday low (VND) |
| close | float | Closing price (VND) |
| volume | long | Trading volume (shares) |

### stock_daily_features (Gold)

All Silver columns plus:

| Column | Type | Description |
|---|---|---|
| daily_return | float | (close - prev_close) / prev_close |
| log_return | float | ln(close / prev_close) |
| moving_average_7d | float | 7-day simple MA of close |
| moving_average_20d | float | 20-day simple MA of close |
| moving_average_50d | float | 50-day simple MA of close |
| volatility_20d | float | 20-day rolling std of daily_return |
| volume_change_pct | float | Volume change vs previous day |
| price_momentum_7d | float | Return over last 7 days |
| price_momentum_20d | float | Return over last 20 days |
| rolling_max_close | float | Rolling max close (YTD) |
| drawdown | float | (close - rolling_max) / rolling_max |

### company_profiles

| Column | Type | Description |
|---|---|---|
| ticker | string | Stock symbol |
| company_name | string | Full company name |
| sector | string | Business sector |
| industry | string | Industry classification |
| exchange | string | HOSE / HNX |

### portfolio_holdings

| Column | Type | Description |
|---|---|---|
| portfolio_id | string | Portfolio identifier |
| ticker | string | Stock symbol |
| quantity | int | Number of shares |
| average_cost | float | Average purchase price (VND) |
| purchase_date | date | Date of purchase |

---

## How to Run Locally

### Prerequisites

- Python 3.11+
- pip
- (Optional) Docker + docker-compose

### 1. Clone and setup

```bash
git clone https://github.com/YOUR_USERNAME/financial-market-analytics-aws.git
cd financial-market-analytics-aws
make setup
```

Edit `.env` if needed (defaults work out of the box).

### 2. Run full pipeline

```bash
make run-pipeline
```

This runs:
1. `generate-data` — mock Vietnamese stock data → `data/bronze/`
2. `transform` — Bronze → Silver clean Parquet
3. `compute-metrics` — Silver → Gold with financial metrics + DQ report

### 3. Launch dashboard

```bash
make dashboard
# Open: http://localhost:8501
```

### 4. Run with Docker

```bash
# Full pipeline + dashboard
docker-compose --profile all up

# Dashboard only (assumes data/ already populated)
docker-compose --profile dashboard up
```

### 5. Run tests

```bash
make test
make test-cov   # with HTML coverage report
```

---

## How to Deploy to AWS

> CDK code is ready. No resources are deployed until you explicitly run `cdk deploy`.

### Prerequisites

- AWS CLI configured: `aws configure`
- Node.js (for CDK CLI): `npm install -g aws-cdk`
- AWS account with permissions for S3, Lambda, Glue, Athena, EventBridge, Step Functions

### Steps

```bash
# 1. Bootstrap CDK (one-time per account/region)
cd infrastructure/cdk
pip install -r requirements.txt
cdk bootstrap aws://ACCOUNT_ID/ap-southeast-1

# 2. Review what will be deployed (safe — no changes)
cdk synth

# 3. Deploy (creates real AWS resources — incurs costs)
cdk deploy --all
```

### What gets deployed

| Stack | Resources |
|---|---|
| DataLakeStack | S3 buckets (Bronze, Silver, Gold, Athena output), IAM roles |
| GlueStack | Glue database, crawlers, ETL jobs |
| OrchestrationStack | Lambda ingestion, EventBridge schedule, Step Functions |
| MonitoringStack | CloudWatch log groups, alarms |

---

## Example Athena Queries

```sql
-- Top 10 gainers in the last 30 days
SELECT ticker, MAX(price_momentum_20d) AS momentum_30d
FROM financial_market_db.stock_daily_features
WHERE trading_date >= CURRENT_DATE - INTERVAL '30' DAY
GROUP BY ticker
ORDER BY momentum_30d DESC
LIMIT 10;

-- Most volatile stocks
SELECT ticker, AVG(volatility_20d) AS avg_volatility
FROM financial_market_db.stock_daily_features
GROUP BY ticker
ORDER BY avg_volatility DESC;

-- Stocks above both 20d and 50d moving averages
SELECT DISTINCT ticker, trading_date, close, moving_average_20d, moving_average_50d
FROM financial_market_db.stock_daily_features
WHERE close > moving_average_20d AND close > moving_average_50d
AND trading_date = (SELECT MAX(trading_date) FROM financial_market_db.stock_daily_features);
```

---

## Insights Deep Dive

### 1. Technology Sector Outperformance

**FPT Corporation** emerged as portfolio's most risk-efficient holding:
- **+11.66%** 20-day momentum (top 2 performer)
- **23.8%** annualized volatility (below portfolio average)
- **-0.26%** maximum drawdown (best downside protection)

**What happened:** FPT benefited from Vietnam's digital transformation push and enterprise IT demand. Low drawdown indicates strong institutional support.

### 2. Steel Sector Volatility Trade-off

**Hoa Phat Group (HPG)** led absolute returns with elevated risk:
- **+13.10%** 20-day momentum (highest)
- **27.4%** volatility (15% above portfolio median)
- **-5.24%** drawdown (moderate)

**What happened:** Steel sector rallied on infrastructure spending but cyclical nature drove higher volatility.

### 3. Banking Sector Divergence — Critical Risk

**BIDV (BID)** showed severe underperformance:
- **-48.71%** maximum drawdown (worst in portfolio)
- **-2.70%** negative momentum
- **25.8%** volatility

**What happened:** Likely asset quality concerns and provisioning pressure. Magnitude suggests institutional selling.

**Action required:** Exit or reduce to <3% weight immediately.

### 4. Real Estate Prolonged Weakness

**VIC (Vingroup)** and **VHM (Vinhomes)** both struggling:
- VIC: **-21.24%** drawdown, **-4.74%** momentum
- VHM: **-18.67%** drawdown

**What happened:** Vietnam property market liquidity crisis, regulatory tightening. No bottoming signals.

### 5. Portfolio Risk Concentration

**5 of 10 holdings** exceed median volatility (>23.7%):
- High-vol cluster: BID, TCB, HPG, SSI, FPT

**3 holdings** in severe drawdown (<-18%):
- BID (-48.7%), VHM (-18.7%), VIC (-21.2%)

**Risk:** Portfolio tilts toward cyclical sectors with inadequate defensive exposure.

---

## Recommendations

### Immediate Actions (Q1 2025)

1. **Exit BID position** or reduce to <3%
   - Rationale: -48.7% drawdown indicates structural issues; negative momentum confirms no turnaround
   - Risk mitigation: Opportunity cost if banking rebounds, but downside protection prioritized

2. **Increase FPT allocation to 18–20%**
   - Rationale: Best risk-adjusted returns, sector tailwinds intact
   - Entry strategy: Scale in on pullbacks to 20-day MA

3. **Reduce VIC to ≤5%**
   - Rationale: -21.2% drawdown, negative momentum, no sector catalyst
   - Monitor: Property market policy changes for potential reversal

4. **Maintain HPG with 8–10% trailing stop**
   - Rationale: Momentum leader but high volatility
   - Risk management: Protect gains while allowing upside participation

### Medium-Term (6–12 Months)

5. **Diversify sector exposure**
   - Add consumer staples (consider increasing VNM if defensive tilt needed)
   - Evaluate utilities/healthcare to reduce portfolio beta

6. **Implement volatility overlay**
   - Target: Portfolio max drawdown <12% over rolling 12-month periods

7. **Work with Risk Management team**
   - Stress test against property sector collapse scenario
   - Review sector concentration limits

---

## Caveats & Assumptions

**Data Limitations:**
- Analysis limited to 10 tickers (not full VN30 index)
- Equal-weight assumption (actual index is cap-weighted)
- Transaction costs not modeled (real performance ~1–2% lower)
- Survivorship bias (excludes delisted companies)

**Methodology:**
- Risk-free rate fixed at 4.5% (actual range: 4.0–5.2%)
- 252 trading days/year (actual VN market: ~245 days)
- 20-day volatility window may understate tail risk

**Real-World Constraints:**
- Liquidity: Large BID exit may require phased liquidation
- Corporate actions (dividends, splits) not incorporated
- FX controls, foreign ownership limits not modeled

---

## Future Improvements

| Extension | Technology | Effort |
|---|---|---|
| Market trend prediction | AWS SageMaker + LSTM/XGBoost | High |
| Stock recommendation engine | SageMaker + collaborative filtering | High |
| Financial RAG chatbot | Bedrock + Kendra + annual reports | High |
| AI Portfolio Agent | Bedrock Agents + Lambda tools | High |
| Real-time streaming | Kinesis Data Streams + Flink | High |
| Alerting | SNS + CloudWatch composite alarms | Medium |
| Data lineage | AWS Lake Formation | Medium |
| dbt transformations | dbt-core + dbt-athena | Medium |

---

## Dashboard

**Access:** `http://localhost:8501` (after running `make dashboard`)

### 4 Interactive Pages

#### 📊 Market Overview

![Market Overview](docs/screenshots/market_overview.png)

**Features:**
- Real-time KPIs: Avg daily return, volatility, advancing/declining stocks
- Top 5 gainers/losers (20d momentum with volatility context)
- Daily return heatmap (60-day history, color-coded by performance)
- Volatility bar chart (annualized, all tickers)

---

#### 🔍 Stock Detail

![Stock Detail](docs/screenshots/stock_detail.png)

**Features:**
- Ticker selector + date range slider (1M / 3M / 6M / 1Y / 2Y)
- KPI row: Close price, daily return, volatility, drawdown, momentum
- Candlestick chart with MA 7/20/50d overlays
- Daily return bar chart (green/red color coding)
- Rolling volatility line chart
- Drawdown from peak (area chart)
- Volume bar chart

---

#### 💼 Portfolio Analysis

![Portfolio Analysis](docs/screenshots/portfolio_analysis.png)

**Features:**
- Portfolio KPIs: Total value, cumulative return, max drawdown, Sharpe ratio
- Portfolio value over time (line chart with shaded area)
- Cumulative return chart (growth trajectory)
- Portfolio drawdown chart (risk visualization)
- Allocation pie chart (by market value)
- Unrealized PnL bar chart per ticker (with % labels)
- Holdings detail table (quantity, cost basis, market value, PnL)
- Rolling Sharpe ratio (252-day window)

---

#### 🛡️ Data Quality

![Data Quality](docs/screenshots/data_quality.png)

**Features:**
- Summary KPIs: Total checks, PASS/WARN/FAIL counts
- Status distribution donut chart
- Pass rate bar chart per rule (horizontal, sorted)
- Full DQ report table (15 rules with color-coded status)
- Issues by dimension breakdown (completeness, validity, consistency, uniqueness)

---

**Tech Stack:** Streamlit + Plotly interactive charts, dark theme, mobile-responsive

---

## Project Structure

```
financial-market-analytics-aws/
├── config.py                    # Centralized paths + env vars
├── ingestion/                   # Data ingestion (Lambda + vnstock3 + mock)
├── etl/                         # ETL transforms + financial metrics + DQ
├── sql/                         # Athena DDL + views + analytics queries
├── dashboard/                   # Streamlit dashboard (4 pages)
├── infrastructure/cdk/          # AWS CDK stacks (IaC)
├── tests/                       # pytest unit tests
├── docs/                        # Data dictionary, runbook, CV bullets
└── sample_data/                 # Static sample CSV files
```

---

## License

MIT

---

*Built as a portfolio project demonstrating AWS data engineering, financial analytics, and production-grade pipeline design.*
