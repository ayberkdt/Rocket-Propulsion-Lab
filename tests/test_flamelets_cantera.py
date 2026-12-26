"""Flamelets against Cantera: a counterflow flame in physical space, reactors that do not mix, and the reactions with nitrogen.

Cantera gets the thermodynamic data of the library and the reactions of its own copy of GRI-Mech 3.0. Its flame has equal
diffusion too, and is solved over a length with a velocity field, so that it shares no equation with the flamelet but the
balance of the species. The scalar dissipation over the mixture fraction is taken from it.
"""

from __future__ import annotations

import unittest

import numpy as np
import pytest

from rocket_propulsion.thermochemistry.finite_rate import finite_rate_available
from rocket_propulsion.thermochemistry.flamelets import (
    GasStreams,
    flamelet,
    flamelet_history,
    mixed_profile,
)
from rocket_propulsion.thermochemistry.kinetics import evaluate_rates
from rocket_propulsion.thermochemistry.kinetics_mechanisms import gri30_h2o2_mechanism
from rocket_propulsion.thermochemistry.species import get_species

GAS_CONSTANT = 8.314510  # J/(mol K), of the library
NAMES = gri30_h2o2_mechanism(True).species


def _gas(transport: bool = False):
    """Reactions of Cantera's gri30.yaml among nine species with the data of the library."""
    import cantera as ct

    gri, scale = ct.Solution("gri30.yaml"), ct.gas_constant / GAS_CONSTANT
    lines = ["phases:", "- name: gas", "  thermo: ideal-gas", "  elements: [H, O, N]", f"  species: [{', '.join(NAMES)}]", "  skip-undeclared-third-bodies: true", "  kinetics: gas",
             "  reactions: [{gri30.yaml/reactions: declared-species}]", *(["  transport: unity-Lewis-number"] if transport else []), "elements:",
             *(f"- {{symbol: {symbol}, atomic-weight: {0.5 * get_species(molecule).molecular_mass_kg_mol * scale!r}}}" for symbol, molecule in (("H", "H2"), ("O", "O2"), ("N", "N2"))), "species:"]
    for name in NAMES:
        species, moving = get_species(name), gri.species(name).transport
        edges = (species.intervals[0].minimum_temperature_k, *(part.maximum_temperature_k for part in species.intervals))
        lines += [f"- name: {name}", f"  composition: {{{', '.join(f'{element}: {count:g}' for element, count in species.formula)}}}", "  thermo:", "    model: NASA9", "    reference-pressure: 1.0 bar",
                  f"    temperature-ranges: {list(edges)}", "    data:", *(f"    - [{', '.join(f'{value:.17e}' for value in part.coefficients)}]" for part in species.intervals),
                  "  transport:", "    model: gas", f"    geometry: {moving.geometry}", f"    diameter: {moving.diameter * 1e10}", f"    well-depth: {moving.well_depth / ct.boltzmann}",
                  f"    dipole: {moving.dipole / 3.33564e-30}", f"    polarizability: {moving.polarizability * 1e30}", f"    rotational-relaxation: {moving.rotational_relaxation}"]
    return ct.Solution(yaml="\n".join(lines) + "\n")


@unittest.skipUnless(finite_rate_available(), "needs Cantera")
class CanteraTests(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.hydrogen_flamelet#cantera", kind="independent_numerical_test", scope={"case": {"set": ["rates at three temperatures"]}},
                           oracle={"kind": "independent_implementation", "revision": "Cantera, rates", "shared_dependencies": []})
    def test_the_reactions_with_nitrogen(self) -> None:
        gas, mechanism = _gas(), gri30_h2o2_mechanism(True)
        self.assertEqual(gas.n_reactions, len(mechanism.reactions))
        self.assertEqual(len(mechanism.reactions), len(gri30_h2o2_mechanism().reactions) + 1)
        moles = dict(zip(NAMES, (0.2, 0.01, 0.02, 0.1, 0.03, 0.2, 1e-4, 1e-5, 0.6), strict=True))
        for temperature in (900.0, 1500.0, 2700.0):
            gas.TPX = temperature, 2e5, moles
            # Cantera counts kilomoles and has the gas constant of 2019, which changes the concentrations at a given pressure.
            concentrations = [1e3 * float(value) for value in gas.concentrations]
            here = evaluate_rates(mechanism, temperature, concentrations).net_production_rates
            there = [1e3 * float(value) for value in gas.net_production_rates]
            largest = max(map(abs, there))
            for name, a, b in zip(NAMES, here, there, strict=True):
                with self.subTest(temperature=temperature, species=name):
                    self.assertLess(abs(a - b), 2e-3 * abs(b) + 1e-6 * largest)

    @pytest.mark.ykn_claim("rpl.hydrogen_flamelet#cantera", kind="independent_numerical_test", scope={"case": {"set": ["counterflow of hydrogen and air"]}},
                           oracle={"kind": "independent_implementation", "revision": "Cantera, counterflow diffusion flame", "shared_dependencies": []})
    def test_a_counterflow_flame(self) -> None:
        import cantera as ct

        gas = _gas(True)
        gas.TP = 300.0, 101325.0
        flame = ct.CounterflowDiffusionFlame(gas, width=0.02)
        flame.P = 101325.0
        flame.fuel_inlet.mdot, flame.fuel_inlet.X, flame.fuel_inlet.T = 0.1, {"H2": 1.0}, 300.0
        flame.oxidizer_inlet.mdot, flame.oxidizer_inlet.X, flame.oxidizer_inlet.T = 0.5, {"O2": 0.21, "N2": 0.79}, 300.0
        flame.transport_model = "unity-Lewis-number"
        streams = GasStreams({"H2": 1.0}, 300.0, {"O2": 0.21, "N2": 0.79}, 300.0, 101325.0)
        middle, answers = streams.stoichiometric_mixture_fraction, []
        for change in (0.06, 0.03):
            flame.set_refine_criteria(ratio=2.0, slope=change, curve=change, prune=0.0)
            flame.solve(0, auto=not answers)
            nitrogen = flame.Y[gas.species_index("N2")]
            mixture = 1.0 - nitrogen / nitrogen[-1]
            dissipation = 2.0 * flame.thermal_conductivity / (flame.density * flame.cp_mass) * np.gradient(mixture, flame.grid) ** 2
            order = np.argsort(mixture)
            answers.append((float(flame.T.max()), mixture[order], dissipation[order]))
        # The upwind differences of Cantera are of first order in the spacing.
        limit = 2.0 * answers[1][0] - answers[0][0]
        _, places, dissipation = answers[1]
        at_the_flame = float(np.interp(middle, places, dissipation))
        found = flamelet(streams, at_the_flame, count=41, shape=lambda place: float(np.interp(place, places, dissipation)) / at_the_flame)
        self.assertLess(abs(found.highest_temperature_k - limit), 5.0)

    @pytest.mark.ykn_claim("rpl.hydrogen_flamelet#cantera", kind="independent_numerical_test", scope={"case": {"set": ["gas that does not mix"]}},
                           oracle={"kind": "independent_implementation", "revision": "Cantera, reactors at constant pressure", "shared_dependencies": []})
    def test_gas_that_does_not_mix_is_a_row_of_reactors(self) -> None:
        import cantera as ct

        streams = GasStreams({"H2": 1.0}, 545.0, {"O2": 0.201, "N2": 0.5425, "H2O": 0.255, "OH": 0.0015}, 1250.0, 107e3)
        times = (2e-5, 6e-5)
        found = flamelet_history(streams, 0.0, times, count=21, tolerance=0.01)
        unreacted = mixed_profile(streams, found[0].mixture_fractions)
        for k in range(1, 15, 2):
            gas = _gas()
            gas.TPX = unreacted.temperatures_k[k], streams.pressure_pa, dict(zip(NAMES, unreacted.moles_per_kg[k], strict=True))
            reactor = ct.IdealGasConstPressureReactor(gas, clone=False)
            network = ct.ReactorNet([reactor])
            network.rtol, network.atol = 1e-9, 1e-18
            for time, profile in zip(times, found, strict=True):
                network.advance(time)
                with self.subTest(time=time, mixture_fraction=profile.mixture_fractions[k]):
                    self.assertLess(abs(profile.temperatures_k[k] / reactor.T - 1.0), 1e-3)
                    self.assertLess(abs(profile.mole_fractions("OH")[k] - float(gas.X[gas.species_index("OH")])), 1e-4)


if __name__ == "__main__":
    unittest.main()
