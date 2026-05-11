"""
trade_book.py
Defines the mock TRS book.

TRS economics modeled:
  - Equity receiver pays floating financing (SOFR + spread) on notional
  - Equity receiver receives equity price appreciation + dividends (long)
  - Or pays equity price appreciation + dividends (short, inverted)
  - Daily mark-to-market on the equity leg; financing accrues daily
  - Variation margin posts when MTM swing crosses threshold
"""

import pandas as pd
from dataclasses import dataclass, asdict


@dataclass
class TRSTrade:
    trade_id: str
    ticker: str
    direction: str          # 'long' or 'short' on the equity
    notional: float         # USD notional at inception
    spread_bps: float       # financing spread over SOFR
    start_date: str         # 'YYYY-MM-DD'
    end_date: str
    initial_margin_pct: float       # IM as % of notional
    vm_threshold: float             # VM call triggers when |MTM| crosses this


def build_demo_book():
    """Three trades, varied sizes and directions, realistic spreads."""
    return [
        TRSTrade(
            trade_id="TRS-0001",
            ticker="AAPL",
            direction="long",
            notional=5_000_000,
            spread_bps=50,
            start_date="2025-11-03",
            end_date="2026-05-08",
            initial_margin_pct=0.10,
            vm_threshold=250_000,
        ),
        TRSTrade(
            trade_id="TRS-0002",
            ticker="MSFT",
            direction="long",
            notional=3_000_000,
            spread_bps=40,
            start_date="2025-11-10",
            end_date="2026-05-08",
            initial_margin_pct=0.10,
            vm_threshold=175_000,
        ),
        TRSTrade(
            trade_id="TRS-0003",
            ticker="JPM",
            direction="short",
            notional=2_000_000,
            spread_bps=60,
            start_date="2025-11-17",
            end_date="2026-05-08",
            initial_margin_pct=0.10,
            vm_threshold=125_000,
        ),
    ]


def book_to_dataframe(book):
    return pd.DataFrame([asdict(t) for t in book])
