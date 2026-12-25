"""Records that say what a result is and what it rests on.

A record names the model with its revision, the digests of the source files and data
sets behind it, the inputs including every default that was used, and what is known about
the error. Two records with the same key describe the same calculation. The key does
not contain the computed numbers, because their last digits depend on the machine; these
have a digest of their own, which is valid together with the environment only.

The format is ``rpl-result-record/1``. ``docs/RESULT_RECORDS.md`` describes it and
``rocket_propulsion/models/result_record.schema.json`` is its schema.

References
----------
.. [1] RFC 8785: JSON Canonicalization Scheme (JCS), IETF, 2020.
"""

from __future__ import annotations

import json
import platform
from collections.abc import Callable, Mapping, Sequence
from functools import cache
from hashlib import sha256
from importlib import metadata as packages
from math import isfinite
from pathlib import Path
from typing import Any

from .errors import InputError

__all__ = ["RECORD_SCHEMA", "UNCERTAINTY_SOURCES", "canonical_json", "contribution", "digest",
           "environment", "result_record", "text_digest", "uncertainty_statement", "with_upstream"]

RECORD_SCHEMA = "rpl-result-record/1"

UNCERTAINTY_SOURCES = ("numerical", "parameter", "measurement", "data", "model")
"""Sources of error that every statement has to name: the solution method, the inputs, the
measurement of data that enter, property data and constants, and the equations themselves."""

_STATUS = ("quantified", "unknown", "not_applicable", "not_stated_by_source")


def _number(value: float) -> str:
    """Shortest text of a finite number, written as ECMAScript and RFC 8785 do."""
    if not isfinite(value):
        raise InputError("A record holds finite numbers only.", code="non_finite_record")
    if value == 0.0:
        return "0"
    text = repr(value)
    if "e" not in text:
        return text.removesuffix(".0")
    mantissa, _, power = text.partition("e")
    sign = "-" if mantissa.startswith("-") else ""
    whole, _, fraction = mantissa.lstrip("-").partition(".")
    digits = (whole + fraction).rstrip("0") if fraction != "0" else whole
    point = int(power) + len(whole)  # the value is 0.digits times ten to this power
    if len(digits) <= point <= 21:
        return sign + digits + "0" * (point - len(digits))
    if 0 < point <= 21:
        return f"{sign}{digits[:point]}.{digits[point:]}"
    if -6 < point <= 0:
        return f"{sign}0.{'0' * -point}{digits}"
    exponent = f"e{point - 1:+d}"
    return f"{sign}{digits[0]}{'.' + digits[1:] if len(digits) > 1 else ''}{exponent}"


def _write(value: Any, put: Callable[[str], None]) -> None:
    if isinstance(value, str):
        put(json.dumps(value, ensure_ascii=False))
    elif value is None or value is True or value is False:
        put("null" if value is None else "true" if value else "false")
    elif isinstance(value, float):
        put(_number(float(value)))
    elif isinstance(value, int):
        put(str(int(value)))
    elif isinstance(value, Mapping):
        put("{")
        if not all(isinstance(key, str) for key in value):
            raise InputError("Names in a record must be text.", code="invalid_record_name")
        for index, key in enumerate(sorted(value, key=lambda name: name.encode("utf-16-be"))):
            put("," if index else "")
            put(json.dumps(key, ensure_ascii=False) + ":")
            _write(value[key], put)
        put("}")
    elif isinstance(value, (list, tuple)):
        put("[")
        for index, item in enumerate(value):
            put("," if index else "")
            _write(item, put)
        put("]")
    else:
        raise InputError(f"A record cannot hold a {type(value).__name__}.", code="invalid_record_value")


def canonical_json(value: Any) -> bytes:
    """One byte sequence for equal JSON values, whatever the order of names or the machine.

    Parameters
    ----------
    value : JSON value
        Tree of dictionaries, sequences, text, numbers, booleans and ``None``.

    Returns
    -------
    bytes
        UTF-8 text after RFC 8785 [1]_: sorted names, no spaces, shortest number text. A whole number
        has the same text as an integer and as a float. Integers beyond 2**53 keep all digits.

    Raises
    ------
    InputError
        For a number that is not finite, a name that is no text or another type.
    """
    parts: list[str] = []
    _write(value, parts.append)
    return "".join(parts).encode("utf-8")


def digest(value: Any) -> str:
    """SHA-256 of :func:`canonical_json` as 64 hexadecimal digits."""
    return sha256(canonical_json(value)).hexdigest()


def text_digest(path: Path) -> str:
    """SHA-256 of a text file, the same for the line ends of every system."""
    return sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


@cache
def _package_version(name: str) -> str | None:
    try:
        return packages.version(name)
    except packages.PackageNotFoundError:
        return None


def environment(optional: Sequence[str] = ()) -> dict[str, Any]:
    """Python, system and the versions of installed optional packages.

    Parameters
    ----------
    optional : sequence of str
        Names of packages a model may use.

    Returns
    -------
    dict
        ``python``, ``system``, ``machine`` and ``packages``.
    """
    found = {name: version for name in optional if (version := _package_version(name)) is not None}
    return {"python": platform.python_version(), "system": platform.system(), "machine": platform.machine(),
            "packages": found}


def contribution(source: str, status: str, basis: str, **details: Any) -> dict[str, Any]:
    """One source of error of one output.

    Parameters
    ----------
    source : str
        One of :data:`UNCERTAINTY_SOURCES`.
    status : {"quantified", "unknown", "not_applicable", "not_stated_by_source"}
        Whether a number exists, and why not.
    basis : str
        Where the number comes from or why there is none.
    **details
        For a number: ``form`` (``interval``, ``standard_uncertainty`` or ``difference``) with ``lower`` and
        ``upper`` or ``value``, or ``see`` with the place in the answer that holds the numbers; ``relative``
        if they are fractions of the output; ``coverage`` if a share of cases is claimed; ``evidence`` with
        files or keys.

    Returns
    -------
    dict

    Raises
    ------
    InputError
        If the source, the status or the number is missing.
    """
    if source not in UNCERTAINTY_SOURCES or status not in _STATUS or not basis:
        raise InputError("A contribution needs a source, a status and a basis.", code="invalid_contribution")
    if status == "quantified" and not (details.keys() & {"value", "see"} or {"lower", "upper"} <= details.keys()):
        raise InputError(f"The {source} contribution is called quantified and has no number.",
                         code="invalid_contribution")
    return {"source": source, "status": status, "basis": basis, **details}


def uncertainty_statement(known: Mapping[str, Mapping[str, Any]] | None = None) -> list[dict[str, Any]]:
    """All five sources in fixed order; what nobody stated is ``unknown``.

    Parameters
    ----------
    known : mapping, optional
        For each source that something is known about, the arguments of :func:`contribution` after ``source``.

    Returns
    -------
    list of dict

    Raises
    ------
    InputError
        For a name that is no source.
    """
    known = known or {}
    if unknown := set(known) - set(UNCERTAINTY_SOURCES):
        raise InputError(f"Unknown sources of error: {', '.join(sorted(unknown))}.", code="invalid_contribution")
    return [contribution(source, **known[source]) if source in known
            else contribution(source, "unknown", "the request states no uncertainty of its inputs" if source == "parameter"
                              else "no statement exists") for source in UNCERTAINTY_SOURCES]


def _record_key(model: Mapping[str, Any], input_digest: str, data: Sequence[Mapping[str, str]], upstream: Sequence[str]) -> str:
    return digest({"schema": RECORD_SCHEMA, "model": {name: model[name] for name in ("id", "revision", "source_digest")},
                   "input_digest": input_digest, "data": [dict(item) for item in data], "upstream": list(upstream)})


def with_upstream(record: Mapping[str, Any], upstream: Sequence[str]) -> dict[str, Any]:
    """The same calculation behind other results: its record with their keys, and the record key that follows.

    Parameters
    ----------
    record : mapping
        From :func:`result_record`.
    upstream : sequence of str
        Record keys of the results from which inputs were taken.

    Returns
    -------
    dict
    """
    return {**record, "upstream": list(upstream),
            "record_key": _record_key(record["model"], record["input_digest"], record["data"], upstream)}


def result_record(*, model: Mapping[str, Any], inputs: Mapping[str, Any], defaults: Mapping[str, Any],
                  data: Sequence[Mapping[str, str]], outputs: Any,
                  uncertainty: Mapping[str, Sequence[Mapping[str, Any]]],
                  warnings: Sequence[Mapping[str, Any]] = (), assumptions: Mapping[str, str] | None = None,
                  unread_inputs: Sequence[str] = (), upstream: Sequence[str] = (),
                  optional_packages: Sequence[str] = ()) -> dict[str, Any]:
    """Assemble the record of one result.

    Parameters
    ----------
    model : mapping
        ``id``, ``revision``, ``source_digest``, ``package_version`` and ``modified``.
    inputs, defaults : mapping
        What the caller supplied and what the model filled in.
    data : sequence of mapping
        ``id`` and ``sha256`` of every data set the model reads.
    outputs : JSON value
        The computed result.
    uncertainty : mapping
        Output name to the list of :func:`uncertainty_statement`; ``"*"`` stands for all others.
    warnings, assumptions, unread_inputs, upstream, optional_packages
        Warnings of the result, assumptions by code, supplied names that the model did not read, record keys
        of the results used as inputs, and packages whose version matters.

    Returns
    -------
    dict
        JSON-ready record. ``record_key`` identifies the calculation, not its numbers.
    """
    effective = {**defaults, **{key: value for key, value in inputs.items()
                                if not (value in (None, "") and key in defaults)}}
    input_digest, sources = digest(effective), [dict(item) for item in data]
    return {
        "schema": RECORD_SCHEMA, "record_key": _record_key(model, input_digest, sources, upstream), "model": dict(model),
        "inputs": dict(inputs), "defaults": dict(defaults), "unread_inputs": list(unread_inputs), "input_digest": input_digest,
        "data": sources, "upstream": list(upstream), "output_digest": digest(outputs),
        "uncertainty": {name: [dict(item) for item in items] for name, items in uncertainty.items()},
        "warnings": [dict(item) for item in warnings], "assumptions": dict(assumptions or {}),
        "environment": environment(optional_packages),
    }
