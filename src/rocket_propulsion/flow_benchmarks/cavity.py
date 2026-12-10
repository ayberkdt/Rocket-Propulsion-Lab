"""Steady 2D incompressible laminar flow in a square lid-driven cavity.

Coordinates, velocities, streamfunction and vorticity are scaled by cavity
side L and lid speed U. The top wall moves in +x, all other walls are fixed,
and all walls are impermeable. At the two discontinuous lid corners, output
velocities are set to zero and corner vorticity is outside the stencil.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from importlib import import_module
from math import isfinite
from typing import Literal, cast

import numpy as np
from numpy.typing import NDArray

from rocket_propulsion.core.errors import ConvergenceError, InputError

FloatGrid = NDArray[np.float64]
_PoissonSolver = Callable[[FloatGrid, FloatGrid], FloatGrid]
WallClosure = Literal["thom", "jensen"]
GRID_NODES = (33, 65, 129, 257)
PSEUDO_TIME_MAX_NODES = 129
REYNOLDS_RANGE = (25.0, 1000.0)
RESIDUAL_RANGE = (1e-8, 1e-3)
MAX_STEPS = 60_000
_INTERIOR = np.s_[1:-1, 1:-1]
# Contributions of the first and second interior streamfunction values and inward wall velocity.
_WALL_STENCILS: dict[WallClosure, tuple[float, float, float]] = {
    "thom": (-2.0, 0.0, 2.0),
    "jensen": (-4.0, 0.5, 3.0),
}


@dataclass(frozen=True)
class CavityCase:
    reynolds: float = 100.0
    nodes: int = 65
    tolerance: float = 1e-5
    max_steps: int = MAX_STEPS
    wall_closure: WallClosure = "thom"

    def __post_init__(self) -> None:
        for field, bounds in (("reynolds", REYNOLDS_RANGE), ("tolerance", RESIDUAL_RANGE)):
            value = getattr(self, field)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not bounds[0] <= value <= bounds[1]
            ):
                raise InputError(
                    f"{field} must be between {bounds[0]} and {bounds[1]}.", field=field
                )
        if type(self.nodes) is not int or self.nodes not in GRID_NODES:
            raise InputError(f"nodes must be one of {GRID_NODES}.", field="nodes")
        if type(self.max_steps) is not int or not 1 <= self.max_steps <= MAX_STEPS:
            raise InputError(
                f"max_steps must be an integer from 1 to {MAX_STEPS}.", field="max_steps"
            )
        if self.wall_closure not in ("thom", "jensen"):
            raise InputError("wall_closure must be thom or jensen.", field="wall_closure")


@dataclass(frozen=True)
class CavityDiagnostics:
    steps: int
    initialization_steps: int
    pseudo_time: float | None
    vorticity_residual_inf: float
    poisson_residual_inf: float
    interior_divergence_inf: float
    method: str = "pseudo-time"


@dataclass(frozen=True, eq=False)
class CavityResult:
    case: CavityCase
    diagnostics: CavityDiagnostics
    u: FloatGrid
    v: FloatGrid
    streamfunction: FloatGrid
    vorticity: FloatGrid

    def centerlines(self) -> dict[str, list[float]]:
        mid = self.case.nodes // 2
        return {
            "coordinate_over_side": np.linspace(0.0, 1.0, self.case.nodes).tolist(),
            "u_over_lid_speed_at_mid_x": self.u[:, mid].tolist(),
            "v_over_lid_speed_at_mid_y": self.v[mid, :].tolist(),
        }


def _dst_axis(values: FloatGrid, axis: int) -> FloatGrid:
    """Unnormalized DST-I through a real FFT of a zero-ended odd extension."""
    rows = np.swapaxes(values, axis, -1)
    n = rows.shape[-1]
    odd = np.zeros((*rows.shape[:-1], 2 * (n + 1)), dtype=np.float64)
    odd[..., 1 : n + 1] = rows
    odd[..., n + 2 :] = -rows[..., ::-1]
    return np.swapaxes(-np.fft.rfft(odd, axis=-1).imag[..., 1 : n + 1], axis, -1)


def _numpy_poisson(interior: FloatGrid, multiplier: FloatGrid) -> FloatGrid:
    coefficients = _dst_axis(_dst_axis(interior, -1), 0)
    return _dst_axis(_dst_axis(coefficients * multiplier, -1), 0)


def _interior_divergence_numerator(u: FloatGrid, v: FloatGrid) -> FloatGrid:
    """Centered divergence before division by 2h, using derived velocities only."""
    return u[2:-2, 3:-1] - u[2:-2, 1:-3] + v[3:-1, 2:-2] - v[1:-3, 2:-2]


def _poisson_solver() -> _PoissonSolver:
    try:
        dstn = import_module("scipy.fft").dstn
    except ModuleNotFoundError as error:
        if error.name != "scipy":
            raise
        return _numpy_poisson

    def solve(interior: FloatGrid, multiplier: FloatGrid) -> FloatGrid:
        # Both backends use the unnormalized DST-I. The inverse can overwrite
        # its own transform workspace after the spectral multiplier is applied.
        coefficients = dstn(interior, type=1, axes=(1, 0), workers=1)
        coefficients *= multiplier
        return cast(FloatGrid, dstn(coefficients, type=1, axes=(1, 0), workers=1, overwrite_x=True))

    return solve


class _CavityOperator:
    def __init__(self, case: CavityCase, poisson_solver: _PoissonSolver = _numpy_poisson) -> None:
        n = case.nodes
        self.h = 1.0 / (n - 1)
        self.inverse_h2 = (n - 1) ** 2
        self.inverse_two_h = 0.5 * (n - 1)
        near, far, lid = _WALL_STENCILS[case.wall_closure]
        self.wall_near = near * self.inverse_h2
        self.wall_far = far * self.inverse_h2
        self.lid_vorticity = -lid / self.h
        eigenvalues = (
            4.0 * self.inverse_h2 * np.sin(np.pi * np.arange(1, n - 1) / (2.0 * (n - 1))) ** 2
        )
        self.poisson_multiplier = 1.0 / (
            (2 * (n - 1)) ** 2 * (eigenvalues[:, None] + eigenvalues[None, :])
        )
        self.reynolds = case.reynolds
        self.poisson_solver = poisson_solver
        self.psi = np.zeros((n, n))
        self.omega = np.zeros_like(self.psi)

    def laplacian(self, field: FloatGrid) -> FloatGrid:
        center = field[_INTERIOR]
        if field.shape[0] == GRID_NODES[-1]:
            # Sum local differences before scaling to reduce cancellation
            # in the vorticity residual on the finest grid.
            return self.inverse_h2 * (
                (field[:-2, 1:-1] - center)
                + (field[2:, 1:-1] - center)
                + (field[1:-1, :-2] - center)
                + (field[1:-1, 2:] - center)
            )
        return self.inverse_h2 * (
            field[:-2, 1:-1] + field[2:, 1:-1] + field[1:-1, :-2] + field[1:-1, 2:] - 4.0 * center
        )

    def streamfunction(self, interior: FloatGrid) -> FloatGrid:
        self.psi[_INTERIOR] = self.poisson_solver(interior, self.poisson_multiplier)
        return self.psi

    def velocity(self) -> tuple[FloatGrid, FloatGrid]:
        dx, dy = self.differences(self.psi)
        return dy, -dx

    def differences(self, field: FloatGrid) -> tuple[FloatGrid, FloatGrid]:
        dx = field[1:-1, 2:] - field[1:-1, :-2]
        dy = field[2:, 1:-1] - field[:-2, 1:-1]
        dx *= self.inverse_two_h
        dy *= self.inverse_two_h
        return dx, dy

    def rhs(self, interior: FloatGrid) -> tuple[FloatGrid, FloatGrid, FloatGrid]:
        self.streamfunction(interior)
        return self.vorticity_residual(interior)

    def update_vorticity(self, interior: FloatGrid, lid_vorticity: float) -> None:
        psi = self.psi
        omega = self.omega
        omega[_INTERIOR] = interior
        # The streamfunction is zero on every wall. At the lid, its inward
        # derivative is minus the normalized lid speed.
        near, far = self.wall_near, self.wall_far
        omega[0, 1:-1] = near * psi[1, 1:-1] + far * psi[2, 1:-1]
        omega[-1, 1:-1] = near * psi[-2, 1:-1] + far * psi[-3, 1:-1] + lid_vorticity
        omega[1:-1, 0] = near * psi[1:-1, 1] + far * psi[1:-1, 2]
        omega[1:-1, -1] = near * psi[1:-1, -2] + far * psi[1:-1, -3]

    def transport_residual(self) -> tuple[FloatGrid, FloatGrid, FloatGrid]:
        omega = self.omega
        u, v = self.velocity()
        dx, dy = self.differences(omega)
        dx *= u
        dy *= v
        dx += dy
        residual = self.laplacian(omega)
        residual /= self.reynolds
        residual -= dx
        return residual, u, v

    def vorticity_residual(self, interior: FloatGrid) -> tuple[FloatGrid, FloatGrid, FloatGrid]:
        self.update_vorticity(interior, self.lid_vorticity)
        return self.transport_residual()

    def result(
        self,
        case: CavityCase,
        steps: int,
        initialization_steps: int,
        pseudo_time: float | None,
        residual: float,
        method: str = "pseudo-time",
    ) -> CavityResult:
        u, v = np.zeros_like(self.psi), np.zeros_like(self.psi)
        u[_INTERIOR], v[_INTERIOR] = self.velocity()
        u[-1, 1:-1] = 1.0
        poisson_residual = self.laplacian(self.psi) + self.omega[_INTERIOR]
        divergence = self.inverse_two_h * _interior_divergence_numerator(u, v)
        diagnostics = CavityDiagnostics(
            steps,
            initialization_steps,
            pseudo_time,
            residual,
            float(np.max(np.abs(poisson_residual))),
            float(np.max(np.abs(divergence))),
            method,
        )
        for field in (u, v, self.psi, self.omega):
            field.setflags(write=False)
        return CavityResult(case, diagnostics, u, v, self.psi, self.omega)


def _iterate(
    case: CavityCase,
    interior: FloatGrid,
    initialization_steps: int = 0,
    *,
    poisson_solver: _PoissonSolver,
) -> CavityResult:
    operator = _CavityOperator(case, poisson_solver)
    viscous_limit = 0.20 * case.reynolds * operator.h**2
    pseudo_time = 0.0
    for steps in range(initialization_steps, case.max_steps + 1):
        rhs, u, v = operator.rhs(interior)
        residual = float(np.max(np.abs(rhs)))
        if not isfinite(residual):
            raise ConvergenceError(
                "Cavity solver produced a non-finite residual.", details={"steps": steps}
            )
        if residual <= case.tolerance:
            return operator.result(case, steps, initialization_steps, pseudo_time, residual)
        if steps == case.max_steps:
            break
        # All three stages use this step size, so only the first stage needs the speed.
        speed = max(1.0, float(np.max(np.abs(u) + np.abs(v))))
        dt = min(viscous_limit, 0.55 * operator.h / speed)
        first = interior + dt * rhs
        second = 0.75 * interior + 0.25 * (first + dt * operator.rhs(first)[0])
        interior = (interior + 2.0 * (second + dt * operator.rhs(second)[0])) / 3.0
        pseudo_time += dt
    raise ConvergenceError(
        "Cavity solver did not reach the requested residual within the step budget.",
        details={"steps": case.max_steps, "residual": residual, "tolerance": case.tolerance},
    )


def _interpolate_interior(field: FloatGrid, nodes: int) -> FloatGrid:
    source = np.linspace(0.0, 1.0, field.shape[0])
    target = np.linspace(0.0, 1.0, nodes)[1:-1]
    along_x = np.asarray([np.interp(target, source, row) for row in field])
    return np.asarray([np.interp(target, source, col) for col in along_x.T]).T


def solve_cavity(case: CavityCase | None = None) -> CavityResult:
    """Solve to the finest-grid discrete residual under one total step budget.

    An explicit three-stage SSP Runge–Kutta integrator uses both viscous and
    advective step limits. The sine-transform Poisson solve fixes zero
    streamfunction on all walls at each stage. The largest grid can start
    from interpolated coarse-grid vorticity to reduce pseudo-transient work.
    """
    if case is None:
        case = CavityCase()
    if case.nodes > PSEUDO_TIME_MAX_NODES:
        raise InputError("The 257-node grid requires Steady Newton.", field="nodes")
    poisson_solver = _poisson_solver()
    if case.nodes == PSEUDO_TIME_MAX_NODES and case.max_steps >= 8192:
        coarse_side = 33
        coarse_case = replace(
            case, nodes=coarse_side, tolerance=1e-3, max_steps=case.max_steps // 2
        )
        coarse = _iterate(
            coarse_case, np.zeros((coarse_side - 2, coarse_side - 2)), poisson_solver=poisson_solver
        )
        interior = _interpolate_interior(coarse.vorticity, case.nodes)
        return _iterate(case, interior, coarse.diagnostics.steps, poisson_solver=poisson_solver)
    return _iterate(case, np.zeros((case.nodes - 2, case.nodes - 2)), poisson_solver=poisson_solver)
