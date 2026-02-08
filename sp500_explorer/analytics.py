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
    if benchmark_ticker not in closes_df.columns:
        return pd.DataFrame(), np.nan

    benchmark_prices = closes_df[benchmark_ticker].dropna()
    benchmark_return = total_return(benchmark_prices)

    available = weights_df[weights_df["yf_symbol"].isin(closes_df.columns)].copy()
    if available.empty:
        return pd.DataFrame(), benchmark_return

    tickers = available["yf_symbol"].tolist()
    symbol_map = dict(zip(available["yf_symbol"], available["symbol"]))
    company_map = dict(zip(available["yf_symbol"], available["company"]))
    end_weights = available.set_index("yf_symbol")["weight"].astype(float)

    prices = closes_df[tickers].copy().ffill().dropna(how="all")
    returns = prices.pct_change().dropna(how="all")
    if returns.empty:
        return pd.DataFrame(), benchmark_return

    # Ensure full alignment by date.
    benchmark_returns = benchmark_prices.pct_change().dropna()
    common_index = returns.index.intersection(benchmark_returns.index)
    if common_index.empty:
        return pd.DataFrame(), benchmark_return
    returns = returns.loc[common_index]

    coverage_weight = float(end_weights.sum())
    w_curr = end_weights.reindex(tickers).fillna(0.0).copy()
    if float(w_curr.sum()) == 0:
        return pd.DataFrame(), benchmark_return

    contribution_by_ticker = pd.Series(0.0, index=tickers, dtype=float)

    for dt in reversed(returns.index):
        r_t = returns.loc[dt].fillna(0.0)
        denom = (w_curr / (1.0 + r_t)).sum()
        if denom <= 0 or np.isnan(denom):
            continue
        w_prev = (w_curr / (1.0 + r_t)) * (coverage_weight / denom)
        contribution_by_ticker += w_prev * r_t
        w_curr = w_prev

    rows: list[dict[str, float | str]] = []
    for ticker in tickers:
        stock_prices = prices[ticker].dropna()
        stock_return = total_return(stock_prices)
        contribution = float(contribution_by_ticker.get(ticker, 0.0))
        share_of_sp500 = np.nan
        if not pd.isna(benchmark_return) and benchmark_return != 0:
            share_of_sp500 = (contribution / benchmark_return) * 100.0
        rows.append(
            {
                "symbol": symbol_map.get(ticker, ticker),
                "company": company_map.get(ticker, ""),
                "weight": float(end_weights.get(ticker, 0.0)),
                "stock_return": stock_return,
                "contribution": contribution,
                "share_of_sp500_pct": share_of_sp500,
            }
        )

    result = pd.DataFrame(rows)
    if result.empty:
        return result, benchmark_return
    return result.sort_values("contribution", ascending=False).reset_index(drop=True), benchmark_return


def simulate_new_stock_impact(
    benchmark_prices: pd.Series,
    new_stock_prices: pd.Series,
    new_weight: float,
) -> tuple[float, float]:
    benchmark = benchmark_prices.dropna()
    stock = new_stock_prices.dropna()
    joined = pd.concat([benchmark, stock], axis=1, join="inner").dropna()
    if joined.shape[0] < 2:
        return np.nan, np.nan

    bench_r = joined.iloc[:, 0].pct_change().dropna()
    stock_r = joined.iloc[:, 1].pct_change().dropna()
    common_index = bench_r.index.intersection(stock_r.index)
    if common_index.empty:
        return np.nan, np.nan

    bench_r = bench_r.loc[common_index]
    stock_r = stock_r.loc[common_index]

    w_curr = float(np.clip(new_weight, 0.0, 1.0))
    sim_returns: list[float] = []
    stock_contrib = 0.0

    for dt in reversed(common_index):
        r_rest = float(bench_r.loc[dt])
        r_new = float(stock_r.loc[dt])
        denom = 1.0 + r_new - w_curr * (r_new - r_rest)
        if denom <= 0 or np.isnan(denom):
            continue
        w_prev = w_curr * (1.0 + r_rest) / denom
        w_prev = float(np.clip(w_prev, 0.0, 1.0))
        r_sim = w_prev * r_new + (1.0 - w_prev) * r_rest
        stock_contrib += w_prev * r_new
        sim_returns.append(r_sim)
        w_curr = w_prev

    if not sim_returns:
        return np.nan, np.nan

    # We iterated backward, so reverse to get chronological compounding order.
    sim_returns = list(reversed(sim_returns))
    simulated_index_return = float(np.prod([1.0 + r for r in sim_returns]) - 1.0)
    if simulated_index_return == 0 or np.isnan(simulated_index_return):
        return simulated_index_return, np.nan
    new_share = (stock_contrib / simulated_index_return) * 100.0
    return simulated_index_return, new_share
