"""Density, sound speed and velocity of the gas along a chamber in which the propellant is still burning.

Near the injector the chamber is not filled with combustion gas. A propellant
that enters as a gas, such as the hydrogen or methane of a coaxial injector,
is there before it burns; it is cold and dense and carries sound slowly.
Transverse modes collect in that zone: their frequency falls, they hardly feel
the nozzle, and they sit where the flames are. A chamber filled with uniform
hot gas shows none of this.

Model. The gas at a station is the burned gas made so far and the gaseous
propellant not yet burned, side by side and unmixed, at one pressure and one
velocity. With ``b`` the burned share of the propellant, ``Y_i`` the mass share
of the gaseous propellant ``i`` and ``v`` specific volumes, one kilogram of total
flow has brought at that station

* the gas mass ``b + (1 - b) sum Y_i``,
* the volume ``b v_b + (1 - b) sum Y_i v_i``, which fixes the velocity,
* the compressibility of its parts, weighted with their volumes.

Liquid that has not burned is left out: drops and dense jets are too heavy to
follow a wave of some kilohertz and take little volume. A chamber fed with
liquids only is therefore uniform in this model.

Unmixed gas of one velocity is the slow limit. If the burned gas mixes with the
remaining fuel, a few per cent of burned propellant already heat all of it, and
the sound speed near the injector is close to the final one. A real chamber lies
between this model and uniform hot gas. In the firings compared in
``docs/ACOUSTIC_STABILITY.md`` the first tangential mode is close to this model,
while the spacing of the higher modes says that the layers are weaker than here.
A flame length fitted to measured frequencies is therefore an effective one, not
the length of the visible flame. It sets the share of the chamber that is cold
and is an input.

The result is a set of combustion planes with the gas between them, for
:class:`~rocket_propulsion.acoustics.chamber_modes.AcousticChamber`. The planes
are placed so that burned share and specific volume both advance in even steps.

A profile from a flow simulation replaces the model: :func:`tabulated_flame`
takes the mean gas at a number of stations and places the planes in the same way.
"""

from __future__ import annotations

from bisect import bisect_right
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import accumulate, pairwise
from math import fsum, sqrt

from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.core.validation import numeric_range_guard, real_tuple, records

from ._checks import counting, nonnegative, positive
from .chamber_modes import CombustionPlane, GasLayer

__all__ = ["GasStation", "StratifiedFlame", "UnburnedGas", "stratified_flame", "tabulated_flame"]


@dataclass(frozen=True, slots=True)
class UnburnedGas:
    """Propellant that enters the chamber as a gas.

    Attributes
    ----------
    mass_fraction : float
        Share of the total propellant flow, above 0 and at most 1.
    density_kg_m3, sound_speed_m_s : float
        State at the chamber pressure and the injection temperature.
    """

    mass_fraction: float
    density_kg_m3: float
    sound_speed_m_s: float

    def __post_init__(self) -> None:
        for name in ("mass_fraction", "density_kg_m3", "sound_speed_m_s"):
            object.__setattr__(self, name, positive(getattr(self, name), name))
        if self.mass_fraction > 1.0:
            raise DomainError("mass_fraction must not exceed 1.", field="mass_fraction")


@dataclass(frozen=True, slots=True)
class GasStation:
    """Mean gas where a stated share of the propellant has burned.

    Attributes
    ----------
    position_m : float
    burned_fraction : float
    density_kg_m3, sound_speed_m_s : float
    velocity_ratio : float
        Mean velocity over that of the fully burned flow.
    """

    position_m: float
    burned_fraction: float
    density_kg_m3: float
    sound_speed_m_s: float
    velocity_ratio: float


@dataclass(frozen=True, slots=True)
class StratifiedFlame:
    """Combustion planes and the gas between them.

    Attributes
    ----------
    combustion : tuple of CombustionPlane
    layers : tuple of GasLayer
        One more than there are planes; both are fields of an ``AcousticChamber``.
    stations : tuple of GasStation
        The same gas as a profile along the axis, one station per layer edge.
    """

    combustion: tuple[CombustionPlane, ...]
    layers: tuple[GasLayer, ...]
    stations: tuple[GasStation, ...]


def _layered(state: Callable[[float], tuple[float, float, float]], growth: Callable[[float], float],
             position_of: Callable[[float], float], count: int) -> StratifiedFlame:
    """Planes at even steps of burned share and specific volume.

    ``state`` gives density, sound speed and velocity ratio over the burned share, ``growth``
    the change of the specific volume since the face, which never falls.
    """
    density, speed, _ = state(1.0)
    total = growth(1.0)

    def progress(burned: float) -> float:
        if total < 1e-12 / density:
            return burned
        return 0.5 * burned + 0.5 * growth(burned) / total

    def burned_at(level: float) -> float:
        low, high = 0.0, 1.0
        for _ in range(60):
            middle = 0.5 * (low + high)
            low, high = (middle, high) if progress(middle) < level else (low, middle)
        return 0.5 * (low + high)

    edges = [0.0, *(burned_at(k / count) for k in range(1, count)), 1.0]
    centres = [burned_at((k + 0.5) / count) for k in range(count)]
    places = [nonnegative(position_of(burned), "position_of") for burned in (*centres, *edges)]
    combustion = tuple(CombustionPlane(place, after - before)
                       for place, before, after in zip(places[:count], edges, edges[1:]))
    if combustion[0].position_m <= 0.0 or any(
            b.position_m <= a.position_m for a, b in pairwise(combustion)):
        raise DomainError("position_of must rise with the burned share.", field="position_of")
    states = [*(state(burned) for burned in edges[:-1]), (density, speed, 1.0)]
    return StratifiedFlame(
        combustion, tuple(GasLayer(a / density, b / speed, u) for a, b, u in states),
        tuple(GasStation(place, burned, a, b, u) for place, burned, (a, b, u) in zip(places[count:], edges, states)))


@numeric_range_guard("unburned")
def stratified_flame(*, burned_density_kg_m3: float, burned_sound_speed_m_s: float,
                     unburned: Sequence[UnburnedGas], position_of: Callable[[float], float],
                     planes: int = 24) -> StratifiedFlame:
    """Gas along the chamber for a stated progress of combustion.

    Parameters
    ----------
    burned_density_kg_m3, burned_sound_speed_m_s : float
        Combustion gas at the nozzle entrance.
    unburned : sequence of UnburnedGas
        Propellants injected as gas; empty when all are liquid, which gives
        uniform gas.
    position_of : callable
        Distance from the injector face, in m, where the share ``b`` of the
        propellant has burned, for ``b`` from 0 to 1. Must rise with ``b``.
    planes : int, optional
        Number of combustion planes, 4 to 200. The error of a mode falls with
        its square; 24 planes give a frequency to about 0.05 %.

    Returns
    -------
    StratifiedFlame
    """
    gases = records(unburned, UnburnedGas, "unburned")
    density = positive(burned_density_kg_m3, "burned_density_kg_m3")
    speed = positive(burned_sound_speed_m_s, "burned_sound_speed_m_s")
    count = counting(planes, "planes", 4, 200)
    if not callable(position_of):
        raise DomainError("position_of must be callable.", field="position_of")
    share = fsum(gas.mass_fraction for gas in gases)
    if share > 1.0 + 1e-9:
        raise DomainError("The gaseous propellants cannot exceed the total flow.", field="unburned",
                          details={"sum": share})
    cold_volume = fsum(gas.mass_fraction / gas.density_kg_m3 for gas in gases)
    cold_yield = fsum(gas.mass_fraction / (gas.density_kg_m3 * gas.sound_speed_m_s) ** 2 for gas in gases)

    def state(burned: float) -> tuple[float, float, float]:
        """Density, sound speed and velocity ratio."""
        if not gases:
            return density, speed, burned
        mass = burned + (1.0 - burned) * share
        volume = burned / density + (1.0 - burned) * cold_volume
        # sum of volume/(rho c^2): the volume lost per unit of pressure
        soft = burned / (density * speed) ** 2 + (1.0 - burned) * cold_yield
        return mass / volume, volume / sqrt(mass * soft), volume * density

    first = 1.0 / state(0.0)[0]
    return _layered(state, lambda burned: abs(1.0 / state(burned)[0] - first), position_of, count)


@numeric_range_guard("positions_m")
def tabulated_flame(*, positions_m: Sequence[float], burned_fractions: Sequence[float],
                    densities_kg_m3: Sequence[float], sound_speeds_m_s: Sequence[float],
                    velocities_m_s: Sequence[float], planes: int = 24) -> StratifiedFlame:
    """Gas along the chamber from a table, such as the section means of a flow simulation.

    Between the rows the specific volume, the sound speed, the velocity and the
    position are linear in the burned share.

    Parameters
    ----------
    positions_m : sequence of float
        Distance from the injector face, rising from 0; 2 to 400 values.
    burned_fractions : sequence of float
        Share of the propellant that has burned, rising from 0 to 1.
    densities_kg_m3, sound_speeds_m_s : sequence of float
        Mean gas of the section. Its sound speed is the effective one,
        ``(rho <1/(rho c^2)>)^(-1/2)`` with volume averages, not the mean of ``c``.
    velocities_m_s : sequence of float
        Mean axial velocity of the gas; it may not fall. Only the ratio to the
        last row is used. Density times velocity is the gas flow of the section:
        no row may carry more than the last one, up to 5 % for the error of
        section means.
    planes : int, optional
        Number of combustion planes, 4 to 200.

    Returns
    -------
    StratifiedFlame
        Its layers are relative to the last row, which stands for the gas at the
        nozzle entrance.
    """
    columns = [real_tuple(values, name) for values, name in (
        (positions_m, "positions_m"), (burned_fractions, "burned_fractions"), (densities_kg_m3, "densities_kg_m3"),
        (sound_speeds_m_s, "sound_speeds_m_s"), (velocities_m_s, "velocities_m_s"))]
    places, burned, densities, speeds, velocities = columns
    count = counting(planes, "planes", 4, 200)
    if not 2 <= len(places) <= 400 or any(len(column) != len(places) for column in columns):
        raise DomainError("The profile needs 2 to 400 rows of equal length.", field="positions_m")
    for values, name in ((densities, "densities_kg_m3"), (speeds, "sound_speeds_m_s")):
        if min(values) <= 0.0:
            raise DomainError(f"{name} must be positive.", field=name)
    if places[0] != 0.0 or any(b <= a for a, b in pairwise(places)):
        raise DomainError("The positions must rise from 0 at the injector face.", field="positions_m")
    if burned[0] != 0.0 or burned[-1] != 1.0 or any(b <= a for a, b in pairwise(burned)):
        raise DomainError("The burned share must rise from 0 to 1.", field="burned_fractions")
    if velocities[0] < 0.0 or velocities[-1] <= 0.0 or any(b < a for a, b in pairwise(velocities)):
        raise DomainError("The velocity must not fall along the chamber.", field="velocities_m_s")
    flows = [density * velocity for density, velocity in zip(densities, velocities)]
    if max(flows) > 1.05 * flows[-1]:
        raise DomainError("The gas of a row carries more mass than the whole flow at the end of the table.",
                          field="velocities_m_s", details={"largest_ratio": max(flows) / flows[-1]})
    volumes = tuple(1.0 / value for value in densities)
    growth = tuple(accumulate((abs(b - a) for a, b in pairwise(volumes)), initial=0.0))

    def between(column: Sequence[float], share: float) -> float:
        k = min(max(bisect_right(burned, share), 1), len(burned) - 1)
        part = (share - burned[k - 1]) / (burned[k] - burned[k - 1])
        return column[k - 1] + part * (column[k] - column[k - 1])

    return _layered(
        lambda share: (1.0 / between(volumes, share), between(speeds, share), between(velocities, share) / velocities[-1]),
        lambda share: between(growth, share), lambda share: between(places, share), count)
