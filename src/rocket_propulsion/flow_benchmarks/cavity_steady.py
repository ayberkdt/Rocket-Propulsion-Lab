"""Sparse steady solve for the isolated square lid-driven cavity benchmark."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from importlib import import_module
from math import ceil, isfinite
from types import ModuleType
from typing import Any, cast

import numpy as np
from numpy.typing import NDArray

from rocket_propulsion.core.errors import ConvergenceError, FeatureUnavailableError, InputError

from .cavity import (
    GRID_NODES,
    CavityCase,
    CavityResult,
    FloatGrid,
    _CavityOperator,
    _interpolate_interior,
)

_CONTINUATION_START_REYNOLDS = 400.0
_CONTINUATION_MAX_REYNOLDS_INCREMENT = 200.0
_KRYLOV_MIN_REMAINING_UPDATES = 8


class _SteadyCavity:
    def __init__(self, case: CavityCase, sparse: ModuleType) -> None:
        self.case = case
        self.operator = _CavityOperator(case)
        self._sparse = sparse
        n = case.nodes - 2
        h = self.operator.h
        shape = (n, n)
        identity = sparse.eye(n, format="csr")
        difference = sparse.diags((-0.5 / h, 0.5 / h), (-1, 1), shape, format="csr")
        second = sparse.diags((1.0, -2.0, 1.0), (-1, 0, 1), shape, format="csr") / h**2
        dx = sparse.kron(identity, difference, format="csr")
        dy = sparse.kron(difference, identity, format="csr")
        laplace = sparse.kron(identity, second, format="csr") + sparse.kron(
            second, identity, format="csr"
        )

        # Eliminate interior vorticity with omega = -laplace(psi). Add the
        # wall derivative in the adjacent rows of the vorticity operators.
        indices = np.arange(n * n, dtype=np.intp).reshape(n, n)

        def wall_matrix(near: NDArray[np.intp], far: NDArray[np.intp]) -> Any:
            coefficients = np.repeat((self.operator.wall_near, self.operator.wall_far), near.size)
            rows = np.concatenate((near, near))
            columns = np.concatenate((near, far))
            matrix = sparse.csr_matrix((coefficients, (rows, columns)), shape=laplace.shape)
            matrix.eliminate_zeros()
            return matrix

        left = wall_matrix(indices[:, 0], indices[:, 1])
        right = wall_matrix(indices[:, -1], indices[:, -2])
        bottom = wall_matrix(indices[0, :], indices[1, :])
        top = wall_matrix(indices[-1, :], indices[-2, :])
        omega_dx = -dx @ laplace + (right - left) / (2 * h)
        omega_dy = -dy @ laplace + (top - bottom) / (2 * h)
        self._transport_terms = tuple(
            (term, np.diff(term.indptr)) for term in (dy, dx, omega_dx, omega_dy)
        )
        self.diffusion = (-laplace @ laplace + (left + right + bottom + top) / h**2) / case.reynolds

    def residual(self, psi: FloatGrid) -> tuple[FloatGrid, FloatGrid, FloatGrid]:
        state = self.operator
        state.psi[1:-1, 1:-1] = psi
        # Evaluate the local stencil to avoid cancellation in the expanded
        # biharmonic operator when measuring a small residual on a fine grid.
        return state.vorticity_residual(-state.laplacian(state.psi))

    def corrected_residual(self, psi: FloatGrid, correction: FloatGrid) -> FloatGrid:
        state = self.operator
        interior = np.s_[1:-1, 1:-1]
        state.psi[interior] = psi
        state.update_vorticity(-state.laplacian(state.psi), state.lid_vorticity)
        vorticity = state.omega.copy()

        # Apply the linear vorticity stencil to the Newton increment before
        # rounding the updated streamfunction. The lid forcing cancels in the increment.
        state.psi[interior] = correction
        state.update_vorticity(-state.laplacian(state.psi), 0.0)
        state.omega += vorticity
        state.psi[interior] = psi + correction
        residual, _, _ = state.transport_residual()
        return residual

    def jacobian(self, u: FloatGrid, v: FloatGrid) -> Any:
        omega_x, omega_y = self.operator.differences(self.operator.omega)
        # Scale rows within CSR so sparse addition can reuse the column indices
        # and row pointers without converting each broadcast product from COO.
        dy, dx, omega_dx, omega_dy = (
            self._sparse.csr_matrix(
                (term.data * np.repeat(field.ravel(), counts), term.indices, term.indptr),
                shape=term.shape,
            )
            for (term, counts), field in zip(self._transport_terms, (omega_x, omega_y, u, v))
        )
        return (self.diffusion - dy + dx - omega_dx - omega_dy).tocsc()

    def jacobian_matvec(self, u: FloatGrid, v: FloatGrid) -> Callable[[FloatGrid], FloatGrid]:
        state = self.operator
        omega_x, omega_y = state.differences(state.omega)
        # A separate stencil workspace lets Krylov trials leave the current state intact.
        increment = _CavityOperator(self.case)

        def matvec(vector: FloatGrid) -> FloatGrid:
            increment.psi[1:-1, 1:-1] = vector.reshape(u.shape)
            increment.update_vorticity(-increment.laplacian(increment.psi), 0.0)
            du, dv = increment.velocity()
            domega_x, domega_y = increment.differences(increment.omega)
            # Differentiate both factors of each velocity–vorticity product.
            result = increment.laplacian(increment.omega) / increment.reynolds
            result -= du * omega_x + dv * omega_y + u * domega_x + v * domega_y
            return result.ravel()

        return matvec


def _solve_grid(
    case: CavityCase,
    psi: FloatGrid,
    sparse: ModuleType,
    linear: ModuleType,
    initialization_steps: int = 0,
) -> CavityResult:
    system = _SteadyCavity(case, sparse)
    residual, u, v = system.residual(psi)
    reuse_factorization = case.nodes >= GRID_NODES[-2] and case.max_steps >= 16
    factor = None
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

        merit = float(np.linalg.norm(residual))
        check_corrected_residual = case.nodes == GRID_NODES[-1] and maximum <= 2e-7
        # Reuse the factor if the step converges or gives a strong decrease.
        if factor is not None and steps + 1 < case.max_steps:
            correction = factor.solve(-residual.ravel()).reshape(psi.shape)
            candidate = psi + correction
            if np.isfinite(candidate).all():
                candidate_residual, candidate_u, candidate_v = system.residual(candidate)
                if _accept_reused_step(candidate_residual, merit, case.tolerance):
                    psi = candidate
                    residual, u, v = candidate_residual, candidate_u, candidate_v
                    continue
                # Near the fine-grid roundoff limit, check the increment before
                # paying for a fresh Jacobian and factorization.
                if check_corrected_residual:
                    corrected = system.corrected_residual(psi, correction)
                    corrected_maximum = float(np.max(np.abs(corrected)))
                    if corrected_maximum <= case.tolerance:
                        return system.operator.result(
                            case,
                            steps + 1,
                            initialization_steps,
                            None,
                            corrected_maximum,
                            method="steady-newton",
                        )
                # Restore the current state before assembling its exact Jacobian.
                residual, u, v = system.residual(psi)

        try:
            if (
                factor is not None
                and not check_corrected_residual
                and case.max_steps - steps >= _KRYLOV_MIN_REMAINING_UPDATES
            ):
                refined = _krylov_correction(
                    linear, system.jacobian_matvec(u, v), -residual.ravel(), factor
                )
                if refined is not None:
                    candidate = psi + refined.reshape(psi.shape)
                    if np.isfinite(candidate).all():
                        candidate_residual, candidate_u, candidate_v = system.residual(candidate)
                        if _accept_reused_step(candidate_residual, merit, case.tolerance):
                            psi = candidate
                            residual, u, v = candidate_residual, candidate_u, candidate_v
                            continue
                        residual, u, v = system.residual(psi)

            factor = None
            # The centered stencil has a nearly symmetric sparsity pattern.
            # Ordering A.T + A reduces fill in the cavity's LU factors.
            if reuse_factorization:
                factor = linear.splu(system.jacobian(u, v), permc_spec="MMD_AT_PLUS_A")
                correction = factor.solve(-residual.ravel())
            else:
                correction = linear.spsolve(
                    system.jacobian(u, v),
                    -residual.ravel(),
                    permc_spec="MMD_AT_PLUS_A",
                    use_umfpack=False,
                )
            correction = correction.reshape(psi.shape)
        except (RuntimeError, linear.MatrixRankWarning) as error:
            raise ConvergenceError("Steady cavity linear solve failed.", details=details) from error
        if not np.isfinite(correction).all():
            raise ConvergenceError("Steady cavity correction became non-finite.", details=details)
        if check_corrected_residual:
            corrected = system.corrected_residual(psi, correction)
            corrected_maximum = float(np.max(np.abs(corrected)))
            if corrected_maximum <= case.tolerance:
                return system.operator.result(
                    case,
                    steps + 1,
                    initialization_steps,
                    None,
                    corrected_maximum,
                    method="steady-newton",
                )
        for halving in range(21):
            weight = 0.5**halving
            candidate = psi + weight * correction
            candidate_residual, candidate_u, candidate_v = system.residual(candidate)
            if float(np.linalg.norm(candidate_residual)) < (1.0 - 1e-4 * weight) * merit:
                psi = candidate
                residual, u, v = candidate_residual, candidate_u, candidate_v
                if halving:
                    factor = None
                break
        else:
            raise ConvergenceError("Steady cavity line search stalled.", details=details)
    raise AssertionError("Steady cavity iteration budget invariant was violated.")


def _accept_reused_step(residual: FloatGrid, merit: float, tolerance: float) -> bool:
    return (
        float(np.linalg.norm(residual)) <= 0.25 * merit
        or float(np.max(np.abs(residual))) <= tolerance
    )


def _krylov_correction(
    linear: ModuleType, matvec: Callable[[FloatGrid], FloatGrid], rhs: FloatGrid, factor: Any
) -> FloatGrid | None:
    # Solve (J P⁻¹)y = rhs, then recover the correction P⁻¹y. Right
    # preconditioning lets GMRES minimize the current linear residual.
    try:
        preconditioned = linear.LinearOperator(
            (rhs.size, rhs.size),
            matvec=lambda vector: matvec(factor.solve(vector)),
            dtype=np.float64,
        )
        basis, _ = linear.gmres(preconditioned, rhs, rtol=0.05, restart=8, maxiter=1)
        # A partial linear solve can still pass the nonlinear acceptance check.
        return cast(FloatGrid, factor.solve(basis))
    except (RuntimeError, ValueError):
        return None


def _interpolate_streamfunction(field: FloatGrid, nodes: int) -> FloatGrid:
    if nodes < GRID_NODES[-2]:
        return _interpolate_interior(field, nodes)
    interpolate = import_module("scipy.interpolate")
    source = np.linspace(0.0, 1.0, field.shape[0])
    target = np.linspace(0.0, 1.0, nodes)[1:-1]
    # The coarse field includes the zero-valued walls. Only the interior
    # is transferred, so the fine grid imposes its own boundary conditions.
    spline = interpolate.RectBivariateSpline(source, source, field, kx=3, ky=3, s=0)
    return cast(FloatGrid, spline(target, target))


def _solve_with_reynolds_continuation(
    case: CavityCase, sparse: ModuleType, linear: ModuleType
) -> CavityResult:
    """Follow the coarse solution to the target Reynolds number within the total budget."""
    coarse_nodes = GRID_NODES[0]
    coarse = replace(
        case, nodes=coarse_nodes, reynolds=_CONTINUATION_START_REYNOLDS, tolerance=1e-3
    )
    result = _solve_grid(coarse, np.zeros((coarse_nodes - 2, coarse_nodes - 2)), sparse, linear)
    reynolds_change = case.reynolds - coarse.reynolds
    stages = ceil(reynolds_change / _CONTINUATION_MAX_REYNOLDS_INCREMENT)
    for stage in range(1, stages + 1):
        if stage == stages:
            level = case if case.nodes == coarse_nodes else replace(coarse, reynolds=case.reynolds)
        else:
            level = replace(coarse, reynolds=coarse.reynolds + reynolds_change * stage / stages)
        result = _solve_grid(
            level, result.streamfunction[1:-1, 1:-1], sparse, linear, result.diagnostics.steps
        )
    if case.nodes == coarse_nodes:
        return result
    if case.nodes == GRID_NODES[-1]:
        intermediate = replace(case, nodes=GRID_NODES[1], tolerance=coarse.tolerance)
        result = _solve_grid(
            intermediate,
            _interpolate_streamfunction(result.streamfunction, intermediate.nodes),
            sparse,
            linear,
            result.diagnostics.steps,
        )
    return _solve_grid(
        case,
        _interpolate_streamfunction(result.streamfunction, case.nodes),
        sparse,
        linear,
        result.diagnostics.steps,
    )


def solve_cavity_steady(
    case: CavityCase | None = None, *, coarse_start: CavityResult | None = None
) -> CavityResult:
    """Use damped Newton iterations to solve the same discrete cavity residual."""
    if case is None:
        case = CavityCase(max_steps=50)
    if coarse_start is not None and (
        coarse_start.case.nodes >= case.nodes
        or coarse_start.case.reynolds != case.reynolds
        or coarse_start.case.wall_closure != case.wall_closure
    ):
        raise InputError(
            "The starting cavity field must be coarser and match Reynolds number and wall closure."
        )
    try:
        sparse = import_module("scipy.sparse")
        linear = import_module("scipy.sparse.linalg")
    except ModuleNotFoundError as error:
        if error.name != "scipy":
            raise
        raise FeatureUnavailableError(
            "Steady Newton requires SciPy. Install the cavity-cfd package extra or choose pseudo-time."
        ) from error
    if coarse_start is not None:
        psi = _interpolate_streamfunction(coarse_start.streamfunction, case.nodes)
        return _solve_grid(case, psi, sparse, linear)
    if case.reynolds > _CONTINUATION_START_REYNOLDS and case.max_steps >= 16:
        return _solve_with_reynolds_continuation(case, sparse, linear)
    if case.nodes > GRID_NODES[0] and case.max_steps >= 16:
        coarse_nodes = GRID_NODES[1] if case.nodes == GRID_NODES[-1] else GRID_NODES[0]
        coarse = replace(case, nodes=coarse_nodes, tolerance=1e-3, max_steps=case.max_steps // 2)
        coarse_result = _solve_grid(
            coarse, np.zeros((coarse.nodes - 2, coarse.nodes - 2)), sparse, linear
        )
        return _solve_grid(
            case,
            _interpolate_streamfunction(coarse_result.streamfunction, case.nodes),
            sparse,
            linear,
            coarse_result.diagnostics.steps,
        )
    return _solve_grid(case, np.zeros((case.nodes - 2, case.nodes - 2)), sparse, linear)
