"""Verify KIT electrical-to-nickel transient coupling and contact sensitivity."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path

from rocket_propulsion.heat_transfer.kit_heater import (
    KIT_ALUMINUM_SOURCE,
    KIT_CONTACT_SOURCE,
    KITElectricalHeater,
    kit_heater_geometry,
)
from rocket_propulsion.heat_transfer.kit_water_rig import (
    KIT_SOURCE,
    kit_heater_fluxes,
    kit_heater_fluxes_from_power,
    kit_water_geometry,
)
from rocket_propulsion.heat_transfer.kit_water_transient import (
    KITTransientRun,
    KITTransientStage,
    solve_kit_water_transient,
)

OUTPUT = Path(__file__).resolve().parents[1] / "verification/kit_water_heater"
FIXTURE = Path(__file__).resolve().parents[1] / "tests/reference_data/thermal_experiment/kit_sector_water.json"
NOMINAL_RESISTANCE = 0.050 * 0.0254**2
PEEK_SOURCE = "https://www.victrex.com/en/downloads/datasheets/victrex-peek-450g"
PEEK_HEAT_CAPACITY_SOURCE = (
    "https://www.victrex.com/-/media/downloads/literature/en/victrex-aerospace-brochure_final2014_lowres.pdf"
    "?rev=097772fede27417bbadbe6a9003686ce#page=8"
)


def _history(run: KITTransientRun) -> list[dict]:
    rows = []
    for frame in run.frames:
        assembly = frame.electrical_heaters
        rows.append({
            "time_s": frame.time_s, "commanded_power_w": frame.heater_power_w,
            "contact_power_w": frame.heater_power_w if assembly is None else assembly.net_contact_power_w,
            "outlet_temperature_k": frame.outlet_temperature_k,
            "pm9_upper_junction_k": frame.planes[8].junction_temperature_k[3],
            "pm9_lower_junction_k": frame.planes[8].junction_temperature_k[9],
            "pm9_rayleigh_to_threshold": frame.planes[8].buoyancy_rayleigh_to_threshold_ratio,
            "pm9_angular_mixing_ratio": frame.planes[8].angular_fluid_mixing_ratio,
            "stored_nickel_energy_j": frame.stored_wall_energy_j,
            "stored_heater_energy_j": 0.0 if assembly is None else assembly.stored_heater_energy_j,
            "electrical_heaters": None if assembly is None else asdict(assembly),
        })
    return rows


def _electrical_buoyancy() -> dict:
    rows = json.loads(FIXTURE.read_text(encoding="utf-8"))["runs"]
    row = next(case for case in rows if case["layout"] == "bottom" and case["row"] == 54)
    inlet, flow = row["inlet_temperature_k"], row["mass_flow_kg_s"]
    off = 280.0
    stages = [
        KITTransientStage(0.0, inlet, flow, kit_heater_fluxes("bottom", row["nominal_flux_w_m2"])),
        KITTransientStage(off, inlet, flow, (0.0,) * 6),
    ]
    results = {}
    for label, (scheme, model, dt) in {
        "uniform_film": ("implicit_upwind", "uniform_film", 2.0),
        "directional": ("implicit_upwind", "kit_buoyancy", 2.0),
        "directional_remap": ("limited_remap", "kit_buoyancy", 2.0),
        "directional_refined": ("implicit_upwind", "kit_buoyancy", 1.0),
    }.items():
        run = solve_kit_water_transient(stages, duration_s=440.0, time_step_s=dt, sample_interval_s=5.0,
                                       axial_cells=12, radial_cells=3, harmonics=8,
                                       electrical_heater=KITElectricalHeater(NOMINAL_RESISTANCE),
                                       advection_scheme=scheme, angular_mixing_model=model)
        trace = _history(run)
        active = [frame["time_s"] for frame in trace if (frame["pm9_rayleigh_to_threshold"] or 0.0) > 1.0]
        results[label] = {"trace": trace, "onset_s": active[0] if active else None,
                          "last_supercritical_sample_s": active[-1] if active else None,
                          "maximum_energy_residual_j": run.largest_absolute_energy_residual_j}
    return {"source_row_for_flow_and_temperature": row["row"], "power_off_s": off, "runs": results}


def _sector_contact_sensitivity() -> dict:
    powers = (850, 850, 850, 0, 0, 0)
    stage = KITTransientStage(0, 291.0, 0.2, kit_heater_fluxes_from_power(powers))
    varied = (0.020 * 0.0254**2, NOMINAL_RESISTANCE, 0.130 * 0.0254**2, *(NOMINAL_RESISTANCE,) * 3)
    rig = kit_water_geometry()
    drawing = kit_heater_geometry(rig)
    face_area = (drawing.outer_diameter_m - drawing.bore_diameter_m) / 2 * rig.effective_heated_length_m
    peek_conductivity = 0.29
    density, specific_heat = 1300.0, 2200.0
    thickness = rig.heater_separator_thickness_m
    separator_conductance = peek_conductivity * face_area / thickness
    separator_capacity = density * specific_heat * face_area * thickness
    scenarios = {
        "shared_no_loss": KITElectricalHeater(NOMINAL_RESISTANCE),
        "individual_no_loss": KITElectricalHeater(contact_resistances_by_sector_m2_k_w=varied),
        "individual_with_loss": KITElectricalHeater(
            contact_resistances_by_sector_m2_k_w=varied, ambient_conductance_per_sector_w_k=1.0,
        ),
        "individual_with_separator_conduction": KITElectricalHeater(
            contact_resistances_by_sector_m2_k_w=varied, separator_conductance_w_k=separator_conductance,
        ),
        "individual_with_separator_storage": KITElectricalHeater(
            contact_resistances_by_sector_m2_k_w=varied, separator_conductance_w_k=separator_conductance,
            separator_heat_capacity_j_k=separator_capacity,
        ),
    }
    results = {}
    for label, configuration in scenarios.items():
        run = solve_kit_water_transient(
            (stage,), duration_s=750, sample_times_s=(10, 30, 120, 350), time_step_s=2,
            axial_cells=12, radial_cells=3, harmonics=8, electrical_heater=configuration, ambient_temperature_k=291,
            angular_mixing_model="specified_ratio", angular_fluid_mixing_ratio=0.38,
        )
        history = []
        for frame in run.frames:
            heater = frame.electrical_heaters
            assert heater is not None
            junctions = frame.planes[8].junction_temperature_k
            history.append({
                "time_s": frame.time_s,
                "contact_power_difference_w": heater.contact_power_by_sector_w[0] - heater.contact_power_by_sector_w[2],
                "aluminum_temperature_difference_k": heater.sector_temperatures_k[0] - heater.sector_temperatures_k[2],
                "pm9_junction_difference_k": junctions[1] - junctions[5],
                "separator_heat_flow_by_interface_w": heater.separator_heat_flow_by_interface_w,
                "separator_heat_input_by_interface_w": heater.separator_heat_input_by_interface_w,
                "stored_separator_energy_j": heater.stored_separator_energy_j,
            })
        results[label] = {
            "configuration": asdict(configuration), "trace": history,
            "maximum_energy_residual_j": run.largest_absolute_energy_residual_j,
        }
    return {
        "sector_electrical_powers_w": powers, "runs": results,
        "separator_full_face_reference": {
            "face_area_m2": face_area, "thickness_m": thickness,
            "conductivity_w_m_k": peek_conductivity, "conductance_w_k": separator_conductance,
            "density_kg_m3": density, "specific_heat_j_kg_k": specific_heat,
            "heat_capacity_j_k": separator_capacity, "source": PEEK_SOURCE,
            "heat_capacity_source": PEEK_HEAT_CAPACITY_SOURCE,
        },
    }


def main() -> None:
    stages = (
        KITTransientStage(0.0, 291.0, 0.12, (0.0,) * 6),
        KITTransientStage(2.0, 291.0, 0.12, kit_heater_fluxes("top", 65000)),
        KITTransientStage(32.0, 291.0, 0.12, (0.0,) * 6),
    )
    specifications = {
        "direct": (None, 0.25),
        "low_contact_resistance": (0.020 * 0.0254**2, 0.25),
        "reference_contact": (NOMINAL_RESISTANCE, 0.25),
        "high_contact_resistance": (0.130 * 0.0254**2, 0.25),
        "fine_time_step": (NOMINAL_RESISTANCE, 0.125),
    }
    runs = {
        name: solve_kit_water_transient(
            stages, duration_s=60, time_step_s=dt, sample_interval_s=1,
            electrical_heater=None if resistance is None else KITElectricalHeater(resistance),
            use_steady_angular_calibration=False,
        ) for name, (resistance, dt) in specifications.items()
    }
    histories = {name: _history(run) for name, run in runs.items()}
    central = runs["reference_contact"]
    assert central.electrical_heater_geometry is not None
    assert central.heater_capacity_per_sector_j_k is not None
    largest_error = max(run.largest_absolute_energy_residual_j for run in runs.values())
    time_refinement = max(abs(a["pm9_upper_junction_k"] - b["pm9_upper_junction_k"]) for a, b in zip(
        histories["reference_contact"], histories["fine_time_step"], strict=True,
    ))
    buoyancy = _electrical_buoyancy()
    sector_contact = _sector_contact_sensitivity()
    report = {
        "sources": {"drawing": KIT_SOURCE, "aluminum": KIT_ALUMINUM_SOURCE, "interface_material": KIT_CONTACT_SOURCE},
        "heater_geometry": asdict(central.electrical_heater_geometry),
        "heater_to_nickel_heat_capacity_ratio": 6 * central.heater_capacity_per_sector_j_k / central.nickel_heat_capacity_j_k,
        "largest_energy_residual_j": largest_error, "time_refinement_max_upper_pm9_delta_k": time_refinement,
        "assumed_contact_resistance_m2_k_w": {name: resistance for name, (resistance, _) in specifications.items()},
        "trace": histories, "electrical_buoyancy": buoyancy, "sector_contact_sensitivity": sector_contact,
    }
    lines = ["# KIT electrical heater verification", "",
             ("The machined aluminum body estimate uses the bored 60-degree sector in Fig. E.7, subtracts six "
              "longitudinal grooves, and applies the alloy manufacturer's density and heat capacity. The estimated "
              f"capacity is {central.heater_capacity_per_sector_j_k:.1f} J/K per sector across the two axial pieces. "
              f"The total is {report['heater_to_nickel_heat_capacity_ratio']:.1f} times the modelled nickel capacity."), "",
             ("All runs use the same commands, water inlet and flow. Upper-half heating starts at 2 s and stops at 32 s. "
              "The fluid film is angularly uniform in this comparison. "
              "Contact scenarios use published TEL-Z-SI sheet resistance values from different thicknesses and loads. "
              "They are sensitivity inputs because the installed contact was not measured in the KIT archive."), "",
             "| Run | Water outlet at 30 s | Upper PM9 at 30 s | Nickel contact power at 30 s | Contact power 8 s after shutoff |",
             "| --- | ---: | ---: | ---: | ---: |"]
    for name, history in histories.items():
        hot = history[30]
        cool = history[40]
        lines.append(f"| {name.replace('_', ' ')} | {hot['outlet_temperature_k']:.3f} K | {hot['pm9_upper_junction_k']:.3f} K | "
                     f"{hot['contact_power_w']:.1f} W | {cool['contact_power_w']:.1f} W |")
    lines += ["", (f"Halving the timestep in the reference-contact case changed the predicted upper PM9 junction by "
                   f"at most {time_refinement:.4f} K at the sampled seconds. The maximum total energy residual among "
                   f"the runs was {largest_error:.3g} J at the integration steps."), "",
              "## Directional buoyancy during an electrical pulse", "",
              ("The inlet temperature and flow use bottom-heated archive row 54. Turning on the three lower "
               "electrical channels at time zero and switching them off at 280 s defines a synthetic history. "
               "The model calculates contact heat from the aluminum temperatures. The screen uses the "
               "uniform-film reference and the actual coupled solver recalculates the physical contact powers."), "",
              ("| Run | First sampled supercritical PM9 time | Last sampled supercritical time | "
               "Lower junction at 270 s | Nickel contact power at 300 s | Maximum energy residual |"),
              "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for name, values in buoyancy["runs"].items():
        first, last = values["onset_s"], values["last_supercritical_sample_s"]
        onset = f"{first:g} s" if first is not None else "—"
        end = f"{last:g} s" if last is not None else "—"
        trace = {frame["time_s"]: frame for frame in values["trace"]}
        lines.append(f"| {name.replace('_', ' ')} | {onset} | {end} | "
                     f"{trace[270]['pm9_lower_junction_k']:.3f} K | {trace[300]['contact_power_w']:.1f} W | "
                     f"{values['maximum_energy_residual_j']:.3g} J |")
    lines += ["", ("The reported start and end times are sampled model results. The electrical heating "
                   "and cooling phases need synchronized measurements from the installed assembly."), "",
              "## Unequal sector contact at equal electrical power", "",
              ("Each upper sector receives 850 W. Contact resistance varies between the 0–60° and 120–180° "
               "sectors in the synthetic cases, using datasheet values at different sheet thicknesses and "
               "compression pressures. The reported differences are first sector minus third sector "
               "and 30° minus 150° at PM9. [TEL-Z-SI datasheet](" + KIT_CONTACT_SOURCE + ")"), "",
              ("| Contact case | Time | Contact power difference | Aluminum temperature difference | "
               "PM9 junction difference | Largest separator outlet flow | Stored PEEK energy |"),
              "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for name, values in sector_contact["runs"].items():
        for frame in values["trace"]:
            if frame["time_s"] in (30, 750):
                flow = max(map(abs, frame["separator_heat_flow_by_interface_w"] or (0.0,)))
                lines.append(f"| {name.replace('_', ' ')} | {frame['time_s']:g} s | "
                             f"{frame['contact_power_difference_w']:z.3f} W | "
                             f"{frame['aluminum_temperature_difference_k']:z.3f} K | {frame['pm9_junction_difference_k']:z.4f} K | "
                             f"{flow:.2f} W | {frame['stored_separator_energy_j']:.1f} J |")
    separator = sector_contact["separator_full_face_reference"]
    lines += ["",
              ("With zero ambient heat loss, the aluminum energy balance approaches equality between electrical "
               "input and net heat delivered by each isolated sector as storage stops changing. The contact resistance "
               "can still maintain a temperature difference in the aluminum. With a trial 1 W/K loss per sector, "
               "unequal temperatures produce unequal ambient losses and a small remaining difference in contact power."), "",
              (f"The full aluminum side face and 2 mm PEEK thickness give {separator['conductance_w_k']:.2f} W/K "
               "per neighbor interface using a representative unfilled-grade conductivity of 0.29 W/(m·K). "
               "This trial uses perfect contact across the entire face. Intersector conduction can redistribute "
               "electrical input even when the exterior is adiabatic. The installed grade, overlap and joint "
               f"conductances require measurements. [PEEK material data]({PEEK_SOURCE})"), "",
              (f"The same reference geometry has {separator['heat_capacity_j_k']:.1f} J/K of storage per interface "
               "with a density of 1,300 kg/m³ and specific heat of 2,200 J/(kg·K). This scenario uses eight finite volumes "
               "through the plate thickness and includes separator storage in the total energy balance. Separate input "
               "and outlet flow vectors are available in the evidence. "
               f"[PEEK heat capacity source]({PEEK_HEAT_CAPACITY_SOURCE})"), "",
              ("[Run histories](evidence.json) · [Power and outlet plot](power-and-outlet.png) · [Drawing and apparatus](" + KIT_SOURCE + ") · [Aluminum properties]("
               + KIT_ALUMINUM_SOURCE + ") · [Contact material data](" + KIT_CONTACT_SOURCE + ")")]
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "evidence.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (OUTPUT / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Verified {len(runs)} direct and electrical heater transients.")


if __name__ == "__main__":
    main()
