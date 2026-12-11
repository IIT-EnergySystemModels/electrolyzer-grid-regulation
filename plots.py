"""
Generates the figures of the paper from the results of main.py.

    python plots.py
"""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

from main import COUNTRY, FLH_DEDICATED, THRESHOLD, YEAR
from model import LHV_H2, RESULTS_DIR, Case

FIGURES_DIR = Path(__file__).parent / "figures"

PALETTE = sns.color_palette("colorblind")

# Stacked components of utilization: column -> (legend, color)
COMPONENTS = {
    "FLH_RFNBO_DC": ("RFNBO (dedicated renewables)", PALETTE[0]),
    "FLH_RFNBO_GRID": ("RFNBO (grid)", PALETTE[3]),
    "FLH_LC_GRID": ("LCH (grid)", PALETTE[2]),
}

# Method names shown in the figures
METHOD_LABELS = {"A": "A", "A_BZ": "A-BZ", "B": "B", "B_actual": "B-actual", "C": "C"}

LABEL_FLH = "Total FLH (h/year)"
LABEL_DEDICATED = "FLH from dedicated renewables"
LABEL_GHG = "GHG emissions (gCO$_2$eq/MJ H$_2$)"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def select(summary, method, aggregation="monthly", threshold=THRESHOLD):
    """Results of one regulatory setup, one row per FLH_DEDICATED value."""
    if method == "C":
        aggregation = "monthly"   # method C does not depend on the aggregation
    df = summary[(summary["method"] == method)
                 & (summary["aggregation"] == aggregation)
                 & np.isclose(summary["emission_allowed"], threshold)]
    return df.set_index("flh_dedicated").loc[FLH_DEDICATED]



def stacked_bars(ax, x, df, width, **style):
    """Stacked FLH bars with the total on top."""
    bottom = np.zeros(len(df))
    for column, (_, color) in COMPONENTS.items():
        ax.bar(x, df[column], width, bottom=bottom, color=color,
               edgecolor="black", linewidth=0.5, **style)
        bottom += df[column].to_numpy()
    for xi, total in zip(x, bottom):
        ax.text(xi, total + 60, f"{total:.0f}", ha="center", va="bottom", fontsize=7)


def component_handles():
    return [Patch(facecolor=color, edgecolor="black", linewidth=0.5, label=label)
            for label, color in COMPONENTS.values()]


def marker_handle(label, marker="o"):
    return Line2D([], [], linestyle="none", marker=marker, color="black",
                  markersize=5, label=label)


def group_separators(ax, n_groups):
    for i in range(n_groups - 1):
        ax.axvline(i + 0.5, color="grey", linestyle="--", linewidth=0.8,
                   alpha=0.6, zorder=0)


def save(fig, name):
    FIGURES_DIR.mkdir(exist_ok=True)
    fig.savefig(FIGURES_DIR / f"{name}.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------

def plot_methods(summary, methods, name, width, threshold=THRESHOLD):
    """Utilization and emission intensity by allocation method."""
    step = width + 0.04
    groups = np.arange(len(FLH_DEDICATED))

    fig, ax = plt.subplots(figsize=(8, 5))
    ax_ghg = ax.twinx()
    ticks = []
    for i, method in enumerate(methods):
        df = select(summary, method, threshold=threshold)
        x = groups + (i - (len(methods) - 1) / 2) * step
        stacked_bars(ax, x, df, width)
        ax_ghg.scatter(x, df["intensity_gCO2_MJ"], color="black", s=20, zorder=5,
                       clip_on=False)
        ticks += [(xi, METHOD_LABELS[method]) for xi in x]

    group_separators(ax, len(groups))
    ax.set_xlim(-0.5, len(groups) - 0.5)
    ax.set_ylim(0, 11000)
    ax.set_ylabel(LABEL_FLH)
    ax_ghg.set_ylim(0, 33)
    ax_ghg.set_ylabel(LABEL_GHG)
    ax.set_xticks([x for x, _ in ticks], [label for _, label in ticks], fontsize=8)
    ax.tick_params(axis="x", length=0)

    # Second x axis with the plant configurations
    ax_flh = ax.secondary_xaxis("bottom")
    ax_flh.set_xticks(groups, FLH_DEDICATED)
    ax_flh.spines["bottom"].set_position(("outward", 25))
    ax_flh.set_xlabel(LABEL_DEDICATED)
    for axis in (ax, ax_ghg):
        axis.spines["top"].set_visible(False)

    fig.legend(handles=component_handles() + [marker_handle(LABEL_GHG)],
               loc="upper center", bbox_to_anchor=(0.5, -0.06), ncols=4, fontsize=8)
    save(fig, name)


def plot_monthly(name, method="B", flh=2000, threshold=THRESHOLD):
    """Monthly utilization and emission intensity of one plant."""
    case = Case(YEAR, COUNTRY, flh, method, emission_allowed=threshold).name
    df = pd.read_csv(RESULTS_DIR / f"{case}_monthly.csv").iloc[:-1]   # without Total
    y = np.arange(len(df))

    fig, ax = plt.subplots(figsize=(10, 6))
    ax_ghg = ax.twiny()
    left = np.zeros(len(df))
    for column, (_, color) in COMPONENTS.items():
        ax.barh(y, df[column], 0.6, left=left, color=color, edgecolor="black",
                linewidth=0.5, zorder=3)
        left += df[column].to_numpy()
    for yi, total in zip(y, left):
        ax.text(total + 8, yi, f"{total:.0f}", va="center", fontsize=9)
    ax.plot(df["hours"], y, linestyle="none", marker="|", markersize=20,
            markeredgewidth=2.5, color="red", zorder=4)

    limit = threshold
    ax_ghg.scatter(df["intensity_gCO2_MJ"], y, color="black", s=40, zorder=5)
    ax_ghg.axvline(limit, color="black", linestyle=":", linewidth=1.5)

    ax.set_xlim(0, 860)
    ax.set_xlabel("Total FLH (h/month)")
    ax.set_yticks(y, MONTHS)
    ax.invert_yaxis()
    ax.grid(axis="x", linestyle="--", alpha=0.3, zorder=0)
    ax_ghg.set_xlim(0, limit * 1.35)
    ax_ghg.set_xlabel(LABEL_GHG)

    handles = component_handles() + [
        Line2D([], [], linestyle="none", marker="|", markersize=12,
               markeredgewidth=2.5, color="red", label="Hours in the month"),
        marker_handle(LABEL_GHG),
        Line2D([], [], linestyle=":", color="black",
               label=f"GHG threshold ({limit:.1f} gCO$_2$eq/MJ)"),
    ]
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 0.02),
               ncols=3, fontsize=9)
    save(fig, name)


def plot_monthly_vs_hourly(summary, name, threshold=THRESHOLD):
    """Effect of the temporal aggregation, one panel per allocation method."""
    methods = ["A", "B", "B_actual", "C"]
    width, offset, hatch = 0.35, 0.2, "///"
    groups = np.arange(len(FLH_DEDICATED))

    fig, axes = plt.subplots(1, len(methods), figsize=(4.4 * len(methods), 5),
                             sharey=True)
    for ax, method in zip(axes, methods):
        ax_ghg = ax.twinx()
        monthly = select(summary, method, "monthly", threshold)
        hourly = select(summary, method, "hourly", threshold)
        stacked_bars(ax, groups - offset, monthly, width)
        stacked_bars(ax, groups + offset, hourly, width, hatch=hatch, alpha=0.7)
        ax_ghg.scatter(groups - offset, monthly["intensity_gCO2_MJ"],
                       color="black", marker="o", s=30, zorder=5, clip_on=False)
        ax_ghg.scatter(groups + offset, hourly["intensity_gCO2_MJ"],
                       color="black", marker="^", s=30, zorder=5, clip_on=False)

        group_separators(ax, len(groups))
        ax.set_title(f"Method {METHOD_LABELS[method]}")
        ax.set_xticks(groups, FLH_DEDICATED)
        ax.set_xlabel(LABEL_DEDICATED)
        ax.set_ylim(0, 9500)
        ax_ghg.set_ylim(0, 28.5)
        ax_ghg.set_yticks(np.arange(0, 28, 3))
        if ax is axes[-1]:
            ax_ghg.set_ylabel(LABEL_GHG)
        else:
            ax_ghg.set_yticklabels([])
        for axis in (ax, ax_ghg):
            axis.spines["top"].set_visible(False)
    axes[0].set_ylabel(LABEL_FLH)

    handles = component_handles() + [
        Patch(facecolor="white", edgecolor="black", label="Monthly aggregation"),
        Patch(facecolor="white", edgecolor="black", hatch=hatch,
              label="Hourly aggregation"),
        marker_handle("GHG emissions (monthly)", "o"),
        marker_handle("GHG emissions (hourly)", "^"),
    ]
    fig.tight_layout()
    fig.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, 0.01),
               ncols=4, fontsize=9)
    save(fig, name)


def plot_steps(summary, setups, changes, name, threshold=THRESHOLD):
    """
    Total FLH along a sequence of regulatory setups, one panel per plant.

    setups   list of (method, aggregation)
    changes  list of (text, color) with what changes between consecutive setups
    """
    steps = [(f"{METHOD_LABELS[method]}\n({aggregation})",
              select(summary, method, aggregation, threshold))
             for method, aggregation in setups]
    x = np.arange(len(steps))
    ymax = max(df["FLH_total"].max() for _, df in steps) * 1.15

    fig, axes = plt.subplots(1, len(FLH_DEDICATED), figsize=(10, 4), sharey=True)
    for ax, flh, color in zip(axes, FLH_DEDICATED, PALETTE):
        totals = [df.loc[flh, "FLH_total"] for _, df in steps]
        ax.plot(x, totals, color=color, marker="o", markersize=8, linewidth=2.2,
                clip_on=False, zorder=3)
        for xi, total in zip(x, totals):
            ax.text(xi, total + ymax * 0.02, f"{total:.0f}", ha="center",
                    va="bottom", fontsize=9)
        for xi in (0.5, 1.5):
            ax.axvline(xi, color="grey", linestyle=":", linewidth=1, alpha=0.5)
        ax.set_xticks(x)
        ax.set_xticklabels([label for label, _ in steps], fontsize=9)
        ax.set_xlim(-0.3, 2.3)
        ax.set_ylim(0, ymax)
        ax.set_title(f"{LABEL_DEDICATED} = {flh}", fontsize=10)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
    axes[0].set_ylabel(LABEL_FLH)
    fig.tight_layout()

    # Sequence of changes, below the panels
    for xi, (label, _) in zip((0.26, 0.52, 0.78), steps):
        fig.text(xi, -0.06, label, ha="center", va="center", fontsize=10,
                 weight="bold")
    for xi, (text, color) in zip((0.39, 0.65), changes):
        fig.text(xi, -0.06, text, ha="center", va="center", fontsize=10,
                 style="italic", color=color)
        for arrow in (xi - 0.07, xi + 0.07):
            fig.text(arrow, -0.06, "\u2192", ha="center", va="center", fontsize=14,
                     weight="bold")
    save(fig, name)


if __name__ == "__main__":
    summary = pd.read_csv(RESULTS_DIR / "summary.csv")
    temporal = ("temporal\naggregation", "#1f77b4")

    # Main text, threshold THRESHOLD (25.4 gCO2eq/MJ)
    plot_methods(summary, ["A", "B", "C"], "Figure_2_allocation_methods", width=0.17)
    plot_monthly("Figure_3_monthly_profile_method_B")
    plot_methods(summary, ["B", "B_actual"], "Figure_5_day_ahead_vs_actual", width=0.35)
    plot_monthly_vs_hourly(summary, "Figure_6_temporal_aggregation")
    plot_steps(summary,
        [("B_actual", "hourly"), ("B", "hourly"), ("B", "monthly")],
        [("day-ahead vs\nactual", "#d62728"), temporal],
        "Figure_7_day_ahead_and_temporal_effects")
    plot_steps(summary,
               [("A", "hourly"), ("A", "monthly"), ("A_BZ", "monthly")],
               [temporal, ("spatial\nzoning", "#d62728")],
               "Figure_8_geographical_scope")

    # Appendix C, regulatory threshold without the downstream margin
    plot_methods(summary, ["A", "B", "C"], "Figure_C1_allocation_methods_threshold_28_2",
                 width=0.17, threshold=28.2)

    print(f"Figures saved in {FIGURES_DIR}")