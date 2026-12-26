"""Optional NASA CEA rocket solver through NASA's ``cea`` Python package.

NASA Glenn publishes CEA as an Apache-2.0 package with a Python API [1]_. When
it is installed (``pip install "rocket-propulsion-lab[cea]"``) this module runs
CEA's infinite-area-combustor rocket problem [2]_ and returns the same
:class:`~rocket_propulsion.thermochemistry.rocket_performance.RocketPerformance`
as the local solver, so the two can be compared station by station. Nothing
here is imported by the core package unless asked for; without the package
:func:`cea_library_info` reports it as unavailable.

References
----------
.. [1] NASA-CEA-PY. NASA Glenn Research Center, "CEA: Chemical Equilibrium with
       Applications", Python package. https://pypi.org/project/cea/
.. [2] NASA RP-1311, "Computer Program for Calculation of Complex Chemical
       Equilibrium Compositions and Applications, Part I: Analysis".
       https://ntrs.nasa.gov/citations/19950013764
"""

from __future__ import annotations

import hashlib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from math import isfinite
from pathlib import Path
from typing import Any, NamedTuple

from rocket_propulsion.core.constants import STANDARD_GRAVITY_M_S2
from rocket_propulsion.core.errors import ConvergenceError, DomainError, FeatureUnavailableError
from rocket_propulsion.core.metadata import WarningMessage

from .rocket_equilibrium import (
    OxidizerFuelSweep,
    OxidizerFuelSweepPoint,
    get_propellant_pair,
    sweep_ratios,
)
from .rocket_performance import RocketExit, RocketPerformance, RocketStation
from .species import CondensedReactant, get_reactant, require_first_data_set


@dataclass(frozen=True, slots=True)
class CeaLibraryInfo:
    """Availability and provenance of the installed NASA CEA package [1]_.

    Attributes
    ----------
    available : bool
        Whether ``import cea`` succeeds.
    version : str or None
        Package version.
    thermo_sha256 : str or None
        SHA-256 of the packaged ``thermo.lib`` database.
    detail : str
        Installation hint or import error.

    References
    ----------
    .. [1] NASA-CEA-PY. NASA Glenn Research Center, "CEA: Chemical Equilibrium
           with Applications", Python package. https://pypi.org/project/cea/
    """

    available: bool
    version: str | None
    thermo_sha256: str | None
    detail: str


def _import_cea() -> Any:
    import cea

    return cea


@lru_cache(maxsize=1)
def cea_library_info() -> CeaLibraryInfo:
    """Report whether NASA's ``cea`` package is importable, with provenance [1]_.

    Returns
    -------
    CeaLibraryInfo
        Version and database hash when available; the import error otherwise.

    References
    ----------
    .. [1] NASA-CEA-PY. NASA Glenn Research Center, "CEA: Chemical Equilibrium
           with Applications", Python package. https://pypi.org/project/cea/
    """

    try:
        cea = _import_cea()
    except Exception as error:  # noqa: BLE001 - any import failure means unavailable
        return CeaLibraryInfo(False, None, None,
                              f"Install with: pip install \"rocket-propulsion-lab[cea]\" ({error})")
    database = Path(cea.__file__).parent / "data" / "thermo.lib"
    digest = hashlib.sha256(database.read_bytes()).hexdigest() if database.is_file() else None
    return CeaLibraryInfo(True, str(cea.__version__), digest, str(Path(cea.__file__).parent))


class ChamberChange(NamedTuple):
    """Change of the chamber gas per unit of one input: temperature in K, molecular mass in kg/mol."""

    temperature_k: float
    molecular_mass_kg_mol: float


@dataclass(frozen=True, slots=True)
class CeaChamberDerivatives:
    """Chamber gas of NASA CEA with its derivatives [1]_.

    Attributes
    ----------
    temperature_k : float
        Equilibrium temperature at the enthalpy of the propellants and the chamber pressure.
    molecular_mass_kg_mol : float
        Mass of the mixture per mole of its gas, the ``M`` of ``p = rho R T/M``. Soot adds mass and no moles.
    derivatives : mapping of str to ChamberChange
        By input: ``oxidizer_fuel_ratio`` moves elements and enthalpy at once, ``chamber_pressure_pa`` and
        ``reactant_enthalpy_j_kg`` keep the ratio. The last stands for warmer propellants or a loss of heat.

    References
    ----------
    .. [1] NASA-CEA-PY. NASA Glenn Research Center, "CEA: Chemical Equilibrium
           with Applications", Python package. https://pypi.org/project/cea/
    """

    temperature_k: float
    molecular_mass_kg_mol: float
    derivatives: Mapping[str, ChamberChange]


def _station(name: str, area_ratio: float | None, solution: Any, index: int) -> RocketStation:
    fractions = {
        str(key): float(values[index])
        for key, values in solution.mole_fractions.items()
        if float(values[index]) >= 1.0e-5
    }
    return RocketStation(
        name=name,
        area_ratio=area_ratio,
        pressure_pa=float(solution.P[index]) * 1.0e5,
        temperature_k=float(solution.T[index]),
        density_kg_m3=float(solution.density[index]),
        molecular_mass_kg_mol=float(solution.MW[index]) / 1000.0,
        enthalpy_j_kg=float(solution.enthalpy[index]) * 1000.0,
        entropy_j_kg_k=float(solution.entropy[index]) * 1000.0,
        velocity_m_s=float(solution.Mach[index]) * float(solution.sonic_velocity[index]),
        mole_fractions=tuple(sorted(fractions.items(), key=lambda item: -item[1])),
    )


class _CeaPropellants:
    """One pair of reactants with the solver objects that all of its cases share."""

    def __init__(self, fuel: str, oxidizer: str) -> None:
        require_first_data_set("NASA CEA")
        self.info = cea_library_info()
        if not self.info.available:
            raise FeatureUnavailableError("NASA CEA Python package is not installed.",
                                          details={"install": self.info.detail})
        self.cea = _import_cea()
        import numpy

        self.array = numpy.array
        self.records = [get_reactant(fuel), get_reactant(oxidizer)]
        names = [self._reactant(record) for record in self.records]
        self.temperatures = numpy.array([
            record.temperature_k if isinstance(record, CondensedReactant) else 298.15
            for record in self.records
        ])
        self.reactants = self.cea.Mixture(names)
        self.products = self.cea.Mixture(names, products_from_reactants=True)
        self.solver = self.cea.RocketSolver(self.products, reactants=self.reactants)

    def _reactant(self, record: Any) -> Any:
        """Name of a reactant that CEA holds, or the definition of one that it does not hold."""
        if not isinstance(record, CondensedReactant) or "github.com/nasa/cea" in record.source_url:
            return record.key
        return self.cea.Reactant(record.key, formula=dict(record.formula), enthalpy=record.enthalpy_j_mol, enthalpy_units="J/mol",
                                 molecular_weight=1000.0 * record.molecular_mass_kg_mol, temperature=record.temperature_k)

    @staticmethod
    def check(oxidizer_fuel_ratio: float, chamber_pressure_pa: float) -> None:
        """Refuse a case without a chamber."""
        if not isfinite(oxidizer_fuel_ratio) or oxidizer_fuel_ratio <= 0.0:
            raise DomainError("O/F ratio must be positive.", field="oxidizer_fuel_ratio")
        if not isfinite(chamber_pressure_pa) or chamber_pressure_pa <= 0.0:
            raise DomainError("Chamber pressure must be positive.", field="chamber_pressure_pa")

    def chamber_derivatives(self, oxidizer_fuel_ratio: float, chamber_pressure_pa: float) -> CeaChamberDerivatives:
        """Solve the chamber at given enthalpy and pressure and differentiate it."""
        self.check(oxidizer_fuel_ratio, chamber_pressure_pa)
        cea, whole = self.cea, 1.0 + oxidizer_fuel_ratio
        # Mass fractions of fuel and oxidizer; the conversion of the package itself rounds the ratio to single precision.
        weights = self.array([1.0 / whole, oxidizer_fuel_ratio / whole])
        fuel, oxidizer, mixture = (float(self.reactants.calc_property(cea.ENTHALPY, self.array(parts), self.temperatures)) / cea.R
                                   for parts in ([1.0, 0.0], [0.0, 1.0], weights))
        solver = cea.EqSolver(self.products, reactants=self.reactants, trace=1.0e-15, smooth_truncation=True)
        solution = cea.EqSolution(solver)
        solver.solve(solution, cea.HP, mixture, chamber_pressure_pa / 1.0e5, weights)
        found = cea.EqDerivatives(solver, solution)
        if solution.converged:
            found.compute_derivatives()
        if not solution.converged or found.last_error:
            raise ConvergenceError("NASA CEA did not converge.", code="cea_not_converged",
                                   details={"oxidizer_fuel_ratio": oxidizer_fuel_ratio, "chamber_pressure_pa": chamber_pressure_pa})

        def change(state: float, pressure: float, parts: Any) -> tuple[float, float, float]:
            """Change with the ratio, the pressure in Pa and the enthalpy in J/kg; the first moves elements and enthalpy."""
            moved = (float(parts[1]) - float(parts[0]) + state * (oxidizer - fuel)) / whole**2
            return moved, pressure / 1.0e5, state / cea.R

        moles = float(solution.n)
        warmer = change(float(found.dT_dstate1), float(found.dT_dstate2), found.dT_dw0)
        more = change(float(found.dn_dstate1), float(found.dn_dstate2), found.dn_dw0)
        return CeaChamberDerivatives(
            float(solution.T), 1.0e-3 / moles, {name: ChamberChange(temperature, -1.0e-3 * amount / moles**2) for name, temperature, amount in zip(
                ("oxidizer_fuel_ratio", "chamber_pressure_pa", "reactant_enthalpy_j_kg"), warmer, more, strict=True)})

    def solution(self, oxidizer_fuel_ratio: float, chamber_pressure_pa: float, ratios: Sequence[float], chemistry: str) -> Any:
        """Check one case and run it."""
        self.check(oxidizer_fuel_ratio, chamber_pressure_pa)
        if not ratios or any(not isfinite(value) or value <= 1.0 for value in ratios):
            raise DomainError("Rocket area ratios must all exceed one.", field="area_ratios")
        if chemistry not in ("equilibrium", "frozen"):
            raise DomainError("Rocket chemistry must be equilibrium or frozen.", field="chemistry")
        cea = self.cea
        solution = cea.RocketSolution(self.solver)
        weights = self.reactants.of_ratio_to_weights(self.array([0.0, 1.0]), self.array([1.0, 0.0]),
                                                     oxidizer_fuel_ratio)
        enthalpy = self.reactants.calc_property(cea.ENTHALPY, weights, self.temperatures) / cea.R
        options: dict[str, Any] = {"supar": list(ratios), "hc": enthalpy, "iac": True}
        if chemistry == "frozen":
            options["n_frz"] = 1
        self.solver.solve(solution, weights, chamber_pressure_pa / 1.0e5, **options)
        if not solution.converged:
            raise ConvergenceError("NASA CEA did not converge.", code="cea_not_converged",
                                   details={"oxidizer_fuel_ratio": oxidizer_fuel_ratio, "chamber_pressure_pa": chamber_pressure_pa})
        return solution

    def solve(self, oxidizer_fuel_ratio: float, chamber_pressure_pa: float, area_ratios: Sequence[float],
              chemistry: str) -> RocketPerformance:
        """Run one case and translate the answer."""
        ratios, info = [float(value) for value in area_ratios], self.info
        solution = self.solution(oxidizer_fuel_ratio, chamber_pressure_pa, ratios, chemistry)
        exits = []
        for offset, ratio in enumerate(ratios):
            index = 2 + offset
            station = _station("exit", ratio, solution, index)
            vacuum = float(solution.Isp_vacuum[index])
            exits.append(RocketExit(
                area_ratio=ratio,
                station=station,
                effective_exhaust_velocity_m_s=float(solution.Isp[index]),
                vacuum_effective_exhaust_velocity_m_s=vacuum,
                vacuum_specific_impulse_s=vacuum / STANDARD_GRAVITY_M_S2,
                vacuum_thrust_coefficient=float(solution.coefficient_of_thrust[index])
                * vacuum / float(solution.Isp[index]),
            ))
        fuel_record, oxidizer_record = self.records
        oxidizer_moles = oxidizer_fuel_ratio * fuel_record.molecular_mass_kg_mol / oxidizer_record.molecular_mass_kg_mol
        return RocketPerformance(
            provider="nasa-cea",
            provider_version=str(info.version),
            chemistry=chemistry,
            reactants=tuple(sorted(((fuel_record.key.upper(), 1.0), (oxidizer_record.key.upper(), oxidizer_moles)))),
            chamber_pressure_pa=chamber_pressure_pa,
            chamber=_station("chamber", None, solution, 0),
            throat=_station("throat", 1.0, solution, 1),
            exits=tuple(exits),
            characteristic_velocity_m_s=float(solution.c_star[-1]),
            warnings=(WarningMessage(
                code="nasa_cea_reference",
                message=f"NASA CEA {info.version}; thermo.lib sha256 {info.thermo_sha256}.",
            ),),
        )


def solve_cea_rocket(
    *,
    fuel: str,
    oxidizer: str,
    oxidizer_fuel_ratio: float,
    chamber_pressure_pa: float,
    area_ratios: Sequence[float] = (10.0, 25.0, 50.0),
    chemistry: str = "equilibrium",
) -> RocketPerformance:
    """Run NASA CEA's infinite-area-combustor rocket problem [1]_, [2]_.

    Parameters
    ----------
    fuel, oxidizer : str
        Bundled reactant keys, which are also CEA names (``"RP-1"``,
        ``"O2(L)"``). Condensed reactants enter at their assigned
        temperature; gas reactants at 298.15 K.
    oxidizer_fuel_ratio : float
        Oxidizer-to-fuel mass ratio.
    chamber_pressure_pa : float
        Chamber pressure in Pa.
    area_ratios : sequence of float, default (10, 25, 50)
        Supersonic exit-to-throat area ratios.
    chemistry : {"equilibrium", "frozen"}, default "equilibrium"
        Shifting equilibrium, or frozen at the chamber (``n_frz=1``).

    Returns
    -------
    RocketPerformance
        Result with ``provider="nasa-cea"`` and the CEA version.

    Raises
    ------
    FeatureUnavailableError
        If the ``cea`` package is not installed.
    DomainError
        If the ratio, pressure or an area ratio is out of range.
    ConvergenceError
        If CEA reports a non-converged solution.

    References
    ----------
    .. [1] NASA-CEA-PY. NASA Glenn Research Center, "CEA: Chemical Equilibrium
           with Applications", Python package. https://pypi.org/project/cea/
    .. [2] NASA RP-1311, "Computer Program for Calculation of Complex Chemical
           Equilibrium Compositions and Applications, Part I: Analysis".
           https://ntrs.nasa.gov/citations/19950013764
    """

    return _CeaPropellants(fuel, oxidizer).solve(oxidizer_fuel_ratio, chamber_pressure_pa, area_ratios, chemistry)


def cea_chamber_derivatives(*, fuel: str, oxidizer: str, oxidizer_fuel_ratio: float, chamber_pressure_pa: float) -> CeaChamberDerivatives:
    """Temperature and molecular mass of the chamber gas and their derivatives, from one solution of NASA CEA [1]_.

    CEA differentiates its equations at the solution, so the derivatives need no second solution and no step.

    Parameters
    ----------
    fuel, oxidizer : str
        As in :func:`solve_cea_rocket`.
    oxidizer_fuel_ratio : float
        Oxidizer-to-fuel mass ratio.
    chamber_pressure_pa : float
        Chamber pressure in Pa.

    Returns
    -------
    CeaChamberDerivatives

    Raises
    ------
    FeatureUnavailableError
        If the ``cea`` package is not installed.
    DomainError
        If the ratio or the pressure is out of range.
    ConvergenceError
        If CEA reports no solution.

    Notes
    -----
    A derivative ranks inputs and carries small uncertainties. Where a condensed product appears or vanishes, the
    temperature has a corner, and the derivative belongs to one side of it.

    References
    ----------
    .. [1] NASA-CEA-PY. NASA Glenn Research Center, "CEA: Chemical Equilibrium
           with Applications", Python package. https://pypi.org/project/cea/
    """

    return _CeaPropellants(fuel, oxidizer).chamber_derivatives(oxidizer_fuel_ratio, chamber_pressure_pa)


@dataclass(frozen=True, slots=True)
class CeaCase:
    """One case of a batch: its inputs with the answer or the reason why there is none.

    Attributes
    ----------
    oxidizer_fuel_ratio, chamber_pressure_pa : float
        Inputs of the case.
    performance : RocketPerformance or None
        Answer of CEA; None if the case failed.
    error : str or None
        Machine-readable code of the failure, such as ``"cea_not_converged"``.
    """

    oxidizer_fuel_ratio: float
    chamber_pressure_pa: float
    performance: RocketPerformance | None
    error: str | None


def solve_cea_rocket_batch(
    *,
    fuel: str,
    oxidizer: str,
    cases: Iterable[tuple[float, float]],
    area_ratios: Sequence[float] = (10.0, 25.0, 50.0),
    chemistry: str = "equilibrium",
) -> tuple[CeaCase, ...]:
    """Run many mixture ratios and pressures of one pair of propellants with one CEA solver [1]_.

    CEA needs about two milliseconds for a case, the solver of this library a hundred times as long. For a map or a
    random sample use this function, and compare single points with the local solver.

    Parameters
    ----------
    fuel, oxidizer : str
        As in :func:`solve_cea_rocket`.
    cases : iterable of (float, float)
        Oxidizer-to-fuel mass ratio and chamber pressure in Pa.
    area_ratios : sequence of float
        Area ratios of every case.
    chemistry : {"equilibrium", "frozen"}
        As in :func:`solve_cea_rocket`.

    Returns
    -------
    tuple of CeaCase
        One entry per case, in the given order. The answers are those of :func:`solve_cea_rocket`, bit for bit. A
        case that fails carries its error and does not stop the others.

    Raises
    ------
    FeatureUnavailableError
        If the ``cea`` package is not installed.

    References
    ----------
    .. [1] NASA-CEA-PY. NASA Glenn Research Center, "CEA: Chemical Equilibrium
           with Applications", Python package. https://pypi.org/project/cea/
    """

    pair = _CeaPropellants(fuel, oxidizer)
    found = []
    for ratio, pressure in cases:
        try:
            found.append(CeaCase(ratio, pressure, pair.solve(ratio, pressure, area_ratios, chemistry), None))
        except (DomainError, ConvergenceError) as error:
            found.append(CeaCase(ratio, pressure, None, error.code))
    return tuple(found)


def generate_cea_oxidizer_fuel_sweep(
    *,
    propellant_pair: str,
    chamber_pressure_pa: float,
    area_ratio: float,
    minimum_ratio: float | None = None,
    maximum_ratio: float | None = None,
    point_count: int = 9,
) -> OxidizerFuelSweep:
    """The curves of :func:`.generate_oxidizer_fuel_sweep` with NASA CEA as the solver [1]_.

    Each chemistry has its own throat, and the composition is held or shifts along the real expansion. The local sweep
    expands with the properties of the chamber: the chamber is the same, its frozen impulses are up to 1.4 % and its
    thrust coefficients up to 2.5 % higher.

    Parameters
    ----------
    propellant_pair, chamber_pressure_pa, area_ratio, minimum_ratio, maximum_ratio, point_count
        As in :func:`.generate_oxidizer_fuel_sweep`.

    Returns
    -------
    OxidizerFuelSweep
        Without the residual of the elements, which CEA does not report.

    Raises
    ------
    FeatureUnavailableError
        If the ``cea`` package is not installed.
    DomainError
        If a pressure, a ratio or the number of points is out of range.
    ConvergenceError
        If CEA does not converge at a point; the details name it.

    References
    ----------
    .. [1] NASA-CEA-PY. NASA Glenn Research Center, "CEA: Chemical Equilibrium
           with Applications", Python package. https://pypi.org/project/cea/
    """

    pair = get_propellant_pair(propellant_pair)
    solver, points = _CeaPropellants(pair.fuel_reactant, pair.oxidizer_reactant), []
    for ratio in sweep_ratios(pair, minimum_ratio, maximum_ratio, point_count):
        shifting, frozen = (solver.solution(ratio, chamber_pressure_pa, (float(area_ratio),), kind) for kind in ("equilibrium", "frozen"))
        thrust = [float(item.coefficient_of_thrust[2]) * float(item.Isp_vacuum[2]) / float(item.Isp[2]) for item in (shifting, frozen)]
        points.append(OxidizerFuelSweepPoint(
            oxidizer_fuel_ratio=ratio,
            adiabatic_flame_temperature_k=float(shifting.T[0]),
            molecular_mass_kg_mol=float(shifting.MW[0]) / 1000.0,
            gamma=float(shifting.cp_fr[0]) / float(shifting.cv_fr[0]),
            characteristic_velocity_m_s=float(frozen.c_star[-1]),
            frozen_thrust_coefficient=thrust[1],
            frozen_vacuum_specific_impulse_s=float(frozen.Isp_vacuum[2]) / STANDARD_GRAVITY_M_S2,
            equilibrium_thrust_coefficient=thrust[0],
            equilibrium_vacuum_specific_impulse_s=float(shifting.Isp_vacuum[2]) / STANDARD_GRAVITY_M_S2,
            maximum_element_relative_residual=None,
        ))
    return OxidizerFuelSweep(
        pair=pair, chamber_pressure_pa=chamber_pressure_pa, area_ratio=area_ratio, points=tuple(points),
        provider="nasa-cea", provider_version=str(solver.info.version),
        warnings=(WarningMessage(code="cea_sweep", message="NASA CEA gives each chemistry its own throat and expansion. The fast expansion of the "
                                                           "local solver gives impulses up to 1.4 % higher.", severity="info"),))
