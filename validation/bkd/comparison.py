"""Rows of the comparison with the combustor BKD.

The chamber is solved by the HTTP route with the printed operating points. Flame lengths, splits and
the rule for identifiable fits stand in ``declaration.json``.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from rocket_propulsion.acoustics.chamber_modes import chamber_modes
from rocket_propulsion.api import acoustics_routes
from rocket_propulsion.api.routes import dispatch_calculation

from ..fitting import fit
from ..protocol import Comparison, Row

SOURCE = "../../tests/reference_data/injector_chamber_acoustics.json"
ROUTE = "/api/v1/acoustics/chamber-modes"
HYDROGEN, NATURAL_GAS = ("LP1", "LP4", "77.6 bar"), ("C", "A")
#: End of the frequency window for the highest tangential order that is asked for, in uniform hot gas.
WINDOW_HZ = {1: 13500.0, 2: 21500.0, 4: 38000.0}
#: Quantity, name of the point and unit-free place in a list of modes.
Modes = Mapping[str, Mapping[str, Any]]


def geometry(source: Mapping[str, Any], point: str) -> Mapping[str, Any]:
    """Dimensions of the combustor in the configuration of one firing."""
    return source["bkd_methane_2021" if point in NATURAL_GAS else "bkd_2021"]


def request(source: Mapping[str, Any], point: str, orders: int, choices: Mapping[str, object]) -> dict[str, object]:
    """Request to the HTTP route for one firing."""
    shape = geometry(source, point)
    if point in NATURAL_GAS:
        firing = source["bkd_methane_2021"]["points"][point]
        fuel: dict[str, object] = {"propellant_pair": "LOX_CH4", "fuel_state": "vapor"}
    else:
        firing = source["bkd_2021"] if point == "77.6 bar" else source["bkd_load_points"]["points"][point]
        fuel = {"propellant_pair": "LOX_LH2", "fuel_temperature_k": firing["fuel_temperature_k"]}
    return {
        **fuel, "chamber_pressure_pa": firing["chamber_pressure_pa"], "oxidizer_fuel_ratio": firing["mixture_ratio"],
        "chamber_radius_m": 0.5 * shape["chamber_diameter_m"], "chamber_length_m": shape["chamber_length_m"],
        "contraction_ratio": shape["contraction_ratio"], "combustion_planes": 24, "maximum_tangential_order": orders,
        "maximum_frequency_hz": WINDOW_HZ[orders], **choices}


def modes(source: Mapping[str, Any], point: str, *, orders: int = 1, **choices: object) -> dict[str, dict[str, Any]]:
    """Modes of one firing from the HTTP route, by name.

    ``choices`` are further fields of the route; without them the gas is uniform.
    """
    result = dispatch_calculation(ROUTE, request(source, point, orders, choices))
    return {mode["name"]: mode for mode in result["modes"]}


def frequency(source: Mapping[str, Any], point: str, order: int, near_hz: float, **choices: object) -> float:
    """Frequency of one tangential mode, sought within a third of a stated one; for the many solutions of a fit."""
    problem = acoustics_routes._problem(request(source, point, 1, choices))
    found = chamber_modes(problem.bare, tangential_order=order, minimum_frequency_hz=near_hz / 1.35,
                          maximum_frequency_hz=1.35 * near_hz)
    return next(mode.frequency_hz for mode in found if mode.name == f"{order}T")


def measured_frequency(source: Mapping[str, Any], point: str) -> float:
    if point == "77.6 bar":
        return source["bkd_2021"]["measured_chamber_1T_hz"]
    return source["bkd_methane_2021" if point in NATURAL_GAS else "bkd_load_points"]["points"][point]["measured_1T_hz"]


def _frequency(found: Modes) -> tuple[float, float]:
    return found["1T"]["frequency_hz"], found["1T"]["frequency_numerical_error_hz"]


def _growth(found: Modes) -> tuple[float, float]:
    return found["1T"]["growth_rate_s"], found["1T"]["growth_rate_numerical_error_s"]


def _ratio(order: int) -> Callable[[Modes], tuple[float, float]]:
    def value(found: Modes) -> tuple[float, float]:
        above, below = found[f"{order + 1}T"], found[f"{order}T"]
        ratio = above["frequency_hz"] / below["frequency_hz"]
        return ratio, ratio * (above["frequency_numerical_error_hz"] / above["frequency_hz"]
                               + below["frequency_numerical_error_hz"] / below["frequency_hz"])

    return value


class _Firings:
    """Solved firings; a solution that several rows need is found once."""

    def __init__(self, source: Mapping[str, Any]) -> None:
        self.source = source
        self.solved: dict[tuple[object, ...], Modes] = {}

    def modes(self, point: str, orders: int = 1, **choices: object) -> Modes:
        key = (point, orders, *sorted(choices.items()))
        if key not in self.solved:
            self.solved[key] = modes(self.source, point, orders=orders, **choices)
        return self.solved[key]


def _rows(firings: _Firings, split: str, points: Sequence[str], choices: Callable[[str], list[dict[str, Any]]],
          fitted: Sequence[str]) -> list[Row]:
    """Rows of one split. ``choices`` gives the nominal solution first and then those of the band."""
    source, rows = firings.source, list[Row]()

    def add(quantity: str, place: str, measured: float, solved: Sequence[Modes],
            value: Callable[[Modes], tuple[float, float]]) -> None:
        found = [value(item) for item in solved]
        band = [item[0] for item in found[1:]]
        rows.append(Row(quantity, {"firing": place, "group": "natural gas" if place in NATURAL_GAS else "hydrogen"},
                        measured, found[0][0], band=(min(band), max(band)) if band else None,
                        numerical_error=max(item[1] for item in found),
                        role="fitted" if place in fitted else "predicted", split=split))

    for point in points:
        solved = [firings.modes(point, **choice) for choice in choices(point)]
        add("frequency of 1T", point, measured_frequency(source, point), solved, _frequency)
    if "LP1" in points:
        ratios, rates = source["bkd_frequency_ratios_2013"], source["bkd_growth_rates_2017"]
        solved = [firings.modes("LP1", orders=4, **choice) for choice in choices("LP1")]
        for order in (1, 2, 3):
            add("frequency ratio", f"{order + 1}T/{order}T", ratios[f"{order + 1}T_over_{order}T"], solved, _ratio(order))
        for name, rate in rates["measured_near_LP1_s"].items():
            add("growth rate of 1T", f"near LP1, {name.replace('_', '-')}", rate, solved, _growth)
        add("growth rate of 1T", "LP1, fokker-planck", rates["measured_LP1_fokker_planck_s"], solved, _growth)
    return rows


def compare(text: Mapping[str, Any], data: Mapping[str, Any]) -> Comparison:
    """All splits of the declaration."""
    source, flame, limits = data[SOURCE], text["inputs"]["flame_length_over_chamber_length"], text["fit"]["ranges"]
    firings = _Firings(source)

    def layered(point: str, share: float) -> dict[str, Any]:
        return {"gas_profile": "layered", "combustion_length_m": share * geometry(source, point)["chamber_length_m"]}

    rows = _rows(firings, "nothing fitted", (*HYDROGEN, *NATURAL_GAS),
                 lambda point: [layered(point, share) for share in (flame["nominal"], *flame["band"])], ())
    calibrations: dict[str, Any] = {}
    for points in (HYDROGEN, NATURAL_GAS):
        for point in points:
            split = f"flame from {'test ' if point in NATURAL_GAS else ''}{point}"

            def one(x: Sequence[float], point: str = point) -> list[float]:
                measured = measured_frequency(source, point)
                return [100.0 * (frequency(source, point, 1, measured, **layered(point, 0.5 * x[0])) / measured - 1.0)]

            result = fit(one, {"flame_length_over_chamber_length": 0.5}, (1.0,), limits)
            calibrations[split] = result.record()
            if result.problem is None:
                share = result.parameters["flame_length_over_chamber_length"]
                rows += _rows(firings, split, points, lambda place, share=share: [layered(place, share)], (point,))
    ratio = source["bkd_frequency_ratios_2013"]["2T_over_1T"]

    def two(x: Sequence[float]) -> list[float]:
        measured = measured_frequency(source, "LP1")
        first, second = (frequency(source, "LP1", order, near, **layered("LP1", 0.15 * x[0]), sound_speed_factor=x[1])
                         for order, near in ((1, measured), (2, ratio * measured)))
        return [100.0 * (first / measured - 1.0), 100.0 * (second / first / ratio - 1.0)]

    split = "flame and sound speed from LP1"
    result = fit(two, {"flame_length_over_chamber_length": 0.15, "sound_speed_factor": 1.0}, (1.0, 0.9), limits)
    calibrations[split] = result.record()
    if result.problem is None:
        share, factor = result.parameters.values()
        rows += _rows(firings, split, HYDROGEN,
                      lambda place: [{**layered(place, share), "sound_speed_factor": factor}], ("LP1", "2T/1T"))
    return Comparison(rows, extra={"calibrations": calibrations})
