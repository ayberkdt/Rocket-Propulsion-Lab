"""Heat transfer: conduction, convection and radiation for propulsion hardware.

Each submodule documents its own equations, validity range and primary
sources: :mod:`.conduction` (steady and transient walls, fins),
:mod:`.convection` (internal, external, natural, boiling, film cooling and
rocket coolant correlations), :mod:`.nozzle_layer` with :mod:`.layer_gas` (boundary layer
solved along a nozzle: heat flux and thrust loss), :mod:`.radiation` (black-body, view factors,
gray enclosures, gas radiation), :mod:`.regen_chamber` (coupled
gas-wall-coolant regenerative cooling), :mod:`.layer_cooling` (the same with the solved boundary layer),
:mod:`.cooling_sensitivity` (its derivatives), :mod:`.cooling_export` (its wall as a table for other programs) and
:mod:`.transpiration` (porous-wall cooling).
"""

from . import (
    annular_wall,
    conduction,
    convection,
    cooling_export,
    cooling_sensitivity,
    layer_cooling,
    layer_gas,
    nozzle_layer,
    radiation,
    regen_chamber,
    transpiration,
    wall_layer,
    wall_tube,
)

__all__ = [
    "annular_wall", "conduction", "convection", "cooling_export", "cooling_sensitivity", "layer_cooling", "layer_gas", "nozzle_layer", "radiation",
    "regen_chamber", "transpiration", "wall_layer", "wall_tube",
]
