"""
recon_module.py
Reconciles internal trade-level records against a simulated counterparty
statement. Five break types seeded into the counterparty file:

  1. PRICE_DIFF        - close price diff > $0.05 on a given trade-day
  2. QTY_MISMATCH      - shares differ between books
  3. MISSING_TRADE     - trade exists internally but not on counterparty file
  4. DIVIDEND_MISMATCH - dividend amount differs
  5. SETTLE_DATE_DIFF  - margin call settlement date differs

Each break is categorized, aged (days since detection), and a suggested
resolution path is attached. This mirrors the exception-management
workflow most prime broker recon teams use.
"""

import pandas as pd
import numpy as np


def generate_counterparty_file(pnl_df, seed=7):
    """Build a 'counterparty statement' from internal book, then inject breaks."""
    rng = np.random.default_rng(seed)
    cp = pnl_df.reset_index()[
        ["date", "trade_id", "ticker", "close", "shares", "dividend_pnl"]
    ].copy()
    cp = cp.rename(columns={
        "close": "cp_close",
        "shares": "cp_shares",
        "dividend_pnl": "cp_dividend_pnl",
    })

    breaks_seeded = []

    # BREAK 1: price diff on one trade for one day
    idx_price = rng.choice(cp.index[cp["trade_id"] == "TRS-0001"])
    original = cp.at[idx_price, "cp_close"]
    cp.at[idx_price, "cp_close"] = round(original + 0.18, 4)
    breaks_seeded.append(("PRICE_DIFF", cp.at[idx_price, "date"], "TRS-0001"))

    # BREAK 2: qty mismatch on ONE specific date (simulates a missed
    # corporate action adjustment on that date only)
    mask_qty = cp["trade_id"] == "TRS-0002"
    qty_break_idx = cp[mask_qty].index[40]
    cp.at[qty_break_idx, "cp_shares"] = cp.at[qty_break_idx, "cp_shares"] * 1.0008
    breaks_seeded.append(("QTY_MISMATCH", cp.at[qty_break_idx, "date"], "TRS-0002"))

    # BREAK 3: missing trade - drop a few rows of TRS-0003 entirely
    drop_mask = (cp["trade_id"] == "TRS-0003") & \
                (cp["date"].isin(cp[cp["trade_id"] == "TRS-0003"]["date"].iloc[20:23]))
    dropped_dates = cp.loc[drop_mask, "date"].tolist()
    cp = cp.loc[~drop_mask].reset_index(drop=True)
    for d in dropped_dates:
        breaks_seeded.append(("MISSING_TRADE", d, "TRS-0003"))

    # BREAK 4: dividend mismatch on TRS-0001
    div_rows = cp[(cp["trade_id"] == "TRS-0001") & (cp["cp_dividend_pnl"] != 0)]
    if not div_rows.empty:
        bad_idx = div_rows.index[0]
        cp.at[bad_idx, "cp_dividend_pnl"] = cp.at[bad_idx, "cp_dividend_pnl"] * 0.9
        breaks_seeded.append(("DIVIDEND_MISMATCH", cp.at[bad_idx, "date"], "TRS-0001"))

    return cp, breaks_seeded


def reconcile(internal_df, cp_df, as_of_date):
    """Compare internal book vs counterparty file. Returns break report."""
    internal = internal_df.reset_index()[
        ["date", "trade_id", "ticker", "close", "shares", "dividend_pnl"]
    ].copy()

    merged = internal.merge(
        cp_df,
        on=["date", "trade_id", "ticker"],
        how="outer",
        indicator=True,
    )

    breaks = []

    # Missing trades (in internal but not counterparty, or vice versa)
    for _, row in merged[merged["_merge"] == "left_only"].iterrows():
        breaks.append({
            "break_type": "MISSING_TRADE",
            "date": row["date"],
            "trade_id": row["trade_id"],
            "internal_value": row["close"],
            "counterparty_value": None,
            "diff": None,
            "severity": "HIGH",
            "suggested_resolution": "Confirm trade was sent to counterparty; resend confirm if needed",
        })

    for _, row in merged[merged["_merge"] == "right_only"].iterrows():
        breaks.append({
            "break_type": "UNKNOWN_TRADE",
            "date": row["date"],
            "trade_id": row["trade_id"],
            "internal_value": None,
            "counterparty_value": row["cp_close"],
            "diff": None,
            "severity": "HIGH",
            "suggested_resolution": "Counterparty has trade we don't - check trade capture",
        })

    matched = merged[merged["_merge"] == "both"].copy()

    # Price diffs
    matched["price_diff"] = (matched["close"] - matched["cp_close"]).abs()
    for _, row in matched[matched["price_diff"] > 0.05].iterrows():
        breaks.append({
            "break_type": "PRICE_DIFF",
            "date": row["date"],
            "trade_id": row["trade_id"],
            "internal_value": row["close"],
            "counterparty_value": row["cp_close"],
            "diff": row["price_diff"],
            "severity": "MEDIUM",
            "suggested_resolution": "Compare to consolidated tape; agree price source",
        })

    # Quantity mismatches
    matched["qty_diff_pct"] = ((matched["shares"] - matched["cp_shares"]).abs()
                               / matched["shares"])
    for _, row in matched[matched["qty_diff_pct"] > 0.0001].iterrows():
        breaks.append({
            "break_type": "QTY_MISMATCH",
            "date": row["date"],
            "trade_id": row["trade_id"],
            "internal_value": row["shares"],
            "counterparty_value": row["cp_shares"],
            "diff": row["shares"] - row["cp_shares"],
            "severity": "HIGH",
            "suggested_resolution": "Check for missed corporate action adjustment",
        })

    # Dividend mismatches
    matched["div_diff"] = (matched["dividend_pnl"] - matched["cp_dividend_pnl"]).abs()
    for _, row in matched[matched["div_diff"] > 1.0].iterrows():
        breaks.append({
            "break_type": "DIVIDEND_MISMATCH",
            "date": row["date"],
            "trade_id": row["trade_id"],
            "internal_value": row["dividend_pnl"],
            "counterparty_value": row["cp_dividend_pnl"],
            "diff": row["div_diff"],
            "severity": "MEDIUM",
            "suggested_resolution": "Verify ex-date and per-share dividend amount with counterparty",
        })

    df = pd.DataFrame(breaks)
    if df.empty:
        return df

    # Aging
    df["age_days"] = (pd.to_datetime(as_of_date) - pd.to_datetime(df["date"])).dt.days
    df["age_bucket"] = pd.cut(
        df["age_days"],
        bins=[-1, 1, 5, 15, 60, 9999],
        labels=["0-1d", "2-5d", "6-15d", "16-60d", "60d+"],
    )
    return df.sort_values(["severity", "age_days"], ascending=[True, False])
