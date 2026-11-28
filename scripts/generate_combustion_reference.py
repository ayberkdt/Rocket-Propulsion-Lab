"""Regenerate equilibrium V&V fixtures with Cantera alone.

Run with the project kinetics extra installed. The reference computation
does not import the project solver or its thermodynamic fit data.
"""

from __future__ import annotations

import json
from hashlib import sha256
from math import fsum
from pathlib import Path

import cantera as ct

SPECIES = ("H2", "O2", "H2O", "OH", "H", "O", "N2", "CO", "CO2", "CH4")
STANDARD = (*SPECIES, "N", "NO")
EXTENDED = (*STANDARD, "NO2", "N2O", "HO2", "H2O2")
REFERENCE = Path(__file__).resolve().parents[1] / "tests/reference_data/combustion_cantera.json"


def stream(temperature: float, **moles: float) -> dict:
    return {"temperature_k": temperature, "moles": moles}


def air(oxygen: float, temperature: float = 300.0, **diluent: float) -> dict:
    return stream(temperature, O2=oxygen, N2=oxygen * 3.76, **diluent)


CASES = (
    ("methane-air-lean", [stream(300, CH4=1), air(2 / 0.6)], {"pressure_pa": 101325.0}),
    ("methane-air-stoichiometric", [stream(300, CH4=1), air(2)], {"pressure_pa": 101325.0}),
    ("methane-air-rich", [stream(300, CH4=1), air(2 / 1.45)], {"pressure_pa": 101325.0}),
    (
        "methane-air-cooled-preheat",
        [stream(340, CH4=1), air(2.3, 650)],
        {"pressure_pa": 300000.0, "heat_transfer_j": -12000.0},
    ),
    (
        "methane-air-wet",
        [stream(350, CH4=1), air(2.2, 520, H2O=0.8)],
        {"pressure_pa": 150000.0},
    ),
    (
        "syngas-air-lean",
        [stream(390, H2=0.6, CO=0.4), air(0.7, 560)],
        {"pressure_pa": 240000.0},
    ),
    ("hydrogen-air-lean", [stream(300, H2=1), air(0.78, 340)], {"pressure_pa": 101325.0}),
    (
        "methane-air-rigid-adiabatic",
        [stream(300, CH4=1), air(2, 370)],
        {"volume_m3": 0.28},
    ),
    (
        "methane-air-rigid-heated",
        [stream(330, CH4=1), air(2.65, 400)],
        {"volume_m3": 0.32, "heat_transfer_j": 10000.0},
    ),
    (
        "hydrogen-air-rigid-lean",
        [stream(340, H2=1), air(0.8, 380)],
        {"volume_m3": 0.135},
    ),
    (
        "methane-air-prescribed-pressure-temperature",
        [stream(325, CH4=1), air(2.1, 480)],
        {"pressure_pa": 180000.0, "outlet_temperature_k": 1450.0},
    ),
    (
        "methane-air-prescribed-volume-temperature",
        [stream(325, CH4=1), air(2.1, 480)],
        {"volume_m3": 0.29, "outlet_temperature_k": 1550.0},
    ),
)


def equilibrium(gas, streams: list[dict], control: dict) -> dict:
    base_pressure = 101325.0
    enthalpies = []
    energies = []
    masses = []
    amounts: dict[str, float] = {}
    for inlet in streams:
        moles = inlet["moles"]
        gas.TPX = inlet["temperature_k"], base_pressure, moles
        kmol = fsum(moles.values()) / 1000.0
        enthalpies.append(kmol * gas.enthalpy_mole)
        energies.append(kmol * gas.int_energy_mole)
        masses.append(kmol * gas.mean_molecular_weight)
        for key, amount in moles.items():
            amounts[key] = amounts.get(key, 0.0) + amount
    mass = fsum(masses)
    pressure = control.get("pressure_pa")
    temperature = control.get("outlet_temperature_k")
    heat = control.get("heat_transfer_j", 0.0)
    initial_energy = fsum(energies if pressure is None else enthalpies)
    gas.TPX = 400.0, base_pressure, amounts
    if temperature is None:
        target = (initial_energy + heat) / mass
        if pressure is None:
            gas.UV = target, control["volume_m3"] / mass
            kind = "UV"
        else:
            gas.HP = target, pressure
            kind = "HP"
    elif pressure is None:
        gas.TD = temperature, mass / control["volume_m3"]
        kind = "TV"
    else:
        gas.TP = temperature, pressure
        kind = "TP"
    gas.equilibrate(kind, solver="auto", rtol=1.0e-10, max_iter=1000)
    if temperature is not None:
        specific_energy = gas.int_energy_mass if pressure is None else gas.enthalpy_mass
        heat = mass * specific_energy - initial_energy
    return {
        "mode": kind,
        "temperature_k": float(gas.T),
        "pressure_pa": float(gas.P),
        "heat_transfer_j": float(heat),
        "mole_fractions": {
            key: float(value)
            for key, value in zip(gas.species_names, gas.X, strict=True)
            if value > 1.0e-9
        },
    }


def main() -> None:
    mechanism = Path(ct.__file__).resolve().parent / "data" / "gri30.yaml"
    full = ct.Solution(str(mechanism), transport_model=None)
    solutions = {
        name: ct.Solution(thermo="ideal-gas", species=[full.species(item) for item in species])
        for name, species in (("core", SPECIES), ("standard", STANDARD), ("extended", EXTENDED))
    }
    fixture = {
        "schema_version": 1,
        "source": "https://cantera.org/3.2/userguide/flame-temperature.html",
        "thermo_source": "https://cantera.org/3.2/examples/input/gri30.html",
        "generator": "scripts/generate_combustion_reference.py",
        "cantera_version": ct.__version__,
        "solver": "Cantera automatic equilibrium solver selection at rtol=1e-10",
        "mechanism_sha256": sha256(mechanism.read_bytes()).hexdigest(),
        "matched_candidates": {"core": SPECIES, "standard": STANDARD, "extended": EXTENDED},
        "cases": [
            {
                "id": key,
                "streams": streams,
                "control": control,
                "matched_species": {
                    name: equilibrium(gas, streams, control) for name, gas in solutions.items()
                },
                "full_gri_mech": equilibrium(full, streams, control),
            }
            for key, streams, control in CASES
        ],
    }
    REFERENCE.write_text(json.dumps(fixture, indent=2, allow_nan=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
