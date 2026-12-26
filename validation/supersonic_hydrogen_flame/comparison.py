"""Rows of the comparison with a supersonic flame of hydrogen in hot vitiated air.

At every place the report gives mean and standard deviation of the mixture fraction, the temperature and five species. The first two make the presumed distribution, the others are compared with averages over it:

* ``mixed``: no reaction, for the places in front of the flame;
* ``equilibrium``: reactions that are infinitely fast;
* ``flamelet``: finite reaction rates, with a scalar dissipation rate from the measured fluctuation and the mixing time of the report.

``..., no fluctuation`` takes the state at the mean mixture fraction instead. Two more were added after the first result:

* ``flamelet in time``: what the unreacted mixture of the last profile in front of the flame has become when it gets to the place, with the hydroxyl that was measured there;
* ``flamelet in time, no radicals``: the same without the hydroxyl.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from functools import cache
from statistics import NormalDist
from typing import Any

from rocket_propulsion.thermochemistry.flamelets import (
    GasStreams,
    MixtureProfile,
    equilibrium_profile,
    flamelet,
    flamelet_history,
    mixed_profile,
)
from rocket_propulsion.thermochemistry.presumed_pdf import MixtureDistribution

from ..protocol import Comparison, Row

SOURCE = "data/profiles.json"
SPECIES = ("O2", "N2", "H2O", "H2", "OH")
#: Columns of the means of the species in a row of the data.
COLUMNS = {name: 5 + 2 * k for k, name in enumerate(SPECIES)}


Conditions = tuple[tuple[str, float], ...]


@cache
def _streams(air_k: float, conditions: Conditions, hydroxyl: float = 0.0) -> GasStreams:
    """The two streams; hydroxyl in the hot air takes the place of nitrogen."""
    given = dict(conditions)
    air = {"O2": given["O2"], "N2": given["N2"] - hydroxyl, "H2O": given["H2O"]}
    return GasStreams({"H2": 1.0}, given["fuel_k"], air | {"OH": hydroxyl} if hydroxyl else air, air_k, given["pressure_pa"])


@cache
def _profile(kind: str, streams: GasStreams, dissipation: float = 0.0) -> MixtureProfile:
    return {"mixed": mixed_profile, "equilibrium": equilibrium_profile}[kind](streams) if kind != "flamelet" else flamelet(streams, dissipation, count=61)


@cache
def _history(streams: GasStreams, dissipation: float, times: tuple[float, ...]) -> tuple[MixtureProfile, ...]:
    return flamelet_history(streams, dissipation, times, count=61, tolerance=0.03)


def _between(value: float, table: Sequence[float], state: Callable[[float], dict[str, float]]) -> dict[str, float]:
    """Means between two entries of a table of dissipation rates, linear in the logarithm of the rate."""
    value = min(max(value, table[0]), table[-1])
    k = min(sum(entry <= value for entry in table), len(table) - 1)
    share = math.log(value / table[k - 1]) / math.log(table[k] / table[k - 1])
    low, high = state(table[k - 1]), state(table[k])
    return {name: (1.0 - share) * low[name] + share * high[name] for name in low}


def _averages(kind: str, streams: GasStreams, mixture: MixtureDistribution, dissipation: float, table: Sequence[float]) -> dict[str, float]:
    """Means of temperature and species."""
    if kind != "flamelet":
        return _profile(kind, streams).average(mixture)
    return _between(dissipation, table, lambda rate: _profile(kind, streams, rate).average(mixture))


def _in_time(settings: Mapping[str, Any], case: Mapping[str, float], conditions: Conditions, place: str, mixture: MixtureDistribution, dissipation: float) -> dict[str, float]:
    """The same for the mixture that has travelled from the last profile in front of the flame to ``place``."""
    streams = _streams(case["air_k"], conditions, case["hydroxyl"])
    times = tuple((float(other) - settings["start_x_over_d"]) * settings["diameter_m"] / case["velocity_m_s"] for other in settings["places"])
    k = settings["places"].index(place)
    return _between(dissipation, settings["dissipation_table_1_s"], lambda rate: _history(streams, rate, times)[k].average(mixture))


def stoichiometric_dissipation(streams: GasStreams, mixture: MixtureDistribution, mixing_time_s: float) -> float:
    """From the mean dissipation ``2 V/t`` of the fluctuation, with the shape of a layer between two streams."""
    places = _profile("equilibrium", streams).mixture_fractions
    middle = streams.stoichiometric_mixture_fraction
    normal = NormalDist()
    shape = [math.exp(normal.inv_cdf(middle) ** 2 - normal.inv_cdf(z) ** 2) if 0.0 < z < 1.0 else 0.0 for z in places]
    return 2.0 * mixture.variance / mixing_time_s / mixture.average(places, shape)


def _rows(where: Mapping[str, Any], row: Sequence[float], every: Sequence[Mapping[str, float]], error: float) -> list[Row]:
    """Temperature and species of one place and model; the first of ``every`` is the answer and all of them make the band."""
    found = every[0]
    return [Row("mean temperature", where, row[3], found["temperature_k"], uncertainty=(0.0, error * row[3]), band=(min(item["temperature_k"] for item in every), max(item["temperature_k"] for item in every))),
            *(Row(f"mean mole fraction of {name}", where, row[COLUMNS[name]], found[name], band=(min(item[name] for item in every), max(item[name] for item in every)), scale=1.0) for name in SPECIES)]


MODELS = {"mixed": ("mixed",), "flame base": ("mixed", "equilibrium", "flamelet"), "flame": ("equilibrium", "flamelet"), "ambient air": ("equilibrium", "flamelet")}


def _calculated(text: Mapping[str, Any], data: Mapping[str, Any], *, finite_rates: bool) -> Comparison:
    stored, inputs = data[SOURCE], text["inputs"]
    air, fuel = stored["burner"]["air"], stored["burner"]["fuel"]
    conditions = (("fuel_k", float(fuel["temperature_k"])), ("pressure_pa", 1e3 * air["pressure_kpa"]), *((name, float(value)) for name, value in air["mole_fractions"].items()))
    nominal, warm = (_streams(value, conditions) for value in (float(air["temperature_k"]), float(inputs["warmest_air_k"])))
    table, spread, error, later = inputs["dissipation_table_1_s"], inputs["factor_on_the_mixing_time"], inputs["error_of_the_temperature"], inputs["in_time"]
    rows: list[Row] = []
    dissipations: dict[str, float] = {}
    for profile in stored["profiles"]:
        place = str(profile["x_over_d"])
        group = inputs["groups"][place]
        for row in profile["rows"]:
            mean, deviation = row[1], row[2]
            if not inputs["mixture_fraction"][0] <= mean <= inputs["mixture_fraction"][1]:
                continue
            fluctuating, steady = MixtureDistribution(mean, min(deviation ** 2, mean * (1.0 - mean))), MixtureDistribution(mean, 0.0)
            time = 1e-3 * inputs["mixing_time_ms"][place][0 if row[0] < 0.0 else 1]
            where = {"x_over_d": profile["x_over_d"], "y_over_d": row[0], "group": group, "mixture_fraction": mean}
            for kind in MODELS[group]:
                if kind == "flamelet":
                    if not finite_rates:
                        continue
                    rate = dissipations[f"{place}, {row[0]}"] = stoichiometric_dissipation(nominal, fluctuating, time)
                    rates = (rate, rate / spread, rate * spread)
                    rows += _rows(where | {"model": kind}, row, [_averages(kind, streams, fluctuating, value, table) for streams in (nominal, warm) for value in rates], error)
                    cases = [later["nominal"], later["slowest"], later["fastest"]]
                    rows += _rows(where | {"model": "flamelet in time"}, row, [_in_time(later, case, conditions, place, fluctuating, value) for case in cases for value in rates], error)
                    bare = later["nominal"] | {"hydroxyl": 0.0}
                    rows += _rows(where | {"model": "flamelet in time, no radicals"}, row, [_in_time(later, bare, conditions, place, fluctuating, value) for value in rates], error)
                    continue
                for model, mixture in ((kind, fluctuating), (f"{kind}, no fluctuation", steady)):
                    rows += _rows(where | {"model": model}, row, [_averages(kind, streams, mixture, 0.0, table) for streams in (nominal, warm)], error)
    limit = inputs["limits"]
    inside: dict[str, dict[str, dict[str, int]]] = {}
    for found in rows:
        part = {"mean temperature": "temperature", "mean mole fraction of H2O": "water"}.get(found.quantity)
        if part is None:
            continue
        count = inside.setdefault(found.condition["group"], {}).setdefault(found.condition["model"], {"places": 0, "temperature": 0, "water": 0})
        count["places"] += part == "temperature"
        count[part] += abs(found.computed - found.measured) <= limit[part] * (found.measured if part == "temperature" else 1.0)
    return Comparison(rows, extra={"within_the_limits": inside, "stoichiometric_dissipation_1_s": dissipations})


def compare(text: Mapping[str, Any], data: Mapping[str, Any]) -> Comparison:
    """All places with a mean mixture fraction inside the declared range."""
    return _calculated(text, data, finite_rates=True)


def sample(text: Mapping[str, Any], data: Mapping[str, Any]) -> Comparison:
    """The unreacted mixture and the equilibrium. The flamelets take minutes."""
    return Comparison(_calculated(text, data, finite_rates=False).rows)
