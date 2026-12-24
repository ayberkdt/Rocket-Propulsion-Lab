"""Write the second set of thermodynamic data from the copy that Cantera distributes.

    PYTHONPATH=src python -m scripts.import_tm4513            compare the stored file
    PYTHONPATH=src python -m scripts.import_tm4513 --write    write it again

McBride, Gordon and Reno fitted seven-term polynomials to the thermodynamic functions that NASA used in 1993
(NASA TM-4513). The package computes with the later NASA Glenn coefficients. The difference between the two is a
measure of what the choice of the data does to a result (``docs/TRANSPORT_AND_DERIVATIVES.md``). Cantera ships the 1993
coefficients as ``nasa_gas.yaml``; this script takes the species that the package has and writes them in its own format,
where the two leading coefficients of the nine-term form are zero.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from itertools import pairwise
from pathlib import Path
from typing import Any

from rocket_propulsion.thermochemistry import species as catalogue
from rocket_propulsion.thermochemistry.nasa_polynomials import UNIVERSAL_GAS_CONSTANT_J_MOL_K

OUTPUT = Path(catalogue.__file__).parent / "data" / "nasa_tm4513_1993.json"
REFERENCE_TEMPERATURE_K = 298.15


def document() -> dict[str, Any]:
    """The catalogue in the format of the package."""
    import cantera
    file = Path(cantera.__file__).parent / "data" / "nasa_gas.yaml"
    theirs = {item.name.lower(): item for item in cantera.Species.list_from_file(str(file))}
    records = []
    for name, own in catalogue.species_catalog().items():
        item = theirs[name.lower()]
        if {key: float(value) for key, value in item.composition.items()} != dict(own.formula):
            raise ValueError(f"{name}: another formula")
        data = item.thermo.input_data
        ranges, terms = data["temperature-ranges"], data["data"]
        intervals = [{"minimum_temperature_k": low, "maximum_temperature_k": high,
                      "coefficients": [0.0, 0.0, *coefficients]}
                     for (low, high), coefficients in zip(pairwise(ranges), terms, strict=True)]
        first = next(part for part in intervals if part["minimum_temperature_k"] <= REFERENCE_TEMPERATURE_K
                     <= part["maximum_temperature_k"])["coefficients"]
        enthalpy = sum(value * REFERENCE_TEMPERATURE_K ** (power + 1) / (power + 1)
                       for power, value in enumerate(first[2:7])) + first[7]
        records.append({"key": own.key, "name": item.name, "note": item.input_data.get("note", ""),
                        "formula": dict(own.formula), "molecular_mass_g_mol": round(1000.0 * own.molecular_mass_kg_mol, 9),
                        "heat_of_formation_j_mol_298": round(UNIVERSAL_GAS_CONSTANT_J_MOL_K * enthalpy, 1),
                        "intervals": intervals})
    return {
        "schema_version": 1,
        "source": {
            "title": "Coefficients for Calculating Thermodynamic and Transport Properties of Individual Species, "
                     "NASA TM-4513, October 1993",
            "authors": "B. J. McBride, S. Gordon and M. A. Reno",
            "url": "https://ntrs.nasa.gov/citations/19940013151",
            "copy": f"nasa_gas.yaml of Cantera {cantera.__version__}",
            "copy_sha256": hashlib.sha256(file.read_bytes()).hexdigest(),
            "changes": "seven-term coefficients written as a3 to b2 of the nine-term form; heat of formation evaluated from "
                       "the polynomial at 298.15 K; molar masses of the first data set"},
        "model": {
            "name": "NASA five-term cp polynomial with two integration constants, written in nine-term form",
            "coefficient_order": ["a1", "a2", "a3", "a4", "a5", "a6", "a7", "b1", "b2"],
            "reference_pressure_pa": 100000},
        "species": records}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true")
    text = json.dumps(document(), indent=1) + "\n"
    if parser.parse_args().write:
        OUTPUT.write_text(text, encoding="utf-8", newline="\n")
    elif OUTPUT.read_text("utf-8") != text:
        raise SystemExit(f"{OUTPUT.name} differs from the copy in Cantera")


if __name__ == "__main__":
    main()
