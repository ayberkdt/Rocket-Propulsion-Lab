"""Steady design chain: injector orifices, chamber, tanks, propellant and feed.

The modules size one engine branch in steady state from stated inputs only:

* :mod:`.thrust_chamber` - propellant flows, throat and chamber for a thrust;
* :mod:`.injector_orifice` - total orifice area, holes and whole-hole drop;
* :mod:`.chamber_geometry` - cylindrical chamber with a conical convergent
  from ``L*``, contraction ratio and half-angle;
* :mod:`.tank_geometry` - tank volume with ullage, sphere or cylinder with
  spheroidal domes, diameter- or length-fixed;
* :mod:`.propellant_budget` - usable, reserve, residual and loaded mass;
* :mod:`.feed_network` - series feed-line drops closed against the injector
  pressure ledger without double counting.

No input has a hidden default, an out-of-domain value is refused rather than
clamped, and an unresolved term stays unresolved. The relations are adapted
from RocketForge (MIT licence, see ``LICENSE``); the documentation page is
``docs/DESIGN_CHAIN.md``.
"""

from ._checks import StatedTerm, TermStatus
from .chamber_geometry import (
    CHAMBER_GEOMETRY_METADATA,
    ChamberGeometry,
    conical_frustum_volume,
    size_cylindrical_conical_chamber,
)
from .feed_network import (
    COMPONENT_FIELDS,
    FEED_NETWORK_METADATA,
    LEDGER_KEYS,
    ComponentDrop,
    FeedComponent,
    FeedLine,
    FeedPressureClosure,
    close_feed_pressure,
    solve_feed_line,
)
from .injector_orifice import (
    INJECTOR_ORIFICE_METADATA,
    HoleSplit,
    OrificeSizing,
    size_injector_orifice,
    split_by_hole_count,
    split_by_hole_diameter,
)
from .propellant_budget import (
    PROPELLANT_BUDGET_METADATA,
    PropellantBudget,
    ResidualStatement,
    propellant_budget,
)
from .tank_geometry import (
    TANK_GEOMETRY_METADATA,
    TankGeometry,
    TankVolumes,
    dome_area,
    dome_volume,
    size_cylindrical_tank,
    size_spherical_tank,
    tank_volumes,
)
from .thrust_chamber import THRUST_CHAMBER_METADATA, ThrustChamber, size_thrust_chamber

__all__ = [
    "CHAMBER_GEOMETRY_METADATA",
    "COMPONENT_FIELDS",
    "FEED_NETWORK_METADATA",
    "INJECTOR_ORIFICE_METADATA",
    "LEDGER_KEYS",
    "PROPELLANT_BUDGET_METADATA",
    "TANK_GEOMETRY_METADATA",
    "THRUST_CHAMBER_METADATA",
    "ChamberGeometry",
    "ComponentDrop",
    "FeedComponent",
    "FeedLine",
    "FeedPressureClosure",
    "HoleSplit",
    "OrificeSizing",
    "PropellantBudget",
    "ResidualStatement",
    "StatedTerm",
    "TankGeometry",
    "TankVolumes",
    "TermStatus",
    "ThrustChamber",
    "close_feed_pressure",
    "conical_frustum_volume",
    "dome_area",
    "dome_volume",
    "propellant_budget",
    "size_cylindrical_conical_chamber",
    "size_cylindrical_tank",
    "size_injector_orifice",
    "size_spherical_tank",
    "size_thrust_chamber",
    "solve_feed_line",
    "split_by_hole_count",
    "split_by_hole_diameter",
    "tank_volumes",
]
