"""Numbers that an answer reports beside its main result follow from the others or from the inputs.

Random faults in the source (``scripts/physics_faults.py``) kept finding such numbers without a test. Each line here holds
one of them against a relation written for this file: a definition, a balance, or a sum over the listed parts.
"""

from __future__ import annotations

import math
import statistics
import unittest
from collections.abc import Iterator
from itertools import pairwise
from math import cos, pi, radians, sin, sqrt, tan, tanh
from typing import Any

from rocket_propulsion.api.answers import answer
from rocket_propulsion.core.errors import FeatureUnavailableError
from tests.test_route_examples import EXAMPLES

G0 = 9.80665
GAS_CONSTANT = 8.31446261815324


def integral(places: list[float], values: list[float]) -> float:
    """Trapezoidal rule."""
    return math.fsum(0.5 * (b - a) * (f + g) for (a, b), (f, g) in zip(pairwise(places), pairwise(values), strict=True))


def holders(part: Any, name: str) -> Iterator[dict[str, Any]]:
    """Every record inside an answer that has a field of this name."""
    if isinstance(part, dict):
        if name in part:
            yield part
        for inner in part.values():
            yield from holders(inner, name)
    elif isinstance(part, list):
        for inner in part:
            yield from holders(inner, name)


class ReportedNumbers(unittest.TestCase):
    def ask(self, route: str, **request: Any) -> tuple[dict[str, Any], dict[str, Any]]:
        """Data of an answer to the stored example with some changes, and all inputs that were used."""
        try:
            found = answer(f"/api/v1/{route}", {**EXAMPLES[f"/api/v1/{route}"], **request})
        except FeatureUnavailableError as error:
            self.skipTest(str(error))
        return found["data"], {**found["record"]["defaults"], **found["record"]["inputs"]}

    def same(self, name: str, found: float, expected: float, relative: float = 1e-9) -> None:
        with self.subTest(name):
            self.assertLessEqual(abs(found - expected), relative * max(abs(found), abs(expected)), (found, expected))


class Aerodynamics(ReportedNumbers):
    def test_airfoil(self) -> None:
        data, inputs = self.ask("airfoil")
        thin, alpha = data["thin"], radians(inputs["angle_of_attack_deg"])
        self.same("angle", thin["angle_of_attack_rad"], alpha)
        self.same("first coefficient", thin["fourier_a0"], alpha - thin["ideal_angle_of_attack_rad"])
        self.same("moment about the leading edge", thin["moment_coefficient_leading_edge"],
                  thin["moment_coefficient_quarter_chord"] - 0.25 * thin["lift_coefficient"])
        self.same("centre of pressure", thin["center_of_pressure"], 0.25 - thin["moment_coefficient_quarter_chord"] / thin["lift_coefficient"])
        self.assertEqual(data["panel"]["panel_count"], len(data["cp"]))
        self.assertTrue(all(0.0 < point["x_over_c"] < 1.0 for point in data["cp"]))
        for point in data["sweep"]:
            self.same("thin airfoil in the sweep", point["thin_lift_coefficient"],
                      2.0 * pi * (radians(point["angle_of_attack_deg"]) - thin["zero_lift_angle_rad"]), 1e-8)
        first, last = data["sweep"][0], data["sweep"][-1]
        between = (inputs["angle_of_attack_deg"] - first["angle_of_attack_deg"]) / (last["angle_of_attack_deg"] - first["angle_of_attack_deg"])
        self.same("panels in the sweep", first["panel_lift_coefficient"] + between * (last["panel_lift_coefficient"] - first["panel_lift_coefficient"]),
                  data["panel"]["lift_coefficient"], 0.01)

    def test_wing(self) -> None:
        data, inputs = self.ask("wing", tip_twist_deg=-2.0)
        stations = sorted(data["spanwise"], key=lambda point: point["y_over_semispan"])
        taper, places = inputs["taper_ratio"], [point["y_over_semispan"] for point in stations]
        chord = [2.0 * (1.0 - (1.0 - taper) * abs(place)) / (1.0 + taper) for place in places]  # over the mean chord
        lift = integral(places, [width * point["section_lift_coefficient"] for width, point in zip(chord, stations, strict=True)])
        self.same("lift of all sections", lift / (places[-1] - places[0]), data["lift_coefficient"], 0.02)

    def test_launch_vehicle(self) -> None:
        data, inputs = self.ask("launch-vehicle-aero")
        alpha, diameter = radians(inputs["angle_of_attack_deg"]), inputs["diameter_m"]
        geometry, flow, drag = data["geometry"], data["crossflow"], data["drag"]
        self.same("cosine", data["axial_load_direction"]["cos_alpha"], cos(alpha))
        self.same("sine", data["axial_load_direction"]["sin_alpha"], sin(alpha))
        # Arc of an ogive over its nose, then a cylinder.
        nose, body, radius = inputs["nose_length_m"], inputs["body_length_m"], 0.5 * diameter
        arc = (radius**2 + nose**2) / (2.0 * radius)
        steps = [nose * k / 4000 for k in range(4001)]
        widths = [2.0 * (sqrt(arc**2 - (nose - x) ** 2) + radius - arc) for x in steps]
        area = integral(steps, widths) + diameter * body
        moment = integral(steps, [x * width for x, width in zip(steps, widths, strict=True)]) + diameter * body * (nose + 0.5 * body)
        self.same("planform area", geometry["planform_area_m2"], area, 1e-6)
        self.same("centre of the planform", geometry["planform_centroid_m"], moment / area, 1e-6)
        inviscid, viscous = flow["potential_normal_force_coefficient"], flow["viscous_normal_force_coefficient"]
        self.same("inviscid part", inviscid, sin(2.0 * alpha) * cos(0.5 * alpha))
        self.same("drag of incidence", flow["foredrag_increment_coefficient"], sin(2.0 * alpha) * sin(0.5 * alpha) + viscous * sin(alpha))
        self.same("lift", flow["lift_coefficient"], inviscid + viscous * cos(alpha))
        self.same("moment about the nose", flow["pitching_moment_coefficient"], -flow["normal_force_coefficient"] * flow["center_of_pressure_m"] / diameter)
        self.same("friction drag", drag["friction_drag_coefficient"], drag["skin_friction"]["compressible_coefficient"] * geometry["wetted_area_m2"]
                  / data["reference_area_m2"] * (1.0 + 0.5 / geometry["fineness_ratio"]))
        self.assertTrue(0.0 < drag["forebody_pressure_drag_coefficient"] < 0.05 * drag["friction_drag_coefficient"])
        self.assertEqual(data["atmosphere"]["geometric_altitude_m"], inputs["altitude_m"])

    def test_supersonic_airfoil(self) -> None:
        """Diamond with half angle ``d`` at ``a``: a pressure of ``2/B`` times the angle on every face, summed and turned into the wind."""
        data, inputs = self.ask("supersonic-body")
        cone, at_angle = data["cone"], data["at_angle"]
        mach, alpha, half = inputs["mach"], radians(inputs["angle_of_attack_deg"]), radians(inputs["airfoil_half_angle_deg"])
        self.same("Mach number", cone["free_stream_mach"], mach)
        self.same("gas on the cone", cone["surface_pressure_ratio"], cone["surface_density_ratio"] * cone["surface_temperature_ratio"])
        self.same("temperature on the cone", cone["surface_temperature_ratio"], (1.0 + 0.2 * mach**2) / (1.0 + 0.2 * cone["surface_mach"] ** 2))
        slope = sqrt(mach * mach - 1.0)
        normal, along = 4.0 * alpha / slope, 4.0 * half * tan(half) / slope
        self.same("lift, first order", at_angle["ackeret_lift"], normal * cos(alpha) - along * sin(alpha))
        self.same("drag, first order", at_angle["ackeret_drag"], normal * sin(alpha) + along * cos(alpha))
        for method in ("busemann", "shock_expansion"):
            self.same(f"lift, {method}", at_angle[f"{method}_lift"], at_angle["ackeret_lift"], 0.03)
            self.same(f"drag, {method}", at_angle[f"{method}_drag"], at_angle["ackeret_drag"], 0.03)

    def test_flat_plate(self) -> None:
        data, inputs = self.ask("flat-plate")
        air, plate = data["atmosphere"], data["van_driest_ii"]

        def viscosity(temperature: float) -> float:  # Sutherland
            return 1.716e-5 * (temperature / 273.15) ** 1.5 * (273.15 + 110.4) / (temperature + 110.4)

        self.assertEqual(air["geometric_altitude_m"], inputs["altitude_m"])
        self.same("Reynolds number", data["reynolds_length"], air["density_kg_m3"] * data["velocity_m_s"] * inputs["length_m"]
                  / viscosity(air["temperature_k"]), 0.01)
        for name, prandtl in (("laminar", 0.71), ("turbulent", 0.71)):
            layer = data[name]
            self.same(f"{name}: density", layer["reference_density_kg_m3"], air["density_kg_m3"] * air["temperature_k"] / layer["reference_temperature_k"])
            self.same(f"{name}: viscosity", layer["reference_viscosity_pa_s"], viscosity(layer["reference_temperature_k"]), 0.01)
            self.same(f"{name}: Reynolds number", layer["reference_reynolds"], layer["reference_density_kg_m3"] * data["velocity_m_s"] * inputs["length_m"]
                      / layer["reference_viscosity_pa_s"])
            self.same(f"{name}: shear", layer["wall_shear_pa"], 0.5 * layer["reference_density_kg_m3"] * data["velocity_m_s"] ** 2 * layer["local_skin_friction"])
            self.same(f"{name}: heat transfer", layer["reference_stanton"], 0.5 * layer["local_skin_friction"] * prandtl ** (-2.0 / 3.0), 1e-3)
            self.same(f"{name}: last point", data["sweep"][-1][f"{name}_cf"], layer["local_skin_friction"])
        self.same("momentum thickness", plate["momentum_reynolds"], 0.5 * plate["reynolds_x"] * plate["average_skin_friction"])
        self.same("incompressible friction", plate["incompressible_average_skin_friction"], plate["f_c"] * plate["average_skin_friction"])
        self.same("scale of the length", plate["f_x"], plate["f_theta"] / plate["f_c"])
        self.same("scale of the thickness", plate["f_theta"], viscosity(plate["edge_temperature_k"]) / viscosity(plate["wall_temperature_k"]), 0.01)

    def test_entry(self) -> None:
        data, _ = self.ask("entry")
        path, radius = data["trajectory"], 6.371e6
        times = [point["time_s"] for point in path]
        speed = [point["velocity_m_s"] * cos(radians(point["flight_path_angle_deg"])) * radius / (radius + point["altitude_m"]) for point in path]
        self.same("distance over the ground", path[-1]["downrange_m"], integral(times, speed), 2e-3)


class Chemistry(ReportedNumbers):
    def test_combustion(self) -> None:
        data, _ = self.ask("combustion")
        products = data["products"]
        self.assertLess(products["residuals"]["mole_fraction_sum"], 1e-12)
        self.same("sum of the moles", products["total_moles"], math.fsum(item["moles"] for item in products["species"]))
        self.assertAlmostEqual(data["residuals"]["energy_balance_j"], products["enthalpy_j"] - data["inlet_enthalpy_j"] - data["heat_transfer_j"], places=9)
        self.assertLess(abs(data["residuals"]["energy_balance_j"]), 1e-6 * abs(data["inlet_enthalpy_j"]))
        self.same("inlet moles", data["inlet_moles"], math.fsum(amount for stream in data["inlets"] for _, amount in stream["species_moles"]))
        self.assertLess(abs(products["convergence"]["log_balance_residual"]) if "log_balance_residual" in products["convergence"] else 0.0, 1e-6)

    def test_losses(self) -> None:
        data, _ = self.ask("combustion-losses")
        limits, chain, combustor = data["limits"], data["chain"], data["finite_area_combustor"]
        self.same("frozen over equilibrium", limits["frozen_to_equilibrium_ratio"], limits["frozen_specific_impulse_s"] / limits["equilibrium_specific_impulse_s"])
        self.same("start of the chain", chain["ode_specific_impulse_s"], limits["equilibrium_specific_impulse_s"])
        self.same("combustor without an end", combustor["infinite_area_vacuum_specific_impulse_s"], limits["equilibrium_specific_impulse_s"])
        self.same("kinetics", chain["odk_specific_impulse_s"], data["kinetics"]["vacuum_specific_impulse_s"])
        self.same("divergence", chain["two_dimensional_specific_impulse_s"], chain["odk_specific_impulse_s"] * chain["divergence_efficiency"])
        self.same("boundary layer", chain["boundary_layer_specific_impulse_s"], chain["two_dimensional_specific_impulse_s"] - chain["boundary_layer_loss_s"])
        for station in data["kinetics"]["stations"]:
            self.assertTrue(0.0 < station["x_H"] + station["x_O"] + station["x_OH"] + station["x_H2O"] < 1.0)
        first, last = data["kinetics"]["stations"][0], data["kinetics"]["stations"][-1]
        for radical in ("x_H", "x_O", "x_OH"):
            self.assertLess(last[radical], first[radical])
        self.assertGreater(last["x_H2O"], first["x_H2O"])

    def test_products(self) -> None:
        data, _ = self.ask("combustion-products")
        mix, parts = data["stoichiometry"], data["dissociation"]
        self.same("share of the fuel", mix["fuel_mass_fraction"], 1.0 / (1.0 + data["oxidizer_fuel_ratio"]))
        self.same("available energy", parts["available_energy_j_kg"], parts["dissociation_energy_j_kg"] / parts["dissociation_fraction"])
        self.same("recovered in the nozzle", parts["exit_recovered_fraction"], parts["exit_recombination_j_kg"] / parts["dissociation_energy_j_kg"])
        for station in data["stations"]:
            shares = [item["mole_fraction"] for item in station["leading_species"]]
            self.assertEqual(shares, sorted(shares, reverse=True))
            self.assertTrue(0.97 < math.fsum(shares) <= 1.0 + 1e-9)

    def test_low_frequencies(self) -> None:
        data, inputs = self.ask("combustion-stability")
        chamber, chug, ratio = data["chamber"], data["chugging"], inputs["oxidizer_fuel_ratio"]
        self.same("residence time", chamber["residence_time_s"], chamber["density_kg_m3"] * pi * inputs["chamber_radius_m"] ** 2
                  * inputs["chamber_length_m"] / chamber["mass_flow_kg_s"])
        change = (1.0 + ratio) / chamber["characteristic_velocity_m_s"] * chamber["cstar_mixture_ratio_derivative_m_s"]
        self.same("gain of the oxidizer", chug["oxidizer_gain"], (1.0 + change) * ratio / (1.0 + ratio) / (2.0 * inputs["oxidizer_drop_fraction"]))
        self.same("gain of the fuel", chug["fuel_gain"], (1.0 - ratio * change) / (1.0 + ratio) / (2.0 * inputs["fuel_drop_fraction"]))
        self.same("gain", chug["gain"], chug["oxidizer_gain"] + chug["fuel_gain"])

    def test_modes_of_the_chamber(self) -> None:
        for mode in self.ask("acoustics/chamber-modes")[0]["modes"]:
            self.same(mode["name"], mode["logarithmic_decrement"], -mode["growth_rate_s"] / mode["frequency_hz"])

    def test_mixture_ratios(self) -> None:
        data, _ = self.ask("of-sweep")
        ratios = [point["oxidizer_fuel_ratio"] for point in data["points"]]
        self.assertEqual((ratios[0], ratios[-1]), (data["pair"]["minimum_oxidizer_fuel_ratio"], data["pair"]["maximum_oxidizer_fuel_ratio"]))
        for point in data["points"]:
            for state in ("frozen", "equilibrium"):
                self.same(f"{state} thrust coefficient", point[f"{state}_thrust_coefficient"] * point["characteristic_velocity_m_s"],
                          G0 * point[f"{state}_vacuum_specific_impulse_s"])
            self.assertLess(point["maximum_element_relative_residual"], 1e-8)


class Nozzles(ReportedNumbers):
    def test_thrust(self) -> None:
        data, inputs = self.ask("nozzle")
        self.same("thrust coefficient", data["thrust_coefficient"], data["thrust_n"] / (inputs["chamber_pressure_pa"] * inputs["throat_area_m2"]))

    def test_off_design(self) -> None:
        for back_pressure, choked in ((101325.0, True), (6.9985e6, False)):
            data, inputs = self.ask("nozzle-off-design", ambient_pressure_pa=back_pressure)
            ratio = data["separation"]["exit_to_ambient_pressure_ratio"]
            self.same("exit over ambient pressure", ratio, data["exit_pressure_pa"] / back_pressure)
            self.same("mass flow at the exit", data["exit_mass_flow_kg_s"], data["mass_flow_kg_s"], 1e-8)
            self.same("choking", data["throat_mach"], 1.0) if choked else self.assertLess(data["throat_mach"], 1.0)
            for row in data["altitude_sweep"]["points"] if choked else ():
                self.same("chamber over ambient pressure", row["chamber_to_ambient_pressure_ratio"], inputs["chamber_pressure_pa"] / row["ambient_pressure_pa"])

    def test_contour(self) -> None:
        data, _ = self.ask("nozzle-contour")
        flow = next(holders(data, "exit_mach_wall"))
        self.same("Mach number at the wall", flow["exit_mach_wall"], flow["exit_profile"][-1]["mach"])
        shares = [point["total_pressure_ratio"] for point in flow["exit_profile"]]
        self.assertTrue(min(shares) <= flow["mean_total_pressure_ratio"] <= max(shares))
        self.same("least total pressure", flow["minimum_total_pressure_ratio"], min(shares))
        self.assertTrue(0.0 < flow["mean_exit_angle_deg"] < max(abs(point["flow_angle_deg"]) for point in flow["exit_profile"]))

    def test_oblique_shock(self) -> None:
        data, _ = self.ask("oblique-shock")
        self.same("normal part behind the shock", data["downstream_normal_mach"],
                  data["downstream_mach"] * sin(radians(data["wave_angle_deg"] - data["turning_angle_deg"])))


class Gases(ReportedNumbers):
    def ideal(self, state: dict[str, Any]) -> None:
        t, p, density, r = (state[name] for name in ("temperature_k", "pressure_pa", "density_kg_m3", "gas_constant_j_kg_k"))
        cp, cv = state["cp_j_kg_k"], state["cv_j_kg_k"]
        for name, expected in (("specific_volume_m3_kg", r * t / p), ("dp_drho_at_t_pa_m3_kg", r * t), ("dp_dt_at_rho_pa_k", density * r),
                               ("ds_dp_at_t_j_kg_k_pa", -r / p), ("ds_dt_at_rho_j_kg_k2", cv / t), ("isothermal_compressibility_1_pa", 1.0 / p),
                               ("isentropic_compressibility_1_pa", cv / (cp * p)), ("thermal_expansion_1_k", 1.0 / t), ("gamma", cp / cv),
                               ("gas_constant_j_kg_k", 8.314510 / state["molecular_mass_kg_mol"]), ("speed_of_sound_m_s", sqrt(cp / cv * r * t)),
                               ("internal_energy_j_kg", state["enthalpy_j_kg"] - r * t),
                               ("gibbs_energy_j_kg", state["enthalpy_j_kg"] - t * state["entropy_j_kg_k"]),
                               ("helmholtz_energy_j_kg", state["enthalpy_j_kg"] - r * t - t * state["entropy_j_kg_k"])):
            self.same(name, state[name], expected, 1e-8)

    def test_frozen_gas(self) -> None:
        self.ideal(self.ask("frozen-gas-state")[0])
        data, _ = self.ask("frozen-gas-process")
        for name in ("inlet", "isentropic_outlet", "outlet"):
            self.ideal(data[name])

    def test_polytropic_change(self) -> None:
        data, inputs = self.ask("polytropic")
        for end in ("inlet", "outlet"):
            volumes = {place: data[f"{place}_pressure_pa"] * data[f"{place}_specific_volume_m3_kg"] ** inputs["exponent"] for place in ("inlet", end)}
            self.same("p v^n", volumes[end], volumes["inlet"])
            self.same("ideal gas", data[f"{end}_pressure_pa"] * data[f"{end}_specific_volume_m3_kg"] / data[f"{end}_temperature_k"],
                      data["path"][0]["pressure_pa"] * data["path"][0]["specific_volume_m3_kg"] / data["path"][0]["temperature_k"])

    def test_stagnation(self) -> None:
        data, _ = self.ask("stagnation", mach=1.7)
        for state in ("static", "stagnation"):
            self.same(f"{state} density", data[f"{state}_density_kg_m3"] * data[f"{state}_temperature_k"] / data[f"{state}_pressure_pa"],
                      data["static_density_kg_m3"] * data["static_temperature_k"] / data["static_pressure_pa"])
        molar_mass = 0.3 * 0.0440095 + 0.7 * 0.0280134
        self.same("ideal gas", data["static_density_kg_m3"], data["static_pressure_pa"] * molar_mass / (GAS_CONSTANT * data["static_temperature_k"]), 1e-5)

    def test_real_fluid(self) -> None:
        data, _ = self.ask("real-fluid")
        self.same("cubic equation", data["cubic_relative_density_difference"], data["cubic_state"]["density_kg_m3"] / data["state"]["density_kg_m3"] - 1.0)
        nearest = data["saturation"][-1]
        self.assertTrue(0.9 * data["critical_pressure_pa"] < nearest["pressure_pa"] < data["critical_pressure_pa"])

    def test_water(self) -> None:
        for route in ("water-equilibrium", "water-pressure-enthalpy", "water-pressure-entropy", "water-volume-energy"):
            data, _ = self.ask(route)
            pairs = [(whole["temperature_k"], state) for whole in holders(data, "temperature_k") for state in holders(whole, "specific_gibbs_energy_j_kg")]
            self.assertTrue(pairs, route)
            for temperature, state in pairs:
                with self.subTest(route):
                    self.assertAlmostEqual(state["specific_gibbs_energy_j_kg"], state["specific_enthalpy_j_kg"] - temperature * state["specific_entropy_j_kg_k"],
                                           delta=1e-9 * abs(state["specific_enthalpy_j_kg"]))


class Cavity(ReportedNumbers):
    def test_centre_lines(self) -> None:
        """What crosses a line through the cavity comes back across it."""
        lines = self.ask("verification/cavity")[0]["centerlines"]
        places, across, up = lines["coordinate_over_side"], lines["u_over_lid_speed_at_mid_x"], lines["v_over_lid_speed_at_mid_y"]
        self.assertEqual((across[0], across[-1], up[0], up[-1]), (0.0, 1.0, 0.0, 0.0))
        for name, speed in (("across", across), ("up", up)):
            with self.subTest(name):
                self.assertLess(abs(integral(places, speed)), 0.02 * integral(places, [abs(value) for value in speed]))


class Injection(ReportedNumbers):
    def test_flashing(self) -> None:
        data, inputs = self.ask("injection/flashing")
        flow = data["flow"]
        area = inputs["discharge_coefficient"] * inputs["hole_count"] * 0.25 * pi * inputs["hole_diameter_m"] ** 2
        self.same("without vapour", flow["incompressible_flux_kg_m2_s"],
                  sqrt(2.0 * data["inlet"]["density_kg_m3"] * (inputs["upstream_pressure_pa"] - inputs["chamber_pressure_pa"])))
        for name in ("incompressible", "equilibrium", "nonequilibrium"):
            self.same(f"{name} flow", flow[f"{name}_flow_kg_s"], area * flow[f"{name}_flux_kg_m2_s"])
        self.same("choked: state at the exit", flow["exit_quality"], data["critical"]["vapor_quality"])

    def test_impinging(self) -> None:
        data, inputs = self.ask("injection/impinging")
        area, other = (0.25 * pi * inputs[name] ** 2 for name in ("jet_diameter_m", "second_jet_diameter_m"))
        second = inputs["second_jet_mass_flow_kg_s"] ** 2 / (inputs["second_jet_density_kg_m3"] * other)
        self.same("momentum", data["unlike"]["momentum_ratio"], inputs["liquid_density_kg_m3"] * area * inputs["jet_velocity_m_s"] ** 2 / second)
        shares = [point["volume_fraction"] for point in data["distribution"]]
        sizes = [point["diameter_m"] for point in data["distribution"]]
        self.assertEqual((shares, sizes), (sorted(shares), sorted(sizes)))
        # Sauter mean diameter: volume over surface of all drops
        surface = math.fsum((b - a) * 2.0 / (x + y) for (a, b), (x, y) in zip(pairwise(shares), pairwise(sizes), strict=True)) / (shares[-1] - shares[0])
        self.same("mean diameter", data["sauter_mean_diameter_m"], 1.0 / surface, 0.03)

    def test_plain_orifice(self) -> None:
        data, _ = self.ask("injection/plain-orifice")
        self.assertEqual(data["flow"]["regime"], "flipped")
        self.same("contraction", data["contraction_coefficient"], (data["flow"]["jet_diameter_m"] / 1e-3) ** 2)
        self.same("contraction of a sharp edge", data["contraction_coefficient"], pi / (pi + 2.0), 1e-3)

    def test_swirl(self) -> None:
        data, _ = self.ask("injection/swirl")
        element = data["injector"]
        self.same("geometric constant", data["geometric_constant"],
                  element["inlet_arm_m"] * element["nozzle_radius_m"] / (element["inlet_count"] * element["inlet_radius_m"] ** 2))

    def test_vaporization(self) -> None:
        data, _ = self.ask("propellant-vaporization")
        for name, boiling in (("oxidizer", 90.188), ("fuel", 111.667)):  # K at one atmosphere
            self.same(f"{name} from its tank", data["properties"][name]["injection_temperature_k"], boiling, 1e-4)


class Heat(ReportedNumbers):
    def test_cooling_march(self) -> None:
        data, inputs = self.ask("regen-chamber")
        for station in (data["stations"][0], data["stations"][20], data["stations"][-1]):
            width, height, count = station["channel_width_m"], station["channel_height_m"], inputs["channel_count"]
            pitch = 2.0 * pi * (station["radius_m"] + station["hot_wall_thickness_m"]) / count
            conductivity = station["heat_flux_w_m2"] * station["hot_wall_thickness_m"] / (station["hot_wall_temperature_k"] - station["cold_wall_temperature_k"])
            film = station["coolant_side_coefficient_w_m2_k"]
            grow = sqrt(2.0 * film / (conductivity * (pitch - width))) * height
            self.same("fin", station["land_fin_efficiency"], tanh(grow) / grow, 0.03)
            taken = film * (width + 2.0 * station["land_fin_efficiency"] * height) * (station["cold_wall_temperature_k"] - station["coolant_temperature_k"])
            self.same("heat into the coolant", taken, station["heat_flux_w_m2"] * 2.0 * pi * station["radius_m"] / count, 0.03)

    def test_transpiration(self) -> None:
        data, inputs = self.ask("transpiration-cooling")
        wall = data["required"]
        self.same("film behind the coolant", wall["blown_heat_transfer_coefficient_w_m2_k"],
                  inputs["unblown_heat_transfer_coefficient_w_m2_k"] * wall["blowing_correction"])
        self.same("correction of the film", wall["blowing_correction"], wall["rate_factor"] / math.expm1(wall["rate_factor"]))
        self.same("heat flux", wall["convective_heat_flux_w_m2"],
                  wall["blown_heat_transfer_coefficient_w_m2_k"] * (inputs["recovery_temperature_k"] - wall["wall_temperature_k"]))

    def test_wall(self) -> None:
        data, inputs = self.ask("heat-conduction")
        self.same("hot side", data["history"][-1]["hot_surface_k"], data["final_hot_surface_k"])
        self.same("cold side", data["history"][-1]["cold_surface_k"], data["final_cold_surface_k"])
        points = data["profiles"][-1]["points"]
        cell = inputs["hot_wall_thickness_m"] / len(points)
        self.same("first cell", points[0]["x_mm"], 500.0 * cell)
        stored = inputs["hot_wall_heat_capacity_j_m3_k"] * cell * math.fsum(point["temperature_k"] - inputs["initial_temperature_k"] for point in points)
        self.same("stored heat", data["stored_energy_change_j_m2"], stored, 1e-3)

    def test_layer_with_variable_properties(self) -> None:
        data, _ = self.ask("variable-wall-layer")
        wall, edge = data["profile"][0], data["profile"][-1]
        gas = edge["properties"]
        self.same("Prandtl number", data["prandtl_edge"], gas["cp_j_kg_k"] * gas["viscosity_pa_s"] / gas["conductivity_w_m_k"])
        self.same("Mach number", data["mach_max"], max(point["velocity_m_s"] / point["properties"]["sound_speed_m_s"] for point in data["profile"]), 1e-3)
        place = data["reynolds_x"] * gas["viscosity_pa_s"] / (gas["density_kg_m3"] * edge["velocity_m_s"])
        lighter = abs(1.0 - wall["properties"]["density_kg_m3"] / gas["density_kg_m3"])
        self.same("buoyancy", data["richardson_scale"], G0 * lighter * place / edge["velocity_m_s"] ** 2, 1e-6)
        self.assertLess(data["max_rms_residual"], 1e-5)
        places = [point["distance_from_wall_m"] for point in data["profile"]]
        self.assertEqual(places, sorted(places))

    def test_tube_with_variable_properties(self) -> None:
        data, _ = self.ask("variable-wall-tube")
        for station in data["stations"]:
            self.same("gradient at the wall", station["wall_normal_temperature_gradient_k_m"],
                      -station["heat_flux_into_fluid_w_m2"] / station["wall_properties"]["conductivity_w_m_k"])


class Rig(ReportedNumbers):
    """The heated water pipe of the examples."""

    def test_sections(self) -> None:
        data, inputs = self.ask("kit-water-rig", heater_layout="top", ambient_heat_transfer_coefficient_w_m2_k=50.0, ambient_temperature_k=280.0)
        bore = data["geometry"]["inner_diameter_m"]
        for plane in data["planes"]:
            fluid = plane["fluid"]
            bulk = fluid["bulk"]
            lighter = 1.0 - fluid["wall_properties"]["density_kg_m3"] / bulk["properties"]["density_kg_m3"]
            self.same("buoyancy", plane["nominal_buoyancy_to_inertia_ratio"], G0 * lighter * bore / bulk["velocity_m_s"] ** 2, 1e-3)
            self.assertLessEqual(plane["min_inner_temperature_k"], min(point["temperature_k"] for point in plane["inner_surface"]) + 1e-9)
        heated = data["heated_section"]
        gain = inputs["mass_flow_kg_s"] * (heated["outlet"]["properties"]["enthalpy_j_kg"] - heated["inlet"]["properties"]["enthalpy_j_kg"])
        self.assertGreater(heated["annular_ambient_heat_loss_w"], 1.0)
        self.same("heat into the water", heated["heat_input_w"], gain, 1e-6)
        given = sum(data["heater_fluxes_w_m2"]) / 6.0 * pi * bore * data["geometry"]["effective_heated_length_m"]
        self.same("heat of the heaters", given, data["heater_input_w"], 1e-6)
        self.same("heat into water and room", data["heater_input_w"], heated["heat_input_w"] + heated["annular_ambient_heat_loss_w"], 1e-6)

    def test_time_in_the_pipe(self) -> None:
        data, inputs = self.ask("kit-water-transient")
        geometry = data["geometry"]
        volume = 0.25 * pi * geometry["inner_diameter_m"] ** 2 * geometry["nickel_length_m"]
        self.same("residence time", data["initial_fluid_residence_time_s"], volume * 998.5 / inputs["mass_flow_kg_s"], 2e-3)


class Design(ReportedNumbers):
    def test_feed(self) -> None:
        data, inputs = self.ask("design/feed-network")
        feed, closure = data["feed"], data["closure"]
        valve = inputs["components"][0]
        speed = inputs["mass_flow_kg_s"] / (inputs["density_kg_m3"] * 0.25 * pi * valve["diameter_m"] ** 2)
        drop = 0.5 * valve["loss_coefficient"] * inputs["density_kg_m3"] * speed**2
        for name, value in (("one part", feed["components"][0]["pressure_drop_pa"]), ("sum", closure["feed_resolved_sum_pa"]),
                            ("total", closure["feed_total_drop_pa"]), ("tank", closure["tank_outlet_required_pa"] - closure["injector_inlet_required_pa"])):
            self.same(name, value, drop)
        self.assertLess(abs(feed["components"][0]["continuity_closure"]), 1e-14)

    def test_injector(self) -> None:
        holes = self.ask("design/injector-orifice")[0]["holes"]
        self.assertLess(abs(holes["hole_area_closure"]), 1e-14)
        self.same("holes", holes["hole_count"] * holes["hole_area_m2"], holes["flow_area_m2"])

    def test_propellant(self) -> None:
        budget = self.ask("design/propellant-budget")[0]["budget"]
        self.same("known need", budget["minimum_known_available_kg"], budget["usable_kg"] + budget["reserve_kg"])
        self.same("known load", budget["minimum_known_loaded_kg"], budget["minimum_known_available_kg"] / budget["expulsion_efficiency"] + budget["boiloff_kg"])

    def test_tank(self) -> None:
        data, inputs = self.ask("design/tank-geometry", dome_height_ratio=0.7, ullage_fraction=0.05)
        tank, volumes = data["geometry"], data["volumes"]
        self.same("height of a dome", tank["dome_height_m"], inputs["dome_height_ratio"] * tank["radius_m"])
        self.same("volume of a dome", tank["dome_volume_m3"], 2.0 / 3.0 * pi * tank["radius_m"] ** 2 * tank["dome_height_m"])
        self.same("volume", tank["geometric_volume_m3"], 2.0 * tank["dome_volume_m3"] + pi * tank["radius_m"] ** 2 * tank["barrel_length_m"])
        self.assertLess(abs(volumes["ullage_closure"]), 1e-12)
        self.same("ullage", volumes["ullage_volume_m3"], 0.05 * volumes["tank_volume_m3"])

    def test_comparison(self) -> None:
        for row in self.ask("case-comparison")[0]["differences"]:
            self.same(row["metric"], row["absolute_difference"], row["candidate_value"] - row["baseline_value"])
            self.same(f"{row['metric']}, relative", row["relative_difference"], row["absolute_difference"] / row["baseline_value"])

    def test_staging(self) -> None:
        data, inputs = self.ask("staging")
        self.same("step", data["discretization_step_m_s"], inputs["target_delta_v_m_s"] / inputs["resolution"])
        self.assertEqual([stage["stage_index"] for stage in data["stages"]], [0, 1])


class Burns(ReportedNumbers):
    def test_constant_burn(self) -> None:
        data, inputs = self.ask("burn/simulate")
        summary = data["summary"]
        self.same("average thrust", summary["average_delivered_thrust_n"], summary["delivered_total_impulse_n_s"] / summary["duration_s"])
        self.assertEqual(summary["requested_target_value"], inputs["definition"]["target"]["value"])

    def test_blowdown(self) -> None:
        data, inputs = self.ask("transient/blowdown")
        self.same("thrust at the start", data["summary"]["initial_delivered_thrust_n"], inputs["delivered_thrust_n"])
        steps = data["summary"]["consumed_propellant_kg"] / data["evidence"]["mass_step_kg"]
        self.assertTrue(data["summary"]["segment_count"] - 1 <= steps <= data["summary"]["segment_count"] + 1)
        self.same("refinements", data["evidence"]["mass_step_kg"] * 2 ** data["evidence"]["refinement_count"], data["inputs"]["maximum_mass_step_kg"])

    def test_calibration(self) -> None:
        data, _ = self.ask("transient/calibration")
        summary, evidence = data["summary"], data["evidence"]
        self.assertEqual(summary["within_degrees_of_freedom"], summary["observation_count"] - summary["engine_count"])
        self.assertEqual(evidence["target_degrees_of_freedom"], summary["engine_count"] - 1)
        self.same("equation", evidence["equation_value"], evidence["target_degrees_of_freedom"], 1e-8)
        for engine in data["engines"]:
            runs = [item for item in data["inputs"]["measurements"] if item["engine_id"] == engine["engine_id"]]
            values = [item["value"] for item in runs]
            self.assertEqual((engine["minimum_scale"], engine["maximum_scale"]), (min(values), max(values)))
            self.same("scatter of an engine", engine["sample_variance"], statistics.variance(values), 1e-8)
            self.same("measurement of a mean", engine["measurement_variance_of_mean"], sum(item["standard_uncertainty"] ** 2 for item in runs) / len(runs) ** 2, 1e-8)

    def test_electric(self) -> None:
        data, _ = self.ask("transient/electric")
        summary, level = data["summary"], data["levels"][data["summary"]["level_index"]]
        self.same("propellant", summary["propellant_mass_rate_kg_s"], level["mass_flow_kg_s"])
        self.same("specific impulse", summary["specific_impulse_s"], level["thrust_n"] / (level["mass_flow_kg_s"] * G0))
        columns = data["series"]["power_sweep"]["columns"]
        for rising, falling in zip(columns["level_index_increasing"], columns["level_index_decreasing"], strict=True):
            self.assertLessEqual(rising, falling)  # a level is held a little longer than it takes to reach it

    def test_feed_line(self) -> None:
        data, _ = self.ask("transient/feed-line", tank_heat_transfer_w_k=3.0, tank_wall_temperature_k=320.0, bottle_heat_transfer_w_k=2.0,
                           bottle_wall_temperature_k=310.0, line_mass_flow_kg_s=0.25)
        feed, line, state = data["summary"]["feed"], data["summary"]["line"], data["inputs"]
        self.same("heat into the tank", feed["tank_heat_flow_w"], 3.0 * (320.0 - state["tank_gas_temperature_k"]))
        self.same("heat into the bottle", feed["bottle_heat_flow_w"], 2.0 * (310.0 - state["bottle_gas_temperature_k"]))
        self.same("friction", line["friction_pressure_drop_pa"], state["line_resistance_pa_s2_kg2"] * 0.25**2)
        sweep = data["series"]["line_flow_sweep"]
        columns = sweep["columns"]
        for flow, rise, change in zip(columns[sweep["x"]], columns["manifold_pressure_rate_pa_s"], columns["line_flow_rate_kg_s2"], strict=True):
            self.same("pressure behind the line", 1.0 + 1e-8 * rise, 1.0 + 1e-8 * (flow - line["engine_mass_flow_kg_s"]) / state["line_compliance_kg_pa"])
            self.same("flow in the line", 1.0 + change, 1.0 + (line["upstream_pressure_pa"] - state["manifold_pressure_pa"]
                                                                - state["line_resistance_pa_s2_kg2"] * flow * abs(flow)) / state["line_inertance_pa_s2_kg"])

    def test_regulated_feed(self) -> None:
        data, _ = self.ask("transient/regulated-feed", tank_heat_transfer_w_k=3.0, tank_wall_temperature_k=320.0, bottle_heat_transfer_w_k=2.0,
                           bottle_wall_temperature_k=310.0)
        feed, state = data["summary"]["feed"], data["inputs"]
        self.same("heat into the tank", feed["tank_heat_flow_w"], 3.0 * (320.0 - state["tank_gas_temperature_k"]))
        self.same("heat into the bottle", feed["bottle_heat_flow_w"], 2.0 * (310.0 - state["bottle_gas_temperature_k"]))
        self.assertLess(data["evidence"]["injector_pressure_change_pa"], 1e-6 * feed["injector_pressure_pa"])
        columns = data["series"]["demand_sweep"]["columns"]
        self.assertEqual(max(columns["propellant_mass_flow_kg_s"]), state["demand_sweep_maximum_flow_kg_s"])
        for rate in columns["tank_pressurant_mass_rate_kg_s"]:  # the regulator is choked and does not see the demand
            self.same("pressurant", rate, feed["regulator_mass_flow_kg_s"])

    def test_pulses(self) -> None:
        data, _ = self.ask("transient/pulse-mode")
        summary, plan = data["summary"], data["summary"]["plan"]
        self.same("smallest pulse", summary["specific_impulse_at_minimum_bit_s"], data["inputs"]["impulse_bits_n_s"][0] / (data["inputs"]["propellant_per_pulse_kg"][0] * G0))
        for item in (plan, *data["quantization"]):
            with self.subTest(requested=item["requested_m_s"]):
                self.assertAlmostEqual(item["residual_m_s"], item["requested_m_s"] - item["delivered_m_s"], places=15)
                if item["propellant_kg"]:
                    self.same("specific impulse", item["effective_specific_impulse_s"], item["delivered_impulse_n_s"] / (item["propellant_kg"] * G0))
                    self.same("change of velocity", item["delivered_m_s"], item["effective_specific_impulse_s"] * G0
                              * math.log(data["inputs"]["initial_mass_kg"] / item["final_mass_kg"]), 1e-8)
        self.same("mass at the end", summary["pulse_train"]["free_space_final_mass_kg"], data["inputs"]["initial_mass_kg"] - plan["propellant_kg"])

    def test_random_inputs(self) -> None:
        data, _ = self.ask("transient/uncertainty")
        columns = data["series"]["realizations"]["columns"]
        for parameter in data["inputs"]["parameters"]:
            values = columns[f"input_{parameter['name']}"]
            self.assertEqual(len(values), data["summary"]["sample_count"])
            self.assertTrue(all(parameter["lower"] < value < parameter["upper"] for value in values))
            self.assertLess(abs(statistics.fmean(values) - parameter["nominal"]), 0.2 * (parameter["upper"] - parameter["lower"]))

    def test_export(self) -> None:
        data, inputs = self.ask("burn/export/sidera")
        source, burn = data["manifest"], inputs["burn_result"]
        self.assertEqual((source["source_delivered_impulse_n_s"], source["source_axial_impulse_n_s"]),
                         (burn["summary"]["delivered_total_impulse_n_s"], burn["summary"]["axial_total_impulse_n_s"]))
        self.assertEqual((source["source_total_tank_flow_kg_s"], source["source_commanded_throttle"], source["source_realized_throttle"], source["target_throttle"]),
                         (burn["operating_point"]["total_tank_flow_kg_s"], burn["operating_point"]["commanded_throttle"],
                          burn["operating_point"]["realized_throttle"], 1.0))

    def test_timeline(self) -> None:
        data, _ = self.ask("transient/timeline")
        summary, burns, given = data["summary"], data["burns"], data["inputs"]
        self.assertEqual((summary["burn_count"], summary["jettison_count"]), (len(given["burns"]), len(given["jettisons"])))
        self.same("impulse", summary["total_delivered_impulse_n_s"], sum(burn["delivered_impulse_n_s"] for burn in burns))
        self.same("propellant", summary["total_consumed_propellant_kg"], sum(burn["consumed_propellant_kg"] for burn in burns))
        self.same("dropped mass", summary["total_jettisoned_mass_kg"], sum(item["mass_kg"] for item in given["jettisons"]))
        self.same("mass at the end", summary["final_vehicle_mass_kg"], given["initial_vehicle_mass_kg"] - summary["total_consumed_propellant_kg"]
                  - summary["total_jettisoned_mass_kg"])
        self.assertEqual(sorted({event["jettison_mass_kg"] for event in data["events"]}), [0.0, 150.0])
        columns = data["series"]["history"]["columns"]
        for time, active in zip(columns["time_s"], columns["active_burn_count"], strict=True):
            inside = sum(burn["ignition_time_s"] < time < burn["cutoff_time_s"] for burn in burns)
            edge = any(abs(time - burn[name]) < 1e-9 for burn in burns for name in ("ignition_time_s", "cutoff_time_s"))
            self.assertTrue(edge or active == inside, time)


if __name__ == "__main__":
    unittest.main()
