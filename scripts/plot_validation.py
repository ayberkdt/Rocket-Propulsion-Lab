"""Draw the figures of the reports in ``validation/`` from the stored results; matplotlib is an authoring dependency.

    PYTHONPATH=src python -m scripts.plot_validation [CASE]

Nothing is calculated here. The figures go into the folder of the case.
"""

from __future__ import annotations

import argparse
import statistics
from collections.abc import Callable
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from validation import protocol, tables

ORANGE, BLUE, GREEN, BAND = "#d55e00", "#0072b2", "#009e73", "#e9ebee"
INK, SECOND, GRID = "#24262b", "#5b5e66", "#e6e7ea"

plt.rcParams.update({
    # A static cut is needed: matplotlib draws a variable font at its lightest weight.
    "font.family": ["Source Sans 3 Static", "DejaVu Sans"], "font.size": 13, "text.color": INK, "axes.labelcolor": INK,
    "xtick.color": SECOND, "ytick.color": SECOND, "axes.edgecolor": SECOND, "axes.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
    "axes.grid": True, "axes.grid.axis": "y", "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "lines.linewidth": 2.0, "lines.solid_capstyle": "round", "ytick.major.size": 0, "savefig.facecolor": "white",
})


def _save(figure: plt.Figure, case: str, name: str) -> None:
    figure.tight_layout()
    figure.savefig(protocol.FOLDER / case / name, dpi=160)
    plt.close(figure)


def jpl_heat_transfer() -> None:
    """Film coefficient over the measured one along the nozzle, turbulent tests."""
    rows = [row for row in tables.result("jpl_nozzle")["rows"] if row["quantity"] == "heat_transfer_coefficient"
            and row["condition"]["group"] == "turbulent"]
    figure, axis = plt.subplots(figsize=(8.2, 5.2))
    axis.axhspan(0.92, 1.08, color=BAND, zorder=0, label="smallest error of the measurement, ±8 %")
    axis.axhline(1.0, color=SECOND, linewidth=1.5, dashes=(6, 4), zorder=1)
    for model, color, label, shift in (("bartz", ORANGE, "Bartz, as the library uses it", -0.004),
                                       ("pipe_flow", BLUE, "pipe-flow formula", 0.004)):
        plugs: dict[tuple[float, str], list[float]] = {}
        for row in rows:
            if row["condition"]["model"] == model:
                plugs.setdefault((row["condition"]["z_over_length"], row["condition"]["plug"]), []).append(
                    1.0 + row["relative_difference"])
        for (place, _), values in sorted(plugs.items()):
            axis.plot([place + shift] * 2, [min(values), max(values)], color=color, linewidth=1.5, alpha=0.55)
        axis.plot([place + shift for place, _ in sorted(plugs)],
                  [statistics.median(plugs[key]) for key in sorted(plugs)], "o", color=color, markersize=7,
                  markeredgecolor="white", markeredgewidth=1.0, label=label)
    axis.axvline(0.603, color=SECOND, linewidth=0.8)
    axis.text(0.609, 0.62, "throat", color=SECOND, va="bottom")
    axis.set_title("Computed over measured film coefficient, 27 turbulent tests: median and range", loc="left", fontsize=13,
                   pad=62)
    axis.set_xlabel("Axial position z/L")
    axis.set_ylim(0.6, 2.3)
    axis.set_xlim(0.1, 0.96)
    handles, labels = axis.get_legend_handles_labels()
    order = [labels.index(name) for name in ("Bartz, as the library uses it", "pipe-flow formula",
                                             "smallest error of the measurement, ±8 %")]
    axis.legend([handles[k] for k in order], [labels[k] for k in order], frameon=False, loc="lower left",
                bbox_to_anchor=(-0.02, 1.0), ncol=2, columnspacing=1.6, handletextpad=0.6)
    _save(figure, "jpl_nozzle", "heat_transfer.png")


def jpl_wall_pressure() -> None:
    """Wall pressure along the nozzle and its difference to the measurement."""
    rows = [row for row in tables.result("jpl_nozzle")["rows"] if row["quantity"] == "wall_pressure"
            and row["condition"]["group"] == "1500 R"]
    figure, (top, bottom) = plt.subplots(2, 1, figsize=(8.2, 6.8), sharex=True, height_ratios=(1.5, 1.0))
    for model, color, label in (("one_dimensional", BLUE, "one-dimensional flow"),
                                ("contour_flow", ORANGE, "marched flow behind the throat"),
                                ("throat_expansion", GREEN, "throat expansion of Hall")):
        members = [row for row in rows if row["condition"]["model"] == model]
        place = [row["condition"]["z_over_length"] for row in members]
        top.plot(place, [row["computed"] for row in members], color=color, label=label)
        bottom.plot(place, [100.0 * row["relative_difference"] for row in members], "o-", color=color, markersize=5,
                    linewidth=1.5)
    measured = [row for row in rows if row["condition"]["model"] == "one_dimensional"]
    top.plot([row["condition"]["z_over_length"] for row in measured], [row["measured"] for row in measured], "o",
             color=INK, markersize=6, markeredgecolor="white", markeredgewidth=0.8, label="measured, median of the tests")
    for axis in (top, bottom):
        axis.axvline(0.603, color=SECOND, linewidth=0.8)
    top.text(0.597, 0.02, "throat", color=SECOND, va="bottom", ha="right")
    top.set_title("Wall pressure over stagnation pressure, stagnation temperature 1500 °R", loc="left", fontsize=13)
    bottom.set_title("Computed against measured, %", loc="left", fontsize=13)
    bottom.axhline(0.0, color=SECOND, linewidth=1.5, dashes=(6, 4), zorder=1)
    bottom.set_xlabel("Axial position z/L")
    top.set_ylim(0.0, 1.03)
    top.set_xlim(0.1, 1.0)
    top.legend(frameon=False, loc="upper right")
    _save(figure, "jpl_nozzle", "wall_pressure.png")


FIGURES: dict[str, tuple[Callable[[], Any], ...]] = {"jpl_nozzle": (jpl_heat_transfer, jpl_wall_pressure)}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("case", nargs="?", choices=sorted(FIGURES))
    chosen = parser.parse_args().case
    for case, figures in FIGURES.items():
        if chosen in (None, case):
            for draw in figures:
                draw()


if __name__ == "__main__":
    main()
