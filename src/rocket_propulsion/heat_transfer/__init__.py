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
    radiation,
    regen_chamber,
    transpiration,
    wall_layer,
    wall_tube,
)

__all__ = [
    "annular_wall", "conduction", "convection", "cooling_sensitivity", "radiation", "regen_chamber", "transpiration", "wall_layer",
    "wall_tube",
]
