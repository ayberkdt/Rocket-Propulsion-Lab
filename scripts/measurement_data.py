"""The digitised measurements in one form: tables in SI units and a descriptor of the format Data Package.

    PYTHONPATH=src python -m scripts.measurement_data           # write data/
    PYTHONPATH=src python -m scripts.measurement_data --check   # do data/ and the originals agree?

The originals stay beside the comparisons that use them, with the numbers and the units of their reports. This script converts them and collects what a
reader needs to judge a number: the source with its page, whether the number was typed or read from a figure, how large the error of the reading is, and what the
source says about its own error. Nothing is computed that the source does not give, and an empty cell stays empty.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from rocket_propulsion import __version__

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "data"
DESCRIPTOR = FOLDER / "datapackage.json"
REFERENCE = "tests/reference_data/"

INCH, FOOT, PSI, POUND, RANKINE = 0.0254, 0.3048, 6894.757293168361, 0.45359237, 5.0 / 9.0
ATMOSPHERE, BTU = 101325.0, 1055.05585262
GALLON, POUND_FORCE, RPM = 231.0 * INCH**3, POUND * 9.80665, math.pi / 30.0

TYPED, WORDS, FIGURE = "typed from a printed table", "typed from tables and text", "read from a figure"
Row = tuple[object, ...]


@dataclass(frozen=True, slots=True)
class Field:
    """Column of a table."""

    name: str
    meaning: str
    unit: str = ""
    kind: str = "number"


@dataclass(frozen=True, slots=True)
class Table:
    """One table with everything that belongs to it."""

    name: str
    title: str
    #: Files with the numbers as printed.
    originals: tuple[str, ...]
    #: Keys of docs/REFERENCES.md with the pages.
    sources: tuple[tuple[str, str], ...]
    how: str
    #: Columns that identify a row, then all columns.
    key: tuple[str, ...]
    fields: tuple[Field, ...]
    rows: Callable[[], list[Row]]
    #: Case of ``validation/`` with the quantities whose stated error belongs to this table, or a statement in words.
    error: tuple[str, tuple[str, ...]] | str
    #: Error of the reading, in words.
    reading: str = ""
    remarks: tuple[str, ...] = ()
    #: Where the library uses it.
    used_by: tuple[str, ...] = ()
    #: Dimensions and conditions that hold for the whole table, in SI units.
    fixed: Callable[[], dict[str, object]] | None = None


def _read(path: str) -> Any:
    return json.loads((ROOT / path).read_text("utf-8"))


def _times(value: float | None, factor: float) -> float | None:
    return None if value is None else value * factor


def _fahrenheit(value: float) -> float:
    return (value + 459.67) * RANKINE


# Heat transfer --------------------------------------------------------------------------------------------------------

JPL, JPL_LAYER = "validation/jpl_nozzle/data/", "validation/jpl_nozzle_layer/data/"
TEST = Field("test", "number of the test in the report", kind="integer")
PLUG = Field("plug", "name of the calorimeter plug in the wall", kind="string")


def _jpl_shape() -> dict[str, object]:
    nozzle = _read(JPL + "nozzle.json")
    return {"gas": "heated air", "throat_diameter_m": nozzle["throat_diameter_in"] * INCH, "nozzle_length_m": nozzle["length_in"] * INCH,
            "throat_z_over_length": nozzle["throat_position"], "inlet_wall_radius_m": nozzle["inlet_arc_radius_in"] * INCH,
            "throat_wall_radius_m": nozzle["throat_arc_radius_in"] * INCH, "convergent_half_angle_deg": nozzle["convergent_half_angle_deg"],
            "divergent_half_angle_deg": nozzle["divergent_half_angle_deg"], "contraction_ratio": nozzle["contraction_ratio"],
            "expansion_ratio": nozzle["expansion_ratio"], "approach_diameter_m": nozzle["approach_diameter_in"] * INCH}


def _jpl_tests() -> list[Row]:
    return [(test, length * INCH, pressure * PSI, temperature * RANKINE, flow * POUND, *(_times(value, INCH) for value in layer))
            for test, length, pressure, temperature, flow, *layer in _read(JPL + "tests.json")["tests"]]


def _jpl_heat() -> list[Row]:
    flux = BTU / INCH**2
    return [(test, plug, _times(heat, flux), _times(wall, RANKINE), _times(stream, RANKINE), _times(film, 1.0e-4 * flux / RANKINE))
            for test, plug, heat, wall, stream, film in _read(JPL + "heat_transfer.json")["rows"]]


def _jpl_pressure() -> list[Row]:
    stored, rows = _read(JPL + "wall_pressure.json"), []
    for test, _, separated, values in stored["tests"]:
        for (tap, place, ratio), value in zip(stored["taps"], values, strict=True):
            if value is not None:
                rows.append((test, tap, place, ratio, value, separated is not None and tap >= separated))
    return rows


HEAT_SINK = REFERENCE + "hotfire_tn_d6396.json"


def _heat_sink_plugs() -> list[Row]:
    rows: list[Row] = []
    for name, reading in _read(HEAT_SINK)["readings"].items():
        shared = (reading["chamber_pressure_mpa"] * 1e6, reading["percent_fuel"] / 100.0, reading["oxidizer_fuel_ratio_used"], reading["combustion_efficiency"])
        for place in ("chamber", "throat"):
            found = reading[place]
            for number, (film, wall) in enumerate(zip(found["h_kw_m2_k"], found["wall_k"], strict=True), 1):
                rows.append((int(name), place, number, film * 1e3, wall, found["adiabatic_wall_k"], *shared))
    return rows


def _heat_sink_fixed() -> dict[str, object]:
    shape = _read(HEAT_SINK)["geometry"]
    return {"propellants": "liquid oxygen and gaseous hydrogen", **{name: shape[name] for name in ("throat_diameter_m", "chamber_diameter_m", "throat_wall_radius_m")}}


AXIAL = "validation/nasa_heat_sink_layer/data/axial.json"


def _heat_sink_axial() -> list[Row]:
    stored = _read(AXIAL)
    # Station 4 prints 16.46 cm beside two other numbers that both give 16.94 cm.
    shape = {station: (1e-2 * x, 1e-2 * (16.94 if station == 4 else diameter)) for station, x, diameter in stored["contour"]["rows"]}
    return [(station, *shape[station], constant, low, high) for station, constant, low, high in stored["constant"]["rows"]]


PLUG_CHAMBER = "validation/nasa_plug_chamber/data/measured.json"
FACEPLATES = ("rigimesh", "platelet")
FACEPLATE = Field("faceplate", "injector faceplate: rigimesh or platelet", kind="string")


def _plug_flux() -> list[Row]:
    rows = _read(PLUG_CHAMBER)["heat_flux"]["rows"]
    return [(station, face, 1e-2 * x, 1e6 * values[k]) for k, face in enumerate(FACEPLATES) for station, x, *values in rows]


def _plug_wall() -> list[Row]:
    rows = _read(PLUG_CHAMBER)["wall_temperature"]["rows"]
    return [(face, 1e-2 * x, values[k]) for k, face in enumerate(FACEPLATES) for x, *values in rows]


def _plug_fixed() -> dict[str, object]:
    stored = _read(PLUG_CHAMBER)
    shape, run = stored["geometry"], stored["operation"]
    lengths = {f"{name.removesuffix('_cm')}_m": 1e-2 * value for name, value in shape.items() if name.endswith("_cm")}
    return {"propellants": "liquid oxygen and gaseous hydrogen", "chamber_pressure_pa": 1e6 * run["chamber_pressure_mpa"], "mixture_ratio": run["mixture_ratio"],
            **{f"characteristic_velocity_efficiency_{face}": run["characteristic_velocity_efficiency"][face] for face in FACEPLATES}, **lengths,
            **{name: shape[name] for name in ("convergence_half_angle_deg", "expansion_half_angle_deg", "contraction_ratio", "expansion_ratio")}}


DUMP = REFERENCE + "hotfire_tn_d3532.json"


def _dump_cooled() -> list[Row]:
    rows: list[Row] = []
    for name, run in _read(DUMP)["firings"].items():
        for probe in (0, 1):
            rows.append((int(name), probe + 1, run["oxidizer_fuel_ratio"], run["coolant_flow_lb_s"] * POUND, run["calculated_chamber_temperature_r"] * RANKINE,
                         *(run[f"{place}_{quantity}"][probe] * factor for place in ("inlet", "outlet")
                           for quantity, factor in (("temperature_r", RANKINE), ("pressure_psig", PSI)))))
    return rows


BURNOUT = REFERENCE + "burnout.json"


def _burnout() -> list[Row]:
    return [(item["test"], item["pressure_psia"] * PSI, _fahrenheit(item["bulk_temperature_f"]), item["velocity_ft_s"] * FOOT,
             _fahrenheit(item["saturation_temperature_f"]), item["velocity_subcooling_f_ft_s"] * RANKINE * FOOT, item["chf_btu_in2_s"] * BTU / INCH**2)
            for item in _read(BURNOUT)["meyer_linne_rousar_ethanol"]["table_iii"]]


# Flames ---------------------------------------------------------------------------------------------------------------

LABORATORY = REFERENCE + "coaxial_flames_2008.json"


def _laboratory() -> list[Row]:
    rows: list[Row] = []
    for name, group in _read(LABORATORY)["groups"].items():
        shared = (group["inner"], group["outer"], group["burning"], group["pressure_atm"] * ATMOSPHERE, group["stoichiometric_mole_fraction"],
                  *(1e-3 * group[key] for key in ("inner_diameter_mm", "post_wall_mm", "annulus_diameter_mm")))
        rows += [(name, number, *shared, abscissa, length) for number, (abscissa, length) in enumerate(group["points"], 1)]
    return rows


FLAME, RESPONSE = "validation/coaxial_flame/data/", "research/r6_coaxial_response/data/"


def _flame_lengths() -> list[Row]:
    given, found = _read(FLAME + "conditions.json")["bkn"]["points"], _read(FLAME + "measured.json")
    rows: list[Row] = []
    for name, item in found["natural_gas"].items():
        load = given[name]
        rows.append((name, "not named", "natural gas", 1e5 * load["chamber_pressure_bar"], load["oxygen_flow_kg_s"] / load["fuel_flow_kg_s"], load["oxygen_flow_kg_s"],
                     load["fuel_flow_kg_s"], load["oxygen_temperature_k"], load["fuel_temperature_k"], item["momentum_flux_ratio"],
                     1e-3 * item.get("length_mm", item.get("longer_than_mm")), "longer_than_mm" in item, item["oscillation_over_chamber_pressure"]))
    for name, item in found["hydrogen"]["points"].items():
        for light, key in (("OH", "length_oh_mm"), ("blue", "length_blue_mm")):
            rows.append((name, light, "hydrogen", 1e5 * item["chamber_pressure_bar"], item["mixture_ratio"], None, None, None, None, item["momentum_flux_ratio"],
                         1e-3 * item[key], False, None))
    return rows


def _flame_fixed() -> dict[str, object]:
    stored = _read(FLAME + "conditions.json")["bkn"]
    element = {f"{name.removesuffix('_mm')}_m": 1e-3 * value for name, value in stored["element"].items() if name.endswith("_mm")}
    return {**element, "chamber_diameter_m": 1e-3 * stored["chamber_diameter_mm"], "window_length_m": 1e-3 * stored["window_length_mm"]}


def _flame_response() -> list[Row]:
    loads, rows = _read(RESPONSE + "load_points.json")["bkn"]["points"], []
    for name, item in _read(RESPONSE + "measured.json")["bkn"].items():
        load, near = loads[name], item.get("first_60_mm_deg", (None, None))
        rows.append((name, {"H2": "hydrogen", "LNG": "liquefied natural gas", "CNG": "compressed natural gas"}[name.split()[0]], 1e5 * load["chamber_pressure_bar"],
                     load["mixture_ratio"], load["frequency_hz"], item["phase_deg"], *near, 1e-3 * item["time_lag_ms"], 1e-3 * item["time_lag_uncertainty_ms"],
                     item.get("note", "")))
    return rows


# Oscillations ---------------------------------------------------------------------------------------------------------

FIRED = REFERENCE + "injector_chamber_acoustics.json"


def _bkd() -> list[Row]:
    stored, rows = _read(FIRED), []
    for name, load in stored["bkd_load_points"]["points"].items():
        rows.append((name, "1T", "hydrogen", load["chamber_pressure_pa"], load["mixture_ratio"], load["oxygen_temperature_k"], load["fuel_temperature_k"],
                     load["measured_1T_hz"], None, "frequency only", "URBANO-2016-BKD"))
    load = stored["bkd_2021"]
    rows.append(("77.6 bar", "1T", "hydrogen", load["chamber_pressure_pa"], load["mixture_ratio"], load["oxygen_temperature_k"], load["fuel_temperature_k"],
                 load["measured_chamber_1T_hz"], None, "frequency only", "ARMBRUSTER-2021-BKD"))
    for name, load in stored["bkd_methane_2021"]["points"].items():
        rows.append((f"natural gas {name}", "1T", "natural gas", load["chamber_pressure_pa"], load["mixture_ratio"], None, None, load["measured_1T_hz"], None, "frequency only",
                     "MARTIN-2021-BKD-LNG"))
    decay, first = stored["bkd_growth_rates_2017"], stored["bkd_load_points"]["points"]["LP1"]
    for place, method, value in (("near LP1", "width of the spectral line", decay["measured_near_LP1_s"]["lorentzian"]),
                                 ("near LP1", "Fokker-Planck analysis", decay["measured_near_LP1_s"]["fokker_planck"]),
                                 ("LP1", "Fokker-Planck analysis", decay["measured_LP1_fokker_planck_s"])):
        # The source gives no conditions for the points near LP1.
        state = (first["chamber_pressure_pa"], first["mixture_ratio"], first["oxygen_temperature_k"], first["fuel_temperature_k"])
        rows.append((place, "1T", "hydrogen", *(state if place == "LP1" else (None,) * 4), None, value, method, "CHEMNITZ-2017-BKD"))
    return rows


def _bkd_fixed() -> dict[str, object]:
    stored = _read(FIRED)
    shape = {name: stored["bkd_2021"][name] for name in ("chamber_diameter_m", "contraction_ratio", "lox_post_length_m", "lox_post_diameter_m")}
    return {**shape, "chamber_length_hydrogen_m": stored["bkd_2021"]["chamber_length_m"], "chamber_length_natural_gas_m": stored["bkd_methane_2021"]["chamber_length_m"],
            "element_count": _read(FLAME + "conditions.json")["bkd"]["element"]["count"]}


def _bkd_ratios() -> list[Row]:
    stored = _read(FIRED)["bkd_frequency_ratios_2013"]
    return [(name.replace("_over_", " / "), stored[name]) for name in ("2T_over_1T", "3T_over_2T", "4T_over_3T")]


def _cvrc() -> list[Row]:
    return [(number, item["post_length_m"], item["frequency_hz"], item["growth_rate_s"], 1e3 * item["limit_cycle_kpa"])
            for number, item in enumerate(_read(FIRED)["cvrc_2011"]["tests"], 1)]


CHOKED = "validation/cryogenic_choked_flow/data/measurements.json"
BLENDS = "validation/lng_density/data/densities.json"
CYLINDERS = "validation/cooled_cylinder_life/data/cylinders.json"
RING, LINER = "validation/cold_absorber/data/measurements.json", "validation/ct57/data/impedance.json"


def _ring() -> list[Row]:
    stored, rows = _read(RING), []
    for mode, points in stored["frequencies_hz"].items():
        rows += [(mode, "not said", "sign", length, value, None) for length, value in points]
    for mode, points in stored["decay_rates_1_s"].items():
        name, _, thin = mode.partition(" ")
        rows += [(name, "thin" if thin else "thick", "sign", length, None, value) for length, value in points]
    for length, peaks in stored["spectrum_peaks_hz"].items():
        rows += [(mode, "not said", "peak of a spectrum", float(length), value, None) for mode, value in peaks.items()]
    return rows


def _liner() -> list[Row]:
    stored = _read(LINER)
    return [(frequency, name, stored[name]["resistance"][k], stored[name]["reactance"][k])
            for name in ("2D-FEM", "Q3D-FEM") for k, frequency in enumerate(stored["frequency_hz"])]


SCREECH, SCREECH_ELEMENTS = "validation/nasa_screech/data/tests.json", "validation/nasa_screech_elements/data/firings.json"


def _screech() -> list[Row]:
    stored, rows = _read(SCREECH), []
    engine = stored["engine"]
    for item in stored["injectors"]:
        shared = (item["name"], engine["elements"], item["oxygen_diameter_in"] * INCH, item["hydrogen_area_in2"] * INCH**2, engine["contraction_ratio_of_the_first_report"])
        rows += [("NASA TN D-3373", str(number), *shared, heat * RANKINE, pressure * PSI, hydrogen * POUND, oxygen * POUND, outcome)
                 for number, heat, pressure, hydrogen, oxygen, _, _, _, outcome in item["rows"]]
    first = stored["injectors"][2]
    for series in stored["operating_points"]:
        shared = (first["name"], engine["elements"], first["oxygen_diameter_in"] * INCH, first["hydrogen_area_in2"] * INCH**2, series["contraction_ratio"])
        rows += [("NASA TN D-4733", str(number), *shared, heat * RANKINE, pressure * PSI, hydrogen * POUND, oxygen * POUND, outcome)
                 for number, heat, pressure, _, _, hydrogen, oxygen, _, outcome in series["rows"]]
    for report in _read(SCREECH_ELEMENTS)["reports"]:
        rows += [(report["report"], f"cross plot {number}" if "cross" in report["values"] else f"row {number}", item["configuration"].split(", firing")[0], item["elements"], item["oxygen_bore_in"] * INCH,
                  item["hydrogen_area_in2"] * INCH**2, engine["contraction_ratio_of_the_first_report"], item["hydrogen_temperature_k"], item["pressure_pa"], item["hydrogen_flow_kg_s"],
                  item["oxygen_flow_kg_s"], item["outcome"]) for number, item in enumerate(report["rows"], 1)]
    return rows


RL10 = "validation/rl10_engine/data/"
#: Factors of the ten measured quantities, in the order of the report.
_RL10_UNITS = (PSI, GALLON / 60.0, PSI, RANKINE, PSI, PSI, RPM, GALLON / 60.0, PSI, PSI)


def _rl10_points() -> list[Row]:
    rows = []
    for item in _read(RL10 + "tests.json")["points"]:
        thrust, ratio, fuel_pressure, fuel_temperature, oxygen_pressure, oxygen_temperature = item["given"]
        rows.append((item["point"], thrust * POUND_FORCE, float(ratio), fuel_pressure * PSI, fuel_temperature * RANKINE, oxygen_pressure * PSI, oxygen_temperature * RANKINE,
                     *(value * factor for value, factor in zip(item["measured"], _RL10_UNITS, strict=True))))
    return rows


def _rl10_shape() -> list[Row]:
    stored = _read(RL10 + "engine.json")
    rows: list[Row] = [("wall on the side of the gas", x * INCH, radius * INCH, None, None) for x, radius in stored["wall"]["rows"]]
    for part, name in (("180 long tubes", "long"), ("180 long and 180 short tubes", "nozzle")):
        rows += [(part, x * INCH, None, height * INCH, width * INCH) for x, height, width in stored["tubes"][name]]
    return rows


def _rl10_shape_fixed() -> dict[str, object]:
    stored = _read(RL10 + "engine.json")
    chamber, tubes = stored["chamber"], stored["tubes"]
    return {"throat_radius_m": chamber["throat_radius_in"] * INCH, "chamber_radius_m": chamber["chamber_radius_in"] * INCH, "area_ratio": chamber["area_ratio"], "tube_wall_m": tubes["wall_in"] * INCH,
            "tube_roughness_m": tubes["roughness_in"] * INCH, "tube_material": tubes["material"], "exposed_arc_deg": tubes["exposed_arc_deg"]}


def _rl10_maps() -> list[Row]:
    """Points of the maps in their order, then the coefficients of the polynomials with their powers."""
    stored = _read(RL10 + "engine.json")
    fuel, oxygen, turbine = stored["fuel_pump"], stored["oxygen_pump"], stored["turbine"]
    points = [(f"hydrogen pump, stage {stage}: {name}", at, value) for name, key in (("head coefficient", "head"), ("efficiency", "efficiency")) for stage, rows in enumerate(fuel[key], 1) for at, value in rows]
    points += [("hydrogen pump: factor on the efficiency over the speed", at, value) for at, value in fuel["speed_factor"]]
    rows = [(name, None, None, at, value, None) for name, at, value in points]
    for name, coefficients in (("oxygen pump: head coefficient", oxygen["head"]), ("oxygen pump: efficiency", oxygen["efficiency"]), ("oxygen pump: factor on the efficiency over the speed", oxygen["speed_factor"]),
                               ("turbine: efficiency", turbine["efficiency"])):
        rows += [(name, power, None, None, value, None) for power, value in enumerate(coefficients)]
    rows += [("turbine: effective area", None, ratio, at, None, area * INCH**2) for ratio, found in turbine["area_in2"] for at, area in found]
    return [(number, *row) for number, row in enumerate(rows, 1)]


def _rl10_maps_fixed() -> dict[str, object]:
    stored = _read(RL10 + "engine.json")
    fuel, oxygen, turbine = stored["fuel_pump"], stored["oxygen_pump"], stored["turbine"]
    return {"hydrogen_pump_tip_diameter_m": fuel["tip_diameter_in"] * INCH, "hydrogen_pump_exit_width_1_m": fuel["exit_widths_in"][0] * INCH, "hydrogen_pump_exit_width_2_m": fuel["exit_widths_in"][1] * INCH,
            "hydrogen_pump_design_speed_rad_s": fuel["design_speed_rpm"] * RPM, "oxygen_pump_tip_diameter_m": oxygen["tip_diameter_in"] * INCH, "oxygen_pump_design_speed_rad_s": oxygen["design_speed_rpm"] * RPM,
            "oxygen_pump_speed_over_turbine_speed": oxygen["speed_ratio"], "turbine_mean_diameter_m": turbine["mean_diameter_in"] * INCH}


def _rl10_lines() -> list[Row]:
    cubic = POUND / FOOT**3
    return [(name.replace("_", " "), drop * PSI, flow * POUND, density * cubic) for name, (drop, flow, density) in
            ((name, row) for name, row in _read(RL10 + "engine.json")["lines"].items() if name not in ("source", "columns"))]


SUPERSONIC_FLAME = "validation/supersonic_hydrogen_flame/data/profiles.json"


def _supersonic_flame() -> list[Row]:
    return [(profile["x_over_d"], *row) for profile in _read(SUPERSONIC_FLAME)["profiles"] for row in profile["rows"]]


def _supersonic_flame_fixed() -> dict[str, object]:
    return dict(_read(SUPERSONIC_FLAME)["burner"])


def _ring_fixed() -> dict[str, object]:
    return {name: _read(RING)["experiment"][name] for name in ("gas", "chamber_diameter_m", "absorber_count", "absorber_diameter_m", "not_stated")}


def _liner_fixed() -> dict[str, object]:
    stored = _read(LINER)
    return {**{name: stored["liner"][name] for name in ("tube_diameter_m", "tube_depth_m", "open_area_fraction")}, "sound_level_db": stored["conditions"]["source_level_db"]}


def _choked() -> list[Row]:
    data = _read(CHOKED)
    return [(fluid, reading, temperature, pressure * 1.0e4, ratio, flux * 10.0)
            for source, fluids in (("nasa_tp_1484", ("nitrogen", "methane", "hydrogen")), ("nasa_tn_d_8169", ("oxygen",))) for fluid in fluids
            for reading, temperature, pressure, ratio, flux in data[source][fluid]]


def _blends() -> list[Row]:
    masses = {"methane": 16.0428e-3, "ethane": 30.06904e-3, "propane": 44.09562e-3, "nitrogen": 28.01348e-3}
    rows: list[Row] = []
    for series in _read(BLENDS)["series"]:
        shares = [series["composition"].get(name, 0.0) for name in masses]
        molar = math.fsum(share * mass for share, mass in zip(shares, masses.values(), strict=True))
        rows += [(series["name"], number, *shares, temperature, 1000.0 * density * molar, None if pressure is None else 1.0e6 * pressure)
                 for number, (temperature, density, pressure) in enumerate(series["rows"], start=1)]
    return rows


def _cylinders() -> list[Row]:
    return [(number, metal, length / 100.0, cycles, failed, float(hot), float(reach)) for number, metal, length, cycles, failed, hot, reach in _read(CYLINDERS)["rows"]]


def _cylinder_fixed() -> dict[str, Any]:
    stored = _read(CYLINDERS)
    shape, run = stored["geometry"], stored["operation"]
    return {"channels": shape["channels"], "channel_width_m": shape["channel_width_cm"] / 100.0, "channel_height_m": shape["channel_height_cm"] / 100.0,
            "wall_thickness_m": shape["wall_thickness_cm"] / 100.0, "rib_width_m": shape["rib_width_cm"] / 100.0, "inside_diameter_m": shape["inside_diameter_cm"] / 100.0,
            "chamber_pressure_pa": run["chamber_pressure_mpa"] * 1.0e6, "throat_heat_flux_w_m2": run["throat_heat_flux_mw_m2"] * 1.0e6, "cycle_s": run["cycle_s"], "hot_s": run["hot_s"]}


def _nitrous() -> list[Row]:
    item = _read(FIRED)["nitrous_oxide_2021"]
    return [(item["orifice_diameter_m"], item["orifice_length_m"], item["upstream_pressure_pa"], item["critical_mass_flow_kg_s"], item["critical_mass_flow_uncertainty_kg_s"],
             item["critical_pressure_drop_pa"], item["critical_pressure_drop_uncertainty_pa"], item["water_discharge_coefficient"])]


# The tables -----------------------------------------------------------------------------------------------------------

REPORT_JPL, REPORT_SINK = "BACK-MASSIER-GIER-1965", "NASA-TN-D-6396-SCHACHT-QUENTMEYER-1971"
PLUG_READING = "0.1 MW/m2, 0.8 K and 0.02 cm for one pixel of the page image; a symbol of the figure is 25 pixels wide"
PRESSURE, RATIO = Field("chamber_pressure_pa", "pressure in the chamber", "Pa"), Field("mixture_ratio", "mass flow of oxidizer over fuel", "1")
OXYGEN, FUEL = Field("oxygen_temperature_k", "temperature of the oxygen at the injector", "K"), Field("fuel_temperature_k", "temperature of the fuel at the injector", "K")
LENGTH_RATIO = Field("length_over_radius", "length of the tubes over the radius of the cylinder", "1")

TABLES = (
    Table("jpl_nozzle_tests", "Cooled nozzle with heated air: conditions of 44 tests", (JPL + "tests.json", JPL + "nozzle.json"),
          ((REPORT_JPL, "Table B-1, p. 29, and the headings of Table B-3, pp. 33-54; shape on p. 2 and in Fig. 5, p. 5"),), TYPED, ("test",),
          (TEST, Field("approach_length_m", "length of the cooled duct in front of the nozzle", "m"), Field("stagnation_pressure_pa", "stagnation pressure", "Pa"),
           Field("stagnation_temperature_k", "stagnation temperature", "K"), Field("mass_flow_kg_s", "mass flow", "kg/s"),
           Field("momentum_thickness_m", "momentum thickness of the boundary layer at the nozzle inlet", "m"),
           Field("displacement_thickness_m", "displacement thickness there", "m"), Field("energy_thickness_m", "energy thickness there", "m")),
          _jpl_tests, "The report gives no error for these conditions.", used_by=("validation/jpl_nozzle", "validation/jpl_nozzle_layer"), fixed=_jpl_shape),
    Table("jpl_nozzle_plugs", "Cooled nozzle with heated air: places of the 22 calorimeter plugs", (JPL + "nozzle.json",), ((REPORT_JPL, "table in Fig. 3, p. 3"),), TYPED, ("plug",),
          (PLUG, Field("z_over_length", "axial distance from the nozzle inlet over the length of the nozzle", "1"), Field("area_ratio", "area over throat area", "1"),
           Field("angle_deg", "position around the circumference", "deg"), Field("note", "what the report says about the plug", kind="string")),
          lambda: [tuple(row) for row in _read(JPL + "nozzle.json")["plugs"]], "Not stated.", used_by=("validation/jpl_nozzle",)),
    Table("jpl_nozzle_heat_transfer", "Cooled nozzle with heated air: heat flux, wall temperature and film coefficient at the plugs", (JPL + "heat_transfer.json",),
          ((REPORT_JPL, "Table B-3, pp. 33-54"),), TYPED, ("test", "plug"),
          (TEST, PLUG, Field("heat_flux_w_m2", "heat flux into the wall", "W/m^2"), Field("wall_temperature_k", "temperature of the wall on the gas side", "K"),
           Field("free_stream_temperature_k", "static temperature outside the boundary layer", "K"),
           Field("heat_transfer_coefficient_w_m2_k", "film coefficient: heat flux over adiabatic wall temperature (recovery factor 0.88) less wall temperature", "W/(m^2*K)")),
          _jpl_heat, ("jpl_nozzle", ("heat_transfer_coefficient", "heat_load")), used_by=("validation/jpl_nozzle", "validation/jpl_nozzle_layer")),
    Table("jpl_nozzle_wall_pressure", "Cooled nozzle with heated air: pressure on the wall", (JPL + "wall_pressure.json",), ((REPORT_JPL, "Table B-2, pp. 30-32"),), TYPED,
          ("test", "tap"),
          (TEST, Field("tap", "number of the pressure tap", kind="integer"), Field("z_over_length", "axial distance from the nozzle inlet over the length of the nozzle", "1"),
           Field("area_ratio", "area over throat area", "1"), Field("pressure_over_stagnation_pressure", "static pressure on the wall over the stagnation pressure", "1"),
           Field("separated", "the report marks the flow as separated here", kind="boolean")),
          _jpl_pressure, ("jpl_nozzle", ("wall_pressure",)), used_by=("validation/jpl_nozzle",)),
    Table("jpl_nozzle_inlet_layer", "Cooled nozzle with heated air: friction in front of the nozzle", (JPL_LAYER + "inlet_profiles.json",), ((REPORT_JPL, "table in Fig. 9, p. 9"),),
          TYPED, ("test",),
          (TEST, Field("momentum_reynolds_number", "Reynolds number with the momentum thickness", "1"), Field("half_friction_coefficient", "half the friction coefficient", "1")),
          lambda: [tuple(row) for row in _read(JPL_LAYER + "inlet_profiles.json")["tests"]], ("jpl_nozzle_layer", ("half_friction_coefficient",)),
          used_by=("validation/jpl_nozzle_layer",)),
    Table("nasa_heat_sink_plugs", "Heat-sink chamber with oxygen and hydrogen: film coefficient at six plugs around the circumference, in the cylinder and at the throat", (HEAT_SINK,),
          ((REPORT_SINK, "Table I, pp. 10-11"),), TYPED, ("reading", "place", "plug_number"),
          (Field("reading", "number of the reading in the report", kind="integer"), Field("place", "chamber (area ratio 4.64) or throat", kind="string"),
           Field("plug_number", "order in which the table lists the plugs", kind="integer"), Field("heat_transfer_coefficient_w_m2_k", "film coefficient", "W/(m^2*K)"),
           Field("wall_temperature_k", "temperature of the hot end of the plug", "K"),
           Field("adiabatic_wall_temperature_k", "temperature of a wall without heat flux, computed by the authors", "K"), PRESSURE,
           Field("hydrogen_mass_fraction", "mass of hydrogen over that of all propellants", "1"), RATIO,
           Field("characteristic_velocity_efficiency", "measured over ideal characteristic velocity", "1")),
          _heat_sink_plugs, ("nasa_heat_sink", ("film coefficient",)),
          remarks=("The mixture ratio printed for reading 24, 5.934, contradicts its 15.64 % of hydrogen; 5.394 follows from the latter and is given here.",
                   "Copper heat-sink plugs in a wall that heats up. The values of one reading do not all belong to the same moment."),
          used_by=("validation/nasa_heat_sink", "validation/nasa_heat_sink_layer"), fixed=_heat_sink_fixed),
    Table("nasa_heat_sink_axial", "The same chamber: heat transfer along the wall, as the constant of a correlation", (AXIAL,), ((REPORT_SINK, "contour Fig. 1(a), p. 3; constants Fig. 4(b), p. 8"),),
          FIGURE, ("station",),
          (Field("station", "number of the station; the figure has no station 8", kind="integer"), Field("axial_distance_m", "distance from the throat, negative upstream", "m"),
           Field("diameter_m", "diameter of the wall", "m"),
           Field("correlation_constant", "C in St* Pr*^0.7 = C Re_d*^-0.2, mean of four readings", "1"),
           Field("earlier_tests_low", "lower end of the range with 95 % probability from earlier tests of the same chamber", "1"),
           Field("earlier_tests_high", "upper end of that range", "1")),
          _heat_sink_axial, ("nasa_heat_sink_layer", ("constant of the correlation",)), reading="about 0.0002 in the constant",
          remarks=("Properties at the enthalpy H_s + 0.5 (H_w - H_s) + 0.22 Pr*^(1/3) (H_c - H_s) and the static pressure.",
                   "The diameter printed for station 4, 16.46 cm, contradicts 6.67 in and the area ratio beside it, which both give 16.94 cm. The latter is given here."),
          used_by=("validation/nasa_heat_sink_layer",)),
    Table("nasa_plug_chamber_heat_flux", "Water-cooled chamber with oxygen and hydrogen and a centre body: heat flux at 22 stations", (PLUG_CHAMBER,),
          (("NASA-TP-3380-QUENTMEYER-RONCACE-1993", "Fig. 10, p. 7; geometry pp. 2-4; tests Fig. 9, p. 6"),), FIGURE, ("station", "faceplate"),
          (Field("station", "number of the cooling circuit, from the injector on", kind="integer"), FACEPLATE, Field("axial_distance_m", "distance from the throat, negative upstream", "m"),
           Field("heat_flux_w_m2", "heat of the circuit over its share of the hot wall, mean of the tests", "W/m^2")),
          _plug_flux, ("nasa_plug_chamber", ("heat flux",)), reading=PLUG_READING,
          remarks=("The report prints 54 MW/m2 at the throat for the platelet faceplate, 2.3 % more than for the other one. The readings are 53.6 and 52.5 MW/m2.",
                   "In front of station 5 the propellants do not burn yet."), used_by=("validation/nasa_plug_chamber",), fixed=_plug_fixed),
    Table("nasa_plug_chamber_wall_temperature", "The same chamber: temperature of the hot wall", (PLUG_CHAMBER,), (("NASA-TP-3380-QUENTMEYER-RONCACE-1993", "Fig. 11, p. 7"),), FIGURE,
          ("faceplate", "axial_distance_m"),
          (FACEPLATE, Field("axial_distance_m", "distance from the throat, negative upstream", "m"), Field("wall_temperature_k", "temperature of the hot wall, mean of the tests", "K")),
          _plug_wall, "Not stated.", reading=PLUG_READING, remarks=("The report prints 730 K at the throat for both faceplates. The readings are 728 and 729 K.",),
          used_by=("validation/nasa_plug_chamber",)),
    Table("nasa_dump_cooled_engine", "Engine with liquid oxygen and hydrogen, cooled by hydrogen that is then thrown away: state of the coolant in three firings", (DUMP,),
          (("NASA-TN-D-3532-PAVLI-1966", "Table I, p. 9, and Table II; shape in Fig. 3, p. 3"),), TYPED, ("firing", "probe"),
          (Field("firing", "number of the firing", kind="integer"), Field("probe", "first or second value printed for each manifold", kind="integer"), RATIO,
           Field("coolant_mass_flow_kg_s", "mass flow of the coolant", "kg/s"), Field("chamber_temperature_k", "temperature in the chamber, calculated by the authors", "K"),
           Field("inlet_temperature_k", "temperature of the coolant in the inlet manifold", "K"),
           Field("inlet_gauge_pressure_pa", "its pressure above the ambient one, which the report does not state", "Pa"),
           Field("outlet_temperature_k", "temperature of the coolant in the outlet manifold", "K"), Field("outlet_gauge_pressure_pa", "its pressure above the ambient one", "Pa")),
          _dump_cooled, ("nasa_dump_cooled", ("heat load",)), used_by=("validation/nasa_dump_cooled",)),
    Table("ethanol_burnout", "Flow boiling of ethanol in electrically heated tubes: heat flux at burnout", (BURNOUT,), (("NASA-TM-1998-206612-MEYER", "Table III, p. 6"),), TYPED, ("test",),
          (TEST, Field("pressure_pa", "pressure at the exit of the tube", "Pa"), Field("bulk_temperature_k", "temperature of the liquid there", "K"), Field("velocity_m_s", "velocity", "m/s"),
           Field("saturation_temperature_k", "boiling temperature", "K"), Field("velocity_times_subcooling_m_k_s", "velocity times subcooling, as printed", "m*K/s"),
           Field("burnout_heat_flux_w_m2", "heat flux at burnout", "W/m^2")),
          _burnout, "The report draws a band of 20 % around its correlation and states no error of the measurement.",
          remarks=("Velocity times subcooling, computed from the printed columns, does not give the printed product in the tests with long tubes. The printed product is given.",),
          used_by=("tests/test_burnout.py",)),
    Table("laboratory_coaxial_flames", "Jets of oxygen, air or another gas inside a faster annular stream, with and without a flame: distance at which they are mixed", (LABORATORY,),
          (("SCHUMAKER-2008-COAX", "Table 1, p. 6; Fig. 6(a) and (c), p. 8"),), FIGURE, ("group", "point"),
          (Field("group", "name of the group in the source", kind="string"), Field("point", "number of the point, from left to right", kind="integer"),
           Field("inner_gas", "gas of the inner jet", kind="string"), Field("outer_gas", "gas of the annular stream", kind="string"), Field("burning", "with a flame", kind="boolean"),
           PRESSURE, Field("stoichiometric_mole_fraction", "share of the inner gas in the moles of the stoichiometric mixture, rounded by the source", "1"),
           Field("inner_diameter_m", "diameter of the inner jet", "m"), Field("post_wall_m", "thickness of the wall between the streams", "m"),
           Field("annulus_diameter_m", "outer diameter of the annular stream", "m"),
           Field("inverse_entrainment", "1/(M^(1/2) X_s) with the ratio M of the momentum fluxes, outer over inner, at injection", "1"),
           Field("length_over_diameter", "distance to the stoichiometric mixture on the axis over the inner diameter", "1")),
          _laboratory, "Not stated.", reading="0.3 in the ordinate for groups 3 to 5, 0.2 for the others", used_by=("tests/test_coaxial_flame.py",)),
    Table("bkn_flame_lengths", "Combustor with one coaxial element behind a window: length of the flame", (FLAME + "conditions.json", FLAME + "measured.json"),
          (("MARTIN-2022-BKN", "element Fig. 2, p. 3; load points Table 2, p. 4, and Table 3, p. 12; definition p. 6; lengths Fig. 7(c), p. 10"),), FIGURE, ("load_point", "light"),
          (Field("load_point", "name of the load point; those with hydrogen are numbered here, the source gives no names in the figure", kind="string"),
           Field("light", "light in which the flame was seen: OH, blue, or not named", kind="string"), Field("fuel", "fuel", kind="string"), PRESSURE, RATIO,
           Field("oxygen_mass_flow_kg_s", "mass flow of the oxygen", "kg/s"), Field("fuel_mass_flow_kg_s", "mass flow of the fuel", "kg/s"), OXYGEN, FUEL,
           Field("momentum_flux_ratio", "momentum flux of the fuel over that of the oxygen", "1"),
           Field("flame_length_m", "distance from the injector at which the mean light has fallen to 75 % of its peak", "m"),
           Field("longer_than_window", "the flame leaves the window; its length is at least the given one", kind="boolean"),
           Field("oscillation_over_chamber_pressure", "amplitude of the pressure over the mean pressure", "1")),
          _flame_lengths, ("coaxial_flame", ("flame length",)), reading="about 3 mm in the length and 0.5 in the ratio of the momentum fluxes",
          remarks=("Stated by the source: 1.1 % in the pressure, 5 % in the mixture ratio, 3 % in the flows and 3.5 K in the temperatures.",
                   "The three flames of natural gas with a length are torn apart by violent oscillations."),
          used_by=("validation/coaxial_flame",), fixed=_flame_fixed),
    Table("bkn_flame_response", "The same combustor: blue light of the flame against the pressure at the first longitudinal mode", (RESPONSE + "load_points.json", RESPONSE + "measured.json"),
          (("MARTIN-2025-BKN-FTF", "Table 1, p. 3; Fig. 4, p. 6; Table 2, p. 9"),), FIGURE + ", the time lag " + TYPED, ("load_point",),
          (Field("load_point", "name of the load point; the number behind H2 counts as in the table of the lengths", kind="string"), Field("fuel", "fuel", kind="string"), PRESSURE, RATIO,
           Field("frequency_hz", "frequency of the first longitudinal mode", "Hz"),
           Field("phase_deg", "phase of the light of the whole window over the pressure, negative if the light follows; empty where both are not coherent", "deg"),
           Field("phase_near_injector_low_deg", "smallest phase in the first 60 mm", "deg"), Field("phase_near_injector_high_deg", "largest phase in the first 60 mm", "deg"),
           Field("time_lag_s", "time lag that the source states", "s"), Field("time_lag_uncertainty_s", "its uncertainty as stated", "s"), Field("note", "remark", kind="string")),
          _flame_response, "Stated for the time lag, in its own column. Not stated for the phase.", reading="about 5 degrees in the phase",
          remarks=("The source divides every gain by the largest one of its load point. No absolute gain is known, so none is given.",),
          used_by=("research/r6_coaxial_response",)),
    Table("bkd_modes", "Combustor with 42 coaxial elements: first tangential mode", (FIRED,),
          (("URBANO-2016-BKD", "Table 1, p. 131, and Sect. 5.1"), ("ARMBRUSTER-2021-BKD", "Table 1, p. 254; frequencies p. 257"), ("MARTIN-2021-BKD-LNG", "Table 1; Table 2, p. 948; p. 947"),
           ("CHEMNITZ-2017-BKD", "Table 1, p. 10; Sect. 5.1.2, pp. 8-9; p. 12")), WORDS, ("load_point", "source", "method"),
          (Field("load_point", "name of the load point", kind="string"), Field("mode", "mode", kind="string"), Field("fuel", "fuel", kind="string"), PRESSURE, RATIO, OXYGEN, FUEL,
           Field("frequency_hz", "measured frequency", "Hz"), Field("growth_rate_1_s", "measured growth rate, negative if the mode decays", "1/s"),
           Field("method", "how the growth rate was found, or that only the frequency is known", kind="string"), Field("source", "key of the source", kind="string")),
          _bkd, ("bkd", ("frequency of 1T", "growth rate of 1T")),
          remarks=("The two analyses of the decay differ by a factor of ten between LP1 and the points near it, and the source leaves the reason open.",
                   "The frequency of test A with natural gas is given as about 5 kHz."),
          used_by=("validation/bkd",), fixed=_bkd_fixed),
    Table("bkd_frequency_ratios", "The same combustor: ratios of the frequencies of the tangential modes, mean of 92 load points", (FIRED,),
          (("GROENING-2013-BKD", "Table 1"),), TYPED, ("modes",), (Field("modes", "which mode over which", kind="string"), Field("frequency_ratio", "ratio of their frequencies", "1")),
          _bkd_ratios, ("bkd", ("frequency ratio",)), used_by=("validation/bkd",)),
    Table("cvrc_longitudinal_mode", "Combustor with one element and an oxidizer post of variable length: first longitudinal mode in eight tests", (FIRED,), (("YU-2011-CVRC", "Table 1"),),
          TYPED, ("row",),
          (Field("row", "row of the table in the source", kind="integer"), Field("post_length_m", "length of the oxidizer post", "m"), Field("frequency_hz", "frequency", "Hz"),
           Field("growth_rate_1_s", "growth rate while the oscillation is small; empty for the stable test", "1/s"), Field("limit_cycle_amplitude_pa", "amplitude of the pressure at the end of the growth", "Pa")),
          _cvrc, ("cvrc", ("frequency of 1L", "growth rate of 1L")), used_by=("validation/cvrc",), fixed=lambda: {"chamber_length_m": _read(FIRED)["cvrc_2011"]["chamber_length_m"]}),
    Table("cold_cylinder_with_tubes", "Cylinder of cold air with a ring of 42 quarter-wave tubes: frequencies and decay rates over the length of the tubes", (RING,),
          (("OSCHWALD-MARPERT-2011", "frequencies Fig. 4, p. 344; spectra Fig. 6, p. 345; decay rates Figs. 8 and 9, p. 347, and Fig. 10, p. 348"),), FIGURE,
          ("mode", "end_plates", "read_as", "length_over_radius"),
          (Field("mode", "mode, with the sign that the source gives to the two modes of a coupled pair", kind="string"), Field("end_plates", "thin or thick end plates, where the figure says it", kind="string"),
           Field("read_as", "sign of the figure or peak of a measured spectrum", kind="string"), LENGTH_RATIO, Field("frequency_hz", "frequency", "Hz"),
           Field("decay_rate_1_s", "decay rate of the pressure amplitude: pi times the width of the resonance at half its height", "1/s")),
          _ring, ("cold_absorber", ("frequency", "decay_rate")), reading="1.5 Hz for a sign, 2.5 Hz for a peak of a spectrum, 0.3 1/s and 0.002 in the length over the radius",
          remarks=("The source is open access under CC BY-NC 3.0, stated on its first page.",),
          used_by=("validation/cold_absorber",), fixed=_ring_fixed),
    Table("supersonic_hydrogen_flame", "Supersonic flame of a hydrogen jet in hot, wet air: means and fluctuations of mixture fraction, temperature and five species across the jet at seven distances", (SUPERSONIC_FLAME,),
          (("NASA-CR-189544-CHENG-1991", "Appendix B, pp. 156-172; burner Table 6, p. 103"),), TYPED, ("distance_over_diameter", "place_over_diameter"),
          (Field("distance_over_diameter", "distance from the nozzle over the inner diameter of the fuel tube, 2.36 mm", "1"), Field("place_over_diameter", "place across the jet over that diameter", "1"),
           Field("mixture_fraction", "mean share of the mass that comes from the hydrogen jet", "1"), Field("mixture_fraction_deviation", "standard deviation of it over the shots", "1"),
           Field("temperature_k", "mean temperature", "K"), Field("temperature_deviation_k", "standard deviation of it over the shots", "K"),
           *(field for name, label in (("oxygen", "oxygen"), ("nitrogen", "nitrogen"), ("water", "water"), ("hydrogen", "hydrogen"), ("hydroxyl", "hydroxyl, OH"))
             for field in (Field(f"{name}_mole_fraction", f"mean mole fraction of {label}", "1"), Field(f"{name}_mole_fraction_deviation", "standard deviation of it over the shots", "1")))),
          _supersonic_flame, ("supersonic_hydrogen_flame", ("mean temperature", "mean mole fraction of H2O")), used_by=("validation/supersonic_hydrogen_flame",), fixed=_supersonic_flame_fixed,
          remarks=("Only places with a mean mixture fraction above about 0.0005 were typed; the report goes on into the unmixed air.", "The printed sums of the mole fractions lie between 0.97 and 1.04.",
                   "The place across the jet is counted from the largest mean mixture fraction.")),
    Table("coaxial_injector_screech", "Engine of 89 kN with oxygen and hydrogen from coaxial elements, hydrogen cooled until the chamber screeched: state at the transition", (SCREECH, SCREECH_ELEMENTS),
          (("NASA-TN-D-3373-WANHAINEN-1966", "Tables I and II, pp. 6, 12-13"), ("NASA-TN-D-4733-WANHAINEN-1968", "Table II (a), pp. 12-13"), ("NASA-TM-X-2982-HANNUM-1974", "Table II, p. 23; elements Fig. 4, p. 29"),
           ("NASA-TN-D-4851-SALMI-1968", "Tables I and II, pp. 9 and 14")), TYPED, ("report", "firing"),
          (Field("report", "report that gives the firing", kind="string"), Field("firing", "number of the test, row of the table, or row of the cross plots", kind="string"),
           Field("injector", "bores of oxygen and hydrogen in inches with the form of the element, or what is special about it", kind="string"), Field("elements", "number of elements", kind="integer"),
           Field("oxygen_bore_m", "diameter of the oxygen tube at its end", "m"), Field("hydrogen_area_m2", "section of all hydrogen annuli at their end", "m^2"),
           Field("contraction_ratio", "section of the chamber over that of the throat", "1"), Field("hydrogen_temperature_k", "temperature of the hydrogen in the injector at the transition, or while it was stable or unstable", "K"),
           Field("chamber_pressure_pa", "pressure at the injector", "Pa"), Field("hydrogen_flow_kg_s", "hydrogen flow", "kg/s"), Field("oxygen_flow_kg_s", "oxygen flow", "kg/s"),
           Field("outcome", "transition: screech began at this state; stable or unstable: no change was seen", kind="string")),
          _screech, ("nasa_screech", ("hydrogen temperature at the transition",)), used_by=("validation/nasa_screech", "validation/nasa_screech_elements"),
          remarks=("The cylinder was 0.324 m long in the first two reports, 0.305 m in NASA TN D-4851 and 0.432 m in NASA TM X-2982.",
                   "The rows of NASA TM X-2982 are its cross plots at a mixture ratio of 5, not single firings.",
                   "The oxygen flow of test 432 is printed as 53.34 lb/s; the mixture ratio and the velocity of the same row belong to 58.34, which is given here.",
                   "The firings of NASA TN D-4733 with warmed oxygen are left out because its authors found the stability limit of that injector shifted.",
                   "NASA TN D-4851 prints total flow and mixture ratio, from which the two flows follow here."),
          fixed=lambda: {"propellants": "liquid oxygen and hydrogen", "chamber_diameter_m": _read(SCREECH)["engine"]["chamber_diameter_in"] * INCH}),
    Table("ct57_liner_impedance", "Ceramic liner of narrow tubes without mean flow: impedance", (LINER,), (("JONES-WATSON-PARROTT-2005", "Table 9, p. 18; liner p. 6"),), TYPED,
          ("frequency_hz", "evaluation"),
          (Field("frequency_hz", "frequency", "Hz"), Field("evaluation", "program of the authors that finds the impedance from the sound pressure along the duct", kind="string"),
           Field("resistance_over_rho_c", "real part of the impedance over rho c", "1"),
           Field("reactance_over_rho_c", "imaginary part over rho c, for the time factor exp(i omega t)", "1")),
          _liner, ("ct57", ("resistance", "reactance")), used_by=("validation/ct57",),
          fixed=_liner_fixed),
    Table("cryogenic_choked_flow", "Subcooled and supercritical nitrogen, methane, hydrogen and oxygen in smooth venturis: critical mass flux and throat pressure", (CHOKED,),
          (("NASA-TP-1484", "Tables VI, X and XI; venturis in Tables I to III"), ("NASA-TN-D-8169", "Table IV (a) to (d)")), TYPED, ("fluid", "reading"),
          (Field("fluid", "fluid", kind="string"), Field("reading", "number of the reading in the report", kind="string"),
           Field("stagnation_temperature_k", "temperature in front of the nozzle", "K"), Field("stagnation_pressure_pa", "pressure in front of the nozzle", "Pa"),
           Field("throat_pressure_over_stagnation_pressure", "static pressure at the throat over that in front", "1"),
           Field("critical_mass_flux_kg_m2_s", "mass flow over the area of the throat, independent of the back pressure", "kg/(m^2*s)")),
          _choked, ("cryogenic_choked_flow", ("critical mass flux", "throat pressure over stagnation pressure")),
          remarks=("Throat of 3.6 mm (conical, nitrogen and oxygen) or 2.9 mm (elliptical inlet, methane and hydrogen).",
                   "Reading 117-1011 prints a throat ratio of 0.991; the two pressures printed in the same row give 0.090, which is given here.",
                   "Reading 687 is printed as a second 683.",
                   "The mass fluxes of oxygen at 159 K below 36 bar are larger than any adiabatic flow from the printed state can carry; the report states no error of the flow."),
          used_by=("validation/cryogenic_choked_flow",)),
    Table("liquid_blend_densities", "Liquid blends of methane, ethane, propane and nitrogen at their boiling point: density and pressure", (BLENDS,),
          (("NBS-MONOGRAPH-172", "pp. 72-73, 109 and 111"),), TYPED, ("blend", "reading"),
          (Field("blend", "name of the blend; mixtures A to G as in the source, binary blends numbered here", kind="string"), Field("reading", "number of the reading of this blend", kind="integer"),
           *(Field(f"{name}_mole_fraction", f"moles of {name} over all", "1") for name in ("methane", "ethane", "propane", "nitrogen")),
           Field("temperature_k", "temperature on the scale of 1968", "K"), Field("density_kg_m3", "density of the liquid: the printed amount density times the molar mass of the blend", "kg/m^3"),
           Field("pressure_pa", "approximate vapor pressure; empty where none is printed", "Pa")),
          _blends, ("lng_density", ("liquid density", "bubble pressure")), remarks=("Blends with butanes are left out.",), used_by=("validation/lng_density",)),
    Table("cooled_cylinder_life", "Cylinders with cooled walls of copper alloys, fired with oxygen and hydrogen until they failed: cycles and wall temperatures", (CYLINDERS,),
          (("NASA-TM-X-73665", "Table I, p. 7; Figs. 15 to 17 and 19"),), "cycles typed from a printed table, temperatures read from figures", ("cylinder",),
          (Field("cylinder", "serial number of the cylinder", kind="integer"), Field("metal", "metal of the inner wall", kind="string"), Field("length_m", "length of the cylinder", "m"),
           Field("cycles", "firings until coolant leaked, or until the tests ended", kind="integer"), Field("failed", "false for the cylinder that did not fail", kind="boolean"),
           Field("hot_side_temperature_k", "largest temperature of the wall on the side of the gas", "K"),
           Field("largest_temperature_range_k", "range of the difference between hot side and back side in one cycle", "K")),
          _cylinders, ("cooled_cylinder_life", ("cycles to failure",)), reading="about 1 % of a temperature",
          remarks=("The marks 2000 and 4000 on the axes in kelvin of the report are misplaced. The scale in degrees Rankine agrees with the other figures and was used.",),
          used_by=("validation/cooled_cylinder_life",), fixed=_cylinder_fixed),
    Table("rl10_engine", "Engine RL10A-3-3A on a ground test stand: ten measured values at five operating points", (RL10 + "tests.json",),
          (("NASA-CR-190786-BINDER-1993", "Tables 1 to 5"), ("NASA-TM-107318-BINDER", "engine and run, p. 25")), TYPED, ("point",),
          (Field("point", "number of the table", kind="integer"), Field("thrust_n", "thrust; the comparison takes it for the thrust in vacuum", "N"), Field("mixture_ratio", "oxygen over hydrogen by mass at the inlets of the engine", "1"),
           Field("hydrogen_tank_pressure_pa", "total pressure in the hydrogen tank", "Pa"), Field("hydrogen_tank_temperature_k", "temperature there", "K"),
           Field("oxygen_tank_pressure_pa", "total pressure in the oxygen tank", "Pa"), Field("oxygen_tank_temperature_k", "temperature there", "K"),
           Field("hydrogen_pump_discharge_pressure_pa", "static pressure behind the hydrogen pump", "Pa"), Field("hydrogen_pump_inlet_flow_m3_s", "volume flow into the hydrogen pump", "m^3/s"),
           Field("venturi_inlet_pressure_pa", "static pressure in front of the venturi behind the cooling jacket", "Pa"), Field("turbine_inlet_temperature_k", "temperature in front of the turbine", "K"),
           Field("hydrogen_manifold_pressure_pa", "static pressure in the manifold of the hydrogen injector", "Pa"), Field("oxygen_pump_discharge_pressure_pa", "static pressure behind the oxygen pump", "Pa"),
           Field("oxygen_pump_speed_rad_s", "speed of the oxygen pump; the turbine turns 2.5 times as fast", "rad/s"), Field("oxygen_pump_inlet_flow_m3_s", "volume flow into the oxygen pump", "m^3/s"),
           Field("oxygen_plenum_pressure_pa", "static pressure in front of the oxygen injector", "Pa"), Field("chamber_pressure_pa", "static pressure in the chamber", "Pa")),
          _rl10_points, "The report gives no error for these values.", used_by=("validation/rl10_engine",), remarks=("The original also holds what NASA's simulation program calculated for the same points.",)),
    Table("rl10_wall_and_tubes", "The same engine: radius of the wall and outside dimensions of the cooling tubes", (RL10 + "engine.json",),
          (("TOMSIK-1994-RECOP", "Figs. 4, 5 and 10"), ("NASA-TM-107318-BINDER", "Table 2.5.1, p. 6")), FIGURE, ("part", "axial_distance_m"),
          (Field("part", "wall, or the tubes that lie side by side at this place", kind="string"), Field("axial_distance_m", "distance from the throat, negative upstream", "m"),
           Field("wall_radius_m", "radius of the wall", "m"), Field("tube_height_m", "outside height of a tube, away from the gas", "m"), Field("tube_width_m", "outside width of a tube around the circumference", "m")),
          _rl10_shape, "Design values without a tolerance.", reading="about 1 % of the height and width of a tube", used_by=("validation/rl10_engine",), fixed=_rl10_shape_fixed),
    Table("rl10_pumps_and_turbine", "The same engine: characteristics of pumps and turbine as its maker gave them to NASA", (RL10 + "engine.json",),
          (("NASA-TM-107318-BINDER", "Tables 2.2.1 and 2.3.1, pp. 4-5; Figs. 4.1.1 to 4.1.8, 4.1.16 and 4.1.17, pp. 46-49 and 54"),), "points read from figures, polynomials typed from the text beside them", ("number",),
          (Field("number", "order of the rows here", kind="integer"), Field("characteristic", "part and quantity", kind="string"), Field("power", "power that a coefficient belongs to; empty for a point of a curve", kind="integer"),
           Field("pressure_ratio", "of the turbine, for its area", "1"),
           Field("place", "flow coefficient Q/(pi D b U) of a hydrogen stage, speed over design speed, or blade speed over the velocity of an ideal stage", "1"),
           Field("value", "head coefficient g H/U^2, efficiency, factor, or the coefficient of a polynomial", "1"), Field("area_m2", "effective area of the turbine", "m^2")),
          _rl10_maps, "Not stated.", reading="about 0.003 in a coefficient or an efficiency", used_by=("validation/rl10_engine",), fixed=_rl10_maps_fixed,
          remarks=("Variables of the polynomials: 14.81481 phi - 1 with phi = 5.495 Q/N in gal/min and rev/min for the head of the oxygen pump, 2.105263 Q N_d/N - 1.021052 in ft3/s for its efficiency.",
                   "N/7500 - 1 in rev/min for the factor on that efficiency, and the velocity ratio for the turbine.", "The second coefficient of the head of the oxygen pump is printed ten times as large; the printed curve and its points need the value given here.")),
    Table("rl10_lines", "The same engine: loss of total pressure in lines and injectors", (RL10 + "engine.json",), (("NASA-TM-107318-BINDER", "Table 6.1.1, p. 37"),), TYPED, ("place",),
          (Field("place", "from where to where", kind="string"), Field("total_pressure_drop_pa", "loss of total pressure", "Pa"), Field("mass_flow_kg_s", "mass flow", "kg/s"),
           Field("inlet_density_kg_m3", "density at the inlet", "kg/m^3")),
          _rl10_lines, "Calculated state of the engine with the resistances of its maker, not a measurement.", used_by=("validation/rl10_engine",)),
    Table("nitrous_oxide_critical_flow", "Saturated nitrous oxide through one hole: critical flow", (FIRED,), (("AEROSPACE-2021-N2O", "single injectors, critical point of the flow curve"),), WORDS,
          ("orifice_diameter_m",),
          (Field("orifice_diameter_m", "diameter of the hole", "m"), Field("orifice_length_m", "length of the hole", "m"), Field("upstream_pressure_pa", "pressure in front, saturated liquid", "Pa"),
           Field("critical_mass_flow_kg_s", "largest mass flow", "kg/s"), Field("critical_mass_flow_uncertainty_kg_s", "its uncertainty as stated", "kg/s"),
           Field("critical_pressure_drop_pa", "pressure drop from which the flow does not rise any more", "Pa"),
           Field("critical_pressure_drop_uncertainty_pa", "its uncertainty as stated", "Pa"), Field("water_discharge_coefficient", "discharge coefficient of the hole with water", "1")),
          _nitrous, ("nitrous_oxide", ("critical mass flow", "critical pressure drop")), used_by=("validation/nitrous_oxide",)),
)


# Files ----------------------------------------------------------------------------------------------------------------


def shown(value: object) -> str:
    """Text of a cell; numbers with six significant digits, more than any source prints."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if not isinstance(value, float):
        return str(value)
    return repr(float(f"{value:.6g}")).removesuffix(".0")


def text_of(table: Table) -> str:
    """A table as comma-separated text with a line of names."""
    names, rows = [field.name for field in table.fields], table.rows()
    where = [names.index(name) for name in table.key]
    keys = [tuple(shown(row[k]) for k in where) for row in rows]
    if len(set(keys)) != len(keys) or any(len(row) != len(names) for row in rows):
        raise SystemExit(f"{table.name}: rows do not fit the columns or the key is not unique")
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerows([names, *([shown(value) for value in row] for row in rows)])
    return stream.getvalue()


def references() -> dict[str, dict[str, Any]]:
    """Entries of docs/references.json by key."""
    return {entry["key"]: entry for section in _read("docs/references.json")["sections"] for entry in section["references"]}


def source_of(key: str) -> tuple[str, str]:
    """Bibliographic text of a source without the remarks on its use, and its address."""
    text = references()[key]["text"]
    address = re.search(r"<(https?://[^>]+)>", text)
    if address is None:
        raise SystemExit(f"{key} has no address")
    title = re.split(r"(?<=\d{4}): |\. Used: |, open copy|, open access| <http", text)[0]
    return title.replace("*", "").removesuffix("."), address.group(1)


def errors(table: Table) -> list[dict[str, Any]]:
    """What the source says about its own error: from the declaration of the comparison, or in words."""
    if isinstance(table.error, str):
        return [{"statement": table.error}]
    case, quantities = table.error
    declared = {item["name"]: item["measurement_uncertainty"] for item in _read(f"validation/{case}/declaration.json")["quantities"]}
    kept = ("status", "statement", "locator", "smallest", "largest")
    return [{"quantity": name, **{key: declared[name][key] for key in kept if key in declared[name]}} for name in quantities]


def record(table: Table, text: str) -> dict[str, Any]:
    """Description of a table in the form of a Data Package, with fields of its own for what that format does not know."""
    originals = [_read(path) for path in table.originals]
    printed = [remark for original in originals for remark in original.get("remarks", ())] if table.originals[0].startswith("validation/jpl") else []
    return {
        "name": table.name.replace("_", "-"), "title": table.title, "path": f"{table.name}.csv", "type": "table", "format": "csv", "mediatype": "text/csv", "encoding": "utf-8",
        "bytes": len(text.encode()), "hash": f"sha256:{hashlib.sha256(text.encode()).hexdigest()}",
        "schema": {"fields": [{"name": field.name, "type": field.kind, **({"unit": field.unit} if field.unit else {}), "description": field.meaning,
                               **({"constraints": {"required": True}} if field.name in table.key else {})} for field in table.fields],
                   "primaryKey": list(table.key), "missingValues": [""]},
        "sources": [{"title": source_of(key)[0], "path": source_of(key)[1], "key": key, "locator": pages} for key, pages in table.sources],
        "how": table.how, **({"readingError": table.reading} if table.reading else {}), "measurementError": errors(table),
        **({"remarks": [*printed, *table.remarks]} if printed or table.remarks else {}),
        **({"fixed": {name: float(shown(value)) if isinstance(value, float) else value for name, value in table.fixed().items()}} if table.fixed else {}),
        "originals": list(table.originals), "usedBy": list(table.used_by)}


def files() -> dict[Path, str]:
    """All files of the data set except its page."""
    found, resources = {}, []
    for table in TABLES:
        text = text_of(table)
        found[FOLDER / f"{table.name}.csv"] = text
        resources.append(record(table, text))
    package = {
        "$schema": "https://datapackage.org/profiles/2.0/datapackage.json", "name": "rocket-propulsion-measurements",
        "title": "Measurements of heat transfer, flames and oscillations in rocket chambers and nozzles, digitised from public reports",
        "description": "Every number was typed or read from a figure for a comparison with Rocket Propulsion Lab. Units are SI. The numbers belong to the reports that measured them: cite those.",
        "version": __version__, "homepage": "https://github.com/ayberkdt/Rocket-Propulsion-Lab/tree/main/data",
        "contributors": [{"title": "Ayberk Demirkanat", "roles": ["compiler"]}],
        "keywords": ["rocket engine", "heat transfer", "nozzle", "combustion instability", "coaxial flame", "validation data"], "resources": resources}
    return {**found, DESCRIPTOR: json.dumps(package, indent=1, ensure_ascii=False) + "\n"}


def count() -> str:
    """Number of tables and rows."""
    return f"{len(TABLES)} tables with {sum(len(table.rows()) for table in TABLES):,} rows"


def overview() -> str:
    """Table of the tables for the page of the data set, as ``scripts/evidence.py`` writes it."""
    lines = ["| Table | What was measured | Rows | Source | How the numbers got here | Error stated by the source |", "|---|---|---|---|---|---|"]
    for table in TABLES:
        states = {item.get("status", "in words") for item in errors(table)}
        said = "yes" if states == {"stated"} else "partly" if "stated" in states or table.name == "bkn_flame_response" else "no"
        sources = ", ".join(f"[{key}]({source_of(key)[1]})" for key, _ in table.sources)
        lines.append(f"| [`{table.name}`]({table.name}.csv) | {table.title} | {len(table.rows())} | {sources} | {table.how} | {said} |")
    return "\n".join(lines)


def stale() -> list[str]:
    """Files that do not fit the originals or belong to no table."""
    wanted = files()
    found = [path for path, text in wanted.items() if not path.exists() or path.read_text("utf-8") != text]
    return [path.relative_to(ROOT).as_posix() for path in (*found, *(path for path in FOLDER.glob("*.csv") if path not in wanted))]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="only report files that do not fit the originals")
    arguments, changed = parser.parse_args(), stale()
    if arguments.check:
        print("\n".join(f"{name} does not fit the originals" for name in changed) or "The data set fits its originals.")
        return int(bool(changed))
    FOLDER.mkdir(exist_ok=True)
    for path, text in files().items():
        path.write_text(text, encoding="utf-8", newline="\n")
    print(f"{len(TABLES)} tables, {len(changed)} files written anew")
    return 0


#: Sections of data/README.md for scripts/evidence.py.
SECTIONS = {"measurement-tables": overview, "measurement-count": count}


if __name__ == "__main__":
    sys.exit(main())
