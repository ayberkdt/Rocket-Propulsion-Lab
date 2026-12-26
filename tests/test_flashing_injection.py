"""Flashing injection: equation of state, choking, limits of the three models and an experiment."""

from __future__ import annotations

import json
import math
import unittest
from pathlib import Path

import pytest

from rocket_propulsion.core.errors import DomainError, RocketPropulsionError
from rocket_propulsion.injection.flashing import FlashingInjector
from rocket_propulsion.injection.nitrous_oxide import nitrous_oxide, nitrous_oxide_model
from rocket_propulsion.thermochemistry import get_species
from rocket_propulsion.thermodynamics.real_fluids import reference_fluid

DATA = json.loads((Path(__file__).parent / "reference_data" / "injector_chamber_acoustics.json").read_text("utf-8"))

try:
    from CoolProp.CoolProp import PropsSI
except ImportError:  # optional extra "water-equilibrium"
    PropsSI = None

#: CoolProp 8.1.0, fluid NitrousOxide: T, saturation pressure, liquid and vapor density.
SATURATION = (
    (185.0, 103254.19832675008, 1229.5163197858715, 3.0367),
    (250.0, 1634118.157448788, 1010.9001016371202, 43.68),
    (300.0, 5887436.80455763, 724.7012851445369, 226.9),
)


class NitrousOxide(unittest.TestCase):
    def test_saturation_values_of_the_source_file(self) -> None:
        fluid = nitrous_oxide()
        for temperature, pressure, liquid, _ in SATURATION:
            state = fluid.saturation_t(temperature)
            with self.subTest(T=temperature):
                self.assertAlmostEqual(state.pressure_pa / pressure, 1.0, places=11)
                self.assertAlmostEqual(state.liquid.density_kg_m3 / liquid, 1.0, places=11)

    def test_critical_point(self) -> None:
        """The critical isotherm is flat at the reducing state, to the accuracy of a short equation."""
        fluid, model = nitrous_oxide(), nitrous_oxide_model()
        density = model.rho_reduce_mol_m3 * model.molar_mass_kg_mol
        state = fluid.state_rho_t(density, model.t_crit_k + 0.01)
        self.assertAlmostEqual(state.pressure_pa / model.p_crit_pa, 1.0, delta=1e-3)
        self.assertLess(abs(state.dp_drho_t_pa_m3_kg), 1e-3 * model.p_crit_pa / density)

    def test_ideal_heat_capacity_agrees_with_the_nasa_polynomials(self) -> None:
        """The two sources are independent: Lemmon and Span 2006, NASA Glenn coefficients."""
        fluid, species, molar_mass = nitrous_oxide(), get_species("N2O"), nitrous_oxide_model().molar_mass_kg_mol
        for temperature in (300.0, 400.0, 500.0):
            ideal = fluid.state_tp(temperature, 1.0).cp_j_kg_k * molar_mass
            with self.subTest(T=temperature):
                self.assertAlmostEqual(ideal / species.properties(temperature).cp_molar_j_mol_k, 1.0, delta=2e-3)

    @unittest.skipIf(PropsSI is None, "CoolProp is not installed")
    def test_against_coolprop(self) -> None:
        fluid = nitrous_oxide()
        for temperature in (183.0, 190.0, 203.0, 206.0, 240.0, 290.0, 308.0):
            state = fluid.saturation_t(temperature)
            for ours, key, quality in ((state.pressure_pa, "P", 0), (state.liquid.density_kg_m3, "D", 0),
                                       (state.vapor.density_kg_m3, "D", 1), (state.liquid.speed_of_sound_m_s, "A", 0),
                                       (state.vapor.cp_j_kg_k, "C", 1)):
                reference = PropsSI(key, "T", temperature, "Q", quality, "NitrousOxide")
                with self.subTest(T=temperature, key=key):
                    self.assertLess(abs(ours / reference - 1.0), 1e-9)
        for temperature, pressure in ((200.0, 4e7), (280.0, 6e6), (320.0, 7.5e6), (400.0, 3e7), (500.0, 1e5)):
            state = fluid.state_tp(temperature, pressure)
            for ours, key in ((state.density_kg_m3, "D"), (state.cp_j_kg_k, "C"), (state.speed_of_sound_m_s, "A")):
                reference = PropsSI(key, "T", temperature, "P", pressure, "NitrousOxide")
                self.assertLess(abs(ours / reference - 1.0), 1e-11)


def nitrous(pressure: float = 45e5, temperature: float | None = None, coefficient: float = 0.9) -> FlashingInjector:
    return FlashingInjector(nitrous_oxide(), upstream_pressure_pa=pressure, upstream_temperature_k=temperature,
                            area_m2=0.25 * math.pi * 0.0015 ** 2, discharge_coefficient=coefficient)


class Expansion(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.injection_flashing#choking", scope={"case": {"set": ["largest flux of the mixture"]}}, oracle={"kind": "hand_derivation", "revision": "sound speed of the mixture"})
    def test_choking_condition(self) -> None:
        """At the largest flux the velocity equals the equilibrium sound speed of the mixture."""
        injector = nitrous()
        critical = injector.critical
        fluid = injector.fluid

        def mixture(pressure: float) -> tuple[float, float]:
            state = fluid.saturation_p(pressure)
            x = (injector._entropy - state.liquid.entropy_j_kg_k) / (
                state.vapor.entropy_j_kg_k - state.liquid.entropy_j_kg_k)
            volume = (1 - x) / state.liquid.density_kg_m3 + x / state.vapor.density_kg_m3
            return 1.0 / volume, state.liquid.enthalpy_j_kg + x * state.enthalpy_of_vaporization_j_kg

        step = 1e-4 * critical.pressure_pa
        (rho_up, _), (rho_down, _) = mixture(critical.pressure_pa + step), mixture(critical.pressure_pa - step)
        rho, enthalpy = mixture(critical.pressure_pa)
        sound = math.sqrt(2.0 * step / (rho_up - rho_down))
        speed = math.sqrt(2.0 * (injector._enthalpy - enthalpy))
        self.assertAlmostEqual(speed / sound, 1.0, places=4)
        self.assertAlmostEqual(rho * speed / critical.mass_flux_kg_m2_s, 1.0, places=9)

    def test_flux_is_largest_at_the_critical_pressure(self) -> None:
        injector = nitrous()
        best = injector.critical.mass_flux_kg_m2_s
        for factor in (1.02, 1.1, 1.3):
            self.assertLess(injector.flow(factor * injector.critical.pressure_pa).equilibrium_flux_kg_m2_s, best)
        for factor in (0.9, 0.3):
            flow = injector.flow(factor * injector.critical.pressure_pa)
            self.assertEqual(flow.equilibrium_flux_kg_m2_s, best)
            self.assertTrue(flow.choked)
            self.assertIn("choked_equilibrium", [warning.code for warning in flow.warnings])

    def test_strong_subcooling_chokes_at_the_first_vapor(self) -> None:
        injector = nitrous(60e5, 273.0)
        self.assertEqual(injector.critical.vapor_quality, 0.0)
        self.assertEqual(injector.critical.pressure_pa, injector.critical.flash_pressure_pa)
        self.assertLess(injector.critical.pressure_pa, injector.vapor_pressure_pa)
        # Bernoulli to the flash pressure, corrected for the small compressibility of the liquid.
        bernoulli = math.sqrt(2.0 * injector.density_kg_m3 * (60e5 - injector.critical.pressure_pa))
        self.assertAlmostEqual(injector.critical.mass_flux_kg_m2_s / bernoulli, 1.0, delta=0.01)

    def test_other_propellants(self) -> None:
        for name, pressure, temperature in (("oxygen", 20e5, 95.0), ("nitrogen", 5e5, None), ("methane", 30e5, 150.0)):
            injector = FlashingInjector(reference_fluid(name), upstream_pressure_pa=pressure,
                                        upstream_temperature_k=temperature, area_m2=1e-6, discharge_coefficient=0.8)
            flow = injector.flow(0.5 * injector.vapor_pressure_pa)
            with self.subTest(fluid=name):
                self.assertLess(flow.equilibrium_flux_kg_m2_s, flow.nonequilibrium_flux_kg_m2_s)
                self.assertLess(flow.nonequilibrium_flux_kg_m2_s, flow.incompressible_flux_kg_m2_s)


class Models(unittest.TestCase):
    def test_no_flashing_above_the_vapor_pressure(self) -> None:
        injector = nitrous(60e5, 273.0)
        flow = injector.flow(40e5)
        self.assertIsNone(flow.nonequilibrium_parameter)
        self.assertEqual(flow.nonequilibrium_flux_kg_m2_s, flow.incompressible_flux_kg_m2_s)
        self.assertAlmostEqual(flow.incompressible_flux_kg_m2_s,
                               math.sqrt(2.0 * injector.density_kg_m3 * 20e5), places=8)
        self.assertAlmostEqual(flow.chamber_pressure_sensitivity, 40.0 / (2.0 * 20.0), places=12)

    def test_saturated_inlet_weights_both_models_equally(self) -> None:
        flow = nitrous().flow(38e5)
        self.assertEqual(flow.nonequilibrium_parameter, 1.0)
        self.assertAlmostEqual(flow.nonequilibrium_flux_kg_m2_s, 0.5 * (
            flow.incompressible_flux_kg_m2_s + flow.equilibrium_flux_kg_m2_s), places=9)

    def test_sensitivity_is_the_derivative(self) -> None:
        for injector, pressures in ((nitrous(), (42e5, 35e5, 20e5)), (nitrous(60e5, 273.0), (45e5, 30e5, 20e5))):
            for pressure in pressures:
                h = 200.0
                up, down = injector.flow(pressure + h), injector.flow(pressure - h)
                here = injector.flow(pressure)
                numeric = -pressure * (up.nonequilibrium_flow_kg_s - down.nonequilibrium_flow_kg_s) / (
                    2.0 * h * here.nonequilibrium_flow_kg_s)
                with self.subTest(pressure=pressure):
                    self.assertAlmostEqual(here.chamber_pressure_sensitivity / numeric, 1.0, places=4)
                    equilibrium = -pressure * (up.equilibrium_flow_kg_s - down.equilibrium_flow_kg_s) / (
                        2.0 * h * here.equilibrium_flow_kg_s)
                    self.assertAlmostEqual(here.equilibrium_pressure_sensitivity, equilibrium, places=4)
                    if here.choked:
                        self.assertEqual(here.equilibrium_pressure_sensitivity, 0.0)


class Curve(unittest.TestCase):
    def test_curve_agrees_with_single_points(self) -> None:
        for injector, lowest in ((nitrous(), 10e5), (nitrous(60e5, 285.0), 20e5), (nitrous(60e5, 273.0), 10e5)):
            curve = injector.curve(minimum_pressure_pa=lowest, points=8)
            pressures = [point.chamber_pressure_pa for point in curve]
            self.assertEqual(pressures, sorted(pressures, reverse=True))
            self.assertAlmostEqual(pressures[-1] / lowest, 1.0, places=12)
            for point in curve[::5]:
                flow = injector.flow(point.chamber_pressure_pa)
                with self.subTest(pressure=point.chamber_pressure_pa):
                    self.assertAlmostEqual(point.equilibrium_flux_kg_m2_s / flow.equilibrium_flux_kg_m2_s, 1.0, places=7)
                    self.assertAlmostEqual(point.nonequilibrium_flux_kg_m2_s / flow.nonequilibrium_flux_kg_m2_s, 1.0,
                                           places=7)

    def test_curve_can_end_before_choking(self) -> None:
        curve = nitrous().curve(minimum_pressure_pa=40e5, points=20)
        self.assertGreaterEqual(curve[-1].chamber_pressure_pa, 40e5 * (1.0 - 1e-9))
        self.assertGreater(len(curve), 3)


class Experiment(unittest.TestCase):
    """Single 1.5 mm hole, nitrous oxide near 45 bar (Aerospace 2021, 8(11), 317)."""

    def setUp(self) -> None:
        self.case = DATA["nitrous_oxide_2021"]
        self.injector = FlashingInjector(
            nitrous_oxide(), upstream_pressure_pa=self.case["upstream_pressure_pa"],
            area_m2=0.25 * math.pi * self.case["orifice_diameter_m"] ** 2,
            discharge_coefficient=self.case["water_discharge_coefficient"])

    @pytest.mark.ykn_claim("rpl.injection_flashing#choking", scope={"case": {"set": ["published test with nitrous oxide"]}}, oracle={"kind": "experimental", "revision": "one test with nitrous oxide"})
    def test_critical_flow_within_the_measured_uncertainty(self) -> None:
        flow = self.injector.flow(10e5).equilibrium_flow_kg_s
        self.assertLess(abs(flow - self.case["critical_mass_flow_kg_s"]),
                        self.case["critical_mass_flow_uncertainty_kg_s"])

    def test_nonequilibrium_flow_is_an_upper_estimate(self) -> None:
        """A flow that rises with the drop cannot exceed the critical one before it is reached."""
        measured = self.case["critical_mass_flow_kg_s"]
        supply = self.case["upstream_pressure_pa"]
        self.assertLess(self.injector.flow(supply - 6.0e5).nonequilibrium_flow_kg_s, measured)
        self.assertGreater(self.injector.flow(supply - 6.6e5).nonequilibrium_flow_kg_s, measured)
        at_critical = self.injector.flow(supply - self.case["critical_pressure_drop_pa"])
        self.assertAlmostEqual(at_critical.nonequilibrium_flow_kg_s / measured, 1.40, delta=0.01)

    def test_critical_pressure_drop_is_underpredicted(self) -> None:
        """Known deficiency, stated in the module: 12.2 bar computed, 17.0 bar measured."""
        drop = self.case["upstream_pressure_pa"] - self.injector.critical.pressure_pa
        measured = self.case["critical_pressure_drop_pa"]
        self.assertLess(drop, measured - self.case["critical_pressure_drop_uncertainty_pa"])
        self.assertAlmostEqual(drop / measured, 0.72, delta=0.02)


class Validation(unittest.TestCase):
    def test_bad_inputs(self) -> None:
        with self.assertRaises(DomainError) as caught:
            nitrous(30e5, 290.0)
        self.assertEqual(caught.exception.code, "vapor_inlet")
        injector = nitrous()
        cases = (
            lambda: nitrous(7.24e6), lambda: nitrous(60e5, 309.4), lambda: nitrous(coefficient=1.2),
            lambda: nitrous(-1.0), lambda: injector.flow(45e5), lambda: injector.flow(0.0),
            lambda: FlashingInjector("N2O", upstream_pressure_pa=45e5, area_m2=1e-6, discharge_coefficient=0.9),
            lambda: FlashingInjector(nitrous_oxide(), upstream_pressure_pa=45e5, area_m2=0.0,
                                     discharge_coefficient=0.9),
        )
        for index, call in enumerate(cases):
            with self.subTest(case=index), self.assertRaises(RocketPropulsionError):
                call()


if __name__ == "__main__":
    unittest.main()
