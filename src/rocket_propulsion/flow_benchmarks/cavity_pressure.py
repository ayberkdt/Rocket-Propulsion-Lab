"""Interior pressure recovery for the fixed square lid-driven cavity."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from importlib import import_module
from typing import Literal, cast

import numpy as np

from rocket_propulsion.core.errors import FeatureUnavailableError

from .cavity import GRID_NODES, CavityCase, CavityResult, FloatGrid, _CavityOperator

_PressureQuadrature = Literal["trapezoid", "cubic_tangential", "quintic", "septic"]


@dataclass(frozen=True)
class CavityPressure:
    """Relative pressure on interior nodes, scaled by density times lid speed squared."""

    interior: FloatGrid
    gradient_fit_rms: float


def _cubic_edge_integrals(field: FloatGrid, h: float) -> FloatGrid:
    """Integrate the four-point interpolating polynomial on each horizontal edge."""
    edges = np.empty_like(field[:, :-1])
    edges[:, 1:-1] = 13 * (field[:, 1:-2] + field[:, 2:-1]) - field[:, :-3] - field[:, 3:]
    for side, values in ((0, field), (-1, field[:, ::-1])):
        edges[:, side] = 9 * values[:, 0] + 19 * values[:, 1] - 5 * values[:, 2] + values[:, 3]
    edges *= h / 24
    return edges


def _quintic_edge_integrals(field: FloatGrid, h: float) -> FloatGrid:
    """Integrate the six-point interpolating polynomial on each edge of a row."""
    edges = np.empty_like(field[:, :-1])
    edges[:, 2:-2] = (
        11 * (field[:, :-5] + field[:, 5:])
        - 93 * (field[:, 1:-4] + field[:, 4:-1])
        + 802 * (field[:, 2:-3] + field[:, 3:-2])
    )
    # Integrals over [0, 1] and [1, 2] on the first six equally spaced nodes.
    end_weights = np.array(
        [[475, 1427, -798, 482, -173, 27], [-27, 637, 1022, -258, 77, -11]],
        dtype=np.float64,
    )
    edges[:, :2] = field[:, :6] @ end_weights.T
    edges[:, -2:] = (field[:, -1:-7:-1] @ end_weights.T)[:, ::-1]
    edges *= h / 1440
    return edges


def _septic_edge_integrals(field: FloatGrid, h: float) -> FloatGrid:
    """Integrate the eight-point interpolating polynomial on each edge of a row."""
    edges = np.empty_like(field[:, :-1])
    edges[:, 3:-3] = (
        -191 * (field[:, :-7] + field[:, 7:])
        + 1879 * (field[:, 1:-6] + field[:, 6:-1])
        - 9531 * (field[:, 2:-5] + field[:, 5:-2])
        + 68323 * (field[:, 3:-4] + field[:, 4:-3])
    )
    # Integrals over the first three edges of eight equally spaced nodes.
    end_weights = np.array(
        [
            [36799, 139849, -121797, 123133, -88547, 41499, -11351, 1375],
            [-1375, 47799, 101349, -44797, 26883, -11547, 2999, -351],
            [351, -4183, 57627, 81693, -20227, 7227, -1719, 191],
        ],
        dtype=np.float64,
    )
    edges[:, :3] = field[:, :8] @ end_weights.T
    edges[:, -3:] = (field[:, -1:-9:-1] @ end_weights.T)[:, ::-1]
    edges *= h / 120960
    return edges


def _pressure_edge_increments(
    case: CavityCase,
    u: FloatGrid,
    v: FloatGrid,
    vorticity: FloatGrid,
    *,
    quadrature: _PressureQuadrature = "trapezoid",
) -> tuple[FloatGrid, FloatGrid]:
    operator = _CavityOperator(case)
    omega_x, omega_y = operator.differences(vorticity)
    h = operator.h
    refined_normal = quadrature == "quintic" and case.wall_closure == "jensen"
    if refined_normal:
        # Use the five-point derivative where it fits, and retain the
        # centered three-point derivative on the wall-adjacent columns.
        farther_difference = vorticity[1:-1, 4:] - vorticity[1:-1, :-4]
        omega_x[:, 1:-1] = (4 / 3) * omega_x[:, 1:-1] - farther_difference / (12 * h)
    ui, vi = u[1:-1, 1:-1], v[1:-1, 1:-1]
    omega = vorticity[1:-1, 1:-1]
    # In rotational form, grad(p + K) = (v*omega, -u*omega)
    # + (-omega_y, omega_x)/Re, with K the kinetic energy per unit mass.
    head_x = vi * omega - omega_y / case.reynolds
    head_y = -ui * omega + omega_x / case.reynolds
    energy = 0.5 * (ui * ui + vi * vi)
    if quadrature == "septic":
        return (
            _septic_edge_integrals(head_x, h) - np.diff(energy, axis=1),
            _septic_edge_integrals(head_y.T, h).T - np.diff(energy, axis=0),
        )
    if quadrature == "quintic":
        tangent = _quintic_edge_integrals(head_x, h)
    else:
        tangent = (
            _cubic_edge_integrals(head_x, h)
            if quadrature == "cubic_tangential"
            else (h / 2) * (head_x[:, :-1] + head_x[:, 1:])
        )
    # Retain compact normal quadrature with Thom's first-order wall closure.
    normal = (
        _quintic_edge_integrals(head_y.T, h).T
        if refined_normal
        else (h / 2) * (head_y[:-1, :] + head_y[1:, :])
    )
    return tangent - np.diff(energy, axis=1), normal - np.diff(energy, axis=0)


@lru_cache(maxsize=len(GRID_NODES))
def _graph_laplacian_spectrum(nodes: int) -> FloatGrid:
    eigenvalues = 4 * np.sin(np.pi * np.arange(nodes) / (2 * nodes)) ** 2
    spectrum = eigenvalues[:, None] + eigenvalues[None, :]
    spectrum[0, 0] = 1
    spectrum.setflags(write=False)
    return spectrum


def _fit_pressure(delta_x: FloatGrid, delta_y: FloatGrid, h: float) -> CavityPressure:
    try:
        fft = import_module("scipy.fft")
    except ModuleNotFoundError as error:
        if error.name != "scipy":
            raise
        raise FeatureUnavailableError("Cavity pressure recovery requires SciPy.") from error

    rhs = np.zeros((delta_x.shape[0], delta_y.shape[1]), dtype=np.float64)
    rhs[:, :-1] -= delta_x
    rhs[:, 1:] += delta_x
    rhs[:-1, :] -= delta_y
    rhs[1:, :] += delta_y

    # The normal matrix is the rectangular graph Laplacian. The constant
    # cosine mode is its nullspace and sets the interior-mean pressure gauge.
    coefficients = fft.dctn(rhs, type=2, norm="ortho", workers=1) / _graph_laplacian_spectrum(
        rhs.shape[0]
    )
    coefficients[0, 0] = 0
    pressure = cast(FloatGrid, fft.idctn(coefficients, type=2, norm="ortho", workers=1))

    rx = np.diff(pressure, axis=1) - delta_x
    ry = np.diff(pressure, axis=0) - delta_y
    gradient_fit_rms = float(np.sqrt((np.sum(rx * rx) + np.sum(ry * ry)) / (rx.size + ry.size)) / h)
    pressure.setflags(write=False)
    return CavityPressure(pressure, gradient_fit_rms)


def _recover_pressure(result: CavityResult, quadrature: _PressureQuadrature) -> CavityPressure:
    delta_x, delta_y = _pressure_edge_increments(
        result.case, result.u, result.v, result.vorticity, quadrature=quadrature
    )
    return _fit_pressure(delta_x, delta_y, 1 / (result.case.nodes - 1))


def reconstruct_cavity_pressure(
    result: CavityResult, *, cubic_tangential: bool = False
) -> CavityPressure:
    """Fit a mean-zero static pressure to rotational momentum increments."""
    return _recover_pressure(result, "cubic_tangential" if cubic_tangential else "trapezoid")
