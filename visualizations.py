"""
visualizations.py
Generates four PNG dashboards from the lifecycle outputs:
  - Cumulative P&L by trade
  - Book exposure (signed notional)
  - Variation margin call history
  - Reconciliation breaks by type and aging bucket
"""

import os
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import pandas as pd


def _style():
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 10,
        "axes.titlesize": 13,
        "axes.titleweight": "bold",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.alpha": 0.25,
        "figure.dpi": 110,
    })


def plot_cumulative_pnl(pnl_df, out_path):
    _style()
    fig, ax = plt.subplots(figsize=(10, 5))
    for trade_id, sub in pnl_df.groupby("trade_id"):
        cum = sub["daily_pnl"].cumsum()
        ticker = sub["ticker"].iloc[0]
        ax.plot(sub.index, cum, label=f"{trade_id} ({ticker})", linewidth=2)
    ax.set_title("Cumulative Total P&L by Trade")
    ax.set_ylabel("Cumulative P&L (USD)")
    ax.set_xlabel("")
    ax.legend(frameon=False, loc="best")
    ax.axhline(0, color="#666", linewidth=0.8, linestyle="--")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def plot_exposure(pnl_df, book, out_path):
    _style()
    fig, ax = plt.subplots(figsize=(8, 5))
    latest = pnl_df.groupby("trade_id").tail(1)
    notionals = {t.trade_id: t.notional for t in book}
    directions = {t.trade_id: t.direction for t in book}
    latest["notional"] = latest["trade_id"].map(notionals)
    latest["direction"] = latest["trade_id"].map(directions)
    latest["signed_notional"] = latest.apply(
        lambda r: r["notional"] if r["direction"] == "long" else -r["notional"], axis=1
    )
    labels = [f"{r.trade_id}\n{r.ticker}" for _, r in latest.iterrows()]
    colors = ["#1f77b4" if r.direction == "long" else "#d62728"
              for _, r in latest.iterrows()]
    ax.barh(labels, latest["signed_notional"] / 1e6, color=colors)
    ax.set_title("Book Exposure by Trade (Signed Notional, $M)")
    ax.set_xlabel("Notional ($M)  -  blue: long  /  red: short")
    ax.axvline(0, color="#333", linewidth=0.8)
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def plot_margin_calls(calls_df, out_path):
    _style()
    fig, ax = plt.subplots(figsize=(10, 5))
    if calls_df.empty:
        ax.text(0.5, 0.5, "No margin calls in window",
                ha="center", va="center", transform=ax.transAxes)
        ax.set_title("Variation Margin Calls Over Time")
    else:
        for trade_id, sub in calls_df.groupby("trade_id"):
            colors = ["#2ca02c" if v > 0 else "#d62728" for v in sub["vm_amount"]]
            ax.bar(sub["date"], sub["vm_amount"], color=colors,
                   width=2.0, label=trade_id, alpha=0.85)
        ax.set_title("Variation Margin Calls by Date (green: received, red: posted)")
        ax.set_ylabel("VM Call Amount (USD)")
        ax.axhline(0, color="#333", linewidth=0.8)
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def plot_recon_breaks(breaks_df, out_path):
    _style()
    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    if breaks_df.empty:
        for ax in axes:
            ax.text(0.5, 0.5, "No breaks", ha="center", va="center",
                    transform=ax.transAxes)
        fig.tight_layout()
        fig.savefig(out_path, bbox_inches="tight")
        plt.close(fig)
        return

    # Left: breaks by type
    type_counts = breaks_df["break_type"].value_counts()
    axes[0].bar(type_counts.index, type_counts.values, color="#1f77b4")
    axes[0].set_title("Reconciliation Breaks by Type")
    axes[0].set_ylabel("Count")
    axes[0].tick_params(axis="x", rotation=30)

    # Right: aging buckets
    age_counts = breaks_df["age_bucket"].value_counts().reindex(
        ["0-1d", "2-5d", "6-15d", "16-60d", "60d+"], fill_value=0
    )
    axes[1].bar(age_counts.index.astype(str), age_counts.values, color="#ff7f0e")
    axes[1].set_title("Break Aging Buckets")
    axes[1].set_ylabel("Count")

    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def make_all(pnl_df, calls_df, breaks_df, book, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    plot_cumulative_pnl(pnl_df, os.path.join(out_dir, "chart_cumulative_pnl.png"))
    plot_exposure(pnl_df, book, os.path.join(out_dir, "chart_exposure.png"))
    plot_margin_calls(calls_df, os.path.join(out_dir, "chart_margin_calls.png"))
    plot_recon_breaks(breaks_df, os.path.join(out_dir, "chart_recon_breaks.png"))
