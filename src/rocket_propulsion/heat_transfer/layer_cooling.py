"""Regenerative cooling with a boundary layer on the gas side.

:mod:`.regen_chamber` takes the heat of the gas from Bartz's formula. :mod:`.nozzle_layer` solves the layer instead. Layer and wall act
on each other: the wall temperature shapes the layer, and the heat flux of the layer heats the wall. The two are solved in turn. The march
of the coolant uses Bartz's coefficient with a factor at every station, ``f = q_layer / [h_Bartz (T_aw - T_w)]``, so that it carries the heat
flux of the layer for the present wall. After a few rounds the wall temperature stands still. At the end the formula has only served as
a carrier, and nothing of its level is left.

The heat flux is as good as the closure of the layer. In two chambers with oxygen and hydrogen the default closure gave 0.74 to 1.50 times
the measured heat, the largest values behind the throat; the other two went down to 0.47 (``docs/NOZZLE_BOUNDARY_LAYER.md``). A cooled wall must hold for such a band;
:mod:`rocket_propulsion.studies.cooling_design` looks for channels that do.

The layer begins at the first station of the contour with a thickness of zero, as at an injector, and nothing burns in it.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from rocket_propulsion.core.errors import ConvergenceError, DomainError, InputError
from rocket_propulsion.core.fixed_point import Mixing
from rocket_propulsion.core.metadata import WarningMessage
from rocket_propulsion.core.validation import integer, real
from rocket_propulsion.thermodynamics.heat_transfer import snapshot_thermal_contour

from .layer_gas import LayerGas
from .nozzle_layer import LayerEdge, NozzleLayer, nozzle_edge, solve_nozzle_layer
from .regen_chamber import RegenChamberResult, bartz_coefficient, solve_regen_chamber

__all__ = ["LayerCooling", "solve_layer_cooling"]


@dataclass(frozen=True, slots=True)
class LayerCooling:
    """Cooled wall and boundary layer that belong to each other.

    Attributes
    ----------
    cooling : RegenChamberResult
        Wall and coolant, with the heat flux of the layer.
    layer : NozzleLayer
        Boundary layer on this wall.
    edge : LayerEdge
        Flow outside it.
    film_factors : tuple of float
        Heat flux of the layer over that of Bartz's formula, for every station of the contour. They are an argument of
        :func:`.solve_regen_chamber`, for the error of the grid and the derivatives.
    rounds : int
        Solutions of the layer.
    last_change_k : float
        Largest change of a wall temperature in the last round.
    """

    cooling: RegenChamberResult
    layer: NozzleLayer
    edge: LayerEdge
    film_factors: tuple[float, ...]
    rounds: int
    last_change_k: float


def solve_layer_cooling(layer_gas: LayerGas, arguments: Mapping[str, Any], *, closure: str = "two_layer_wall", nodes: int = 80,
                        spacing: float = 0.06, inlet_momentum_thickness_m: float | None = None, heat_flux_factor: float = 1.0,
                        first_factors: Sequence[float] | None = None, tolerance_k: float = 0.2, maximum_rounds: int = 20) -> LayerCooling:
    """Cooling channels under a solved boundary layer.

    Parameters
    ----------
    layer_gas : LayerGas
        Gas of the layer and of the flow outside it, at the chamber state of ``arguments["gas"]``. Where the wall is colder than
        its table, the film coefficient of the coldest wall in the table is used, with a warning.
    arguments : mapping
        Arguments of :func:`.solve_regen_chamber`. Its gas still gives radiation and the coefficient that carries the
        factors. ``film_factors`` must not be among them.
    closure, nodes, spacing, inlet_momentum_thickness_m
        As in :func:`.solve_nozzle_layer` and :func:`.nozzle_edge`. A layer that begins with a thickness of zero takes much heat
        at the first stations. Behind a cylinder that is not part of the contour it has a thickness.
    heat_flux_factor : float, default 1
        True heat flux over that of the layer, for a study of its error.
    first_factors : sequence of float, optional
        ``film_factors`` of a similar case to begin with. They save rounds and do not change the result beyond the tolerance.
    tolerance_k : float, default 0.2
        Change of the wall temperature in a round that ends the iteration. Each round begins with a combination of the last ones
        (:class:`rocket_propulsion.core.fixed_point.Mixing`); from the third round on the changes fall by a factor of four to ten.
    maximum_rounds : int, default 20

    Returns
    -------
    LayerCooling

    Raises
    ------
    InputError
        If ``film_factors`` or an unknown gas is given.
    DomainError
        If the wall is as hot as the gas at a station, so that no factor exists.
    ConvergenceError
        If the wall temperature does not settle.
    """
    if not isinstance(layer_gas, LayerGas):
        raise InputError("layer_gas must be a LayerGas.", field="layer_gas")
    if "film_factors" in arguments:
        raise InputError("The boundary layer replaces the factors on the film coefficient.", field="film_factors")
    tolerance, limit = real(tolerance_k, "tolerance_k"), integer(maximum_rounds, "maximum_rounds")
    share = real(heat_flux_factor, "heat_flux_factor")
    if share <= 0.0:
        raise DomainError("The factor on the heat flux must be positive.", field="heat_flux_factor")
    if tolerance <= 0.0 or limit < 2:
        raise DomainError("The iteration needs a positive tolerance and two rounds or more.", field="tolerance_k")
    contour, gas = snapshot_thermal_contour(arguments["contour"]), arguments["gas"]
    stations = contour.stations
    edge = nozzle_edge(layer_gas, gas.chamber_pressure_pa, [item.x_m for item in stations], [item.radius_m for item in stations],
                       spacing=spacing)
    given = {**arguments, "contour": contour}
    coldest = max(table.temperature_k[0] for table in layer_gas.tables)
    cooling = solve_regen_chamber(**given, film_factors=share if first_factors is None else first_factors)
    factors, change = (1.0,) * len(stations), float("inf")
    walls, mixing = [item.hot_wall_mean_temperature_k for item in cooling.stations], Mixing()
    for count in range(1, limit + 1):
        shown = [max(wall, coldest) for wall in walls]
        layer = solve_nozzle_layer(layer_gas, edge, [(item.x_m, wall) for item, wall in zip(stations, shown, strict=True)],
                                   closure=closure, nodes=nodes, inlet_momentum_thickness_m=inlet_momentum_thickness_m)
        found = []
        for item, wall in zip(stations, shown, strict=True):
            coefficient, recovery = bartz_coefficient(gas, throat_radius_m=contour.throat_radius_m, area_ratio=item.area_ratio,
                                                      mach=item.mach, wall_temperature_k=wall)
            flux = layer.along(item.x_m, "heat_flux_w_m2")
            if recovery - wall < 1e-3 * recovery or flux <= 0.0:
                raise DomainError("The wall is as hot as the gas at a station; the heat flux of the layer cannot be handed over.",
                                  field="coolant", code="wall_as_hot_as_gas", details={"x_m": item.x_m})
            found.append(share * flux / (coefficient * (recovery - wall)))
        factors = tuple(found)
        cooling = solve_regen_chamber(**given, film_factors=factors)
        reached = [item.hot_wall_mean_temperature_k for item in cooling.stations]
        change = max(abs(new - old) for new, old in zip(reached, walls, strict=True))
        if change <= tolerance:
            break
        walls = mixing.next(walls, reached)
    else:
        raise ConvergenceError("Wall temperature and boundary layer do not settle.", code="layer_cooling_not_converged",
                               details={"change_k": change})
    notes = [item for item in cooling.warnings if item.code != "film_factors"]
    cold = sum(wall < coldest for wall in walls)
    if cold:
        notes.append(WarningMessage(
            "wall_colder_than_the_gas_table", f"At {cold} of {len(walls)} stations the wall is colder than {coldest:.0f} K, where the "
            "table of the gas ends. The film coefficient of a wall of this temperature is used there; water that condenses is not "
            "part of the model.",
            severity="warning", field="coolant"))
    beside = factors[min(4, len(factors) - 1)]
    if inlet_momentum_thickness_m is None and factors[0] > 1.5 * beside:
        notes.append(WarningMessage(
            "layer_begins_at_the_first_station", f"The layer begins at the first station with a thickness of zero. That raises the heat flux there to "
            f"{factors[0]:.2f} times that of Bartz's formula; four stations on it is {beside:.2f} times. Behind a cylinder that is not part of the "
            "contour give inlet_momentum_thickness_m.", severity="warning", field="inlet_momentum_thickness_m"))
    notes.append(WarningMessage(
        "boundary_layer_gas_side", f"The heat flux of the gas comes from a boundary layer ({closure}, {layer.chemistry} gas): "
        f"{min(factors):.2f} to {max(factors):.2f} times that of Bartz's formula. "
        + ("In two chambers with hydrogen this closure gave 0.74 to 1.50 times the measured heat."
           if closure == "two_layer_wall" else "In chambers with a cold wall this closure gave too little heat.")
        + (f" The heat flux of the layer is multiplied by {share:.3g}." if share != 1.0 else ""), severity="info", field="gas_side"))
    return LayerCooling(replace(cooling, warnings=(*notes, *(item for item in layer.warnings))), layer, edge, factors, count, change)
