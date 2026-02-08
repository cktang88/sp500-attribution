from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

import altair as alt
import pandas as pd
import streamlit as st

from sp500_explorer.analytics import (
    compute_contributions,
    simulate_new_stock_impact,
    total_return,
)
from sp500_explorer.config import (
    PRICES_TTL_SECONDS,
    S_AND_P_INDEX,
    WEIGHTS_TTL_SECONDS,
)
from sp500_explorer.data_access import (
    load_prices,
    load_sp500_weights,
    normalize_yahoo_symbol,
)


@dataclass(frozen=True)
class SidebarInputs:
    years: int
    top_n: int
    end_date: date
    start_date: date
    force_refresh: bool
    sort_column: str
    sort_ascending: bool
    new_ticker_raw: str
    new_weight_pct: float


def fmt_pct(value: float | int | None) -> str:
    if value is None or pd.isna(value):
        return "N/A"
    return f"{value * 100:,.2f}%"


def render_sidebar() -> SidebarInputs:
    with st.sidebar:
        st.header("Inputs")
        years = st.slider("Lookback window (years)", min_value=5, max_value=25, value=20, step=1)
        top_n = st.selectbox("Top constituents to analyze", options=[10, 20], index=1)
        end_date = st.date_input("End date", value=date.today())
        start_date = end_date - timedelta(days=365 * years)
        force_refresh = st.checkbox(
            "Force refresh API data",
            value=False,
            help="If off, cached local files in .cache/ are reused until TTL expiry.",
        )
        sort_options = {
            "Contribution (Pct Points)": "contribution",
            "Share of S&P Return (%)": "share_of_sp500_pct",
            "Stock Return (%)": "stock_return",
            "Index Weight (%)": "weight",
            "Ticker": "symbol",
            "Company": "company",
        }
        sort_label = st.selectbox("Sort table/chart by", options=list(sort_options.keys()), index=0)
        sort_ascending = st.checkbox("Sort ascending", value=False)

        st.markdown("---")
        st.subheader("Add a Hypothetical New Stock")
        new_ticker_raw = st.text_input("Ticker", value="", placeholder="e.g. TSLA")
        new_weight_pct = st.slider(
            "Hypothetical index weight (%)",
            min_value=0.1,
            max_value=10.0,
            value=1.0,
            step=0.1,
        )

    return SidebarInputs(
        years=years,
        top_n=top_n,
        end_date=end_date,
        start_date=start_date,
        force_refresh=force_refresh,
        sort_column=sort_options[sort_label],
        sort_ascending=sort_ascending,
        new_ticker_raw=new_ticker_raw,
        new_weight_pct=new_weight_pct,
    )


def format_contribution_table(contrib_df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Ticker": contrib_df["symbol"],
            "Company": contrib_df["company"],
            "Index Weight (%)": contrib_df["weight"] * 100.0,
            "Stock Return (%)": contrib_df["stock_return"] * 100.0,
            "Contribution (Pct Points)": contrib_df["contribution"] * 100.0,
            "Share of S&P Return (%)": contrib_df["share_of_sp500_pct"],
        }
    )


def run_app() -> None:
    st.set_page_config(page_title="S&P 500 Attribution Explorer", layout="wide")
    st.title("S&P 500 Performance Attribution Explorer")
    st.caption(
        "Estimate how much each large constituent contributed to S&P 500 performance over a chosen window."
    )

    inputs = render_sidebar()
    st.write(f"Window: **{inputs.start_date.isoformat()}** to **{inputs.end_date.isoformat()}**")

    try:
        weights, weights_source = load_sp500_weights(force_refresh=inputs.force_refresh)
    except Exception as exc:
        st.error(f"Failed to load S&P 500 holdings data: {exc}")
        st.stop()

    if weights_source == "stale_cache":
        st.warning("Live holdings fetch failed; using stale cached holdings data.")

    weights_top = weights.head(inputs.top_n).copy()

    tickers = [S_AND_P_INDEX] + weights_top["yf_symbol"].tolist()
    new_ticker = normalize_yahoo_symbol(inputs.new_ticker_raw) if inputs.new_ticker_raw.strip() else ""
    if new_ticker:
        tickers.append(new_ticker)

    try:
        prices, prices_source = load_prices(
            tuple(tickers),
            inputs.start_date,
            inputs.end_date,
            force_refresh=inputs.force_refresh,
        )
    except Exception as exc:
        st.error(f"Could not load price data for the selected range: {exc}")
        st.stop()

    if prices_source == "stale_cache":
        st.warning("Live price fetch failed; using stale cached price data.")

    if prices.empty:
        st.error("Could not load price data for the selected range. Try another date range.")
        st.stop()

    contrib_df, sp500_return = compute_contributions(weights_top, prices, S_AND_P_INDEX)
    if contrib_df.empty:
        st.error("No constituent contribution data was available for this date range.")
        st.stop()

    coverage_weight = contrib_df["weight"].sum()
    top_contrib = contrib_df["contribution"].sum()
    contrib_df_sorted = contrib_df.sort_values(
        inputs.sort_column,
        ascending=inputs.sort_ascending,
        kind="mergesort",
    ).reset_index(drop=True)

    col1, col2, col3 = st.columns(3)
    col1.metric("S&P 500 Total Return", fmt_pct(sp500_return))
    col2.metric(f"Top {inputs.top_n} Total Contribution", fmt_pct(top_contrib))
    col3.metric(f"Top {inputs.top_n} Weight Coverage", fmt_pct(coverage_weight))

    st.subheader(f"Top {inputs.top_n} Constituents: Contribution View")
    st.dataframe(
        format_contribution_table(contrib_df_sorted),
        width="stretch",
        hide_index=True,
        column_config={
            "Index Weight (%)": st.column_config.NumberColumn(format="%.2f%%"),
            "Stock Return (%)": st.column_config.NumberColumn(format="%.2f%%"),
            "Contribution (Pct Points)": st.column_config.NumberColumn(format="%.2f"),
            "Share of S&P Return (%)": st.column_config.NumberColumn(format="%.2f%%"),
        },
    )

    chart_df = pd.DataFrame(
        {
            "Ticker": contrib_df_sorted["symbol"],
            "Share of S&P Return (%)": contrib_df_sorted["share_of_sp500_pct"],
        }
    )
    ticker_order = chart_df["Ticker"].tolist()
    chart = (
        alt.Chart(chart_df)
        .mark_bar()
        .encode(
            x=alt.X("Ticker:N", sort=ticker_order, title="Ticker", axis=alt.Axis(labelAngle=-35)),
            y=alt.Y("Share of S&P Return (%):Q", title="Share of S&P Return (%)"),
            tooltip=[
                alt.Tooltip("Ticker:N"),
                alt.Tooltip("Share of S&P Return (%):Q", format=".2f"),
            ],
        )
        .properties(height=360)
    )
    st.altair_chart(chart, width="stretch")

    st.markdown("---")
    st.subheader("Hypothetical New Stock Impact")

    if not new_ticker:
        st.info("Enter a ticker in the sidebar to simulate adding a new stock to the index.")
    elif new_ticker not in prices.columns:
        st.warning(f"Could not fetch price history for `{new_ticker}` in this date range.")
    else:
        new_stock_return = total_return(prices[new_ticker])
        if pd.isna(new_stock_return):
            st.warning(f"Not enough data to compute return for `{new_ticker}`.")
        elif pd.isna(sp500_return):
            st.warning("Could not compute S&P 500 return for this period.")
        else:
            new_weight = inputs.new_weight_pct / 100.0
            simulated_index_return, new_share = simulate_new_stock_impact(
                benchmark_prices=prices[S_AND_P_INDEX],
                new_stock_prices=prices[new_ticker],
                new_weight=new_weight,
            )

            sim_col1, sim_col2, sim_col3 = st.columns(3)
            sim_col1.metric(f"{new_ticker} Return", fmt_pct(new_stock_return))
            sim_col2.metric("Simulated Index Return", fmt_pct(simulated_index_return))
            sim_col3.metric(
                f"{new_ticker} Share of Simulated Return",
                "N/A" if pd.isna(new_share) else f"{new_share:,.2f}%",
            )

            st.caption(
                "Simulation assumes the new stock takes the selected weight and all existing "
                "constituents are scaled down proportionally."
            )

    st.markdown("---")
    st.caption(
        "Method: contributions use time-varying daily weights back-solved from current weights and returns "
        "(captures weight drift/rebalancing effects better than static weights)."
    )
    st.caption(
        "Still approximate: exact historical attribution needs official daily constituent membership and "
        "float-adjusted share counts for all S&P 500 names."
    )
    st.caption(
        "Data cache: files are stored in `.cache/` "
        f"(weights TTL {WEIGHTS_TTL_SECONDS // 3600}h, prices TTL {PRICES_TTL_SECONDS // 3600}h). "
        "Use 'Force refresh API data' in the sidebar to bypass cache."
    )
