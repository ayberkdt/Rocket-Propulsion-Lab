"""Write down the predicted lengths before the measured ones are read.

    PYTHONPATH=src python -m validation.coaxial_flame.register

``registration.json`` was committed on 2026-12-26 with the model and the operating conditions, when only the pages of the
source with the set-up had been opened. ``git log`` shows the order. The file is not written again.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from rocket_propulsion.injection.coaxial_flame import (
    CoaxialElement,
    CoaxialFlame,
    coaxial_flame,
    injected_stream,
)
from rocket_propulsion.injection.injected_state import injected_state

HERE = Path(__file__).resolve().parent
FLUIDS = {"natural gas, computed as methane": "methane", "hydrogen": "parahydrogen"}


def flame(rig: Mapping[str, Any], point: str) -> CoaxialFlame:
    """Flame of one element of a combustor at one load point."""
    shape, load = rig["element"], rig["points"][point]
    outer, pressure = 1e-3 * shape["fuel_annulus_diameter_mm"], 1e5 * load["chamber_pressure_bar"]
    element = CoaxialElement(1e-3 * shape["post_exit_diameter_mm"], outer - 2e-3 * shape["fuel_gap_mm"], outer)
    oxygen = injected_state("oxygen", temperature_k=load["oxygen_temperature_k"], pressure_pa=pressure)
    fuel = injected_state(FLUIDS[rig["fuel"]], temperature_k=load["fuel_temperature_k"], pressure_pa=pressure)
    return coaxial_flame(element, injected_stream(oxygen), injected_stream(fuel), pressure_pa=pressure,
                         inner_mass_flow_kg_s=load["oxygen_flow_kg_s"] / shape["count"],
                         outer_mass_flow_kg_s=load["fuel_flow_kg_s"] / shape["count"])


def main() -> None:
    conditions = json.loads((HERE / "data" / "conditions.json").read_text("utf-8"))
    found = {f"{name.upper()} {point}": {
        "length_mm": round(1e3 * item.length_m, 1), "shortest_mm": round(1e3 * item.shortest_m, 1),
        "longest_mm": round(1e3 * item.longest_m, 1), "velocity_ratio": round(item.outer_velocity_m_s / item.inner_velocity_m_s, 2),
        "momentum_flux_ratio": round(item.momentum_flux_ratio, 2), "volume_fraction": round(item.stoichiometric_volume_fraction, 4)}
        for name in ("bkn", "bkd") for point in conditions[name]["points"] for item in (flame(conditions[name], point),)}
    text = {
        "about": "Lengths of coaxial flames, predicted before the measured lengths of BKN were read. Lengths count from the end of the oxygen post.",
        "written_on": "2026-12-26",
        "model": "rocket_propulsion.injection.coaxial_flame, constant 5.4 (4.6 to 6.5) from laboratory flames of gases",
        "criteria": [
            "BKN: the measured length of at least three of the four load points lies between the shortest and the longest prediction.",
            "BKN: the median of |predicted/measured - 1| is below 30 %.",
            "BKN: predicted and measured lengths have the same order for at least five of the six pairs of load points.",
            "BKD: with the predicted length the frequency of 1T is within 3 % of the measurement at LP1 and at LP4."],
        "known_before": [
            "BKD: a hand estimate of 25 December with another definition of the effective density gave 0.53 and 0.74 chamber lengths; the fits of validation/bkd gave 0.52 and 0.64.",
            "BKN: nothing. The window of the camera is 253.5 mm long; a flame that is longer has no measured tip."],
        "predictions": found}
    (HERE / "registration.json").write_text(json.dumps(text, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(found, indent=1))


if __name__ == "__main__":
    main()
