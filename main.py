"""
main.py
End-to-end TRS lifecycle pipeline orchestrator.

Run:   python main.py
Switch to real market data:   set MODE = "real" below.
"""

import os
import pandas as pd

from data_loader import load_market_data
from trade_book import build_demo_book, book_to_dataframe
from lifecycle_engine import run_book
from recon_module import generate_counterparty_file, reconcile
from visualizations import make_all


# -----------------------------------------------------------------------------
# Config
# -----------------------------------------------------------------------------
MODE = "demo"               # "real" pulls yfinance + FRED; "demo" runs offline
START = "2025-11-01"
END = "2026-05-09"
AS_OF = "2026-05-09"
OUT_DIR = "outputs"
TICKERS = ["AAPL", "MSFT", "JPM"]


def main():
    os.makedirs(OUT_DIR, exist_ok=True)

    print(f"[1/6] Loading market data (mode={MODE})...")
    prices, sofr = load_market_data(TICKERS, START, END, mode=MODE)
    print(f"      {len(prices)} business days loaded for {len(TICKERS)} tickers")

    print("[2/6] Building TRS book...")
    book = build_demo_book()
    book_df = book_to_dataframe(book)
    book_df.to_csv(os.path.join(OUT_DIR, "trade_book.csv"), index=False)
    print(f"      {len(book)} trades booked")

    print("[3/6] Running daily lifecycle engine...")
    pnl_df, calls_df = run_book(book, prices, sofr)
    pnl_df.to_csv(os.path.join(OUT_DIR, "daily_pnl.csv"))
    calls_df.to_csv(os.path.join(OUT_DIR, "margin_calls.csv"), index=False)
    print(f"      {len(pnl_df)} daily P&L rows / {len(calls_df)} margin calls")

    print("[4/6] Generating counterparty statement with seeded breaks...")
    cp_df, seeded = generate_counterparty_file(pnl_df)
    cp_df.to_csv(os.path.join(OUT_DIR, "counterparty_statement.csv"), index=False)
    print(f"      {len(seeded)} breaks seeded across {len(cp_df)} statement rows")

    print("[5/6] Reconciling internal book vs counterparty file...")
    breaks_df = reconcile(pnl_df, cp_df, as_of_date=AS_OF)
    breaks_df.to_csv(os.path.join(OUT_DIR, "recon_breaks.csv"), index=False)
    print(f"      {len(breaks_df)} breaks identified, categorized, aged")

    # Excel recon report - ops teams expect this format
    with pd.ExcelWriter(os.path.join(OUT_DIR, "recon_report.xlsx"),
                        engine="openpyxl") as xl:
        breaks_df.to_excel(xl, sheet_name="Breaks", index=False)
        if not calls_df.empty:
            calls_df.to_excel(xl, sheet_name="Margin Calls", index=False)
        # Summary stats
        if not breaks_df.empty:
            summary = pd.DataFrame({
                "metric": [
                    "Total breaks",
                    "High severity",
                    "Medium severity",
                    "Avg age (days)",
                    "Oldest break (days)",
                ],
                "value": [
                    len(breaks_df),
                    int((breaks_df["severity"] == "HIGH").sum()),
                    int((breaks_df["severity"] == "MEDIUM").sum()),
                    round(breaks_df["age_days"].mean(), 1),
                    int(breaks_df["age_days"].max()),
                ],
            })
            summary.to_excel(xl, sheet_name="Summary", index=False)

    print("[6/6] Generating charts...")
    make_all(pnl_df, calls_df, breaks_df, book, OUT_DIR)
    print(f"      4 charts written to {OUT_DIR}/")

    print("\n=== Pipeline complete ===")
    print(f"Outputs written to: {os.path.abspath(OUT_DIR)}")

    # Quick summary
    print("\n--- Book-level summary ---")
    total_pnl = pnl_df["daily_pnl"].sum()
    total_financing = pnl_df["financing_accrual"].sum()
    total_div = pnl_df["dividend_pnl"].sum()
    print(f"  Total P&L:           ${total_pnl:>14,.0f}")
    print(f"  Total financing:     ${total_financing:>14,.0f}")
    print(f"  Total dividend flow: ${total_div:>14,.0f}")
    print(f"  Margin calls fired:  {len(calls_df):>14}")
    print(f"  Recon breaks open:   {len(breaks_df):>14}")


if __name__ == "__main__":
    main()
