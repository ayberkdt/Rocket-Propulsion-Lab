"""Routes of the engine balance, of propellants that boil or are blends, of walls, flames, gas domes, triggered oscillations and model errors."""

from __future__ import annotations

import cmath
import math
import random
import re
import unittest
from functools import cache
from pathlib import Path

from rocket_propulsion.acoustics.chamber_modes import chamber_modes
from rocket_propulsion.acoustics.spray_response import SprayResponse
from rocket_propulsion.api import acoustics_routes
from rocket_propulsion.api.routes import dispatch_calculation
from rocket_propulsion.compressible import calculate_isentropic
from rocket_propulsion.core.equality import differences
from rocket_propulsion.core.errors import (
    ConvergenceError,
    DomainError,
    InputError,
    RocketPropulsionError,
)
from rocket_propulsion.heat_transfer.wall_life import (
    CHAMBER_METALS,
    CreepLaw,
    WallStrip,
    chamber_metal,
    wall_life,
)
from rocket_propulsion.injection.gas_dome import GasDome
from rocket_propulsion.thermodynamics.critical_flow import critical_flow
from rocket_propulsion.thermodynamics.real_fluids import reference_fluid

PAGE = (Path(__file__).resolve().parents[1] / "src" / "rocket_propulsion" / "web" / "index.html").read_text("utf-8")
#: Routes of this file and the forms that call them.
FORMS = {"expander-engine": "expander-engine-form", "propellant-critical-flow": "propellant-critical-flow-form", "fluid-mixture": "fluid-mixture-form",
         "wall-life": "wall-life-form", "fluctuating-flame": "fluctuating-flame-form", "injection/gas-dome": "gas-dome-form",
         "acoustics/oscillation-branch": "oscillation-branch-form", "model-error": "model-error-form"}


@cache
def answer(route: str, **fields):
    return dispatch_calculation(f"/api/v1/{route}", fields)


def form_values(name: str) -> dict[str, object]:
    """What a form sends when nobody has touched it."""
    body = PAGE[PAGE.index(f'id="{name}"'):]
    body = body[:body.index("</form>")]
    values: dict[str, object] = {m[1]: m[2] for m in re.finditer(r'<input name="([^"]+)"[^>]*? value="([^"]*)"', body)}
    values |= {m[1]: (re.search(r'value="([^"]*)" selected', m[2]) or re.search(r'value="([^"]*)"', m[2]))[1] for m in re.finditer(r'<select name="([^"]+)"[^>]*>(.*?)</select>', body, re.DOTALL)}
    for m in re.finditer(r'<textarea name="([^"]+)"[^>]*>(.*?)</textarea>', body, re.DOTALL):
        if m[2].strip():
            values[m[1]] = [[float(value) for value in re.split(r"[\s,;]+", line.strip())] for line in m[2].strip().splitlines()]
    if "growth_rates_s" in values:
        values["growth_rates_s"] = [float(value) for value in str(values["growth_rates_s"]).split(",")]
    return values


class Forms(unittest.TestCase):
    def test_a_form_starts_with_the_example_of_its_route(self) -> None:
        """A default stands in the route and in the page. Both say the same."""
        for route, form, chosen in [*((route, form, {}) for route, form in FORMS.items()), ("injection/gas-dome", "gas-dome-form", {"fluid": "stated"})]:
            with self.subTest(route, **chosen):
                sent = {**form_values(form), **chosen}
                self.assertGreater(len(sent), 3)
                self.assertEqual(differences(dispatch_calculation(f"/api/v1/{route}", sent), answer(route, **chosen), "tolerance", tolerance=1e-12), ())


class Errors(unittest.TestCase):
    def test_a_refusal_names_a_field_of_the_request(self) -> None:
        cases = {
            "propellant-critical-flow": [("fluid", "water"), ("throat_diameter_m", 0.0), ("temperature_k", 5.0), ("pressure_pa", -1.0)],
            "fluid-mixture": [("methane", 0.5), ("ethane", -0.1), ("temperature_k", 20.0), ("pressure_pa", 0.0)],
            "fluctuating-flame": [("oxidizer", "fluorine"), ("fuel_temperature_k", 100.0), ("dissipation_1_s", -1.0), ("standard_deviation", -0.1), ("find_extinction", "perhaps"), ("mixture_ratio", 0.0)],
            "wall-life": [("wall_metal", "tin"), ("hot_side_temperature_k", 300.0), ("temperature_drop_k", 900.0), ("channel_width_m", 0.0), ("pressure_difference_pa", 0.0),
                          ("hot_time_s", -1.0), ("creep_rate_at_100_mpa_1_h", -1.0)],
            "expander-engine": [("chamber_pressure_pa", -1.0), ("fuel_stages", 0), ("turbine_stages", 2.5), ("oxidizer_tank_temperature_k", 20.0)],
            "model-error": [("varying", "perhaps"), ("coverage", 1.0), ("computed_value", 0.0)],
            "acoustics/oscillation-branch": [("gamma", 1.0), ("fundamental_frequency_hz", 0.0)],
            "injection/gas-dome": [("fluid", "gold"), ("mass_flow_kg_s", 100.0), ("dome_volume_m3", 0.0), ("fluid_temperature_k", 20.0)],
        }
        for route, fields in cases.items():
            for field, value in fields:
                with self.subTest(route, field=field), self.assertRaises((DomainError, InputError)) as caught:
                    answer(route, **{field: value})
                self.assertEqual(caught.exception.field, field)

    def test_a_table_is_refused_as_a_whole(self) -> None:
        for route, field, rows in (("model-error", "comparison_table", [[1, 10.0, 10.8, 0.1]]), ("model-error", "comparison_table", [[1, 10.0, 11.0, 0.0], [1, 10.0, 9.0, 0.0], [2, 10.0, 10.0, 0.0]]),
                                   ("model-error", "comparison_table", [[k % 5, 10.0, 10.8, 0.1 * k] for k in range(401)]),
                                   ("model-error", "comparison_table", [[1, 10.0, 10.8], [2, 10.0, 10.8]]), ("model-error", "comparison_table", [[1, -10.0, 10.8, 0.1]] * 5),
                                   ("acoustics/oscillation-branch", "gain_table", [[0.1, 0.0], [0.2, 5.0], [0.3, 1.0]]), ("acoustics/oscillation-branch", "gain_table", [[0.0, 0.0], [0.2, 5.0], [2.0, 1.0]]),
                                   ("acoustics/oscillation-branch", "growth_rates_s", [-100.0, 50.0]), ("expander-engine", "turbine_efficiency", [[0.2, 0.5]]), ("expander-engine", "fuel_pump_head", [[0.06, 0.5], [0.02, 0.6]])):
            with self.subTest(route, field=field, rows=len(rows)), self.assertRaises((DomainError, InputError)) as caught:
                dispatch_calculation(f"/api/v1/{route}", {field: rows})
            self.assertEqual(caught.exception.field, field)


class CriticalFlow(unittest.TestCase):
    def test_the_flow_is_the_flux_through_the_throat(self) -> None:
        data = answer("propellant-critical-flow", throat_diameter_m=0.01)
        found = critical_flow(reference_fluid("oxygen"), temperature_k=110.0, pressure_pa=2.5e6)
        area = math.pi * 0.005**2
        assert found.delayed_boiling is not None and found.measured_range is not None
        self.assertEqual(data["recommended"], "delayed_boiling")
        self.assertAlmostEqual(data["mass_flow_kg_s"], found.delayed_boiling.mass_flux_kg_m2_s * area, delta=1e-12)
        self.assertAlmostEqual(data["equilibrium_flow_kg_s"], found.equilibrium.mass_flux_kg_m2_s * area, delta=1e-12)
        self.assertAlmostEqual(data["measured_flow_kg_s"]["upper"], found.measured_range.upper * area, delta=1e-12)
        self.assertLess(data["measured_flow_kg_s"]["lower"], data["measured_flow_kg_s"]["median"])
        here = min(data["curve"], key=lambda row: abs(row["pressure_pa"] - 2.5e6))
        self.assertAlmostEqual(here["delayed_boiling_kg_s"], data["mass_flow_kg_s"], delta=1e-9 * data["mass_flow_kg_s"])
        flows = [row["delayed_boiling_kg_s"] for row in data["curve"]]
        self.assertEqual(flows, sorted(flows))

    def test_a_supercritical_inlet_boils_nowhere(self) -> None:
        data = answer("propellant-critical-flow", fluid="parahydrogen", temperature_k=60.0, pressure_pa=5e6)
        self.assertEqual((data["recommended"], data["delayed_boiling"], data["measured_flow_kg_s"]), ("equilibrium", None, None))
        self.assertEqual(data["mass_flow_kg_s"], data["equilibrium_flow_kg_s"])


class Blend(unittest.TestCase):
    def test_a_liquid_and_its_boundaries(self) -> None:
        data = answer("fluid-mixture")
        self.assertEqual((data["phase"], data["split"]), ("liquid", None))
        self.assertLess(data["dew_pressure_pa"], data["bubble_pressure_pa"])
        self.assertLess(data["bubble_pressure_pa"], 5e5)
        self.assertEqual(data["largest_component"]["name"], "methane")
        self.assertLess(data["largest_component"]["density_over_blend"], 0.97)
        below = answer("fluid-mixture", pressure_pa=0.999 * data["dew_pressure_pa"])
        self.assertEqual(below["phase"], "vapor")

    def test_two_phases_hold_what_was_put_in(self) -> None:
        shares = {"methane": 0.6, "ethane": 0.2, "propane": 0.1, "nitrogen": 0.05, "oxygen": 0.05}
        data = answer("fluid-mixture", temperature_k=150.0, pressure_pa=8e5, **shares)
        split = data["split"]
        self.assertEqual((data["phase"], data["state"]), ("two phases", None))
        for name, share in shares.items():
            self.assertAlmostEqual((1.0 - split["vapor_fraction"]) * split["liquid"][name] + split["vapor_fraction"] * split["vapor"][name], share, delta=1e-9)

    def test_one_substance_has_one_line(self) -> None:
        """Nitrogen alone at 100 K: the vapor pressure of its own equation."""
        data = answer("fluid-mixture", methane=0.0, ethane=0.0, propane=0.0, nitrogen=1.0, temperature_k=100.0, pressure_pa=2e6)
        self.assertEqual(data["phase"], "liquid")
        for row in data["boundary"]:
            if row["bubble_pa"] is not None and row["dew_pa"] is not None:
                self.assertAlmostEqual(row["bubble_pa"] / row["dew_pa"], 1.0, delta=1e-7)


class FluctuatingFlame(unittest.TestCase):
    def test_a_still_mixture_has_the_temperature_of_its_mean(self) -> None:
        data = answer("fluctuating-flame", standard_deviation=0.0)
        for kind in ("unreacted", "equilibrium", "flamelet"):
            self.assertAlmostEqual(data["mean"][kind]["temperature_k"], data["mean"][kind]["temperature_at_the_mean_k"], delta=1e-9)

    def test_fluctuation_cools_and_finite_rates_cool(self) -> None:
        data = answer("fluctuating-flame")
        self.assertAlmostEqual(data["mean_mixture_fraction"], 1.0 / 7.0, delta=1e-15)
        for kind in ("equilibrium", "flamelet"):
            self.assertLess(data["mean"][kind]["temperature_k"], data["mean"][kind]["temperature_at_the_mean_k"])
        self.assertLess(data["highest"]["flamelet"], data["highest"]["equilibrium"])
        cells = data["distribution"]
        width = cells[1]["mixture_fraction"] - cells[0]["mixture_fraction"]
        self.assertAlmostEqual(math.fsum(cell["probability_density"] * width for cell in cells), 1.0, delta=1e-6)
        self.assertAlmostEqual(math.fsum(cell["probability_density"] * width * cell["mixture_fraction"] for cell in cells), 1.0 / 7.0, delta=1e-4)

    def test_a_flame_that_goes_out_is_said_so(self) -> None:
        data = answer("fluctuating-flame", oxidizer="air", pressure_pa=1.01325e5, dissipation_1_s=1e5)
        self.assertIn("flame_out", {item["code"] for item in data["warnings"]})
        self.assertNotIn("flamelet", data["mean"])
        self.assertNotIn("flamelet", answer("fluctuating-flame", dissipation_1_s=0.0)["mean"])

    def test_extinction_in_air(self) -> None:
        """Hydrogen and air at one atmosphere go out above 153 1/s, the number of the guide."""
        data = answer("fluctuating-flame", oxidizer="air", pressure_pa=1.01325e5, dissipation_1_s=0.0, find_extinction="true")
        self.assertAlmostEqual(data["extinction"]["dissipation_1_s"], 153.0, delta=2.0)
        self.assertEqual(max(row["dissipation_1_s"] for row in data["extinction"]["states"]), max(row["dissipation_1_s"] for row in data["extinction"]["states"][1:-1]))


class HottestStation(unittest.TestCase):
    def test_it_is_the_station_with_the_hottest_wall(self) -> None:
        """What the cooled chamber hands over to the life of its wall, from ``_hottest`` in its route."""
        data = answer("regen-chamber")
        place, station = data["hottest_station"], max(data["stations"], key=lambda row: row["hot_wall_temperature_k"])
        self.assertEqual((place["x_m"], place["hot_wall_temperature_k"]), (station["x_m"], data["maximum_hot_wall_temperature_k"]))
        self.assertAlmostEqual(place["temperature_drop_k"], station["hot_wall_temperature_k"] - station["cold_wall_temperature_k"], delta=1e-9)
        gas = calculate_isentropic(mach=station["mach"], gamma=data["gas"]["gamma"]).pressure_total_ratio * data["gas"]["chamber_pressure_pa"]
        self.assertAlmostEqual(place["pressure_difference_pa"], station["coolant_pressure_pa"] - gas, delta=1e-6 * gas)
        # A hundred channels and the ribs between them go around the outside of the hot wall.
        around = 2.0 * math.pi * (station["radius_m"] + place["hot_wall_thickness_m"])
        self.assertAlmostEqual(100 * (place["channel_width_m"] + place["rib_width_m"]), around, delta=1e-12)


class WallLife(unittest.TestCase):
    def test_the_curve_meets_the_answer(self) -> None:
        data = answer("wall-life")
        here = min(data["curve"], key=lambda row: abs(row["hot_side_temperature_k"] - 800.0))
        self.assertAlmostEqual(here["narloy_z"], data["life"]["cycles"], delta=1e-9 * data["life"]["cycles"])
        self.assertEqual(data["life"]["cycles"], min(data["life"]["cycles_to_necking"], data["life"]["cycles_to_fatigue"]) if data["life"]["mode"] == "necking" else data["life"]["cycles_if_thinning_stops"])
        for key in CHAMBER_METALS:
            lives = [row[key] for row in data["curve"] if row[key] is not None]
            self.assertGreater(lives[0], lives[-1], key)

    def test_a_wider_channel_fails_earlier(self) -> None:
        self.assertLess(answer("wall-life", channel_width_m=0.0025)["life"]["cycles"], answer("wall-life")["life"]["cycles"])

    def test_creep_in_units_of_the_request(self) -> None:
        """The law of the second report's example, whose stress is in ksi, sent in Pa; it shortens the life and the curve leaves it out."""
        exponent, ksi = 6.65, 6894757.293168
        hours, stress = (0.1, 0.8, 8.0, 100.0, 1000.0), (6.0, 4.0, 2.5, 1.5, 1.0)
        law = CreepLaw(exponent, 5.5225e-7, tuple(zip(hours, stress)))
        fields = {"pressure_difference_pa": 1.2e7, "hot_time_s": 240.0, "creep_exponent": exponent}
        data = dispatch_calculation("/api/v1/wall-life", {**fields, "creep_rate_at_100_mpa_1_h": 5.5225e-7 * (1e8 / ksi) ** exponent, "rupture_table": [[t, s * ksi] for t, s in zip(hours, stress)]})
        strip = WallStrip(1.69e-3, 1.27e-3, 0.89e-3, 1.2e7)
        direct = wall_life(strip, chamber_metal("narloy_z"), hot_side_temperature_k=800.0, temperature_drop_k=130.0, jacket_temperature_k=330.0, hot_time_s=240.0, creep=law)
        without = dispatch_calculation("/api/v1/wall-life", fields)
        for name in ("cycles", "cycles_to_fatigue", "bulge_per_cycle_m", "creep_share"):
            self.assertAlmostEqual(data["life"][name], getattr(direct, name), delta=1e-9 * getattr(direct, name), msg=name)
        self.assertGreater(data["life"]["creep_share"], 0.1)
        self.assertGreater(data["life"]["bulge_per_cycle_m"], without["life"]["bulge_per_cycle_m"])
        self.assertLess(data["life"]["cycles_to_fatigue"], without["life"]["cycles_to_fatigue"])
        self.assertEqual((without["life"]["creep_share"], data["curve"]), (0.0, without["curve"]))
        for field, value in (("creep_exponent", 0.5), ("rupture_table", [[8.0, 1e7], [0.1, 4e7]]), ("rupture_table", [[8.0, 1e7]])):
            with self.subTest(field=field, value=value), self.assertRaises((DomainError, InputError)) as caught:
                dispatch_calculation("/api/v1/wall-life", {"hot_time_s": 240.0, "creep_rate_at_100_mpa_1_h": 1.0, field: value})
            self.assertEqual(caught.exception.field, field)


class ExpanderEngine(unittest.TestCase):
    def test_the_shaft_is_in_balance(self) -> None:
        data = answer("expander-engine")
        balance, place = data["balance"], {row["name"]: row for row in data["stations"]}
        self.assertAlmostEqual(balance["turbine_power_w"] / (balance["fuel_pump_power_w"] + balance["oxidizer_pump_power_w"]), 1.0, delta=1e-8)
        self.assertAlmostEqual(balance["turbine_pressure_ratio"], place["turbine inlet"]["pressure_pa"] / place["turbine exit"]["pressure_pa"], delta=1e-12)
        self.assertAlmostEqual(balance["bypass_share"], balance["bypass_flow_kg_s"] / 2.76, delta=1e-15)
        self.assertAlmostEqual(place["jacket inlet"]["pressure_pa"] - place["jacket outlet"]["pressure_pa"], 1.5e6, delta=1.0)
        along = [place[name]["pressure_pa"] for name in ("fuel pump discharge", "jacket inlet", "jacket outlet", "turbine inlet", "turbine exit", "fuel plenum")]
        self.assertEqual(along, sorted(along, reverse=True))

    def test_a_hotter_jacket_leaves_more_fuel_over(self) -> None:
        curve = answer("expander-engine")["curve"]
        shares = [row["bypass_share"] for row in curve]
        self.assertGreater(len(curve), 3)
        self.assertEqual(shares, sorted(shares))

    def test_a_balance_beyond_the_end_of_a_map_is_not_invented(self) -> None:
        """At every speed that the map of the turbine covers it gives more than the pumps need. Taking its power for nothing beyond the map would put a balance on that end."""
        with self.assertRaises(ConvergenceError) as caught:
            answer("expander-engine", chamber_pressure_pa=3.85e6, fuel_flow_kg_s=1.97, oxidizer_flow_kg_s=14.8, jacket_heat_w=5.02e6, jacket_pressure_drop_pa=9.1e5, turbine_area_m2=9.39e-4,
                   fuel_tip_radius_m=0.0777)
        self.assertEqual(caught.exception.code, "no_power_balance")
        self.assertIn("beyond the maps", caught.exception.message)

    def test_a_balance_close_to_the_end_of_a_map_is_found(self) -> None:
        """The speeds that are tried rise by 2 %, and this balance lies between the end of the map and the first one on it."""
        balance = answer("expander-engine", chamber_pressure_pa=2.8e6, fuel_flow_kg_s=2.92, oxidizer_flow_kg_s=9.95, jacket_heat_w=7.25e6, jacket_pressure_drop_pa=7.59e5, turbine_area_m2=8.66e-4,
                         fuel_tip_radius_m=0.075)["balance"]
        self.assertGreater(balance["turbine_velocity_ratio"], 0.55)
        self.assertLess(balance["turbine_velocity_ratio"], 0.6)
        self.assertAlmostEqual(balance["turbine_power_w"] / (balance["fuel_pump_power_w"] + balance["oxidizer_pump_power_w"]), 1.0, delta=1e-6)

    def test_an_engine_without_a_balance_is_refused(self) -> None:
        with self.assertRaises(RocketPropulsionError) as caught:
            answer("expander-engine", jacket_heat_w=1e6)
        self.assertIn(caught.exception.code, ("no_power_balance", "engine_state", "engine_pressure"))
        self.assertIsInstance(caught.exception, (ConvergenceError, DomainError))


class ModelErrors(unittest.TestCase):
    def test_the_range_of_a_new_experiment(self) -> None:
        data = answer("model-error")
        for name in ("median", "lower", "upper"):
            self.assertEqual(data["measured_value"][name], 12.0 * data["factor"][name])
        self.assertLess(data["factor"]["lower"], min(row["mean_factor"] for row in data["experiments"]))
        self.assertGreater(data["factor"]["upper"], max(row["mean_factor"] for row in data["experiments"]))
        self.assertEqual((data["inside_share"], [row["count"] for row in data["experiments"]]), (1.0, [3, 3, 2, 2, 2]))
        narrow = answer("model-error", coverage=0.5)
        self.assertLess(narrow["factor"]["upper"], data["factor"]["upper"])

    def test_three_experiments_are_not_tested_against_each_other(self) -> None:
        rows = [[1, 10.0, 11.0, 0.0], [1, 10.0, 11.1, 0.0], [2, 10.0, 9.5, 0.0], [3, 10.0, 10.2, 0.0]]
        data = dispatch_calculation("/api/v1/model-error", {"comparison_table": rows})
        self.assertIsNone(data["inside_share"])
        self.assertEqual([row["inside"] for row in data["experiments"]], [None] * 3)

    def test_an_error_that_changes_over_the_place(self) -> None:
        """Four rigs that all measure 10 % more at one end and 10 % less at the other."""
        rows = [[rig, 10.0, 10.0 * (1.1 - 0.2 * place) * (1.0 + 0.002 * rig), place] for rig in range(1, 5) for place in (0.0, 0.5, 1.0)]
        data = dispatch_calculation("/api/v1/model-error", {"comparison_table": rows, "varying": "true", "new_place": 0.0, "computed_value": 10.0})
        self.assertAlmostEqual(data["measured_value"]["median"], 11.05, delta=0.1)
        medians = [row["median"] for row in data["curve"]]
        self.assertGreater(medians[0], 1.05)
        self.assertLess(medians[-1], 0.95)
        with self.assertRaises(InputError):  # such a table would take minutes
            dispatch_calculation("/api/v1/model-error", {"comparison_table": [[k % 5, 10.0, 10.8, 0.1 * k] for k in range(151)], "varying": "true"})


class Triggering(unittest.TestCase):
    def test_the_example_of_the_guide(self) -> None:
        data = answer("acoustics/oscillation-branch")
        self.assertAlmostEqual(data["trigger_amplitude"], 0.068, delta=5e-4)
        self.assertAlmostEqual(data["loudest_stable_amplitude"], 0.125, delta=5e-4)
        self.assertAlmostEqual(data["lowest_growth_rate_s"], -422.0, delta=1.0)
        self.assertEqual([row["stable"] for row in data["here"]], [False, True])
        self.assertIn("can_be_triggered", {item["code"] for item in data["warnings"]})

    def test_enough_damping_leaves_nothing_to_start(self) -> None:
        quiet = dispatch_calculation("/api/v1/acoustics/oscillation-branch", {"growth_rates_s": [-450.0, -1299.0, -1059.0]})
        self.assertEqual((quiet["here"], quiet["trigger_amplitude"], quiet["loudest_stable_amplitude"]), ([], None, None))
        self.assertGreater(quiet["margin_s"], 0.0)

    def test_steepening_alone_never_triggers(self) -> None:
        flat = [[0.0, 0.0], [0.1, 0.0], [0.3, 0.0]]
        data = dispatch_calculation("/api/v1/acoustics/oscillation-branch", {"growth_rates_s": [50.0, -250.0, -450.0], "gain_table": flat})
        self.assertEqual((data["trigger_amplitude"], data["turning_points"]), (0.0, []))
        self.assertGreaterEqual(data["lowest_growth_rate_s"], 0.0)
        self.assertGreater(data["loudest_stable_amplitude"], 0.0)


class GasDomes(unittest.TestCase):
    def test_the_resonance_is_a_mass_on_a_spring(self) -> None:
        data = answer("injection/gas-dome", fluid="stated", density_kg_m3=9.0, sound_speed_m_s=640.0)
        self.assertAlmostEqual(data["resonance_hz"], 640.0 / (2.0 * math.pi * math.sqrt(7.54e-4 * 2.66)), delta=1e-9)
        self.assertAlmostEqual(data["entrance_drop_pa"], (4.67 / 5.88e-3) ** 2 / 18.0, delta=1e-6)
        self.assertAlmostEqual(data["drop_over_chamber_pressure"], (data["entrance_drop_pa"] + data["exit_drop_pa"]) / 2.07e6, delta=1e-12)
        self.assertEqual(data["temperature_curve"], [])
        self.assertAlmostEqual(data["peak"]["frequency_hz"] / data["resonance_hz"], 1.0, delta=0.05)

    def test_cold_hydrogen_follows_more(self) -> None:
        rows = answer("injection/gas-dome")["temperature_curve"]
        responses = [row["largest_response"] for row in rows]
        self.assertGreater(len(rows), 20)
        self.assertEqual(responses, sorted(responses, reverse=True))


class ReportedNumbers(unittest.TestCase):
    """Every number of these answers against a balance, a definition or a second state. What stands beside the main result is easily wrong for years."""

    def test_the_engine(self) -> None:
        data = answer("expander-engine")
        balance, place = data["balance"], {row["name"]: row for row in data["stations"]}
        self.assertAlmostEqual(balance["speed_rpm"], balance["shaft_speed_rad_s"] * 60.0 / (2.0 * math.pi), delta=1e-9 * balance["speed_rpm"])
        self.assertAlmostEqual(balance["oxidizer_speed_rad_s"], 0.4 * balance["shaft_speed_rad_s"], delta=1e-9)
        self.assertAlmostEqual(balance["turbine_flow_kg_s"] + balance["bypass_flow_kg_s"], 2.76, delta=1e-12)
        self.assertAlmostEqual(balance["control_valve_drop_pa"], place["oxidizer pump discharge"]["pressure_pa"] - place["oxidizer plenum"]["pressure_pa"], delta=1e-3)
        here = min(data["curve"], key=lambda row: abs(row["heat_w"] - 8.142e6))
        self.assertEqual((here["heat_w"], here["speed_rpm"], here["fuel_pump_pressure_pa"]), (8.142e6, balance["speed_rpm"], place["fuel pump discharge"]["pressure_pa"]))

    def test_the_throat_of_a_boiling_propellant(self) -> None:
        """Energy, entropy and mass of the flow in equilibrium from the states of both phases at the temperature of the throat."""
        data = answer("propellant-critical-flow")
        fluid, throat, inlet = reference_fluid("oxygen"), data["equilibrium"], data["inlet"]
        both = fluid.saturation_t(throat["temperature_k"])
        dry = throat["vapor_quality"]
        entropy, enthalpy, volume = ((1.0 - dry) * of(both.liquid) + dry * of(both.vapor) for of in (lambda s: s.entropy_j_kg_k, lambda s: s.enthalpy_j_kg, lambda s: 1.0 / s.density_kg_m3))
        self.assertAlmostEqual(entropy, inlet["entropy_j_kg_k"], delta=1e-6)
        self.assertAlmostEqual(enthalpy + 0.5 * throat["velocity_m_s"] ** 2, inlet["enthalpy_j_kg"], delta=1e-4)
        self.assertAlmostEqual(throat["velocity_m_s"] / volume, throat["mass_flux_kg_m2_s"], delta=1e-7 * throat["mass_flux_kg_m2_s"])
        # The liquid that has not boiled yet moves with what the enthalpy between both pressures leaves.
        late = data["delayed_boiling"]
        self.assertEqual(data["throat_pressure_pa"], late["pressure_pa"])
        self.assertLess(late["pressure_pa"], inlet["saturation_pressure_pa"])
        self.assertTrue(0.0 < late["vapor_quality"] < 0.02)
        self.assertAlmostEqual(late["velocity_m_s"], math.sqrt(2.0 * (2.5e6 - late["pressure_pa"]) / inlet["density_kg_m3"]), delta=0.01 * late["velocity_m_s"])
        here = min(data["curve"], key=lambda row: abs(row["pressure_pa"] - 2.5e6))
        self.assertAlmostEqual(here["equilibrium_kg_s"], data["equilibrium_flow_kg_s"], delta=1e-9)

    def test_the_state_of_a_blend(self) -> None:
        """Molar mass and compressibility by definition; heat capacities, speed of sound, enthalpy and entropy from states beside this one."""
        data = answer("fluid-mixture")
        state = data["state"]
        self.assertAlmostEqual(data["molar_mass_kg_mol"], 0.92 * 0.0160428 + 0.05 * 0.030069 + 0.02 * 0.0440956 + 0.01 * 0.0280134, delta=1e-7)
        self.assertEqual(state["molar_mass_kg_mol"], data["molar_mass_kg_mol"])
        self.assertAlmostEqual(state["compressibility_factor"], 5e5 * state["molar_mass_kg_mol"] / (state["density_kg_m3"] * 8.314472 * 112.0), delta=1e-6 * state["compressibility_factor"])
        cold, warm = (answer("fluid-mixture", temperature_k=112.0 + step)["state"] for step in (-0.05, 0.05))
        self.assertAlmostEqual((warm["enthalpy_j_kg"] - cold["enthalpy_j_kg"]) / 0.1, state["cp_j_kg_k"], delta=1e-5 * state["cp_j_kg_k"])
        self.assertAlmostEqual((warm["entropy_j_kg_k"] - cold["entropy_j_kg_k"]) / 0.1, state["cp_j_kg_k"] / 112.0, delta=1e-5 * state["cp_j_kg_k"] / 112.0)
        low, high = (answer("fluid-mixture", pressure_pa=5e5 + step)["state"] for step in (-1e3, 1e3))
        stiffness = 2e3 / (high["density_kg_m3"] - low["density_kg_m3"])
        self.assertAlmostEqual(state["speed_of_sound_m_s"] ** 2, state["cp_j_kg_k"] / state["cv_j_kg_k"] * stiffness, delta=1e-5 * state["speed_of_sound_m_s"] ** 2)

    def test_the_flame_over_the_mixture(self) -> None:
        data = answer("fluctuating-flame")
        rows, middle = data["profile"], data["stoichiometric_mixture_fraction"]
        self.assertAlmostEqual(middle, 2.0 * 2.01588 / (2.0 * 2.01588 + 31.9988), delta=1e-5)
        self.assertAlmostEqual(data["segregation"], 0.03 ** 2 / (1.0 / 7.0 * 6.0 / 7.0), delta=1e-12)
        for row in rows:
            z = row["mixture_fraction"]
            self.assertAlmostEqual(row["unreacted_k"], 300.0, delta=1e-6)
            self.assertAlmostEqual(row["unreacted_water"], 0.0, delta=1e-12)
            if z in (0.0, 1.0):
                self.assertAlmostEqual(row["flamelet_k"], 300.0, delta=1e-6)
            elif z > 0.5:
                # Far on the side of the hydrogen everything burns to water: moles of water over all from the masses alone.
                oxygen, hydrogen = (1.0 - z) / 31.9988, z / 2.01588
                water = 2.0 * oxygen / hydrogen
                self.assertAlmostEqual(row["equilibrium_water"], water, delta=2e-3)
                self.assertAlmostEqual(row["flamelet_water"], water, delta=5e-3)
                self.assertLess(abs(row["flamelet_k"] - row["equilibrium_k"]), 20.0)
        hottest = max(rows, key=lambda row: row["equilibrium_k"])
        self.assertAlmostEqual(hottest["mixture_fraction"], middle, delta=0.03)

    def test_the_life_of_a_wall(self) -> None:
        data = answer("wall-life")
        life, share = data["life"], 1.27 / (1.69 + 1.27)
        thinning_ends = 750.0 * math.log(0.89e-3 / life["critical_thickness_m"]) ** 1.25
        self.assertAlmostEqual(life["thinning_stops_after"], thinning_ends, delta=1e-9 * thinning_ends)
        self.assertAlmostEqual(life["thinning_per_cycle_m"], share * life["bulge_per_cycle_m"], delta=1e-18)
        self.assertAlmostEqual(life["cycles_to_necking"], (0.89e-3 - life["critical_thickness_m"]) / life["thinning_per_cycle_m"], delta=1e-9 * life["cycles_to_necking"])
        # An even strip strains alike everywhere, and the effective strain of two equal ones is twice as large. Later the strain gathers in the thin middle.
        self.assertAlmostEqual(life["strain_range_first"], 2.0 * life["average_strain_range"], delta=1e-12)
        self.assertGreater(life["strain_range_last"], life["strain_range_first"])
        self.assertLess(life["plastic_strain_per_cycle"], 2.0 * life["average_strain_range"] + 1e-3)
        here = min(data["curve"], key=lambda row: abs(row["hot_side_temperature_k"] - 800.0))
        copper = answer("wall-life", wall_metal="ofhc_copper", hot_side_temperature_k=here["hot_side_temperature_k"])["life"]["cycles"]
        self.assertAlmostEqual(here["ofhc_copper"], copper, delta=1e-9 * copper)

    def test_the_scatter_of_experiments(self) -> None:
        """Forty rigs that differ by a tenth, with ten readings each that scatter by three hundredths."""
        draw = random.Random(8)
        rows = [[rig, 10.0, 10.0 * math.exp(own + draw.gauss(0.0, 0.03)), 0.0] for rig in range(40) for own in [draw.gauss(0.0, 0.1)] for _ in range(10)]
        found = dispatch_calculation("/api/v1/model-error", {"comparison_table": rows})["deviations"]
        self.assertAlmostEqual(found["between_experiments"], 0.1, delta=0.03)
        self.assertAlmostEqual(found["readings"], 0.03, delta=0.003)
        self.assertEqual(found["curve_of_an_experiment"], 0.0)

    def test_the_second_mode_of_an_oscillation(self) -> None:
        """At rest the second mode gives by its damping what it takes from the first by steepening: with ``z2' = 0`` for two modes, ``|z2| = beta z1^2 / |a2 + i d|``."""
        flat = [[0.0, 0.0], [0.1, 0.0], [0.3, 0.0]]
        data = dispatch_calculation("/api/v1/acoustics/oscillation-branch", {"growth_rates_s": [2.0, -4000.0], "gain_table": flat})
        self.assertEqual(len(data["here"]), 1)
        here = data["here"][0]
        self.assertAlmostEqual(here["second_amplitude"], data["steepening_rate_s"] * here["amplitude"] ** 2 / 4000.0, delta=1e-6 * here["second_amplitude"])
        self.assertAlmostEqual(here["frequency_shift_hz"], 0.0, delta=1e-9)
        near = min(data["branch"], key=lambda row: abs(row["growth_rate_s"] - 2.0))
        self.assertAlmostEqual(near["second_amplitude"] / near["amplitude"] ** 2, here["second_amplitude"] / here["amplitude"] ** 2, delta=1e-3 * here["second_amplitude"] / here["amplitude"] ** 2)
        turn = answer("acoustics/oscillation-branch")["turning_points"]
        self.assertEqual(len(turn), 1)
        self.assertAlmostEqual(turn[0]["growth_rate_s"], answer("acoustics/oscillation-branch")["lowest_growth_rate_s"], delta=1e-6)
        self.assertTrue(0.0 < turn[0]["second_amplitude"] < turn[0]["amplitude"] and math.isfinite(turn[0]["frequency_shift_hz"]))

    def test_the_curves_of_a_dome(self) -> None:
        data = answer("injection/gas-dome")
        dome = GasDome(7.54e-4, 5.88e-3, 2.98e-3, 2.66, data["fluid"]["density_kg_m3"], data["fluid"]["sound_speed_m_s"], 4.67)
        for row in data["curve"][::40]:
            value = dome.admittance(2j * math.pi * row["frequency_hz"], total_mass_flow_kg_s=28.1, chamber_pressure_pa=2.07e6)
            self.assertAlmostEqual(row["magnitude"], abs(value), delta=1e-12)
            self.assertAlmostEqual(row["phase_deg"], math.degrees(cmath.phase(value)), delta=1e-9)
        self.assertEqual(data["peak"]["magnitude"], max(row["magnitude"] for row in data["curve"]))
        warmer = answer("injection/gas-dome", fluid_temperature_k=data["temperature_curve"][12]["temperature_k"])
        self.assertAlmostEqual(data["temperature_curve"][12]["pressure_drop_pa"], warmer["entrance_drop_pa"] + warmer["exit_drop_pa"], delta=1e-6)


class SprayInTheChamber(unittest.TestCase):
    def test_the_modes_solve_with_the_response_of_the_spray(self) -> None:
        """At each mode the response has one value. A chamber whose response is that number everywhere has the same mode."""
        request = {"response_model": "spray", "maximum_tangential_order": 0, "maximum_frequency_hz": 2000.0}
        problem = acoustics_routes._problem(request)
        drops = SprayResponse(1e-3, 0.4, 0.8, 8.0, 10.0, 0.8)
        mode = max(answer("acoustics/chamber-modes", **request)["modes"], key=lambda item: item["growth_rate_s"])
        place = complex(mode["growth_rate_s"], 2.0 * math.pi * mode["frequency_hz"])
        value = drops(place)
        same = chamber_modes(problem.bare, tangential_order=0, maximum_frequency_hz=2000.0, response=problem.complete(lambda s: value))
        nearest = min(same, key=lambda item: abs(complex(item.growth_rate_s, 2.0 * math.pi * item.frequency_hz) - place))
        self.assertAlmostEqual(nearest.frequency_hz / mode["frequency_hz"], 1.0, delta=1e-6)
        self.assertAlmostEqual(nearest.growth_rate_s / mode["growth_rate_s"], 1.0, delta=1e-5)
        without = max(answer("acoustics/chamber-modes", maximum_tangential_order=0, maximum_frequency_hz=2000.0)["modes"], key=lambda item: item["growth_rate_s"])
        self.assertGreater(abs(without["growth_rate_s"] - mode["growth_rate_s"]), 50.0)


if __name__ == "__main__":
    unittest.main()
