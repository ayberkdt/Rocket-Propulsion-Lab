"""Case-defined gas species and individual reactant states for NASA CEA."""

from __future__ import annotations

import re
from dataclasses import dataclass
from math import isfinite

from rocket_propulsion.core.errors import DomainError, InputError

from .equilibrium import EquilibriumProblem, ReactantAmount
from .species import species_catalog

_GAS_SPECIES_NAME = re.compile(r"[A-Za-z][A-Za-z0-9_+-]{0,14}")
_ELEMENT = re.compile(r"[A-Za-z]{1,2}")
_DECK_KEYWORDS = {"prob", "reac", "outp", "only", "omit", "inse", "end", "fuel", "oxid", "name"}


@dataclass(frozen=True, slots=True, kw_only=True)
class CeaSpeciesDefinition:
    """Elemental inventory and molar mass for a gas outside the bundled catalog.

    CEA reads product thermodynamic data from the selected installation's
    thermo.lib. The formula can also be written inline for a custom reactant.
    """

    key: str
    formula: tuple[tuple[str, float], ...]
    molecular_mass_kg_mol: float

    def __post_init__(self) -> None:
        if not _GAS_SPECIES_NAME.fullmatch(self.key) or self.key.lower() in _DECK_KEYWORDS:
            raise InputError("Invalid CEA gas species name.", field="species_definitions")
        if self.key.upper() in species_catalog():
            raise InputError(
                "CEA species definitions must have names outside the bundled catalog.",
                field="species_definitions",
                details={"species": self.key},
            )
        if not isfinite(self.molecular_mass_kg_mol) or self.molecular_mass_kg_mol <= 0.0:
            raise DomainError(
                "CEA gas molar mass must be finite and positive.", field="molecular_mass_kg_mol"
            )
        normalized = {}
        for element, amount in self.formula:
            if not _ELEMENT.fullmatch(element) or not isfinite(amount) or amount <= 0.0:
                raise InputError(
                    "CEA formulas require positive finite amounts for atomic symbols.",
                    field="formula",
                )
            symbol = element.capitalize()
            if symbol in normalized:
                raise InputError("CEA formula repeats an element.", field="formula")
            normalized[symbol] = amount
        if not normalized:
            raise InputError("CEA gas species requires an elemental formula.", field="formula")
        object.__setattr__(self, "formula", tuple(sorted(normalized.items())))


@dataclass(frozen=True, slots=True, kw_only=True)
class CeaReactantAmount(ReactantAmount):
    """One molar reactant quantity with an optional independent inlet state."""

    temperature_k: float | None = None
    enthalpy_molar_j_mol: float | None = None
    inline_formula: bool = False

    def __post_init__(self) -> None:
        if not isfinite(self.moles) or self.moles <= 0.0:
            raise DomainError("CEA reactant moles must be finite and positive.", field="moles")
        if self.temperature_k is not None and (
            not isfinite(self.temperature_k) or self.temperature_k <= 0.0
        ):
            raise DomainError(
                "CEA reactant temperature must be finite and positive.", field="temperature_k"
            )
        if self.enthalpy_molar_j_mol is not None and not isfinite(self.enthalpy_molar_j_mol):
            raise DomainError(
                "CEA reactant molar enthalpy must be finite.", field="enthalpy_molar_j_mol"
            )


@dataclass(frozen=True, slots=True, kw_only=True)
class CeaEquilibriumProblem(EquilibriumProblem):
    """CEA equilibrium with case-local species declarations."""

    species_definitions: tuple[CeaSpeciesDefinition, ...] = ()

    def __post_init__(self) -> None:
        keys = [species.key.upper() for species in self.species_definitions]
        if len(set(keys)) != len(keys):
            raise InputError("CEA species definitions must be unique.", field="species_definitions")
