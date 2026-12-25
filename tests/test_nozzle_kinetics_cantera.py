"""The finite-rate nozzle against a second solution with Cantera.

``nozzle_kinetics`` marches composition and entropy and finds temperature and pressure from an algebraic closure, with its own
rates, thermodynamics and integrator. Here the same flow is solved in another form: velocity, temperature and mass fractions are
the unknowns, Cantera gives the rates from its own copy of GRI-Mech 3.0, and SciPy integrates. With the Mach number ``M`` of the
frozen mixture the balances of mass, momentum, energy and species are

    d ln u / dx = (d ln A / dx - s) / (M^2 - 1),    s = sum_k (W/W_k - h_k/(c_p T)) dY_k/dx,    dY_k/dx = w_k W_k / (rho u).

The chamber, the throat and the start of the finite rates come from Cantera's equilibrium, so the two solutions share the
coefficients of the species and nothing else. A third solution takes those of GRI-Mech too and shows how much they matter.
"""

from __future__ import annotations

import math
import unittest

import numpy as np
from scipy.integrate import solve_ivp
from scipy.optimize import brentq, minimize_scalar

from rocket_propulsion.thermochemistry.finite_rate import finite_rate_available
from rocket_propulsion.thermochemistry.kinetics_mechanisms import H2O2_SPECIES, gri30_h2o2_mechanism
from rocket_propulsion.thermochemistry.nozzle_kinetics import (
    HyperbolicNozzle,
    solve_nozzle_kinetics,
)
from rocket_propulsion.thermochemistry.species import get_species

GAS_CONSTANT = 8.314510  # J/(mol K), of NASA/TP-2002-211556 and of the library
STANDARD_GRAVITY = 9.80665

#: Moles of hydrogen and oxygen at 298.15 K, chamber pressure in Pa and throat radius in m.
CASES = (({"H2": 4.0, "O2": 1.0}, 2.0e6, 0.02), ({"H2": 2.0, "O2": 1.0}, 1.0e6, 0.005), ({"H2": 1.6, "O2": 1.0}, 0.5e6, 0.01))


def _gas(own_species: bool):
    """Hydrogen and oxygen with the reactions of Cantera's GRI-Mech 3.0, and the species of the library or of GRI-Mech."""
    import cantera as ct

    listed = ", ".join(H2O2_SPECIES)
    lines = ["phases:", "- name: gas", "  thermo: ideal-gas", "  elements: [H, O]",
             f"  species: [{listed}]" if own_species else f"  species: [{{gri30.yaml/species: [{listed}]}}]",
             "  skip-undeclared-third-bodies: true", "  kinetics: gas", "  reactions: [{gri30.yaml/reactions: declared-species}]"]
    if own_species:
        # Cantera has the gas constant of 2019. Weights in the same proportion keep the enthalpy per kilogram.
        scale = ct.gas_constant / GAS_CONSTANT  # with kilograms in place of grams
        lines += ["elements:", *(f"- {{symbol: {symbol}, atomic-weight: {0.5 * get_species(molecule).molecular_mass_kg_mol * scale!r}}}"
                                 for symbol, molecule in (("H", "H2"), ("O", "O2"))), "species:"]
        for name in H2O2_SPECIES:
            species = get_species(name)
            edges = (species.intervals[0].minimum_temperature_k, *(part.maximum_temperature_k for part in species.intervals))
            lines += [f"- name: {name}", f"  composition: {{{', '.join(f'{element}: {count:g}' for element, count in species.formula)}}}",
                      "  thermo:", "    model: NASA9", "    reference-pressure: 1.0 bar", f"    temperature-ranges: {list(edges)}", "    data:",
                      *(f"    - [{', '.join(f'{value:.17e}' for value in part.coefficients)}]" for part in species.intervals)]
    return ct.Solution(yaml="\n".join(lines) + "\n")


def _fraction(gas, name: str) -> float:
    """Mole fraction of one species. ``gas[name]`` ends in an error of Cantera 3.2 on Python 3.14."""
    return float(gas.X[gas.species_index(name)])


class SecondSolution:
    """The same nozzle with Cantera's gas; every quantity is per kilogram."""

    def __init__(self, gas, reactants: dict[str, float], pressure: float, nozzle: HyperbolicNozzle, multiplier: float = 1.0) -> None:
        self.gas, self.reactants, self.pressure, self.nozzle = gas, reactants, pressure, nozzle
        gas.set_multiplier(multiplier)
        gas.TPX = 298.15, pressure, reactants
        self.enthalpy = gas.enthalpy_mass
        self.settle("enthalpy_mass", self.enthalpy, pressure)
        self.entropy, self.chamber_temperature = gas.entropy_mass, gas.T
        throat = minimize_scalar(lambda log_p: -self.equilibrium_flux(log_p), method="bounded", options={"xatol": 1.0e-9},
                                 bounds=(math.log(0.4 * pressure), math.log(0.75 * pressure)))
        self.throat_flux, self.log_throat_pressure = -throat.fun, throat.x

    def settle(self, name: str, value: float, pressure: float) -> None:
        """Equilibrium at this pressure with the wanted enthalpy or entropy."""
        def missing(temperature: float) -> float:
            self.gas.TPX = temperature, pressure, self.reactants
            self.gas.equilibrate("TP", rtol=1.0e-12)
            return getattr(self.gas, name) - value

        missing(brentq(missing, 400.0, 5500.0, xtol=1.0e-9, rtol=1.0e-13))

    def speed(self) -> float:
        return math.sqrt(2.0 * (self.enthalpy - self.gas.enthalpy_mass))

    def equilibrium_flux(self, log_pressure: float) -> float:
        self.settle("entropy_mass", self.entropy, math.exp(log_pressure))
        return self.gas.density * self.speed()

    def slopes(self, x: float, y: np.ndarray) -> list[float]:
        gas, nozzle, speed, temperature = self.gas, self.nozzle, math.exp(y[0]), y[1]
        tangent = math.tan(math.radians(nozzle.divergent_half_angle_deg if x > 0.0 else nozzle.convergent_half_angle_deg))
        radius_squared = nozzle.throat_radius_m**2 + (x * tangent) ** 2
        flux = self.throat_flux * nozzle.throat_radius_m**2 / radius_squared
        gas.set_unnormalized_mass_fractions(y[2:])
        gas.TD = temperature, flux / speed
        weights, heat = gas.molecular_weights, gas.cp_mass
        fractions = gas.net_production_rates * weights / flux
        enthalpies = gas.partial_molar_enthalpies / weights
        source = float(np.sum((gas.mean_molecular_weight / weights - enthalpies / (heat * temperature)) * fractions))
        mach_squared = speed**2 * gas.density / (heat / gas.cv_mass * gas.P)
        growth = (2.0 * x * tangent**2 / radius_squared - source) / (mach_squared - 1.0)
        return [growth, -(speed**2 * growth + float(enthalpies @ fractions)) / heat, *fractions]

    def march(self, first: list[float], start: float, end: float) -> np.ndarray:
        found = solve_ivp(self.slopes, (start, end), first, method="Radau", rtol=1.0e-10, atol=[1.0e-10, 1.0e-7, *[1.0e-13] * len(H2O2_SPECIES)])
        assert found.success, found.message
        self.slopes(end, found.y[:, -1])  # leaves the gas in the state at the end
        return found.y[:, -1]

    def exit(self, first: list[float], start: float) -> tuple[float, float]:
        """Velocity and vacuum specific impulse at the exit."""
        speed = math.exp(self.march(first, start, self.nozzle.exit_x_m)[0])
        return speed, (speed + self.gas.P * self.nozzle.exit_area_ratio / self.throat_flux) / STANDARD_GRAVITY

    def from_equilibrium(self, area_ratio: float) -> tuple[float, float]:
        """Equilibrium up to this area ratio behind the throat, finite rates after it."""
        lowest = self.log_throat_pressure + math.log(0.02)
        self.equilibrium_flux(brentq(lambda log_p: self.equilibrium_flux(log_p) * area_ratio / self.throat_flux - 1.0, lowest,
                                     self.log_throat_pressure - 1.0e-3, xtol=1.0e-13))
        return self.exit([math.log(self.speed()), self.gas.T, *self.gas.Y], self.nozzle.position(area_ratio, divergent=True))


def _nozzle(throat_radius: float) -> HyperbolicNozzle:
    return HyperbolicNozzle(throat_radius_m=throat_radius, contraction_area_ratio=4.0, exit_area_ratio=40.0,
                            convergent_half_angle_deg=30.0, divergent_half_angle_deg=15.0)


@unittest.skipUnless(finite_rate_available(), "Cantera 3.2 is not installed.")
class NozzleAgainstCantera(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.library = [solve_nozzle_kinetics(reactants=reactants, chamber_pressure_pa=pressure, nozzle=_nozzle(radius), rtol=1.0e-8)
                       for reactants, pressure, radius in CASES]

    def test_the_same_reactions(self) -> None:
        self.assertEqual(_gas(True).n_reactions, len(gri30_h2o2_mechanism().reactions))

    def test_equilibrium_to_the_throat_and_finite_rates_after_it(self) -> None:
        gas = _gas(True)
        for (reactants, pressure, radius), ours in zip(CASES, self.library, strict=True):
            with self.subTest(reactants=reactants, pressure=pressure):
                other = SecondSolution(gas, reactants, pressure, _nozzle(radius))
                self.assertLess(abs(other.chamber_temperature / ours.chamber_temperature_k - 1.0), 1.0e-9)
                self.assertLess(abs(other.throat_flux / ours.mass_flux_throat_kg_m2_s - 1.0), 1.0e-8)
                speed, impulse = other.from_equilibrium(1.1)
                self.assertLess(abs(impulse / ours.vacuum_specific_impulse_s - 1.0), 3.0e-7)
                self.assertLess(abs(speed / ours.exit.velocity_m_s - 1.0), 3.0e-7)
                self.assertLess(abs(gas.T / ours.exit.temperature_k - 1.0), 2.0e-6)
                self.assertLess(abs(gas.P / ours.exit.pressure_pa - 1.0), 2.0e-6)
                for name, fraction in ours.exit.mole_fractions:
                    self.assertLess(abs(_fraction(gas, name) / fraction - 1.0), 2.0e-5, name)

    def test_finite_rates_from_the_chamber_through_the_throat(self) -> None:
        """Slow rates, for which the march passes the sonic point: before it and after it."""
        gas, (reactants, pressure, radius) = _gas(True), CASES[0]
        nozzle = _nozzle(radius)
        ours = solve_nozzle_kinetics(reactants=reactants, chamber_pressure_pa=pressure, nozzle=nozzle, rate_multiplier=0.01, start="chamber",
                                     rtol=1.0e-7)
        other = SecondSolution(gas, reactants, pressure, nozzle, 0.01)
        other.throat_flux = ours.mass_flux_throat_kg_m2_s
        before = [station for station in ours.stations if station.x_m < 0.0 and station.frozen_mach < 0.95][-1]
        after = next(station for station in ours.stations if station.x_m > 0.0 and station.frozen_mach > 1.05)

        other.settle("enthalpy_mass", other.enthalpy, pressure)
        fractions, wanted = gas.Y.copy(), other.throat_flux / nozzle.contraction_area_ratio

        def missing(log_pressure: float) -> float:
            gas.SPY = other.entropy, math.exp(log_pressure), fractions
            return gas.density * other.speed() / wanted - 1.0

        missing(brentq(missing, math.log(0.9 * pressure), math.log(pressure * (1.0 - 1.0e-7)), xtol=1.0e-14))
        state = other.march([math.log(other.speed()), gas.T, *fractions], nozzle.start_x_m, before.x_m)
        self.assertGreater(before.frozen_mach, 0.9)
        self.assertLess(abs(state[1] / before.temperature_k - 1.0), 1.0e-7)
        self.assertLess(abs(math.exp(state[0]) / before.velocity_m_s - 1.0), 2.0e-6)

        gas.TPX = after.temperature_k, after.pressure_pa, dict(after.mole_fractions)
        _, impulse = other.exit([math.log(after.velocity_m_s), after.temperature_k, *gas.Y], after.x_m)
        self.assertLess(abs(impulse / ours.vacuum_specific_impulse_s - 1.0), 1.0e-7)
        for name, fraction in ours.exit.mole_fractions:
            self.assertLess(abs(_fraction(gas, name) / fraction - 1.0), 2.0e-5, name)

    def test_what_the_species_data_change(self) -> None:
        """GRI-Mech's own thermodynamics: little in the impulse, up to a quarter in the OH that is left."""
        gas, impulses, hydroxyl = _gas(False), [], []
        for (reactants, pressure, radius), ours in zip(CASES, self.library, strict=True):
            _, impulse = SecondSolution(gas, reactants, pressure, _nozzle(radius)).from_equilibrium(1.1)
            impulses.append(impulse / ours.vacuum_specific_impulse_s - 1.0)
            hydroxyl.append(_fraction(gas, "OH") / dict(ours.exit.mole_fractions)["OH"] - 1.0)
        self.assertTrue(all(0.0 < change < 3.0e-4 for change in impulses), impulses)
        self.assertTrue(all(-0.30 < change < -0.10 for change in hydroxyl), hydroxyl)


if __name__ == "__main__":
    unittest.main()
