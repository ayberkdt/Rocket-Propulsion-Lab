"""Compressible-flow relations for perfect and thermally perfect gases."""

from .duct_flow import (
    FannoResult,
    RayleighResult,
    calculate_fanno,
    calculate_rayleigh,
    mach_from_fanno_friction,
    mach_from_rayleigh_deficit,
)
from .isentropic import IsentropicResult, calculate_isentropic, mach_from_isentropic
from .normal_shock import NormalShockResult, calculate_normal_shock
from .nozzle import NozzleResult, calculate_ideal_nozzle
from .oblique_shock import ObliqueShockResult, calculate_oblique_shock
from .off_design_nozzle import (
    NozzleAltitudePoint,
    NozzleAltitudeSweep,
    NozzleFlowStation,
    NozzleRegimeThresholds,
    OffDesignNozzleResult,
    SeparationAssessment,
    ShockLocation,
    calculate_off_design_nozzle,
    generate_nozzle_altitude_sweep,
    nozzle_regime_thresholds,
    standard_atmosphere_pressure_pa,
)
from .sweeps import IsentropicSweepPoint, generate_isentropic_sweep
from .thermally_perfect_nozzle import (
    NozzleAreaStation,
    ThermalNozzleResiduals,
    ThermalNozzleResult,
    ThermalNozzleShock,
    ThermalNozzleStation,
    ThermalNozzleThresholds,
    solve_thermally_perfect_nozzle,
)

__all__ = [
    "FannoResult",
    "IsentropicResult",
    "IsentropicSweepPoint",
    "NormalShockResult",
    "NozzleAltitudePoint",
    "NozzleAltitudeSweep",
    "NozzleAreaStation",
    "NozzleFlowStation",
    "NozzleRegimeThresholds",
    "NozzleResult",
    "ObliqueShockResult",
    "OffDesignNozzleResult",
    "RayleighResult",
    "SeparationAssessment",
    "ShockLocation",
    "ThermalNozzleResiduals",
    "ThermalNozzleResult",
    "ThermalNozzleShock",
    "ThermalNozzleStation",
    "ThermalNozzleThresholds",
    "calculate_fanno",
    "calculate_ideal_nozzle",
    "calculate_isentropic",
    "calculate_normal_shock",
    "calculate_oblique_shock",
    "calculate_off_design_nozzle",
    "calculate_rayleigh",
    "generate_isentropic_sweep",
    "generate_nozzle_altitude_sweep",
    "mach_from_fanno_friction",
    "mach_from_isentropic",
    "mach_from_rayleigh_deficit",
    "nozzle_regime_thresholds",
    "solve_thermally_perfect_nozzle",
    "standard_atmosphere_pressure_pa",
]

