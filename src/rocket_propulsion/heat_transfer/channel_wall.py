"""Two-dimensional conduction in the wall cross-section of a cooled channel.

The fin model of :mod:`.regen_chamber` treats the land between two channels
as a straight fin on a hot wall of uniform temperature. Real walls are hotter
above the channel centre than above the land, and the peak hot-wall
temperature (what limits life) sits there. This module solves steady 2-D
conduction in one symmetric half pitch of the wall cross-section by the
finite-volume method:

* hot wall ``0 <= z <= t`` across the half pitch ``0 <= y <= W/2`` (``y = 0`` on
  the channel centreline, ``y = W/2`` on the land centreline);
* land ``t <= z <= t + h`` over ``w/2 <= y <= W/2`` (the channel occupies
  ``0 <= y < w/2``);
* hot face ``z = 0``: ``q = h_g (T_aw - T) + q_rad`` (Robin plus an imposed flux);
* channel floor ``z = t, y < w/2`` and side ``y = w/2, t < z < t + h``:
  ``q = h_c (T - T_b)``;
* optional closeout ``t + h <= z <= t + h + c`` over the whole half pitch,
  with its own conductivity: the land top is bonded to it, the channel
  ceiling ``z = t + h, y < w/2`` exchanges ``h_c (T - T_b)`` and its outer
  face is adiabatic or convective to an environment; without a closeout the
  land top is adiabatic;
* symmetry planes are adiabatic; an extra imposed flux of either sign may
  enter the hot face (used for axial conduction from neighbouring stations).

Fourier conduction with constant ``k`` and the convective (Robin) boundary
condition are those of [1]_. Boundary conductances combine the half-cell
conduction with the film: ``G = A / (dz/(2k) + 1/h)``. The symmetric
positive-definite system is solved by elimination in the profile of the
matrix (:func:`rocket_propulsion.core.linalg.solve_profile`), the strips under
and above the channel first and then the land.

References
----------
.. [1] LIENHARD-AHTT-6.00. J. H. Lienhard IV and J. H. Lienhard V, "A Heat
       Transfer Textbook", v6.00, 2024, Ch. 1-2 (Fourier's law, convective
       boundary condition, conduction equation).
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from math import fsum, isfinite
from typing import Any, NamedTuple

from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.core.grid_error import two_grids
from rocket_propulsion.core.linalg import solve_profile
from rocket_propulsion.core.validation import numeric_range_guard, real

__all__ = ["WallGridError", "WallSection", "solve_channel_wall_section", "wall_grid_error"]

# Library resource limits, not physical validity or runtime guarantees.
MAXIMUM_CELLS = 20_000
MAXIMUM_BAND_ENTRIES = 2_000_000
MAXIMUM_FACTOR_WORK = 250_000_000

#: Cells of the default grid. A coarser one for the error estimate has half of each.
CELLS = {"cells_channel": 12, "cells_land": 8, "cells_wall": 8, "cells_height": 16, "cells_closeout": 4}
#: The corner between channel floor and land limits the order to about 1.5. The stated error is this multiple of the
#: change from half the cells; ``verification/grid_error.json`` holds how many of 200 random sections it covers.
GRID_FACTOR = 0.7


@dataclass(frozen=True, slots=True)
class WallSection:
    """Solved temperature field of one half pitch of the channel wall.

    Attributes
    ----------
    peak_hot_wall_temperature_k, minimum_hot_wall_temperature_k : float
        Extremes of the physical hot-surface temperature, including the
        effect of radiation and any other imposed surface flux.
    mean_hot_wall_temperature_k : float
        Area-weighted mean hot-surface temperature.
    mean_coolant_wall_temperature_k : float
        Area-weighted mean temperature of the wetted surface (floor and side).
    heat_per_length_w_m : float
        Heat entering the hot face per unit channel length, per half pitch.
    mean_heat_flux_w_m2 : float
        ``heat_per_length / (W/2)``, the flux per unit hot-wall area.
    energy_residual_w_m : float
        Heat in minus heat to the coolant and outer environment;
        round-off for a converged solve.
    peak_location_y_m : float
        Distance of the hottest hot-surface cell centre from the channel
        centreline.
    hot_surface : tuple of (float, float)
        ``(y, T_surface)`` for each hot-face cell.
    """

    peak_hot_wall_temperature_k: float
    minimum_hot_wall_temperature_k: float
    mean_hot_wall_temperature_k: float
    mean_coolant_wall_temperature_k: float
    heat_per_length_w_m: float
    mean_heat_flux_w_m2: float
    energy_residual_w_m: float
    peak_location_y_m: float
    hot_surface: tuple[tuple[float, float], ...]


@dataclass(frozen=True, slots=True)
class WallGridError:
    """Half-width of the numerical error of a :class:`WallSection`.

    Attributes
    ----------
    peak_hot_wall_temperature_k, mean_hot_wall_temperature_k, mean_coolant_wall_temperature_k : float
        Errors of the temperatures of the same names.
    mean_heat_flux_w_m2 : float
        Error of the flux per unit hot-wall area.
    """

    peak_hot_wall_temperature_k: float
    mean_hot_wall_temperature_k: float
    mean_coolant_wall_temperature_k: float
    mean_heat_flux_w_m2: float


def wall_grid_error(section: WallSection, **arguments: Any) -> WallGridError:
    """Numerical error of a solved section, from a second solution with half the cells.

    Parameters
    ----------
    section : WallSection
        Result of :func:`solve_channel_wall_section`.
    **arguments
        The arguments it was solved with. Every number of cells must be even.

    Returns
    -------
    WallGridError
        Costs about a tenth of the solution itself.
    """
    halves = {name: arguments.get(name, count) for name, count in CELLS.items()}
    if any(count % 2 for count in halves.values()):
        raise InputError("The error estimate halves the cells, so their numbers must be even.", field="cells_channel")
    coarse = solve_channel_wall_section(**{**arguments, **{name: count // 2 for name, count in halves.items()}})
    names = ("peak_hot_wall_temperature_k", "mean_hot_wall_temperature_k", "mean_coolant_wall_temperature_k",
             "mean_heat_flux_w_m2")
    return WallGridError(*(two_grids(getattr(coarse, name), getattr(section, name), factor=GRID_FACTOR) for name in names))


def _positive(value: float, name: str) -> float:
    number = real(value, name)
    if not isfinite(number) or number <= 0.0:
        raise DomainError(f"{name} must be finite and positive.", field=name)
    return number


def _cells(count: object, name: str) -> int:
    if isinstance(count, bool) or not isinstance(count, int) or count < 1:
        raise InputError(f"{name} must be a positive integer.", field=name)
    return count


class _Pattern(NamedTuple):
    """Cells of a section and what they are joined to, for given numbers of cells. Conductances are named by their place in ``kinds``."""

    cells: tuple[tuple[int, int], ...]  #: layer and column of every cell, in the order of the unknowns
    kinds: tuple[tuple[str, int, int], ...]  #: of a conductance: direction or face, and the zones that it lies in
    rows: tuple[tuple[int, tuple[tuple[int, int], ...], tuple[int, ...]], ...]  #: length of a row, its entries, and what adds up on the diagonal
    hot: tuple[tuple[int, int], ...]  #: cells and conductances of the hot face, from the middle of the channel to that of the land
    cooled: tuple[tuple[int, int, bool], ...]  #: of the wetted faces, with whether a face lies on the side of the channel
    outer: tuple[tuple[int, int], ...]  #: of the outside of the closeout


@lru_cache(maxsize=32)
def _pattern(n_ch: int, n_land: int, n_wall: int, n_height: int, n_close: int) -> _Pattern:
    """Order the cells and join them.

    The wall under the channel is a strip that ends at the land, and so is the closeout above it. Each is eliminated from the middle of the
    channel towards the land, across its thin side; the land follows layer by layer. The factors then have a fourth of the entries of an
    order that runs across the whole pitch.
    """
    top, layers = n_wall + n_height, n_wall + n_height + n_close
    order = [(j, i) for i in range(n_ch) for j in range(n_wall)] + [(j, i) for j in range(top) for i in range(n_ch, n_ch + n_land)]
    order += [(j, i) for i in range(n_ch) for j in range(top, layers)] + [(j, i) for j in range(top, layers) for i in range(n_ch, n_ch + n_land)]
    number = {cell: k for k, cell in enumerate(order)}
    kinds: dict[tuple[str, int, int], int] = {}

    def kind(name: str, one: int, two: int) -> int:
        return kinds.setdefault((name, one, two), len(kinds))

    def zone(j: int) -> int:
        return 0 if j < n_wall else 1 if j < top else 2

    entries: list[dict[int, int]] = [{} for _ in order]
    diagonal: list[list[int]] = [[] for _ in order]
    hot: list[tuple[int, int]] = []
    cooled: list[tuple[int, int, bool]] = []
    outer: list[tuple[int, int]] = []
    for j, i in sorted(order):
        cell, side = number[j, i], int(i >= n_ch)
        for other, name, one, two in (((j, i + 1), "across", zone(j), int(i >= n_ch) + int(i + 1 >= n_ch)), ((j + 1, i), f"up {side}", zone(j), zone(j + 1))):
            if other in number:
                joint, partner = kind(name, one, two), number[other]
                entries[max(cell, partner)][min(cell, partner)] = joint
                diagonal[cell].append(joint)
                diagonal[partner].append(joint)
        if j == 0:
            hot.append((cell, kind("hot", side, 0)))
            diagonal[cell].append(hot[-1][1])
        if n_close and j == layers - 1:
            outer.append((cell, kind("outer", side, 0)))
            diagonal[cell].append(outer[-1][1])
        if not side and j == n_wall - 1:
            cooled.append((cell, kind("floor", 0, 0), False))
            diagonal[cell].append(cooled[-1][1])
        if not side and n_close and j == top:
            cooled.append((cell, kind("ceiling", 0, 0), False))
            diagonal[cell].append(cooled[-1][1])
        if side and i == n_ch and zone(j) == 1:
            cooled.append((cell, kind("side", 0, 0), True))
            diagonal[cell].append(cooled[-1][1])
    rows = []
    for cell, joined in enumerate(entries):
        first = min(joined, default=cell)
        rows.append((cell - first + 1, tuple((place - first, joint) for place, joint in sorted(joined.items())), tuple(diagonal[cell])))
    return _Pattern(tuple(order), tuple(kinds), tuple(rows), tuple(hot), tuple(cooled), tuple(outer))


@numeric_range_guard("wall_section")
def solve_channel_wall_section(*, pitch_m: float, channel_width_m: float, channel_height_m: float,
                               hot_wall_thickness_m: float, thermal_conductivity_w_m_k: float,
                               gas_coefficient_w_m2_k: float, recovery_temperature_k: float,
                               coolant_coefficient_w_m2_k: float, coolant_temperature_k: float,
                               radiative_heat_flux_w_m2: float = 0.0, imposed_heat_flux_w_m2: float = 0.0,
                               closeout_thickness_m: float = 0.0, closeout_conductivity_w_m_k: float | None = None,
                               outer_coefficient_w_m2_k: float = 0.0, outer_temperature_k: float = 0.0,
                               cells_channel: int = 12, cells_land: int = 8, cells_wall: int = 8,
                               cells_height: int = 16, cells_closeout: int = 4) -> WallSection:
    """Solve steady 2-D conduction in a half pitch of a channel wall [1]_.

    Parameters
    ----------
    pitch_m : float
        Channel pitch ``W`` at the hot wall (channel plus land).
    channel_width_m, channel_height_m : float
        Channel width ``w < W`` and depth ``h``.
    hot_wall_thickness_m : float
        Hot-wall thickness ``t`` under the channel.
    thermal_conductivity_w_m_k : float
        Wall conductivity ``k``.
    gas_coefficient_w_m2_k, recovery_temperature_k : float
        Hot-gas film coefficient and adiabatic-wall temperature.
    coolant_coefficient_w_m2_k, coolant_temperature_k : float
        Coolant film coefficient and bulk temperature.
    radiative_heat_flux_w_m2 : float, default 0
        Gas radiation absorbed by the hot face (imposed, non-negative).
    imposed_heat_flux_w_m2 : float, default 0
        Further flux into the hot face, either sign (axial conduction).
    closeout_thickness_m : float, default 0
        Closeout thickness ``c``; 0 leaves the land top adiabatic.
    closeout_conductivity_w_m_k : float, optional
        Closeout conductivity; defaults to ``k``.
    outer_coefficient_w_m2_k, outer_temperature_k : float, default 0
        Film coefficient and temperature outside the closeout; a zero
        coefficient makes the outer face adiabatic.
    cells_channel, cells_land, cells_wall, cells_height, cells_closeout : int
        Cells across the half channel, the half land, the hot wall, the
        land height and the closeout.

    Returns
    -------
    WallSection
        Surface temperatures, mean and peak, heat per length and residual.

    Raises
    ------
    DomainError
        For non-positive or non-finite inputs, ``w >= W``, a negative
        radiative flux or a coolant hotter than the recovery temperature.
    InputError
        For cell counts that are not positive integers or a grid above
        20 000 cells, 2 million stored entries per band matrix, or an
        estimated ``solid_cells * bandwidth**2`` above 250 million.

    References
    ----------
    .. [1] LIENHARD-AHTT-6.00. Lienhard, Ch. 1-2.
    """

    pitch = _positive(pitch_m, "pitch_m")
    width = _positive(channel_width_m, "channel_width_m")
    height = _positive(channel_height_m, "channel_height_m")
    thickness = _positive(hot_wall_thickness_m, "hot_wall_thickness_m")
    k = _positive(thermal_conductivity_w_m_k, "thermal_conductivity_w_m_k")
    h_gas = _positive(gas_coefficient_w_m2_k, "gas_coefficient_w_m2_k")
    h_cool = _positive(coolant_coefficient_w_m2_k, "coolant_coefficient_w_m2_k")
    t_aw = _positive(recovery_temperature_k, "recovery_temperature_k")
    t_b = _positive(coolant_temperature_k, "coolant_temperature_k")
    q_rad = real(radiative_heat_flux_w_m2, "radiative_heat_flux_w_m2")
    if not isfinite(q_rad) or q_rad < 0.0:
        raise DomainError("Radiative heat flux must be finite and non-negative.", field="radiative_heat_flux_w_m2")
    q_imposed = real(imposed_heat_flux_w_m2, "imposed_heat_flux_w_m2")
    if not isfinite(q_imposed):
        raise DomainError("Imposed heat flux must be finite.", field="imposed_heat_flux_w_m2")
    closeout = real(closeout_thickness_m, "closeout_thickness_m")
    if not isfinite(closeout) or closeout < 0.0:
        raise DomainError("Closeout thickness must be finite and non-negative.", field="closeout_thickness_m")
    k_close = k if closeout_conductivity_w_m_k is None else _positive(closeout_conductivity_w_m_k,
                                                                      "closeout_conductivity_w_m_k")
    h_out = real(outer_coefficient_w_m2_k, "outer_coefficient_w_m2_k")
    if not isfinite(h_out) or h_out < 0.0:
        raise DomainError("Outer film coefficient must be finite and non-negative.", field="outer_coefficient_w_m2_k")
    t_out = real(outer_temperature_k, "outer_temperature_k")
    if h_out > 0.0 and closeout == 0.0:
        raise DomainError("An outer film needs a closeout.", field="outer_coefficient_w_m2_k")
    if h_out > 0.0 and not (isfinite(t_out) and t_out > 0.0):
        raise DomainError("Outer temperature must be finite and positive.", field="outer_temperature_k")
    if width >= pitch:
        raise DomainError("The channel must be narrower than the pitch (a land is required).",
                          field="channel_width_m")
    if t_b > t_aw:
        raise DomainError("Coolant temperature exceeds the recovery temperature.", field="coolant_temperature_k")
    n_ch, n_land = _cells(cells_channel, "cells_channel"), _cells(cells_land, "cells_land")
    n_wall, n_height = _cells(cells_wall, "cells_wall"), _cells(cells_height, "cells_height")
    n_close = _cells(cells_closeout, "cells_closeout") if closeout > 0.0 else 0
    n_y = n_ch + n_land
    if n_y * (n_wall + n_height + n_close) > MAXIMUM_CELLS:
        raise InputError(f"The wall grid exceeds {MAXIMUM_CELLS} cells.", field="cells_height")
    solid_cells = n_y * (n_wall + n_close) + n_land * n_height
    if (solid_cells * n_y > MAXIMUM_BAND_ENTRIES
            or solid_cells * n_y**2 > MAXIMUM_FACTOR_WORK):
        raise InputError("The wall grid exceeds the band-storage or factorization work budget.",
                         code="wall_grid_budget", field="cells_channel",
                         details={"solid_cells": solid_cells, "bandwidth": n_y})

    half_channel, half_land = 0.5 * width, 0.5 * (pitch - width)
    dy = (half_channel / n_ch, half_land / n_land)  # under the channel and under the land
    dz = (thickness / n_wall, height / n_height, closeout / n_close if n_close else 0.0)  # wall, land and closeout
    conductivity = (k, k, k_close)
    # Eliminate the *surface* Robin condition together with the half cell:
    # q = h_g (T_aw - T_s) + q_source = (T_s - T_cell) / R_half.
    # Thus q A = G (T_aw + q_source/h_g - T_cell). Adding q_source*A
    # directly to the cell equation would bypass the half-cell resistance.
    hot_drive = t_aw + (q_rad + q_imposed) / h_gas
    if not isfinite(hot_drive):
        raise DomainError("The imposed surface flux is outside the floating-point range of the wall model.",
                          code="numeric_range", field="imposed_heat_flux_w_m2")
    hot_half_resistance = 0.5 * dz[0] / k
    pattern = _pattern(n_ch, n_land, n_wall, n_height, n_close)

    def conductance(name: str, one: int, two: int) -> float:
        if name == "across":
            return conductivity[one] * dz[one] / (0.5 * (dy[int(two > 0)] + dy[int(two > 1)]))
        if name[:2] == "up":  # series half cells (different materials across the bond)
            return dy[int(name[3])] / (0.5 * dz[one] / conductivity[one] + 0.5 * dz[two] / conductivity[two])
        if name == "hot":
            return dy[one] / (0.5 * dz[0] / k + 1.0 / h_gas)
        if name == "outer":
            return dy[one] / (0.5 * dz[2] / k_close + 1.0 / h_out) if h_out > 0.0 else 0.0
        if name == "side":
            return dz[1] / (0.5 * dy[1] / k + 1.0 / h_cool)
        return dy[0] / ((0.5 * dz[0] / k if name == "floor" else 0.5 * dz[2] / k_close) + 1.0 / h_cool)

    sizes = [conductance(*kind) for kind in pattern.kinds]
    matrix = []
    for length, entries, diagonal in pattern.rows:
        row = [0.0] * length
        for place, joint in entries:
            row[place] = -sizes[joint]
        row[-1] = fsum([sizes[joint] for joint in diagonal])
        matrix.append(row)
    rhs = [0.0] * len(matrix)
    for cell, face in pattern.hot:
        rhs[cell] += sizes[face] * hot_drive
    for cell, face, _ in pattern.cooled:
        rhs[cell] += sizes[face] * t_b
    for cell, face in pattern.outer:
        rhs[cell] += sizes[face] * t_out
    found = solve_profile(matrix, rhs)
    if found is None:
        raise DomainError("Wall conduction matrix is not positive definite.", code="wall_matrix_singular")
    temperatures = found
    if not all(isfinite(t) and t > 0 for t in temperatures):
        raise DomainError("Wall temperatures must remain finite and above absolute zero.",
                          code="wall_temperature")
    gained = [sizes[face] * (hot_drive - temperatures[cell]) for cell, face in pattern.hot]
    heat_in = fsum(gained)
    areas = [dz[1] if side else dy[0] for _, _, side in pattern.cooled]
    lost = [sizes[face] * (temperatures[cell] - t_b) for cell, face, _ in pattern.cooled]
    heat_out = fsum(lost) + fsum([sizes[face] * (temperatures[cell] - t_out) for cell, face in pattern.outer])
    widths = [dy[0]] * n_ch + [dy[1]] * n_land
    y_centre = [half_channel * (i + 0.5) / n_ch for i in range(n_ch)] + [half_channel + half_land * (i + 0.5) / n_land for i in range(n_land)]
    surface = [(y, temperatures[cell] + hot_half_resistance * heat / size)
               for (cell, _), y, heat, size in zip(pattern.hot, y_centre, gained, widths, strict=True)]
    if not all(isfinite(t) and t > 0 for _, t in surface):
        raise DomainError("Hot-surface temperatures must remain finite and above absolute zero.",
                          code="wall_temperature")
    peak = max(surface, key=lambda item: item[1])
    wetted = fsum(areas)
    # wetted-surface temperature T_b + q/h_c, area-weighted
    coolant_wall = fsum([(t_b + heat / area / h_cool) * area for heat, area in zip(lost, areas, strict=True)]) / wetted
    result = WallSection(
        peak_hot_wall_temperature_k=peak[1],
        minimum_hot_wall_temperature_k=min(t for _, t in surface),
        mean_hot_wall_temperature_k=fsum([t * d for (_, t), d in zip(surface, widths, strict=True)]) / (0.5 * pitch),
        mean_coolant_wall_temperature_k=coolant_wall,
        heat_per_length_w_m=heat_in,
        mean_heat_flux_w_m2=heat_in / (0.5 * pitch),
        energy_residual_w_m=heat_in - heat_out,
        peak_location_y_m=peak[0],
        hot_surface=tuple(surface),
    )
    if not all(isfinite(value) for value in (result.heat_per_length_w_m, result.mean_heat_flux_w_m2,
                                            result.mean_hot_wall_temperature_k,
                                            result.mean_coolant_wall_temperature_k, result.energy_residual_w_m)):
        raise DomainError("The wall heat balance is outside the floating-point range of the model.", code="numeric_range")
    return result
