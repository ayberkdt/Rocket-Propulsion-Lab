"""Draw the comparison figures of the acoustics and injection pages; matplotlib is an authoring dependency.

    PYTHONPATH=src python scripts/plot_acoustics_evidence.py

Writes ``docs/media/absorber-tuning.png`` and
``docs/media/validation-nitrous-oxide-flow.png``. Every curve is computed here with
the library; the published values come from
``tests/reference_data/injector_chamber_acoustics.json``.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from rocket_propulsion.acoustics.absorbers import AbsorberRing, CavityGas, QuarterWaveTube
from rocket_propulsion.acoustics.chamber_modes import AcousticChamber, chamber_modes
from rocket_propulsion.injection.flashing import FlashingInjector
from rocket_propulsion.injection.nitrous_oxide import nitrous_oxide

ROOT = Path(__file__).resolve().parents[1]
MEDIA = ROOT / "docs" / "media"
DATA = json.loads((ROOT / "tests" / "reference_data" / "injector_chamber_acoustics.json").read_text("utf-8"))

ORANGE, BLUE, GREEN = "#d55e00", "#0072b2", "#009e73"
INK, SECOND, GRID = "#24262b", "#5b5e66", "#e6e7ea"
AIR = CavityGas(1.2, 343.0, 1.4, 1.81e-5, 0.71)

plt.rcParams.update({
    # A static cut is needed: matplotlib draws a variable font at its lightest weight.
    "font.family": ["Source Sans 3 Static", "DejaVu Sans"], "font.size": 13, "text.color": INK, "axes.labelcolor": INK,
    "xtick.color": SECOND, "ytick.color": SECOND, "axes.edgecolor": SECOND, "axes.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
    "axes.grid": True, "axes.grid.axis": "y", "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "lines.linewidth": 2.0, "lines.solid_capstyle": "round", "ytick.major.size": 0, "savefig.facecolor": "white",
})


def _title(axis: plt.Axes, text: str) -> None:
    axis.set_title(text, loc="left", fontsize=13, pad=8)


def absorber_tuning() -> None:
    """Oschwald et al. 2008: the modes near 1T while one tube on the wall is lengthened."""
    case = DATA["oschwald_2008_absorber"]
    radius, diameter = case["chamber_radius_m"], case["absorber_diameter_m"]
    lengths = [0.72 + 0.005 * k for k in range(57)]
    lower, still, upper = [], [], []
    for ratio in lengths:
        ring = AbsorberRing(QuarterWaveTube(diameter, ratio * radius, 0.0, 0.0, AIR), 1,
                            0.5 * case["chamber_length_m"], diameter)
        chamber = AcousticChamber(radius, case["chamber_length_m"], AIR.sound_speed_m_s, AIR.density_kg_m3, 1.4,
                                  None, (), (ring,))
        modes = [mode for mode in chamber_modes(chamber, tangential_order=0, minimum_frequency_hz=600.0,
                                                maximum_frequency_hz=1500.0, damping_window=0.05)
                 if mode.tangential_order == 1 or mode.name.startswith("1T")]
        for store, mode in zip((lower, still, upper), modes, strict=True):
            store.append((mode.frequency_hz, -mode.growth_rate_s))
    figure, (top, bottom) = plt.subplots(2, 1, figsize=(8.2, 6.6), sharex=True, height_ratios=(1.25, 1.0))
    for store, color in ((upper, BLUE), (still, SECOND), (lower, ORANGE)):
        top.plot(lengths, [value[0] for value in store], color=color)
        bottom.plot(lengths, [value[1] for value in store], color=color)
    top.text(0.725, 1206.0, "upper coupled mode", va="bottom")
    top.text(0.725, 1010.0, "pressure node at the tube: not coupled", va="bottom")
    top.text(0.725, 966.0, "lower coupled mode", va="top")
    bottom.text(0.725, 49.0, "upper coupled mode", va="bottom")
    bottom.text(0.997, 43.0, "lower coupled mode", va="bottom", ha="right")
    tuned = case["tuned_length_over_radius_1T"]
    for axis in (top, bottom):
        axis.axvline(tuned, color=SECOND, linewidth=1.5, dashes=(6, 4), zorder=1)
    top.annotate(f"tuned length of Oschwald et al.:\na quarter wave of 1T, {tuned} R", (tuned, 1160.0), (8, 0),
                 textcoords="offset points", color=SECOND)
    _title(top, "Frequency of the modes near 1T (Hz)")
    _title(bottom, "Decay rate −α (1/s)")
    bottom.set_xlabel("Tube length / chamber radius (–)")
    bottom.set_ylim(0.0, 57.0)
    top.set_ylim(800.0, 1250.0)
    top.set_xlim(lengths[0], lengths[-1])
    figure.tight_layout(h_pad=1.6)
    figure.savefig(MEDIA / "absorber-tuning.png", dpi=200)
    plt.close(figure)


def nitrous_oxide_flow() -> None:
    """Three flow models of a 1.5 mm hole and the measured critical point."""
    case = DATA["nitrous_oxide_2021"]
    supply, area = case["upstream_pressure_pa"], 0.25 * math.pi * case["orifice_diameter_m"] ** 2
    injector = FlashingInjector(nitrous_oxide(), upstream_pressure_pa=supply, area_m2=area,
                                discharge_coefficient=case["water_discharge_coefficient"])
    curve = injector.curve(minimum_pressure_pa=1.0e6, points=80)
    scale = 1e3 * area * injector.discharge_coefficient
    drop = [1e-5 * (supply - point.chamber_pressure_pa) for point in curve]
    figure, axis = plt.subplots(figsize=(8.2, 4.9))
    for name, color, label, x, y in (
            ("incompressible_flux_kg_m2_s", BLUE, "single-phase incompressible", 18.8, 85.5),
            ("nonequilibrium_flux_kg_m2_s", GREEN, "nonequilibrium (Dyer, Solomon)", 22.5, 65.0),
            ("equilibrium_flux_kg_m2_s", ORANGE, "homogeneous equilibrium", 22.5, 46.6)):
        axis.plot(drop, [scale * getattr(point, name) for point in curve], color=color)
        axis.text(x, y, label, va="center")
    x, y = 1e-5 * case["critical_pressure_drop_pa"], 1e3 * case["critical_mass_flow_kg_s"]
    axis.errorbar([x], [y], xerr=1e-5 * case["critical_pressure_drop_uncertainty_pa"],
                  yerr=1e3 * case["critical_mass_flow_uncertainty_kg_s"], color=INK, marker="o", markersize=8,
                  capsize=4, linewidth=1.5, zorder=5)
    axis.annotate(f"measured critical point\n{y:.1f} ± {1e3 * case['critical_mass_flow_uncertainty_kg_s']:.1f} g/s at "
                  f"{x:.1f} ± {1e-5 * case['critical_pressure_drop_uncertainty_pa']:.1f} bar", (x, y), (18.6, 25.6),
                  arrowprops={"arrowstyle": "-", "color": SECOND, "shrinkB": 8}, va="center")
    _title(axis, "Mass flow through one 1.5 mm hole (g/s)")
    axis.set_xlabel("Pressure drop from 45 bar, saturated N₂O (bar)")
    axis.set_xlim(0.0, 35.0)
    axis.set_ylim(0.0, 90.0)
    figure.tight_layout()
    figure.savefig(MEDIA / "validation-nitrous-oxide-flow.png", dpi=200)
    plt.close(figure)


if __name__ == "__main__":
    absorber_tuning()
    nitrous_oxide_flow()
