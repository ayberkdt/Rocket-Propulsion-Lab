"""Do cold streams and hot gas move together in a transverse sound wave? The simplest closure, and what it predicts.

    PYTHONPATH=src python -m research.r2_common_motion.slip --write

The library lets dense propellant and burned gas move with one velocity. Here they exchange momentum with one time
constant ``tau``. The density that a wave across the streams feels is then

    rho(s) = rho_free + (rho_locked - rho_free)/(1 + s tau)

``rho_locked`` is the mean density. ``rho_free`` belongs to round streams that the gas flows around without friction, in
the closed form for a dilute array of cylinders. Along the axis ``1/rho_free`` is the volume mean of ``1/rho``. ``tau = 0``
is the model of the library, ``tau`` without limit the free flow; both limits lose no energy, everything between does.

The chamber is closed and the mean flow is left out: that costs 1 % of the frequency, and the damping that is
calculated here is the part from the slip alone.
"""

from __future__ import annotations

import argparse
import cmath
import json
import math
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from itertools import pairwise
from pathlib import Path
from typing import Any

from rocket_propulsion.api.routes import dispatch_calculation
from rocket_propulsion.injection.injected_state import injected_state, vapor_state
from validation.bkd import comparison as bkd

HERE = Path(__file__).resolve().parent
RESULT = HERE / "result.json"
SOURCE = HERE.parents[1] / "tests" / "reference_data" / "injector_chamber_acoustics.json"
#: Zeros of the derivative of J_1 to J_4: first radial order of 1T to 4T.
EIGENVALUES = (1.8411837813406593, 3.0542369282271403, 4.201188941210528, 5.317553126083994)
CELLS = 80
#: Frequency with the mean flow over that without, from the library at LP1 (0.987 to 0.997).
FLOW = 0.995


@dataclass(frozen=True, slots=True)
class Streams:
    """Chamber and both streams at one operating point."""

    length: float
    radius: float
    hot_density: float
    hot_speed: float
    cold_density: float
    cold_speed: float
    cold_share: float


@cache
def data() -> dict[str, Any]:
    return dict(json.loads(SOURCE.read_text("utf-8")))


@cache
def streams(point: str) -> Streams:
    """Operating point of the BKD with the gas states of the library."""
    wanted = bkd.request(data(), point, 1, {"gas_profile": "layered"})
    chamber = dispatch_calculation(bkd.ROUTE, wanted)["chamber"]
    pressure = float(str(wanted["chamber_pressure_pa"]))
    cold = (vapor_state("methane", pressure_pa=pressure) if point in bkd.NATURAL_GAS else
            injected_state("parahydrogen", temperature_k=float(str(wanted["fuel_temperature_k"])), pressure_pa=pressure))
    return Streams(float(str(wanted["chamber_length_m"])), float(str(wanted["chamber_radius_m"])), chamber["density_kg_m3"],
                   chamber["sound_speed_m_s"], cold.density_kg_m3, cold.sound_speed_m_s, 1.0 / (1.0 + float(str(wanted["oxidizer_fuel_ratio"]))))


def densities(item: Streams, burned: float) -> tuple[float, float, float, float]:
    """Locked density, free density across and along the streams, and compressibility, where a share ``burned`` has burned."""
    flow = burned + (1.0 - burned) * item.cold_share
    hot, cold = burned / item.hot_density, (1.0 - burned) * item.cold_share / item.cold_density
    volume = hot + cold
    part = cold / volume
    total, difference = item.cold_density + item.hot_density, item.cold_density - item.hot_density
    across = item.hot_density * (total + part * difference) / (total - part * difference)
    along = 1.0 / ((1.0 - part) / item.hot_density + part / item.cold_density)
    stiffness = (hot / (item.hot_density * item.hot_speed ** 2) + cold / (item.cold_density * item.cold_speed ** 2)) / volume
    return flow / volume, across, along, stiffness


def characteristic(item: Streams, flame: float, tau: float, order: int) -> Callable[[complex], complex]:
    """Slope of the pressure at the nozzle for a closed injector face; zero at the modes of ``order`` T."""
    step = item.length / CELLS
    cells = [densities(item, min((k + 0.5) / CELLS / flame, 1.0)) for k in range(CELLS)]
    across = (EIGENVALUES[order - 1] / item.radius) ** 2

    def function(s: complex) -> complex:
        p, q = 1.0 + 0j, 0j  # pressure, and its slope over the density
        factor = 1.0 / (1.0 + s * tau)
        for locked, free, free_along, stiffness in cells:
            density, along = free + (locked - free) * factor, free_along + (locked - free_along) * factor
            wave = cmath.sqrt(along * (across / density + s * s * stiffness))
            x = wave * step
            c, d = cmath.cosh(x), cmath.sinh(x) / wave if abs(x) > 1e-9 else step
            p, q = p * c + q * along * d, q * c + p * wave * wave * d / along
        return q

    return function


def mode(item: Streams, flame: float, tau: float, order: int) -> complex:
    """Lowest mode of one tangential order, followed from locked streams to ``tau``."""
    function = characteristic(item, flame, 0.0, order)
    scale = EIGENVALUES[order - 1] / item.radius
    omega = scale * min(item.cold_speed, item.hot_speed) * 0.3
    step, value = 0.004 * scale * item.hot_speed, function(1j * omega).real
    while value * (new := function(1j * (omega + step)).real) > 0.0:
        omega, value = omega + step, new
    low, high = omega, omega + step
    for _ in range(60):
        middle = 0.5 * (low + high)
        low, high = (middle, high) if value * function(1j * middle).real > 0.0 else (low, middle)
    s = 1j * low
    if tau > 0.0:
        path = [t for t in (10.0 ** (-7.0 + 0.1 * k) for k in range(60)) if t < tau]
        for now in (*path, tau):
            s = _secant(characteristic(item, flame, now, order), s)
    return s


def _secant(function: Callable[[complex], complex], start: complex) -> complex:
    one, two = start, start * (1.0 + 1e-6) - 1e-6 * abs(start)
    f_one, f_two = function(one), function(two)
    for _ in range(40):
        if f_two == f_one:
            break
        new = two - f_two * (two - one) / (f_two - f_one)
        one, f_one, two, f_two = two, f_two, new, function(new)
        if abs(two - one) < 1e-10 * abs(two):
            break
    return two


def describe(point: str, flame: float, tau: float, orders: int = 4) -> dict[str, Any]:
    """Frequencies, their ratios and the damping by slip."""
    found = [mode(streams(point), flame, tau, order) for order in range(1, orders + 1)]
    frequencies = [s.imag / (2.0 * math.pi) * FLOW for s in found]
    return {"frequency_hz": frequencies, "ratios": [b / a for a, b in pairwise(frequencies)],
            "damping_by_slip_1_s": [s.real for s in found]}


def measured() -> dict[str, Any]:
    ratios, rates = data()["bkd_frequency_ratios_2013"], data()["bkd_growth_rates_2017"]
    return {"frequency_1T_hz": {point: bkd.measured_frequency(data(), point) for point in (*bkd.HYDROGEN, *bkd.NATURAL_GAS)},
            "ratios": [ratios["2T_over_1T"], ratios["3T_over_2T"], ratios["4T_over_3T"]],
            "damping_near_LP1_1_s": sorted(rates["measured_near_LP1_s"].values())}


def fit() -> tuple[float, float]:
    """Flame length over chamber length and time constant from 1T of LP1 and from the ratio 2T/1T."""
    target = measured()
    x = [0.7, 1.3e-5]

    def errors(values: list[float]) -> list[float]:
        found = describe("LP1", values[0], values[1], 2)
        return [found["frequency_hz"][0] / target["frequency_1T_hz"]["LP1"] - 1.0, found["ratios"][0] / target["ratios"][0] - 1.0]

    for _ in range(12):
        r = errors(x)
        steps = (1e-4, 1e-9)
        slopes = [[(b - a) / step for a, b in zip(r, errors([v + step * (k == j) for j, v in enumerate(x)]), strict=True)]
                  for k, step in enumerate(steps)]
        det = slopes[0][0] * slopes[1][1] - slopes[1][0] * slopes[0][1]
        change = [-(r[0] * slopes[1][1] - r[1] * slopes[1][0]) / det, -(r[1] * slopes[0][0] - r[0] * slopes[0][1]) / det]
        x = [value + part for value, part in zip(x, change, strict=True)]
        if abs(change[0]) < 1e-7 and abs(change[1]) < 1e-12:
            break
    return x[0], x[1]


def allowed(frequency: float = 0.05, ratio: float = 0.01) -> list[dict[str, float]]:
    """Every pair of a grid that meets 1T of LP1 within ``frequency`` and the three ratios within ``ratio``."""
    target, found = measured(), []
    for flame in (0.1 + 0.05 * k for k in range(19)):
        for tau in (0.0, *(10.0 ** (-6.0 + 0.1 * k) for k in range(31))):
            row = describe("LP1", flame, tau)
            if abs(row["frequency_hz"][0] / target["frequency_1T_hz"]["LP1"] - 1.0) <= frequency and all(
                    abs(a / b - 1.0) <= ratio for a, b in zip(row["ratios"], target["ratios"], strict=True)):
                found.append({"flame": flame, "tau_s": tau, "damping_by_slip_1_s": row["damping_by_slip_1_s"][0]})
    return found


def study() -> dict[str, Any]:
    flame, tau = fit()
    pairs = allowed()
    points = (*bkd.HYDROGEN, *bkd.NATURAL_GAS)
    return {
        "measured": measured(), "fitted": {"flame_over_chamber": flame, "tau_s": tau},
        "locked": describe("LP1", flame, 0.0), "relaxing": describe("LP1", flame, tau), "free": describe("LP1", flame, 1.0),
        "relaxing_1T_hz": {point: describe(point, flame, tau, 1)["frequency_hz"][0] for point in points},
        "free_1T_hz": {point: describe(point, flame, 1.0, 1)["frequency_hz"][0] for point in points},
        "pairs_that_meet_the_frequencies": len(pairs),
        "least_damping_by_slip_1_s": max((pair["damping_by_slip_1_s"] for pair in pairs), default=None)}


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--write", action="store_true", help="store the result")
    result = study()
    text = json.dumps(json.loads(json.dumps(result), parse_float=lambda x: float(f"{float(x):.5g}")), indent=1) + "\n"
    if parser.parse_args().write:
        RESULT.write_text(text, "utf-8")
    print(text)


if __name__ == "__main__":
    main()
