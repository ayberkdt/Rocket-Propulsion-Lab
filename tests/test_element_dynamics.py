"""Injector passages: closed-form resonances, matched inlet, energy balance and the BKD measurements."""

from __future__ import annotations

import cmath
import json
import math
import unittest
from dataclasses import replace
from pathlib import Path

from rocket_propulsion.acoustics.absorbers import AbsorberRing, CavityGas, HelmholtzResonator
from rocket_propulsion.acoustics.chamber_modes import (
    AcousticChamber,
    ChamberMode,
    CombustionPlane,
    chamber_modes,
)
from rocket_propulsion.acoustics.combustion_response import InjectionCoupledResponse
from rocket_propulsion.acoustics.contour_roots import Rectangle, zeros_in_rectangle
from rocket_propulsion.acoustics.nozzle_admittance import conical_convergent
from rocket_propulsion.core.errors import DomainError, RocketPropulsionError
from rocket_propulsion.injection.element_dynamics import (
    InjectorPassage,
    matched_pressure_drop,
    orifice_stream,
    passage_modes,
    swirl_stream,
)
from rocket_propulsion.injection.orifice_regimes import (
    OrificeLiquid,
    PlainOrifice,
    plain_orifice_flow,
)
from rocket_propulsion.injection.swirl import design_swirl_injector
from rocket_propulsion.thermodynamics.real_fluids import reference_fluid

DATA = json.loads((Path(__file__).parent / "reference_data" / "injector_chamber_acoustics.json").read_text("utf-8"))
POST = InjectorPassage(count=42, length_m=0.068, area_m2=0.25 * math.pi * 0.0036 ** 2, end_correction_m=0.0,
                       density_kg_m3=1000.0, sound_speed_m_s=750.0, mass_flow_kg_s=5.0,
                       inlet_pressure_drop_pa=1.0e6)
ENGINE = {"total_mass_flow_kg_s": 6.0, "chamber_pressure_pa": 7.76e6}


class Resonances(unittest.TestCase):
    def test_modes_are_the_poles_of_the_admittance(self) -> None:
        inertial = replace(POST, inlet_inertia_length_m=0.004, inlet_area_m2=2e-6, exit_pressure_drop_pa=2e5)
        for passage in (POST, replace(POST, inlet_pressure_drop_pa=2.0e7), inertial):
            for mode in passage_modes(passage, 4):
                s = complex(mode.growth_rate_s, 2.0 * math.pi * mode.frequency_hz)
                near = abs(passage.admittance(s * (1.0 + 1e-7), **ENGINE))
                far = abs(passage.admittance(s * (1.0 + 1e-3), **ENGINE))
                with self.subTest(inlet=mode.inlet, frequency=mode.frequency_hz):
                    self.assertAlmostEqual(near / far, 1e4, delta=300.0)  # a simple pole
                    self.assertLess(mode.growth_rate_s, 0.0)

    def test_open_and_closed_inlets(self) -> None:
        """``n c/(2 L)`` below the matched drop, ``(2 n - 1) c/(4 L)`` above it."""
        base = 750.0 / (2.0 * 0.068)
        for factor, inlet, shift in ((0.0, "open", 0.0), (0.3, "open", 0.0), (5.0, "closed", 0.5)):
            passage = replace(POST, inlet_pressure_drop_pa=factor * matched_pressure_drop(POST))
            for n, mode in enumerate(passage_modes(passage, 3), 1):
                self.assertEqual(mode.inlet, inlet)
                self.assertAlmostEqual(mode.frequency_hz / base, n - shift, places=11)
        self.assertEqual(passage_modes(replace(POST, inlet_pressure_drop_pa=0.0), 1)[0].growth_rate_s, 0.0)

    def test_matched_inlet_absorbs_every_wave(self) -> None:
        """At ``dp = rho u c/2`` the admittance is that of an endless passage at every frequency."""
        matched = replace(POST, inlet_pressure_drop_pa=matched_pressure_drop(POST))
        self.assertAlmostEqual(matched.inlet_impedance_ratio, 1.0, places=14)
        endless = 5.0 / 6.0 * 7.76e6 / (1000.0 * POST.velocity_m_s * 750.0)  # (m_i/m) p_c/(rho u c)
        for frequency in (100.0, 2757.0, 5515.0, 9000.0):
            value = matched.admittance(2j * math.pi * frequency, **ENGINE)
            self.assertLess(abs(value - endless), 1e-12 * endless)
        with self.assertRaises(DomainError) as caught:
            passage_modes(matched, 1)
        self.assertEqual(caught.exception.code, "no_resonance")

    def test_decay_from_the_energy_lost_in_the_orifice(self) -> None:
        """For a weak orifice the decay is the resistance loss over twice the stored energy."""
        passage = replace(POST, inlet_pressure_drop_pa=0.01 * matched_pressure_drop(POST))
        mode = passage_modes(passage, 1)[0]
        # Velocity antinode of amplitude U at the inlet: loss R A U^2/2 with R = 2 dp/u, energy rho A L U^2/4.
        resistance = 2.0 * passage.inlet_pressure_drop_pa / passage.velocity_m_s
        self.assertAlmostEqual(-mode.growth_rate_s / (resistance / (passage.density_kg_m3 * passage.length_m)), 1.0,
                               places=4)


class Admittances(unittest.TestCase):
    def test_low_frequency_limit(self) -> None:
        """Slow oscillations see only the resistances: ``G = (m_i/m) p_c/(2 (dp_1 + dp_2))``."""
        passage = replace(POST, exit_pressure_drop_pa=5e5)
        value = passage.admittance(1e-3j, **ENGINE)
        self.assertAlmostEqual(value.real, 5.0 / 6.0 * 7.76e6 / (2.0 * 1.5e6), places=8)
        self.assertAlmostEqual(value.imag, 0.0, places=4)

    def test_passages_are_passive(self) -> None:
        """A steady oscillation never extracts energy from the passage: ``Re G >= 0``."""
        passage = replace(POST, inlet_inertia_length_m=0.004, inlet_area_m2=2e-6)
        for k in range(1, 300):
            self.assertGreaterEqual(passage.admittance(2j * math.pi * 61.0 * k, **ENGINE).real, 0.0)

    def test_orifice_admittance_follows_the_regime(self) -> None:
        water = OrificeLiquid(998.0, 1e-3, 2340.0)
        attached = plain_orifice_flow(PlainOrifice(1e-3, 4e-3), water, upstream_pressure_pa=6e6,
                                      chamber_pressure_pa=5e6)
        value = orifice_stream(chamber_pressure_sensitivity=attached.chamber_pressure_sensitivity, flow_share=0.7,
                               time_lag_s=0.0, inertia_time_s=1e-4).admittance(1000j)
        self.assertLess(abs(value - 0.7 * attached.chamber_pressure_sensitivity / (1.0 + 0.1j)), 1e-13)
        self.assertAlmostEqual(attached.chamber_pressure_sensitivity, 5.0 / 2.0, delta=0.01)
        cavitating = plain_orifice_flow(PlainOrifice(1e-3, 6e-3), water, upstream_pressure_pa=3e5,
                                        chamber_pressure_pa=1e5)
        self.assertEqual(cavitating.regime, "cavitating")
        quiet = orifice_stream(chamber_pressure_sensitivity=cavitating.chamber_pressure_sensitivity, flow_share=0.7,
                               time_lag_s=1e-4)
        self.assertEqual(quiet.admittance(1000j), 0j)

    def test_swirl_admittance(self) -> None:
        injector, flow = design_swirl_injector(
            mass_flow_kg_s=0.1, pressure_drop_pa=1e6, density_kg_m3=1000.0, viscosity_pa_s=1e-3,
            spray_half_angle_deg=40.0, inlet_count=4, inlet_arm_ratio=2.0, inlet_loss_coefficient=0.6,
            inlet_length_ratio=2.0, chamber_length_ratio=1.0, nozzle_length_ratio=0.5)
        stream = swirl_stream(injector, flow, pressure_drop_pa=1e6, chamber_pressure_pa=5e6, flow_share=0.7,
                              density_kg_m3=1000.0, inlet_loss_coefficient=0.6, transit_spread=0.05, time_lag_s=1e-4)
        self.assertAlmostEqual(stream.admittance(1e-4j).real, 0.7 * 5.0 * 0.5, places=6)
        # The denominator vanishes where the admittance grows without bound.
        window = Rectangle(-3000.0, 100.0, 2.0 * math.pi * 200.0, 2.0 * math.pi * 3000.0)
        resonances = zeros_in_rectangle(stream.denominator, window)
        self.assertGreater(len(resonances), 1)
        for zero in resonances:
            self.assertLess(zero.value.real, 0.0)
            self.assertGreater(abs(stream.admittance(zero.value * (1.0 + 1e-8))),
                               1e3 * abs(stream.admittance(zero.value * (1.0 + 1e-3))))


class InjectionCoupling(unittest.TestCase):
    """A passage tuned close to the first tangential mode (3523 Hz) of a chamber."""

    PASSAGE = InjectorPassage(count=200, length_m=750.0 / (2.0 * 3300.0), area_m2=1.2e-5, end_correction_m=0.0,
                              density_kg_m3=1100.0, sound_speed_m_s=750.0, mass_flow_kg_s=35.0,
                              inlet_pressure_drop_pa=1.0e6)

    def modes(self, passage: InjectorPassage | None, lag: float, window: float = 0.1,
              planes: int = 1, absorbers: tuple[AbsorberRing, ...] = ()) -> tuple[ChamberMode, ...]:
        contour = conical_convergent(throat_radius_m=0.1 / math.sqrt(3.0), contraction_ratio=3.0, half_angle_deg=30.0,
                                     throat_curvature_ratio=1.0, entrance_curvature_ratio=0.8)
        chamber = AcousticChamber(0.1, 0.3, 1200.0, 3.0, 1.2, contour, tuple(
            CombustionPlane(0.02 * k, 1.0 / planes) for k in range(planes)), absorbers)
        response = None
        if passage is not None:
            response = InjectionCoupledResponse((passage.stream(
                total_mass_flow_kg_s=50.0, chamber_pressure_pa=3.6e6, time_lag_s=lag),))
        return chamber_modes(chamber, tangential_order=1, minimum_frequency_hz=2800.0, maximum_frequency_hz=4200.0,
                             response=response, damping_window=window)

    def test_no_mode_is_lost_next_to_a_passage_resonance(self) -> None:
        """The pole of the admittance would lower the count of zeros by one and hide a mode.

        The narrow window excludes the pole (decay 1221 1/s); every mode it finds must also be
        in the wide one. At a lag of 0.2 ms the hidden mode was the least stable of all.
        """
        self.assertAlmostEqual(passage_modes(self.PASSAGE, 1)[0].growth_rate_s, -1220.6, delta=0.1)
        for planes in (1, 3):
            for lag in (0.0, 1e-4, 2e-4):
                narrow = self.modes(self.PASSAGE, lag, 0.02, planes)
                wide = self.modes(self.PASSAGE, lag, 0.1, planes)
                with self.subTest(planes=planes, lag=lag):
                    # 1T, 1T1L and the passage, which also resonates with two higher radial patterns.
                    self.assertEqual(len(wide), 5)
                    for mode in narrow:
                        self.assertTrue(any(abs(mode.frequency_hz - other.frequency_hz) < 1e-6
                                            and abs(mode.growth_rate_s - other.growth_rate_s) < 1e-5
                                            for other in wide))
        self.assertAlmostEqual(self.modes(self.PASSAGE, 2e-4)[0].frequency_hz, 3303.0, delta=0.1)

    def test_added_modes_do_not_shift_the_labels(self) -> None:
        self.assertEqual([mode.name for mode in self.modes(None, 0.0)], ["1T", "1T1L"])
        self.assertEqual([mode.name for mode in self.modes(self.PASSAGE, 2e-4)],
                         ["1T-a", "1T2R-inj", "1T1R-inj", "1T-b", "1T1L"])

    def test_two_formulations_find_the_same_modes(self) -> None:
        """A vanishing absorber couples the radial orders; without one they are solved one by one.

        Elements feel the pressure at the face only, so the passage adds one mode per radial
        pattern however many planes the propellant burns in.
        """
        tiny = AbsorberRing(HelmholtzResonator(1e-4, 0.012, 1e-7, 0.0, 1.5, CavityGas(6.0, 800.0, 1.2, 8e-5, 0.7)),
                            24, 0.006, 0.010)
        for planes in (1, 3, 6):
            for lag in (0.0, 2e-4):
                alone = self.modes(self.PASSAGE, lag, planes=planes)
                coupled = self.modes(self.PASSAGE, lag, planes=planes, absorbers=(tiny,))
                with self.subTest(planes=planes, lag=lag):
                    self.assertEqual(len(alone), 5)
                    self.assertEqual(len(coupled), 5)
                    for a, b in zip(alone, coupled):
                        self.assertAlmostEqual(a.frequency_hz, b.frequency_hz, delta=0.05)
                        self.assertAlmostEqual(a.growth_rate_s, b.growth_rate_s, delta=0.05)

    def test_the_budget_closes_for_patterns_that_die_out(self) -> None:
        """Such a pattern falls by ``exp(-kappa L)`` to the nozzle, and the rounding error of a march grows as much."""
        for planes in (1, 6):
            for mode in self.modes(self.PASSAGE, 2e-4, planes=planes):
                with self.subTest(planes=planes, mode=mode.name):
                    self.assertLess(abs(mode.budget.closure), 1e-9 * mode.frequency_hz)
                    if mode.name.endswith("-inj"):
                        self.assertLess(abs(mode.budget.nozzle), 1e-6)

    def test_resonant_passage_drives_and_matched_inlet_does_not(self) -> None:
        quiet = replace(self.PASSAGE, inlet_pressure_drop_pa=matched_pressure_drop(self.PASSAGE))
        lags = [k / 12.0 / 3500.0 for k in range(12)]
        bare = max(mode.growth_rate_s for mode in self.modes(None, 0.0))
        worst = max(mode.growth_rate_s for lag in lags for mode in self.modes(self.PASSAGE, lag))
        matched = max(mode.growth_rate_s for lag in lags for mode in self.modes(quiet, lag))
        self.assertLess(bare, 0.0)
        self.assertGreater(worst, 0.0)
        self.assertLess(matched, 0.5 * worst)


class BkdPostResonance(unittest.TestCase):
    """LOX posts of the DLR BKD chamber: 68 mm long, 115 K, 77.6 bar."""

    def test_post_frequencies(self) -> None:
        case = DATA["bkd_2021"]
        oxygen = reference_fluid("oxygen").state_tp(case["oxygen_temperature_k"], case["chamber_pressure_pa"])
        diameter = case["lox_post_diameter_m"]
        measured = (case["measured_post_1L_hz"], case["measured_post_2L_hz"])
        plain, corrected = [], []
        for end, results in ((0.0, plain), (2.0 * 0.85 * 0.5 * diameter, corrected)):
            passage = InjectorPassage(
                count=42, length_m=case["lox_post_length_m"], area_m2=0.25 * math.pi * diameter ** 2,
                end_correction_m=end, density_kg_m3=oxygen.density_kg_m3, sound_speed_m_s=oxygen.speed_of_sound_m_s,
                mass_flow_kg_s=5.0, inlet_pressure_drop_pa=0.0)
            results.extend(mode.frequency_hz for mode in passage_modes(passage, 2))
        for frequency, better, target in zip(plain, corrected, measured):
            self.assertLess(abs(frequency / target - 1.0), 0.11)
            self.assertLess(abs(better / target - 1.0), abs(frequency / target - 1.0))


class Validation(unittest.TestCase):
    def test_bad_inputs(self) -> None:
        cases = (
            lambda: replace(POST, count=0), lambda: replace(POST, length_m=0.0),
            lambda: replace(POST, inlet_inertia_length_m=0.01), lambda: replace(POST, exit_pressure_drop_pa=-1.0),
            lambda: POST.admittance(0j, **ENGINE), lambda: POST.admittance(complex("inf"), **ENGINE),
            lambda: POST.admittance(1j, total_mass_flow_kg_s=0.0, chamber_pressure_pa=1e6),
            lambda: passage_modes(POST, 0), lambda: passage_modes("post", 1), lambda: matched_pressure_drop(1.0),
            lambda: orifice_stream(chamber_pressure_sensitivity=-0.1, flow_share=0.5, time_lag_s=0.0),
            lambda: orifice_stream(chamber_pressure_sensitivity=1.0, flow_share=1.5, time_lag_s=0.0),
        )
        for index, call in enumerate(cases):
            with self.subTest(case=index), self.assertRaises(RocketPropulsionError):
                call()

    def test_symmetry(self) -> None:
        s = 120.0 + 9000j
        self.assertLess(abs(POST.admittance(s.conjugate(), **ENGINE) - POST.admittance(s, **ENGINE).conjugate()),
                        1e-12)
        self.assertTrue(cmath.isfinite(POST.admittance(s, **ENGINE)))


if __name__ == "__main__":
    unittest.main()
