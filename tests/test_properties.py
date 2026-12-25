"""Statements that hold for every input, tried on inputs that nobody chose.

Hypothesis draws the inputs and, when a statement fails, reduces them to the simplest case that still fails. A
pull request always tries the same inputs, and the nightly run (``HYPOTHESIS_PROFILE=nightly``) draws new ones.
A counterexample that is found becomes a fixed ``@example`` here.
"""

from __future__ import annotations

import json
import math
import unittest
from decimal import Decimal
from fractions import Fraction

from hypothesis import assume, example, given, settings
from hypothesis import strategies as st

from rocket_propulsion.api.chain import run_chain
from rocket_propulsion.compressible import (
    calculate_isentropic,
    calculate_normal_shock,
    mach_from_isentropic,
)
from rocket_propulsion.core import linalg
from rocket_propulsion.core.equality import differences, same
from rocket_propulsion.core.errors import DomainError, RocketPropulsionError
from rocket_propulsion.core.records import canonical_json, digest
from rocket_propulsion.core.units import UNIT_REGISTRY, from_si, to_si
from rocket_propulsion.core.validation import integer, real, real_tuple
from rocket_propulsion.design import size_thrust_chamber
from rocket_propulsion.thermochemistry import (
    EquilibriumProblem,
    LocalEquilibriumProvider,
    get_propellant_pair,
    reactants_for_mass_ratio,
)
from rocket_propulsion.thermodynamics.real_fluids import reference_fluid

ANYTHING = st.one_of(st.none(), st.booleans(), st.integers(), st.floats(), st.fractions(), st.decimals(), st.text(max_size=5),
                     st.complex_numbers(), st.binary(max_size=5), st.lists(st.integers(), max_size=2))
FINITE = st.floats(allow_nan=False, allow_infinity=False)
JSON = st.recursive(st.none() | st.booleans() | st.integers(-10**20, 10**20) | FINITE | st.text(max_size=8),
                    lambda inner: st.lists(inner, max_size=4) | st.dictionaries(st.text(max_size=6), inner, max_size=4), max_leaves=12)
GAMMA = st.floats(1.05, 1.67)
#: Inputs for calculations that take about half a second each.
FEW = max(8, settings().max_examples // 10)
ENGINES = st.fixed_dictionaries({
    "propellant_pair": st.sampled_from(["LOX_CH4", "LOX_LH2"]), "vacuum_thrust_n": st.floats(1e3, 3e5),
    "chamber_pressure_pa": st.floats(5e5, 2.5e7), "oxidizer_fuel_ratio": st.floats(2.0, 6.0), "area_ratio": st.floats(3.0, 120.0),
    "characteristic_velocity_efficiency": st.floats(0.85, 1.0), "thrust_coefficient_efficiency": st.floats(0.9, 1.0),
    "characteristic_length_m": st.floats(0.7, 2.0), "contraction_ratio": st.floats(1.6, 4.0),
    "convergent_half_angle_deg": st.floats(15.0, 45.0), "element_count": st.integers(1, 600),
    "oxidizer_temperature_k": st.floats(70.0, 300.0), "fuel_temperature_k": st.floats(95.0, 400.0)})


class Numbers(unittest.TestCase):
    @given(ANYTHING)
    @example(10**400)
    @example(Fraction(1, 10**400))
    @example(True)
    def test_a_number_is_taken_exactly_rounded_or_refused(self, value: object) -> None:
        try:
            taken = real(value, "value")
        except DomainError as error:
            self.assertEqual(error.field, "value")
            return
        self.assertIs(type(taken), float)
        self.assertTrue(math.isfinite(taken))
        self.assertNotIsInstance(value, (bool, str, bytes, complex, Decimal))
        self.assertEqual(taken, float(value))  # type: ignore[arg-type]

    @given(ANYTHING)
    def test_a_count_is_an_integer_or_refused(self, value: object) -> None:
        try:
            self.assertEqual(integer(value, "value"), value)
        except DomainError:
            self.assertFalse(isinstance(value, int) and not isinstance(value, bool))

    @given(st.lists(ANYTHING, max_size=4))
    def test_a_list_is_as_good_as_its_worst_entry(self, values: list[object]) -> None:
        def taken(value: object) -> bool:
            try:
                real(value, "value")
            except DomainError:
                return False
            return True

        try:
            self.assertEqual(real_tuple(values, "values"), tuple(real(value, "value") for value in values))
        except DomainError:
            self.assertFalse(all(map(taken, values)))

    @given(st.sampled_from(sorted(UNIT_REGISTRY)), st.floats(-1e200, 1e200))
    def test_units_there_and_back(self, unit: str, value: float) -> None:
        try:
            there = to_si(value, unit)
        except DomainError:
            return
        self.assertTrue(math.isclose(from_si(there, unit), value, rel_tol=1e-12, abs_tol=1e-9))


class Records(unittest.TestCase):
    @given(JSON)
    @example(5.689964885347515e16)  # ECMAScript pads the shortest digits with zeros, so the whole number read back is another one
    def test_the_text_of_a_record_reads_back(self, value: object) -> None:
        self.assertEqual(json.loads(canonical_json(value), parse_int=float), _with_floats(value))

    @given(st.dictionaries(st.text(max_size=6), JSON, max_size=5), st.randoms(use_true_random=False))
    def test_the_order_of_names_does_not_matter(self, value: dict[str, object], order: object) -> None:
        names = list(value)
        order.shuffle(names)  # type: ignore[attr-defined]
        self.assertEqual(digest(value), digest({name: value[name] for name in names}))

    @given(st.lists(FINITE, min_size=1, max_size=6), st.integers(0, 5), st.floats(2e-12, 1.0))
    def test_a_difference_is_found_wherever_it_is(self, values: list[float], place: int, share: float) -> None:
        place %= len(values)
        changed = list(values)
        changed[place] *= 1.0 + share
        assume(math.isfinite(changed[place]) and abs(values[place]) > 1e-300)
        found = differences(values, changed, "rounding")
        self.assertEqual([item.path for item in found], [f"/{place}"])
        self.assertTrue(same(values, values, "bitwise"))


def _with_floats(value: object) -> object:
    """The value as a reader sees it that knows double precision only."""
    if isinstance(value, dict):
        return {key: _with_floats(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_with_floats(item) for item in value]
    return float(value) if isinstance(value, int) and not isinstance(value, bool) else value


class LinearSystems(unittest.TestCase):
    @given(st.integers(1, 6).flatmap(lambda n: st.tuples(
        st.lists(st.lists(st.integers(-9, 9), min_size=n, max_size=n), min_size=n, max_size=n),
        st.lists(st.integers(-9, 9), min_size=n, max_size=n))))
    def test_a_solution_solves_and_a_refusal_is_deserved(self, system: tuple[list[list[int]], list[int]]) -> None:
        matrix, wanted = [[float(x) for x in row] for row in system[0]], [float(x) for x in system[1]]
        right = [math.fsum(a * x for a, x in zip(row, wanted, strict=True)) for row in matrix]
        factors = linalg.factor(matrix)
        if factors is None:
            self.assertGreater(1.0 / max(1e-300, abs(_determinant(system[0]))), 1.0 - 1e-9)  # integers: singular is 0
            return
        condition = factors.condition()
        self.assertGreaterEqual(condition, 1.0 - 1e-12)
        found = linalg.solve(matrix, right)
        scale = max(1.0, *(abs(x) for x in wanted))
        self.assertLess(max(abs(a - b) for a, b in zip(found, wanted, strict=True)), 1e-13 * condition * scale)

    @given(st.lists(st.lists(st.floats(-1e3, 1e3), min_size=3, max_size=3), min_size=3, max_size=5))
    def test_singular_values_keep_the_sum_of_squares(self, matrix: list[list[float]]) -> None:
        found = linalg.singular_values(matrix).values
        self.assertEqual(sorted(found, reverse=True), list(found))
        squares = math.fsum(x * x for row in matrix for x in row)
        self.assertTrue(math.isclose(math.fsum(x * x for x in found), squares, rel_tol=1e-10, abs_tol=1e-200))


def _determinant(rows: list[list[int]]) -> int:
    if len(rows) == 1:
        return rows[0][0]
    return sum((-1) ** column * rows[0][column] * _determinant([row[:column] + row[column + 1:] for row in rows[1:]])
               for column in range(len(rows)))


class Gas(unittest.TestCase):
    @given(st.floats(1e-3, 30.0), GAMMA)
    def test_the_state_of_a_flow(self, mach: float, gamma: float) -> None:
        state = calculate_isentropic(mach, gamma)
        ratios = (state.pressure_total_ratio, state.density_total_ratio, state.temperature_total_ratio)
        self.assertTrue(0.0 < ratios[0] <= ratios[1] <= ratios[2] <= 1.0)
        self.assertTrue(math.isclose(ratios[0], ratios[1] * ratios[2], rel_tol=1e-13))
        self.assertGreaterEqual(state.area_critical_ratio, 1.0)
        kind = "area_ratio_subsonic" if mach < 1.0 else "area_ratio_supersonic"
        if abs(mach - 1.0) > 1e-3:
            self.assertTrue(math.isclose(mach_from_isentropic(kind, state.area_critical_ratio, gamma), mach, rel_tol=1e-9))

    @given(st.floats(1.0, 30.0, exclude_min=True), GAMMA)
    def test_a_shock_keeps_the_total_enthalpy_and_loses_total_pressure(self, mach: float, gamma: float) -> None:
        shock = calculate_normal_shock(mach, gamma)
        before, behind = calculate_isentropic(mach, gamma), calculate_isentropic(shock.downstream_mach, gamma)
        self.assertTrue(shock.downstream_mach <= 1.0 <= shock.pressure_ratio)
        self.assertLessEqual(shock.stagnation_pressure_ratio, 1.0)
        self.assertTrue(math.isclose(shock.temperature_ratio, before.temperature_total_ratio**-1 * behind.temperature_total_ratio, rel_tol=1e-12))
        self.assertTrue(math.isclose(shock.pressure_ratio, shock.density_ratio * shock.temperature_ratio, rel_tol=1e-12))
        # mass: density times velocity is the same on both sides
        self.assertTrue(math.isclose(shock.density_ratio * shock.downstream_mach * math.sqrt(shock.temperature_ratio), mach, rel_tol=1e-12))


class Fluids(unittest.TestCase):
    @given(st.sampled_from(["oxygen", "nitrogen", "methane", "parahydrogen"]), st.floats(0.55, 4.0), st.floats(1e-3, 8.0))
    def test_a_state_is_stable_and_found_from_both_sides(self, name: str, temperature: float, pressure: float) -> None:
        fluid = reference_fluid(name)
        try:
            state = fluid.state_tp(temperature * fluid.model.t_crit_k, pressure * fluid.model.p_crit_pa)
        except RocketPropulsionError:
            return  # outside the range of the equation of state, or on the saturation line
        self.assertGreater(state.dp_drho_t_pa_m3_kg, 0.0)
        self.assertTrue(state.cp_j_kg_k > state.cv_j_kg_k > 0.0)
        self.assertGreater(state.speed_of_sound_m_s, 0.0)
        # c^2 = (dp/drho)_T cp/cv, and cp - cv from the two pressure derivatives
        self.assertTrue(math.isclose(state.speed_of_sound_m_s**2, state.dp_drho_t_pa_m3_kg * state.cp_j_kg_k / state.cv_j_kg_k, rel_tol=1e-9))
        again = fluid.state_rho_t(state.density_kg_m3, state.temperature_k)
        self.assertTrue(math.isclose(again.pressure_pa, state.pressure_pa, rel_tol=1e-7))
        self.assertTrue(math.isclose(again.enthalpy_j_kg, state.enthalpy_j_kg, rel_tol=1e-9, abs_tol=1e-3))


class Combustion(unittest.TestCase):
    @given(st.sampled_from(["LOX_LH2", "LOX_CH4", "LOX_RP1"]), st.floats(0.35, 1.6), st.floats(1e5, 3e7), st.booleans())
    def test_burned_gas(self, pair: str, richness: float, pressure: float, swapped: bool) -> None:
        chosen = get_propellant_pair(pair)
        reactants = reactants_for_mass_ratio(chosen, richness * chosen.reference_oxidizer_fuel_ratio)
        solver = LocalEquilibriumProvider()
        found = solver.solve(EquilibriumProblem.hp(reactants, pressure_pa=pressure))
        self.assertTrue(math.isclose(math.fsum(item.mole_fraction for item in found.species), 1.0, rel_tol=1e-12))
        self.assertTrue(all(item.moles >= 0.0 for item in found.species))
        self.assertLess(found.residuals.maximum_element_relative, 1e-9)
        self.assertTrue(1000.0 < found.temperature_k < 4500.0)
        # Order and size of the mixture do not matter.
        order = dict(reversed(reactants.items())) if swapped else reactants
        other = solver.solve(EquilibriumProblem.hp({name: 3.0 * moles for name, moles in order.items()}, pressure_pa=pressure))
        self.assertTrue(math.isclose(other.temperature_k, found.temperature_k, rel_tol=1e-9))
        self.assertTrue(math.isclose(other.total_mass_kg, 3.0 * found.total_mass_kg, rel_tol=1e-12))


class ThrustChambers(unittest.TestCase):
    @given(st.floats(1e2, 1e7), st.floats(2e5, 3e7), st.floats(0.5, 8.0), st.floats(1000.0, 2600.0), st.floats(1.2, 1.95),
           st.floats(0.8, 1.0), st.floats(0.8, 1.0), st.floats(1.5, 12.0), st.floats(0.3, 4.0), st.floats(10.0, 60.0), st.floats(0.1, 50.0))
    def test_flows_and_volume_close(self, thrust: float, pressure: float, ratio: float, velocity: float, coefficient: float, combustion: float,
                                    nozzle: float, contraction: float, length: float, angle: float, factor: float) -> None:
        def engine(vacuum_thrust_n: float) -> object:
            return size_thrust_chamber(
                vacuum_thrust_n=vacuum_thrust_n, chamber_pressure_pa=pressure, oxidizer_fuel_ratio=ratio, characteristic_velocity_m_s=velocity,
                vacuum_specific_impulse_s=velocity * coefficient / 9.80665, characteristic_velocity_efficiency=combustion,
                thrust_coefficient_efficiency=nozzle, contraction_ratio=contraction, characteristic_length_m=length,
                convergent_half_angle_deg=angle)

        try:
            one = engine(thrust)
        except DomainError:
            return  # the convergent does not fit into the volume
        shape = one.geometry
        self.assertTrue(math.isclose(one.oxidizer_flow_kg_s + one.fuel_flow_kg_s, one.mass_flow_kg_s, rel_tol=1e-13))
        self.assertTrue(math.isclose(one.oxidizer_flow_kg_s, ratio * one.fuel_flow_kg_s, rel_tol=1e-12))
        self.assertTrue(math.isclose(one.mass_flow_kg_s * one.characteristic_velocity_m_s, pressure * shape.throat_area_m2, rel_tol=1e-12))
        self.assertTrue(math.isclose(shape.chamber_volume_m3, length * shape.throat_area_m2, rel_tol=1e-9))
        self.assertTrue(math.isclose(engine(factor * thrust).mass_flow_kg_s, factor * one.mass_flow_kg_s, rel_tol=1e-12)
                        if _fits(engine, factor * thrust) else True)


class Chains(unittest.TestCase):
    @settings(max_examples=FEW)
    @given(ENGINES, st.floats(0.05, 0.4), st.floats(0.6, 0.9), st.floats(0.01, 0.2))
    def test_an_engine_runs_through_or_is_refused_by_name(self, engine: dict[str, object], drop: float, coefficient: float, length: float) -> None:
        holes = {"pressure_drop_pa": drop * engine["chamber_pressure_pa"], "discharge_coefficient": coefficient}  # type: ignore[operator]
        try:
            found = run_chain({"design-thrust-chamber": engine, "design-injector-orifice": holes, "injection-passage": {"passage_length_m": length},
                               "propellant-vaporization": {}, "acoustics-chamber-modes": {}})
        except RocketPropulsionError as error:
            self.assertNotIn(error.code, ("missing_field", "internal_error"))
            return
        json.dumps({name: item.outputs for name, item in found.items()}, allow_nan=False)
        sized, taken = found["design-injector-orifice"].outputs["holes"], found["design-injector-orifice"].inputs
        speed = math.sqrt(2.0 * taken["pressure_drop_pa"] / taken["density_kg_m3"])
        flow = taken["hole_count"] * coefficient * math.pi / 4.0 * sized["hole_diameter_m"] ** 2 * taken["density_kg_m3"] * speed
        self.assertTrue(math.isclose(flow, taken["mass_flow_kg_s"], rel_tol=1e-9))
        frequencies = [mode["frequency_hz"] for mode in found["acoustics-chamber-modes"].outputs["modes"]]
        self.assertEqual(frequencies, sorted(frequencies))
        self.assertTrue(all(frequency > 0.0 for frequency in frequencies))


def _fits(engine: object, thrust: float) -> bool:
    try:
        engine(thrust)  # type: ignore[operator]
    except DomainError:
        return False
    return True


if __name__ == "__main__":
    unittest.main()
