from __future__ import annotations

import numpy as np
import pandas as pd


def total_return(price_series: pd.Series) -> float:
    clean = price_series.dropna()
    if clean.shape[0] < 2:
        return np.nan
    start_price = clean.iloc[0]
    end_price = clean.iloc[-1]
    if start_price == 0:
        return np.nan
    return (end_price / start_price) - 1.0


def compute_contributions(
    weights_df: pd.DataFrame,
    closes_df: pd.DataFrame,
    benchmark_ticker: str,
) -> tuple[pd.DataFrame, float]:
    benchmark_return = np.nan
    if benchmark_ticker in closes_df.columns:
        benchmark_return = total_return(closes_df[benchmark_ticker])

    rows: list[dict[str, float | str]] = []
    for row in weights_df.itertuples(index=False):
        ticker = row.yf_symbol
        if ticker not in closes_df.columns:
            continue

        stock_return = total_return(closes_df[ticker])
        if pd.isna(stock_return):
            continue

        contribution = row.weight * stock_return
        share_of_sp500 = np.nan
        if not pd.isna(benchmark_return) and benchmark_return != 0:
            share_of_sp500 = (contribution / benchmark_return) * 100.0

        rows.append(
            {
                "symbol": row.symbol,
                "company": row.company,
                "weight": row.weight,
                "stock_return": stock_return,
                "contribution": contribution,
                "share_of_sp500_pct": share_of_sp500,
            }
        )

    result = pd.DataFrame(rows)
    if result.empty:
        return result, benchmark_return

    result = result.sort_values("contribution", ascending=False).reset_index(drop=True)
    return result, benchmark_return


def simulate_new_stock_impact(
    sp500_return: float,
    new_stock_return: float,
    new_weight: float,
) -> tuple[float, float]:
    baseline_other_contrib = (1.0 - new_weight) * sp500_return
    new_stock_contrib = new_weight * new_stock_return
    simulated_index_return = baseline_other_contrib + new_stock_contrib
    if simulated_index_return == 0:
        return simulated_index_return, np.nan
    new_share = (new_stock_contrib / simulated_index_return) * 100.0
    return simulated_index_return, new_share

