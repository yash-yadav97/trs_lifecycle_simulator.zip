"""
data_loader.py
Pulls market data for the TRS book.
Supports two modes:
  - 'real':  yfinance for equity prices/dividends, FRED public CSV for SOFR
  - 'demo':  deterministic synthetic data, no network required
"""

import pandas as pd
import numpy as np
from datetime import datetime


# --- Real data sources --------------------------------------------------------

def load_real_prices(tickers, start, end):
    """Pull daily OHLC + dividend data from Yahoo Finance via yfinance."""
    import yfinance as yf
    frames = {}
    for t in tickers:
        tk = yf.Ticker(t)
        hist = tk.history(start=start, end=end, auto_adjust=False)
        hist.index = hist.index.tz_localize(None).normalize()
        frames[t] = hist[["Close", "Dividends"]].rename(
            columns={"Close": f"{t}_close", "Dividends": f"{t}_div"}
        )
    df = pd.concat(frames.values(), axis=1)
    return df


def load_real_sofr(start, end):
    """Pull daily SOFR from FRED's public CSV endpoint (no API key needed)."""
    url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=SOFR"
    sofr = pd.read_csv(url, parse_dates=["observation_date"])
    sofr.columns = ["date", "sofr"]
    sofr["sofr"] = pd.to_numeric(sofr["sofr"], errors="coerce")
    sofr = sofr.set_index("date").loc[start:end]
    sofr["sofr"] = sofr["sofr"].ffill()
    return sofr


# --- Demo / synthetic data ----------------------------------------------------

def load_demo_prices(tickers, start, end, seed=42):
    """Generate realistic synthetic prices with occasional dividends."""
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range(start=start, end=end)

    start_prices = {"AAPL": 230.0, "MSFT": 420.0, "JPM": 240.0}
    vols = {"AAPL": 0.018, "MSFT": 0.016, "JPM": 0.020}   # daily vol
    drift = {"AAPL": 0.0005, "MSFT": 0.0004, "JPM": 0.0003}

    frames = {}
    for t in tickers:
        rets = rng.normal(drift[t], vols[t], size=len(dates))
        prices = start_prices[t] * np.exp(np.cumsum(rets))
        divs = np.zeros(len(dates))
        # Two dividend events per name at quarter ends-ish
        div_idx = [int(len(dates) * 0.30), int(len(dates) * 0.75)]
        div_amounts = {"AAPL": 0.25, "MSFT": 0.83, "JPM": 1.25}
        for di in div_idx:
            divs[di] = div_amounts[t]
        frames[t] = pd.DataFrame(
            {f"{t}_close": prices, f"{t}_div": divs}, index=dates
        )
    return pd.concat(frames.values(), axis=1)


def load_demo_sofr(start, end, seed=42):
    """Synthetic SOFR around 4.3% with small noise."""
    rng = np.random.default_rng(seed + 1)
    dates = pd.bdate_range(start=start, end=end)
    base = 4.32
    noise = rng.normal(0, 0.02, size=len(dates))
    drift = np.linspace(0, -0.10, len(dates))   # gentle easing trend
    sofr = base + drift + noise
    return pd.DataFrame({"sofr": sofr}, index=dates)


# --- Unified API --------------------------------------------------------------

def load_market_data(tickers, start, end, mode="real"):
    """Returns (prices_df, sofr_df). Use mode='demo' to skip network."""
    if mode == "real":
        prices = load_real_prices(tickers, start, end)
        sofr = load_real_sofr(start, end)
    else:
        prices = load_demo_prices(tickers, start, end)
        sofr = load_demo_sofr(start, end)

    # Align indices to business days that exist in both
    common = prices.index.intersection(sofr.index)
    return prices.loc[common], sofr.loc[common]
