"""What must happen to every output when the inputs change in a known way.

Most models have no exact solution to compare with. Many have an exact relation between two of their solutions: an
engine of twice the size has twice the flows and the same pressures, a chamber of twice the length has half the
frequencies, a burn that is interrupted ends with the same mass. The first class states such relations for whole
answers: a rule says how the numbers with a certain unit change, and every number of the answer has to follow it.
The second one cuts a problem into parts or turns it round.
"""

from __future__ import annotations

import json
import math
import re
import unittest
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from rocket_propulsion.api.answers import answer
from rocket_propulsion.heat_transfer.conduction import (
    SurfaceConvection,
    WallGeometry,
    WallLayer,
    solve_steady_wall,
)
from rocket_propulsion.propulsion.burns.water_hammer import (
    LinearValveLaw,
    WaterHammerConfiguration,
    WaterHammerPipe,
    simulate_water_hammer,
)

EXAMPLES = json.loads((Path(__file__).parent / "reference_data" / "route_examples.json").read_text("utf-8"))
#: Endings of names, the longer ones first, so that ``_w_m2`` is no area.
UNITS = sorted(["kg", "kg_s", "kg_s2", "kg_m3", "kg_m2_s", "n", "n_s", "w", "w_m2", "w_k", "w_m2_k", "j_kg", "j_m2", "m", "mm", "m2", "m3", "m3_s", "m_s", "m_s2",
                "m2_s", "pa", "pa_s", "pa_s_m3", "kg_m4", "m3_pa", "k", "s", "hz", "rad_s", "deg", "rad", "g"], key=len, reverse=True)
#: All extensive quantities of an engine, a tank or a vehicle.
SIZE = {"kg": 1, "kg_s": 1, "kg_s2": 1, "n": 1, "n_s": 1, "w": 1, "m2": 1, "m3": 1, "m3_s": 1}
LENGTH = {"m": 1, "m2": 2, "m3": 3}
SOUND = {"m": 1, "hz": -1, "kg_s": 2}
RATES = {"growth_rate_s": -1, "growth_rate_error_s": -1, "budget": -1}


@dataclass(frozen=True)
class Similar:
    """Two similar problems: the powers of the factor for every unit, and for single names where they differ.

    The powers hold for inputs and outputs. A name in ``names`` also counts for everything below it. A power of
    None leaves it out; the reason stands beside it.
    """

    route: str
    says: str
    units: dict[str, float]
    names: dict[str, float | None] = field(default_factory=dict)
    given: dict[str, Any] = field(default_factory=dict)
    accuracy: float = 1e-9

    def power(self, path: str) -> float | None:
        words = [word for word in path.split("/") if word and not word.isdigit()]
        for word in reversed(words):
            if word in self.names:
                return self.names[word]
        unit = next((unit for unit in UNITS if words and words[-1].endswith(f"_{unit}")), "")
        return self.units.get(unit, 0)


RELATIONS = [
    Similar("engine-cycle", "twice the flow needs twice the power at the same pressures", SIZE),
    Similar("staging", "twice the payload needs twice the masses", SIZE),
    Similar("loss-budget", "losses are shares of the thrust", SIZE),
    Similar("two-phase-band", "losses are shares of the thrust", SIZE),
    Similar("engine-operating-point", "flows follow the thrust", SIZE),
    Similar("burn/simulate", "a vehicle and an engine of twice the size fly the same", SIZE),
    Similar("rocket-equation", "only the ratio of the masses counts", SIZE),
    Similar("transient/pulse-mode", "a vehicle and an engine of twice the size fly the same", SIZE),
    Similar("transient/blowdown", "a tank and an engine of twice the size have the same pressures at the same times", SIZE),
    Similar("transient/scenarios", "impulse and propellant follow the thrust", SIZE, {"statistics": None}),  # its numbers have no units in their names
    Similar("thrust", "thrust follows flow and area", SIZE),
    Similar("nozzle", "thrust and flow follow the throat", SIZE),
    Similar("nozzle", "thrust and flow of a perfect gas follow the pressures", {"pa": 1, "n": 1, "kg_s": 1}),
    Similar("nozzle-off-design", "thrust and flow follow the throat", SIZE),
    Similar("nozzle-off-design", "regimes depend on ratios of pressures", {"pa": 1, "n": 1, "kg_s": 1}, given={"include_altitude_sweep": False}),
    Similar("nozzle-contour", "contours are similar", {"m": 0.5, "m2": 1}),
    Similar("design/tank-geometry", "tanks are similar", {**LENGTH, "kg": 3}),
    Similar("design/chamber-geometry", "chambers are similar", LENGTH),
    Similar("design/injector-orifice", "more flow needs more holes of the same size", SIZE,
            {"hole_area_m2": 0, "hole_count": 1, "whole_hole_count": None, "whole_hole_flow_area_m2": None,  # whole numbers
             "whole_hole_pressure_drop_pa": None, "whole_hole_injection_velocity_m_s": None}),
    Similar("design/propellant-budget", "a budget has no size of its own", SIZE, {"value": 1}),
    Similar("design/thrust-chamber", "flows and areas follow the thrust", SIZE,
            {"throat_radius_m": 0.5, "chamber_radius_m": 0.5, "convergent_length_m": 0.5, "convergent_volume_m3": 1.5,
             # the volume follows the thrust and the convergent does not, so the cylinder has no simple rule
             "cylinder_length_m": None, "cylinder_volume_m3": None, "injector_to_throat_length_m": None}),
    Similar("design/feed-network", "the same velocities lose the same pressure", SIZE, {"diameter_m": 0.5}),
    Similar("entry", "the ballistic coefficient decides", SIZE),
    Similar("acoustics/limit-cycle", "the amplitude depends on the ratio of the growth rates to the frequency", {"hz": 1}, {"growth_rates_s": 1}),
    Similar("acoustics/nozzle-admittance", "frequencies fall with the size", {"m": 1, "hz": -1, "m2": 2}),
    Similar("acoustics/chamber-modes", "frequencies fall with the size", SOUND, RATES),
    Similar("acoustics/chamber-modes", "also with cold streams beside the burned gas", SOUND, RATES, {"gas_profile": "layered"}),
    Similar("acoustics/neutral-curve", "times rise and frequencies fall with the size", {**SOUND, "s": 1}, RATES),
    Similar("injection/passage", "frequencies fall with the size", SOUND, RATES),
    Similar("injection/gas-post", "frequencies fall with the size", SOUND, RATES),
    Similar("injection/coaxial-flame", "the flame follows the diameter at the same velocities", {"m": 1, "kg_s": 2}),
    Similar("acoustics/pogo", "a vehicle of twice the size with twice the lines beside each other swings the same", {**SIZE, "pa_s_m3": -1, "kg_m4": -1, "m3_pa": 1},
            given={"oxidizer_accumulator_volume_m3": 0.002, "fuel_accumulator_volume_m3": 0.001}, accuracy=1e-7),
    Similar("injection/plain-orifice", "only the Reynolds number counts", {"m": 1, "kg_s": 2, "pa_s": 1}),
    Similar("injection/swirl", "only the Reynolds number counts", {"m": 1, "kg_s": 2, "pa_s": 1, "m2_s": 1, "hz": -1}),
    Similar("heat-conduction", "times rise with the square of the thickness", {"m": 1, "mm": 1, "s": 2, "w_m2_k": -1, "j_m2": 1}),
    Similar("heat-radiation", "radiation rises with the fourth power of the temperature", {"k": 1, "w_m2_k": 3}),
    Similar("transpiration-cooling", "the coolant follows the heat load", {"w_m2_k": 1, "w_m2": 1, "kg_m2_s": 1}),
]


def numbers(value: Any, path: str = "") -> Iterator[tuple[str, float]]:
    """Place and value of every number."""
    if isinstance(value, dict | list):
        for key, item in value.items() if isinstance(value, dict) else enumerate(value):
            yield from numbers(item, f"{path}/{key}")
    elif isinstance(value, int | float) and not isinstance(value, bool):
        yield path, float(value)


def changed(value: Any, relation: Similar, factor: float, path: str = "") -> Any:
    if isinstance(value, dict):
        return {key: changed(item, relation, factor, f"{path}/{key}") for key, item in value.items()}
    if isinstance(value, list):
        return [changed(item, relation, factor, path) for item in value]
    power = relation.power(path) if isinstance(value, int | float) and not isinstance(value, bool) else 0
    return value * factor**power if power else value


class SimilarProblems(unittest.TestCase):
    def test_every_number_of_the_answer_follows(self) -> None:
        for relation in RELATIONS:
            route = f"/api/v1/{relation.route}"
            stated = {**EXAMPLES[route], **relation.given}
            first = json.loads(json.dumps(answer(route, stated)))
            request = {**first["record"]["defaults"], **stated}
            for factor in (0.6, 7.0):
                with self.subTest(route=relation.route, says=relation.says, factor=factor):
                    other = changed(request, relation, factor)
                    self.assertNotEqual(other, request)
                    self.compare(relation, first["data"], json.loads(json.dumps(answer(route, other)["data"])), factor)

    def compare(self, relation: Similar, first: Any, second: Any, factor: float) -> None:
        one, other = list(numbers(first)), list(numbers(second))
        self.assertEqual([path for path, _ in one], [path for path, _ in other])
        largest: dict[str, float] = {}  # of all numbers that differ in their place in a list only
        for path, value in one:
            place = re.sub(r"/\d+", "/#", path)
            largest[place] = max(largest.get(place, 0.0), abs(value))
        wrong = []
        for (path, before), (_, after) in zip(one, other, strict=True):
            power = relation.power(path)
            if power is None or re.search(r"closure|residual|error|_change_s", path):
                continue
            size = largest[re.sub(r"/\d+", "/#", path)] * factor**power
            if not math.isclose(after, before * factor**power, rel_tol=relation.accuracy, abs_tol=relation.accuracy * size):
                wrong.append(f"{path}: {after!r} for {before * factor**power!r}")
        self.assertEqual(wrong[:6], [], f"{len(wrong)} of {len(one)} numbers")


class PartsAndOrder(unittest.TestCase):
    """What is cut into parts, or named in another order, gives the same whole."""

    def same(self, one: float, other: float, accuracy: float = 1e-12) -> None:
        self.assertTrue(math.isclose(one, other, rel_tol=accuracy), f"{one!r} and {other!r}")

    def test_a_valve_is_two_valves_with_half_the_loss_in_any_order(self) -> None:
        valve, bend = {"kind": "valve", "diameter_m": 0.02, "loss_coefficient": 2.0}, {"kind": "valve", "diameter_m": 0.03, "loss_coefficient": 0.7}
        half = {**valve, "loss_coefficient": 1.0}
        drops = [answer("/api/v1/design/feed-network", {**EXAMPLES["/api/v1/design/feed-network"], "components": parts})["data"]["feed"]["total_drop_pa"]
                 for parts in ([valve, bend], [bend, valve], [half, bend, half])]
        self.same(drops[0], drops[1])
        self.same(drops[0], drops[2])

    def test_an_interrupted_burn_ends_like_the_whole_one(self) -> None:
        request = EXAMPLES["/api/v1/burn/simulate"]

        def burn(duration: float, vehicle: float, tank: float) -> dict[str, Any]:
            tanks = [{**request["definition"]["tanks"][0], "loaded_mass_kg": tank}]
            definition = {**request["definition"], "initial_mass_kg": vehicle, "tanks": tanks, "target": {"kind": "duration", "value": duration}}
            return answer("/api/v1/burn/simulate", {**request, "definition": definition})["data"]

        whole = burn(8.0, 1000.0, 100.0)
        first = burn(3.0, 1000.0, 100.0)
        left = dict(first["final_state"]["tank_masses_kg"])["propellant"]
        second = burn(5.0, first["final_state"]["vehicle_mass_kg"], left)
        self.same(second["final_state"]["vehicle_mass_kg"], whole["final_state"]["vehicle_mass_kg"])
        for name in ("delivered_total_impulse_n_s", "ideal_delta_v_m_s", "consumed_propellant_kg"):
            self.same(first["summary"][name] + second["summary"][name], whole["summary"][name])

    def test_velocities_of_two_burns_add(self) -> None:
        def velocity(initial: float, final: float) -> float:
            return answer("/api/v1/rocket-equation", {"initial_mass_kg": initial, "final_mass_kg": final, "specific_impulse_s": 311.0})["data"]["delta_v_m_s"]

        self.same(velocity(9.0, 5.5) + velocity(5.5, 2.0), velocity(9.0, 2.0))

    def test_a_layer_cut_in_two_and_a_wall_seen_from_behind(self) -> None:
        gas, coolant = SurfaceConvection(4000.0, 3200.0), SurfaceConvection(9000.0, 300.0)
        copper, nickel = WallLayer(0.002, 350.0), WallLayer(0.001, 90.0)
        for kind, radius in (("plane", 0.0), ("cylinder", 0.05), ("sphere", 0.05)):
            wall = WallGeometry(kind) if kind == "plane" else WallGeometry(kind, inner_radius_m=radius)
            whole = solve_steady_wall([copper, nickel], wall, coolant, gas)
            parts = solve_steady_wall([WallLayer(0.0007, 350.0), WallLayer(0.0013, 350.0), nickel], wall, coolant, gas)
            self.same(parts.outer_heat_rate_w, whole.outer_heat_rate_w, 1e-10)
            self.same(parts.outer_surface_temperature_k, whole.outer_surface_temperature_k, 1e-10)
            self.same(parts.layer_inner_temperatures_k[2], whole.layer_inner_temperatures_k[1], 1e-10)
        plane = solve_steady_wall([copper, nickel], WallGeometry("plane"), coolant, gas)
        behind = solve_steady_wall([nickel, copper], WallGeometry("plane"), gas, coolant)
        self.same(behind.outer_heat_rate_w, -plane.outer_heat_rate_w, 1e-10)
        self.same(behind.inner_surface_temperature_k, plane.outer_surface_temperature_k, 1e-10)

    def test_a_row_between_two_rows_of_a_gas_table_adds_nothing(self) -> None:
        rows = [[0.0, 0.0, 12.0, 700.0, 0.0], [0.05, 0.5, 6.5, 1000.0, 150.0], [0.15, 1.0, 5.1, 1277.0, 290.0]]

        def between(one: list[float], other: list[float], share: float) -> list[float]:
            """Position, sound speed, velocity and specific volume are linear in the burned share."""
            row = [a + share * (b - a) for a, b in zip(one, other, strict=True)]
            row[2] = 1.0 / (1.0 / one[2] + share * (1.0 / other[2] - 1.0 / one[2]))
            return row

        modes = [answer("/api/v1/acoustics/chamber-modes", {"gas_profile": "table", "gas_table": table})["data"]["modes"]
                 for table in (rows, [rows[0], between(rows[0], rows[1], 0.3), rows[1], between(rows[1], rows[2], 0.8), rows[2]])]
        self.assertGreater(len(modes[0]), 2)
        for one, other in zip(*modes, strict=True):
            self.same(one["frequency_hz"], other["frequency_hz"], 1e-9)
            self.same(one["growth_rate_s"], other["growth_rate_s"], 1e-7)

    def test_a_line_at_a_higher_pressure_has_the_same_surge(self) -> None:
        pipe = WaterHammerPipe(length_m=12.0, inner_diameter_m=0.04, wave_speed_m_s=1200.0, darcy_friction_factor=0.02, liquid_density_kg_m3=1000.0)

        def surge(level: float) -> Any:
            return simulate_water_hammer(WaterHammerConfiguration(
                pipe=pipe, reservoir_pressure_pa=2e6 + level, downstream_pressure_pa=1e6 + level, valve_opening=LinearValveLaw(0.0, 0.02),
                valve_full_open_resistance_pa_s2_m6=4e11, reach_count=20, duration_s=0.1))

        low, high = surge(0.0), surge(3e6)
        self.same(low.initial_velocity_m_s, high.initial_velocity_m_s)
        self.same(low.peak_pressure_pa + 3e6, high.peak_pressure_pa, 1e-10)
        self.same(low.minimum_pressure_pa + 3e6, high.minimum_pressure_pa, 1e-10)

    def test_a_heavier_spacecraft_accelerates_less_and_nothing_else(self) -> None:
        light, heavy = (dict(numbers(answer("/api/v1/transient/electric", {"vehicle_mass_kg": mass})["data"])) for mass in (500.0, 1000.0))
        for path, value in light.items():
            if "vehicle_mass" not in path:
                self.same(value, heavy[path] * (2.0 if "acceleration" in path else 1.0))

    def test_a_symmetric_wing_upside_down(self) -> None:
        for route, stated, odd in (
                ("airfoil", {"designation": "0012"}, ("lift", "moment", "fourier", "angle_of_attack", "ideal")),
                ("wing", {"tip_twist_deg": 0.0}, ("lift", "circulation"))):
            up, down = (answer(f"/api/v1/{route}", {**stated, "angle_of_attack_deg": angle})["data"] for angle in (5.0, -5.0))
            up.pop("sweep"), down.pop("sweep"), up.pop("cp", None), down.pop("cp", None)
            below = dict(numbers(down))
            for path, value in numbers(up):
                sign = -1.0 if any(word in path for word in odd) and "slope" not in path else 1.0
                self.assertAlmostEqual(value, sign * below[path], places=9, msg=path)

    def test_the_order_of_the_streams_does_not_matter(self) -> None:
        streams = EXAMPLES["/api/v1/combustion"]["streams"]
        one, other = (answer("/api/v1/combustion", {"pressure_pa": 101325, "streams": order})["data"] for order in (streams, streams[::-1]))
        temperatures = [next(value for path, value in numbers(data) if path.endswith("temperature_k") and value > 1000.0) for data in (one, other)]
        self.same(*temperatures, 1e-10)


if __name__ == "__main__":
    unittest.main()
