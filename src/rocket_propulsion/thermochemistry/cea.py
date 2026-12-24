"""NASA CEA input, subprocess, parser, and deterministic cache adapter.

NASA CEA itself is not distributed with this project.  Users point this
adapter at their own installation; the ideal-gas and local experimental
providers remain fully usable when CEA is absent.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Iterable
from dataclasses import asdict, dataclass, replace
from math import fsum, isfinite
from pathlib import Path
from textwrap import fill
from typing import Literal, cast

from rocket_propulsion.core.constants import NASA_GLENN_2002_GAS_CONSTANT_J_MOL_K
from rocket_propulsion.core.errors import (
    ConvergenceError,
    DomainError,
    FeatureUnavailableError,
    InputError,
)
from rocket_propulsion.core.metadata import WarningMessage

from .cea_inputs import CeaEquilibriumProblem, CeaReactantAmount, CeaSpeciesDefinition
from .equilibrium import (
    EquilibriumConvergence,
    EquilibriumProblem,
    EquilibriumResiduals,
    EquilibriumResult,
    EquilibriumSpeciesAmount,
    EquilibriumThermalResponse,
    ReactantAmount,
)
from .species import Species, get_species, require_first_data_set, species_catalog

CEA_MANUAL_URL = "https://ntrs.nasa.gov/citations/19960044559"
_FORTRAN_NUMBER = re.compile(
    r"([+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+))(?:[EeDd]([+-]?[0-9]+)|([+-][0-9]+))?"
)
_CEA_CLOSURE_TOLERANCE = 1.0e-3
_CEA_STATE_COLUMNS = ("t", "p", "m", "gam", "cp", "h", "s", "u", "rho")
_CEA_CACHE_SCHEMA = "2"
_CEA_LIBRARY_NAMES = ("thermo.lib", "trans.lib")
_CEA_REPORT_WARNING = "CEA state was parsed from the rounded SI report."
_CeaInvocation = Literal["stdin-prefix", "input-argument"]
_CEA_REPORT_LABELS = {
    "t": r"T,\s*K",
    "p": r"P,\s*BAR",
    "m": r"M,\s*\(1/N\)",
    "gam": r"GAMMA(?:_S|S|\(S\))",
    "cp": r"CP,\s*KJ(?:/KG-K|/\(KG\)\(K\))",
    "h": r"H,\s*KJ/KG",
    "s": r"S,\s*KJ(?:/KG-K|/\(KG\)\(K\))",
    "u": r"U,\s*KJ/KG",
    "rho": r"(?:DENSITY,\s*KG/M\^3|RHO,\s*KG/CU M)",
}


@dataclass(frozen=True, slots=True)
class CeaReactant:
    """One fuel, oxidizer, or unclassified CEA reactant record."""

    name: str
    role: Literal["fuel", "oxid", "name"] = "name"
    amount: float = 1.0
    basis: Literal["moles", "wt%"] = "moles"
    temperature_k: float | None = None


@dataclass(frozen=True, slots=True)
class CeaRocketProblem:
    """Rocket-mode CEA request with explicit chemistry and exit stations."""

    fuel: CeaReactant
    oxidizer: CeaReactant
    oxidizer_fuel_ratio: float
    chamber_pressure_pa: float
    area_ratios: tuple[float, ...] = (10.0, 25.0, 50.0, 75.0)
    chemistry: Literal["equilibrium", "frozen", "both"] = "equilibrium"
    freezing_station: Literal[1, 2] = 2
    case_name: str = "rplab"


@dataclass(frozen=True, slots=True)
class CeaPlotTable:
    """Numeric rows from a CEA ``.plt`` file with caller-known columns."""

    columns: tuple[str, ...]
    rows: tuple[dict[str, float], ...]


@dataclass(frozen=True, slots=True)
class CeaRunArtifact:
    """Traceable raw and parsed result from one external CEA execution."""

    schema_version: str
    provider: str
    provider_version: str
    cache_key: str
    cached: bool
    input_text: str
    output_text: str
    plot_text: str
    plot: CeaPlotTable
    warnings: tuple[str, ...]
    source: str
    source_url: str


def parse_fortran_number(token: str) -> float:
    """Parse CEA's E/D notation and compact exponents such as ``9.18-05``."""

    match = _FORTRAN_NUMBER.fullmatch(token.strip())
    if match is None:
        raise ValueError(f"Invalid CEA numeric token: {token!r}")
    mantissa, explicit_exponent, compact_exponent = match.groups()
    value = float(f"{mantissa}e{explicit_exponent or compact_exponent or '0'}")
    if not isfinite(value):
        raise ValueError(f"Non-finite CEA value: {token!r}")
    return value


def _plot_schema(columns: Iterable[str]) -> tuple[str, ...]:
    schema = tuple(str(column).strip() for column in columns)
    if not schema or any(not column for column in schema) or len(set(schema)) != len(schema):
        raise InputError("CEA plot columns must be non-empty and unique.", field="columns")
    return schema


def parse_cea_plot(text: str, columns: Iterable[str]) -> CeaPlotTable:
    """Parse the numeric plot file emitted for an explicitly ordered schema."""

    schema = _plot_schema(columns)
    rows: list[dict[str, float]] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith(("#", "!")):
            continue
        tokens = stripped.replace(",", " ").split()
        if len(tokens) != len(schema):
            raise InputError(
                "CEA plot row does not match the requested schema.",
                code="cea_plot_shape",
                details={
                    "line": line_number,
                    "expected_columns": len(schema),
                    "actual_columns": len(tokens),
                },
            )
        try:
            row = {
                column: parse_fortran_number(token)
                for column, token in zip(schema, tokens, strict=True)
            }
        except ValueError as error:
            raise InputError(
                "CEA plot contains an invalid numeric value.",
                code="cea_plot_number",
                details={"line": line_number},
            ) from error
        rows.append(row)
    if not rows:
        raise InputError("CEA plot file contains no data rows.", code="cea_plot_empty")
    return CeaPlotTable(columns=schema, rows=tuple(rows))


def cea_output_warnings(text: str) -> tuple[str, ...]:
    """Extract CEA warnings while treating non-convergence as a hard error."""

    warnings = []
    for line in text.splitlines():
        upper = line.upper()
        if any(phrase in upper for phrase in ("NO CONVERGENCE", "ANSWERS NOT RELIABLE", "FATAL")):
            raise ConvergenceError(
                "NASA CEA reported a non-converged solution.",
                code="cea_non_convergence",
                details={"cea_message": line.strip()},
            )
        if "WARNING" in upper or "ERROR" in upper:
            warnings.append(line.strip())
    return tuple(warnings)


def _single_report_value(text: str, label: str) -> float:
    values = text.split()
    # Older reports right-align the compact exponent's digit field.
    if len(values) == 2 and re.fullmatch(r"[+-]?[0-9]+\.[0-9]+[+-]", values[0]):
        values = ["".join(values)]
    if len(values) != 1:
        raise ConvergenceError(
            "NASA CEA report must contain exactly one state.",
            code="cea_state_count",
            details={"property": label},
        )
    try:
        return parse_fortran_number(values[0])
    except ValueError as error:
        raise ConvergenceError(
            "NASA CEA report contains an invalid numeric value.",
            code="cea_report_number",
            details={"property": label},
        ) from error


def _parse_cea_equilibrium_report(text: str, columns: tuple[str, ...]) -> CeaPlotTable:
    """Extract a single SI gas state when the CLI emits only its report."""

    lines = [line.strip() for line in text.splitlines()]
    property_sections = [
        index for index, line in enumerate(lines) if line.upper() == "THERMODYNAMIC PROPERTIES"
    ]
    fraction_sections = [
        index for index, line in enumerate(lines) if line.upper() == "MOLE FRACTIONS"
    ]
    if not property_sections or not fraction_sections:
        raise ConvergenceError(
            "NASA CEA did not produce a plot file or a complete SI equilibrium report.",
            code="cea_missing_plot",
        )
    if (
        len(property_sections) != 1
        or len(fraction_sections) != 1
        or property_sections[0] >= fraction_sections[0]
    ):
        raise ConvergenceError(
            "NASA CEA report must contain exactly one state.",
            code="cea_state_count",
        )
    property_start, fraction_start = property_sections[0], fraction_sections[0]
    row = {}
    for field, label in _CEA_REPORT_LABELS.items():
        matches = [
            match[1]
            for line in lines[property_start + 1 : fraction_start]
            if (match := re.fullmatch(rf"{label}\s+(.+)", line, flags=re.IGNORECASE))
        ]
        if len(matches) != 1:
            raise ConvergenceError(
                "NASA CEA report is missing a unique SI state property.",
                code="cea_report_shape",
                details={"property": field},
            )
        row[field] = _single_report_value(matches[0], field)

    candidates = set(columns) - row.keys()
    fractions: dict[str, float] = {}
    for line in lines[fraction_start + 1 :]:
        if line.upper().startswith(("PRODUCTS ", "TRACE SPECIES", "NOTE.")):
            break
        entry = line.lstrip("*").split(maxsplit=1)
        if len(entry) == 2 and entry[0] in candidates:
            key, value = entry
            if key in fractions:
                raise ConvergenceError(
                    "NASA CEA report repeats a mole fraction.",
                    code="cea_report_shape",
                    details={"species": key},
                )
            fractions[key] = _single_report_value(value, key)
    row.update({key: fractions.get(key, 0.0) for key in candidates})
    return CeaPlotTable(columns=columns, rows=({key: row[key] for key in columns},))


def _reactant_line(reactant: CeaReactant, *, formula: tuple[tuple[str, float], ...] = ()) -> str:
    role = reactant.role.strip().lower()
    if role not in {"fuel", "oxid", "name"}:
        raise InputError("CEA reactant role must be fuel, oxid, or name.", field="role")
    basis = reactant.basis.strip().lower()
    if basis not in {"moles", "wt%"}:
        raise InputError("CEA amount basis must be moles or wt%.", field="basis")
    if not reactant.name.strip() or any(character.isspace() for character in reactant.name):
        raise InputError(
            "CEA reactant names must be non-empty and contain no spaces.", field="name"
        )
    if not isfinite(reactant.amount) or reactant.amount <= 0.0:
        raise DomainError("CEA reactant amount must be positive.", field="amount")
    line = f"  {role} = {reactant.name}"
    for element, coefficient in formula:
        line += f" {element} {coefficient:.12g}"
    line += f" {basis}={reactant.amount:.12g}"
    if reactant.temperature_k is not None:
        if not isfinite(reactant.temperature_k) or reactant.temperature_k <= 0.0:
            raise DomainError("CEA reactant temperature must be positive.")
        line += f" t,k={reactant.temperature_k:.12g}"
    return line


def _positive_problem_value(field: str, value: float | None) -> float:
    if value is None:
        raise InputError(f"CEA problem requires {field}.", field=field)
    if not isfinite(value) or value <= 0.0:
        raise DomainError(f"{field} must be finite and positive.", field=field)
    return value


def _case_species(problem: EquilibriumProblem) -> dict[str, Species | CeaSpeciesDefinition]:
    catalog: dict[str, Species | CeaSpeciesDefinition] = dict(species_catalog())
    if isinstance(problem, CeaEquilibriumProblem):
        catalog.update((species.key.upper(), species) for species in problem.species_definitions)
    return catalog


def _resolve_species(
    catalog: dict[str, Species | CeaSpeciesDefinition], key: str
) -> Species | CeaSpeciesDefinition:
    name = key.strip().upper()
    if name in catalog:
        return catalog[name]
    return get_species(key)


def _reactant_mass(
    problem: EquilibriumProblem, catalog: dict[str, Species | CeaSpeciesDefinition]
) -> float:
    mass = fsum(
        item.moles * _resolve_species(catalog, item.species).molecular_mass_kg_mol
        for item in problem.reactants
    )
    return _positive_problem_value("reactant_mass", mass)


def _element_inventory(
    problem: EquilibriumProblem, catalog: dict[str, Species | CeaSpeciesDefinition]
) -> dict[str, float]:
    inventory: dict[str, float] = {}
    for reactant in problem.reactants:
        for element, coefficient in _resolve_species(catalog, reactant.species).formula:
            inventory[element] = inventory.get(element, 0.0) + reactant.moles * coefficient
    return inventory


def _reactant_temperature(problem: EquilibriumProblem, item: ReactantAmount) -> float | None:
    if isinstance(item, CeaReactantAmount) and item.temperature_k is not None:
        return item.temperature_k
    if problem.problem_type.strip().upper() in {"HP", "UV"}:
        return _positive_problem_value("reactant_temperature_k", problem.reactant_temperature_k)
    return None


def _reactant_energy(
    problem: EquilibriumProblem,
    catalog: dict[str, Species | CeaSpeciesDefinition],
    *,
    internal: bool,
) -> float | None:
    energies = []
    for item in problem.reactants:
        species = _resolve_species(catalog, item.species)
        temperature = _reactant_temperature(problem, item)
        assert temperature is not None
        enthalpy = item.enthalpy_molar_j_mol if isinstance(item, CeaReactantAmount) else None
        if enthalpy is None:
            if not isinstance(species, Species) or not (
                species.minimum_temperature_k <= temperature <= species.maximum_temperature_k
            ):
                return None
            enthalpy = species.properties(temperature).enthalpy_molar_j_mol
        energy = enthalpy - NASA_GLENN_2002_GAS_CONSTANT_J_MOL_K * temperature if internal else enthalpy
        energies.append(item.moles * energy)
    return fsum(energies)


def _equilibrium_reactant_line(
    problem: EquilibriumProblem, item: ReactantAmount, species: Species | CeaSpeciesDefinition
) -> str:
    temperature = _reactant_temperature(problem, item)
    kind = problem.problem_type.strip().lower()
    formula: tuple[tuple[str, float], ...] = ()
    energy = None
    if isinstance(item, CeaReactantAmount):
        enthalpy = item.enthalpy_molar_j_mol
        if enthalpy is not None:
            if kind not in {"hp", "uv"}:
                raise InputError(
                    "Assigned reactant enthalpy applies to HP and UV cases.",
                    field="enthalpy_molar_j_mol",
                )
            assert temperature is not None
            energy = ("h", enthalpy)
            if kind == "uv":
                energy = ("u", enthalpy - NASA_GLENN_2002_GAS_CONSTANT_J_MOL_K * temperature)
        if item.inline_formula or enthalpy is not None:
            formula = species.formula
            if kind in {"hp", "uv"} and enthalpy is None:
                raise InputError(
                    "An inline HP or UV reactant requires assigned molar enthalpy.",
                    field="enthalpy_molar_j_mol",
                    details={"species": species.key},
                )
    reactant = CeaReactant(species.key, "name", item.moles, temperature_k=temperature)
    return _format_equilibrium_reactant(reactant, formula, energy)


def _format_equilibrium_reactant(
    reactant: CeaReactant,
    formula: tuple[tuple[str, float], ...],
    energy: tuple[str, float] | None,
) -> str:
    line = _reactant_line(reactant, formula=formula)
    if energy is not None:
        if not isfinite(energy[1]):
            raise DomainError("CEA reactant energy must be finite.", field="reactants")
        line += f" {energy[0]},j/mol={energy[1]:.12g}"
    return fill(
        line.strip(),
        width=78,
        initial_indent="  ",
        subsequent_indent="    ",
        break_long_words=False,
        break_on_hyphens=False,
    )


def _aggregate_equilibrium_reactants(
    problem: EquilibriumProblem, catalog: dict[str, Species | CeaSpeciesDefinition]
) -> str:
    # CEA 3 requires at least as many product species as reactant records.
    # A single equivalent batch retains the elemental inventory and total energy.
    moles = _positive_problem_value("moles", fsum(item.moles for item in problem.reactants))
    formula = tuple(
        (element, amount / moles)
        for element, amount in sorted(_element_inventory(problem, catalog).items())
    )
    kind = problem.problem_type.strip().lower()
    temperature = None
    energy = None
    if kind in {"hp", "uv"}:
        temperatures = [_reactant_temperature(problem, item) for item in problem.reactants]
        temperature = (
            fsum(
                item.moles * cast(float, t)
                for item, t in zip(problem.reactants, temperatures, strict=True)
            )
            / moles
        )
        internal = kind == "uv"
        target = problem.target_internal_energy_j if internal else problem.target_enthalpy_j
        if target is None:
            target = _reactant_energy(problem, catalog, internal=internal)
        if target is None:
            keys = {_resolve_species(catalog, item.species).key for item in problem.reactants}
            if (
                len(keys) == 1
                and len(set(temperatures)) == 1
                and all(
                    not isinstance(item, CeaReactantAmount) or item.enthalpy_molar_j_mol is None
                    for item in problem.reactants
                )
            ):
                first = replace(problem.reactants[0], moles=moles)
                return _equilibrium_reactant_line(
                    problem, first, _resolve_species(catalog, first.species)
                )
            raise InputError(
                "CEA needs assigned energies to combine distinct inlet streams for this product pool.",
                code="cea_missing_stream_energy",
                field="reactants",
            )
        energy = ("u" if internal else "h", target / moles)
    name = "RPLABBatch"
    suffix = 0
    while name.upper() in catalog:
        suffix += 1
        name = f"RPLABBatch{suffix}"
    return _format_equilibrium_reactant(
        CeaReactant(name, "name", moles, temperature_k=temperature), formula, energy
    )


def render_cea_equilibrium_input(
    problem: EquilibriumProblem,
    *,
    plot_columns: tuple[str, ...] = ("t", "p", "mw", "gam", "cp", "h", "s"),
) -> str:
    """Render a generic TP, TV, HP, or UV input deck from the common model."""

    kind = problem.problem_type.strip().lower()
    if kind not in {"tp", "tv", "hp", "uv"}:
        raise InputError("CEA supports TP, TV, HP, and UV through this adapter.")
    if not problem.reactants:
        raise InputError("CEA requires at least one reactant.", field="reactants")
    catalog = _case_species(problem)
    reactant_lines = [
        _equilibrium_reactant_line(problem, item, _resolve_species(catalog, item.species))
        for item in problem.reactants
    ]
    candidates = (
        tuple(
            dict.fromkeys(_resolve_species(catalog, key).key for key in problem.candidate_species)
        )
        if problem.candidate_species is not None
        else ()
    )
    if candidates and len(reactant_lines) > len(candidates):
        reactant_lines = [_aggregate_equilibrium_reactants(problem, catalog)]
    problem_parts = [f"problem {kind}"]
    if kind in {"tp", "hp"}:
        pressure = _positive_problem_value("pressure_pa", problem.pressure_pa)
        problem_parts.append(f"p,bar={pressure / 100_000.0:.12g}")
    if kind in {"tp", "tv"}:
        temperature = _positive_problem_value("temperature_k", problem.temperature_k)
        problem_parts.append(f"t,k={temperature:.12g}")
    if kind in {"tv", "uv"}:
        volume = _positive_problem_value("volume_m3", problem.volume_m3)
        density = _positive_problem_value("density", _reactant_mass(problem, catalog) / volume)
        problem_parts.append(f"rho,kg/m**3={density:.12g}")
    for mode, field, keyword in (
        ("hp", "target_enthalpy_j", "h/r"),
        ("uv", "target_internal_energy_j", "u/r"),
    ):
        if kind != mode:
            continue
        target = getattr(problem, field)
        if target is None and kind == "uv":
            # Some CEA CLIs require an assigned u/R for UV.
            target = _reactant_energy(problem, catalog, internal=True)
        if target is not None:
            if not isfinite(target):
                raise DomainError(f"{field} must be finite.", field=field)
            target_over_r = (target / _reactant_mass(problem, catalog)) / (
                NASA_GLENN_2002_GAS_CONSTANT_J_MOL_K * 1000.0
            )
            if not isfinite(target_over_r):
                raise DomainError(f"{field} cannot be represented in CEA units.", field=field)
            problem_parts.append(f"{keyword}={target_over_r:.12g}")
    lines = [" ".join(problem_parts), "reactants"]
    lines.extend(reactant_lines)
    if problem.candidate_species is not None:
        lines.append(f"only {' '.join(candidates)}")
    lines.append(f"output siunits trace=1.e-12 plot {' '.join(_plot_schema(plot_columns))}")
    lines.append("end")
    return "\n".join(lines) + "\n"


def render_cea_rocket_input(
    problem: CeaRocketProblem,
    *,
    plot_columns: tuple[str, ...] = (
        "aeat",
        "t",
        "p",
        "mw",
        "gam",
        "cstar",
        "cf",
        "ivac",
        "isp",
        "mach",
    ),
) -> str:
    """Render a NASA RP-1311 rocket input deck."""

    if problem.fuel.role != "fuel" or problem.oxidizer.role != "oxid":
        raise InputError("Rocket reactants must use fuel and oxid roles.")
    if not isfinite(problem.oxidizer_fuel_ratio) or problem.oxidizer_fuel_ratio <= 0.0:
        raise DomainError("Rocket O/F ratio must be positive.", field="oxidizer_fuel_ratio")
    if not isfinite(problem.chamber_pressure_pa) or problem.chamber_pressure_pa <= 0.0:
        raise DomainError("Chamber pressure must be positive.", field="chamber_pressure_pa")
    if not problem.area_ratios or any(
        not isfinite(value) or value <= 1.0 for value in problem.area_ratios
    ):
        raise DomainError("Rocket area ratios must all exceed one.", field="area_ratios")
    chemistry = problem.chemistry.strip().lower()
    if chemistry not in {"equilibrium", "frozen", "both"}:
        raise InputError("Rocket chemistry must be equilibrium, frozen, or both.")
    chemistry_text = chemistry
    if chemistry == "both":
        chemistry_text = f"equilibrium frozen nfz={problem.freezing_station}"
    areas = ",".join(f"{value:.12g}" for value in problem.area_ratios)
    lines = [
        "reactants",
        _reactant_line(problem.fuel),
        _reactant_line(problem.oxidizer),
        (
            f"problem rocket case={problem.case_name} {chemistry_text} "
            f"o/f={problem.oxidizer_fuel_ratio:.12g} "
            f"p,bar={problem.chamber_pressure_pa / 100_000.0:.12g} "
            f"supersonic,ae/at={areas}"
        ),
        f"output siunits trace=1.e-12 plot {' '.join(plot_columns)}",
        "end",
    ]
    return "\n".join(lines) + "\n"


class CeaSubprocessAdapter:
    """Run a user-supplied NASA CEA executable in an isolated directory."""

    name = "NASA CEA"

    def __init__(
        self,
        executable: str | Path | None,
        *,
        version: str = "user-installation",
        cache_directory: str | Path | None = None,
        timeout_seconds: float = 60.0,
        invocation: _CeaInvocation = "stdin-prefix",
        library_directory: str | Path | None = None,
    ) -> None:
        if invocation not in {"stdin-prefix", "input-argument"}:
            raise InputError("Unknown CEA invocation mode.", field="invocation")
        if not isfinite(timeout_seconds) or timeout_seconds <= 0:
            raise DomainError("CEA timeout must be finite and positive.", field="timeout_seconds")
        self.executable = executable
        self.version = version
        self.cache_directory = (
            Path(cache_directory).expanduser().resolve() if cache_directory is not None else None
        )
        self.timeout_seconds = timeout_seconds
        self.invocation = invocation
        self.library_directory = (
            Path(library_directory).expanduser().resolve()
            if library_directory is not None
            else None
        )

    @classmethod
    def from_environment(cls) -> CeaSubprocessAdapter:
        """Read the application-wide CEA installation settings."""

        try:
            timeout = float(os.environ.get("RPLAB_CEA_TIMEOUT_SECONDS", "60"))
        except ValueError as error:
            raise InputError(
                "RPLAB_CEA_TIMEOUT_SECONDS must be numeric.", field="timeout_seconds"
            ) from error
        invocation = os.environ.get("RPLAB_CEA_INVOCATION", "stdin-prefix")
        return cls(
            os.environ.get("RPLAB_CEA_EXECUTABLE") or None,
            version=os.environ.get("RPLAB_CEA_VERSION") or "user-installation",
            cache_directory=os.environ.get("RPLAB_CEA_CACHE") or None,
            timeout_seconds=timeout,
            invocation=cast(_CeaInvocation, invocation),
            library_directory=os.environ.get("RPLAB_CEA_LIBRARY_DIRECTORY") or None,
        )

    def check_installation(self) -> None:
        """Check the configured executable and explicit thermodynamic library paths."""

        self._libraries(self._resolved_executable())

    def _resolved_executable(self) -> Path:
        if self.executable is None:
            raise FeatureUnavailableError(
                "NASA CEA executable is not configured. Set an explicit CEA executable path.",
                details={"documentation": CEA_MANUAL_URL},
            )
        raw = str(self.executable)
        found = shutil.which(raw)
        path = Path(found if found is not None else raw).expanduser().resolve()
        if not path.is_file():
            raise FeatureUnavailableError(
                "Configured NASA CEA executable was not found.",
                details={"path": str(path), "documentation": CEA_MANUAL_URL},
            )
        return path

    def _libraries(self, executable: Path) -> tuple[Path, ...]:
        directory = self.library_directory or executable.parent
        libraries = tuple(directory / name for name in _CEA_LIBRARY_NAMES)
        if self.library_directory is not None and not libraries[0].is_file():
            raise FeatureUnavailableError(
                "The configured CEA library directory must contain thermo.lib.",
                details={"path": str(directory)},
            )
        return tuple(path for path in libraries if path.is_file())

    def _cache_key(
        self,
        input_text: str,
        columns: tuple[str, ...],
        installation_files: tuple[Path, ...],
        equilibrium_report_fallback: bool,
    ) -> str:
        fingerprints = {}
        for path in installation_files:
            with path.open("rb") as stream:
                fingerprints[str(path)] = hashlib.file_digest(stream, "sha256").hexdigest()
        document = json.dumps(
            {
                "cache_schema": _CEA_CACHE_SCHEMA,
                "installation": fingerprints,
                "invocation": self.invocation,
                "provider_version": self.version,
                "input": input_text,
                "columns": columns,
                "equilibrium_report_fallback": equilibrium_report_fallback,
            },
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(document.encode("utf-8")).hexdigest()

    def _from_cache(
        self,
        path: Path,
        key: str,
        input_text: str,
        columns: tuple[str, ...],
        equilibrium_report_fallback: bool,
    ) -> CeaRunArtifact | None:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            output, plot_text = payload["output_text"], payload["plot_text"]
            if (
                payload["schema_version"] != "1.0"
                or payload["provider"] != self.name
                or payload["provider_version"] != self.version
                or payload["cache_key"] != key
                or payload["input_text"] != input_text
                or not isinstance(output, str)
                or not isinstance(plot_text, str)
            ):
                return None
            artifact = self._artifact(
                key,
                input_text,
                output,
                plot_text,
                columns,
                cached=True,
                equilibrium_report_fallback=equilibrium_report_fallback,
            )
            if payload["plot"] != {"columns": list(columns), "rows": list(artifact.plot.rows)}:
                return None
            if payload["warnings"] != list(artifact.warnings):
                return None
            return artifact
        except (OSError, ValueError, KeyError, TypeError):
            return None

    @staticmethod
    def _write_cache(path: Path, artifact: CeaRunArtifact) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        pending = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False
            ) as stream:
                pending = Path(stream.name)
                json.dump(asdict(artifact), stream, indent=2, allow_nan=False)
            pending.replace(path)
        finally:
            if pending is not None:
                pending.unlink(missing_ok=True)

    def _artifact(
        self,
        key: str,
        input_text: str,
        output_text: str,
        plot_text: str,
        columns: tuple[str, ...],
        *,
        cached: bool = False,
        equilibrium_report_fallback: bool = False,
    ) -> CeaRunArtifact:
        warnings = cea_output_warnings(output_text)
        if not plot_text and equilibrium_report_fallback:
            plot = _parse_cea_equilibrium_report(output_text, columns)
            warnings += (_CEA_REPORT_WARNING,)
        else:
            plot = parse_cea_plot(plot_text, columns)
        return CeaRunArtifact(
            schema_version="1.0",
            provider=self.name,
            provider_version=self.version,
            cache_key=key,
            cached=cached,
            input_text=input_text,
            output_text=output_text,
            plot_text=plot_text,
            plot=plot,
            warnings=warnings,
            source="NASA RP-1311 Part II, CEA User's Manual",
            source_url=CEA_MANUAL_URL,
        )

    def run(
        self,
        input_text: str,
        *,
        plot_columns: tuple[str, ...],
        equilibrium_report_fallback: bool = False,
    ) -> CeaRunArtifact:
        """Execute CEA, parse its plot file, and cache the complete trace."""

        columns = _plot_schema(plot_columns)
        if equilibrium_report_fallback and columns[: len(_CEA_STATE_COLUMNS)] != _CEA_STATE_COLUMNS:
            raise InputError("CEA report fallback requires the SI equilibrium state columns.")
        executable = self._resolved_executable()
        libraries = self._libraries(executable)
        try:
            key = self._cache_key(
                input_text, columns, (executable, *libraries), equilibrium_report_fallback
            )
        except OSError as error:
            raise FeatureUnavailableError("Could not read the CEA installation files.") from error
        cache_path = None
        if self.cache_directory is not None:
            cache_path = self.cache_directory / f"{key}.json"
            cached = self._from_cache(
                cache_path, key, input_text, columns, equilibrium_report_fallback
            )
            if cached is not None:
                return cached

        with tempfile.TemporaryDirectory(prefix="rplab-cea-") as directory:
            work = Path(directory)
            prefix = "case"
            input_path = work / f"{prefix}.inp"
            try:
                input_path.write_text(input_text, encoding="ascii")
            except UnicodeEncodeError as error:
                raise InputError("CEA input must be ASCII.", field="input_text") from error
            command = [str(executable)]
            standard_input: str | None = f"{prefix}\n"
            if self.invocation == "input-argument":
                command.append(str(input_path))
                standard_input = None
            try:
                for source in libraries:
                    shutil.copy2(source, work / source.name)
                completed = subprocess.run(
                    command,
                    cwd=work,
                    input=standard_input,
                    capture_output=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=self.timeout_seconds,
                    check=False,
                )
            except subprocess.TimeoutExpired as error:
                raise ConvergenceError(
                    "NASA CEA execution exceeded the configured timeout.",
                    code="cea_timeout",
                    details={"timeout_seconds": self.timeout_seconds},
                ) from error
            except OSError as error:
                raise FeatureUnavailableError(
                    "Could not prepare or start the CEA executable.",
                    details={"path": str(executable)},
                ) from error
            output_path = work / f"{prefix}.out"
            plot_path = work / f"{prefix}.plt"
            output_text = (
                output_path.read_text(encoding="utf-8", errors="replace")
                if output_path.is_file()
                else completed.stdout
            )
            if completed.returncode != 0:
                raise ConvergenceError(
                    "NASA CEA executable returned a failure status.",
                    code="cea_process_failure",
                    details={
                        "returncode": completed.returncode,
                        "stderr": completed.stderr[-2000:],
                        "stdout": completed.stdout[-2000:],
                    },
                )
            if plot_path.is_file():
                plot_text = plot_path.read_text(encoding="utf-8", errors="replace")
                if not plot_text:
                    parse_cea_plot(plot_text, columns)
            elif equilibrium_report_fallback:
                plot_text = ""
            else:
                cea_output_warnings(output_text)
                raise ConvergenceError(
                    "NASA CEA did not produce the requested plot file.",
                    code="cea_missing_plot",
                    details={"stdout": completed.stdout[-2000:]},
                )
        artifact = self._artifact(
            key,
            input_text,
            output_text,
            plot_text,
            columns,
            equilibrium_report_fallback=equilibrium_report_fallback,
        )
        if cache_path is not None:
            try:
                self._write_cache(cache_path, artifact)
            except OSError:
                artifact = replace(
                    artifact, warnings=(*artifact.warnings, "Could not write the CEA cache.")
                )
        return artifact


def _state_closure(
    problem: EquilibriumProblem,
    row: dict[str, float],
    mass: float,
    moles: float,
    catalog: dict[str, Species | CeaSpeciesDefinition],
) -> tuple[dict[str, float], WarningMessage | None]:
    temperature = row["t"]
    pressure = row["p"] * 100_000.0
    volume = mass / row["rho"]
    enthalpy = row["h"] * 1000.0 * mass
    internal_energy = row["u"] * 1000.0 * mass
    thermal_energy = moles * NASA_GLENN_2002_GAS_CONSTANT_J_MOL_K * temperature
    if any(
        not isfinite(value) or value <= 0
        for value in (pressure, volume, thermal_energy, pressure * volume)
    ) or not all(isfinite(value) for value in (enthalpy, internal_energy)):
        raise ConvergenceError(
            "NASA CEA returned state properties outside the representable SI range.",
            code="cea_invalid_property",
        )
    checks = {
        "equation_of_state": abs(pressure * volume / thermal_energy - 1.0),
        "enthalpy_identity": abs(enthalpy - internal_energy - pressure * volume)
        / max(abs(enthalpy), abs(internal_energy), pressure * volume),
    }
    mode = problem.problem_type.strip().upper()
    if mode in {"TP", "TV"}:
        assert problem.temperature_k is not None
        checks["temperature"] = abs(temperature / problem.temperature_k - 1.0)
    if mode in {"TP", "HP"}:
        assert problem.pressure_pa is not None
        checks["pressure"] = abs(pressure / problem.pressure_pa - 1.0)
    else:
        assert problem.volume_m3 is not None
        checks["volume"] = abs(volume / problem.volume_m3 - 1.0)
    if mode not in {"HP", "UV"}:
        return checks, None
    actual_energy = enthalpy if mode == "HP" else internal_energy
    target_energy = problem.target_enthalpy_j if mode == "HP" else problem.target_internal_energy_j
    if target_energy is None:
        target_energy = _reactant_energy(problem, catalog, internal=mode == "UV")
    if target_energy is None:
        return checks, WarningMessage(
            code="cea_energy_reference_unavailable",
            message="A reactant lacks a bundled energy reference at its specified temperature.",
        )
    checks["energy"] = abs(actual_energy - target_energy) / max(abs(target_energy), thermal_energy)
    return checks, None


def _cea_response(
    row: dict[str, float], output: str, gas_constant: float
) -> EquilibriumThermalResponse | None:
    labels = {
        "(dlv/dlp)t": "pressure",
        "(dln(v)/dln(p))t": "pressure",
        "(dlv/dlt)p": "temperature",
        "(dln(v)/dln(t))p": "temperature",
    }
    derivatives = {}
    for line in output.splitlines():
        parts = line.split(maxsplit=1)
        if len(parts) == 2 and (name := labels.get(parts[0].lower())) is not None:
            derivatives[name] = _single_report_value(parts[1], parts[0])
    if len(derivatives) < 2:
        return None
    b = -derivatives["pressure"]
    if b <= 0.0:
        raise ConvergenceError(
            "NASA CEA reported non-positive isothermal compressibility.",
            code="cea_invalid_property",
        )
    cp = 1000.0 * row["cp"]
    cv = cp - gas_constant * derivatives["temperature"] ** 2 / b
    response = EquilibriumThermalResponse.from_log_volume_derivatives(
        cp=cp,
        cv=cv,
        temperature=row["t"],
        pressure=100_000.0 * row["p"],
        specific_volume=gas_constant * row["t"] / (100_000.0 * row["p"]),
        temperature_derivative=derivatives["temperature"],
        pressure_derivative=derivatives["pressure"],
    )
    if abs(response.isentropic_exponent / row["gam"] - 1.0) > 2.0e-3:
        raise ConvergenceError(
            "NASA CEA volume derivatives and isentropic exponent are inconsistent.",
            code="cea_invalid_property",
        )
    return response


class CeaEquilibriumProvider:
    """Adapt a CEA installation to the common equilibrium result contract."""

    name = "NASA CEA"

    def __init__(self, adapter: CeaSubprocessAdapter) -> None:
        self.adapter = adapter
        self.version = adapter.version

    @staticmethod
    def _candidate_keys(
        problem: EquilibriumProblem,
        catalog: dict[str, Species | CeaSpeciesDefinition],
        elements: set[str],
    ) -> tuple[str, ...]:
        products = (
            tuple(_resolve_species(catalog, key) for key in problem.candidate_species)
            if problem.candidate_species is not None
            else species_catalog().values()
        )
        candidates = {
            species.key: {element for element, _ in species.formula} for species in products
        }
        selected = {key: basis for key, basis in candidates.items() if basis <= elements}
        missing = elements - set().union(*selected.values())
        if missing:
            raise DomainError(
                "Candidate species do not represent every reactant element.",
                code="incomplete_element_basis",
                details={"missing_elements": sorted(missing)},
            )
        return tuple(selected)

    def solve(self, problem: EquilibriumProblem) -> EquilibriumResult:
        """Execute CEA and convert its numeric plot to versioned Python data."""

        require_first_data_set("NASA CEA")
        if problem.schema_version != "1.0":
            raise InputError(
                "Unsupported equilibrium problem schema.",
                code="unsupported_schema",
                field="schema_version",
            )
        catalog = _case_species(problem)
        inventory = _element_inventory(problem, catalog)
        candidates = self._candidate_keys(problem, catalog, set(inventory))
        resolved_problem = replace(problem, candidate_species=candidates)
        plot_columns = _CEA_STATE_COLUMNS + candidates
        deck = render_cea_equilibrium_input(resolved_problem, plot_columns=plot_columns)
        artifact = self.adapter.run(
            deck, plot_columns=plot_columns, equilibrium_report_fallback=True
        )
        if len(artifact.plot.rows) != 1:
            raise ConvergenceError(
                "NASA CEA must return exactly one state for this problem.",
                code="cea_state_count",
                details={"actual_rows": len(artifact.plot.rows)},
            )
        row = artifact.plot.rows[0]
        invalid_properties = [
            name for name in ("t", "p", "m", "gam", "cp", "rho") if row[name] <= 0.0
        ]
        if invalid_properties:
            raise ConvergenceError(
                "NASA CEA returned non-positive state properties.",
                code="cea_invalid_property",
                details={"properties": invalid_properties},
            )
        raw_fractions = {key: row[key] for key in candidates}
        invalid_fractions = [key for key, value in raw_fractions.items() if not 0.0 <= value <= 1.0]
        if invalid_fractions:
            raise ConvergenceError(
                "NASA CEA returned mole fractions outside [0, 1].",
                code="cea_invalid_composition",
                details={"species": invalid_fractions},
            )
        fraction_sum = fsum(raw_fractions.values())
        if fraction_sum <= 0.0:
            raise ConvergenceError(
                "NASA CEA returned no retained product fractions.",
                code="cea_empty_composition",
            )
        mole_fractions = {
            key: value / fraction_sum for key, value in raw_fractions.items() if value > 0.0
        }
        total_mass = _reactant_mass(problem, catalog)
        molecular_mass = row["m"] * 0.001
        if molecular_mass <= 0.0:
            raise ConvergenceError(
                "NASA CEA returned state properties outside the representable SI range.",
                code="cea_invalid_property",
            )
        total_moles = total_mass / molecular_mass
        gas_constant = NASA_GLENN_2002_GAS_CONSTANT_J_MOL_K / molecular_mass
        cp = row["cp"] * 1000.0
        response = _cea_response(row, artifact.output_text, gas_constant)
        cv = cp - gas_constant if response is None else response.cv_equilibrium_j_kg_k
        entropy = row["s"] * 1000.0 * total_mass
        if not all(isfinite(value) for value in (total_moles, cp, cv, entropy)) or cv <= 0.0:
            raise ConvergenceError(
                "NASA CEA returned invalid derived gas properties.",
                code="cea_invalid_property",
            )
        checks, energy_warning = _state_closure(problem, row, total_mass, total_moles, catalog)
        species_moles = {key: total_moles * fraction for key, fraction in mole_fractions.items()}
        products = {key: _resolve_species(catalog, key) for key in species_moles}
        species_masses = {
            key: moles * products[key].molecular_mass_kg_mol for key, moles in species_moles.items()
        }
        mass_sum = fsum(species_masses.values())
        product_formulas = {key: dict(species.formula) for key, species in products.items()}
        calculated = {
            element: fsum(
                moles * product_formulas[key].get(element, 0.0)
                for key, moles in species_moles.items()
            )
            for element in inventory
        }
        element_residual = max(
            abs(calculated[element] - target) / target for element, target in inventory.items()
        )
        enthalpy = row["h"] * 1000.0 * total_mass
        internal_energy = row["u"] * 1000.0 * total_mass
        warnings = tuple(
            WarningMessage(
                code="cea_report_fallback" if message == _CEA_REPORT_WARNING else "cea_warning",
                message=message,
            )
            for message in artifact.warnings
        )
        if energy_warning is not None:
            warnings += (energy_warning,)
        fraction_residual = abs(fraction_sum - 1.0)
        checks.update(
            element_balance=element_residual,
            mass_balance=abs(mass_sum / total_mass - 1.0),
            mole_fraction_sum=fraction_residual,
        )
        maximum_residual = max(checks.values())
        if any(not isfinite(value) or value > _CEA_CLOSURE_TOLERANCE for value in checks.values()):
            raise ConvergenceError(
                "NASA CEA output did not satisfy the equilibrium closure checks.",
                code="cea_closure_failure",
                details={
                    "tolerance": _CEA_CLOSURE_TOLERANCE,
                    "residuals": {
                        name: value if isfinite(value) else None for name, value in checks.items()
                    },
                },
            )
        residuals = EquilibriumResiduals(
            maximum_element_relative=element_residual,
            mole_fraction_sum=fraction_residual,
            energy_relative=checks.get("energy"),
            volume_relative=checks.get("volume"),
            mass_relative=checks["mass_balance"],
        )
        return EquilibriumResult(
            schema_version="1.0",
            provider=self.name,
            provider_version=self.version,
            problem_type=problem.problem_type.strip().upper(),
            temperature_k=row["t"],
            pressure_pa=row["p"] * 100_000.0,
            total_moles=total_moles,
            total_mass_kg=total_mass,
            molecular_mass_kg_mol=molecular_mass,
            gas_constant_j_kg_k=gas_constant,
            cp_j_kg_k=cp,
            cv_j_kg_k=cv,
            gamma=row["gam"],
            enthalpy_j=enthalpy,
            internal_energy_j=internal_energy,
            entropy_j_k=entropy,
            species=tuple(
                EquilibriumSpeciesAmount(
                    species=key,
                    moles=species_moles[key],
                    mole_fraction=fraction,
                    mass_fraction=species_masses[key] / mass_sum,
                )
                for key, fraction in sorted(mole_fractions.items(), key=lambda item: -item[1])
            ),
            element_moles=tuple(sorted(inventory.items())),
            residuals=residuals,
            convergence=EquilibriumConvergence(
                converged=True,
                composition_iterations=0,
                temperature_iterations=0,
                pressure_iterations=0,
                maximum_residual=maximum_residual,
            ),
            assumptions=(
                "NASA CEA equilibrium model",
                "product species restricted to the configured candidate set",
                "cv is estimated from cp minus R when volume derivatives are unavailable"
                if response is None
                else "cv follows the reported equilibrium volume derivatives",
            )
            + (
                ("case-defined gas species use the declared elemental formulas and molar masses",)
                if isinstance(problem, CeaEquilibriumProblem) and problem.species_definitions
                else ()
            ),
            warnings=warnings,
            source="NASA RP-1311 Part I and Part II",
            source_url=CEA_MANUAL_URL,
            volume_m3=total_mass / row["rho"],
            gibbs_energy_j=enthalpy - row["t"] * entropy,
            helmholtz_energy_j=internal_energy - row["t"] * entropy,
            thermal_response=response,
        )
