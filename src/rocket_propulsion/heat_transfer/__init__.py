"""Heat transfer: conduction, convection and radiation for propulsion hardware.

Each submodule documents its own equations, validity range and primary
sources: :mod:`.conduction` (steady and transient walls, fins),
:mod:`.convection` (internal, external, natural, boiling, film cooling and
rocket coolant correlations), :mod:`.radiation` (black-body, view factors,
gray enclosures, gas radiation), :mod:`.regen_chamber` (coupled
gas-wall-coolant regenerative cooling), :mod:`.cooling_sensitivity` (its derivatives) and :mod:`.transpiration`
(porous-wall cooling).
"""

from . import (
    annular_wall,
    conduction,
    convection,
    cooling_sensitivity,
    kit_heater,
    kit_water_replay,
    kit_water_rig,
    kit_water_transient,
    radiation,
    regen_chamber,
    transpiration,
    tube_axial_momentum,
    tube_developed_energy,
    tube_secondary_flow,
    tube_thermal_entry,
    wall_layer,
    wall_tube,
)

__all__ = [
    "annular_wall", "conduction", "convection", "cooling_sensitivity", "kit_heater", "kit_water_replay", "kit_water_rig", "kit_water_transient",
    "radiation", "regen_chamber",
    "transpiration", "tube_axial_momentum", "tube_developed_energy", "tube_secondary_flow", "tube_thermal_entry",
    "wall_layer", "wall_tube",
]
