"""Boundary layer along a nozzle against exact solutions, plates and a second solver.

Independent references, written here or in ``verification`` and sharing no code with the package:

* similar laminar layers by collocation: flat plates and accelerated flow with cold and hot walls, up to Mach 3;
* a laminar cone in supersonic flow, which is a plate with a third of the length (Mangler);
* measured friction of turbulent plates in the form of Karman and Schoenherr, and its transformation by Van Driest;
* ``verification/nozzle_layer``: the same nozzle in the coordinates of von Mises, integrated by SciPy;
* the forces on the walls of a nozzle against the thrust that the layer leaves at its exit.
"""

from __future__ import annotations

import json
import math
import statistics
import unittest
from itertools import pairwise
from unittest import mock

import numpy as np
import pytest
from scipy.integrate import solve_bvp
from scipy.interpolate import CubicHermiteSpline
from scipy.optimize import brentq

from rocket_propulsion.aerodynamics.boundary_layer import van_driest_ii
from rocket_propulsion.core.constants import MOLAR_GAS_CONSTANT_J_MOL_K
from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.core.numerics import monotone_slopes
from rocket_propulsion.geometry import generate_nozzle_contour
from rocket_propulsion.heat_transfer import nozzle_layer
from rocket_propulsion.heat_transfer.layer_gas import (
    LayerGas,
    PropertySlice,
    cubic_interpolation,
    equilibrium_layer_gas,
    expand,
    frozen_layer_gas,
    perfect_layer_gas,
)
from rocket_propulsion.heat_transfer.nozzle_layer import (
    LayerEdge,
    damping,
    layer_loss,
    nozzle_edge,
    solve_nozzle_layer,
    thickness_behind_cylinder,
    turbulent_prandtl,
)
from rocket_propulsion.thermochemistry.species import get_species
from rocket_propulsion.thermochemistry.transport import mixture_transport_properties
from verification.nozzle_layer import compare

GAMMA, R = 1.2, 370.0
CP = GAMMA * R / (GAMMA - 1.0)
ENGINE = perfect_layer_gas(specific_heat_j_kg_k=CP, gas_constant_j_kg_k=R, chamber_temperature_k=3500.0,
                           viscosity_pa_s=1.0e-4, prandtl_number=0.6, lowest_temperature_k=250.0)


def plate(gas, temperature: float, velocity: float, pressure: float, distances: list[float], *, power: float = 0.0,
          origin: float = 0.0, radius=lambda s: 1.0e6, cosine: float = 1.0) -> LayerEdge:
    """Outer flow ``u ~ (origin + s)^power`` at one temperature, for walls that are no nozzle."""
    table = gas.tables[0]
    enthalpy = table.enthalpy(temperature)
    density = pressure / table.value(table.flow_energy_j_kg, enthalpy)
    viscosity = table.value(table.viscosity_pa_s, enthalpy)
    count, places = len(distances), [origin + s for s in distances]
    return LayerEdge(tuple(distances), tuple(distances), tuple(radius(s) for s in places), (cosine,) * count,
                     (pressure,) * count, (enthalpy,) * count,
                     tuple(velocity * (s**power if power else 1.0) for s in places), (density,) * count,
                     (viscosity,) * count, tuple(power / s if power else 0.0 for s in places), expand(gas, 1.1 * pressure))


def air(chamber: float, prandtl: float, exponent: float, viscosity: float = 1.0e-5, lowest: float = 100.0):
    """Perfect gas with a given viscosity at 300 K."""
    return perfect_layer_gas(specific_heat_j_kg_k=1004.5, gas_constant_j_kg_k=287.0, chamber_temperature_k=chamber,
                             viscosity_pa_s=viscosity * (chamber / 300.0) ** exponent, viscosity_exponent=exponent,
                             prandtl_number=prandtl, lowest_temperature_k=lowest)


def similar_layer(beta: float, wall: float, prandtl: float, exponent: float, eckert: float) -> tuple[float, float]:
    """Wall values ``l f''`` and ``l g' / Pr`` of a similar compressible layer, by collocation.

    ``(l f'')' + f f'' + beta (T/T_e - f'^2) = 0`` and ``(l/Pr g')' + f g' + [2 e/(1+e) l (1 - 1/Pr) f' f'']' = 0`` with
    ``g = I/I_e``, ``e = u^2 / (2 h_e)`` and ``l = (T/T_e)^(exponent - 1)``.
    """
    cold = wall / (1.0 + eckert)

    def rates(_, y):
        f, slope, shear, g, heat = y
        warmth = np.maximum((1.0 + eckert) * g - eckert * slope**2, 0.01)
        ell = warmth ** (exponent - 1.0)
        steep = shear / ell
        rise = prandtl / ell * (heat - (1.0 - 1.0 / prandtl) * 2.0 * eckert / (1.0 + eckert) * slope * shear)
        return np.array([slope, steep, -f * steep - beta * (warmth - slope**2), rise, -f * rise])

    def ends(a, b):
        return np.array([a[0], a[1], a[3] - cold, b[1] - 1.0, b[3] - 1.0])

    eta = np.linspace(0.0, 9.0, 91)
    share = np.tanh(0.8 * eta)
    guess = np.array([eta - share, share, 0.8 * (1.0 - share**2), cold + (1.0 - cold) * share, (1.0 - cold) * (1.0 - share**2)])
    found = solve_bvp(rates, ends, eta, guess, tol=1e-9, max_nodes=20000)
    assert found.success
    return float(found.y[2][0]), float(found.y[4][0])


class LaminarLayers(unittest.TestCase):
    CASES = ((0.0, 1.01, 0.7, 1.0, 0.0), (0.0, 0.5, 0.7, 0.7, 0.0), (1.0 / 3.0, 0.5, 0.7, 0.7, 0.0),
             (1.0, 0.3, 0.7, 0.7, 0.0), (1.0, 1.5, 0.72, 1.0, 0.0), (0.0, 0.4, 0.72, 0.76, 1.8),
             (0.0, 1.0, 0.72, 0.76, 0.8))

    def march(self, case, nodes: int, steps: int) -> tuple[float, float]:
        power, wall, prandtl, exponent, eckert = case
        outer = 300.0
        velocity = math.sqrt(2.0 * eckert * 1004.5 * outer) if eckert else 1.0
        rest = outer * (1.0 + eckert)
        gas = air(1.3 * max(rest, wall * outer), prandtl, exponent, lowest=0.4 * outer * min(1.0, wall))
        origin = 1.0e-3 if power else 0.0
        places = [1.0e-3 * 1.0e3 ** (k / steps) for k in range(steps + 1)]
        distances = [s - origin for s in places] if power else [0.0, *places]
        edge = plate(gas, outer, velocity, 1.0e5, distances, power=power, origin=origin)
        density, viscosity = edge.density_kg_m3[0], edge.viscosity_pa_s[0]
        first = 0.4 * math.sqrt(viscosity * origin / (density * edge.velocity_m_s[0])) if power else None
        layer = solve_nozzle_layer(gas, edge, wall * outer, closure="laminar", nodes=nodes, inlet_momentum_thickness_m=first)
        end = layer.stations[-1]
        xi = density * velocity * viscosity / (power + 1.0)
        unit = math.sqrt(2.0 * xi) / (density * velocity * viscosity)
        return end.wall_shear_pa * unit / velocity, end.heat_flux_w_m2 * unit / (1004.5 * outer * (1.0 + eckert))

    @pytest.mark.ykn_claim("rpl.nozzle_layer#similar_layers", scope={"case": {"set": ["plates, wedges and stagnation points"]}},
                           oracle={"kind": "exact_solution", "revision": "similar solutions, solved as boundary value problems (SciPy)"})
    def test_similar_layers(self):
        """Shear and heat flux of every family within a thousandth."""
        for case in self.CASES:
            with self.subTest(case=case):
                exact = similar_layer(2.0 * case[0] / (case[0] + 1.0), *case[1:4], case[4])
                coarse, fine = (self.march(case, n, n) for n in (60, 120))
                for k in range(2):
                    self.assertAlmostEqual(fine[k] / exact[k], 1.0, delta=1e-3)
                    self.assertAlmostEqual(coarse[k] / exact[k], 1.0, delta=2.5e-3)

    def test_the_closed_forms_of_blasius_and_pohlhausen(self):
        shear, heat = similar_layer(0.0, 0.999, 0.7, 1.0, 0.0)
        self.assertAlmostEqual(shear, 0.469600, places=5)
        self.assertAlmostEqual(heat / 0.001, 0.292680 * math.sqrt(2.0) / 0.7, places=2)

    @pytest.mark.ykn_claim("rpl.nozzle_layer#similar_layers", scope={"case": {"set": ["cone"]}}, oracle={"kind": "exact_solution", "revision": "Mangler's transformation"})
    def test_a_cone_is_a_plate_of_a_third_of_the_length(self):
        """Mangler: with ``r ~ s`` and constant edge conditions, shear and heat are ``sqrt(3)`` times those of a plate."""
        gas = air(900.0, 0.72, 0.76)
        distances = [0.0] + [1.0e-3 * 1.0e3 ** (k / 120) for k in range(121)]
        flat = plate(gas, 300.0, 900.0, 1.0e5, distances)
        # The cone begins with the radius that keeps the first station out of its tip.
        cone = plate(gas, 300.0, 900.0, 1.0e5, distances, radius=lambda s: 50.0 * (s + 1.0e-5))
        ends = [solve_nozzle_layer(gas, edge, 250.0, closure="laminar", nodes=120).stations[-1] for edge in (flat, cone)]
        for name in ("wall_shear_pa", "heat_flux_w_m2"):
            self.assertAlmostEqual(getattr(ends[1], name) / getattr(ends[0], name), math.sqrt(3.0), delta=2e-3)
        self.assertAlmostEqual(ends[1].momentum_thickness_m / ends[0].momentum_thickness_m, 1.0 / math.sqrt(3.0), delta=1e-3)


def karman_schoenherr(momentum_reynolds: float) -> float:
    """Local friction of a smooth plate: Hopkins (NASA TN D-6945), Eqs. (1), (2) and (5) solved for ``Re_theta``."""
    def average(reynolds):
        return brentq(lambda c: 0.242 / math.sqrt(c) - math.log10(reynolds * c), 1e-5, 0.05)
    reynolds = math.exp(brentq(lambda t: 0.5 * average(math.exp(t)) * math.exp(t) - momentum_reynolds, 8.0, 23.0))
    mean = average(reynolds)
    return 0.242 * mean / (0.242 + 0.8686 * math.sqrt(mean))


class TurbulentPlates(unittest.TestCase):
    def run_plate(self, mach: float, wall: float, closure: str = "mixing_length", nodes: int = 100):
        outer = 220.0
        velocity = mach * math.sqrt(1.4 * 287.0 * outer)
        rest = outer * (1.0 + 0.2 * mach**2)
        gas = air(1.1 * max(rest, wall * outer), 0.72, 0.76, lowest=100.0)
        distances = [0.0] + [2.0e-3 * 1.0e3 ** (k / 100) for k in range(101)]
        edge = plate(gas, outer, velocity, 5.0e4, distances)
        return edge, solve_nozzle_layer(gas, edge, wall * outer, closure=closure, nodes=nodes)

    def test_friction_of_a_plate_at_low_speed(self):
        """Against the formula through the measurements from ``Re_theta`` 2000 on.

        The mixing length stays within 3.5 %. The two-layer viscosity with the constants of its report gives 6 to 10 % less
        friction; a separate program for a plate without heat found the same 6 to 9 %.
        """
        for closure, low, high in (("mixing_length", 0.965, 1.035), ("two_layer", 0.89, 0.95)):
            edge, layer = self.run_plate(0.3, 1.05, closure)
            dynamic = 0.5 * edge.density_kg_m3[0] * edge.velocity_m_s[0] ** 2
            places = [item for item in layer.stations if item.momentum_reynolds_number > 2000.0]
            self.assertGreater(places[-1].momentum_reynolds_number, 1.0e4)
            for item in places[::8]:
                with self.subTest(closure=closure, reynolds=round(item.momentum_reynolds_number)):
                    ratio = item.wall_shear_pa / dynamic / karman_schoenherr(item.momentum_reynolds_number)
                    self.assertTrue(low < ratio < high, ratio)

    def test_friction_of_a_cold_plate_at_low_speed(self):
        """What a very cold wall does, at the same ``Re_theta`` as the theory of Van Driest.

        The closures differ in the units of the sublayer. With density and viscosity of the wall the friction follows the theory. With a local
        viscosity it is a fifth to a third lower at 0.2 times the temperature of the gas, and so was the heat flux of a chamber
        (``validation/nasa_plug_chamber``).
        """
        for closure, wall, low, high in (("mixing_length", 0.6, 0.89, 0.96), ("two_layer", 0.6, 0.85, 0.92), ("mixing_length", 0.3, 0.72, 0.82),
                                         ("two_layer", 0.3, 0.79, 0.88), ("mixing_length", 0.2, 0.62, 0.73), ("two_layer", 0.2, 0.75, 0.85),
                                         ("two_layer_wall", 0.6, 0.90, 1.0), ("two_layer_wall", 0.3, 0.96, 1.09), ("two_layer_wall", 0.2, 0.99, 1.12)):
            outer, velocity = 1000.0, 0.2 * math.sqrt(1.4 * 287.0 * 1000.0)
            edge = plate(air(1100.0, 0.72, 0.76, lowest=0.9 * wall * outer), outer, velocity, 1.0e6, [0.0] + [2.0e-3 * 10.0 ** (k / 25) for k in range(80)])
            layer = solve_nozzle_layer(air(1100.0, 0.72, 0.76, lowest=0.9 * wall * outer), edge, wall * outer, closure=closure)
            dynamic = 0.5 * edge.density_kg_m3[0] * velocity**2
            places = [item for item in layer.stations if 3000.0 < item.momentum_reynolds_number < 15000.0]
            self.assertGreater(len(places), 5)
            for item in places[::5]:
                def far(reynolds, wall=wall, item=item):
                    return self.theory(math.exp(reynolds), wall).momentum_reynolds - item.momentum_reynolds_number

                ratio = item.wall_shear_pa / dynamic / self.theory(math.exp(brentq(far, 8.0, 22.0)), wall).local_skin_friction
                with self.subTest(closure=closure, wall=wall, reynolds=round(item.momentum_reynolds_number)):
                    self.assertTrue(low < ratio < high, ratio)

    @staticmethod
    def theory(reynolds_x: float, wall: float):
        return van_driest_ii(mach=0.2, edge_temperature_k=1000.0, reynolds_x=reynolds_x, wall_temperature_k=1000.0 * wall,
                             viscosity_law="power", viscosity_exponent=0.76)

    def test_heat_of_a_plate_at_low_speed(self):
        """Stanton number within 5 % of ``0.0287 Pr^-0.4 Re_x^-0.2`` (Kays and Crawford's form of the measurements)."""
        edge, layer = self.run_plate(0.3, 1.2)
        flow = edge.density_kg_m3[0] * edge.velocity_m_s[0] * 1004.5
        for item in layer.stations[60::10]:
            reynolds = item.distance_m * edge.density_kg_m3[0] * edge.velocity_m_s[0] / edge.viscosity_pa_s[0]
            self.assertAlmostEqual(item.heat_transfer_coefficient_w_m2_k / flow / (0.0287 * 0.72**-0.4 * reynolds**-0.2),
                                   1.0, delta=0.05)

    def test_friction_at_supersonic_speed_against_van_driest(self):
        """Mach 2 to 4 with walls from cold to nearly adiabatic, compared at the same ``Re_theta``."""
        for mach, share in ((2.0, 1.0), (3.0, 0.5), (4.0, 0.4)):
            adiabatic = 1.0 + 0.88 * 0.2 * mach**2
            edge, layer = self.run_plate(mach, share * adiabatic)
            dynamic = 0.5 * edge.density_kg_m3[0] * edge.velocity_m_s[0] ** 2
            for item in layer.stations[70::10]:
                def far(reynolds, mach=mach, share=share, item=item, adiabatic=adiabatic):
                    return van_driest_ii(mach=mach, edge_temperature_k=220.0, reynolds_x=math.exp(reynolds),
                                         wall_temperature_k=share * adiabatic * 220.0, viscosity_law="power",
                                         viscosity_exponent=0.76).momentum_reynolds - item.momentum_reynolds_number
                x = math.exp(brentq(far, 10.0, 22.0))
                theory = van_driest_ii(mach=mach, edge_temperature_k=220.0, reynolds_x=x,
                                       wall_temperature_k=share * adiabatic * 220.0, viscosity_law="power",
                                       viscosity_exponent=0.76).local_skin_friction
                with self.subTest(mach=mach, share=share, reynolds=round(item.momentum_reynolds_number)):
                    self.assertAlmostEqual(item.wall_shear_pa / dynamic / theory, 1.0, delta=0.08)


class WallsThatTakeNoHeat(unittest.TestCase):
    """The temperature that an uncooled wall takes, and a wall that is cooled from some place on."""

    def plate(self, closure: str, wall, mach: float, prandtl: float = 0.72):
        outer = 250.0
        gas = air(1.3 * outer * (1.0 + 0.2 * mach**2), prandtl, 0.76)
        distances = [0.0] + [2.0e-3 * 1.0e3 ** (k / 150) for k in range(151)]
        edge = plate(gas, outer, mach * math.sqrt(1.4 * 287.0 * outer), 1.0e5, distances)
        return edge, solve_nozzle_layer(gas, edge, wall, closure=closure, nodes=100)

    def test_recovery_factor(self):
        """``Pr^(1/2)`` in laminar flow within half a per cent.

        In turbulent flow of air 0.88 to 0.90 are measured. The mixing length gives 0.91, and the constant turbulent
        Prandtl number of 0.95 of the other closure 0.94.
        """
        for mach in (0.8, 2.0):
            for closure, low, high in (("laminar", 0.844, 0.853), ("mixing_length", 0.90, 0.92), ("two_layer", 0.93, 0.95)):
                _, layer = self.plate(closure, lambda x: None, mach)
                end = layer.stations[-1]
                found = (end.wall_temperature_k / 250.0 - 1.0) / (0.2 * mach**2)
                with self.subTest(mach=mach, closure=closure):
                    self.assertTrue(low < found < high, found)
                    self.assertEqual((end.heat_flux_w_m2, layer.heat_load_w), (0.0, 0.0))

    def test_cooling_that_begins_later(self):
        """An unheated length ``a`` multiplies the heat flux at ``x`` by ``(1 - (a/x)^n)^-m``.

        The exponents 3/4 and 1/3 of laminar flow come from the integral method, 9/10 and 1/9 from measurements in
        turbulent flow (Kays and Crawford). Both are approximations; far behind the place the ratio must be one.
        """
        begin = 0.2
        for closure, n, m, error in (("laminar", 0.75, 1.0 / 3.0, 0.025), ("mixing_length", 0.9, 1.0 / 9.0, 0.06)):
            _, whole = self.plate(closure, 200.0, 0.3)
            _, late = self.plate(closure, lambda x: None if x < begin else 200.0, 0.3)
            first = max(item.x_m for item in late.stations if item.heat_flux_w_m2 == 0.0)
            for x in (0.3, 0.5, 1.0, 1.9):
                expected = (1.0 - (first / x) ** n) ** -m
                with self.subTest(closure=closure, x=x):
                    self.assertAlmostEqual(late.along(x, "heat_flux_w_m2") / whole.along(x, "heat_flux_w_m2") / expected, 1.0,
                                           delta=error if x < 1.5 else 0.15 * error)
            self.assertLess(late.energy_error, 0.01)


class Closure(unittest.TestCase):
    def test_damping(self):
        """Eq. (2.24) of CR-2742: 25 without pressure gradient, thicker in accelerated flow, never negative."""
        self.assertAlmostEqual(1.0 / damping(0.0), 25.0)
        self.assertAlmostEqual(1.0 / damping(-0.01), 25.0 / (1.0 - 7.1 * 4.25 * 0.01))
        self.assertAlmostEqual(1.0 / damping(0.01), 25.0 / (1.0 + 7.1 * 2.9 * 0.01))
        self.assertEqual(damping(-1.0), 0.0)

    def test_turbulent_prandtl_number(self):
        """Eq. (2.37): 0.86 far from the wall, twice that next to it."""
        self.assertAlmostEqual(turbulent_prandtl(1.0e7), 0.86, places=4)
        self.assertAlmostEqual(turbulent_prandtl(0.0), 1.72)
        self.assertAlmostEqual(turbulent_prandtl(1.0e-6), 1.72, places=5)
        a, x = math.sqrt(1.0 / 0.86), 0.2 * 30.0
        self.assertAlmostEqual(turbulent_prandtl(30.0), 1.0 / (0.5 * a**2 + a * x - x**2 * (1.0 - math.exp(-a / x))))

    def test_eddy_viscosity_of_every_cell(self):
        """A profile of the seventh root over a cold wall: the laws of both reports written with NumPy, cell by cell, for all closures."""
        eta = np.array(nozzle_layer._grid(80, 1.0e-4))
        u, y = np.minimum(eta / 0.6, 1.0) ** (1.0 / 7.0), 0.008 * eta + 0.002 * eta**2
        place = mock.Mock(velocity=1200.0, density=2.0, viscosity=8.0e-5, gradient=3.0)
        rho, mu, shear, delta = 2.0 * (4.0 - 3.0 * u), 8.0e-5 * (0.4 + 0.6 * u), 900.0, 0.012
        friction, kinematic = math.sqrt(shear / rho[0]), mu[0] / rho[0]
        # In units of the wall the pressure gradient is dp/ds nu/(rho u_tau^3), with dp/ds = -rho_e u_e du_e/ds and du_e/ds = 3 u_e per metre.
        gradient = -2.0 * 1200.0 * (3.0 * 1200.0) * kinematic / (rho[0] * friction**3)
        middle, dense, viscous = (0.5 * (column[1:] + column[:-1]) for column in (y, rho, mu))
        factor = 1200.0 / (2.0 * delta)

        momentum = 2.0 * 1200.0 * delta * np.trapezoid(u * (1.0 - u), eta) / 8.0e-5
        outer = max(0.085, 0.25 * momentum**-0.125 * 2.942 * 0.34) * np.interp(0.99, u[:np.argmax(u) + 1], y[:np.argmax(u) + 1])
        inner = 0.41 * middle * (1.0 - np.exp(-middle * friction * dense / viscous * damping(0.7 * gradient)))
        share = np.clip((outer / 0.41 - y[:-1]) / np.diff(y), 0.0, 1.0)  # of the cell in which the outer law begins
        expected = {"mixing_length": dense**2 * (share * inner**2 + (1.0 - share) * outer**2) * factor}

        steep, thickness = np.diff(u) / np.diff(eta), np.interp(0.995, u[:np.argmax(u) + 1], y[:np.argmax(u) + 1])
        wake = dense * 0.0168 * 1200.0 * np.trapezoid(1.0 - u, y) * 0.5 * np.array([1.0 - math.erf(5.0 * (value / thickness - 0.78)) for value in middle])
        for name, depth in (("two_layer", middle * np.sqrt(shear * dense) / viscous), ("two_layer_wall", middle * friction / kinematic)):
            inner = (0.4 * middle * dense * (1.0 - np.exp(-depth / 26.0))) ** 2 * factor
            first = int(np.argmax(inner * steep > wake))
            self.assertTrue(5 < first < 70)
            expected[name] = np.where(np.arange(80) < first, inner, wake / np.maximum(steep, 1.0e-12))

        for name, wanted in expected.items():
            asked = []
            march = nozzle_layer._March(1.0, 1.0, eta.tolist(), name, None)
            found, effective = march._mixing(place, delta, u.tolist(), (rho.tolist(), mu.tolist(), []), y.tolist(), shear,
                                             lambda *values, asked=asked: asked.append(values) or 0.7 * values[0])
            np.testing.assert_allclose(asked, [(gradient, friction, kinematic)], rtol=1e-12)
            self.assertEqual((found[0], effective), (0.0, 0.7 * asked[0][0]))
            np.testing.assert_allclose(found[1:], wanted, rtol=1e-10, err_msg=name)


    def test_what_carries_momentum_and_heat(self):
        """Every cell by hand from chosen properties and a chosen eddy viscosity, with the radius that changes across the layer and all choices of the turbulent
        Prandtl number."""
        chance = np.random.default_rng(20261226)
        eta = np.array(nozzle_layer._grid(40, 1.0e-3))
        u, delta, place = np.sort(chance.uniform(0.0, 1.0, 41)), 0.01, mock.Mock(density=2.0, velocity=1200.0)
        rho, mu, prandtl, ratio, eddy = (chance.uniform(low, high, 41) for low, high in ((2.0, 8.0), (3e-5, 8e-5), (0.5, 0.8), (0.6, 1.0), (0.0, 2e-3)))
        eddy[0] = 0.0
        across, slope = np.diff(eta), np.diff(u) / np.diff(eta)

        def mean(values: np.ndarray) -> np.ndarray:
            return 0.5 * (values[1:] + values[:-1])

        unit = 2.0**2 * 1200.0 * delta**2
        viscous, turbulent = mean(ratio**2 * rho * mu) / unit, eddy[1:] * slope * mean(ratio)
        added = mean(ratio**2 * rho) / unit * turbulent
        conduction = np.array([1.0 / turbulent_prandtl(value) for value in turbulent * mean(prandtl) / mean(mu)])
        for closure, given, inverse, factor in (("mixing_length", None, conduction, 2.0), ("mixing_length", 0.8, 1.25, 2.0), ("two_layer", None, 1.0 / 0.95, 1.0),
                                                ("two_layer_wall", 0.8, 1.25, 1.0), ("laminar", None, 0.0, None)):
            march = nozzle_layer._March(1.0, 1.0, eta.tolist(), closure, given)
            march._properties = lambda *_: (rho.tolist(), mu.tolist(), prandtl.tolist())
            march._distance = lambda *_: ([], ratio.tolist())
            march._mixing = mock.Mock(return_value=(eddy.tolist(), -0.5))
            found = march._fluxes(place, delta, u.tolist(), [], factor is not None, mock.Mock())
            eddies = 0.0 if factor is None else added
            np.testing.assert_allclose(found.plain[1:], viscous + eddies, rtol=1e-13)
            np.testing.assert_allclose(found.steep[1:], viscous + (factor or 0.0) * eddies, rtol=1e-13)
            np.testing.assert_allclose(found.rest[1:], added * slope if factor == 2.0 else np.zeros(40), rtol=1e-13)
            np.testing.assert_allclose(found.heat[1:], viscous / mean(prandtl) + eddies * inverse, rtol=1e-9)
            if factor is not None:
                shear = march._mixing.call_args.args[5]  # mu du/dy at the wall, where dy is rho_e/rho D d(eta)
                self.assertAlmostEqual(shear / (mu[0] * 1200.0 * (u[1] - u[0]) / (across[0] * 2.0 / rho[0] * delta)), 1.0, delta=1e-12)


class Gas(unittest.TestCase):
    def test_expansion_of_a_perfect_gas(self):
        flow = expand(ENGINE, 7.0e6)
        for mach in (0.1, 0.5, 1.5, 3.0):
            ratio = 1.0 + 0.1 * mach**2
            place = math.log(ratio) * GAMMA / (GAMMA - 1.0)
            pressure, enthalpy, velocity, density = flow.state(place)
            self.assertAlmostEqual(enthalpy / (CP * 3500.0 / ratio), 1.0, delta=1e-10)
            self.assertAlmostEqual(velocity / (mach * math.sqrt(GAMMA * R * 3500.0 / ratio)), 1.0, delta=1e-9)
            self.assertAlmostEqual(density / (pressure * ratio / (R * 3500.0)), 1.0, delta=1e-9)
            area = (2.0 / 2.2 * ratio) ** 5.5 / mach
            self.assertAlmostEqual(flow.place_of_area_ratio(area, mach > 1.0), place, delta=1e-8)
        self.assertAlmostEqual(flow.throat_mass_flux_kg_m2_s,
                               7.0e6 * math.sqrt(GAMMA / (R * 3500.0)) * (2.0 / 2.2) ** 5.5, delta=1e-6)

    def test_where_the_expansion_ends(self):
        """At the asked pressure ratio, or where the table ends. A larger area is refused."""
        for ratio, coldest in ((1.0e-3, 3500.0 * 1.0e-3 ** (1.0 / 6.0)), (1.0e-9, 250.0)):
            flow = expand(ENGINE, 7.0e6, lowest_pressure_ratio=ratio)
            last = (len(flow.density_kg_m3) - 1) * flow.step
            self.assertAlmostEqual(flow.enthalpy_j_kg[-1] / (CP * coldest), 1.0, delta=2e-3)
            largest = flow.throat_mass_flux_kg_m2_s / flow.mass_flux(last)
            self.assertAlmostEqual(flow.place_of_area_ratio(0.9999 * largest, True), last, delta=1e-3)
            with self.assertRaises(DomainError) as caught:
                flow.place_of_area_ratio(1.0001 * largest, True)
            self.assertEqual(caught.exception.code, "outside_property_table")
        self.assertEqual(flow.place_of_area_ratio(1.0, True), flow.throat)

    def test_places_in_a_table(self):
        """Straight lines between the nodes, and the last ones go on beyond the ends."""
        table = PropertySlice(100.0, 50.0, (300.0, 320.0, 350.0, 390.0), (1.0,) * 4, (2.0, 3.0, 5.0, 9.0), (0.7,) * 4)
        for enthalpy, place, viscosity in ((100.0, (0, 0.0), 2.0), (175.0, (1, 0.5), 4.0), (249.0, (2, 0.98), 8.92), (250.0, (2, 1.0), 9.0),
                                           (300.0, (2, 2.0), 13.0), (75.0, (0, -0.5), 1.5)):
            with self.subTest(enthalpy=enthalpy):
                index, weight = table.place(enthalpy)
                self.assertEqual(index, place[0])
                self.assertAlmostEqual(weight, place[1], delta=1e-12)
                self.assertAlmostEqual(table.value(table.viscosity_pa_s, enthalpy), viscosity, delta=1e-12)
        for temperature, enthalpy in ((300.0, 100.0), (335.0, 175.0), (350.0, 200.0), (390.0, 250.0)):
            self.assertAlmostEqual(table.enthalpy(temperature), enthalpy, delta=1e-12)
        for temperature in (299.9, 390.1):
            with self.assertRaises(DomainError):
                table.enthalpy(temperature)

    def test_between_two_pressures(self):
        """Linear in the logarithm of the pressure, and constant beyond the ends."""
        def slice_of(value: float) -> PropertySlice:
            return PropertySlice(0.0, 1.0, (value, 2.0 * value), (3.0 * value,) * 2, (4.0 * value,) * 2, (5.0 * value,) * 2)

        gas = LayerGas("test", "equilibrium", 1.0, 1.0, (1.0e4, 1.0e6, 4.0e6), (slice_of(1.0), slice_of(2.0), slice_of(5.0)))
        for pressure, value in ((1.0e3, 1.0), (1.0e4, 1.0), (1.0e5, 1.5), (1.0e6, 2.0), (2.0e6, 3.5), (4.0e6, 5.0), (9.0e6, 5.0)):
            found = gas.at(pressure)
            for column, times in ((found.temperature_k, 1.0), (found.flow_energy_j_kg, 3.0), (found.viscosity_pa_s, 4.0), (found.prandtl_number, 5.0)):
                self.assertAlmostEqual(column[0], times * value, delta=1e-12)

    def test_frozen_gas(self):
        """The table gives back enthalpy, viscosity and Prandtl number, and the expansion keeps the entropy."""
        shares = {"H2O": 0.6, "H2": 0.35, "OH": 0.05}
        gas = frozen_layer_gas(shares, chamber_temperature_k=3200.0)
        table = gas.tables[0]
        mass = sum(share * get_species(name).molecular_mass_kg_mol for name, share in shares.items())
        for temperature in (450.0, 777.0, 1501.0, 2900.0):
            enthalpy = sum(x * get_species(n).properties(temperature).enthalpy_molar_j_mol for n, x in shares.items()) / mass
            self.assertAlmostEqual(table.value(table.temperature_k, enthalpy) / temperature, 1.0, delta=2e-5)
            direct = mixture_transport_properties(shares, temperature, reacting=False, allow_extrapolation=True)
            self.assertAlmostEqual(table.value(table.viscosity_pa_s, enthalpy) / direct.viscosity_pa_s, 1.0, delta=2e-4)
            self.assertAlmostEqual(table.value(table.prandtl_number, enthalpy) / direct.frozen_prandtl, 1.0, delta=2e-4)

        def entropy(temperature, pressure):
            molar = sum(x * get_species(n).properties(temperature).entropy_molar_j_mol_k for n, x in shares.items())
            return (molar - MOLAR_GAS_CONSTANT_J_MOL_K * math.log(pressure / 1.0e5)) / mass

        flow = expand(gas, 5.0e6)
        start = entropy(3200.0, 5.0e6)
        for place in (0.3, 1.5, 4.0):
            pressure, enthalpy, _, _ = flow.state(place)
            temperature = table.value(table.temperature_k, enthalpy)
            self.assertAlmostEqual(entropy(temperature, pressure) / start, 1.0, delta=1e-6)

    @pytest.mark.filterwarnings("ignore")
    def test_equilibrium_gas_against_the_solver_for_nozzles(self):
        """Characteristic velocity and exit velocity of the equilibrium expansion, solved without the table."""
        from rocket_propulsion.thermochemistry.equilibrium import (
            EquilibriumProblem,
            LocalEquilibriumProvider,
        )

        reactants = {"H2": 1.0, "O2": 0.35}
        gas = equilibrium_layer_gas(reactants, chamber_pressure_pa=5.0e6, lowest_pressure_pa=5.0e4)
        self.assertEqual(len(gas.pressures_pa), 12)
        for k, pressure in enumerate(gas.pressures_pa):
            self.assertAlmostEqual(pressure / (5.0e4 * 100.0 ** (k / 11.0)), 1.0, delta=1e-12)
        solver = LocalEquilibriumProvider()
        chamber = solver.solve(EquilibriumProblem.hp(reactants, pressure_pa=5.0e6))
        flow = expand(gas, 5.0e6)
        for place in (0.5, 1.5, 3.5):
            state = solver.solve(EquilibriumProblem.sp(reactants, pressure_pa=5.0e6 * math.exp(-place),
                                                       target_entropy_j_k=chamber.entropy_j_k))
            velocity = math.sqrt(2.0 * (chamber.enthalpy_j - state.enthalpy_j) / chamber.total_mass_kg)
            density = state.pressure_pa / (state.gas_constant_j_kg_k * state.temperature_k)
            _, _, found, dense = flow.state(place)
            self.assertAlmostEqual(found / velocity, 1.0, delta=1e-4)
            self.assertAlmostEqual(dense / density, 1.0, delta=2e-4)

    def test_the_composition_of_a_cold_gas_is_frozen(self):
        """Fuel-rich gas of methane and oxygen. Below the freezing temperature the table is that of the composition which equilibrium has there. At 600 K
        equilibrium would have made methane out of it."""
        from rocket_propulsion.thermochemistry.equilibrium import (
            EquilibriumProblem,
            LocalEquilibriumProvider,
        )

        reactants, pressure, solver = {"CH4": 1.0, "O2": 1.5}, 1.0e7, LocalEquilibriumProvider()
        methane = {value: next((item.mole_fraction for item in solver.solve(EquilibriumProblem.tp(reactants, temperature_k=value, pressure_pa=pressure)).species
                                if item.species == "CH4"), 0.0) for value in (600.0, 1000.0, 1500.0)}
        self.assertGreater(methane[600.0], 0.09)
        self.assertAlmostEqual(methane[1000.0], 0.05, delta=0.005)  # as the documentation of the function says
        self.assertAlmostEqual(methane[1500.0], 1.0e-4, delta=0.5e-4)
        for freezing, options in ((1500.0, {}), (1800.0, {"freezing_temperature_k": 1800.0})):
            gas = equilibrium_layer_gas(reactants, chamber_pressure_pa=pressure, lowest_pressure_pa=1.0e5, pressures=3, **options)
            state = solver.solve(EquilibriumProblem.tp(reactants, temperature_k=freezing, pressure_pa=pressure))
            frozen = frozen_layer_gas({item.species: item.mole_fraction for item in state.species}, chamber_temperature_k=freezing)
            table, alone = gas.at(pressure), frozen.at(pressure)
            for temperature in (380.0, 420.0, 600.0, 1200.0):
                enthalpy = alone.enthalpy(temperature)
                for column in ("temperature_k", "flow_energy_j_kg", "viscosity_pa_s", "prandtl_number"):
                    ours, theirs = (item.value(getattr(item, column), enthalpy) for item in (table, alone))
                    self.assertAlmostEqual(ours / theirs, 1.0, delta=1e-3, msg=f"{column} at {temperature} K, frozen at {freezing} K")

    def test_the_freezing_temperature_matters_little(self):
        """Heat flux at the throat for freezing at 1250 and at 1800 K: 2.5 % apart for methane, less than 0.02 % for hydrogen."""
        wall = generate_nozzle_contour(contour="conical", throat_area_m2=0.01, area_ratio=4.0, gamma=1.2, station_count=41).stations
        for reactants, pressure, apart, tolerance in (({"CH4": 1.0, "O2": 1.5}, 1.0e7, 0.025, 0.004), ({"H2": 1.0, "O2": 0.35}, 7.0e6, 0.0, 2e-4)):
            fluxes = []
            for freezing in (1250.0, 1800.0):
                gas = equilibrium_layer_gas(reactants, chamber_pressure_pa=pressure, lowest_pressure_pa=1.0e5, freezing_temperature_k=freezing)
                edge = nozzle_edge(gas, pressure, [item.x_m for item in wall], [item.radius_m for item in wall])
                fluxes.append(solve_nozzle_layer(gas, edge, 800.0).along(0.0, "heat_flux_w_m2"))
            self.assertAlmostEqual(fluxes[0] / fluxes[1] - 1.0, apart, delta=tolerance)

    def test_the_tables_reach_the_coldest_temperature_at_every_pressure(self):
        """Also where the frozen composition depends on the pressure. If it depends on it too strongly, that is an error and no gap in the table."""
        rich = {"CH4": 1.0, "O2": 1.2}
        for coldest in (300.0, 380.0, 500.0):
            gas = equilibrium_layer_gas(rich, chamber_pressure_pa=1.0e7, lowest_pressure_pa=2.0e4, lowest_temperature_k=coldest, pressures=4)
            for pressure in (2.0e4, 1.0e5, 3.0e6, 1.0e7):
                self.assertLess(gas.at(pressure).temperature_k[0], coldest * (1.0 + 1e-9))
                gas.at(pressure).enthalpy(coldest * (1.0 + 1e-9))
        with self.assertRaises(DomainError) as refused:
            equilibrium_layer_gas(rich, chamber_pressure_pa=1.0e7, lowest_pressure_pa=2.0e4, freezing_temperature_k=1000.0, pressures=4)
        self.assertEqual((refused.exception.code, refused.exception.field), ("freezing_too_cold", "freezing_temperature_k"))


class Steps(unittest.TestCase):
    """What the march along the wall does between two stations."""

    def test_long_straight_walls_beside_a_finely_drawn_throat(self):
        """A cylinder and two cones given by their ends. The cubic through these points alone swings away from the straight walls. The points that are added
        lie on them, and with them it stays within the stated 2 % of the radius."""
        turns = np.linspace(-0.7, 0.26, 25)
        x, r = 0.05 * np.sin(turns), 0.05 + 0.05 * (1.0 - np.cos(turns))
        cone, exit_x = (0.12 - r[0]) / math.tan(0.7), 0.6
        xs = [x[0] - cone - 0.4, x[0] - cone, *x, exit_x]
        rs = [0.12, 0.12, *r, r[-1] + math.tan(0.26) * (exit_x - x[-1])]
        found_x, found_r = nozzle_layer._graded(xs, rs)
        self.assertLess(set(xs), set(found_x))
        self.assertEqual(sorted(found_x), list(found_x))
        np.testing.assert_allclose(found_r, np.interp(found_x, xs, rs), atol=1e-15)
        places = np.concatenate([np.linspace(xs[0], xs[2], 200), np.linspace(xs[-2], xs[-1], 200)])
        straight = np.interp(places, xs, rs)
        strayed = [np.max(np.abs(np.array(cubic_interpolation(*wall, places.tolist())) / straight - 1.0)) for wall in ((xs, rs), (found_x, found_r))]
        self.assertGreater(strayed[0], 0.1)
        self.assertLess(strayed[1], 1.3 * nozzle_layer.STRAY)

    def test_a_table_between_its_points(self):
        """Measured wall pressures at a few places: the cubic with the limited slopes, as SciPy evaluates it, and never outside its neighbours."""
        x, y = [0.0, 0.1, 0.4, 0.5, 0.9, 1.5], [0.0, 0.3, 0.35, 0.35, 2.0, 2.2]
        places = np.linspace(0.0, 1.5, 61)
        found = nozzle_layer._monotone(x, y, places.tolist())
        np.testing.assert_allclose(found, CubicHermiteSpline(x, y, monotone_slopes(x, y))(places), atol=1e-14)
        self.assertTrue(all(b > a - 1e-14 for a, b in pairwise(found)))

    def followed(self, edge: LayerEdge, wall, **options) -> list[tuple]:
        """Every accepted step: the march before it (place, origin, limit, heat, exchanged), and the layers at both of its ends."""
        rows, towards = [], nozzle_layer._Wall.towards

        def watched(self, end, place_at):
            before, first, state = self.now, self.before is None, (self.origin, self.longest, self.heat, self.exchanged)
            after = towards(self, end, place_at)
            rows.append((state, before, after, first, end, self.heat, self.exchanged))
            return after

        with mock.patch.object(nozzle_layer._Wall, "towards", watched):
            solve_nozzle_layer(ENGINE, edge, wall, **options)
        return rows

    def test_length_of_a_step(self):
        """At most 12 % of the distance run, and no needlessly short one: three stations far apart on a plate."""
        rows = self.followed(plate(ENGINE, 3400.0, 600.0, 3.0e6, [0.0, 0.1, 1.0, 4.0]), 800.0)
        self.assertGreater(len(rows), 40)
        for (origin, longest, _, _), before, after, _, end, _, _ in rows:
            here, ds = before.place.s, after.place.s - before.place.s
            allowed = min(0.12 * (here - origin), longest)
            self.assertLessEqual(ds, max(allowed, 0.0) * (1.0 + 1e-9) if end - here > allowed else (end - here) * (1.0 + 1e-9))
            self.assertGreaterEqual(ds, min(0.5 * (end - here), allowed) * (1.0 - 1e-9))

    def test_heat_of_a_step(self):
        """The first one takes the heat flux at its end, the others the mean of both ends; the layer brings what it lost before its start."""
        x, r = compare.wall()
        edge = nozzle_edge(ENGINE, 7.0e6, x, r)
        rows = self.followed(edge, [(-0.2, 900.0), (0.0, 700.0), (0.2, 900.0)])
        self.assertAlmostEqual(rows[0][0][2] / (2.0 * math.pi * rows[0][1].deficit), 1.0, delta=1e-12)
        self.assertEqual([row[3] for row in rows[:3]], [True, False, False])
        for (_, _, heat, exchanged), before, after, first, _, later, gone in rows:
            one, two = (item.place.radius * item.heat for item in (before, after))
            taken = math.pi * (after.place.s - before.place.s) * (2.0 * two if first else one + two)
            self.assertAlmostEqual((later - heat) / taken, 1.0, delta=1e-6)
            self.assertAlmostEqual((gone - exchanged) / abs(taken), 1.0, delta=1e-6)

    def test_momentum_of_the_first_steps(self):
        """On a plate the loss of momentum grows with the shear at the wall: over the first step with that at its end, and behind it along the parabola
        through three stations."""
        rows = self.followed(plate(ENGINE, 3400.0, 600.0, 3.0e6, [0.0, 0.1, 1.0]), 800.0)
        layers = [rows[0][1], *(row[2] for row in rows[:6])]
        s, loss = [layer.place.s for layer in layers], [layer.momentum * layer.place.density * 600.0**2 for layer in layers]
        self.assertAlmostEqual((loss[1] - loss[0]) / (s[1] - s[0]) / layers[1].shear, 1.0, delta=1e-6)
        for k in range(2, len(layers)):
            slope = np.polyder(np.polyfit(np.array(s[k - 2:k + 1]) - s[k], loss[k - 2:k + 1], 2))[-1]
            self.assertAlmostEqual(slope / layers[k].shear, 1.0, delta=1e-5)

    def test_the_sublayer_follows_the_acceleration_with_a_lag(self):
        """Eq. (2.25) of CR-2742: the pressure gradient that acts on the sublayer approaches the local one over 4000 units of the wall."""
        x, r = compare.wall()
        rows = self.followed(nozzle_edge(ENGINE, 7.0e6, x, r), 800.0, closure="mixing_length")
        seen = 0
        for _, before, after, first, *_ in rows:
            place = after.place
            density = place.pressure / (R * 800.0)
            viscosity = ENGINE.at(place.pressure).value(ENGINE.at(place.pressure).viscosity_pa_s, CP * 800.0)
            # The closure takes the shear of the first cell; its width follows from the stream function.
            cell = 2.0 * after.stream[1] / after.velocity[1]
            friction = math.sqrt(viscosity * place.velocity * after.velocity[1] / (cell * after.delta * place.density))
            local = -viscosity / density * place.density * place.velocity**2 * place.gradient / (density * friction**3)
            run = friction * (place.s - before.place.s) * density / viscosity
            lag = 0.0 if first else before.pressure_lag
            self.assertAlmostEqual(after.pressure_lag, local + (lag - local) * math.exp(-run / 4000.0), delta=2e-3 * abs(local) + 1e-9)
            seen += abs((lag - local) * math.exp(-run / 4000.0)) > 0.02 * abs(local)
        self.assertGreater(seen, 40)

    def test_the_wall_between_two_stations(self):
        one, two = (mock.Mock(s=s, wall_enthalpy=h) for s, h in ((1.0, 5.0), (3.0, 9.0)))
        for s, expected in ((1.0, 5.0), (1.5, 6.0), (2.5, 8.0), (3.0, 9.0)):
            self.assertAlmostEqual(nozzle_layer._wall_between(one, two, s), expected, delta=1e-12)
        free = mock.Mock(s=1.0, wall_enthalpy=None)
        self.assertEqual(nozzle_layer._wall_between(free, two, 1.5), 9.0)  # the cooling begins right behind an uncooled station
        self.assertIsNone(nozzle_layer._wall_between(two, free, 1.5))


class Nozzle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.x, cls.r = compare.wall()
        cls.edge = nozzle_edge(ENGINE, 7.0e6, cls.x, cls.r)
        cls.layer = solve_nozzle_layer(ENGINE, cls.edge, 800.0)

    @pytest.mark.ykn_claim("rpl.nozzle_layer#separate_solver", scope={"case": {"set": ["eight nozzles, stored"]}}, kind="independent_numerical_test",
                           oracle={"kind": "independent_implementation", "revision": "verification/nozzle_layer: coordinates of von Mises, steps of SciPy"})
    def test_the_second_solver_agrees(self):
        """Eight nozzles, solved in the coordinates of von Mises and stored: heat flux, shear and momentum thickness.

        What remains belongs to the 240 streamlines of that program. Twice the cells and half the steps change the library by 0.03 %.
        """
        stored = json.loads(compare.OUTPUT.read_text("utf-8"))
        self.assertEqual([item["name"] for item in stored["cases"]], [case.name for case in compare.CASES])
        for case, other in zip(compare.CASES, stored["cases"], strict=True):
            _, _, layer = compare.by_library(case)
            chosen = layer.stations[compare.EVERY::compare.EVERY]
            for name, field in compare.NAMES.items():
                ratios = [getattr(item, field) / value for item, value in zip(chosen, other[name]["second_solver"], strict=True)]
                with self.subTest(case=case.name, quantity=name):
                    self.assertLess(statistics.median(abs(value - 1.0) for value in ratios), 0.007)
                    self.assertLess(max(abs(value - 1.0) for value in ratios), 0.02)

    @pytest.mark.ykn_claim("rpl.nozzle_layer#separate_solver", scope={"case": {"set": ["laminar nozzle, solved again"]}}, kind="independent_numerical_test",
                           oracle={"kind": "independent_implementation", "revision": "verification/nozzle_layer, one nozzle solved anew"})
    def test_the_second_solver_again(self):
        """The laminar nozzle is solved anew, so that the stored numbers cannot be stale."""
        case = next(item for item in compare.CASES if item.closure == "laminar")
        stored = next(item for item in json.loads(compare.OUTPUT.read_text("utf-8"))["cases"] if item["name"] == case.name)
        _, edge, layer = compare.by_library(case)
        places = np.array([item.distance_m for item in layer.stations[compare.EVERY::compare.EVERY]])
        found = compare.by_second_solver(case, edge, places)
        for name in compare.NAMES:
            np.testing.assert_allclose(found[name], stored[name]["second_solver"], rtol=2e-3)

    def test_the_first_cell_lies_deep_in_the_sublayer(self):
        """In units of the wall it stays near 0.35 or below, also in a nozzle three times as large at four times the pressure."""
        large = solve_nozzle_layer(ENGINE, nozzle_edge(ENGINE, 3.0e7, [3.0 * x for x in self.x], [3.0 * r for r in self.r]), 800.0)
        for layer in (self.layer, large):
            widest = max(item.first_cell for item in layer.stations)
            self.assertLess(widest, 1.1 * nozzle_layer.FIRST_CELL)
            self.assertGreater(widest, 0.3 * nozzle_layer.FIRST_CELL)

    def test_loss_by_hand(self):
        """Impulse with and without the layer from the relations of a perfect gas and the thicknesses at the throat and the exit, and the ratios made of them."""
        throat, leaving = min(self.layer.stations, key=lambda item: item.radius_m), self.layer.stations[-1]
        flux = 7.0e6 * math.sqrt(GAMMA / (R * 3500.0)) * (0.5 * (GAMMA + 1.0)) ** (-0.5 * (GAMMA + 1.0) / (GAMMA - 1.0))

        def area_ratio(mach: float) -> float:
            return (2.0 / (GAMMA + 1.0) * (1.0 + 0.5 * (GAMMA - 1.0) * mach**2)) ** (0.5 * (GAMMA + 1.0) / (GAMMA - 1.0)) / mach

        def impulse(through: float, out: float, wall: float, missing: float) -> tuple[float, float]:
            mach = brentq(lambda value: area_ratio(value) - out / through, 1.001, 20.0, xtol=1e-14)
            temperature = 3500.0 / (1.0 + 0.5 * (GAMMA - 1.0) * mach**2)
            pressure = 7.0e6 * (temperature / 3500.0) ** (GAMMA / (GAMMA - 1.0))
            momentum = pressure * GAMMA * mach**2  # rho u^2
            return (momentum * (out - missing) + pressure * wall) / (flux * through) / 9.80665, flux * through

        whole = [math.pi * item.radius_m**2 for item in (throat, leaving)]
        left = [area - 2.0 * math.pi * item.radius_m * item.displacement_thickness_m for area, item in zip(whole, (throat, leaving), strict=True)]
        slope = math.atan2(self.r[-1] - self.r[-2], self.x[-1] - self.x[-2])
        ideal, mass = impulse(whole[0], whole[1], whole[1], 0.0)
        real, less = impulse(left[0], left[1], whole[1], 2.0 * math.pi * leaving.radius_m * leaving.momentum_thickness_m * math.cos(slope))
        found = layer_loss(self.layer, self.edge)
        for value, wanted, delta in ((found.ideal_vacuum_specific_impulse_s, ideal, 1e-5), (found.vacuum_specific_impulse_s, real, 1e-5), (found.loss_s, ideal - real, 1e-3),
                                     (found.efficiency, real / ideal, 1e-5), (found.discharge_coefficient, less / mass, 1e-9), (found.effective_area_ratio, left[1] / left[0], 1e-9)):
            self.assertAlmostEqual(value / wanted, 1.0, delta=delta)

    def test_values_between_the_stations(self):
        """Linear between two stations; in front of the first and behind the last one the value of that station."""
        stations = self.layer.stations
        one, two = stations[3:5]
        for share in (0.0, 0.25, 1.0):
            wanted = (1.0 - share) * one.heat_flux_w_m2 + share * two.heat_flux_w_m2
            self.assertAlmostEqual(self.layer.along(one.x_m + share * (two.x_m - one.x_m), "heat_flux_w_m2") / wanted, 1.0, delta=1e-12)
        self.assertEqual(self.layer.along(stations[0].x_m - 1.0, "radius_m"), stations[0].radius_m)
        self.assertEqual(self.layer.along(stations[-1].x_m + 1.0, "radius_m"), stations[-1].radius_m)

    def test_grid(self):
        """Half the steps and more cells change load, loss and heat flux at the throat by less than half a per cent."""
        edge = nozzle_edge(ENGINE, 7.0e6, self.x, self.r, spacing=0.03)
        fine = solve_nozzle_layer(ENGINE, edge, 800.0, nodes=160)
        self.assertAlmostEqual(self.layer.heat_load_w / fine.heat_load_w, 1.0, delta=5e-3)
        self.assertAlmostEqual(self.layer.along(0.0, "heat_flux_w_m2") / fine.along(0.0, "heat_flux_w_m2"), 1.0, delta=5e-3)
        self.assertAlmostEqual(layer_loss(self.layer, self.edge).loss_s / layer_loss(fine, edge).loss_s, 1.0, delta=5e-3)
        self.assertLess(fine.energy_error, 1e-3)

    @pytest.mark.ykn_claim("rpl.nozzle_layer#balances", scope={"case": {"set": ["heat at the exit"]}}, oracle={"kind": "hand_derivation", "revision": "first law"})
    def test_energy(self):
        """What the wall takes is missing in the layer at the exit."""
        end = self.layer.stations[-1]
        density = end.pressure_pa / (R * (CP * 3500.0 - 0.5 * end.velocity_m_s**2) / CP)
        missing = 2.0 * math.pi * end.radius_m * density * end.velocity_m_s * end.energy_thickness_m * CP * (3500.0 - 800.0)
        self.assertAlmostEqual(missing / self.layer.heat_load_w, 1.0, delta=5e-3)
        self.assertLess(self.layer.energy_error, 5e-3)

    @pytest.mark.ykn_claim("rpl.nozzle_layer#balances", scope={"case": {"set": ["thrust"]}}, oracle={"kind": "hand_derivation", "revision": "balance of momentum"})
    def test_thrust_is_the_sum_of_the_forces(self):
        """Stream thrust at the exit against pressure and friction on the walls.

        The flow outside the layer passes the area that the displacement thickness leaves. Its pressure on the wall and the
        shear of the layer must add up to the thrust that :func:`layer_loss` takes from the profiles at the exit.
        """
        edge = nozzle_edge(ENGINE, 7.0e6, self.x, self.r, spacing=0.03)
        layer = solve_nozzle_layer(ENGINE, edge, 800.0)
        flow, stations = edge.expansion, layer.stations
        throat = min(stations, key=lambda item: item.radius_m)

        def area(item):
            return math.pi * item.radius_m**2

        def open_area(item):
            return area(item) - 2.0 * math.pi * item.radius_m * item.displacement_thickness_m

        mass_flow = flow.throat_mass_flux_kg_m2_s * open_area(throat)
        pressures = [flow.state(flow.place_of_area_ratio(max(open_area(item) / open_area(throat), 1.0), item.x_m > throat.x_m))[0]
                     for item in stations]
        ideal = [flow.state(flow.place_of_area_ratio(area(item) / area(throat), item.x_m > throat.x_m))[0] for item in stations]

        def push(levels):
            return math.fsum(0.5 * (a + b) * (area(two) - area(one)) for (a, one), (b, two)
                             in pairwise(zip(levels, stations, strict=True)))

        friction = math.fsum(math.pi * (two.distance_m - one.distance_m)
                             * (one.radius_m * one.wall_shear_pa * edge.cosine[k]
                                + two.radius_m * two.wall_shear_pa * edge.cosine[k + 1])
                             for k, (one, two) in enumerate(pairwise(stations)))

        def entering(item, opening):
            pressure, _, velocity, density = flow.state(flow.place_of_area_ratio(opening, False))
            slow = 2.0 * math.pi * item.radius_m * item.momentum_thickness_m
            return pressure * area(item) + density * velocity**2 * (open_area(item) - slow)

        first = stations[0]
        real = entering(first, open_area(first) / open_area(throat)) + push(pressures) - friction
        pressure, _, velocity, density = flow.state(flow.place_of_area_ratio(area(first) / area(throat), False))
        without = (pressure + density * velocity**2) * area(first) + push(ideal)
        loss = layer_loss(layer, edge)
        ideal_flow = flow.throat_mass_flux_kg_m2_s * area(throat)
        by_forces = (without / ideal_flow - real / mass_flow) / 9.80665
        self.assertAlmostEqual(by_forces / loss.loss_s, 1.0, delta=0.03)
        self.assertAlmostEqual(loss.ideal_vacuum_specific_impulse_s * 9.80665 * ideal_flow / without, 1.0, delta=2e-4)

    def test_thickness_at_the_inlet(self):
        given = 5.0e-4
        cooled = solve_nozzle_layer(ENGINE, self.edge, 800.0, inlet_momentum_thickness_m=given)
        bare = solve_nozzle_layer(ENGINE, self.edge, lambda x: None if x < -0.349999 else 800.0,
                                  inlet_momentum_thickness_m=given)
        self.assertAlmostEqual(cooled.stations[0].momentum_thickness_m / given, 1.0, delta=1e-6)
        self.assertAlmostEqual(bare.stations[0].momentum_thickness_m / given, 1.0, delta=1e-6)
        self.assertGreater(cooled.stations[0].energy_thickness_m, 0.5 * given)
        # What the layer lost in front of the first station is not heat of this wall.
        self.assertLess(max(cooled.energy_error, bare.energy_error), 1e-3)
        self.assertEqual(bare.stations[0].heat_flux_w_m2, 0.0)
        # Without cooling in front of the inlet the thermal layer is young, and more heat flows.
        self.assertGreater(bare.along(-0.33, "heat_flux_w_m2"), 1.1 * cooled.along(-0.33, "heat_flux_w_m2"))
        self.assertLess(cooled.along(-0.33, "heat_flux_w_m2"), self.layer.along(-0.33, "heat_flux_w_m2"))
        self.assertAlmostEqual(bare.along(0.3, "heat_flux_w_m2") / cooled.along(0.3, "heat_flux_w_m2"), 1.0, delta=0.05)

    def test_thickness_behind_a_cylinder(self):
        """The flow in a cylinder of four times the throat area, written out, and the layer along a wall with this flow."""
        mach = brentq(lambda m: (2.0 / 2.2 * (1.0 + 0.1 * m * m)) ** 5.5 / m - 4.0, 0.01, 1.0, xtol=1e-14)
        temperature = 3500.0 / (1.0 + 0.1 * mach * mach)
        flow = plate(ENGINE, temperature, mach * math.sqrt(GAMMA * R * temperature), 7.0e6 * (temperature / 3500.0) ** 6.0,
                     np.linspace(0.0, 0.25, 41).tolist(), radius=lambda s: 0.12)
        for closure in ("two_layer_wall", "mixing_length"):
            expected = solve_nozzle_layer(ENGINE, flow, 800.0, closure=closure).stations[-1].momentum_thickness_m
            found = thickness_behind_cylinder(ENGINE, 7.0e6, length_m=0.25, radius_m=0.12, throat_radius_m=0.06, wall_temperature_k=800.0, closure=closure)
            self.assertAlmostEqual(found / expected, 1.0, delta=2e-3)

    def test_wall_pressure_in_place_of_the_area(self):
        """The pressure of the one-dimensional flow, given as a measurement, leads to the same layer."""
        table = [(x, p / 7.0e6) for x, p in zip(self.edge.x_m, self.edge.pressure_pa, strict=True)]
        falling = [table[0]]
        for item in table[1:]:
            if item[1] < falling[-1][1]:
                falling.append(item)
        falling[-1] = (table[-1][0], falling[-1][1])
        edge = nozzle_edge(ENGINE, 7.0e6, self.x[20:], self.r[20:], wall_pressure=[(self.x[20], 0.99), *falling[1:]])
        whole = nozzle_edge(ENGINE, 7.0e6, self.x[20:], self.r[20:])
        one, two = (solve_nozzle_layer(ENGINE, item, 800.0) for item in (edge, whole))
        for x in (-0.03, 0.0, 0.1, 0.35):
            self.assertAlmostEqual(one.along(x, "heat_flux_w_m2") / two.along(x, "heat_flux_w_m2"), 1.0, delta=0.02)

    def test_closures(self):
        """The acceleration in front of the throat thickens the sublayer of one closure only."""
        other = solve_nozzle_layer(ENGINE, self.edge, 800.0, closure="two_layer")
        slow = solve_nozzle_layer(ENGINE, self.edge, 800.0, closure="laminar")
        for x in (-0.2, 0.0, 0.2):
            self.assertAlmostEqual(other.along(x, "heat_flux_w_m2") / self.layer.along(x, "heat_flux_w_m2"), 1.0, delta=0.15)
            self.assertLess(slow.along(x, "heat_flux_w_m2"), 0.25 * self.layer.along(x, "heat_flux_w_m2"))

    def test_hotter_wall_takes_less_heat(self):
        warm = solve_nozzle_layer(ENGINE, self.edge, lambda x: 800.0 if x < -0.1 else 1200.0)
        pairs = solve_nozzle_layer(ENGINE, self.edge, [(-0.35, 1000.0), (0.4, 1000.0)])
        self.assertLess(warm.along(0.1, "heat_flux_w_m2"), self.layer.along(0.1, "heat_flux_w_m2"))
        self.assertLess(pairs.heat_load_w, self.layer.heat_load_w)
        self.assertEqual({item.wall_temperature_k for item in pairs.stations}, {pairs.stations[0].wall_temperature_k})

    def test_strong_acceleration_is_reported(self):
        """A small thruster at low pressure: the layer is accelerated so strongly that it may turn laminar."""
        edge = nozzle_edge(ENGINE, 2.0e5, [0.1 * x for x in self.x], [0.1 * r for r in self.r])
        layer = solve_nozzle_layer(ENGINE, edge, 800.0)
        self.assertIn("strong_acceleration", {note.code for note in layer.warnings})
        self.assertGreater(max(item.acceleration for item in layer.stations), 3e-6)
        self.assertEqual(self.layer.warnings, ())

    def test_refusals(self):
        with self.assertRaises(DomainError):
            solve_nozzle_layer(ENGINE, self.edge, 100.0)
        with self.assertRaises(InputError):
            solve_nozzle_layer(ENGINE, self.edge, 800.0, closure="k-epsilon")
        with self.assertRaises(InputError):
            solve_nozzle_layer(ENGINE, self.edge, "warm")
        with self.assertRaises(DomainError):
            solve_nozzle_layer(ENGINE, self.edge, 800.0, nodes=5)
        with self.assertRaises(DomainError):
            solve_nozzle_layer(ENGINE, self.edge, 800.0, inlet_momentum_thickness_m=-1.0)
        with self.assertRaises(DomainError):
            nozzle_edge(ENGINE, 7.0e6, self.x, self.r[:-1])
        with self.assertRaises(DomainError):
            nozzle_edge(ENGINE, 7.0e6, self.x, self.r, spacing=0.0)
        for spacing in (1e-4, 1e-300):  # would ask for more stations than a computer holds
            with self.assertRaisesRegex(DomainError, "stations, more than 5000") as caught:
                nozzle_edge(ENGINE, 7.0e6, self.x, self.r, spacing=spacing)
            self.assertEqual(caught.exception.field, "spacing")
        with self.assertRaises(DomainError):
            nozzle_edge(ENGINE, 7.0e6, self.x, self.r, wall_pressure=[(-0.35, 0.99), (0.0, 0.5), (0.1, 0.6), (0.4, 0.1)])
        with self.assertRaises(DomainError):
            nozzle_edge(ENGINE, 7.0e6, self.x, self.r, wall_pressure=[(-0.1, 0.99), (0.0, 0.5), (0.1, 0.2), (0.4, 0.1)])
        with self.assertRaises(DomainError):
            layer_loss(solve_nozzle_layer(ENGINE, nozzle_edge(ENGINE, 7.0e6, self.x[:61], self.r[:61]), 800.0), self.edge)


if __name__ == "__main__":
    unittest.main()
