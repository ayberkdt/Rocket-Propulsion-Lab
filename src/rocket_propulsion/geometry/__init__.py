"""Parametric propulsion-component geometry models.

The package provides axisymmetric converging-diverging nozzle contours
(conical, cubic-Hermite preliminary bell [1]_ and Rao-style thrust-optimized
parabola [2]_), a planar minimum-length method-of-characteristics nozzle [3]_, local
characteristic unit processes (interior, axis, wall and axis departure) and a
marched supersonic characteristic field, Hall's transonic throat expansion,
the axisymmetric flow through a contour and its thrust efficiency,
contour comparison metrics, text exports (CSV, SVG, DXF, ASCII STL) and exact
solids of revolution in STEP files. Each
public callable documents its own assumptions, validity limits and sources.

References
----------
.. [1] SUTTON-BIBLARZ-2017. G. P. Sutton and O. Biblarz, "Rocket Propulsion
       Elements", 9th ed., Wiley, 2017.
.. [2] RAO-1958. G. V. R. Rao, "Exhaust Nozzle Contour for Optimum Thrust",
       Jet Propulsion 28(6), 377-382, 1958. doi:10.2514/8.7324
.. [3] NASA-MOC-CARTESIAN-1993. Aldo and Argrow, Cartesian characteristic and
       compatibility equations (1a,b). https://ntrs.nasa.gov/citations/19940019183
"""

from .comparison import ContourComparison, compare_nozzle_contours
from .contour_flow import (
    ContourFlow,
    ExitFlowPoint,
    ExitFlowSample,
    OptimumBell,
    WallPressureSample,
    contour_wall_pressure,
    optimize_bell_angles,
    solve_contour_flow,
)
from .export import ContourExportBundle, ContourExportInputs, export_nozzle_contour
from .hall_throat import (
    HallSonicInputs,
    HallSonicResult,
    HallThroatInputs,
    HallThroatModel,
    HallThroatResult,
    evaluate_hall_throat,
    locate_hall_sonic_point,
)
from .moc import (
    CharacteristicPoint,
    MocDesign,
    MocResiduals,
    generate_moc_nozzle,
)
from .moc_axis_departure import (
    MocAxisDepartureInputs,
    MocAxisDepartureResult,
    solve_moc_axis_departure,
)
from .moc_boundary import (
    MocAxisInputs,
    MocBoundaryResult,
    MocWallInputs,
    MocWallSegment,
    solve_moc_axis_point,
    solve_moc_wall_point,
)
from .moc_field import MocFieldInputs, MocFieldResult, solve_moc_field
from .moc_unit_process import MocFlowPoint, MocUnitInputs, MocUnitResult, solve_moc_interior_point
from .nozzle_contour import NozzleContour, NozzleStation, generate_nozzle_contour
from .rao import generate_rao_contour
from .step_export import StepSolid, export_nozzle_step, solid_of_revolution

__all__ = [
    "CharacteristicPoint",
    "ContourComparison",
    "ContourExportBundle",
    "ContourExportInputs",
    "ContourFlow",
    "ExitFlowPoint",
    "ExitFlowSample",
    "HallSonicInputs",
    "HallSonicResult",
    "HallThroatInputs",
    "HallThroatModel",
    "HallThroatResult",
    "MocAxisDepartureInputs",
    "MocAxisDepartureResult",
    "MocAxisInputs",
    "MocBoundaryResult",
    "MocDesign",
    "MocFieldInputs",
    "MocFieldResult",
    "MocFlowPoint",
    "MocResiduals",
    "MocUnitInputs",
    "MocUnitResult",
    "MocWallInputs",
    "MocWallSegment",
    "NozzleContour",
    "NozzleStation",
    "OptimumBell",
    "StepSolid",
    "WallPressureSample",
    "compare_nozzle_contours",
    "contour_wall_pressure",
    "evaluate_hall_throat",
    "export_nozzle_contour",
    "export_nozzle_step",
    "generate_moc_nozzle",
    "generate_nozzle_contour",
    "generate_rao_contour",
    "locate_hall_sonic_point",
    "optimize_bell_angles",
    "solid_of_revolution",
    "solve_contour_flow",
    "solve_moc_axis_departure",
    "solve_moc_axis_point",
    "solve_moc_field",
    "solve_moc_interior_point",
    "solve_moc_wall_point",
]

