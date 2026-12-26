"""Reproducible study workspaces, case comparison, sampling, optimisation and report exports.

:mod:`.workspace` defines the versioned workspace document, :mod:`.comparison`
compares scalar case results, :mod:`.sampling` provides parameter sweeps and
Monte Carlo / Latin hypercube uncertainty studies, :mod:`.optimisation` looks for
designs that obey their limits in several scenarios, :mod:`.cooling_design` does so for
cooling channels, and :mod:`.report` builds portable JSON, CSV, SVG and HTML exports. The :mod:`.sass` subpackage holds the
source-cited preliminary spacecraft propulsion study tools.
"""

from .comparison import CaseComparison, ResultDifference, compare_cases
from .cooling_design import ChannelLimits, ChannelRanges, CoolingDesign, design_cooling_channels
from .optimisation import DesignVariable, Evaluation, LimitResult, Optimum, optimise
from .report import ReportBundle, build_report_bundle
from .sampling import (
    ParameterRange,
    SensitivityRecord,
    SweepPoint,
    UncertaintyResult,
    latin_hypercube_samples,
    monte_carlo_samples,
    parameter_sweep,
    propagate_uncertainty,
)
from .workspace import (
    CURRENT_SCHEMA_VERSION,
    StudyCase,
    Workspace,
    create_workspace,
    duplicate_case,
    migrate_workspace_document,
    workspace_from_json,
    workspace_to_json,
)

__all__ = [
    "CURRENT_SCHEMA_VERSION",
    "CaseComparison",
    "ChannelLimits",
    "ChannelRanges",
    "CoolingDesign",
    "DesignVariable",
    "Evaluation",
    "LimitResult",
    "Optimum",
    "ParameterRange",
    "ReportBundle",
    "ResultDifference",
    "SensitivityRecord",
    "StudyCase",
    "SweepPoint",
    "UncertaintyResult",
    "Workspace",
    "build_report_bundle",
    "compare_cases",
    "create_workspace",
    "design_cooling_channels",
    "duplicate_case",
    "latin_hypercube_samples",
    "migrate_workspace_document",
    "monte_carlo_samples",
    "optimise",
    "parameter_sweep",
    "propagate_uncertainty",
    "workspace_from_json",
    "workspace_to_json",
]
