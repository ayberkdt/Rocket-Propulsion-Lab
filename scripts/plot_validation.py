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


def ring_frequencies() -> None:
    """Coupled modes of the cylinder over the length of the tubes."""
    figure, axis = plt.subplots(figsize=(8.2, 5.2))
    axis.grid(axis="x", visible=False)
    for mode, color, label in (("1R-", GREEN, "1R−"), ("2T-", ORANGE, "2T−"), ("1T-", BLUE, "1T−")):
        rows = sorted((row for row in tables.result("cold_absorber")["rows"] if row["quantity"] == "frequency"
                       and row["condition"]["group"] == mode and row["split"] == tables.RING_SPLIT),
                      key=lambda row: row["condition"]["length_over_radius"])
        lengths = [row["condition"]["length_over_radius"] for row in rows]
        axis.plot(lengths, [row["computed"] for row in rows], color=color)
        axis.plot(lengths, [row["measured"] for row in rows], "o", color=color, markersize=6, markeredgecolor="white",
                  markeredgewidth=0.8)
        axis.text(-0.015, rows[0]["computed"], label, color=INK, ha="right", va="center")
    axis.set_title("Frequency of the lowest coupled modes, Hz: signs measured, lines computed", loc="left", fontsize=13)
    axis.set_xlabel("Tube length / chamber radius")
    axis.set_xlim(-0.07, 0.95)
    axis.set_ylim(600.0, 2000.0)
    _save(figure, "cold_absorber", "frequencies.png")


def ring_decay() -> None:
    """Decay rates of four modes with the band of the computation."""
    stored = [row for row in tables.result("cold_absorber")["rows"] if row["quantity"] == "decay_rate"
              and row["split"] == tables.RING_SPLIT and "thick" in row["condition"]["group"]]
    figure, axes = plt.subplots(2, 2, figsize=(8.2, 6.4), sharex=True)
    for axis, mode in zip(axes.flat, ("1T-", "1T+", "2T-", "2T+"), strict=True):
        rows = [row for row in stored if row["condition"]["mode"] == mode]
        lengths = [row["condition"]["length_over_radius"] for row in rows]
        axis.fill_between(lengths, [row["band"][0] for row in rows], [row["band"][1] for row in rows], color=BAND, linewidth=0,
                          label="with the bare chamber")
        axis.plot(lengths, [row["computed"] for row in rows], color=BLUE, label="computed, tubes alone")
        axis.plot(lengths, [row["measured"] for row in rows], "o", color=INK, markersize=6, markeredgecolor="white",
                  markeredgewidth=0.8, label="measured")
        axis.set_title(mode.replace("-", "−"), loc="left", fontsize=13)
        axis.set_ylim(0.0, None)
        axis.set_xlim(0.05, 0.85)
    for axis in axes[1]:
        axis.set_xlabel("Tube length / chamber radius")
    handles, labels = axes[0][0].get_legend_handles_labels()
    figure.suptitle("Decay rate of the pressure amplitude, 1/s, thick end plates", x=0.02, ha="left", fontsize=13, y=0.985)
    figure.legend(handles, labels, frameon=False, loc="upper left", bbox_to_anchor=(0.01, 0.96), ncol=3, columnspacing=1.4,
                  handletextpad=0.6)
    figure.tight_layout(rect=(0.0, 0.0, 1.0, 0.92))
    figure.savefig(protocol.FOLDER / "cold_absorber" / "decay.png", dpi=160)
    plt.close(figure)


def liner_impedance() -> None:
    """Impedance of the liner over frequency for the printed and the fitted depth."""
    stored = tables.result("ct57")
    figure, axes = plt.subplots(1, 2, figsize=(8.2, 4.6), sharex=True)
    for axis, name, title in zip(axes, ("resistance", "reactance"), ("Resistance over ρc", "Reactance over ρc"), strict=True):
        for split, color, label in (("dimensions of 2005", BLUE, "computed, printed depth 85.6 mm"),
                                    ("depth from 1000 Hz", ORANGE, "computed, depth fitted at 1000 Hz")):
            curve = stored["extra"]["curves"][split]
            axis.plot(curve["frequency_hz"], curve[name], color=color, label=label)
        for code, face, label in (("2D-FEM", INK, "measured, first code"), ("Q3D-FEM", "white", "measured, second code")):
            rows = [row for row in stored["rows"] if row["quantity"] == name and row["condition"]["group"] == code
                    and row["split"] == "dimensions of 2005"]
            axis.plot([row["condition"]["frequency_hz"] for row in rows], [row["measured"] for row in rows], "o", color=INK,
                      markerfacecolor=face, markersize=6, markeredgewidth=1.2, label=label)
        axis.set_title(title, loc="left", fontsize=13)
        axis.set_xlabel("Frequency, Hz")
        axis.set_xticks([500, 1000, 1500, 2000, 2500, 3000])
    axes[0].set_ylim(0.0, None)
    axes[1].axhline(0.0, color=SECOND, linewidth=0.8, zorder=1)
    handles, labels = axes[0].get_legend_handles_labels()
    figure.legend(handles, labels, frameon=False, loc="upper left", bbox_to_anchor=(0.01, 1.0), ncol=2, columnspacing=1.6,
                  handletextpad=0.6)
    figure.tight_layout(rect=(0.0, 0.0, 1.0, 0.87))
    figure.savefig(protocol.FOLDER / "ct57" / "impedance.png", dpi=160)
    plt.close(figure)


FIGURES: dict[str, tuple[Callable[[], Any], ...]] = {
    "cold_absorber": (ring_frequencies, ring_decay), "ct57": (liner_impedance,),
    "jpl_nozzle": (jpl_heat_transfer, jpl_wall_pressure),
}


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
