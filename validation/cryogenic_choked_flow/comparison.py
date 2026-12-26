"""Rows of the comparison with choked flows of nitrogen, oxygen, methane and hydrogen."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from rocket_propulsion.thermodynamics.critical_flow import CriticalFlowResult, critical_flow
from rocket_propulsion.thermodynamics.real_fluids import RealFluid, reference_fluid

from ..protocol import Comparison, Row

SOURCE = "data/measurements.json"
#: Nozzle coefficient and its band, as declared, from the runs with gas at room temperature.
COEFFICIENTS = (0.96, 0.97, 0.98)
#: Units of the reports: N/cm2 and g/(cm2 s).
PRESSURE_PA, FLUX_KG_M2_S = 1.0e4, 10.0
#: Names of the tables and of the fluids of the library.
FLUIDS = {"nitrogen": "nitrogen", "methane": "methane", "hydrogen": "parahydrogen", "oxygen": "oxygen"}
#: Declared numerical errors as fractions of the computed values, and the declared limit.
NUMERICAL_FLUX, NUMERICAL_PRESSURE, LIMIT, SHARE = 1.0e-3, 5.0e-3, 0.10, 0.95


def _errors(fluid: str, temperature: float, pressure: float, flux: float, data: Mapping[str, Any]
            ) -> tuple[float, float, tuple[float, float] | None, float | None]:
    """Stated errors of a run: of the temperature in K, of the pressure as a fraction, smallest and largest error of the flux in the unit of the report,
    and that of the throat pressure as a fraction."""
    if fluid == "oxygen":
        stated = data["nasa_tn_d_8169"]["stated_errors"]
        return stated["temperature"] * temperature, stated["pressure"], None, None
    rigs = data["nasa_tp_1484"]["stated_errors"]
    first = fluid == "nitrogen"
    rig = rigs["rig_110_litres" if first else "rig_375_litres"]
    row = ("up_to_125_k" if temperature <= 125.0 else "at_130_k") if first else fluid

    def of(name: str) -> float:
        found = rig[name]
        return found if isinstance(found, float) else found[row]

    both = sorted((of("mass_flux") * flux, of("mass_flux_absolute")))
    return (of("stagnation_temperature_k"), max(of("stagnation_pressure"), of("stagnation_pressure_absolute") / pressure), (both[0], both[1]),
            rig.get("throat_pressure"))


def _flow(fluid: RealFluid, temperature: float, pressure: float) -> CriticalFlowResult:
    if temperature < fluid.model.t_crit_k:
        pressure = max(pressure, fluid.saturation_t(temperature).pressure_pa * (1.0 + 1e-6))
    return critical_flow(fluid, temperature_k=temperature, pressure_pa=pressure)


def compare(text: Mapping[str, Any], data: Mapping[str, Any]) -> Comparison:
    """Mass flux and throat pressure of every run."""
    tables = data[SOURCE]
    rows: list[Row] = []
    shares: dict[str, Any] = {}
    for name, key in FLUIDS.items():
        fluid = reference_fluid(key)
        runs = tables["nasa_tn_d_8169" if name == "oxygen" else "nasa_tp_1484"][name]
        inside = 0
        for reading, temperature, pressure_printed, ratio, flux_printed in runs:
            pressure, measured = pressure_printed * PRESSURE_PA, flux_printed * FLUX_KG_M2_S
            kelvin, fraction, flux_error, throat_error = _errors(name, temperature, pressure_printed, flux_printed, tables)
            found = _flow(fluid, temperature, pressure)
            corners = [(COEFFICIENTS[0], _flow(fluid, temperature + kelvin, pressure * (1.0 - fraction))),
                       (COEFFICIENTS[2], _flow(fluid, temperature - kelvin, pressure * (1.0 + fraction)))]
            place = {"fluid": name, "reading": reading, "temperature_k": temperature, "pressure_pa": pressure,
                     "saturation_over_inlet_pressure": None if found.saturation_pressure_pa is None else found.saturation_pressure_pa / pressure}
            choices = [("recommended", found.best, [(c, item.best) for c, item in corners])]
            if found.recommended != "equilibrium":
                choices.append(("homogeneous equilibrium", found.equilibrium, [(c, item.equilibrium) for c, item in corners]))
            for model, point, others in choices:
                computed = COEFFICIENTS[1] * point.mass_flux_kg_m2_s
                band = [computed, *(c * other.mass_flux_kg_m2_s for c, other in others)]
                error = None if flux_error is None else (flux_error[0] * FLUX_KG_M2_S, flux_error[1] * FLUX_KG_M2_S)
                rows.append(Row("critical mass flux", {**place, "model": model, "limit": found.recommended if model == "recommended" else "equilibrium"},
                                measured, computed, error, (min(band), max(band)), NUMERICAL_FLUX * computed))
                if model == "recommended":
                    inside += abs(computed / measured - 1.0) <= LIMIT
            throat = found.best.pressure_pa / pressure
            others_throat = [throat, *(item.best.pressure_pa / item_pressure for (_, item), item_pressure in
                                       zip(corners, (pressure * (1.0 - fraction), pressure * (1.0 + fraction)), strict=True))]
            rows.append(Row("throat pressure over stagnation pressure", {**place, "model": "recommended", "limit": found.recommended}, ratio, throat,
                            None if throat_error is None else (throat_error * ratio,) * 2, (min(others_throat), max(others_throat)),
                            NUMERICAL_PRESSURE * throat))
        shares[name] = {"runs": len(runs), "within_the_limit": inside, "declared_share": SHARE, "holds": inside >= SHARE * len(runs)}
    return Comparison(rows, extra={"declared_limit": {"relative_difference": LIMIT, **shares}}, repeat=1e-6)
