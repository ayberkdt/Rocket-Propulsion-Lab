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

from rocket_propulsion.core.errors import DomainError, InputError, fields_named
from rocket_propulsion.core.metadata import WarningMessage
from rocket_propulsion.core.validation import integer, real
from rocket_propulsion.heat_transfer.cooling_sensitivity import station_derivatives
from rocket_propulsion.heat_transfer.layer_cooling import solve_layer_cooling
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

#: Change of the wall temperature that ends the iteration between wall and layer in a round of the search. What it leaves is a third of it or less,
#: and the next round begins with it.
LAYER_TOLERANCE_K = 2.0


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
        How it was found: limits that decide with their prices, residual, steps and calls of the model in all rounds. Its objective is the loss
        of pressure in bar.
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

    def __init__(self, arguments: Mapping[str, Any], ranges: ChannelRanges, limits: ChannelLimits, band: Mapping[str, float]) -> None:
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
        self.known: dict[tuple[Any, ...], RegenChamberResult] = {}  # marches of this round
        first, last = contour.stations[0].x_m, contour.stations[-1].x_m
        inside = first < throat.x_m < last
        self.x = (first, throat.x_m, last) if inside else (first, last)
        self.tapered = ranges.tapered and inside
        # Name of every station, its part of the circumference for one channel, the place in front of it and the share of the way to the next.
        self.around = 2.0 * pi * cos(radians(channels.helix_angle_deg)) / channels.count
        self.places = []
        for item in contour.stations:
            k = 1 if inside and item.x_m > throat.x_m else 0
            self.places.append((f"{item.x_m:.6g}", self.around * item.radius_m, k, (item.x_m - self.x[k]) / (self.x[k + 1] - self.x[k])))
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
        coolant, thickest = arguments["coolant"], self.fixed if self.fixed is not None else self.variables[-1].highest
        left = min(pitch for _, pitch, _, _ in self.places) + self.around * thickest - width[0]
        pressure, temperature = limits.coolant_outlet_pressure_pa, limits.coolant_outlet_temperature_k
        for name, never, message in (
                ("smallest_land_m", left < limits.smallest_land_m, f"Even the narrowest channels leave only {1e3 * left:.3g} mm of metal between them."),
                ("largest_aspect_ratio", height[0] / width[1] > limits.largest_aspect_ratio, "Even the lowest and widest channel is more slender."),
                ("wall_temperature_k", self.allowed <= coolant.inlet_temperature_k, "The wall must be allowed to be warmer than the coolant at its inlet."),
                ("coolant_outlet_temperature_k", temperature is not None and temperature <= coolant.inlet_temperature_k,
                 "The coolant must be allowed to become warmer than at its inlet."),
                ("coolant_outlet_pressure_pa", pressure is not None and pressure >= coolant.inlet_pressure_pa,
                 "The coolant cannot leave with the pressure of its inlet.")):
            if never:
                raise DomainError(message, field=name, code="limit_out_of_reach")

    @staticmethod
    def _variable(name: str, low: float, high: float, begin: float) -> DesignVariable:
        return DesignVariable(name, low, high, min(max(begin, low), high))

    def profile(self, values: Mapping[str, float]) -> ChannelProfile:
        def three(name: str) -> tuple[float, ...]:
            return tuple(values[f"{name}_{place}"] for place in PLACES) if self.tapered else (values[name],) * len(self.x)

        thickness = self.fixed if self.fixed is not None else values["hot_wall_thickness_m"]
        return ChannelProfile(self.x, three("width_m"), three("height_m"), (thickness,) * len(self.x), self.start.count,
                              self.start.roughness_m, self.start.helix_angle_deg)

    def solve(self, profile: ChannelProfile, factors: Sequence[float]) -> RegenChamberResult:
        """Wall and coolant of these channels; each march of a round is made once."""
        key = (profile, tuple(factors))
        if key not in self.known:
            self.known[key] = solve_regen_chamber(**self.case(profile, factors))
        return self.known[key]

    def case(self, profile: ChannelProfile, factors: Sequence[float]) -> dict[str, Any]:
        """Arguments of the cooling model."""
        return {**self.arguments, "channels": profile, "film_factors": factors}

    def changes(self, values: Mapping[str, float], scenario: str) -> dict[str, Evaluation]:
        """Change of the loss of pressure and of every limit per unit of each variable."""
        factors, limits, step, found = self.factors[scenario], self.limits, 1e-5, {}
        solved = self.solve(self.profile(values), factors)
        names = self.judge(self.profile(values), solved)
        for item in station_derivatives(lambda inputs: self.case(self.profile(inputs), factors), values, result=solved):
            wide, narrow = (self.profile({**values, item.input: item.value * (1.0 + share)}) for share in (step, -step))
            change = dict.fromkeys(names, 0.0)
            for (place, *_), wall, mach in zip(self.places, item.hot_wall_temperature_k, item.coolant_mach, strict=True):
                change[f"wall {place}"], change[f"coolant mach {place}"] = wall / self.allowed, mach / limits.coolant_mach
            above, below = self.shapes(wide), self.shapes(narrow)
            change.update((name, (above[name] - below[name]) / (2.0 * step * item.value)) for name in above)
            if limits.coolant_outlet_temperature_k is not None:
                change["coolant outlet temperature"] = item.coolant_outlet_temperature_k / limits.coolant_outlet_temperature_k
            if limits.coolant_outlet_pressure_pa is not None:
                change["coolant outlet pressure"] = item.coolant_pressure_drop_pa / limits.coolant_outlet_pressure_pa
            found[item.input] = Evaluation(1e-5 * item.coolant_pressure_drop_pa, change)
        return found

    def shapes(self, profile: ChannelProfile) -> dict[str, float]:
        """The limits of the cross-sections."""
        answer, widths, heights = {}, profile.width_m, profile.height_m
        deeper = self.around * profile.hot_wall_thickness_m[0]
        for name, pitch, k, share in self.places:
            width = widths[k] + share * (widths[k + 1] - widths[k])
            height = heights[k] + share * (heights[k + 1] - heights[k])
            answer[f"land {name}"] = 1.0 - (pitch + deeper - width) / self.limits.smallest_land_m
            answer[f"aspect {name}"] = height / (width * self.limits.largest_aspect_ratio) - 1.0
        return answer

    def judge(self, profile: ChannelProfile, found: RegenChamberResult) -> dict[str, float]:
        """Every limit as ``value / allowed - 1``, one for every station."""
        limits = self.limits
        answer = {f"wall {item.x_m:.6g}": item.hot_wall_temperature_k / self.allowed - 1.0 for item in found.stations}
        answer.update((f"coolant mach {item.x_m:.6g}", item.coolant_mach / limits.coolant_mach - 1.0) for item in found.stations)
        answer.update(self.shapes(profile))
        if limits.coolant_outlet_temperature_k is not None:
            answer["coolant outlet temperature"] = found.coolant_outlet_temperature_k / limits.coolant_outlet_temperature_k - 1.0
        if limits.coolant_outlet_pressure_pa is not None:
            answer["coolant outlet pressure"] = 1.0 - found.coolant_outlet_pressure_pa / limits.coolant_outlet_pressure_pa
        return answer

    def __call__(self, values: Mapping[str, float], scenario: str) -> Evaluation:
        profile = self.profile(values)
        if any(value >= 1.0 for name, value in self.shapes(profile).items() if name.startswith("land ")):
            raise DomainError("The channels do not fit the circumference.", field="width_m")
        found = self.solve(profile, self.factors[scenario])
        return Evaluation(1e-5 * found.coolant_pressure_drop_pa, self.judge(profile, found))


@dataclass(slots=True)
class _Settled:
    optimum: Optimum
    factors: dict[str, tuple[float, ...]]
    rounds: int
    change: float


def _settle(problem: _Channels, scenarios: Sequence[str], begin: Mapping[str, float], layer_gas: LayerGas | None,
            layer_options: Mapping[str, Any], options: Mapping[str, Any], tolerance: float, limit: int) -> _Settled:
    """Optimum whose boundary layers belong to its own walls."""
    values, found = begin, None
    change, count, steps, calls = 0.0, 0, 0, 0
    for count in range(1, limit + 1):
        if layer_gas is not None:
            given = {**problem.arguments, "channels": problem.profile(values)}
            try:
                layers = {name: solve_layer_cooling(layer_gas, given, heat_flux_factor=problem.band[name], first_factors=problem.factors[name],
                                                    tolerance_k=LAYER_TOLERANCE_K, **layer_options).film_factors for name in scenarios}
            except DomainError as error:
                raise DomainError(f"Coolant and boundary layer have no solution with the channels {'to start with' if found is None else 'of the search'}. "
                                  f"{error}", field="start", code="start_refused" if found is None else "no_feasible_design") from error
            change = max(abs(new / old - 1.0) for name in scenarios for new, old in zip(layers[name], problem.factors[name], strict=True))
            problem.factors.update(layers)
        if found is not None and change <= tolerance:
            break
        problem.known.clear()
        found = optimise(problem, [replace(item, start=min(max(values[item.name], item.lowest), item.highest)) for item in problem.variables],
                         scenarios=scenarios, derivatives=problem.changes, **options)
        values, steps, calls = found.values, steps + found.iterations, calls + found.evaluations
        if layer_gas is None:
            break
    assert found is not None
    return _Settled(replace(found, iterations=steps, evaluations=calls), dict(problem.factors), 0 if layer_gas is None else count, change)


def design_cooling_channels(arguments: Mapping[str, Any], ranges: ChannelRanges, limits: ChannelLimits, *, heat_flux_band: tuple[float, float],
                            layer_gas: LayerGas | None = None, layer_options: Mapping[str, Any] | None = None, starts: int = 1,
                            tolerance: float = 1e-4, iterations: int = 60, layer_tolerance: float = 5e-3, maximum_rounds: int = 8) -> CoolingDesign:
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
    problem, alone = (_Channels(arguments, ranges, limits, band) for _ in range(2))
    options: dict[str, Any] = {"starts": starts, "tolerance": tolerance, "difference": 1e-4, "iterations": iterations}
    layers = dict(layer_options or {})
    with fields_named({"start_refused": "channels"}):
        plain = _settle(alone, ("nominal",), {item.name: item.start for item in alone.variables}, layer_gas, layers, options, settle, limit)  # type: ignore[misc]
    scenarios = ["nominal", *(name for name in ("high", "low") if band[name] != 1.0)]
    scaled = {name: tuple(share * value for value in plain.factors["nominal"]) for name, share in band.items()}
    problem.factors = dict(scaled)
    safe, broken = plain, plain.optimum.largest_violation
    if len(scenarios) > 1 and broken <= 10.0 * options["tolerance"]:  # otherwise the calculated flux alone leaves no design
        with fields_named({"start_refused": "heat_flux_band"}, prefix="At an end of the band: "):
            safe = _settle(problem, scenarios, plain.optimum.values, layer_gas, layers, options, settle, limit)
    channels, nominal_channels = problem.profile(safe.optimum.values), problem.profile(plain.optimum.values)
    factors = scaled if safe is plain else {name: safe.factors[name if name in scenarios else "nominal"] for name in band}
    try:
        cooling = {name: problem.solve(channels, factors[name]) for name in band}
    except DomainError as error:
        raise DomainError(f"No design was found. The best one breaks a limit by {broken:.2%} at the calculated heat flux and has no solution at an end of the "
                          f"band. {error}", code="no_feasible_design", field="heat_flux_band") from error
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
