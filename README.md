# TRS Lifecycle Simulator & Reconciliation Framework

A self-contained operations engine that simulates the end-to-end lifecycle of a Total Return Swap (TRS) book across the trade, settlement, margin, and reconciliation dimensions an operations team is responsible for. The system is built as a working scaffold for prototyping derivatives-ops workflows — trade capture, daily mark-to-market, financing accruals, variation margin, dividend handling, and exception management against a counterparty statement.

---

## Overview

The system books a small TRS portfolio against US large-cap underliers, runs a daily lifecycle engine over a configurable historical window, produces a complete operational record (P&L, margin calls, recon breaks), and outputs both machine-readable artifacts (CSV, Excel) and visual summaries. It is structured to be extended into a fuller asset-pool monitoring framework — additional products, additional break types, additional reporting cuts — by adding modules rather than rewriting core logic.

Market data is sourced from Yahoo Finance (`yfinance`) for equity prices and dividends, and from the FRED public CSV endpoint for daily SOFR. A self-contained synthetic-data mode is included for offline runs and deterministic regression testing; switching modes is a single configuration flag.

---

## Capabilities

| Domain | Function |
|---|---|
| Trade capture | TRS positions held as typed records: notional, direction, financing spread, IM/VM parameters, term |
| Daily P&L | Equity-leg MTM, dividend pass-through on ex-date, SOFR + spread financing on Act/360 |
| Margin | Variation margin call generation on cumulative-MTM threshold breach, with direction (received / posted) and status |
| Reconciliation | Outer-join match of internal book vs counterparty statement; break detection, categorization, severity tagging, aging |
| Reporting | Per-trade daily ledger, margin call log, three-tab Excel recon report (Breaks / Calls / Summary), four PNG dashboards |

---

## Trade economics modeled

For each trade and each business day:

- **Equity-leg MTM** — `sign × shares × (close_t − close_{t-1})`. Long receives appreciation, short receives depreciation.
- **Dividend pass-through** — `sign × shares × dividend_per_share` to the equity receiver on the dividend date.
- **Financing leg** — `−notional × (SOFR_t + spread) / 360` paid daily by the equity receiver to the dealer.
- **Cumulative MTM** is tracked from inception per trade and resets after each margin posting.

This is a **price-return swap with explicit dividend pass-through** — the most common bilateral TRS structure. Total-return-with-reinvestment, quanto, and FX-adjusted variants are not modeled in this version.

---

## Risk & margin

Initial margin is held at a configurable percent of notional. Variation margin is threshold-based: a margin call fires when cumulative MTM since the last reset crosses the trade-level threshold, and the threshold resets to the new cumulative MTM after each call. Calls are logged with date, amount, direction, and status — the same record structure an ops team would carry into a margin dispute or counterparty break-resolution conversation.

The model uses a flat-percent IM rather than ISDA SIMM. SIMM-based IM is a documented roadmap item; the current scaffolding is intentionally simple to keep the margin lifecycle observable.

---

## Reconciliation framework

The recon engine performs an outer join between internal records and the counterparty statement on `(date, trade_id, ticker)`, then classifies discrepancies into five break types:

| Break type | Detection rule | Severity | Standard resolution path |
|---|---|---|---|
| `MISSING_TRADE` | Present internally, absent on counterparty file | HIGH | Confirm trade was sent; resend confirm if needed |
| `UNKNOWN_TRADE` | Present on counterparty file, absent internally | HIGH | Investigate trade capture pipeline |
| `PRICE_DIFF` | \|close_internal − close_cp\| > $0.05 | MEDIUM | Compare to consolidated tape; agree price source |
| `QTY_MISMATCH` | \|shares_internal − shares_cp\| / shares_internal > 0.01% | HIGH | Check for missed corporate action adjustment |
| `DIVIDEND_MISMATCH` | \|div_pnl_internal − div_pnl_cp\| > $1 | MEDIUM | Verify ex-date and per-share amount with counterparty |

Each break is tagged with severity, aged into buckets (`0-1d / 2-5d / 6-15d / 16-60d / 60d+`), and assigned a suggested resolution path that mirrors a standard ops escalation flow. The output is structured so an analyst can sort by severity and age and work the queue top-down without further triage.

---

## Sample run output

A six-month run on the included demo book (long $5M AAPL, long $3M MSFT, short $2M JPM, financed at SOFR + 40–60 bps):

```
Loaded 135 business days for 3 tickers (mode=demo)
P&L rows: 390   |   Margin calls fired: 25
Total P&L:         $    -1,229,145
Total financing:   $      -173,698
Total dividends:   $          2,325
Recon breaks:      6 across 4 types
```

Charts and the Excel recon report land in `./outputs/`.

---

## System architecture

```
trs_lifecycle_simulator/
├── data_loader.py        # Market data abstraction: real (yfinance + FRED) or demo
├── trade_book.py         # TRS position definitions (typed dataclasses)
├── lifecycle_engine.py   # Daily MTM, financing, dividend, margin
├── recon_module.py       # Counterparty file generation + break detection
├── visualizations.py     # PNG dashboards
└── main.py               # Pipeline orchestrator
```

The data layer, trade layer, and reporting layer are deliberately decoupled — adding a new product (repo, CFD, securities lending) means a new lifecycle module and minor changes to the orchestrator, not a rewrite.

---

## Running

```bash
pip install -r requirements.txt
python main.py
```

Configuration is at the top of `main.py`:

- `MODE` — `"real"` for live yfinance + FRED data, `"demo"` for deterministic synthetic data
- `START`, `END` — date window for the run
- `TICKERS` — list of underliers to include

All outputs are written to `./outputs/`.

---

## Scope & roadmap

**Implemented**
- Bilateral TRS on cash equities, price-return with dividend pass-through
- Daily mark-to-market and financing accrual
- Variation margin with single threshold and reset logic
- Reconciliation across five break types, with severity, aging, and resolution routing

**Roadmap**
- Repo / reverse-repo lifecycle on the same scaffolding
- Stock splits, special distributions, and corporate-action calendar handling
- ISDA SIMM-based initial margin
- Multi-counterparty netting and cross-margining
- FX-adjusted TRS, quanto, and total-return-with-reinvestment variants
- Periodic reset dates and floating-rate fixings (currently daily)

---

## References

- ISDA 2002 Equity Derivatives Definitions
- ISDA Standard Initial Margin Model (SIMM) methodology
- FRED: Secured Overnight Financing Rate (SOFR) — https://fred.stlouisfed.org/series/SOFR
- Yahoo Finance equity history accessed via the `yfinance` Python library
