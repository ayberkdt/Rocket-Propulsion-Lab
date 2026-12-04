"""Compare the shared KIT water transport and wall kernel to four ULg experiments."""

from __future__ import annotations

import argparse
import csv
import json
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from hashlib import sha1
from itertools import pairwise
from math import ceil, exp, log, pi, sqrt
from pathlib import Path
from statistics import mean
from typing import Any, NamedTuple

from rocket_propulsion.heat_transfer.kit_heater import _cylindrical_insulation_grid
from rocket_propulsion.heat_transfer.kit_water_transient import (
    KITTransientStage,
    _advect_water,
    _axial_dispersion_links,
    _first_order_response_step,
    _grid,
    _OutletParcel,
    _step_mean,
    _taylor_diffusivity,
)
from rocket_propulsion.thermodynamics.real_fluids import wall_fluid_isobar

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/reference_data/thermal_experiment/ulg"
OUTPUT = ROOT / "verification/water_pipe_ulg"
DATA = {
    "A": ("PipeDataULg151202", "9235c217bef46f29d43d5649dde7c218fdbf2a6d", 179),
    "B": ("PipeDataULg160118_1", "78d06ba06276375cf99a4d5155977f16c3409e9e", 116),
    "C": ("PipeDataULg151204_4", "8099fac1674c4481052d8b0d48a8d9969f9effea", 138),
    "D": ("PipeDataULg160104_2", "1e654254855fac16261f618eb76a1aa255c434a6", 2038),
}
ASSUMPTIONS = {
    "length_m": 39.0, "bore_diameter_m": 0.05248, "wall_thickness_m": 0.00391,
    "steel_density_kg_m3": 8000.0, "steel_heat_capacity_j_kg_k": 500.0, "steel_conductivity_w_m_k": 45.0,
    "insulation_thickness_m": 0.013, "insulation_conductivity_w_m_k": 0.04,
    "outer_air_coefficient_w_m2_k": 5.0, "ambient_temperature_k": 291.15, "water_pressure_pa": 150000.0,
}
TAYLOR_SOURCE = "https://doi.org/10.1098/rspa.1954.0130"
PAPER_OUTER_AIR_COEFFICIENT_W_M2_K = 4.0
ULG_COLUMN_SOURCE = (
    "https://simulationresearch.lbl.gov/modelica/releases/latest/help/"
    "Buildings_Fluid_FixedResistances_Validation_PlugFlowPipes_Data_BaseClasses.html"
    "#Buildings.Fluid.FixedResistances.Validation.PlugFlowPipes.Data.BaseClasses.PipeDataULg"
)
THERMOCOUPLE_CONTACT_SOURCE = "https://doi.org/10.1299/transjsme.18-00216"
PAPER_STEEL_CAPACITY_J_M3_K = ASSUMPTIONS["steel_density_kg_m3"] * ASSUMPTIONS["steel_heat_capacity_j_kg_k"]
MODELICA_STEEL_CAPACITY_J_M3_K = 7800.0 * 480.0
FILM_COEFFICIENT_SCENARIOS = (0.8, 1.0, 1.2)
GNIELINSKI_SOURCE = "https://doi.org/10.1016/j.ijheatmasstransfer.2013.04.015"
RIG_SENSITIVITY_SOURCE = "https://doi.org/10.1016/j.energy.2017.02.161"
PE_FOAM_HEAT_CAPACITY_SOURCE = "https://materials.fsri.org/materialdetail/polyethylene-pe-foam-pipe-insulation"
PE_FOAM_VOLUMETRIC_CAPACITY_J_M3_K = 25.0 * 2269.0


class _Measurement(NamedTuple):
    time_s: float
    mass_flow_kg_s: float
    inlet_water_k: float
    outlet_water_k: float
    inlet_pipe_k: float
    outlet_pipe_k: float | None


@dataclass(frozen=True, slots=True)
class _OutletTrace:
    cell_temperature_k: list[float]
    face_temperature_k: list[float]
    inlet_pipe_surface_k: list[float]
    outlet_pipe_surface_k: list[float]
    maximum_energy_residual_j: float
    initial_residence_s: float
    dispersion_range_m2_s: tuple[float, float] | None
    advected_temperature_k: list[float] | None = None


class _SensorResidual(NamedTuple):
    lag_square: float
    cross: float
    mount_square: float

    def mean_square(self, fraction: float) -> float:
        return max(0.0, self.lag_square + fraction * (2 * self.cross + fraction * self.mount_square))

    def optimal_fraction(self) -> float:
        return min(1.0, max(0.0, -self.cross / self.mount_square)) if self.mount_square else 0.0


@dataclass(frozen=True, slots=True)
class _RadialInsulation:
    """Radial finite volumes normalized per metre of pipe."""

    capacity: Any
    matrix: Any
    inner_link: float
    air_link: float
    resistance_to_air: Any
    total_resistance: float

    @classmethod
    def build(cls, np: Any, inner: float, outer: float, conductivity: float, air_coefficient: float,
              volumetric_capacity: float, cells: int) -> _RadialInsulation:
        capacities, radial_links = _cylindrical_insulation_grid(
            np, inner, outer - inner, 2.0 * pi, conductivity, volumetric_capacity, cells,
        )
        air_resistance = 1.0 / (2.0 * pi * outer * air_coefficient)
        total_resistance = float(np.sum(1.0 / radial_links)) + air_resistance
        resistance_to_air = np.cumsum(1.0 / radial_links[:0:-1])[::-1] + air_resistance
        inner_link = float(radial_links[0])
        air_link = 1.0 / float(resistance_to_air[-1])
        links = radial_links[1:-1]
        matrix = np.diag(np.r_[inner_link, links] + np.r_[links, air_link])
        matrix -= np.diag(links, k=1) + np.diag(links, k=-1)
        return cls(capacities, matrix, inner_link, air_link, resistance_to_air, total_resistance)

    def initial_temperatures(self, steel: Any, steel_surface_resistance: Any, ambient: float) -> Any:
        heat_per_length = (steel - ambient) / (steel_surface_resistance + self.total_resistance)
        return ambient + self.resistance_to_air[:, None] * heat_per_length

    def boundary(self, np: Any, previous: Any, dt: float, ambient: float) -> tuple[float, Any, tuple[Any, Any]]:
        """Eliminate the insulation nodes for the implicit steel/water step."""
        storage = self.capacity / dt
        rhs = np.column_stack((np.zeros(len(storage)), storage[:, None] * previous))
        rhs[0, 0] = self.inner_link
        rhs[-1, 1:] += self.air_link * ambient
        response = np.linalg.solve(self.matrix + np.diag(storage), rhs)
        surface_gain, free = response[:, 0], response[:, 1:]
        conductance_per_length = self.inner_link * (1.0 - float(surface_gain[0]))
        effective_ambient = self.inner_link * free[0] / conductance_per_length
        return conductance_per_length, effective_ambient, (surface_gain, free)


def read_experiment(name: str) -> list[_Measurement]:
    file_name, digest, count = DATA[name]
    data = (FIXTURES / (file_name + ".mos")).read_bytes()
    # Preserve the upstream blob identity even when a checkout converts newlines.
    data = data.replace(b"\r\n", b"\n")
    header = f"blob {len(data)}\0".encode()
    if sha1(header + data, usedforsecurity=False).hexdigest() != digest:
        raise ValueError(f"Unexpected upstream blob for ULg experiment {name}.")
    lines = data.decode().splitlines()
    if lines[:2] != ["#1", f"double dat({count}, 6)"]:
        raise ValueError(f"Unexpected Modelica columns or record length for {name}.")
    rows = [list(map(float, row)) for row in csv.reader(lines[2:])]
    if len(rows) != count or any(right[0] <= left[0] for left, right in pairwise(rows)):
        raise ValueError(f"Invalid measurement times in {name}.")
    # The verified A file carries a zero placeholder for every outlet pipe reading.
    return [_Measurement(time, flow, inlet_water + 273.15, outlet_water + 273.15,
                         inlet_pipe + 273.15, None if name == "A" else outlet_pipe + 273.15)
            for time, flow, outlet_pipe, outlet_water, inlet_pipe, inlet_water in rows]


def _outlet_face_temperature(centers: Any, widths: Any, temperatures: Any) -> float:
    """Use a one-sided limited gradient over the last three cell averages."""
    a, b, c = temperatures[-3:]
    previous_gradient = (b - a) / (centers[-2] - centers[-3])
    outlet_gradient = (c - b) / (centers[-1] - centers[-2])
    if previous_gradient * outlet_gradient <= 0.0:
        return float(c)
    gradient = min(abs(previous_gradient), abs(outlet_gradient))
    return float(c + (gradient if outlet_gradient > 0.0 else -gradient) * widths[-1] / 2.0)


def _disperse_water(np: Any, solve_banded: Any, enthalpies: Any, masses: Any, face_distances: Any,
                    mass_per_metre: float, diffusivity: float, dt: float) -> Any:
    """Implicit internal axial exchange in specific enthalpy with zero end flux."""
    exchange_mass = dt * mass_per_metre * diffusivity / face_distances
    matrix = np.zeros((3, len(masses)))
    matrix[1] = masses
    matrix[1, :-1] += exchange_mass
    matrix[1, 1:] += exchange_mass
    matrix[0, 1:] = matrix[2, :-1] = -exchange_mass
    return solve_banded((1, 1), matrix, masses * enthalpies)


def _solve(rows: list[_Measurement], cells: int, max_dt: float, use_remap: bool, *,
           use_taylor_dispersion: bool = False, initialize_from_pipe_readings: bool = False,
           outer_air_coefficient_w_m2_k: float = ASSUMPTIONS["outer_air_coefficient_w_m2_k"],
           steel_capacity_j_m3_k: float = PAPER_STEEL_CAPACITY_J_M3_K, film_multiplier: float = 1.0,
           thermal_entry: bool = False, wall_thickness_m: float = ASSUMPTIONS["wall_thickness_m"],
           capture_advected_face: bool = False, superbee: bool = False, couple_taylor: bool = False,
           insulation_radial_cells: int = 0) -> _OutletTrace:
    import numpy as np
    from scipy.linalg import solve_banded

    spec = ASSUMPTIONS
    initial = rows[0]
    initial_inlet, initial_outlet = initial.inlet_water_k, initial.outlet_water_k
    isobar = wall_fluid_isobar("water", spec["water_pressure_pa"])
    initial_density = isobar.at_temperature((initial_inlet + initial_outlet) / 2.0).density_kg_m3
    bore = spec["bore_diameter_m"] + 2.0 * (spec["wall_thickness_m"] - wall_thickness_m)
    grid = _grid(np, cells, 2, initial_density, diameter=bore, thickness=wall_thickness_m,
                 span=spec["length_m"], heated_start=0.0, heated_length=spec["length_m"], thermal_entry=thermal_entry,
                 wall_volumetric_capacity=steel_capacity_j_m3_k)
    outer = spec["bore_diameter_m"] / 2 + spec["wall_thickness_m"]
    insulated = outer + spec["insulation_thickness_m"]
    resistance_per_length = log(insulated / outer) / (2 * pi * spec["insulation_conductivity_w_m_k"]) + 1.0 / (
        2 * pi * insulated * outer_air_coefficient_w_m2_k
    )
    outside = grid.dx / resistance_per_length
    adiabatic_source = np.zeros_like(grid.dx)
    position = grid.x / spec["length_m"]
    field = initial_inlet + (initial_outlet - initial_inlet) * position
    initial_wall = field
    if initialize_from_pipe_readings:
        if initial.outlet_pipe_k is None:
            raise ValueError("Measured wall initialization requires both initial pipe temperatures.")
        initial_wall = initial.inlet_pipe_k + (initial.outlet_pipe_k - initial.inlet_pipe_k) * position
    state = np.repeat(field, grid.order)
    state[grid.wall_nodes] = initial_wall[:, None]
    area = pi * (grid.diameter / 2.0)**2
    center_distance = np.diff(grid.x)
    initial_h = np.array([isobar.at_temperature(float(t)).enthalpy_j_kg for t in field])
    steel_to_surface = spec["steel_conductivity_w_m_k"] * grid.ro_conduction
    surface_ratio = steel_to_surface / (steel_to_surface + outside)
    ambient_temperature = spec["ambient_temperature_k"]
    effective_ambient: Any = ambient_temperature
    insulation = None
    if insulation_radial_cells:
        insulation = _RadialInsulation.build(
            np, outer, insulated, spec["insulation_conductivity_w_m_k"], outer_air_coefficient_w_m2_k,
            PE_FOAM_VOLUMETRIC_CAPACITY_J_M3_K, insulation_radial_cells,
        )
        initial_insulation = insulation.initial_temperatures(initial_wall, grid.dx / steel_to_surface,
                                                              ambient_temperature)
        insulation_temperatures = initial_insulation

    def pipe_end_temperatures() -> tuple[float, float]:
        surface = effective_ambient + surface_ratio * (state[grid.wall_nodes[:, -1]] - effective_ambient)
        return (_outlet_face_temperature(-grid.x[::-1], grid.dx[::-1], surface[::-1]),
                _outlet_face_temperature(grid.x, grid.dx, surface))

    flow_energy = ambient_energy = residual = 0.0
    cell_trace = [float(field[-1])]
    face_trace = [initial_outlet]
    advected_trace = [initial_outlet] if use_remap and capture_advected_face else None
    inlet_wall, outlet_wall = pipe_end_temperatures()
    inlet_wall_trace = [inlet_wall]
    outlet_wall_trace = [outlet_wall]
    min_diffusivity, max_diffusivity = float("inf"), 0.0
    for left, right in pairwise(rows):
        start, flow0, inlet0 = left.time_s, left.mass_flow_kg_s, left.inlet_water_k
        end, flow1, inlet1 = right.time_s, right.mass_flow_kg_s, right.inlet_water_k
        steps = max(1, ceil((end - start) / max_dt))
        dt = (end - start) / steps
        for i in range(steps):
            phase = (i + 0.5) / steps
            flow = flow0 + (flow1 - flow0) * phase
            inlet = inlet0 + (inlet1 - inlet0) * phase
            stage = KITTransientStage(0.0, inlet, flow, (0.0,) * 6)
            if use_remap:
                t_near = inlet - (inlet1 - inlet0) / (4 * steps)
                near_h = isobar.at_temperature(t_near).enthalpy_j_kg
                _, transported = _advect_water(np, grid, isobar, state, near_h, flow * dt / 2, superbee=superbee)
                flow_energy += transported
            dispersion_links = None
            if use_taylor_dispersion and couple_taylor:
                bulk_mean = float(grid.mass @ state[grid.bulk_nodes] / grid.mass_faces[-1])
                diffusivity = _taylor_diffusivity(isobar.at_temperature(bulk_mean), flow, grid.diameter)
                dispersion_links = _axial_dispersion_links(np, grid, diffusivity)
                min_diffusivity = min(min_diffusivity, diffusivity)
                max_diffusivity = max(max_diffusivity, diffusivity)
            if insulation is not None:
                per_length, effective_ambient, (gain, free) = insulation.boundary(
                    np, insulation_temperatures, dt, ambient_temperature,
                )
                outside = grid.dx * per_length
                surface_ratio = steel_to_surface / (steel_to_surface + outside)
            state, _, _, flowing, ambient, enthalpies = _step_mean(
                np, solve_banded, grid, isobar, state, stage, dt, adiabatic_source, outside,
                effective_ambient, conductivity_override=spec["steel_conductivity_w_m_k"],
                implicit_advection=not use_remap, film_coefficient_multiplier=film_multiplier,
                axial_dispersion_links=dispersion_links,
            )
            if use_taylor_dispersion and not couple_taylor:
                average_water = isobar.at_temperature(float(np.mean(state[grid.bulk_nodes])))
                diffusivity = _taylor_diffusivity(average_water, flow, grid.diameter)
                min_diffusivity = min(min_diffusivity, diffusivity)
                max_diffusivity = max(max_diffusivity, diffusivity)
                # Center the internal mixing step within the two remap sweeps.
                enthalpies = _disperse_water(np, solve_banded, enthalpies, grid.mass, center_distance,
                                            initial_density * area, diffusivity, dt)
                state[grid.bulk_nodes] = [isobar.temperature_at_enthalpy(float(value)) for value in enthalpies]
            if use_remap:
                t_far = inlet + (inlet1 - inlet0) / (4 * steps)
                far_h = isobar.at_temperature(t_far).enthalpy_j_kg
                outgoing: list[_OutletParcel] | None = [] if advected_trace is not None and i == steps - 1 else None
                enthalpies, transported = _advect_water(
                    np, grid, isobar, state, far_h, flow * dt / 2, enthalpies, outgoing=outgoing, superbee=superbee,
                )
                if outgoing is not None and advected_trace is not None:
                    outlet_h = outgoing[-1].end_enthalpy_j_kg if outgoing else float(enthalpies[-1])
                    advected_trace.append(isobar.temperature_at_enthalpy(outlet_h))
                flow_energy += transported
            flow_energy += dt * flowing
            stored_insulation = 0.0
            if insulation is not None:
                steel_surface = effective_ambient + surface_ratio * (state[grid.wall_nodes[:, -1]] - effective_ambient)
                insulation_temperatures = free + gain[:, None] * steel_surface
                ambient = insulation.air_link * float(grid.dx @ (insulation_temperatures[-1] - ambient_temperature))
                stored_insulation = float(insulation.capacity @ ((insulation_temperatures - initial_insulation) @ grid.dx))
            ambient_energy += dt * ambient
            stored_fluid = float(grid.mass @ (enthalpies - initial_h))
            stored_wall = float(np.sum(grid.capacity * (state[grid.wall_nodes] - initial_wall[:, None])))
            residual = max(residual, abs(flow_energy + ambient_energy + stored_fluid + stored_wall + stored_insulation))
        bulk = state[grid.bulk_nodes]
        cell_trace.append(float(bulk[-1]))
        face_trace.append(_outlet_face_temperature(grid.x, grid.dx, bulk))
        inlet_wall, outlet_wall = pipe_end_temperatures()
        inlet_wall_trace.append(inlet_wall)
        outlet_wall_trace.append(outlet_wall)
    return _OutletTrace(cell_trace, face_trace, inlet_wall_trace, outlet_wall_trace, residual,
                        initial_density * area * spec["length_m"] / initial.mass_flow_kg_s,
                        (min_diffusivity, max_diffusivity) if use_taylor_dispersion else None, advected_trace)


def _scores(errors: list[float]) -> dict:
    return {"count": len(errors), "bias_k": mean(errors), "mae_k": mean(map(abs, errors)),
            "rmse_k": sqrt(mean(value**2 for value in errors)), "maximum_absolute_k": max(map(abs, errors))}


def _crossing(times: list[float], values: list[float], target: float) -> float | None:
    for ((before, a), (after, b)) in pairwise(zip(times, values, strict=True)):
        if a < target <= b:
            return before + (after - before) * (target - a) / (b - a)
    return None


def _front_width(times: list[float], values: list[float], reference: list[float]) -> float | None:
    start = reference[0]
    rise = max(reference) - start
    early = _crossing(times, values, start + 0.1 * rise)
    late = _crossing(times, values, start + 0.9 * rise)
    return None if early is None or late is None else late - early


def _outlet_scores(times: list[float], prediction: list[float], measured: list[float], residence: float) -> dict:
    target = (measured[0] + max(measured)) / 2.0
    observed_crossing = _crossing(times, measured, target)
    predicted_crossing = _crossing(times, prediction, target)
    errors = [calc - observed for calc, observed in zip(prediction, measured, strict=True)]
    delay = None if observed_crossing is None or predicted_crossing is None else predicted_crossing - observed_crossing
    return {
        "outlet_temperature_k": prediction,
        "all_samples": _scores(errors),
        "after_initial_residence": _scores([e for time, e in zip(times, errors, strict=True) if time >= residence]),
        "rise_10_to_90_s": _front_width(times, prediction, measured),
        "half_rise_delay_error_s": delay,
    }


def _case(task: tuple[str, int, float]) -> dict:
    label, cells, dt = task
    rows = read_experiment(label)
    times = [row.time_s for row in rows]
    measurements = [row.outlet_water_k for row in rows]
    runs = {}
    remapped = _solve(rows, cells, dt, True)
    for scheme, remap in (("implicit_upwind", False), ("limited_remap", True)):
        trace = remapped if remap else _solve(rows, cells, dt, False)
        runs[scheme] = {
            **_outlet_scores(times, trace.cell_temperature_k, measurements, trace.initial_residence_s),
            "initial_residence_s": trace.initial_residence_s,
            "maximum_energy_residual_j": trace.maximum_energy_residual_j,
            "reconstructed_outlet_face": _outlet_scores(times, trace.face_temperature_k, measurements, trace.initial_residence_s),
        }
    dispersed = _solve(rows, cells, dt, True, use_taylor_dispersion=True)
    taylor = {
        **_outlet_scores(times, dispersed.face_temperature_k, measurements, dispersed.initial_residence_s),
        "diffusivity_range_m2_s": dispersed.dispersion_range_m2_s,
        "maximum_energy_residual_j": dispersed.maximum_energy_residual_j,
    }
    return {"experiment": label, "source_file": DATA[label][0], "source_blob": DATA[label][1],
            "time_s": times, "inlet_temperature_k": [row.inlet_water_k for row in rows], "measured_outlet_temperature_k": measurements,
            "observed_outlet_rise_10_to_90_s": _front_width(times, measurements, measurements),
            "mass_flow_kg_s": [row.mass_flow_kg_s for row in rows], "schemes": runs, "taylor_dispersion": taylor,
            "pipe_temperature_comparison": _pipe_temperature_comparison(rows, remapped, cells, dt)}


def _pipe_temperature_comparison(rows: list[_Measurement], baseline: _OutletTrace, cells: int, dt: float) -> dict:
    times = [row.time_s for row in rows]
    water = [row.outlet_water_k for row in rows]
    inlet_pipe = [row.inlet_pipe_k for row in rows]
    outlet_pipe = [row.outlet_pipe_k for row in rows]

    def channel(predicted: list[float], observed: Sequence[float | None], residence: float) -> dict:
        valid = [(time, calc - obs) for time, calc, obs in zip(times, predicted, observed, strict=True) if obs is not None]
        after = [error for time, error in valid if time >= residence]
        return {"predicted_pipe_temperature_k": predicted,
                "all_samples": _scores([error for _, error in valid]) if valid else None,
                "after_initial_residence": _scores(after) if after else None}

    def scores(trace: _OutletTrace) -> dict:
        residence = trace.initial_residence_s
        return {"water_outlet_face": _outlet_scores(times, trace.face_temperature_k, water, residence),
                "pipe_inlet": channel(trace.inlet_pipe_surface_k, inlet_pipe, residence),
                "pipe_outlet": channel(trace.outlet_pipe_surface_k, outlet_pipe, residence),
                "maximum_energy_residual_j": trace.maximum_energy_residual_j}

    measured_wall = None
    if rows[0].outlet_pipe_k is not None:
        measured_wall = scores(_solve(rows, cells, dt, True, initialize_from_pipe_readings=True))
    paper_air = _solve(rows, cells, dt, True, outer_air_coefficient_w_m2_k=PAPER_OUTER_AIR_COEFFICIENT_W_M2_K)
    return {"measured_pipe_inlet_k": inlet_pipe, "measured_pipe_outlet_k": outlet_pipe, "baseline": scores(baseline),
            "initialized_with_measured_pipe_ends": measured_wall, "paper_external_coefficient": scores(paper_air)}


def _flow_sensitivity(cells: int, dt: float) -> list[dict]:
    rows = read_experiment("B")
    observed = [row[3] for row in rows]
    times = [row[0] for row in rows]
    target = observed[0] + (max(observed) - observed[0]) / 2
    measured_rise = _crossing(times, observed, target)
    assert measured_rise is not None
    results = []
    for ratio in (0.97, 1.03):
        perturbed = [row._replace(mass_flow_kg_s=row.mass_flow_kg_s * ratio) for row in rows]
        predicted = _solve(perturbed, cells, dt, True).cell_temperature_k
        prediction_rise = _crossing(times, predicted, target)
        assert prediction_rise is not None
        dispersed = _solve(perturbed, cells, dt, True, use_taylor_dispersion=True)
        combined = _outlet_scores(times, dispersed.face_temperature_k, observed, dispersed.initial_residence_s)
        results.append({"flow_multiplier": ratio, "half_rise_delay_error_s": prediction_rise - measured_rise,
                        "rise_10_to_90_s": _front_width(times, predicted, observed),
                        "face_with_taylor_dispersion": combined,
                        **_scores([calc - obs for calc, obs in zip(predicted, observed, strict=True)])})
    return results


def _format_width(width: float | None) -> str:
    return "—" if width is None else f"{width:.2f} s"


def _sensor_sensitivity(case: dict) -> dict:
    times = case["time_s"]
    reference = case["measured_outlet_temperature_k"]
    trace = case["schemes"]["limited_remap"]["outlet_temperature_k"]
    target = (reference[0] + max(reference)) / 2.0
    observed_crossing = _crossing(times, reference, target)
    rows = []
    for tau in (2.0, 4.0):
        indicated = [trace[0]]
        for (start, first), (end, last) in pairwise(zip(times, trace, strict=True)):
            indicated.append(_first_order_response_step(indicated[-1], first, last, end - start, tau))
        crossing = _crossing(times, indicated, target)
        rows.append({
            "time_constant_s": tau,
            "half_rise_delay_error_s": None if crossing is None or observed_crossing is None else crossing - observed_crossing,
            "rise_10_to_90_s": _front_width(times, indicated, reference),
            **_scores([value - measured for value, measured in zip(indicated, reference, strict=True)]),
        })
    return {"experiment": case["experiment"], "sensitivity": rows}


def _wall_sensor_residual(
    times: list[float], surface: list[float], observed: list[float], mount_k: float, tau: float,
) -> _SensorResidual:
    # The sensor response is affine in the mount fraction. Propagate the two
    # basis traces from the same measured indication and accumulate the cross term.
    lagged = observed[0]
    errors = []
    mount_differences = []
    for ((a, first), (b, last)), measured in zip(pairwise(zip(times, surface, strict=True)), observed[1:], strict=True):
        lagged = _first_order_response_step(lagged, first, last, b - a, tau) if tau else last
        mounted = mount_k + (observed[0] - mount_k) * exp(-(b - times[0]) / tau) if tau else mount_k
        errors.append(lagged - measured)
        mount_differences.append(mounted - lagged)
    return _SensorResidual(mean(error**2 for error in errors),
                           mean(error * delta for error, delta in zip(errors, mount_differences, strict=True)),
                           mean(delta**2 for delta in mount_differences))


def _wall_sensor_holdouts(cases: list[dict], mount_k: float) -> list[dict]:
    comparisons = []
    for end in ("inlet", "outlet"):
        traces = {}
        for case in cases:
            report = case["pipe_temperature_comparison"]
            measured = report[f"measured_pipe_{end}_k"]
            if measured[0] is not None:
                surface = report["baseline"][f"pipe_{end}"]["predicted_pipe_temperature_k"]
                traces[case["experiment"]] = case["time_s"], surface, measured
        sweep = [(tau, {name: _wall_sensor_residual(*trace, mount_k, tau) for name, trace in traces.items()})
                 for tau in (0.5 * i for i in range(121))]
        for held_out in traces:
            lag_options = []
            mount_options = []
            for tau, terms in sweep:
                # Average per-run MSEs so the lengthy low-flow experiment does not dominate.
                training = [value for name, value in terms.items() if name != held_out]
                score = _SensorResidual(*(mean(column) for column in zip(*training, strict=True)))
                fraction = score.optimal_fraction()
                lag_options.append((score.lag_square, tau, terms[held_out].lag_square))
                mount_options.append((score.mean_square(fraction), tau, fraction, terms[held_out].mean_square(fraction)))
            _, tau_lag, lag_square = min(lag_options)
            _, tau_mount, fraction, mount_square = min(mount_options)
            comparisons.append({
                "experiment": held_out, "pipe_end": end, "training_experiments": [name for name in traces if name != held_out],
                "validation_samples": len(traces[held_out][0]) - 1,
                "physical_rmse_k": sqrt(sweep[0][1][held_out].lag_square),
                "lag_only": {"time_constant_s": tau_lag, "rmse_k": sqrt(lag_square)},
                "lag_and_mount": {"time_constant_s": tau_mount, "mount_conductance_fraction": fraction, "rmse_k": sqrt(mount_square)},
            })
    return comparisons


def _thermal_parameter_sensitivity(task: tuple[str, int, float, dict]) -> dict:
    label, cells, dt, outlet_sensor = task
    rows = read_experiment(label)
    times = [row.time_s for row in rows]
    water = [row.outlet_water_k for row in rows]
    pipe = [row.outlet_pipe_k for row in rows]
    assert all(value is not None for value in pipe)
    measured_pipe = [value for value in pipe if value is not None]
    mount_k = ASSUMPTIONS["ambient_temperature_k"]
    tau = outlet_sensor["time_constant_s"]
    fraction = outlet_sensor["mount_conductance_fraction"]

    results = []
    scenarios = [(steel, film, False) for steel in (PAPER_STEEL_CAPACITY_J_M3_K, MODELICA_STEEL_CAPACITY_J_M3_K)
                 for film in FILM_COEFFICIENT_SCENARIOS]
    scenarios.append((PAPER_STEEL_CAPACITY_J_M3_K, 1.0, True))
    for steel, film, entry in scenarios:
        trace = _solve(rows, cells, dt, True, steel_capacity_j_m3_k=steel, film_multiplier=film, thermal_entry=entry)
        outlet = _outlet_scores(times, trace.face_temperature_k, water, trace.initial_residence_s)
        terms = _wall_sensor_residual(times, trace.outlet_pipe_surface_k, measured_pipe, mount_k, tau)
        raw = _wall_sensor_residual(times, trace.outlet_pipe_surface_k, measured_pipe, mount_k, 0.0)
        results.append({
            "steel_capacity_j_m3_k": steel, "film_coefficient_multiplier": film, "thermal_entry": entry,
            "water_outlet_face": outlet,
            "physical_pipe_outlet_temperature_k": trace.outlet_pipe_surface_k,
            "pipe_outlet_physical_rmse_k": sqrt(raw.lag_square),
            "pipe_outlet_sensor_rmse_k": sqrt(terms.mean_square(fraction)),
            "maximum_energy_residual_j": trace.maximum_energy_residual_j,
        })
    return {"experiment": label, "axial_cells": cells, "maximum_time_step_s": dt,
            "frozen_outlet_sensor": outlet_sensor, "scenarios": results}


def _high_flow_geometry_sensitivity(task: tuple[int, float]) -> dict:
    cells, dt = task
    rows = read_experiment("B")
    times = [row.time_s for row in rows]
    water = [row.outlet_water_k for row in rows]
    nominal_wall = ASSUMPTIONS["wall_thickness_m"]
    results = []
    for wall_factor, flow_factor in ((0.9, 1.0), (1.0, 1.0), (1.1, 1.0), (0.9, 0.97)):
        thickness = nominal_wall * wall_factor
        perturbed = [row._replace(mass_flow_kg_s=row.mass_flow_kg_s * flow_factor) for row in rows]
        trace = _solve(perturbed, cells, dt, True, wall_thickness_m=thickness)
        outlet = _outlet_scores(times, trace.face_temperature_k, water, trace.initial_residence_s)
        results.append({
            "wall_thickness_m": thickness, "wall_thickness_multiplier": wall_factor,
            "bore_diameter_m": ASSUMPTIONS["bore_diameter_m"] + 2.0 * (nominal_wall - thickness),
            "flow_multiplier": flow_factor, "initial_water_residence_s": trace.initial_residence_s,
            "water_outlet_face": outlet, "maximum_energy_residual_j": trace.maximum_energy_residual_j,
        })
    return {"axial_cells": cells, "maximum_time_step_s": dt, "scenarios": results}


def _markdown(result: dict) -> str:
    cases, refined_cases = result["cases"], result["refined_cases"]
    cells, fine_cells = result["axial_cells"], result["refined_axial_cells"]
    lines = ["# ULg transient water-pipe verification", "",
             ("Four published runs on the 39 m insulated steel pipe exercise the same water transport and wall "
              "storage equations used by KIT. Inlet temperatures and flow come from the recorded rows. Steel conductivity "
              "is assumed to be 45 W/m·K and water property pressure 150 kPa. Initial water and steel share the same "
              "linear inlet-to-outlet profile. No coefficient or time offset was fitted to the outlet series."), "",
             "| Experiment | Samples | Outlet RMSE, upwind | Outlet RMSE, limited remap | Half-rise timing error, upwind → remap |",
             "| --- | ---: | ---: | ---: | ---: |"]
    for case in cases:
        old, new = (case["schemes"][key] for key in ("implicit_upwind", "limited_remap"))
        lines.append(f"| {case['experiment']} | {len(case['time_s'])} | {old['all_samples']['rmse_k']:.3f} K | "
                     f"{new['all_samples']['rmse_k']:.3f} K | {old['half_rise_delay_error_s']:+.2f} → {new['half_rise_delay_error_s']:+.2f} s |")
    lines += ["", f"The table uses {cells} axial cells and a maximum step of {result['maximum_time_step_s']:g} s.", "",
              "| Nominal case | Measured outlet rise | Upwind rise | Limited remap rise |",
              "| --- | ---: | ---: | ---: |"]
    for case in cases:
        old, new = (case["schemes"][key] for key in ("implicit_upwind", "limited_remap"))
        lines.append(f"| {case['experiment']} | {_format_width(case['observed_outlet_rise_10_to_90_s'])} | "
                     f"{_format_width(old['rise_10_to_90_s'])} | {_format_width(new['rise_10_to_90_s'])} |")
    lines += ["", ("Rise time is the elapsed time between first upward crossings of 10% and 90% of the measured "
                   "outlet temperature excursion from its initial value. All curves use the same thresholds. "
                   "The midpoint measures arrival while the 10%–90% interval measures the transition width."), "",
              "| Refinement | Outlet RMSE, upwind | Outlet RMSE, limited remap |", "| --- | ---: | ---: |"]
    for case in refined_cases:
        old, new = (case["schemes"][key] for key in ("implicit_upwind", "limited_remap"))
        lines.append(f"| {case['experiment']}, {fine_cells} cells, {result['refined_maximum_step_s']:g} s | "
                     f"{old['all_samples']['rmse_k']:.3f} K | {new['all_samples']['rmse_k']:.3f} K |")
    lines += ["", "| B flow-meter sensitivity, limited remap | Outlet RMSE | Half-rise timing error | Outlet rise |",
              "| --- | ---: | ---: | ---: |"]
    for row in result["high_flow_mass_flow_sensitivity"]:
        lines.append(f"| {100 * (row['flow_multiplier'] - 1):+.0f}% | {row['rmse_k']:.3f} K | "
                     f"{row['half_rise_delay_error_s']:+.2f} s | {_format_width(row['rise_10_to_90_s'])} |")
    maximum = max(
        run["maximum_energy_residual_j"]
        for case in cases + refined_cases for run in (*case["schemes"].values(), case["taylor_dispersion"])
    )
    lines += ["", ("The ±3% flow scenarios use the flow-meter accuracy in the experimental paper. "
                   f"The maximum discrete energy balance residual is {maximum:.3g} J. The JSON report also includes "
                   "error statistics after the first water residence time."), "",
              "## Outlet sensor response sensitivity", "",
              ("The limited-remap outlet temperatures drive a first-order sensor response. The physical trace is "
               "interpolated linearly between the archived sample times for this diagnostic. The 2 s and 4 s "
               "constants are illustrative and are applied to all four tests without fitting. The transducer "
               "time constants were not reported for these records."), "",
              "| Experiment | Physical outlet RMSE | 2 s sensor RMSE | 4 s sensor RMSE |",
              "| --- | ---: | ---: | ---: |"]
    for case, response in zip(cases, result["outlet_sensor_response_sensitivity"], strict=True):
        tau_2, tau_4 = response["sensitivity"]
        physical_rmse = case["schemes"]["limited_remap"]["all_samples"]["rmse_k"]
        lines.append(f"| {case['experiment']} | {physical_rmse:.3f} K | {tau_2['rmse_k']:.3f} K | {tau_4['rmse_k']:.3f} K |")
    lines += ["", "## Outlet location and axial thermal dispersion", "",
              ("The experimental paper places the T-type thermocouple directly in the outlet water. The "
               "calculated outlet face uses the three downstream cell averages and a limited one-sided gradient. "
               "These comparisons use limited remapping and retain the same inputs and wall model."), "",
              "| Experiment | Cells | Cell → face RMSE | Cell → face midpoint error | Face → dispersion RMSE |",
              "| --- | ---: | ---: | ---: | ---: |"]
    for collection, count in ((cases, cells), (refined_cases, fine_cells)):
        for case in collection:
            cell = case["schemes"]["limited_remap"]
            face = cell["reconstructed_outlet_face"]
            dispersed = case["taylor_dispersion"]
            lines.append(f"| {case['experiment']} | {count} | {cell['all_samples']['rmse_k']:.3f} → "
                         f"{face['all_samples']['rmse_k']:.3f} K | {cell['half_rise_delay_error_s']:+.2f} → "
                         f"{face['half_rise_delay_error_s']:+.2f} s | {face['all_samples']['rmse_k']:.3f} → "
                         f"{dispersed['all_samples']['rmse_k']:.3f} K |")
    high_flow = next(case for case in cases if case["experiment"] == "B")
    high_dispersion = high_flow["taylor_dispersion"]
    lines += ["", "| B, outlet face with dispersion | Midpoint error | Outlet rise |",
              "| --- | ---: | ---: |",
              (f"| Nominal flow | {high_dispersion['half_rise_delay_error_s']:+.2f} s | "
               f"{_format_width(high_dispersion['rise_10_to_90_s'])} |")]
    for row in result["high_flow_mass_flow_sensitivity"]:
        combined = row["face_with_taylor_dispersion"]
        lines.append(f"| Flow {100 * (row['flow_multiplier'] - 1):+.0f}% | "
                     f"{combined['half_rise_delay_error_s']:+.2f} s | {_format_width(combined['rise_10_to_90_s'])} |")
    lines.append(f"| Measured | — | {_format_width(high_flow['observed_outlet_rise_10_to_90_s'])} |")
    lines += ["", ("Taylor's long-pipe tracer law is used as a trial thermal dispersion scale. It uses the smooth-pipe "
                   "friction velocity and a single cross-sectionally averaged water state per step. There is no fitted "
                   "dispersion multiplier. The axial exchange only redistributes water enthalpy inside the modeled pipe. "
                   "The published thermocouple response time and exact distance from the nominal outlet are unavailable. "
                   f"[Taylor's tracer study]({TAYLOR_SOURCE})"), "",
              "## Pipe surface temperatures and boundary conditions", "",
              ("The archived pipe temperatures provide two additional channels for assessing the steel's transient "
               "response. The model projects the outer radial cell to the steel surface across its remaining "
               "conduction resistance. It uses a limited reconstruction at each axial end. The exact probe locations "
               f"and contact time constants are unavailable. [ULg column definitions]({ULG_COLUMN_SOURCE})"), "",
              ("Experiment A has only inlet pipe readings because the published outlet pipe column is zero throughout. "
               "The base cases initialize the steel from water endpoint temperatures. The initialization sensitivity "
               "uses the first pipe temperature at each end in B, C and D to build a separate initial wall profile. "
               "All later pipe measurements serve as comparison data."), "",
              "| Experiment | Inlet pipe RMSE after one residence | Outlet pipe RMSE after one residence |",
              "| --- | ---: | ---: |"]
    for case in cases:
        baseline = case["pipe_temperature_comparison"]["baseline"]
        inlet = baseline["pipe_inlet"]["after_initial_residence"]
        outlet = baseline["pipe_outlet"]["after_initial_residence"]
        outlet_rmse = "—" if outlet is None else f"{outlet['rmse_k']:.3f} K"
        lines.append(f"| {case['experiment']} | {inlet['rmse_k']:.3f} K | {outlet_rmse} |")
    lines += ["", ("The two external coefficients come from the published Modelica data record "
                   "(5 W/(m²·K)) and the experiment paper (4 W/(m²·K)). The coefficient and initial "
                   "steel profile are varied in separate runs without adjusting the measured inlet water history or flow."), "",
              ("| Experiment | Water outlet-face RMSE, baseline → 4 W/(m²·K) | Water outlet-face RMSE, measured initial steel | "
               "Midpoint error, baseline → 4 W/(m²·K) | Midpoint error, measured initial steel |"),
              "| --- | ---: | ---: | ---: | ---: |"]
    for case in cases:
        comparison = case["pipe_temperature_comparison"]
        baseline = comparison["baseline"]["water_outlet_face"]
        external = comparison["paper_external_coefficient"]["water_outlet_face"]
        initialized = comparison["initialized_with_measured_pipe_ends"]
        initial_rmse, initial_delay = "—", "—"
        if initialized is not None:
            scored = initialized["water_outlet_face"]
            initial_rmse = f"{scored['all_samples']['rmse_k']:.3f} K"
            initial_delay = f"{scored['half_rise_delay_error_s']:+.2f} s"
        lines.append(f"| {case['experiment']} | {baseline['all_samples']['rmse_k']:.3f} → "
                     f"{external['all_samples']['rmse_k']:.3f} K | {initial_rmse} | "
                     f"{baseline['half_rise_delay_error_s']:+.2f} → {external['half_rise_delay_error_s']:+.2f} s | "
                     f"{initial_delay} |")
    lines += ["", "## Pipe temperature sensor response on held-out experiments", "",
              ("For each pipe end, one experiment is held out. The other experiments select a time constant "
               "from 0 to 60 s in 0.5 s increments by minimizing equally weighted run MSEs. The lag-plus-mount "
               "variant also fits the passive fraction of sensor conductance to the assumed 18 °C environment. "
               "Both variants use the first reading to initialize the indication and score all later readings. "
               "The water and steel predictions are fixed across variants. The sensor mounting details "
               f"are unavailable. [Contact temperature study]({THERMOCOUPLE_CONTACT_SOURCE})"), "",
              "| Pipe end | Held-out experiment | Physical RMSE | Lag-only RMSE | Lag-plus-mount RMSE | Fitted lag and mount fraction |",
              "| --- | --- | ---: | ---: | ---: | ---: |"]
    for row in result["pipe_sensor_response_holdouts"]:
        lag, mount = row["lag_only"], row["lag_and_mount"]
        lines.append(f"| {row['pipe_end'].capitalize()} | {row['experiment']} | {row['physical_rmse_k']:.3f} K | "
                     f"{lag['rmse_k']:.3f} K | {mount['rmse_k']:.3f} K | {mount['time_constant_s']:g} s, "
                     f"{mount['mount_conductance_fraction']:.1%} |")
    lines += ["",
              ("These fitted coefficients describe an effective observation model for this comparison. "
               "The residual can include both physical wall model error and installation effects."), "",
              "## High-flow geometry and flow-meter sensitivity", "",
              ("The original Liège study evaluates a ±10% wall-thickness manufacturing scenario. The modeled "
               "outer diameter remains 60.30 mm while the bore and steel cross-section change together. "
               "The thinner-wall scenario is also run with the water flow decreased by the meter's published 3% accuracy. "
               f"These are forward sensitivity cases. [Original geometry study, §5]({RIG_SENSITIVITY_SOURCE})"), "",
              ("| Axial cells | Wall thickness | Mass flow | Bore diameter | Initial residence | "
               "Water midpoint error | Water 10%–90% rise |"),
              "| ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for comparison in result["high_flow_geometry_sensitivity"]:
        for row in comparison["scenarios"]:
            water = row["water_outlet_face"]
            delay = water["half_rise_delay_error_s"]
            timing = "—" if delay is None else f"{delay:+.2f} s"
            lines.append(f"| {comparison['axial_cells']} | {row['wall_thickness_multiplier']:.0%} | {row['flow_multiplier']:.0%} | "
                         f"{row['bore_diameter_m'] * 1000:.3f} mm | {row['initial_water_residence_s']:.2f} s | "
                         f"{timing} | {_format_width(water['rise_10_to_90_s'])} |")
    lines += ["", "## Water-to-steel heat transfer and steel thermal capacity", "",
              ("The paper uses 4.000 MJ/(m³·K) for steel. The Modelica data record gives 3.744 MJ/(m³·K). "
               "The tested film coefficients are 80%, 100% and 120% of the local Gnielinski-based value. "
               "These are sensitivity scenarios. One additional run applies the thermal-entry correction used in KIT "
               "to estimate its effect on the ULg pipe. Flow, measured inlet history, geometric inventory and external "
               f"loss stay fixed. [Steel data]({ULG_COLUMN_SOURCE}) · [Tube heat transfer]({GNIELINSKI_SOURCE})"), "",
              ("The outlet wall RMSE uses the sensor time constant and mount fraction from the preceding held-out "
               "validation. Those coefficients stay fixed through all thermal scenarios. The first pipe reading "
               "sets the sensor's initial indication and is excluded from the pipe RMSE."), "",
              ("| Experiment | Axial cells | Steel heat capacity (MJ/(m³·K)) | Film | Water midpoint error | "
               "Water 10%–90% rise | Water RMSE | Outlet pipe sensor RMSE |"),
              "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for comparison in result["thermal_parameter_sensitivity"]:
        for row in comparison["scenarios"]:
            film = "thermal entry" if row["thermal_entry"] else f"{row['film_coefficient_multiplier']:.0%}"
            water = row["water_outlet_face"]
            delay = water["half_rise_delay_error_s"]
            timing = "—" if delay is None else f"{delay:+.2f} s"
            lines.append(f"| {comparison['experiment']} | {comparison['axial_cells']} | {row['steel_capacity_j_m3_k'] / 1e6:.3f} | "
                         f"{film} | {timing} | {_format_width(water['rise_10_to_90_s'])} | "
                         f"{water['all_samples']['rmse_k']:.3f} K | {row['pipe_outlet_sensor_rmse_k']:.3f} K |")
    lines += ["",
              ("[Run-level measurements and predictions](evidence.json) · [Experiment, §3](https://eta-publications.lbl.gov/sites/default/files/wetter_-_dynamic_equation.pdf) "
               "· [Published data](https://simulationresearch.lbl.gov/modelica/releases/v12.1.0/help/Buildings_Fluid_FixedResistances_Validation_PlugFlowPipes_Data.html)")]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells", type=int, default=64)
    parser.add_argument("--time-step-s", type=float, default=2.0)
    parser.add_argument("--jobs", type=int, default=4, choices=range(1, 5))
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    if args.cells < 8 or args.time_step_s <= 0:
        parser.error("Use at least eight axial cells and a positive time step.")
    with ProcessPoolExecutor(max_workers=args.jobs) as worker:
        refined = worker.map(_case, ((key, 2 * args.cells, args.time_step_s / 2.0) for key in ("A", "B")))
        sensitivity = worker.submit(_flow_sensitivity, args.cells, args.time_step_s)
        cases = list(worker.map(_case, ((key, args.cells, args.time_step_s) for key in DATA)))
        refined_cases = list(refined)
        sensitivity_rows = sensitivity.result()
        sensor_holdouts = _wall_sensor_holdouts(cases, ASSUMPTIONS["ambient_temperature_k"])
        outlet_sensors = {fold["experiment"]: fold["lag_and_mount"] for fold in sensor_holdouts if fold["pipe_end"] == "outlet"}
        thermal_tasks = [(key, cells, dt, outlet_sensors[key])
                         for key in ("B", "C")
                         for cells, dt in ((args.cells, args.time_step_s), (2 * args.cells, args.time_step_s / 2))]
        thermal_sensitivity = list(worker.map(_thermal_parameter_sensitivity, thermal_tasks))
        geometry_sensitivity = list(worker.map(
            _high_flow_geometry_sensitivity, ((args.cells, args.time_step_s), (2 * args.cells, args.time_step_s / 2)),
        ))
    result = {"assumptions": ASSUMPTIONS, "paper_outer_air_coefficient_w_m2_k": PAPER_OUTER_AIR_COEFFICIENT_W_M2_K,
              "axial_cells": args.cells, "maximum_time_step_s": args.time_step_s,
              "cases": cases, "refined_axial_cells": 2 * args.cells, "refined_maximum_step_s": args.time_step_s / 2,
              "refined_cases": refined_cases, "high_flow_mass_flow_sensitivity": sensitivity_rows,
              "outlet_sensor_response_sensitivity": [_sensor_sensitivity(case) for case in cases],
              "pipe_sensor_response_holdouts": sensor_holdouts, "thermal_parameter_sensitivity": thermal_sensitivity,
              "high_flow_geometry_sensitivity": geometry_sensitivity}
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "evidence.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (args.output / "summary.md").write_text(_markdown(result), encoding="utf-8")
    print(f"Compared {sum(len(case['time_s']) for case in cases)} measured outlet temperatures.")


if __name__ == "__main__":
    main()
