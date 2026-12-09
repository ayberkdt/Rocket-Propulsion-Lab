"""Verify ordinary-water phase equilibrium against IAPWS-95 Table 8."""

import unittest
from importlib.util import find_spec
from math import isclose
from unittest.mock import patch

from rocket_propulsion.api.routes import ROUTES, calculation_metadata, dispatch_calculation
from rocket_propulsion.core.errors import DomainError, FeatureUnavailableError, InputError
from rocket_propulsion.thermodynamics.water_equilibrium import water_equilibrium

PATH = "/api/v1/water-equilibrium"
FLUID_PATH = "/api/v1/water-volume-energy"
PH_PATH = "/api/v1/water-pressure-enthalpy"
PS_PATH = "/api/v1/water-pressure-entropy"
PRESSURE_PROPERTIES = (
    (PH_PATH, "specific_enthalpy_j_kg", "hmass", 1e-6),
    (PS_PATH, "specific_entropy_j_kg_k", "smass", 1e-8),
)


class WaterEquilibriumInputsTest(unittest.TestCase):
    def test_pressure_property_states_validate_the_pair(self):
        for path, property_field, _, _ in PRESSURE_PROPERTIES:
            for payload, field in (
                ({"pressure_pa": 1e5}, property_field),
                ({property_field: 1000.0}, "pressure_pa"),
                ({"pressure_pa": 1e5, property_field: True}, property_field),
                (
                    {"pressure_pa": 1e5, property_field: 1000.0, "temperature_k": 300},
                    "temperature_k",
                ),
            ):
                with self.subTest(path=path, payload=payload):
                    with self.assertRaises(InputError) as raised:
                        dispatch_calculation(path, payload)
                    self.assertEqual(raised.exception.field, field)
            for pressure in (0, -10, 1e9 + 1):
                with self.subTest(path=path, pressure=pressure):
                    with self.assertRaises(DomainError) as raised:
                        dispatch_calculation(
                            path, {"pressure_pa": pressure, property_field: 1000.0}
                        )
                    self.assertEqual(raised.exception.field, "pressure_pa")

    def test_volume_energy_state_route_requires_only_the_two_inputs(self):
        for payload, field in (
            ({"specific_volume_m3_kg": 0.5}, "specific_internal_energy_j_kg"),
            ({"specific_internal_energy_j_kg": 1.2e6}, "specific_volume_m3_kg"),
            (
                {"specific_volume_m3_kg": True, "specific_internal_energy_j_kg": 1.2e6},
                "specific_volume_m3_kg",
            ),
            (
                {
                    "specific_volume_m3_kg": 0.5,
                    "specific_internal_energy_j_kg": 1.2e6,
                    "temperature_k": 300,
                },
                "temperature_k",
            ),
        ):
            with self.subTest(field=field), self.assertRaises(InputError) as raised:
                dispatch_calculation(FLUID_PATH, payload)
            self.assertEqual(raised.exception.field, field)

    def test_input_exclusivity_and_numeric_types(self):
        for inputs in (
            {},
            {"temperature_k": 300, "pressure_pa": 101325},
            {"temperature_k": True},
            {"pressure_pa": float("nan")},
            {"pressure_pa": 10**1000},
            {"temperature_k": 300, "vapor_mass_fraction": 0.5, "specific_enthalpy_j_kg": 1e6},
            {"temperature_k": 300, "vapor_mass_fraction": 0.5, "specific_entropy_j_kg_k": 4000},
            {"temperature_k": 300, "specific_enthalpy_j_kg": 1e6, "specific_entropy_j_kg_k": 4000},
            {"temperature_k": 300, "specific_entropy_j_kg_k": float("inf")},
            {"temperature_k": 300, "specific_entropy_j_kg_k": True},
            {"temperature_k": 300, "specific_volume_m3_kg": float("nan")},
            {"temperature_k": 300, "specific_entropy_j_kg_k": 4000, "specific_volume_m3_kg": 0.5},
            {"specific_internal_energy_j_kg": 1.2e6},
            {"specific_volume_m3_kg": 0.5},
            {"specific_volume_m3_kg": 0.5, "specific_internal_energy_j_kg": True},
            {
                "specific_volume_m3_kg": 0.5,
                "specific_internal_energy_j_kg": 1.2e6,
                "vapor_mass_fraction": 0.35,
            },
            {
                "pressure_pa": 101325,
                "specific_volume_m3_kg": 0.5,
                "specific_internal_energy_j_kg": 1.2e6,
            },
        ):
            with self.subTest(fields=list(inputs)), self.assertRaises(InputError):
                water_equilibrium(**inputs)
        with self.assertRaises(DomainError):
            water_equilibrium(temperature_k=300, vapor_mass_fraction=1.001)
        with self.assertRaises(InputError):
            ROUTES[PATH]({"temperature_k": 300, "fluid": "other"})
        with self.assertRaises(InputError) as raised:
            dispatch_calculation(PATH, {"pressure_pa": 101325, "specific_entropy_j_kg_k": []})
        self.assertEqual(raised.exception.field, "specific_entropy_j_kg_k")
        with self.assertRaises(InputError) as raised:
            dispatch_calculation(PATH, {"pressure_pa": 101325, "specific_volume_m3_kg": True})
        self.assertEqual(raised.exception.field, "specific_volume_m3_kg")
        with self.assertRaises(InputError) as raised:
            dispatch_calculation(
                PATH, {"specific_volume_m3_kg": 0.5, "specific_internal_energy_j_kg": []}
            )
        self.assertEqual(raised.exception.field, "specific_internal_energy_j_kg")
        with self.assertRaises(DomainError) as raised:
            water_equilibrium(specific_volume_m3_kg=0, specific_internal_energy_j_kg=1.2e6)
        self.assertEqual(raised.exception.field, "specific_volume_m3_kg")

    def test_missing_optional_backend(self):
        error = ModuleNotFoundError(name="CoolProp")
        with (
            patch(
                "rocket_propulsion.thermodynamics.water_equilibrium.import_module",
                side_effect=error,
            ),
            self.assertRaisesRegex(FeatureUnavailableError, "water-equilibrium"),
        ):
            water_equilibrium(temperature_k=375)


@unittest.skipUnless(find_spec("CoolProp"), "CoolProp is an optional water-equilibrium dependency")
class WaterEquilibriumThermodynamicsTest(unittest.TestCase):
    def assertRelative(self, actual, expected, tolerance=3e-8):
        self.assertTrue(isclose(actual, expected, rel_tol=tolerance), (actual, expected))

    def test_pressure_enthalpy_recovers_nist_liquid_and_steam(self):
        # NISTIR 5078 Table 3, p = 0.10 MPa. The published enthalpy is rounded.
        for phase, h, temperature, density in (
            ("liquid", 84_010, 293.15, 998.21),
            ("vapor", 2_875_500, 473.15, 0.46031),
        ):
            with self.subTest(phase=phase):
                result = dispatch_calculation(
                    PH_PATH, {"pressure_pa": 1e5, "specific_enthalpy_j_kg": h}
                )
                self.assertIsNone(result["mixture"])
                self.assertIsNone(result["saturation"])
                state = result["single_phase"]
                self.assertEqual(state["phase"], phase)
                self.assertAlmostEqual(state["temperature_k"], temperature, delta=0.026)
                self.assertRelative(state["pressure_pa"], 1e5)
                self.assertRelative(state["properties"]["density_kg_m3"], density, tolerance=6e-5)
                self.assertRelative(state["properties"]["specific_enthalpy_j_kg"], h)

    def test_pressure_entropy_recovers_nist_liquid_and_steam(self):
        # NISTIR 5078 Table 3 at 0.10 MPa, with tabulated entropy converted to J/(kg·K).
        for phase, entropy, temperature, density in (
            ("liquid", 296.46, 293.15, 998.21),
            ("vapor", 7835.6, 473.15, 0.46031),
        ):
            with self.subTest(phase=phase):
                result = dispatch_calculation(
                    PS_PATH, {"pressure_pa": 1e5, "specific_entropy_j_kg_k": entropy}
                )
                self.assertIsNone(result["mixture"])
                self.assertIsNone(result["saturation"])
                state = result["single_phase"]
                self.assertEqual(state["phase"], phase)
                self.assertAlmostEqual(state["temperature_k"], temperature, delta=0.01)
                self.assertRelative(state["pressure_pa"], 1e5, tolerance=2e-9)
                self.assertRelative(state["properties"]["density_kg_m3"], density, tolerance=2e-5)
                self.assertRelative(state["properties"]["specific_entropy_j_kg_k"], entropy)

    def test_pressure_properties_resolve_the_saturation_endpoints(self):
        for temperature in (273.16, 450.0, 647.09599):
            sat = water_equilibrium(temperature_k=temperature).saturation
            for path, field, _, tolerance in PRESSURE_PROPERTIES:
                liquid = getattr(sat.liquid, field)
                vapor = getattr(sat.vapor, field)
                for quality in (0.0, 0.37, 1.0):
                    with self.subTest(path=path, temperature=temperature, quality=quality):
                        target = liquid + quality * (vapor - liquid)
                        result = dispatch_calculation(
                            path, {"pressure_pa": sat.pressure_pa, field: target}
                        )
                        self.assertIsNone(result["single_phase"])
                        self.assertAlmostEqual(
                            result["saturation"]["temperature_k"], temperature, delta=1e-7
                        )
                        self.assertAlmostEqual(
                            result["mixture"]["vapor_mass_fraction"], quality, delta=5e-7
                        )
                        self.assertAlmostEqual(
                            result["mixture"]["properties"][field],
                            target,
                            delta=max(tolerance, abs(target) * 2e-9),
                        )

    def test_pressure_properties_refine_near_critical_states_and_check_limits(self):
        from CoolProp import CoolProp

        water = CoolProp.AbstractState("HEOS", "Water")
        for pressure, temperature, phase in (
            (500.0, 400.0, "vapor"),
            (22_064_000.0, 647.096, "critical"),
            (22_063_990.0, 647.0961, "gas"),
            (22_064_010.0, 647.0959, "liquid"),
            (25e6, 700.0, "supercritical"),
            (1e9, 1273.0, "supercritical"),
        ):
            if phase == "critical":
                water.update(CoolProp.DmassT_INPUTS, 322.0, temperature)
            else:
                water.update(CoolProp.PT_INPUTS, pressure, temperature)
                if abs(temperature - 647.096) < 0.001:
                    # Compute both targets from the same forward EOS state.
                    water.update(CoolProp.DmassT_INPUTS, water.rhomass(), temperature)
                    pressure = water.p()
            for path, field, backend_method, _ in PRESSURE_PROPERTIES:
                with self.subTest(path=path, pressure=pressure, temperature=temperature):
                    target = getattr(water, backend_method)()
                    result = dispatch_calculation(path, {"pressure_pa": pressure, field: target})[
                        "single_phase"
                    ]
                    self.assertEqual(result["phase"], phase)
                    self.assertAlmostEqual(result["temperature_k"], temperature, delta=1e-7)
                    self.assertRelative(result["pressure_pa"], pressure)
                    self.assertRelative(result["properties"]["density_kg_m3"], water.rhomass())
                    self.assertRelative(result["properties"][field], target, tolerance=2e-9)

        water.update(CoolProp.PT_INPUTS, 1e5, 1274.0)
        for path, field, backend_method, _ in PRESSURE_PROPERTIES:
            with self.subTest(path=path), self.assertRaisesRegex(DomainError, "fluid interval"):
                dispatch_calculation(
                    path, {"pressure_pa": 1e5, field: getattr(water, backend_method)()}
                )

    def test_volume_energy_state_recovers_iapws_table_7_fluid_properties(self):
        from CoolProp import CoolProp

        water = CoolProp.AbstractState("HEOS", "Water")
        for temperature, density, pressure, entropy, phase in (
            (300.0, 996.556, 99241.8352, 393.062643, "liquid"),
            (300.0, 1188.202, 700004704.0, 132.609616, "liquid"),
            (500.0, 0.435, 99967.9423, 7944.88271, "vapor"),
            (900.0, 52.615, 20000069.0, 6590.70225, "gas"),
            (900.0, 870.769, 700000006.0, 4172.23802, "supercritical"),
        ):
            with self.subTest(temperature=temperature, density=density, phase=phase):
                water.update(CoolProp.DmassT_INPUTS, density, temperature)
                volume, energy = 1 / density, water.umass()
                result = dispatch_calculation(
                    FLUID_PATH,
                    {
                        "specific_volume_m3_kg": volume,
                        "specific_internal_energy_j_kg": energy,
                    },
                )
                self.assertIsNone(result["saturation"])
                self.assertIsNone(result["mixture"])
                state = result["single_phase"]
                self.assertEqual(state["phase"], phase)
                self.assertAlmostEqual(state["temperature_k"], temperature, places=7)
                self.assertRelative(state["pressure_pa"], pressure)
                properties = state["properties"]
                self.assertRelative(properties["specific_entropy_j_kg_k"], entropy)
                self.assertRelative(properties["specific_volume_m3_kg"], volume, 1e-13)
                self.assertAlmostEqual(
                    properties["specific_internal_energy_j_kg"], energy, delta=1e-6
                )

    def test_volume_energy_state_retains_mixtures_and_recognizes_the_critical_point(self):
        from CoolProp import CoolProp

        for temperature, quality in ((273.16, 0), (450.0, 0.37), (647.09599, 1)):
            with self.subTest(temperature=temperature, quality=quality):
                original = water_equilibrium(temperature_k=temperature, vapor_mass_fraction=quality)
                properties = original.mixture.properties
                state = dispatch_calculation(
                    FLUID_PATH,
                    {
                        "specific_volume_m3_kg": properties.specific_volume_m3_kg,
                        "specific_internal_energy_j_kg": properties.specific_internal_energy_j_kg,
                    },
                )
                self.assertIsNone(state["single_phase"])
                self.assertAlmostEqual(state["saturation"]["temperature_k"], temperature, places=8)
                self.assertAlmostEqual(state["mixture"]["vapor_mass_fraction"], quality, delta=2e-7)
        water = CoolProp.AbstractState("HEOS", "Water")
        water.update(CoolProp.DmassT_INPUTS, 322.0, 647.096)
        critical = dispatch_calculation(
            FLUID_PATH,
            {
                "specific_volume_m3_kg": 1 / 322.0,
                "specific_internal_energy_j_kg": water.umass(),
            },
        )
        self.assertEqual(critical["single_phase"]["phase"], "critical")
        self.assertRelative(critical["single_phase"]["pressure_pa"], 22.064e6)

    def test_volume_energy_state_respects_melting_and_iapws_temperature_and_pressure_limits(self):
        from CoolProp import CoolProp

        water = CoolProp.AbstractState("HEOS", "Water")
        for temperature, density, message in (
            (285.0, 1230.0, "melting boundary"),
            (300.0, 1250.0, "pressure is outside"),
            (1274.0, 2.0, "273.16–1273 K"),
        ):
            with self.subTest(temperature=temperature, density=density):
                water.update(CoolProp.DmassT_INPUTS, density, temperature)
                with self.assertRaisesRegex(DomainError, message) as raised:
                    dispatch_calculation(
                        FLUID_PATH,
                        {
                            "specific_volume_m3_kg": 1 / density,
                            "specific_internal_energy_j_kg": water.umass(),
                        },
                    )
                self.assertEqual(raised.exception.code, "physical_domain")
        water.update(CoolProp.DmassT_INPUTS, 2.0, 1273.0)
        state = dispatch_calculation(
            FLUID_PATH,
            {
                "specific_volume_m3_kg": 0.5,
                "specific_internal_energy_j_kg": water.umass(),
            },
        )
        self.assertEqual(state["single_phase"]["temperature_k"], 1273.0)
        for temperature in (500.0, 1273.0):
            with self.subTest(temperature=temperature, pressure=1e9):
                water.update(CoolProp.PT_INPUTS, 1e9, temperature)
                state = dispatch_calculation(
                    FLUID_PATH,
                    {
                        "specific_volume_m3_kg": 1 / water.rhomass(),
                        "specific_internal_energy_j_kg": water.umass(),
                    },
                )
                self.assertAlmostEqual(
                    state["single_phase"]["temperature_k"], temperature, places=7
                )
                self.assertAlmostEqual(state["single_phase"]["pressure_pa"], 1e9, delta=0.002)

    def test_iapws95_table_8(self):
        # Table 8 values converted from MPa and kJ to Pa and J.
        cases = (
            (
                275,
                698.451167,
                (999.887406, 7759.72202, 28.3094670),
                (0.00550664919, 2504289.95, 9106.60121),
            ),
            (
                450,
                932203.564,
                (890.341250, 749161.585, 2108.65845),
                (4.81200360, 2774410.78, 6609.21221),
            ),
            (
                625,
                16908269.3,
                (567.090385, 1686269.76, 3801.94683),
                (118.290280, 2550716.25, 5185.06121),
            ),
        )
        for temperature, pressure, liquid, vapor in cases:
            with self.subTest(temperature=temperature):
                state = water_equilibrium(temperature_k=temperature).saturation
                self.assertRelative(state.pressure_pa, pressure)
                for actual, expected in ((state.liquid, liquid), (state.vapor, vapor)):
                    self.assertRelative(actual.density_kg_m3, expected[0])
                    self.assertRelative(actual.specific_enthalpy_j_kg, expected[1])
                    self.assertRelative(actual.specific_entropy_j_kg_k, expected[2])
                self.assertLess(abs(state.gibbs_difference_j_kg), 1e-5)

    def test_inversion_and_clapeyron_relation(self):
        for temperature in (273.16, 450.0, 647.0, 647.095):
            with self.subTest(temperature=temperature):
                state = water_equilibrium(temperature_k=temperature).saturation
                inverse = water_equilibrium(pressure_pa=state.pressure_pa).saturation
                self.assertAlmostEqual(inverse.temperature_k, temperature, places=7)
        temperature = 450.0
        state = water_equilibrium(temperature_k=temperature).saturation
        above = water_equilibrium(temperature_k=temperature + 0.005).saturation
        below = water_equilibrium(temperature_k=temperature - 0.005).saturation
        slope = (above.pressure_pa - below.pressure_pa) / 0.01
        delta_v = state.vapor.specific_volume_m3_kg - state.liquid.specific_volume_m3_kg
        self.assertRelative(slope, state.latent_heat_j_kg / (temperature * delta_v))

    def test_volume_and_internal_energy_recover_iapws95_table_8_conditions(self):
        quality = 0.37
        pressure = 932203.564
        volume = (1 - quality) / 890.341250 + quality / 4.81200360
        enthalpy = (1 - quality) * 749161.585 + quality * 2774410.78
        energy = enthalpy - pressure * volume
        result = dispatch_calculation(
            PATH, {"specific_volume_m3_kg": volume, "specific_internal_energy_j_kg": energy}
        )
        self.assertRelative(result["saturation"]["temperature_k"], 450.0)
        self.assertRelative(result["saturation"]["pressure_pa"], pressure)
        self.assertRelative(result["mixture"]["vapor_mass_fraction"], quality)
        properties = result["mixture"]["properties"]
        self.assertRelative(properties["specific_volume_m3_kg"], volume, 1e-12)
        self.assertRelative(properties["specific_internal_energy_j_kg"], energy, 1e-12)

    def test_volume_energy_flash_resolves_the_triple_and_near_critical_endpoints(self):
        for temperature in (273.16, 277.13, 647.09599):
            for quality in (0.0, 0.35, 1.0):
                with self.subTest(temperature=temperature, quality=quality):
                    original = water_equilibrium(
                        temperature_k=temperature, vapor_mass_fraction=quality
                    ).mixture.properties
                    recovered = water_equilibrium(
                        specific_volume_m3_kg=original.specific_volume_m3_kg,
                        specific_internal_energy_j_kg=original.specific_internal_energy_j_kg,
                    )
                    self.assertAlmostEqual(
                        recovered.saturation.temperature_k, temperature, places=8
                    )
                    self.assertAlmostEqual(
                        recovered.mixture.vapor_mass_fraction, quality, delta=2e-7
                    )
                    actual = recovered.mixture.properties
                    self.assertRelative(
                        actual.specific_volume_m3_kg, original.specific_volume_m3_kg
                    )
                    self.assertAlmostEqual(
                        actual.specific_internal_energy_j_kg,
                        original.specific_internal_energy_j_kg,
                        delta=2e-4,
                    )

    def test_internal_energy_alone_selects_mixture_at_known_saturation_pressure(self):
        saturation = water_equilibrium(pressure_pa=101325).saturation
        quality = 0.23
        energy = (
            (1 - quality) * saturation.liquid.specific_internal_energy_j_kg
            + quality * saturation.vapor.specific_internal_energy_j_kg
        )
        result = water_equilibrium(pressure_pa=101325, specific_internal_energy_j_kg=energy)
        self.assertAlmostEqual(result.mixture.vapor_mass_fraction, quality)
        self.assertRelative(result.mixture.properties.specific_internal_energy_j_kg, energy, 1e-14)

    def test_volume_energy_flash_rejects_single_phase_inputs(self):
        from CoolProp import CoolProp

        water = CoolProp.AbstractState("HEOS", "Water")
        for temperature, pressure in ((280, 1e5), (400, 1e5), (700, 25e6)):
            with self.subTest(temperature=temperature, pressure=pressure):
                water.update(CoolProp.PT_INPUTS, pressure, temperature)
                with self.assertRaises(DomainError):
                    water_equilibrium(
                        specific_volume_m3_kg=1 / water.rhomass(),
                        specific_internal_energy_j_kg=water.umass(),
                    )

    def test_mixture_balance_and_route(self):
        pressure = 101325.0
        result = water_equilibrium(pressure_pa=pressure, vapor_mass_fraction=0.35)
        state, mixture = result.saturation, result.mixture
        assert mixture is not None
        mass_weighted_volume = (
            0.65 * state.liquid.specific_volume_m3_kg + 0.35 * state.vapor.specific_volume_m3_kg
        )
        self.assertRelative(mixture.properties.density_kg_m3, 1 / mass_weighted_volume)
        self.assertRelative(
            mixture.properties.specific_enthalpy_j_kg,
            mixture.properties.specific_internal_energy_j_kg + pressure * mass_weighted_volume,
        )
        for fraction, phase in ((0.0, state.liquid), (1.0, state.vapor)):
            endpoint = water_equilibrium(pressure_pa=pressure, vapor_mass_fraction=fraction).mixture
            assert endpoint is not None
            self.assertEqual(endpoint.properties, phase)
        data = ROUTES[PATH]({"pressure_pa": str(pressure), "specific_enthalpy_j_kg": "1500000"})
        self.assertRelative(data["mixture"]["vapor_mass_fraction"], 0.4790409374)
        self.assertRelative(data["mixture"]["properties"]["specific_enthalpy_j_kg"], 1_500_000.0)
        self.assertIn("IAPWS-R6-95-2018", calculation_metadata(PATH)["references"])
        self.assertIsNone(ROUTES[PATH]({"temperature_k": 350})["mixture"])
        with self.assertRaisesRegex(DomainError, "coexistence interval"):
            water_equilibrium(pressure_pa=pressure, specific_enthalpy_j_kg=1e9)

    def test_outside_coexistence_domain(self):
        for inputs in (
            {"temperature_k": 273.15},
            {"temperature_k": 647.096},
            {"pressure_pa": 600},
            {"pressure_pa": 22_064_000},
        ):
            with self.subTest(inputs=inputs), self.assertRaises(DomainError):
                water_equilibrium(**inputs)

    def test_entropy_selects_the_mixture_from_pressure_or_temperature(self):
        # IAPWS-95 Table 8, the saturation endpoints at 450 K in J/(kg K).
        liquid, vapor = 2108.65845, 6609.21221
        target = 4000.0
        expected_quality = (target - liquid) / (vapor - liquid)
        for condition in ({"temperature_k": 450.0}, {"pressure_pa": 932203.564}):
            with self.subTest(condition=condition):
                solution = water_equilibrium(**condition, specific_entropy_j_kg_k=target)
                mixture = solution.mixture
                assert mixture is not None
                self.assertRelative(mixture.vapor_mass_fraction, expected_quality)
                self.assertRelative(mixture.properties.specific_entropy_j_kg_k, target)
                self.assertRelative(solution.saturation.temperature_k, 450.0)

        data = dispatch_calculation(
            PATH, {"pressure_pa": 101325, "specific_entropy_j_kg_k": "4000"}
        )
        self.assertRelative(data["mixture"]["vapor_mass_fraction"], 0.4453205965)
        self.assertRelative(data["mixture"]["properties"]["specific_enthalpy_j_kg"], 1423911.009)

    def test_entropy_endpoints_and_domain_error(self):
        temperature = 647.095
        saturation = water_equilibrium(temperature_k=temperature).saturation
        for quality, phase in ((0.0, saturation.liquid), (1.0, saturation.vapor)):
            entropy = phase.specific_entropy_j_kg_k
            result = water_equilibrium(temperature_k=temperature, specific_entropy_j_kg_k=entropy)
            assert result.mixture is not None
            self.assertEqual(result.mixture.vapor_mass_fraction, quality)
            self.assertEqual(result.mixture.properties, phase)
        with self.assertRaises(DomainError) as raised:
            water_equilibrium(temperature_k=temperature, specific_entropy_j_kg_k=0.0)
        self.assertEqual(raised.exception.field, "specific_entropy_j_kg_k")
        self.assertEqual(
            raised.exception.details,
            {
                "saturated_liquid_j_kg_k": saturation.liquid.specific_entropy_j_kg_k,
                "saturated_vapor_j_kg_k": saturation.vapor.specific_entropy_j_kg_k,
            },
        )

    def test_specific_volume_uses_phase_volumes_from_iapws95(self):
        # IAPWS-95 Table 8 gives the phase densities at 450 K in kg/m³.
        liquid_volume, vapor_volume = 1 / 890.341250, 1 / 4.81200360
        volume = 0.06
        quality = (volume - liquid_volume) / (vapor_volume - liquid_volume)
        for condition in ({"temperature_k": 450.0}, {"pressure_pa": 932203.564}):
            with self.subTest(condition=condition):
                mixture = water_equilibrium(**condition, specific_volume_m3_kg=volume).mixture
                assert mixture is not None
                self.assertRelative(mixture.vapor_mass_fraction, quality)
                self.assertRelative(mixture.properties.specific_volume_m3_kg, volume, 1e-14)
                self.assertRelative(mixture.properties.density_kg_m3, 1 / volume, 1e-14)
        result = dispatch_calculation(PATH, {"pressure_pa": 101325, "specific_volume_m3_kg": "0.5"})
        self.assertRelative(result["mixture"]["vapor_mass_fraction"], 0.2983908476)
        self.assertRelative(result["mixture"]["properties"]["density_kg_m3"], 2.0)

    def test_specific_volume_preserves_endpoints_and_reports_bounds(self):
        saturation = water_equilibrium(temperature_k=647.095).saturation
        for fraction, phase in ((0.0, saturation.liquid), (1.0, saturation.vapor)):
            mixture = water_equilibrium(
                temperature_k=647.095, specific_volume_m3_kg=phase.specific_volume_m3_kg
            ).mixture
            assert mixture is not None
            self.assertEqual(mixture.vapor_mass_fraction, fraction)
            self.assertEqual(mixture.properties, phase)
        for outside in (0.0, 1.0):
            with self.subTest(volume=outside), self.assertRaises(DomainError) as raised:
                water_equilibrium(temperature_k=647.095, specific_volume_m3_kg=outside)
            self.assertEqual(raised.exception.field, "specific_volume_m3_kg")
            self.assertEqual(
                raised.exception.details,
                {
                    "saturated_liquid_m3_kg": saturation.liquid.specific_volume_m3_kg,
                    "saturated_vapor_m3_kg": saturation.vapor.specific_volume_m3_kg,
                },
            )
