"""Fluid states against the same equations of state with fifty digits.

The library sums closed-form derivatives of a reduced free energy. Here the free energy itself is written once,
as a function of temperature and density, and ``mpmath`` differentiates it. The properties follow from the
textbook definitions, for example ``p = rho^2 da/drho``. An error in a derivative and a loss of digits both show.
"""

from __future__ import annotations

import random
import unittest
from collections.abc import Callable, Iterator
from typing import Any

import mpmath as mp

from rocket_propulsion.core.errors import RocketPropulsionError
from rocket_propulsion.thermodynamics.real_fluids import reference_fluid
from rocket_propulsion.thermodynamics.real_fluids.helmholtz import FluidModel, FluidState

FLUIDS = ("oxygen", "methane", "nitrogen", "parahydrogen", "normal_hydrogen", "helium")


def free_energy(model: FluidModel) -> Callable[[Any, Any], Any]:
    """Molar Helmholtz energy over temperature and molar density."""
    f = mp.mpf

    def energy(temperature: Any, density: Any) -> Any:
        tau, delta = f(model.t_reduce_k) / temperature, density / f(model.rho_reduce_mol_m3)
        ideal, total = model.ideal, mp.log(delta)
        total += f(ideal.a1) + f(ideal.a2) * tau + f(ideal.log_tau) * mp.log(tau)
        total += sum(f(n) * tau ** f(t) for n, t in ideal.power)
        total += sum(f(n) * mp.log(1 - mp.exp(-f(theta) * tau)) for n, theta in ideal.planck_einstein)
        total += sum(f(n) * mp.log(1 + f(g) * mp.exp(-f(theta) * tau)) for n, g, theta in ideal.two_level)
        for term in model.residual.terms:
            value = f(term.n) * delta ** f(term.d) * tau ** f(term.t)
            if term.kind == "exponential":
                value *= mp.exp(-f(term.c) * delta ** f(term.l))
            elif term.kind == "gaussian":
                value *= mp.exp(-f(term.eta) * (delta - f(term.epsilon)) ** 2 - f(term.beta) * (tau - f(term.gamma)) ** 2)
            total += value
        return f(model.gas_constant_j_mol_k) * temperature * total

    return energy


def exact(model: FluidModel, temperature: float, density: float) -> dict[str, Any]:
    """Properties from the free energy by their definitions."""
    energy, point, mass = free_energy(model), (mp.mpf(temperature), mp.mpf(density)), mp.mpf(model.molar_mass_kg_mol)
    t, rho = point
    a = energy(t, rho)
    a_r, a_rr, a_t, a_tt, a_tr = (mp.diff(energy, point, order) for order in ((0, 1), (0, 2), (1, 0), (2, 0), (1, 1)))
    pressure, u, cv = rho**2 * a_r, a - t * a_t, -t * a_tt
    dp_drho, dp_dt = 2 * rho * a_r + rho**2 * a_rr, rho**2 * a_tr
    cp = cv + t * dp_dt**2 / (rho**2 * dp_drho)
    return {"pressure_pa": pressure, "internal_energy_j_kg": u / mass, "enthalpy_j_kg": (u + pressure / rho) / mass,
            "entropy_j_kg_k": -a_t / mass, "cv_j_kg_k": cv / mass, "cp_j_kg_k": cp / mass,
            "speed_of_sound_m_s": mp.sqrt(cp / cv * dp_drho / mass),
            "joule_thomson_k_pa": (t * dp_dt / dp_drho / rho - 1) / (rho * cp),
            "dp_drho_t_pa_m3_kg": dp_drho / mass, "dp_dt_rho_pa_k": dp_dt}


def states(name: str, count: int) -> Iterator[FluidState]:
    """Random states of one phase inside the range of the equation."""
    fluid, chance = reference_fluid(name), random.Random(name)
    model, found = fluid.model, 0
    while found < count:
        temperature = chance.uniform(model.t_min_k, min(model.t_max_k, 6.0 * model.t_crit_k))
        try:
            yield fluid.state_tp(temperature, model.p_max_pa * 10.0 ** chance.uniform(-4.0, 0.0))
        except RocketPropulsionError:
            continue
        found += 1


class FiftyDigits(unittest.TestCase):
    def test_every_property_keeps_ten_digits(self) -> None:
        for name in FLUIDS:
            for state in states(name, 20):
                with self.subTest(fluid=name, temperature_k=state.temperature_k, pressure_pa=state.pressure_pa), mp.workdps(50):
                    for item, value in exact(reference_fluid(name).model, state.temperature_k, state.molar_density_mol_m3).items():
                        self.assertLess(abs(getattr(state, item) - value), 1e-10 * abs(value), item)


if __name__ == "__main__":
    unittest.main()
