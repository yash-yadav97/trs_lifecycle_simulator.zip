"""
lifecycle_engine.py
Core TRS lifecycle calculations, run daily across the book.

For each trade and each business day:
  - Equity leg MTM = direction_sign * shares * (close_today - close_yesterday)
  - Dividend accrual = direction_sign * shares * dividend_per_share
  - Financing accrual = -notional * (SOFR + spread) * day_count / 360
        (negative for the equity receiver who pays financing on long;
         receiver pays financing regardless of equity direction in this
         simplified version of a price-return + dividend swap.)
  - Daily P&L = equity MTM + dividend - financing cost
  - Cumulative MTM tracked from inception
  - VM call flagged when cumulative MTM moves outside ±vm_threshold band
        since last margin reset
"""

import pandas as pd
import numpy as np


def run_lifecycle(trade, prices, sofr):
    """Run the full daily lifecycle for one TRS trade.

    Returns a DataFrame indexed by date with the per-day economics.
    """
    sign = 1 if trade.direction == "long" else -1
    close_col = f"{trade.ticker}_close"
    div_col = f"{trade.ticker}_div"

    start = pd.to_datetime(trade.start_date)
    end = pd.to_datetime(trade.end_date)
    window = (prices.index >= start) & (prices.index <= end)
    px = prices.loc[window, [close_col, div_col]].copy()
    r = sofr.loc[window, "sofr"]

    # Shares = notional / inception price (priced as a price-return swap)
    inception_price = px[close_col].iloc[0]
    shares = trade.notional / inception_price

    # Daily price change vs. prior business day
    px["price_change"] = px[close_col].diff().fillna(0)

    rows = []
    cum_mtm = 0.0
    last_margin_reset = 0.0
    margin_call_log = []

    for dt, row in px.iterrows():
        equity_mtm = sign * shares * row["price_change"]
        dividend_pnl = sign * shares * row[div_col]

        sofr_rate = r.loc[dt] / 100.0       # FRED reports SOFR as percent
        all_in_rate = sofr_rate + trade.spread_bps / 10_000.0
        financing = -trade.notional * all_in_rate / 360.0   # daily accrual

        daily_pnl = equity_mtm + dividend_pnl + financing
        cum_mtm += equity_mtm + dividend_pnl   # margin is on equity leg

        # VM trigger: cum MTM moved more than threshold since last reset
        vm_call = 0.0
        breach = abs(cum_mtm - last_margin_reset) > trade.vm_threshold
        if breach:
            vm_call = cum_mtm - last_margin_reset
            margin_call_log.append({
                "trade_id": trade.trade_id,
                "date": dt,
                "vm_amount": vm_call,
                "direction": "received" if vm_call > 0 else "posted",
                "status": "open",
            })
            last_margin_reset = cum_mtm

        rows.append({
            "date": dt,
            "trade_id": trade.trade_id,
            "ticker": trade.ticker,
            "close": row[close_col],
            "price_change": row["price_change"],
            "shares": shares,
            "equity_mtm": equity_mtm,
            "dividend_pnl": dividend_pnl,
            "sofr": sofr_rate * 100,
            "all_in_rate_pct": all_in_rate * 100,
            "financing_accrual": financing,
            "daily_pnl": daily_pnl,
            "cum_mtm": cum_mtm,
            "vm_call_amount": vm_call,
            "vm_breach": breach,
        })

    df = pd.DataFrame(rows).set_index("date")
    return df, pd.DataFrame(margin_call_log)


def run_book(book, prices, sofr):
    """Run lifecycle for every trade and combine results."""
    pnl_frames = []
    call_frames = []
    for trade in book:
        pnl, calls = run_lifecycle(trade, prices, sofr)
        pnl_frames.append(pnl)
        if not calls.empty:
            call_frames.append(calls)

    pnl_all = pd.concat(pnl_frames).sort_index()
    calls_all = (
        pd.concat(call_frames).reset_index(drop=True)
        if call_frames else pd.DataFrame()
    )
    return pnl_all, calls_all
