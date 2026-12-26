"""Cooling channels that hold for the whole band of the heat flux.

The heat flux of the gas is the least certain number of a cooled chamber. Comparisons with measurements give it a band, such as 0.77 to 1.19 times
that of the solved boundary layer at a throat (``validation/jpl_nozzle_layer``). A channel that is just good enough for the calculated flux
fails at one end of the band. :func:`design_cooling_channels` looks for the channels with the smallest loss of pressure whose wall stays below
its limit at both ends. It also designs for the calculated flux alone, so that the price of the certainty is known.

The band is a factor on the heat flux of every station. A larger factor makes the wall hotter and the coolant warmer and faster, so the ends of the
band decide. :attr:`CoolingDesign.between` checks that at heat fluxes inside the band.

With ``layer_gas`` the heat flux is that of the boundary layer of :mod:`~rocket_propulsion.heat_transfer.nozzle_layer`. Every end of the band then
has a layer on its own wall. The factor of the layer over Bartz's formula differs by up to a tenth between a wall at 760 and one at 980 K.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from math import cos, fsum, inf, pi, radians
from typing import Any

from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.core.metadata import WarningMessage
from rocket_propulsion.core.validation import integer, real
from rocket_propulsion.heat_transfer.layer_cooling import LayerCooling, solve_layer_cooling
from rocket_propulsion.heat_transfer.layer_gas import LayerGas
from rocket_propulsion.heat_transfer.regen_chamber import (
    ChannelProfile,
    CoolingChannels,
    RegenChamberResult,
    solve_regen_chamber,
)
from rocket_propulsion.thermodynamics.heat_transfer import snapshot_thermal_contour
from rocket_propulsion.thermodynamics.materials import get_wall_material

from .optimisation import DesignVariable, Evaluation, Optimum, optimise

__all__ = ["ChannelLimits", "ChannelRanges", "CoolingDesign", "design_cooling_channels"]

#: Places of the wall whose channels are chosen; between them the dimensions are linear.
PLACES = ("inlet", "throat", "exit")

#: Stations of a coarse search: all up to this area ratio, and every so many elsewhere. Its rounds end when no correction of a limit changes by more
#: than this (library choices; the wall is hottest just in front of the throat).
NEAR_THROAT, EVERY, SHIFT_TOLERANCE = 1.3, 10, 1.0e-3
#: Name of the correction of the objective among those of the limits.
LOSS = "loss of pressure"


@dataclass(frozen=True, slots=True)
class ChannelRanges:
    """What the optimiser may change.

    Attributes
    ----------
    width_m, height_m : tuple of (float, float)
        Smallest and largest channel.
    hot_wall_thickness_m : float or tuple of (float, float)
        A given thickness, or a range from which one thickness for the whole wall is chosen.
    tapered : bool, default True
        Choose width and height at the inlet, throat and exit of the contour. Otherwise one width and one height.
    """

    width_m: tuple[float, float]
    height_m: tuple[float, float]
    hot_wall_thickness_m: float | tuple[float, float]
    tapered: bool = True


@dataclass(frozen=True, slots=True)
class ChannelLimits:
    """What every design must obey.

    Attributes
    ----------
    wall_temperature_k : float, optional
        Highest temperature of the hot wall. By default the reference limit of the wall material.
    smallest_land_m : float
        Metal between two channels.
    largest_aspect_ratio : float
        Height over width of a channel.
    coolant_outlet_temperature_k : float, optional
        Highest temperature of the coolant at the outlet.
    coolant_outlet_pressure_pa : float, optional
        Lowest pressure of the coolant at the outlet, for the injector behind it.
    coolant_mach : float
        Highest Mach number of the coolant.
    """

    wall_temperature_k: float | None = None
    smallest_land_m: float = 0.8e-3
    largest_aspect_ratio: float = 8.0
    coolant_outlet_temperature_k: float | None = None
    coolant_outlet_pressure_pa: float | None = None
    coolant_mach: float = 0.3


@dataclass(frozen=True, slots=True)
class CoolingDesign:
    """Result of :func:`design_cooling_channels`.

    Attributes
    ----------
    channels : ChannelProfile
        The design that holds for the whole band.
    cooling : dict of str to RegenChamberResult
        Its wall and coolant for ``"nominal"``, ``"low"`` and ``"high"`` heat flux.
    optimum : Optimum
        How it was found: limits that decide with their prices, residual, calls of the model. Its objective is the loss of pressure in bar.
    nominal_channels : ChannelProfile
        The design for the calculated flux alone.
    nominal_optimum : Optimum
    nominal_at_high : RegenChamberResult or None
        What becomes of that design at the upper end of the band; None if the coolant does not get through.
    allowed_wall_temperature_k : float
    price_pa : float
        Loss of pressure of the first design beyond that of the second, both at the calculated flux.
    price_of_a_kelvin_pa : float
        Loss of pressure that one more kelvin of allowed wall temperature would save.
    between : float
        Largest value of a limit at nine heat fluxes inside the band. If the ends decide, it is not above the largest violation of ``optimum``.
    film_factors : dict of str to tuple of float
        Heat flux over that of Bartz's formula for every scenario and station.
    layer_rounds : int
        How often the boundary layers were solved anew on the walls of the last design; zero without them.
    layer_change : float
        Largest relative change of the heat flux of the layers in the last round.
    warnings : tuple of WarningMessage
    """

    channels: ChannelProfile
    cooling: dict[str, RegenChamberResult]
    optimum: Optimum
    nominal_channels: ChannelProfile
    nominal_optimum: Optimum
    nominal_at_high: RegenChamberResult | None
    allowed_wall_temperature_k: float
    price_pa: float
    price_of_a_kelvin_pa: float
    between: float
    film_factors: dict[str, tuple[float, ...]]
    layer_rounds: int
    layer_change: float
    warnings: tuple[WarningMessage, ...]


def _range(value: Any, name: str) -> tuple[float, float]:
    if not isinstance(value, Sequence) or len(value) != 2:
        raise InputError(f"{name} needs a smallest and a largest value.", field=name)
    low, high = real(value[0], name), real(value[1], name)
    if not 0.0 < low < high:
        raise DomainError(f"The range of {name} must rise and be positive.", field=name)
    return low, high


class _Channels:
    """From design variables to channels, limits and the loss of pressure."""

    def __init__(self, arguments: Mapping[str, Any], ranges: ChannelRanges, limits: ChannelLimits, band: Mapping[str, float],
                 coarse: bool) -> None:
        channels = arguments["channels"]
        if not isinstance(channels, CoolingChannels):
            raise InputError("The design starts from CoolingChannels with one cross-section.", field="channels")
        given = arguments.get("film_factors")
        contour = snapshot_thermal_contour(arguments["contour"])
        count = len(contour.stations)
        carried = [1.0] * count if given is None else [real(given, "film_factors")] * count if isinstance(given, (int, float)) \
            else [real(value, "film_factors") for value in given]
        self.arguments = {**{name: value for name, value in arguments.items() if name != "film_factors"}, "contour": contour}
        self.start, self.limits, self.band = channels, limits, band
        self.factors: dict[str, tuple[float, ...]] = {name: tuple(share * value for value in carried) for name, share in band.items()}
        throat = min(contour.stations, key=lambda item: item.area_ratio)
        # Stations of the search, and what the full contour adds to each limit and to the loss of pressure of a design found with them.
        middle = contour.stations.index(throat)
        self.coarse = coarse
        self.searched = [k for k, item in enumerate(contour.stations) if (
            not coarse or k in (0, count - 1) or item.area_ratio <= NEAR_THROAT or (k - middle) % EVERY == 0)]
        self.shift: dict[str, dict[str, float]] = {name: {} for name in band}
        self.x = (contour.stations[0].x_m, throat.x_m, contour.stations[-1].x_m)
        self.radii = [(item.x_m, item.radius_m) for item in contour.stations]
        self.tapered = ranges.tapered and self.x[0] < self.x[1] < self.x[2]
        width, height = _range(ranges.width_m, "width_m"), _range(ranges.height_m, "height_m")
        thickness = ranges.hot_wall_thickness_m
        self.fixed = real(thickness, "hot_wall_thickness_m") if isinstance(thickness, (int, float)) else None
        self.variables = [self._variable(f"{name}_{place}" if self.tapered else name, low, high, begin)
                          for name, (low, high), begin in (("width_m", width, channels.width_m), ("height_m", height, channels.height_m))
                          for place in (PLACES if self.tapered else ("",))]
        if self.fixed is None:
            low, high = _range(thickness, "hot_wall_thickness_m")
            self.variables.append(self._variable("hot_wall_thickness_m", low, high, channels.hot_wall_thickness_m))
        elif self.fixed <= 0.0:
            raise DomainError("The hot wall must have a thickness.", field="hot_wall_thickness_m")
        allowed = limits.wall_temperature_k
        if allowed is None:
            name = arguments.get("wall_material", "grcop-84")
            stated = get_wall_material(name).maximum_service_temperature if name is not None else None
            if stated is None:
                raise InputError("The wall needs a temperature limit.", field="wall_temperature_k")
            allowed = stated.value
        self.allowed = real(allowed, "wall_temperature_k")
        for name in ("smallest_land_m", "largest_aspect_ratio", "coolant_mach"):
            if real(getattr(limits, name), name) <= 0.0:
                raise DomainError(f"{name} must be positive.", field=name)

    @staticmethod
    def _variable(name: str, low: float, high: float, begin: float) -> DesignVariable:
        return DesignVariable(name, low, high, min(max(begin, low), high))

    def profile(self, values: Mapping[str, float]) -> ChannelProfile:
        def three(name: str) -> tuple[float, ...]:
            return tuple(values[f"{name}_{place}"] for place in PLACES) if self.tapered else (values[name],) * 3

        thickness = self.fixed if self.fixed is not None else values["hot_wall_thickness_m"]
        return ChannelProfile(self.x, three("width_m"), three("height_m"), (thickness,) * 3, self.start.count,
                              self.start.roughness_m, self.start.helix_angle_deg)

    def solve(self, profile: ChannelProfile, factors: Sequence[float]) -> RegenChamberResult:
        return solve_regen_chamber(**{**self.arguments, "channels": profile, "film_factors": factors})

    def quick(self, profile: ChannelProfile, factors: Sequence[float]) -> RegenChamberResult:
        """The same with the stations of the search."""
        if not self.coarse:
            return self.solve(profile, factors)
        contour = self.arguments["contour"]
        return solve_regen_chamber(**{**self.arguments, "contour": replace(contour, stations=tuple(contour.stations[k] for k in self.searched)),
                                      "channels": profile, "film_factors": [factors[k] for k in self.searched]})

    def compare(self, profile: ChannelProfile, scenario: str, full: RegenChamberResult | None) -> float:
        """Correct the search by what the full contour makes of this design; the largest change of a correction."""
        fine = self.solve(profile, self.factors[scenario]) if full is None else full
        rough = self.quick(profile, self.factors[scenario])
        there, here, old = self.judge(profile, fine), self.judge(profile, rough), self.shift[scenario]
        new = {name: there[name] - value for name, value in here.items()}
        new[LOSS] = 1e-5 * (fine.coolant_pressure_drop_pa - rough.coolant_pressure_drop_pa)
        self.shift[scenario] = new
        return max(abs(value - old.get(name, 0.0)) for name, value in new.items() if name != LOSS)

    def land(self, profile: ChannelProfile, x: float, radius: float) -> float:
        width, _, thickness = profile.geometry_at(x)
        return 2.0 * pi * (radius + thickness) * cos(radians(profile.helix_angle_deg)) / self.start.count - width

    def judge(self, profile: ChannelProfile, found: RegenChamberResult) -> dict[str, float]:
        """Every limit as ``value / allowed - 1``, one for every station."""
        limits = self.limits
        answer = {f"wall {item.x_m:.6g}": item.hot_wall_temperature_k / self.allowed - 1.0 for item in found.stations}
        answer.update((f"coolant mach {item.x_m:.6g}", item.coolant_mach / limits.coolant_mach - 1.0) for item in found.stations)
        for x, radius in self.radii:
            width, height, _ = profile.geometry_at(x)
            answer[f"land {x:.6g}"] = 1.0 - self.land(profile, x, radius) / limits.smallest_land_m
            answer[f"aspect {x:.6g}"] = height / (width * limits.largest_aspect_ratio) - 1.0
        if limits.coolant_outlet_temperature_k is not None:
            answer["coolant outlet temperature"] = found.coolant_outlet_temperature_k / limits.coolant_outlet_temperature_k - 1.0
        if limits.coolant_outlet_pressure_pa is not None:
            answer["coolant outlet pressure"] = 1.0 - found.coolant_outlet_pressure_pa / limits.coolant_outlet_pressure_pa
        return answer

    def __call__(self, values: Mapping[str, float], scenario: str) -> Evaluation:
        profile = self.profile(values)
        if min(self.land(profile, x, radius) for x, radius in self.radii) <= 0.0:
            raise DomainError("The channels do not fit the circumference.", field="width_m")
        found, shift = self.quick(profile, self.factors[scenario]), self.shift[scenario]
        return Evaluation(1e-5 * found.coolant_pressure_drop_pa + shift.get(LOSS, 0.0),
                          {name: value + shift.get(name, 0.0) for name, value in self.judge(profile, found).items()})


@dataclass(slots=True)
class _Settled:
    optimum: Optimum
    factors: dict[str, tuple[float, ...]]
    rounds: int
    change: float


def _settle(problem: _Channels, scenarios: Sequence[str], begin: Mapping[str, float] | None, layer_gas: LayerGas | None,
            layer_options: Mapping[str, Any], options: Mapping[str, Any], tolerance: float, limit: int) -> _Settled:
    """Optimum whose boundary layers belong to its own walls, and whose limits are those of the full contour."""
    values = {item.name: item.start for item in problem.variables} if begin is None else begin
    found: Optimum | None = None
    change, count = inf, 0
    for count in range(1, limit + 1):
        channels = problem.profile(values)  # type: ignore[arg-type]
        layers: dict[str, LayerCooling] = {}
        if layer_gas is not None:
            layers = {name: solve_layer_cooling(layer_gas, {**problem.arguments, "channels": channels}, heat_flux_factor=problem.band[name],
                                                first_factors=problem.factors[name], **layer_options) for name in scenarios}
            change = max(abs(new / old - 1.0) for name in scenarios
                         for new, old in zip(layers[name].film_factors, problem.factors[name], strict=True))
            problem.factors.update((name, item.film_factors) for name, item in layers.items())
        stands = layer_gas is None or change <= tolerance
        if problem.coarse:
            try:
                shifted = max(problem.compare(channels, name, layers[name].cooling if name in layers else None) for name in scenarios)
            except DomainError:
                if found is not None:
                    raise
                shifted = inf  # the start need not let the coolant through
            stands = stands and shifted <= SHIFT_TOLERANCE
        if found is not None and stands:
            break
        found = optimise(problem, [replace(item, start=min(max(values[item.name], item.lowest), item.highest))  # type: ignore[type-var]
                                   for item in problem.variables], scenarios=scenarios, **options)
        values = found.values
        if layer_gas is None and not problem.coarse:
            break
    assert found is not None
    return _Settled(found, dict(problem.factors), 0 if layer_gas is None else count, 0.0 if layer_gas is None else change)


def design_cooling_channels(arguments: Mapping[str, Any], ranges: ChannelRanges, limits: ChannelLimits, *, heat_flux_band: tuple[float, float],
                            layer_gas: LayerGas | None = None, layer_options: Mapping[str, Any] | None = None, starts: int = 1,
                            tolerance: float = 1e-4, iterations: int = 60, layer_tolerance: float = 5e-3, maximum_rounds: int = 8,
                            coarse_search: bool = False) -> CoolingDesign:
    """Channels with the smallest loss of pressure whose wall survives the whole band of the heat flux.

    Parameters
    ----------
    arguments : mapping
        Arguments of :func:`~rocket_propulsion.heat_transfer.regen_chamber.solve_regen_chamber`. The channels give the start, their number and
        their roughness. ``film_factors``, for a formula with a known mean error, belong to the calculated flux and are kept.
    ranges : ChannelRanges
    limits : ChannelLimits
    heat_flux_band : (float, float)
        True heat flux over the calculated one, lowest and highest. One must lie between them.
    layer_gas : LayerGas, optional
        Take the heat flux from a boundary layer with this gas. The layers of all scenarios are solved again on the walls of each design until
        they stand still.
    layer_options : mapping, optional
        ``closure``, ``nodes``, ``spacing`` and ``inlet_momentum_thickness_m`` of
        :func:`~rocket_propulsion.heat_transfer.layer_cooling.solve_layer_cooling`.
    starts, tolerance, iterations
        As in :func:`.optimise`; the tolerance is relative to the limits.
    layer_tolerance : float, default 0.005
        Relative change of the heat flux of the layers that ends the rounds.
    maximum_rounds : int, default 8
    coarse_search : bool, default False
        Search with the stations around the throat and every tenth one elsewhere. After each search the full contour is solved, and its
        differences correct the limits and the loss of pressure of the next one, until they change by less than a thousandth. The
        design then obeys the limits of the full contour, for a third to a half of the work with 41 stations.

    Returns
    -------
    CoolingDesign

    Notes
    -----
    Stress, creep, fatigue and the making of the channels are not part of the limits, except the smallest land and the aspect ratio.
    """
    low, high = real(heat_flux_band[0], "heat_flux_band"), real(heat_flux_band[1], "heat_flux_band")
    if not 0.0 < low <= 1.0 <= high:
        raise DomainError("The band of the heat flux must contain one.", field="heat_flux_band")
    if layer_gas is not None and "film_factors" in arguments:
        raise InputError("The boundary layer replaces the factors on the film coefficient.", field="film_factors")
    settle, limit = real(layer_tolerance, "layer_tolerance"), integer(maximum_rounds, "maximum_rounds")
    if settle <= 0.0 or limit < 2:
        raise DomainError("The rounds of the layer need a positive tolerance and a number of two or more.", field="maximum_rounds")
    band = {"nominal": 1.0, "low": low, "high": high}
    problem, alone = (_Channels(arguments, ranges, limits, band, bool(coarse_search)) for _ in range(2))
    options: dict[str, Any] = {"starts": starts, "tolerance": tolerance, "difference": 1e-4, "iterations": iterations}
    layers = dict(layer_options or {})
    plain = _settle(alone, ("nominal",), None, layer_gas, layers, options, settle, limit)
    scenarios = ["nominal", *(name for name in ("high", "low") if band[name] != 1.0)]
    problem.factors = {name: tuple(share * value for value in plain.factors["nominal"]) for name, share in band.items()}
    safe = plain if len(scenarios) == 1 else _settle(problem, scenarios, plain.optimum.values, layer_gas, layers, options, settle, limit)
    channels, nominal_channels = problem.profile(safe.optimum.values), problem.profile(plain.optimum.values)
    factors = {name: safe.factors[name] if name in scenarios else safe.factors["nominal"] for name in band}
    cooling = {name: problem.solve(channels, factors[name]) for name in band}
    beyond: RegenChamberResult | None
    try:
        if layer_gas is None:
            beyond = problem.solve(nominal_channels, tuple(high * value for value in plain.factors["nominal"]))
        else:
            beyond = solve_layer_cooling(layer_gas, {**problem.arguments, "channels": nominal_channels}, heat_flux_factor=high,
                                         first_factors=factors["high"], **layers).cooling
    except DomainError:
        beyond = None
    between = -inf
    for share in (0.1 * k for k in range(1, 10)):
        mixed = [a + share * (b - a) for a, b in zip(factors["low"], factors["high"], strict=True)]
        between = max(between, *problem.judge(channels, problem.solve(channels, mixed)).values())
    notes = [*safe.optimum.warnings]
    broken = max(max(problem.judge(channels, item).values()) for item in cooling.values())
    if layer_gas is not None and safe.change > settle:
        notes.append(WarningMessage("layers_not_settled", f"The heat flux of the boundary layers still changed by {safe.change:.2%} in the "
                                    "last round.", severity="warning", field="maximum_rounds"))
    if between > max(broken, tolerance) + 1e-6:
        notes.append(WarningMessage("ends_do_not_decide", f"Inside the band a limit is broken by {between:.3g}, more than at its ends "
                                    f"({broken:.3g}).", severity="warning", field="heat_flux_band"))
    notes.append(WarningMessage(
        "heat_flux_band", f"The design holds for heat fluxes from {low:g} to {high:g} times the calculated ones. The band is an input. Stress, "
        "creep and fatigue are not among the limits.", severity="info", field="heat_flux_band"))
    return CoolingDesign(
        channels, cooling, safe.optimum, nominal_channels, plain.optimum, beyond, problem.allowed,
        1e5 * (safe.optimum.objective_by_scenario["nominal"] - plain.optimum.objective),
        1e5 * fsum(item.price for item in safe.optimum.active if item.name.startswith("wall ")) / problem.allowed,
        between, factors, max(safe.rounds, plain.rounds), safe.change, tuple(notes))
