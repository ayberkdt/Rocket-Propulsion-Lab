"""Answers of the HTTP routes, each with a record that identifies the result."""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from typing import Any

from rocket_propulsion import __version__
from rocket_propulsion.core.model_registry import Model, model_for_route, source_state
from rocket_propulsion.core.records import result_record, uncertainty_statement

from .numeric_contracts import EXACT_INTEGER_FIELDS, NUMBER_FIELDS
from .routes import calculation_metadata, run_request

__all__ = ["answer"]


def _warnings(value: Any, origin: str) -> Iterator[dict[str, Any]]:
    """Warnings anywhere in an answer, in the form of the record."""
    if not isinstance(value, Mapping):
        return
    for key, item in value.items():
        if key == "warnings" and isinstance(item, (list, tuple)):
            for entry in item:
                if isinstance(entry, Mapping) and "code" in entry:
                    yield {"code": str(entry["code"]), "origin": origin, "level": entry.get("severity", "warning"),
                           "field": entry.get("field"), "message": str(entry.get("message", ""))}
                elif isinstance(entry, str):
                    yield {"code": "model_note", "origin": origin, "level": "info", "field": None, "message": entry}
        else:
            yield from _warnings(item, origin)


def _place(data: Any, path: str) -> Any:
    """Value at a path of names and, in lists, of positions; None where there is none."""
    for name in path.split("/"):
        if isinstance(data, Mapping):
            data = data.get(name)
        elif isinstance(data, (list, tuple)) and name.isdigit() and int(name) < len(data):
            data = data[int(name)]
        else:
            return None
    return data


def _statements(described: Model, data: Any) -> dict[str, list[dict[str, Any]]]:
    """What the model knows about its error, with the numbers of this answer filled in."""
    result = {}
    for output in {"*": None, **described.uncertainty}:
        known = {}
        for source, item in ({**described.uncertainty.get("*", {}), **described.uncertainty.get(output, {})}).items():
            item = dict(item)
            if "from" in item:
                path = item.pop("from")
                value = _place(data, path)
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    item.update(value=value, see=path)
                else:
                    item = {"status": "unknown", "basis": f"this answer holds no {path}"}
            known[source] = item
        result[output] = uncertainty_statement(known)
    return result


def answer(path: str, payload: dict[str, Any], *, upstream: Sequence[str] = ()) -> dict[str, Any]:
    """Run one route and return the result, the description of the model and the record.

    Parameters
    ----------
    path : str
        Versioned API path, for example ``"/api/v1/nozzle"``.
    payload : dict
        Decoded JSON object. It is not changed.
    upstream : sequence of str, default ()
        Record keys of earlier results from which inputs were taken.

    Returns
    -------
    dict
        ``data``, ``meta`` and ``record``. The record is described in ``docs/RESULT_RECORDS.md``.

    Raises
    ------
    KeyError
        If the path is not registered.
    RocketPropulsionError
        Any input, domain, convergence or availability error of the route.
    """
    data, request, notes = run_request(path, payload)
    described = model_for_route(path)
    state = source_state(described.id)
    known = {item["name"] for item in described.inputs} | set(NUMBER_FIELDS[path]) | set(EXACT_INTEGER_FIELDS[path])
    notes += [{"code": "unknown_input", "origin": described.id, "level": "warning", "field": name,
               "message": f"The model has no input called {name}. It was ignored."}
              for name in request.unread if name not in known]
    return {
        "data": data,
        "meta": calculation_metadata(path),
        "record": result_record(
            model={"id": described.id, "revision": described.revision, "source_digest": state["source_digest"],
                   "package_version": __version__, "modified": state["modified"]},
            inputs=payload, defaults=request.defaults, data=state["data"], outputs=data,
            uncertainty=_statements(described, data), warnings=[*notes, *_warnings(data, described.id)],
            assumptions=described.assumptions, unread_inputs=request.unread, upstream=upstream,
            optional_packages=described.optional_packages),
    }
