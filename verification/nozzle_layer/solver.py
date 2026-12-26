"""A second solution of the boundary layer in a nozzle, written for the comparison with the library.

The library marches in a stretched distance from the wall with backward differences. This program shares the physics and
nothing of the method. Its coordinates are the distance along the wall and the mass flow ``psi`` between the wall and a
streamline, in which convection disappears (von Mises):

    d(u^2/2)/ds = -(dp/ds)/rho + u d(r tau)/dpsi,     dI/ds = d(r Q)/dpsi,

with the shear ``tau = (mu + mu_t) du/dy`` and the flux of total enthalpy
``Q = (mu/Pr + mu_t/Pr_t) dI/dy + (mu + mu_t - mu/Pr - mu_t/Pr_t) d(u^2/2)/dy``. The distance from the wall follows from
``dy = dpsi / (rho u r)``. SciPy integrates the ordinary differential equations of all streamlines along the wall and
chooses its own steps. Its equations are solved together, with a full Jacobian: the turbulence models tie every streamline
to the shear at the wall, to the distance from it and to the thickness of the layer. The turbulence models are coded again
from the reports (NASA CR-2742, Eqs. (2.19)-(2.27) and (2.37); NASA TM 83207, Eqs. (16a)-(18)).

It needs NumPy and SciPy, takes a minute or two for a turbulent layer, and serves for verification only.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
from scipy.integrate import solve_ivp
from scipy.interpolate import CubicSpline
from scipy.special import erf


@dataclass(frozen=True)
class Flow:
    """Outer flow and gas as functions: of the distance along the wall, and of enthalpy and pressure."""

    radius: Callable[[float], float]
    cosine: Callable[[float], float]
    pressure: Callable[[float], float]
    pressure_slope: Callable[[float], float]
    density: Callable[[np.ndarray, float], np.ndarray]
    viscosity: Callable[[np.ndarray, float], np.ndarray]
    prandtl: Callable[[np.ndarray, float], np.ndarray]
    total_enthalpy: float
    wall_enthalpy: float


def tabulated_flow(s: np.ndarray, radius: np.ndarray, cosine: np.ndarray, pressure: np.ndarray, *, density, viscosity,
                   prandtl, total_enthalpy: float, wall_enthalpy: float) -> Flow:
    """Outer flow from tables, with cubic splines; the pressure is interpolated in its logarithm."""
    r, c, p = CubicSpline(s, radius), CubicSpline(s, cosine), CubicSpline(s, np.log(pressure))
    return Flow(r, c, lambda x: float(np.exp(p(x))), lambda x: float(np.exp(p(x)) * p(x, 1)), density, viscosity, prandtl,
                total_enthalpy, wall_enthalpy)


class Layer:
    """Right-hand side of the equations along the wall."""

    def __init__(self, flow: Flow, psi: np.ndarray, closure: str) -> None:
        self.flow, self.psi, self.closure = flow, psi, closure
        self.steps = np.diff(psi)
        self.widths = np.empty_like(psi)
        self.widths[1:-1] = 0.5 * (psi[2:] - psi[:-2])
        self.widths[0], self.widths[-1] = 0.5 * self.steps[0], 0.5 * self.steps[-1]

    def parts(self, s: float, state: np.ndarray) -> dict[str, np.ndarray | float]:
        """Profiles, fluxes and thicknesses from ``u^2/2`` and ``I - I_w`` on the streamlines, and the delayed ``P+``."""
        flow, count = self.flow, len(self.psi)
        energy, total = np.maximum(state[:count], 0.0), flow.wall_enthalpy + state[count:2 * count]
        energy[0], total[0] = 0.0, flow.wall_enthalpy
        u, p = np.sqrt(2.0 * energy), flow.pressure(s)
        h = total - energy
        rho, mu, pr = flow.density(h, p), flow.viscosity(h, p), flow.prandtl(h, p)
        middle = lambda a: 0.5 * (a[1:] + a[:-1])
        radius, cosine = float(flow.radius(s)), float(flow.cosine(s))
        # dy = dpsi / (rho u r); u^2 is linear in psi within a step, which the wall needs.
        flat = 2.0 * self.steps / (middle(rho) * np.maximum(u[1:] + u[:-1], 1e-4 * u[-1]))  # a floor for trial states
        area = np.concatenate(([0.0], np.cumsum(flat)))  # int r dy
        r = np.sqrt(np.maximum(radius**2 - 2.0 * cosine * area, 0.01 * radius**2))
        y = 2.0 * area / (radius + r)  # not (radius - r) / cosine, whose rounding the integrator would follow at the wall
        dy = np.diff(y)
        bend = np.diff(u) / dy
        shear = mu[0] * bend[0]
        friction = np.sqrt(shear / rho[0])
        slope = flow.pressure_slope(s)
        gradient = mu[0] / rho[0] * slope / (rho[0] * friction**3)
        ue, rho_e = u[-1], rho[-1]
        share = u / ue
        momentum = np.sum(self.steps * middle(1.0 - share)) / (rho_e * ue * radius)
        eddy = np.zeros(count - 1)
        layers = self.closure in ("two_layer", "two_layer_wall")
        limit = 0.995 if layers else 0.99
        k = int(np.argmax(share >= limit))
        thickness = y[k - 1] + (limit - share[k - 1]) / (share[k] - share[k - 1]) * (y[k] - y[k - 1])
        reynolds = max(rho_e * ue * momentum / mu[-1], 1.0)
        ym, rm, mm = middle(y), middle(rho), middle(mu)
        if self.closure == "mixing_length":
            effective = state[-1]
            inverse = max(0.0, 1.0 + 7.1 * (4.25 if effective <= 0.0 else 2.9) * effective) / 25.0
            outer = max(0.085, 2.942 * 0.085 * reynolds**-0.125) * thickness
            inner = 0.41 * ym * -np.expm1(-ym * friction * rm / mm * inverse)
            # The length jumps where the outer law begins; the step that contains the place takes a share of both.
            below = np.clip((outer / 0.41 - y[:-1]) / dy, 0.0, 1.0)
            eddy = rm * (below * inner**2 + (1.0 - below) * outer**2) * np.abs(bend)
        elif layers:
            # A = 26 nu (tau_w / rho)^(-1/2), with local values or with those at the wall.
            thick = 26.0 * (mu[0] / rho[0]) * np.sqrt(rho[0] / shear) if self.closure == "two_layer_wall" else 26.0 * (mm / rm) * np.sqrt(rm / shear)
            inner = rm * (0.4 * ym * -np.expm1(-ym / thick)) ** 2 * np.abs(bend)
            defect = np.sum(dy * middle(1.0 - share))
            wake = rm * 0.0168 * ue * defect * 0.5 * (1.0 - erf(5.0 * (ym / thickness - 0.78)))
            crossed = np.cumsum(inner > wake) > 0
            eddy = np.where(crossed, wake, inner)
        x = 0.2 * eddy / middle(mu) * middle(pr)
        root = 1.0 / np.sqrt(0.86)
        with np.errstate(divide="ignore", invalid="ignore"):
            exact = 0.5 * root**2 + root * x + x**2 * np.expm1(-root / x)
        turbulent = eddy / 0.95 if layers else eddy * np.where(x > 1e-9, exact, 0.5 * root**2)
        viscous, conducted = middle(mu) + eddy, middle(mu) / middle(pr) + turbulent
        tau = viscous * bend
        heat = conducted * np.diff(total) / dy + (viscous - conducted) * np.diff(energy) / dy
        return {"u": u, "rho": rho, "r": r, "y": y, "tau": tau, "heat": heat, "shear": shear, "momentum": momentum,
                "gradient": gradient, "friction": friction, "kinematic": mu[0] / rho[0], "slope": slope,
                "wall_heat": heat[0], "reynolds": reynolds}

    def __call__(self, s: float, state: np.ndarray) -> np.ndarray:
        found = self.parts(s, state)
        count = len(self.psi)
        out = np.zeros_like(state)
        r = 0.5 * (found["r"][1:] + found["r"][:-1])
        shear, heat = r * found["tau"], r * found["heat"]
        out[:count] = -found["slope"] / found["rho"]
        out[1:count - 1] += found["u"][1:-1] * np.diff(shear) / self.widths[1:-1]
        out[count + 1:2 * count - 1] = np.diff(heat) / self.widths[1:-1]
        out[0] = out[count] = 0.0
        if self.closure != "laminar":
            out[-1] = (found["gradient"] - state[-1]) * found["friction"] / (found["kinematic"] * 4000.0)
        return out


def solve(flow: Flow, start: float, end: float, thickness: float, places: np.ndarray, *, velocity: float,
          largest_flow: float, closure: str = "mixing_length", count: int = 120,
          tolerance: float = 1e-5) -> dict[str, np.ndarray]:
    """Layer from a laminar start with a momentum thickness to the end of the wall.

    ``velocity`` is that of the outer flow at the start; behind it the pressure accelerates the outermost streamline.
    ``largest_flow`` is a mass flow over ``2 pi`` that the layer never reaches. Returns heat flux, shear and momentum
    thickness at ``places``.
    """
    p, ue = flow.pressure(start), velocity
    edge = 0.5 * ue**2
    radius = float(flow.radius(start))
    rho_e = float(flow.density(np.array([flow.total_enthalpy - edge]), p)[0])
    # Pohlhausen's profile over the transformed distance, as mass flow over velocity.
    z = np.linspace(0.0, 1.0, 4001)
    share = 2 * z - 2 * z**3 + z**4
    width = thickness / np.trapezoid(share * (1 - share), z)
    mass = rho_e * ue * radius * width * np.concatenate(([0.0], np.cumsum(0.5 * (share[1:] + share[:-1]) * np.diff(z))))
    ratio = (largest_flow / mass[-1]) ** (1.0 / (count // 2))
    inner = mass[-1] * np.linspace(0.0, 1.0, count - count // 2 + 1) ** 3
    psi = np.concatenate((inner, mass[-1] * ratio ** np.arange(1, count // 2 + 1)))
    profile = np.interp(psi, mass, share)
    profile[psi >= mass[-1]] = 1.0
    small = psi < mass[40]
    profile[small] = np.sqrt(psi[small] / mass[40]) * share[40]
    energy = edge * profile**2
    warmth = (flow.total_enthalpy - flow.wall_enthalpy) * profile
    layer = Layer(flow, psi, closure)
    state = np.concatenate((energy, warmth, [0.0]))
    state[-1] = layer.parts(start, state)["gradient"]
    # Every streamline is scaled with its own first value: next to the wall that is a millionth of the outer one.
    scale = np.concatenate((energy, np.abs(warmth), [1e-3]))
    scale[0], scale[len(psi)] = scale[1], scale[len(psi) + 1]
    solution = solve_ivp(lambda s, w: layer(s, w * scale) / scale, (start, end), state / scale, method="BDF",
                         t_eval=places, rtol=tolerance, atol=tolerance)
    if not solution.success:
        raise RuntimeError(solution.message)
    found = [layer.parts(s, w * scale) for s, w in zip(solution.t, solution.y.T, strict=True)]
    return {name: np.array([item[name] for item in found]) for name in ("wall_heat", "shear", "momentum", "reynolds")}
