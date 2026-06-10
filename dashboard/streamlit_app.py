"""
streamlit_app.py
Streamlit dashboard for the Financial Market Analytics Platform.
4 pages: Market Overview, Stock Detail, Portfolio Analysis, Data Quality.
Reads Gold Parquet files from local data/ folder (LOCAL_MODE=true).
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# Allow imports from project root
sys.path.insert(0, str(Path(__file__).parent.parent))
import config  # noqa: E402

# ── Page config ────────────────────────────────────────────────────────
st.set_page_config(
    page_title="VN30 Market Analytics",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Colour palette ─────────────────────────────────────────────────────
GREEN = "#00C853"
RED = "#D50000"
BLUE = "#1565C0"
GOLD = "#F9A825"
BG_DARK = "#0E1117"


# ── Data loaders (cached) ──────────────────────────────────────────────

@st.cache_data(ttl=300)
def load_stock_features() -> pd.DataFrame:
    """Load all Gold stock_daily_features Parquet files."""
    root = Path(config.GOLD_STOCK_FEATURES)
    files = list(root.rglob("*.parquet"))
    if not files:
        return pd.DataFrame()
    df = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
    df["trading_date"] = pd.to_datetime(df["trading_date"])
    df = df.sort_values(["ticker", "trading_date"]).reset_index(drop=True)
    return df


@st.cache_data(ttl=300)
def load_portfolio_performance() -> pd.DataFrame:
    """Load Gold portfolio_performance Parquet."""
    p = Path(config.GOLD_PORTFOLIO_PERFORMANCE) / "data.parquet"
    if not p.exists():
        return pd.DataFrame()
    df = pd.read_parquet(p)
    df["trading_date"] = pd.to_datetime(df["trading_date"])
    return df.sort_values("trading_date").reset_index(drop=True)


@st.cache_data(ttl=300)
def load_market_summary() -> pd.DataFrame:
    """Load Gold market_summary Parquet."""
    p = Path(config.GOLD_MARKET_SUMMARY) / "data.parquet"
    if not p.exists():
        return pd.DataFrame()
    return pd.read_parquet(p)


@st.cache_data(ttl=300)
def load_dq_report() -> pd.DataFrame:
    """Load Gold data quality report CSV."""
    p = Path(config.GOLD_DQ_REPORT)
    if not p.exists():
        return pd.DataFrame()
    return pd.read_csv(p)


@st.cache_data(ttl=300)
def load_holdings() -> pd.DataFrame:
    """Load Silver portfolio holdings Parquet."""
    p = Path(config.SILVER_PORTFOLIO_HOLDINGS) / "portfolio_holdings.parquet"
    if not p.exists():
        return pd.DataFrame()
    return pd.read_parquet(p)


# ── Shared helpers ─────────────────────────────────────────────────────

def fmt_vnd(value: float) -> str:
    """Format number as VND with B/M/K suffix."""
    if abs(value) >= 1e9:
        return f"{value/1e9:.1f}B ₫"
    if abs(value) >= 1e6:
        return f"{value/1e6:.1f}M ₫"
    if abs(value) >= 1e3:
        return f"{value/1e3:.1f}K ₫"
    return f"{value:.0f} ₫"


def fmt_pct(value: float) -> str:
    return f"{value*100:+.2f}%"


def color_pct(value: float) -> str:
    return GREEN if value >= 0 else RED


def no_data_warning(label: str = "Gold data") -> None:
    st.warning(
        f"⚠️ {label} not found. Run the pipeline first:\n```\nmake run-pipeline\n```",
        icon="⚠️",
    )


# ══════════════════════════════════════════════════════════════════════
# PAGE 1 — Market Overview
# ══════════════════════════════════════════════════════════════════════

def page_market_overview() -> None:
    st.title("📊 Market Overview")
    st.caption("VN30 basket — latest snapshot")

    summary = load_market_summary()
    stock_df = load_stock_features()

    if summary.empty or stock_df.empty:
        no_data_warning()
        return

    # ── KPI row ────────────────────────────────────────────────────────
    latest = stock_df[stock_df["trading_date"] == stock_df["trading_date"].max()]
    avg_return = latest["daily_return"].mean()
    avg_vol = latest["volatility_20d"].mean()
    advancing = (latest["daily_return"] > 0).sum()
    declining = (latest["daily_return"] < 0).sum()

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Avg Daily Return", fmt_pct(avg_return), delta=fmt_pct(avg_return))
    c2.metric("Avg Volatility (20d)", f"{avg_vol*100:.1f}%")
    c3.metric("Advancing", f"{advancing} stocks", delta=f"+{advancing}")
    c4.metric("Declining", f"{declining} stocks", delta=f"-{declining}", delta_color="inverse")

    st.divider()

    # ── Top gainers & losers ───────────────────────────────────────────
    col_left, col_right = st.columns(2)

    with col_left:
        st.subheader("🚀 Top Gainers (20d Momentum)")
        gainers = summary.nlargest(5, "price_momentum_20d")[
            ["ticker", "close", "price_momentum_20d", "volatility_20d"]
        ].copy()
        gainers["momentum"] = gainers["price_momentum_20d"].map(fmt_pct)
        gainers["volatility"] = gainers["volatility_20d"].map(lambda x: f"{x*100:.1f}%")
        gainers["close"] = gainers["close"].map(lambda x: f"{x:,.0f} ₫")
        st.dataframe(
            gainers[["ticker", "close", "momentum", "volatility"]].rename(
                columns={"price_momentum_20d": "momentum_20d", "volatility_20d": "vol_20d"}
            ),
            hide_index=True,
            use_container_width=True,
        )

    with col_right:
        st.subheader("📉 Top Losers (20d Momentum)")
        losers = summary.nsmallest(5, "price_momentum_20d")[
            ["ticker", "close", "price_momentum_20d", "volatility_20d"]
        ].copy()
        losers["momentum"] = losers["price_momentum_20d"].map(fmt_pct)
        losers["volatility"] = losers["volatility_20d"].map(lambda x: f"{x*100:.1f}%")
        losers["close"] = losers["close"].map(lambda x: f"{x:,.0f} ₫")
        st.dataframe(
            losers[["ticker", "close", "momentum", "volatility"]],
            hide_index=True,
            use_container_width=True,
        )

    st.divider()

    # ── Price trend heatmap ────────────────────────────────────────────
    st.subheader("📅 Daily Return Heatmap (last 60 days)")
    last_60 = stock_df[stock_df["trading_date"] >= stock_df["trading_date"].max() - pd.Timedelta(days=90)]
    pivot = last_60.pivot_table(index="ticker", columns="trading_date", values="daily_return")
    pivot.columns = [d.strftime("%m-%d") for d in pivot.columns]

    fig_heat = px.imshow(
        pivot * 100,
        color_continuous_scale="RdYlGn",
        color_continuous_midpoint=0,
        labels={"color": "Daily Return (%)"},
        aspect="auto",
        title="Daily Return % by Ticker and Date",
    )
    fig_heat.update_layout(height=400, paper_bgcolor=BG_DARK, plot_bgcolor=BG_DARK)
    st.plotly_chart(fig_heat, use_container_width=True)

    # ── Volatility bar chart ───────────────────────────────────────────
    st.subheader("⚡ 20-Day Annualised Volatility")
    vol_df = summary[["ticker", "volatility_20d"]].dropna().sort_values("volatility_20d", ascending=False)
    fig_vol = px.bar(
        vol_df,
        x="ticker",
        y=vol_df["volatility_20d"] * 100,
        color=vol_df["volatility_20d"] * 100,
        color_continuous_scale="Reds",
        labels={"y": "Volatility (%)", "x": "Ticker"},
        title="Annualised Volatility by Ticker",
    )
    fig_vol.update_layout(showlegend=False, paper_bgcolor=BG_DARK, plot_bgcolor=BG_DARK)
    st.plotly_chart(fig_vol, use_container_width=True)


# ══════════════════════════════════════════════════════════════════════
# PAGE 2 — Stock Detail
# ══════════════════════════════════════════════════════════════════════

def page_stock_detail() -> None:
    st.title("🔍 Stock Detail")

    stock_df = load_stock_features()
    if stock_df.empty:
        no_data_warning()
        return

    tickers = sorted(stock_df["ticker"].unique().tolist())

    col1, col2 = st.columns([2, 3])
    with col1:
        ticker = st.selectbox("Select Ticker", tickers, index=0)
    with col2:
        date_range = st.select_slider(
            "Date Range",
            options=["1M", "3M", "6M", "1Y", "2Y"],
            value="6M",
        )

    days_map = {"1M": 30, "3M": 90, "6M": 180, "1Y": 365, "2Y": 730}
    cutoff = stock_df["trading_date"].max() - pd.Timedelta(days=days_map[date_range])
    df = stock_df[(stock_df["ticker"] == ticker) & (stock_df["trading_date"] >= cutoff)].copy()

    if df.empty:
        st.warning(f"No data for {ticker}")
        return

    latest = df.iloc[-1]

    # ── KPIs ───────────────────────────────────────────────────────────
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Close", f"{latest['close']:,.0f} ₫")
    k2.metric("Daily Return", fmt_pct(latest["daily_return"]) if pd.notna(latest["daily_return"]) else "—")
    k3.metric("Volatility 20d", f"{latest['volatility_20d']*100:.1f}%" if pd.notna(latest["volatility_20d"]) else "—")
    k4.metric("Drawdown", fmt_pct(latest["drawdown"]) if pd.notna(latest["drawdown"]) else "—")
    k5.metric("Momentum 20d", fmt_pct(latest["price_momentum_20d"]) if pd.notna(latest["price_momentum_20d"]) else "—")

    st.divider()

    # ── Candlestick + MA overlay ───────────────────────────────────────
    st.subheader(f"{ticker} — Price & Moving Averages")

    fig_price = go.Figure()
    fig_price.add_trace(go.Candlestick(
        x=df["trading_date"],
        open=df["open"], high=df["high"],
        low=df["low"], close=df["close"],
        name="OHLCV",
        increasing_line_color=GREEN,
        decreasing_line_color=RED,
    ))

    ma_styles = {
        "moving_average_7d":  ("MA 7d",  "#FFD54F", "dot"),
        "moving_average_20d": ("MA 20d", "#42A5F5", "solid"),
        "moving_average_50d": ("MA 50d", "#EF5350", "dash"),
    }
    for col, (name, colour, dash) in ma_styles.items():
        if col in df.columns:
            fig_price.add_trace(go.Scatter(
                x=df["trading_date"], y=df[col],
                name=name, line=dict(color=colour, width=1.5, dash=dash),
            ))

    fig_price.update_layout(
        height=450, xaxis_rangeslider_visible=False,
        paper_bgcolor=BG_DARK, plot_bgcolor=BG_DARK,
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    st.plotly_chart(fig_price, use_container_width=True)

    col_ret, col_vol = st.columns(2)

    # ── Daily return bar chart ─────────────────────────────────────────
    with col_ret:
        st.subheader("Daily Return")
        ret_df = df.dropna(subset=["daily_return"])
        colors = [GREEN if r >= 0 else RED for r in ret_df["daily_return"]]
        fig_ret = go.Figure(go.Bar(
            x=ret_df["trading_date"],
            y=ret_df["daily_return"] * 100,
            marker_color=colors,
            name="Daily Return %",
        ))
        fig_ret.update_layout(
            height=280, yaxis_title="Return (%)",
            paper_bgcolor=BG_DARK, plot_bgcolor=BG_DARK,
        )
        st.plotly_chart(fig_ret, use_container_width=True)

    # ── Volatility line chart ──────────────────────────────────────────
    with col_vol:
        st.subheader("Rolling Volatility (20d)")
        vol_df_t = df.dropna(subset=["volatility_20d"])
        fig_v = go.Figure(go.Scatter(
            x=vol_df_t["trading_date"],
            y=vol_df_t["volatility_20d"] * 100,
            fill="tozeroy",
            line=dict(color=GOLD, width=1.5),
            name="Volatility %",
        ))
        fig_v.update_layout(
            height=280, yaxis_title="Volatility (%)",
            paper_bgcolor=BG_DARK, plot_bgcolor=BG_DARK,
        )
        st.plotly_chart(fig_v, use_container_width=True)

    # ── Drawdown chart ─────────────────────────────────────────────────
    st.subheader("Drawdown from Rolling Peak")
    dd_df = df.dropna(subset=["drawdown"])
    fig_dd = go.Figure()
    fig_dd.add_trace(go.Scatter(
        x=dd_df["trading_date"], y=dd_df["drawdown"] * 100,
        fill="tozeroy", fillcolor="rgba(213,0,0,0.2)",
        line=dict(color=RED, width=1.5), name="Drawdown %",
    ))
    fig_dd.add_hline(y=0, line_dash="dot", line_color="grey")
    fig_dd.update_layout(
        height=250, yaxis_title="Drawdown (%)",
        paper_bgcolor=BG_DARK, plot_bgcolor=BG_DARK,
    )
    st.plotly_chart(fig_dd, use_container_width=True)

    # ── Volume chart ───────────────────────────────────────────────────
    st.subheader("Volume")
    fig_vol2 = go.Figure(go.Bar(
        x=df["trading_date"], y=df["volume"],
        marker_color=BLUE, name="Volume",
    ))
    fig_vol2.update_layout(
        height=220, yaxis_title="Volume (shares)",
        paper_bgcolor=BG_DARK, plot_bgcolor=BG_DARK,
    )
    st.plotly_chart(fig_vol2, use_container_width=True)


# ══════════════════════════════════════════════════════════════════════
# PAGE 3 — Portfolio Analysis
# ══════════════════════════════════════════════════════════════════════

def page_portfolio_analysis() -> None:
    st.title("💼 Portfolio Analysis")
    st.caption(f"Portfolio: {config.PORTFOLIO_ID}")

    perf = load_portfolio_performance()
    holdings = load_holdings()
    stock_df = load_stock_features()

    if perf.empty:
        no_data_warning("Portfolio performance data")
        return

    latest_perf = perf.iloc[-1]

    # ── Portfolio KPIs ─────────────────────────────────────────────────
    k1, k2, k3, k4 = st.columns(4)
    k1.metric(
        "Portfolio Value",
        fmt_vnd(latest_perf["portfolio_daily_value"]),
    )
    k2.metric(
        "Cumulative Return",
        fmt_pct(latest_perf["cumulative_return"]),
        delta=fmt_pct(latest_perf["cumulative_return"]),
    )
    k3.metric(
        "Max Drawdown",
        fmt_pct(latest_perf["max_drawdown"]),
        delta=fmt_pct(latest_perf["max_drawdown"]),
        delta_color="inverse",
    )
    sharpe = latest_perf.get("sharpe_ratio", np.nan)
    k4.metric(
        "Sharpe Ratio (252d)",
        f"{sharpe:.2f}" if pd.notna(sharpe) else "—",
    )

    st.divider()

    # ── Portfolio value over time ──────────────────────────────────────
    st.subheader("Portfolio Value Over Time")
    fig_val = go.Figure()
    fig_val.add_trace(go.Scatter(
        x=perf["trading_date"],
        y=perf["portfolio_daily_value"] / 1e6,
        fill="tozeroy", fillcolor="rgba(21,101,192,0.15)",
        line=dict(color=BLUE, width=2), name="Portfolio Value (M ₫)",
    ))
    fig_val.update_layout(
        height=350, yaxis_title="Value (Million VND)",
        paper_bgcolor=BG_DARK, plot_bgcolor=BG_DARK,
    )
    st.plotly_chart(fig_val, use_container_width=True)

    col_cum, col_dd = st.columns(2)

    # ── Cumulative return ──────────────────────────────────────────────
    with col_cum:
        st.subheader("Cumulative Return")
        fig_cum = go.Figure(go.Scatter(
            x=perf["trading_date"],
            y=perf["cumulative_return"] * 100,
            line=dict(color=GREEN, width=2), name="Cumul. Return %",
            fill="tozeroy", fillcolor="rgba(0,200,83,0.1)",
        ))
        fig_cum.add_hline(y=0, line_dash="dot", line_color="grey")
        fig_cum.update_layout(
            height=300, yaxis_title="Cumulative Return (%)",
            paper_bgcolor=BG_DARK, plot_bgcolor=BG_DARK,
        )
        st.plotly_chart(fig_cum, use_container_width=True)

    # ── Max drawdown ───────────────────────────────────────────────────
    with col_dd:
        st.subheader("Portfolio Drawdown")
        fig_pdd = go.Figure(go.Scatter(
            x=perf["trading_date"],
            y=perf["max_drawdown"] * 100,
            fill="tozeroy", fillcolor="rgba(213,0,0,0.15)",
            line=dict(color=RED, width=1.5), name="Drawdown %",
        ))
        fig_pdd.add_hline(y=0, line_dash="dot", line_color="grey")
        fig_pdd.update_layout(
            height=300, yaxis_title="Drawdown (%)",
            paper_bgcolor=BG_DARK, plot_bgcolor=BG_DARK,
        )
        st.plotly_chart(fig_pdd, use_container_width=True)

    # ── Allocation & PnL per ticker ────────────────────────────────────
    if not holdings.empty and not stock_df.empty:
        st.subheader("Portfolio Allocation & Unrealised PnL")

        latest_prices = (
            stock_df[stock_df["trading_date"] == stock_df["trading_date"].max()]
            [["ticker", "close"]]
        )
        merged = holdings.merge(latest_prices, on="ticker", how="left")
        merged["market_value"] = merged["quantity"] * merged["close"]
        merged["cost_basis"] = merged["quantity"] * merged["average_cost"]
        merged["unrealised_pnl"] = merged["market_value"] - merged["cost_basis"]
        merged["unrealised_pnl_pct"] = merged["unrealised_pnl"] / merged["cost_basis"]

        col_pie, col_bar = st.columns(2)

        with col_pie:
            fig_pie = px.pie(
                merged, names="ticker", values="market_value",
                title="Allocation by Market Value",
                color_discrete_sequence=px.colors.qualitative.Vivid,
            )
            fig_pie.update_layout(
                height=380, paper_bgcolor=BG_DARK,
                legend=dict(orientation="v"),
            )
            st.plotly_chart(fig_pie, use_container_width=True)

        with col_bar:
            colors_pnl = [GREEN if v >= 0 else RED for v in merged["unrealised_pnl"]]
            fig_pnl = go.Figure(go.Bar(
                x=merged["ticker"],
                y=merged["unrealised_pnl"] / 1e6,
                marker_color=colors_pnl,
                text=[f"{v*100:+.1f}%" for v in merged["unrealised_pnl_pct"]],
                textposition="outside",
                name="Unrealised PnL (M ₫)",
            ))
            fig_pnl.update_layout(
                height=380, yaxis_title="Unrealised PnL (M ₫)",
                title="Unrealised PnL by Ticker",
                paper_bgcolor=BG_DARK, plot_bgcolor=BG_DARK,
            )
            st.plotly_chart(fig_pnl, use_container_width=True)

        # Holdings table
        st.subheader("Holdings Detail")
        display = merged[[
            "ticker", "quantity", "average_cost", "close",
            "market_value", "unrealised_pnl", "unrealised_pnl_pct",
        ]].copy()
        display["average_cost"] = display["average_cost"].map(lambda x: f"{x:,.0f} ₫")
        display["close"] = display["close"].map(lambda x: f"{x:,.0f} ₫")
        display["market_value"] = display["market_value"].map(fmt_vnd)
        display["unrealised_pnl"] = display["unrealised_pnl"].map(fmt_vnd)
        display["unrealised_pnl_pct"] = display["unrealised_pnl_pct"].map(fmt_pct)
        st.dataframe(display, hide_index=True, use_container_width=True)

    # ── Sharpe ratio over time ─────────────────────────────────────────
    sharpe_df = perf.dropna(subset=["sharpe_ratio"])
    if not sharpe_df.empty:
        st.subheader("Rolling Sharpe Ratio (252d window)")
        fig_sharpe = go.Figure(go.Scatter(
            x=sharpe_df["trading_date"],
            y=sharpe_df["sharpe_ratio"],
            line=dict(color=GOLD, width=2), name="Sharpe",
        ))
        fig_sharpe.add_hline(y=1.0, line_dash="dash", line_color=GREEN,
                             annotation_text="Sharpe = 1.0")
        fig_sharpe.add_hline(y=0.0, line_dash="dot", line_color="grey")
        fig_sharpe.update_layout(
            height=280, yaxis_title="Sharpe Ratio",
            paper_bgcolor=BG_DARK, plot_bgcolor=BG_DARK,
        )
        st.plotly_chart(fig_sharpe, use_container_width=True)


# ══════════════════════════════════════════════════════════════════════
# PAGE 4 — Data Quality
# ══════════════════════════════════════════════════════════════════════

def page_data_quality() -> None:
    st.title("🛡️ Data Quality")
    st.caption("DQ rules executed on Gold stock_daily_features")

    dq = load_dq_report()
    if dq.empty:
        no_data_warning("Data quality report")
        return

    # ── Summary KPIs ───────────────────────────────────────────────────
    total = len(dq)
    passed = (dq["status"] == "PASS").sum()
    warned = (dq["status"] == "WARN").sum()
    failed = (dq["status"] == "FAIL").sum()

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total Checks", total)
    k2.metric("✅ PASS", passed)
    k3.metric("⚠️ WARN", warned)
    k4.metric("❌ FAIL", failed)

    st.divider()

    # ── Status donut chart ─────────────────────────────────────────────
    col_donut, col_pass = st.columns(2)

    with col_donut:
        status_counts = dq["status"].value_counts().reset_index()
        status_counts.columns = ["status", "count"]
        color_map = {"PASS": GREEN, "WARN": GOLD, "FAIL": RED}
        fig_donut = px.pie(
            status_counts, names="status", values="count",
            color="status", color_discrete_map=color_map,
            hole=0.55, title="Check Status Distribution",
        )
        fig_donut.update_layout(height=320, paper_bgcolor=BG_DARK)
        st.plotly_chart(fig_donut, use_container_width=True)

    with col_pass:
        st.subheader("Pass Rate by Check")
        fig_pr = px.bar(
            dq.sort_values("pass_rate"),
            x="pass_rate",
            y="rule",
            orientation="h",
            color="status",
            color_discrete_map=color_map,
            labels={"pass_rate": "Pass Rate", "rule": "Rule"},
            text=dq.sort_values("pass_rate")["pass_rate"].map(lambda x: f"{x*100:.1f}%"),
        )
        fig_pr.update_layout(
            height=320, xaxis_range=[0, 1],
            paper_bgcolor=BG_DARK, plot_bgcolor=BG_DARK,
        )
        st.plotly_chart(fig_pr, use_container_width=True)

    st.divider()

    # ── Full DQ table ──────────────────────────────────────────────────
    st.subheader("Full DQ Report")

    def _highlight_status(row: pd.Series) -> list[str]:
        colour_map = {"PASS": "background-color:#1B5E20", "WARN": "background-color:#4E342E", "FAIL": "background-color:#B71C1C"}
        bg = colour_map.get(row["status"], "")
        return [bg] * len(row)

    display = dq.copy()
    display["pass_rate"] = display["pass_rate"].map(lambda x: f"{x*100:.1f}%")
    st.dataframe(
        display.style.apply(_highlight_status, axis=1),
        hide_index=True,
        use_container_width=True,
    )

    # ── Dimension breakdown ────────────────────────────────────────────
    st.subheader("Issues by Dimension")
    dim_df = dq.groupby("dimension").agg(
        total_failed=("rows_failed", "sum"),
        checks=("rule", "count"),
    ).reset_index()

    fig_dim = px.bar(
        dim_df.sort_values("total_failed", ascending=False),
        x="dimension", y="total_failed",
        color="dimension",
        title="Total Failed Rows by DQ Dimension",
        labels={"total_failed": "Failed Rows", "dimension": "Dimension"},
    )
    fig_dim.update_layout(
        showlegend=False, paper_bgcolor=BG_DARK, plot_bgcolor=BG_DARK
    )
    st.plotly_chart(fig_dim, use_container_width=True)


# ══════════════════════════════════════════════════════════════════════
# Navigation + main
# ══════════════════════════════════════════════════════════════════════

PAGES = {
    "📊 Market Overview":    page_market_overview,
    "🔍 Stock Detail":       page_stock_detail,
    "💼 Portfolio Analysis": page_portfolio_analysis,
    "🛡️ Data Quality":       page_data_quality,
}


def main() -> None:
    with st.sidebar:
        st.image("https://upload.wikimedia.org/wikipedia/commons/thumb/2/23/Flag_of_Vietnam.svg/120px-Flag_of_Vietnam.svg.png", width=50)
        st.title("VN30 Analytics")
        st.markdown("**Financial Market Analytics Platform**")
        st.caption("AWS ETL Pipeline · vnstock3")
        st.divider()

        page_name = st.radio("Navigate", list(PAGES.keys()), label_visibility="collapsed")

        st.divider()
        st.caption(f"Mode: {'🖥️ Local' if config.LOCAL_MODE else '☁️ AWS'}")
        st.caption(f"Data: {config.HISTORY_START_DATE} → {config.HISTORY_END_DATE}")
        st.caption(f"Tickers: {', '.join(config.TICKERS)}")

        if st.button("🔄 Refresh Data"):
            st.cache_data.clear()
            st.rerun()

    PAGES[page_name]()


if __name__ == "__main__":
    main()
