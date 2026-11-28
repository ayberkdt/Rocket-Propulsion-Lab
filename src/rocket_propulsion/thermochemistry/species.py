"""Temperature-dependent ideal-gas species built from NASA Glenn data."""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from functools import lru_cache
from itertools import pairwise
from math import fsum, inf, isfinite, nextafter
from pathlib import Path

from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.core.numerics import solve_bisect_monotonic

from .nasa_polynomials import UNIVERSAL_GAS_CONSTANT_J_MOL_K, NasaPolynomialInterval

DATA_FILE = Path(__file__).parent / "data" / "nasa_glenn_2002.json"
COMBUSTION_DATA_FILE = DATA_FILE.with_name("nasa_cea_combustion_334.json")


@dataclass(frozen=True, slots=True)
class SpeciesProperties:
    """Molar and mass-specific ideal-gas properties at one temperature."""

    species: str
    temperature_k: float
    molecular_mass_kg_mol: float
    cp_molar_j_mol_k: float
    enthalpy_molar_j_mol: float
    entropy_molar_j_mol_k: float
    gas_constant_j_kg_k: float
    cp_j_kg_k: float
    cv_j_kg_k: float
    gamma: float
    enthalpy_j_kg: float
    entropy_j_kg_k: float


@dataclass(frozen=True, slots=True)
class Species:
    """One gas species and its piecewise NASA polynomial representation."""

    key: str
    name: str
    formula: tuple[tuple[str, float], ...]
    molecular_mass_kg_mol: float
    heat_of_formation_j_mol_298: float
    intervals: tuple[NasaPolynomialInterval, ...]
    source: str
    source_url: str

    @property
    def minimum_temperature_k(self) -> float:
        return self.intervals[0].minimum_temperature_k

    @property
    def maximum_temperature_k(self) -> float:
        return self.intervals[-1].maximum_temperature_k

    def _interval(self, temperature_k: float) -> NasaPolynomialInterval:
        if not isfinite(temperature_k):
            raise InputError("Temperature must be finite.", field="temperature_k")
        for index, interval in enumerate(self.intervals):
            if interval.contains(temperature_k, include_upper=index == len(self.intervals) - 1):
                return interval
        raise DomainError(
            f"Temperature for {self.key} must be in "
            f"[{self.minimum_temperature_k:g}, {self.maximum_temperature_k:g}] K.",
            code="property_temperature_out_of_range",
            field="temperature_k",
            details={
                "species": self.key,
                "minimum_temperature_k": self.minimum_temperature_k,
                "maximum_temperature_k": self.maximum_temperature_k,
            },
        )

    def properties(self, temperature_k: float) -> SpeciesProperties:
        """Evaluate all ideal-gas properties without extrapolation."""

        interval = self._interval(temperature_k)
        cp_molar = interval.cp_molar_j_mol_k(temperature_k)
        enthalpy_molar = interval.enthalpy_molar_j_mol(temperature_k)
        entropy_molar = interval.entropy_molar_j_mol_k(temperature_k)
        gas_constant = UNIVERSAL_GAS_CONSTANT_J_MOL_K / self.molecular_mass_kg_mol
        cp_mass = cp_molar / self.molecular_mass_kg_mol
        cv_mass = cp_mass - gas_constant
        if cv_mass <= 0.0:
            raise DomainError(
                f"NASA polynomial for {self.key} produced non-positive cv.",
                code="invalid_thermodynamic_property",
                details={"temperature_k": temperature_k, "cv_j_kg_k": cv_mass},
            )
        return SpeciesProperties(
            species=self.key,
            temperature_k=temperature_k,
            molecular_mass_kg_mol=self.molecular_mass_kg_mol,
            cp_molar_j_mol_k=cp_molar,
            enthalpy_molar_j_mol=enthalpy_molar,
            entropy_molar_j_mol_k=entropy_molar,
            gas_constant_j_kg_k=gas_constant,
            cp_j_kg_k=cp_mass,
            cv_j_kg_k=cv_mass,
            gamma=cp_mass / cv_mass,
            enthalpy_j_kg=enthalpy_molar / self.molecular_mass_kg_mol,
            entropy_j_kg_k=entropy_molar / self.molecular_mass_kg_mol,
        )

    def temperature_from_enthalpy(self, enthalpy_j_kg: float) -> float:
        """Invert specific enthalpy over the species' documented range."""

        result = solve_bisect_monotonic(
            lambda temperature: self.properties(temperature).enthalpy_j_kg,
            enthalpy_j_kg,
            self.minimum_temperature_k,
            self.maximum_temperature_k,
            tolerance=1.0e-10,
        )
        return result.value

    def cp_molar_temperature_derivative(self, temperature_k: float) -> float:
        """Return the local NASA-fit derivative in J/(mol K²)."""

        return self._interval(temperature_k).cp_derivative_molar_j_mol_k2(temperature_k)

    def reference_changes(self, start_k: float, delta_k: float) -> tuple[float, float]:
        """Integrate cp and cp/T across NASA fit intervals in molar SI units."""

        self._interval(start_k)
        end_k = start_k + delta_k
        self._interval(end_k)
        if delta_k == 0.0:
            return 0.0, 0.0
        lower, upper = sorted((start_k, end_k))
        offsets = sorted(
            (
                item.maximum_temperature_k - start_k
                for item in self.intervals
                if lower < item.maximum_temperature_k < upper
            ),
            reverse=delta_k < 0,
        )
        changes = []
        for start, end in pairwise((0.0, *offsets, delta_k)):
            actual_start = start_k + start
            midpoint = actual_start + (end - start) / 2.0
            if midpoint == actual_start:
                step = nextafter(actual_start, inf if delta_k > 0 else -inf)
                if self.minimum_temperature_k <= step <= self.maximum_temperature_k:
                    midpoint = step
            fit = self._interval(midpoint)
            changes.append(fit.changes_over_r(actual_start, end - start))
        enthalpy, entropy = map(fsum, zip(*changes, strict=True))
        return UNIVERSAL_GAS_CONSTANT_J_MOL_K * enthalpy, UNIVERSAL_GAS_CONSTANT_J_MOL_K * entropy

    def temperature_from_entropy(self, entropy_j_kg_k: float) -> float:
        """Invert standard-state specific entropy over the documented range."""

        result = solve_bisect_monotonic(
            lambda temperature: self.properties(temperature).entropy_j_kg_k,
            entropy_j_kg_k,
            self.minimum_temperature_k,
            self.maximum_temperature_k,
            tolerance=1.0e-10,
        )
        return result.value


def _parse_species(record: dict[str, object], source: dict[str, str]) -> Species:
    published = tuple(
        NasaPolynomialInterval(
            minimum_temperature_k=float(interval["minimum_temperature_k"]),
            maximum_temperature_k=float(interval["maximum_temperature_k"]),
            coefficients=tuple(float(value) for value in interval["coefficients"]),
        )
        for interval in record["intervals"]
    )
    if not published:
        raise RuntimeError("NASA species data require at least one fit interval.")
    intervals = [published[0]]
    for current in published[1:]:
        previous = intervals[-1]
        boundary = current.minimum_temperature_k
        if previous.maximum_temperature_k != boundary:
            raise RuntimeError("Bundled NASA species fit intervals must be contiguous.")
        a1, a2, a3, a4, a5, a6, a7, b1, b2 = current.coefficients
        # Anchor the independent integrals to the preceding interval at the knot.
        gas_r = UNIVERSAL_GAS_CONSTANT_J_MOL_K
        b1 += (
            previous.enthalpy_molar_j_mol(boundary) - current.enthalpy_molar_j_mol(boundary)
        ) / gas_r
        b2 += (
            previous.entropy_molar_j_mol_k(boundary) - current.entropy_molar_j_mol_k(boundary)
        ) / gas_r
        intervals.append(replace(current, coefficients=(a1, a2, a3, a4, a5, a6, a7, b1, b2)))
    return Species(
        key=str(record["key"]),
        name=str(record["name"]),
        formula=tuple((str(key), float(value)) for key, value in record["formula"].items()),
        molecular_mass_kg_mol=float(record["molecular_mass_g_mol"]) / 1000.0,
        heat_of_formation_j_mol_298=float(record["heat_of_formation_j_mol_298"]),
        intervals=tuple(intervals),
        source=source["title"],
        source_url=source["url"],
    )


def _read_catalog(path: Path) -> dict[str, Species]:
    document = json.loads(path.read_text(encoding="utf-8"))
    source = document["source"]
    result = {
        record["key"].upper(): _parse_species(record, source) for record in document["species"]
    }
    if len(result) != len(document["species"]):
        raise RuntimeError("Duplicate species keys in thermochemistry data file.")
    return result


@lru_cache(maxsize=2)
def _catalog(extended: bool) -> dict[str, Species]:
    if not extended:
        return _read_catalog(DATA_FILE)
    core = _catalog(False)
    additional = _read_catalog(COMBUSTION_DATA_FILE)
    if core.keys() & additional.keys():
        raise RuntimeError("The combustion species data duplicate core species keys.")
    return core | additional


def species_catalog(*, extended: bool = False) -> dict[str, Species]:
    """Return the core or extended gas-phase species catalog."""
    return _catalog(extended)


def get_species(key: str) -> Species:
    """Return a species by case-insensitive key."""

    normalized = key.strip().upper()
    catalog = species_catalog(extended=True)
    try:
        return catalog[normalized]
    except KeyError as error:
        raise InputError(
            f"Unknown species: {key!r}.",
            code="unknown_species",
            field="species",
            details={"supported": sorted(catalog)},
        ) from error
