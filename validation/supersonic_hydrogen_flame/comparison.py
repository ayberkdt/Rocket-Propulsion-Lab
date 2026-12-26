"""Rows of the comparison with a supersonic flame of hydrogen in hot vitiated air.

At every place the report gives mean and standard deviation of the mixture fraction, the temperature and five species. The first two make the presumed distribution, the others are compared with averages over it:

* ``mixed``: no reaction, for the places in front of the flame;
* ``equilibrium``: reactions that are infinitely fast;
* ``flamelet``: finite reaction rates, with a scalar dissipation rate from the measured fluctuation and the mixing time of the report.

``..., no fluctuation`` takes the state at the mean mixture fraction instead.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from functools import cache
from statistics import NormalDist
from typing import Any

from rocket_propulsion.thermochemistry.flamelets import (
    GasStreams,
    MixtureProfile,
    equilibrium_profile,
    flamelet,
    mixed_profile,
)
from rocket_propulsion.thermochemistry.presumed_pdf import MixtureDistribution

from ..protocol import Comparison, Row

SOURCE = "data/profiles.json"
SPECIES = ("O2", "N2", "H2O", "H2", "OH")
#: Columns of the means of the species in a row of the data.
COLUMNS = {name: 5 + 2 * k for k, name in enumerate(SPECIES)}


@cache
def _streams(air_k: float, conditions: tuple[tuple[str, float], ...]) -> GasStreams:
    given = dict(conditions)
    return GasStreams({"H2": 1.0}, given["fuel_k"], {name: given[name] for name in ("O2", "N2", "H2O")}, air_k, given["pressure_pa"])


@cache
def _profile(kind: str, streams: GasStreams, dissipation: float = 0.0) -> MixtureProfile:
    return {"mixed": mixed_profile, "equilibrium": equilibrium_profile}[kind](streams) if kind != "flamelet" else flamelet(streams, dissipation, count=61)


def _averages(kind: str, streams: GasStreams, mixture: MixtureDistribution, dissipation: float, table: tuple[float, ...]) -> dict[str, float]:
    """Means of temperature and species; between two flamelets of the table they are linear in the logarithm of the dissipation."""
    if kind != "flamelet":
        return _profile(kind, streams).average(mixture)
    value = min(max(dissipation, table[0]), table[-1])
    k = min(sum(entry <= value for entry in table), len(table) - 1)
    share = math.log(value / table[k - 1]) / math.log(table[k] / table[k - 1])
    low, high = (_profile(kind, streams, table[n]).average(mixture) for n in (k - 1, k))
    return {name: (1.0 - share) * low[name] + share * high[name] for name in low}


def stoichiometric_dissipation(streams: GasStreams, mixture: MixtureDistribution, mixing_time_s: float) -> float:
    """From the mean dissipation ``2 V/t`` of the fluctuation, with the shape of a layer between two streams."""
    places = _profile("equilibrium", streams).mixture_fractions
    middle = streams.stoichiometric_mixture_fraction
    normal = NormalDist()
    shape = [math.exp(normal.inv_cdf(middle) ** 2 - normal.inv_cdf(z) ** 2) if 0.0 < z < 1.0 else 0.0 for z in places]
    return 2.0 * mixture.variance / mixing_time_s / mixture.average(places, shape)


def compare(text: Mapping[str, Any], data: Mapping[str, Any]) -> Comparison:
    """All places with a mean mixture fraction inside the declared range."""
    stored, inputs = data[SOURCE], text["inputs"]
    air, fuel = stored["burner"]["air"], stored["burner"]["fuel"]
    conditions = (("fuel_k", float(fuel["temperature_k"])), ("pressure_pa", 1e3 * air["pressure_kpa"]), *((name, float(value)) for name, value in air["mole_fractions"].items()))
    nominal, warm = (_streams(value, conditions) for value in (float(air["temperature_k"]), float(inputs["warmest_air_k"])))
    table = tuple(float(value) for value in inputs["dissipation_table_1_s"])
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
            kinds = {"mixed": ("mixed",), "flame base": ("mixed", "equilibrium", "flamelet"), "flame": ("equilibrium", "flamelet"), "ambient air": ("equilibrium", "flamelet")}[group]
            for kind in kinds:
                for model, mixture in ((kind, fluctuating), (f"{kind}, no fluctuation", steady)):
                    if kind == "flamelet" and mixture is steady:
                        continue
                    rate = stoichiometric_dissipation(nominal, fluctuating, time) if kind == "flamelet" else 0.0
                    if kind == "flamelet":
                        dissipations[f"{place}, {row[0]}"] = rate
                    spread = inputs["factor_on_the_mixing_time"] if kind == "flamelet" else 1.0
                    found = _averages(kind, nominal, mixture, rate, table)
                    others = [_averages(kind, streams, mixture, rate * factor, table) for streams in (nominal, warm) for factor in ((1.0 / spread, spread) if kind == "flamelet" else (1.0,))]
                    where = {"x_over_d": profile["x_over_d"], "y_over_d": row[0], "group": group, "model": model, "mixture_fraction": mean}
                    every = [found, *others]
                    rows.append(Row("mean temperature", where, row[3], found["temperature_k"], uncertainty=(0.0, inputs["error_of_the_temperature"] * row[3]),
                                    band=(min(item["temperature_k"] for item in every), max(item["temperature_k"] for item in every))))
                    for name in SPECIES:
                        rows.append(Row(f"mean mole fraction of {name}", where, row[COLUMNS[name]], found[name], band=(min(item[name] for item in every), max(item[name] for item in every)), scale=1.0))
    limit = inputs["limits"]
    inside: dict[str, dict[str, dict[str, int]]] = {}
    for row in rows:
        part = {"mean temperature": "temperature", "mean mole fraction of H2O": "water"}.get(row.quantity)
        if part is None:
            continue
        count = inside.setdefault(row.condition["group"], {}).setdefault(row.condition["model"], {"places": 0, "temperature": 0, "water": 0})
        count["places"] += part == "temperature"
        count[part] += abs(row.computed - row.measured) <= limit[part] * (row.measured if part == "temperature" else 1.0)
    return Comparison(rows, extra={"within_the_limits": inside, "stoichiometric_dissipation_1_s": dissipations})
