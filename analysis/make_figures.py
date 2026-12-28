"""Draw the four figures of the paper from the files in ``results/``.

    python analysis/make_figures.py
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
FIG = ROOT / "figures"
FIG.mkdir(exist_ok=True)

# Colours: the first two slots of a colour-blind-checked categorical palette, plus
# neutral inks. Bitcoin is always slot 1 and the NASDAQ-100 slot 2.
BTC, NDX = "#257de0", "#f47230"
INK, INK2, GRID, AXIS, BAND = "#191919", "#666666", "#e7e7e7", "#c2c2c2", "#f3f3f3"
PERIODS = {"2015–2019": ("2015-02-01", "2019-12-31"), "2020–2021": ("2020-01-01", "2021-12-31"),
           "2022–2023": ("2022-01-01", "2023-12-31"), "2024–2026": ("2024-01-01", "2026-12-31")}
KEYS = ["2015-2019", "2020-2021", "2022-2023", "2024-2026"]

plt.rcParams.update({
    "font.family": ["Segoe UI", "DejaVu Sans"], "font.size": 9, "axes.edgecolor": AXIS,
    "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2, "axes.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
    "grid.color": GRID, "grid.linewidth": 0.6, "grid.linestyle": "-", "axes.axisbelow": True,
    "xtick.major.size": 0, "ytick.major.size": 0, "savefig.dpi": 300, "figure.dpi": 100,
    "legend.frameon": False, "legend.labelcolor": INK2,
})


def bands(ax, label=True, top=None):
    for i, (name, (a, b)) in enumerate(PERIODS.items()):
        a, b = pd.Timestamp(a), min(pd.Timestamp(b), pd.Timestamp("2026-12-25"))
        if i % 2 == 0:
            ax.axvspan(a, b, color=BAND, lw=0, zorder=0)
        if label:
            ax.text(a + (b - a) / 2, top, name, ha="center", va="bottom", color=INK2, fontsize=8,
                    transform=ax.get_xaxis_transform())


def finish(fig, name):
    fig.savefig(FIG / f"{name}.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def fig_vol():
    rv = pd.read_csv(RES / "weekly_log_rv.csv", index_col=0, parse_dates=True)
    vol = np.sqrt(np.exp(rv) * 52)          # annualized weekly realized volatility, percent
    fig, ax = plt.subplots(figsize=(6.5, 3.2))
    bands(ax, top=1.01)
    for col, c, name in [("BTC", BTC, "Bitcoin"), ("NDX", NDX, "NASDAQ-100")]:
        ax.plot(vol.index, vol[col], color=c, lw=0.9, label=name)
    ax.set_yscale("log")
    ax.set_yticks([3, 10, 30, 100, 300])
    ax.get_yaxis().set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.yaxis.set_minor_locator(matplotlib.ticker.NullLocator())
    ax.set_ylabel("Weekly realized volatility,\nannualized (%, log scale)")
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.09), fontsize=8, handlelength=1.6, ncol=2)
    ax.xaxis.set_major_locator(mdates.YearLocator(2))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.set_xlim(pd.Timestamp("2015-01-15"), pd.Timestamp("2026-12-31"))
    finish(fig, "fig1_volatility")


def fig_dcc(res):
    rho = pd.read_csv(RES / "dcc_correlation.csv", index_col=0, parse_dates=True)["rho"]
    fig, ax = plt.subplots(figsize=(6.5, 3.2))
    bands(ax, top=1.01)
    ax.axhline(0, color=AXIS, lw=0.8, zorder=1)
    ax.plot(rho.index, rho, color=BTC, lw=0.9, zorder=2)
    for key, (name, (a, b)) in zip(KEYS, PERIODS.items()):
        m = res["dcc"]["rho_by_period"][key]["mean"]
        a, b = pd.Timestamp(a), min(pd.Timestamp(b), rho.index[-1])
        ax.plot([a, b], [m, m], color=INK2, lw=1.2, ls=(0, (6, 4)), zorder=3)
        ax.annotate(f"mean {m:.2f}", (a + (b - a) / 2, m), xytext=(0, -11), textcoords="offset points",
                    ha="center", color=INK, fontsize=8,
                    bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.85))
    ax.set_ylabel("Conditional correlation (DCC)")
    ax.set_ylim(-0.4, 0.7)
    ax.xaxis.set_major_locator(mdates.YearLocator(2))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.set_xlim(pd.Timestamp("2015-01-15"), pd.Timestamp("2026-12-31"))
    finish(fig, "fig2_dcc")


def fig_rolling():
    rol = pd.read_csv(RES / "rolling_spillover.csv", index_col=0, parse_dates=True)
    fig, ax = plt.subplots(figsize=(6.5, 3.2))
    bands(ax, top=1.01)
    for col, c, name in [("btc_to_ndx", BTC, "Bitcoin → NASDAQ-100"), ("ndx_to_btc", NDX, "NASDAQ-100 → Bitcoin")]:
        ax.plot(rol.index, rol[col], color=c, lw=1.5, label=name)
    ax.legend(loc="upper left", fontsize=8, handlelength=1.6)
    ax.set_ylabel("Directional spillover (%), 104-week window")
    ax.set_ylim(0, None)
    ax.xaxis.set_major_locator(mdates.YearLocator(2))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.set_xlim(pd.Timestamp("2015-01-15"), pd.Timestamp("2026-12-31"))
    finish(fig, "fig4_rolling")


def fig_periods(res):
    fig, ax = plt.subplots(figsize=(6.5, 3.2))
    labels = ["Full sample"] + list(PERIODS)
    keys = ["full"] + KEYS
    for j, (k, c, name, off) in enumerate([("btc_to_ndx", BTC, "Bitcoin → NASDAQ-100", -0.12),
                                           ("ndx_to_btc", NDX, "NASDAQ-100 → Bitcoin", 0.12)]):
        for i, key in enumerate(keys):
            s = res["spillover"][key]
            lo, hi = s[k + "_ci"]
            ax.plot([i + off, i + off], [lo, hi], color=c, lw=1.5, solid_capstyle="round")
            ax.plot(i + off, s[k], "o", ms=6, color=c, mec="white", mew=1.2, label=name if i == 0 else None)
    ax.set_xticks(range(len(labels)), labels)
    ax.grid(axis="x", visible=False)
    ax.set_ylabel("Spillover (%) with 95% bootstrap interval")
    ax.set_ylim(0, None)
    ax.legend(loc="upper left", fontsize=8, handlelength=1.0)
    finish(fig, "fig3_periods")


def main():
    res = json.loads((RES / "results.json").read_text())
    fig_vol()
    fig_dcc(res)
    fig_rolling()
    fig_periods(res)
    print("figures written to", FIG)


if __name__ == "__main__":
    main()
