"""Sparse steady solve for the isolated square lid-driven cavity benchmark."""

from __future__ import annotations

from importlib import import_module
from math import isfinite
from types import ModuleType
from typing import Any

import numpy as np

from rocket_propulsion.core.errors import ConvergenceError, FeatureUnavailableError

from .cavity import (
    GRID_NODES,
    CavityCase,
    CavityResult,
    FloatGrid,
    _CavityOperator,
    _interpolate_interior,
)


class _SteadyCavity:
    def __init__(self, case: CavityCase, sparse: ModuleType) -> None:
        self.operator = _CavityOperator(case)
        n = case.nodes - 2
        h = self.operator.h
        shape = (n, n)
        identity = sparse.eye(n, format="csr")
        difference = sparse.diags((-0.5 / h, 0.5 / h), (-1, 1), shape, format="csr")
        second = sparse.diags((1, -2, 1), (-1, 0, 1), shape, format="csr") / h**2
        self.dx = sparse.kron(identity, difference, format="csr")
        self.dy = sparse.kron(difference, identity, format="csr")
        laplace = sparse.kron(identity, second, format="csr") + sparse.kron(
            second, identity, format="csr"
        )

        # Eliminate interior vorticity with omega = -laplace(psi). The wall
        # vorticity derivative is -2/h² times the adjacent interior psi.
        # At a corner-adjacent interior node both wall contributions apply.
        left, right, bottom, top = np.zeros((4, n, n))
        left[:, 0] = right[:, -1] = bottom[0, :] = top[-1, :] = 1.0
        wall = -2.0 / h**2
        self.omega_dx = -self.dx @ laplace + sparse.diags(
            (right - left).ravel() * wall / (2 * h), format="csr"
        )
        self.omega_dy = -self.dy @ laplace + sparse.diags(
            (top - bottom).ravel() * wall / (2 * h), format="csr"
        )
        self.diffusion = (
            -laplace @ laplace
            + sparse.diags((left + right + bottom + top).ravel() * wall / h**2, format="csr")
        ) / case.reynolds

    def residual(self, psi: FloatGrid) -> tuple[FloatGrid, FloatGrid, FloatGrid]:
        state = self.operator
        state.psi[1:-1, 1:-1] = psi
        # Evaluate the local stencil to avoid cancellation in the expanded
        # biharmonic operator when measuring a small residual on a fine grid.
        return state.vorticity_residual(-state.laplacian(state.psi))

    def jacobian(self, u: FloatGrid, v: FloatGrid) -> Any:
        omega_x, omega_y = self.operator.differences(self.operator.omega)
        return (
            self.diffusion
            - self.dy.multiply(omega_x.reshape(-1, 1))
            + self.dx.multiply(omega_y.reshape(-1, 1))
            - self.omega_dx.multiply(u.reshape(-1, 1))
            - self.omega_dy.multiply(v.reshape(-1, 1))
        ).tocsc()


def _solve_grid(
    case: CavityCase,
    psi: FloatGrid,
    sparse: ModuleType,
    linear: ModuleType,
    initialization_steps: int = 0,
) -> CavityResult:
    system = _SteadyCavity(case, sparse)
    residual, u, v = system.residual(psi)
    for steps in range(initialization_steps, case.max_steps + 1):
        maximum = float(np.max(np.abs(residual)))
        details = {
            "steps": steps,
            "nodes": case.nodes,
            "tolerance": case.tolerance,
            "method": "steady-newton",
        }
        if not isfinite(maximum):
            raise ConvergenceError("Steady cavity residual became non-finite.", details=details)
        details["residual"] = maximum
        if maximum <= case.tolerance:
            return system.operator.result(
                case, steps, initialization_steps, None, maximum, method="steady-newton"
            )
        if steps == case.max_steps:
            raise ConvergenceError(
                "Steady cavity solver exhausted its iteration budget.", details=details
            )
        try:
            # The centered stencil has a nearly symmetric sparsity pattern.
            # Ordering A.T + A reduces fill in the cavity's LU factors.
            correction = linear.spsolve(
                system.jacobian(u, v),
                -residual.ravel(),
                permc_spec="MMD_AT_PLUS_A",
                use_umfpack=False,
            ).reshape(psi.shape)
        except (RuntimeError, linear.MatrixRankWarning) as error:
            raise ConvergenceError("Steady cavity linear solve failed.", details=details) from error
        if not np.isfinite(correction).all():
            raise ConvergenceError("Steady cavity correction became non-finite.", details=details)
        merit = float(np.linalg.norm(residual))
        for halving in range(21):
            weight = 0.5**halving
            candidate = psi + weight * correction
            candidate_residual, candidate_u, candidate_v = system.residual(candidate)
            if float(np.linalg.norm(candidate_residual)) < (1.0 - 1e-4 * weight) * merit:
                psi = candidate
                residual, u, v = candidate_residual, candidate_u, candidate_v
                break
        else:
            raise ConvergenceError("Steady cavity line search stalled.", details=details)
    raise AssertionError("Steady cavity iteration budget invariant was violated.")


def solve_cavity_steady(case: CavityCase | None = None) -> CavityResult:
    """Use damped Newton iterations to solve the same discrete cavity residual."""
    if case is None:
        case = CavityCase(max_steps=50)
    try:
        sparse = import_module("scipy.sparse")
        linear = import_module("scipy.sparse.linalg")
    except ModuleNotFoundError as error:
        if error.name != "scipy":
            raise
        raise FeatureUnavailableError(
            "Steady Newton requires SciPy. Install the cavity-cfd package extra or choose pseudo-time."
        ) from error
    if case.nodes > GRID_NODES[0] and case.max_steps >= 16:
        coarse = CavityCase(case.reynolds, GRID_NODES[0], 1e-3, case.max_steps // 2)
        coarse_result = _solve_grid(
            coarse, np.zeros((coarse.nodes - 2, coarse.nodes - 2)), sparse, linear
        )
        return _solve_grid(
            case,
            _interpolate_interior(coarse_result.streamfunction, case.nodes),
            sparse,
            linear,
            coarse_result.diagnostics.steps,
        )
    return _solve_grid(case, np.zeros((case.nodes - 2, case.nodes - 2)), sparse, linear)
