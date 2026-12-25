"""One machine-readable description for each model of the library.

Every model has a JSON file in ``rocket_propulsion/models``. It holds the revision, the equations
with their sources, boundary and initial conditions, assumptions, the range of validity, failure
modes, the evidence and what is known about the error. The HTTP metadata, the check of the declared
ranges, the result records and the table of models in the guides read these files, so a statement
about a model is written down once.

``models/sources.lock.json`` names the source files and data sets behind each model with their
digests. ``scripts/model_revisions.py`` writes it, and a test fails when a file changed and nobody
decided whether the results changed with it. ``docs/MODEL_REGISTRY.md`` explains the format.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from functools import cache
from hashlib import sha256
from itertools import combinations
from pathlib import Path
from typing import Any

from .errors import DomainError, InputError
from .metadata import ModelMetadata, ValidityRange
from .records import digest, uncertainty_statement

__all__ = ["LEVELS", "Model", "check_declared_ranges", "compare_answers", "compare_models", "file_digest", "model",
           "model_for_route", "model_ids", "model_metadata", "package_version", "source_state"]

PACKAGE = Path(__file__).resolve().parents[1]
FOLDER = PACKAGE / "models"

LEVELS = {
    "service": "reads, lists or converts data and computes no physics",
    "analytical": "closed-form solution of stated equations",
    "correlation": "fit to measurements of other authors",
    "lumped": "balances over whole volumes, no resolved space",
    "quasi_1d": "one resolved coordinate",
    "reduced_order": "few unknowns from a projection or mode expansion",
    "multidimensional": "two or more resolved coordinates",
    "statistical": "estimates or propagates distributions",
}
"""What a model resolves. The levels say how a model works and are no order of quality."""


@dataclass(frozen=True, slots=True)
class Model:
    """Description of one model.

    Attributes
    ----------
    id : str
        Stable name, the name of its file.
    revision : int
        Number that rises whenever equal inputs give other results beyond the class of equality.
    title : str
        Short name for people.
    level : str
        Key of :data:`LEVELS`.
    capability, guide : str
        Row of ``docs/CAPABILITIES.md`` and page of ``docs`` that explains the model.
    reviews : tuple of str
        Pages of ``docs`` with numerical reviews of this model.
    routes : tuple of str
        HTTP routes that run the model.
    implementation : tuple of str
        Functions and classes that contain it.
    equations : tuple of mapping
        ``statement``, ``source`` (key of ``docs/REFERENCES.md``) and ``locator``.
    boundary_conditions, initial_conditions, constitutive_relations, numerical_limits : tuple of str
        Statements; empty where the point does not apply.
    assumptions : mapping of str to str
        Code to sentence. Equal codes in two models mean the same assumption.
    ranges : tuple of ValidityRange
        Declared limits with their basis.
    failure_modes : tuple of mapping
        ``condition`` and ``behaviour``.
    units : mapping of str to str
        Pattern of an output name to its unit.
    inputs, outputs : tuple of mapping
        ``name``, ``unit`` and ``meaning``.
    evidence : tuple of mapping
        ``output``, ``kind``, ``statement``, ``outcome`` and ``artifact``.
    references : tuple of mapping
        ``key`` and ``role``.
    uncertainty : mapping
        Output to what is known about each source of its error.
    depends_on : tuple of str
        Models whose results this one uses.
    optional_packages : tuple of str
        Packages that can take part in the calculation.
    history : tuple of mapping
        ``revision``, ``release`` and ``change``.
    """

    id: str
    revision: int
    title: str
    level: str
    capability: str
    guide: str
    reviews: tuple[str, ...]
    routes: tuple[str, ...]
    implementation: tuple[str, ...]
    equations: tuple[Mapping[str, Any], ...]
    boundary_conditions: tuple[str, ...]
    initial_conditions: tuple[str, ...]
    constitutive_relations: tuple[str, ...]
    numerical_limits: tuple[str, ...]
    assumptions: Mapping[str, str]
    ranges: tuple[ValidityRange, ...]
    failure_modes: tuple[Mapping[str, str], ...]
    units: Mapping[str, str]
    inputs: tuple[Mapping[str, Any], ...]
    outputs: tuple[Mapping[str, Any], ...]
    evidence: tuple[Mapping[str, Any], ...]
    references: tuple[Mapping[str, str], ...]
    uncertainty: Mapping[str, Mapping[str, Mapping[str, Any]]] = field(default_factory=dict)
    depends_on: tuple[str, ...] = ()
    optional_packages: tuple[str, ...] = ()
    history: tuple[Mapping[str, Any], ...] = ()

    @property
    def metadata(self) -> ModelMetadata:
        """The part that accompanies every result."""
        return ModelMetadata(model=self.title, version=str(self.revision), assumptions=tuple(self.assumptions.values()),
                             units=dict(self.units), validity=self.ranges,
                             references=tuple(item["key"] for item in self.references))

    def statement(self, output: str = "*") -> list[dict[str, Any]]:
        """What is known about the error of one output, source by source."""
        return uncertainty_statement({**self.uncertainty.get("*", {}), **self.uncertainty.get(output, {})})


def _read(name: str) -> Any:
    return json.loads((FOLDER / name).read_text("utf-8"))


@cache
def model_ids() -> tuple[str, ...]:
    """Names of all models in alphabetical order."""
    return tuple(sorted(path.stem for path in FOLDER.glob("*.json") if path.stem != "sources.lock"
                        and not path.stem.endswith(".schema")))


@cache
def model(name: str) -> Model:
    """Description of one model.

    Parameters
    ----------
    name : str
        Stable name of the model.

    Returns
    -------
    Model

    Raises
    ------
    InputError
        If no model has this name.
    """
    if name not in model_ids():
        raise InputError(f"No model is called {name!r}.", code="unknown_model", field="model")
    raw = _read(f"{name}.json")
    ranges = tuple(ValidityRange(
        item["quantity"], item["lower"], item["upper"], item["unit"], not item.get("open_lower", False),
        not item.get("open_upper", False), item["basis"], item["enforced"]) for item in raw.pop("range"))
    lists = {key: tuple(value) for key, value in raw.items() if isinstance(value, list)}
    return Model(**{**raw, **lists, "ranges": ranges})


@cache
def _routes() -> dict[str, str]:
    return {route: name for name in model_ids() for route in model(name).routes}


def package_version() -> str:
    """Version of the library."""
    from rocket_propulsion import __version__

    return __version__


def model_for_route(path: str) -> Model:
    """Model behind an HTTP route; ``KeyError`` for an unknown route."""
    return model(_routes()[path])


def model_metadata(name: str) -> ModelMetadata:
    """Metadata of one model, for results that carry it."""
    return model(name).metadata


def _outside(limit: ValidityRange, value: float) -> bool:
    low, high = limit.minimum, limit.maximum
    return ((low is not None and (value < low or (value == low and not limit.inclusive_minimum)))
            or (high is not None and (value > high or (value == high and not limit.inclusive_maximum))))


def _text(value: float) -> str:
    return f"{value:g}" if abs(value) < 1e300 else "a number beyond the range of a float"


def _bounds(limit: ValidityRange) -> str:
    unit = "" if limit.unit == "1" else f" {limit.unit}"
    low = None if limit.minimum is None else f"{'at least' if limit.inclusive_minimum else 'above'} {limit.minimum:g}{unit}"
    high = None if limit.maximum is None else f"{'at most' if limit.inclusive_maximum else 'below'} {limit.maximum:g}{unit}"
    return " and ".join(part for part in (low, high) if part)


def check_declared_ranges(described: Model, values: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Refuse inputs outside an enforced range and report those outside the others.

    Parameters
    ----------
    described : Model
        Model whose ranges apply.
    values : mapping
        Inputs by name. Names without a range and values that are no numbers are passed over; the
        reader of the input judges those.

    Returns
    -------
    list of dict
        One entry with ``code``, ``origin``, ``level``, ``field`` and ``message`` for each value outside a
        range that is not enforced.

    Raises
    ------
    DomainError
        ``outside_declared_range`` for a value outside an enforced range. The message names the limit
        and its basis.
    """
    notes = []
    for limit in described.ranges:
        value = values.get(limit.quantity)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not _outside(limit, value):
            continue
        message = (f"{limit.quantity} = {_text(value)} lies outside the range of the model {described.title!r}: "
                   f"{_bounds(limit)} ({limit.basis}).")
        if limit.enforced:
            raise DomainError(message, code="outside_declared_range", field=limit.quantity)
        notes.append({"code": "outside_declared_range", "origin": described.id, "level": "warning",
                      "field": limit.quantity, "message": message})
    return notes


# Sources.

@cache
def _lock() -> Mapping[str, Any]:
    return _read("sources.lock.json")


@cache
def file_digest(name: str) -> str:
    """SHA-256 of a file of the package, with line ends counted as one character."""
    return sha256((PACKAGE / name).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


@cache
def source_state(name: str) -> Mapping[str, Any]:
    """Digest of the files behind one model as they are now.

    Parameters
    ----------
    name : str
        Stable name of the model.

    Returns
    -------
    mapping
        ``source_digest``, ``data`` with ``id`` and ``sha256`` of every data set, and ``modified``, which is true
        when a file differs from the one the revision was decided for.
    """
    lock = _lock()
    entry = lock["models"][name]
    files = [lock["files"][index] for index in entry["files"]]
    sources = {file: file_digest(file) for file in files if file.endswith(".py")}
    found = digest(sources)
    data = tuple({"id": lock["data"][file], "sha256": file_digest(file)} for file in files if not file.endswith(".py"))
    return {"source_digest": found, "data": data, "modified": found != entry["digest"]}


def compare_models(names: Sequence[str]) -> list[dict[str, Any]]:
    """Put the facts of several models side by side, without an order of quality.

    Parameters
    ----------
    names : sequence of str
        Models that compute the same quantity.

    Returns
    -------
    list of dict
        For each model, in the order of ``names``: what it resolves, its assumptions, those it does not share
        with the others, its ranges, its evidence and its inputs. No field ranks them.
    """
    described = [model(name) for name in names]
    shared = set.intersection(*(set(item.assumptions) for item in described)) if described else set()
    return [{
        "model": item.id, "revision": item.revision, "title": item.title, "level": item.level,
        "resolves": LEVELS[item.level], "own_assumptions": {code: text for code, text in item.assumptions.items()
                                                            if code not in shared},
        "shared_assumptions": sorted(shared),
        "ranges": [f"{limit.quantity} {_bounds(limit)}" for limit in item.ranges],
        "inputs": [entry["name"] for entry in item.inputs],
        "evidence": [{key: entry[key] for key in ("output", "kind", "outcome", "statement")} for entry in item.evidence],
    } for item in described]


#: Sources of error that belong to one model. The error of the inputs is the same for all models that share them.
_OWN_SOURCES = ("numerical", "measurement", "data")


def _value(data: Any, path: str) -> float:
    for step in path.split("/"):
        data = data[int(step)] if isinstance(data, Sequence) and not isinstance(data, str) else data[step]
    return float(data)


def _stated_error(statement: Sequence[Mapping[str, Any]], value: float) -> tuple[float, list[str]]:
    """Sum of the errors that a model states for a value, and the sources for which it has no number."""
    total, unknown = 0.0, []
    for item in statement:
        if item["source"] not in _OWN_SOURCES or item["status"] == "not_applicable":
            continue
        size = max((abs(item[key]) for key in ("value", "lower", "upper") if isinstance(item.get(key), (int, float))), default=None)
        if item["status"] != "quantified" or size is None:
            unknown.append(item["source"])
        else:
            total += size * (abs(value) if item.get("relative") else 1.0)
    return total, unknown


def compare_answers(answers: Sequence[Mapping[str, Any]], output: str | Sequence[str]) -> dict[str, Any]:
    """Put the values that several models give for one quantity side by side, without a winner.

    Parameters
    ----------
    answers : sequence of mapping
        Answers with ``data`` and ``record`` for the same case, as ``rocket_propulsion.api.answers.answer`` returns them.
    output : str or sequence of str
        Place of the quantity in ``data``, with ``/`` between the levels: one for all answers or one for each.

    Returns
    -------
    dict
        ``models`` has one entry for each answer: ``value``, ``stated_error`` (the sum of what the model states for its
        numerical method, for measured data that enter and for property data), ``unknown_errors`` (those of them
        without a number), warnings on ``ranges``, the ``evidence`` for this output and the ``own_assumptions``.
        ``model_spread`` lists each pair of models whose values differ by more than both stated errors together. Such
        a difference comes from the models and says nothing about the inputs. Where an error is unknown it is
        listed, and the spread may be smaller than it looks.

    Raises
    ------
    InputError
        For fewer than two answers, or for a place that holds no number.
    """
    if len(answers) < 2:
        raise InputError("A comparison needs at least two answers.", code="too_few_models", field="answers")
    places = [output] * len(answers) if isinstance(output, str) else list(output)
    rows = []
    for facts, answer, place in zip(compare_models([item["record"]["model"]["id"] for item in answers]), answers, places, strict=True):
        try:
            value = _value(answer["data"], place)
        except (KeyError, IndexError, TypeError, ValueError):
            raise InputError(f"{facts['model']} has no number at {place!r}.", code="unknown_output", field="output") from None
        record, name = answer["record"], place.rpartition("/")[2]
        statement = record["uncertainty"].get(name, record["uncertainty"]["*"])
        error, unknown = _stated_error(statement, value)
        rows.append({"model": facts["model"], "revision": record["model"]["revision"], "level": facts["level"], "output": place, "value": value,
                     "stated_error": error, "unknown_errors": unknown,
                     "ranges": [item["message"] for item in record["warnings"] if item["code"] == "outside_declared_range"],
                     "evidence": [item for item in facts["evidence"] if item["output"] in (name, "*")],
                     "own_assumptions": facts["own_assumptions"]})
    spread = []
    for first, second in combinations(rows, 2):
        difference, limit = second["value"] - first["value"], first["stated_error"] + second["stated_error"]
        if abs(difference) > limit:
            spread.append({"models": [first["model"], second["model"]], "difference": difference, "stated_errors": limit,
                           "unknown_errors": sorted({*first["unknown_errors"], *second["unknown_errors"]})})
    return {"models": rows, "model_spread": spread}
