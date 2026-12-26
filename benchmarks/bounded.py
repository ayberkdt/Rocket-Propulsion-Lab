"""Compare the evaluation of species records in whole numbers with the exact one on many random states."""

from __future__ import annotations

import json
import platform
import random
import time
from math import inf, nextafter
from pathlib import Path

import rocket_propulsion
from rocket_propulsion.thermochemistry import nasa_polynomials, species

STORED = Path(__file__).with_name("bounded_properties.json")


def compare(states: int, seed: int = 20261224) -> dict[str, object]:
    """Draw species and temperature; a sixth are whole numbers and a sixth neighbours of the interval bounds."""
    rng, catalog = random.Random(seed), list(species.species_catalog().values())
    evaluate = species._species_properties.__wrapped__
    equal = handed_over = 0
    times = [0.0, 0.0]
    for index in range(states):
        item = catalog[index % len(catalog)]
        kind = index // len(catalog) % 6
        if kind == 0:
            temperature = float(rng.randint(int(item.minimum_temperature_k) + 1, int(item.maximum_temperature_k)))
        elif kind == 1:
            interval = rng.choice(item.intervals)
            bound = rng.choice((interval.minimum_temperature_k, interval.maximum_temperature_k))
            temperature = rng.choice((bound, nextafter(bound, inf), nextafter(bound, 0.0)))
            temperature = min(max(temperature, item.minimum_temperature_k), item.maximum_temperature_k)
        else:
            temperature = rng.uniform(item.minimum_temperature_k, item.maximum_temperature_k)
        start = time.perf_counter()
        exact = species._exact_species_properties(item, temperature)
        middle = time.perf_counter()
        found = evaluate(item, temperature)
        times[0] += middle - start
        times[1] += time.perf_counter() - middle
        equal += found == exact
        handed_over += nasa_polynomials._bounded_properties(
            item._interval(temperature).coefficients, temperature, item.molecular_mass_kg_mol) is None
    return {"states": states, "species": len(catalog), "seed": seed, "equal_records": equal,
            "handed_over_to_the_exact_evaluation": handed_over,
            "microseconds_per_record": {"exact": round(1e6 * times[0] / states, 1), "bounded": round(1e6 * times[1] / states, 1)}}


def write(states: int) -> dict[str, object]:
    """Store the comparison."""
    found = compare(states)
    text = {"schema": 1, "library": rocket_propulsion.__version__, "python": platform.python_version(), **found}
    STORED.write_text(json.dumps(text, indent=1) + "\n", encoding="utf-8", newline="\n")
    return found
