"""Interior pressure recovery for the fixed square lid-driven cavity."""

from __future__ import annotations

from dataclasses import dataclass
from importlib import import_module
from typing import cast

import numpy as np

from rocket_propulsion.core.errors import FeatureUnavailableError

from .cavity import CavityCase, CavityResult, FloatGrid, _CavityOperator


@dataclass(frozen=True)
class CavityPressure:
    """Relative pressure on interior nodes, scaled by density times lid speed squared."""

    interior: FloatGrid
    gradient_fit_rms: float


def _momentum_gradient(case: CavityCase, u: FloatGrid, v: FloatGrid) -> tuple[FloatGrid, FloatGrid]:
    operator = _CavityOperator(case)
    du_dx, du_dy = operator.differences(u)
    dv_dx, dv_dy = operator.differences(v)
    ui, vi = u[1:-1, 1:-1], v[1:-1, 1:-1]
    return (
        operator.laplacian(u) / case.reynolds - ui * du_dx - vi * du_dy,
        operator.laplacian(v) / case.reynolds - ui * dv_dx - vi * dv_dy,
    )


def _fit_pressure(gx: FloatGrid, gy: FloatGrid, h: float) -> CavityPressure:
    try:
        fft = import_module("scipy.fft")
    except ModuleNotFoundError as error:
        if error.name != "scipy":
            raise
        raise FeatureUnavailableError("Cavity pressure recovery requires SciPy.") from error

    # Fit pressure differences to the trapezoidal integral on each interior edge.
    delta_x = (h / 2) * (gx[:, :-1] + gx[:, 1:])
    delta_y = (h / 2) * (gy[:-1, :] + gy[1:, :])
    rhs = np.zeros_like(gx)
    rhs[:, :-1] -= delta_x
    rhs[:, 1:] += delta_x
    rhs[:-1, :] -= delta_y
    rhs[1:, :] += delta_y

    # The normal matrix is the rectangular graph Laplacian. The constant
    # cosine mode is its nullspace and sets the interior-mean pressure gauge.
    n = rhs.shape[0]
    eigenvalues = 4 * np.sin(np.pi * np.arange(n) / (2 * n)) ** 2
    denominator = eigenvalues[:, None] + eigenvalues[None, :]
    denominator[0, 0] = 1
    coefficients = fft.dctn(rhs, type=2, norm="ortho", workers=1) / denominator
    coefficients[0, 0] = 0
    pressure = cast(FloatGrid, fft.idctn(coefficients, type=2, norm="ortho", workers=1))

    rx = np.diff(pressure, axis=1) - delta_x
    ry = np.diff(pressure, axis=0) - delta_y
    gradient_fit_rms = float(np.sqrt((np.sum(rx * rx) + np.sum(ry * ry)) / (rx.size + ry.size)) / h)
    pressure.setflags(write=False)
    return CavityPressure(pressure, gradient_fit_rms)


def reconstruct_cavity_pressure(result: CavityResult) -> CavityPressure:
    """Fit a mean-zero pressure to the solved cavity's steady momentum gradient."""
    gx, gy = _momentum_gradient(result.case, result.u, result.v)
    return _fit_pressure(gx, gy, 1 / (result.case.nodes - 1))
