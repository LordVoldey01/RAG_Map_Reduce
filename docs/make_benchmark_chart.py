"""Render the ingestion benchmark figure from the COMP4651 report numbers.

Produces light and dark variants so the README reads correctly in both GitHub themes.
Run:  python docs/make_benchmark_chart.py
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

OUT_DIR = Path(__file__).resolve().parent

# --- measurements (end-to-end ingestion, seconds) -------------------------
SIZE_MB    = [0.179, 8.9,    15.5,   33.6,   42.4,   85.8]
FILES      = [8,     16,     24,     48,     72,     144]
MAPREDUCE  = [10.14, 146.95, 190.38, 379.07, 454.01, 742.88]
SEQUENTIAL = [1.76,  106.82, 193.06, 411.56, 514.41, 1023.02]
SPEEDUP    = [s / m for s, m in zip(SEQUENTIAL, MAPREDUCE)]

THEMES = {
    "light": dict(
        surface="#fcfcfb", primary="#0b0b0b", secondary="#52514e", muted="#898781",
        grid="#e1e0d9", baseline="#c3c2b7", mapreduce="#2a78d6", sequential="#eb6834",
    ),
    "dark": dict(
        surface="#1a1a19", primary="#ffffff", secondary="#c3c2b7", muted="#898781",
        grid="#2c2c2a", baseline="#383835", mapreduce="#3987e5", sequential="#d95926",
    ),
}

FONT = ["Segoe UI", "DejaVu Sans"]

# 42.4 sits only 0.1 of a decade from 33.6 — labelling both collides on a log axis.
TICKS = [0.179, 8.9, 15.5, 33.6, 85.8]


def style_axes(ax, t):
    ax.set_facecolor(t["surface"])
    ax.grid(True, which="major", color=t["grid"], linewidth=0.8, zorder=0)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(t["baseline"])
        ax.spines[side].set_linewidth(1.0)
    ax.tick_params(colors=t["muted"], labelsize=9, length=0)


def render(mode):
    t = THEMES[mode]
    plt.rcParams["font.family"] = FONT

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.6), dpi=150)
    fig.patch.set_facecolor(t["surface"])

    # ---- panel 1: absolute ingestion time ---------------------------------
    ax1.plot(SIZE_MB, MAPREDUCE, color=t["mapreduce"], linewidth=2,
             marker="o", markersize=7, markeredgecolor=t["surface"],
             markeredgewidth=2, label="MapReduce (8 Ray workers)", zorder=3)
    ax1.plot(SIZE_MB, SEQUENTIAL, color=t["sequential"], linewidth=2,
             marker="o", markersize=7, markeredgecolor=t["surface"],
             markeredgewidth=2, label="Sequential", zorder=3)

    ax1.set_xscale("log")
    ax1.set_title("Ingestion time", color=t["primary"], fontsize=13,
                  fontweight="600", pad=12, loc="left")
    ax1.set_xlabel("Corpus size (MB, log scale)", color=t["secondary"], fontsize=10, labelpad=8)
    ax1.set_ylabel("Seconds", color=t["secondary"], fontsize=10, labelpad=8)
    ax1.xaxis.set_major_formatter(FuncFormatter(
        lambda v, _: f"{v:g}" if v >= 1 else f"{v:.2g}"))
    ax1.set_xticks(TICKS)
    style_axes(ax1, t)

    leg = ax1.legend(frameon=False, fontsize=9.5, loc="upper left")
    for txt in leg.get_texts():
        txt.set_color(t["secondary"])

    # ---- panel 2: speedup, with the crossover called out -------------------
    ax2.axhline(1.0, color=t["baseline"], linewidth=1.5, linestyle=(0, (5, 4)), zorder=1)
    ax2.plot(SIZE_MB, SPEEDUP, color=t["mapreduce"], linewidth=2,
             marker="o", markersize=7, markeredgecolor=t["surface"],
             markeredgewidth=2, zorder=3)

    ax2.set_xscale("log")
    ax2.set_title("MapReduce speedup over sequential",
                  color=t["primary"], fontsize=13, fontweight="600", pad=12, loc="left")
    ax2.set_xlabel("Corpus size (MB, log scale)", color=t["secondary"], fontsize=10, labelpad=8)
    ax2.set_ylabel("Speedup  (sequential ÷ MapReduce)", color=t["secondary"], fontsize=10, labelpad=8)
    ax2.xaxis.set_major_formatter(FuncFormatter(
        lambda v, _: f"{v:g}" if v >= 1 else f"{v:.2g}"))
    ax2.set_xticks(TICKS)
    ax2.set_ylim(0, 1.62)
    style_axes(ax2, t)

    # break-even label sits on the reference line, away from the curve
    ax2.text(0.32, 1.05, "break-even", color=t["muted"], fontsize=9, va="bottom")

    # direct labels on the two endpoints — the story of the panel.
    # Left label goes to the RIGHT of its point so it stays inside the axes.
    ax2.annotate("0.17× — 5.8× slower", xy=(SIZE_MB[0], SPEEDUP[0]),
                 xytext=(12, -2), textcoords="offset points",
                 color=t["secondary"], fontsize=9, ha="left", va="center")
    ax2.annotate("1.38×", xy=(SIZE_MB[-1], SPEEDUP[-1]),
                 xytext=(-8, -18), textcoords="offset points",
                 color=t["secondary"], fontsize=9, ha="center")

    fig.suptitle(
        "Distributed RAG ingestion only pays off past ~15 MB",
        color=t["primary"], fontsize=15, fontweight="600", x=0.008, y=0.975, ha="left")
    fig.text(0.008, 0.895,
             "Plain-text corpora · single host · Ray pinned to 8 workers · one run per point",
             color=t["muted"], fontsize=9, ha="left")

    fig.tight_layout(rect=[0, 0, 1, 0.86])
    out = OUT_DIR / f"benchmark-{mode}.png"
    fig.savefig(out, facecolor=t["surface"], bbox_inches="tight", pad_inches=0.35)
    plt.close(fig)
    print("wrote", out)


if __name__ == "__main__":
    for m in THEMES:
        render(m)
