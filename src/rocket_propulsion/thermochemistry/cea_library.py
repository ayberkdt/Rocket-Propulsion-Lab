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
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from math import isfinite
from pathlib import Path
from typing import Any

from rocket_propulsion.core.constants import STANDARD_GRAVITY_M_S2
from rocket_propulsion.core.errors import ConvergenceError, DomainError, FeatureUnavailableError
from rocket_propulsion.core.metadata import WarningMessage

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
        names = [record.key for record in self.records]
        self.temperatures = numpy.array([
            record.temperature_k if isinstance(record, CondensedReactant) else 298.15
            for record in self.records
        ])
        self.reactants = self.cea.Mixture(names)
        products = self.cea.Mixture(names, products_from_reactants=True)
        self.solver = self.cea.RocketSolver(products, reactants=self.reactants)

    def solve(self, oxidizer_fuel_ratio: float, chamber_pressure_pa: float, area_ratios: Sequence[float],
              chemistry: str) -> RocketPerformance:
        """Check one case, run it and translate the answer."""
        if not isfinite(oxidizer_fuel_ratio) or oxidizer_fuel_ratio <= 0.0:
            raise DomainError("O/F ratio must be positive.", field="oxidizer_fuel_ratio")
        if not isfinite(chamber_pressure_pa) or chamber_pressure_pa <= 0.0:
            raise DomainError("Chamber pressure must be positive.", field="chamber_pressure_pa")
        ratios = [float(value) for value in area_ratios]
        if not ratios or any(not isfinite(value) or value <= 1.0 for value in ratios):
            raise DomainError("Rocket area ratios must all exceed one.", field="area_ratios")
        if chemistry not in ("equilibrium", "frozen"):
            raise DomainError("Rocket chemistry must be equilibrium or frozen.", field="chemistry")
        cea, info = self.cea, self.info
        solution = cea.RocketSolution(self.solver)
        weights = self.reactants.of_ratio_to_weights(self.array([0.0, 1.0]), self.array([1.0, 0.0]),
                                                     oxidizer_fuel_ratio)
        enthalpy = self.reactants.calc_property(cea.ENTHALPY, weights, self.temperatures) / cea.R
        options: dict[str, Any] = {"supar": ratios, "hc": enthalpy, "iac": True}
        if chemistry == "frozen":
            options["n_frz"] = 1
        self.solver.solve(solution, weights, chamber_pressure_pa / 1.0e5, **options)
        if not solution.converged:
            raise ConvergenceError("NASA CEA did not converge.", code="cea_not_converged")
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
