"""Comparisons with measurements that are declared before they are calculated.

A case is a folder with

``declaration.json``
    what is compared, with which model, which values are fitted and which are predicted, how
    large the errors of the measurement are, how the outcome is judged, and what was known
    about the outcome before;
``data/``
    the measured values as the source prints them, in its units;
``comparison.py``
    ``compare(declaration, data)``, which turns both into :class:`Row` objects, and for a case that takes minutes
    ``sample(declaration, data)``, which does the same for some of them;
``result.json``
    the outcome, with the digests of declaration and data;
``REPORT.md``
    what it means.

The declaration is committed before the calculation. :func:`run` refuses to calculate from a
declaration that git does not know, and :func:`problems` finds a declaration, a data file or a
result that was changed afterwards. A changed declaration needs a reason and a new calculation;
the outcome before the change stays in the history of the result.
"""

from __future__ import annotations

import datetime
import importlib
import json
import math
import platform
import statistics
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from rocket_propulsion import __version__
from rocket_propulsion.core import model_registry
from rocket_propulsion.core.equality import Difference, differences
from rocket_propulsion.core.records import digest, text_digest

FOLDER = Path(__file__).resolve().parent
ROOT = FOLDER.parent
REQUIRED = ("schema", "id", "title", "revision", "declared_on", "source", "data", "models", "quantities", "splits",
            "unknown_inputs", "numerical_error", "judgement", "known_before")
#: Significant digits of stored values, and the relative difference up to which a repeated value is the same.
DIGITS, REPEAT = 10, 1e-8
#: Numbers of a row or a summary that are a fraction of the measured value. They are as accurate as numbers of the size one.
FRACTIONS = ("relative_difference", "beyond_band", "model_error_at_least", "least_model_error")


class ProtocolError(Exception):
    """A rule of the protocol does not hold."""


@dataclass(frozen=True, slots=True)
class Row:
    """One measured value and the value computed for it.

    ``uncertainty`` holds the smallest and the largest half-width that the source allows for this
    value, in its unit, or None where the source states none. ``band`` is the range of the computed
    value over the inputs that nobody knows. ``scale`` is what a difference is related to; by default
    the measured value, which is of no use for a quantity that passes through zero.
    """

    quantity: str
    condition: Mapping[str, Any]
    measured: float
    computed: float
    uncertainty: tuple[float, float] | None = None
    band: tuple[float, float] | None = None
    numerical_error: float = 0.0
    role: Literal["predicted", "fitted"] = "predicted"
    split: str = "all"
    note: str | None = None
    scale: float | None = None


@dataclass(frozen=True, slots=True)
class Check:
    """A test of the data themselves, such as a relation between two printed columns."""

    name: str
    passed: bool
    found: str


@dataclass(frozen=True, slots=True)
class Comparison:
    """What ``compare`` returns: rows, checks of the data and further numbers for the report.

    ``repeat`` is the relative difference up to which a computed value counts as the same when it is calculated again.
    """

    rows: Sequence[Row]
    checks: Sequence[Check] = ()
    extra: Mapping[str, Any] = field(default_factory=dict)
    repeat: float = REPEAT


def judge(row: Row) -> dict[str, Any]:
    """Outcome of one row.

    The measured value lies within ``measured +- u`` and the computed one within its band, widened
    by the numerical error. *consistent*: the ranges meet even with the smallest ``u`` that the
    source allows. *model_error*: they do not meet with the largest one; the distance that remains is
    the least error of the model. *not_decidable*: anything between, and every row whose source
    states no uncertainty.
    """
    low, high = row.band or (row.computed, row.computed)
    low, high = low - row.numerical_error, high + row.numerical_error
    gap = max(low - row.measured, row.measured - high, 0.0)
    scale = abs(row.measured) if row.scale is None else row.scale
    answer: dict[str, Any] = {"relative_difference": (row.computed - row.measured) / scale,
                              "beyond_band": gap / scale}
    if row.role == "fitted":
        return {**answer, "outcome": "fitted"}
    if row.uncertainty is None:
        return {**answer, "outcome": "not_decidable"}
    smallest, largest = row.uncertainty
    if gap <= smallest:
        return {**answer, "outcome": "consistent"}
    if gap > largest:
        return {**answer, "outcome": "model_error", "model_error_at_least": (gap - largest) / scale}
    return {**answer, "outcome": "not_decidable"}


def cases() -> list[str]:
    """Names of all cases."""
    return sorted(path.parent.name for path in FOLDER.glob("*/declaration.json"))


def _folder(case: str, folder: Path | None) -> Path:
    return folder if folder is not None else FOLDER / case


def declaration(case: str, folder: Path | None = None) -> dict[str, Any]:
    """The declaration of a case; refuses an incomplete one."""
    text = json.loads((_folder(case, folder) / "declaration.json").read_text("utf-8"))
    missing = [name for name in REQUIRED if name not in text]
    for quantity in text.get("quantities", ()):
        missing += [f"{quantity.get('name')}/{name}" for name in ("name", "unit", "model", "measurement_uncertainty")
                    if name not in quantity]
        stated = quantity.get("measurement_uncertainty", {})
        if stated.get("status") not in ("stated", "not_stated") or not stated.get("statement"):
            missing.append(f"{quantity.get('name')}/measurement_uncertainty")
    missing += [f"a model named {item['id']}" for item in text.get("models", ())
                if item["id"] not in model_registry.model_ids()]
    if missing:
        raise ProtocolError(f"{case}: the declaration lacks {', '.join(missing)}.")
    return text


def _data(case: str, folder: Path) -> dict[str, Any]:
    return {name: json.loads((folder / name).read_text("utf-8")) for name in declaration(case, folder)["data"]}


def _git(*arguments: str) -> str | None:
    """Answer of git, or None without git or without a repository."""
    try:
        found = subprocess.run(["git", *arguments], cwd=ROOT, capture_output=True, text=True, check=False)
    except OSError:
        return None
    return found.stdout.strip() if found.returncode == 0 else None


def compare(case: str, folder: Path | None = None) -> Comparison:
    """Calculate a case without storing anything."""
    where = _folder(case, folder)
    module = importlib.import_module(f"validation.{case}.comparison")
    return module.compare(declaration(case, where), _data(case, where))


def _summary(rows: Sequence[Row]) -> list[dict[str, Any]]:
    """Counts and spread per quantity, group and split."""
    keys: dict[tuple[str, str, str, str], list[Row]] = {}
    for row in rows:
        keys.setdefault((row.quantity, str(row.condition.get("model", "")), str(row.condition.get("group", "")),
                         row.split), []).append(row)
    summary = []
    for (quantity, model, group, split), members in keys.items():
        found = [judge(row) for row in members]
        outcomes = [item["outcome"] for item in found]
        relative = sorted(item["relative_difference"] for item in found)
        least = [item["model_error_at_least"] for item in found if "model_error_at_least" in item]
        summary.append({
            "quantity": quantity, **({"model": model} if model else {}), **({"group": group} if group else {}),
            "split": split, "points": len(members),
            **{name: outcomes.count(name) for name in ("consistent", "model_error", "not_decidable", "fitted")
               if name in outcomes},
            "relative_difference": {"smallest": relative[0], "median": statistics.median(relative),
                                    "largest": relative[-1]},
            **({"largest_least_model_error": max(least)} if least else {})})
    return summary


def _short(value: Any) -> Any:
    """A nested answer with ten digits of every float."""
    if isinstance(value, dict):
        return {key: _short(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_short(item) for item in value]
    return float(f"{value:.{DIGITS}g}") if isinstance(value, float) else value


def _plain(row: Row) -> dict[str, Any]:
    answer: dict[str, Any] = {"quantity": row.quantity, "condition": dict(row.condition), "measured": row.measured,
                              "computed": row.computed}
    if row.uncertainty is not None:
        answer["uncertainty"] = list(row.uncertainty)
    if row.band is not None:
        answer["band"] = list(row.band)
    if row.numerical_error:
        answer["numerical_error"] = row.numerical_error
    if row.split != "all":
        answer["split"] = row.split
    if row.scale is not None:
        answer["scale"] = row.scale
    if row.note:
        answer["note"] = row.note
    return _short({**answer, **judge(row)})


def _content(found: Comparison) -> dict[str, Any]:
    return {"checks": [{"name": c.name, "passed": c.passed, "found": c.found} for c in found.checks],
            "summary": _short(_summary(found.rows)), "extra": _short(dict(found.extra)), "rows": [_plain(row) for row in found.rows]}


def write(path: Path, result: Mapping[str, Any]) -> None:
    """JSON with one row in a line, so that a change of one value is one line of a difference."""
    head = json.dumps({key: value for key, value in result.items() if key != "rows"}, indent=1, ensure_ascii=False)
    rows = ",\n".join("  " + json.dumps(row, ensure_ascii=False) for row in result["rows"])
    path.write_text(f'{head[:-2]},\n "rows": [\n{rows}\n ]\n}}\n', encoding="utf-8", newline="\n")


def run(case: str, *, reason: str | None = None, folder: Path | None = None, commit: str | None = None) -> dict[str, Any]:
    """Calculate a case and store the result.

    The first calculation needs no reason. Every later one that changes the declaration, the data
    or a computed value does, and the summary before it goes into the history.
    ``commit`` replaces the question to git and is meant for tests.
    """
    where = _folder(case, folder)
    text = declaration(case, where)
    declared = commit
    if declared is None:
        names = ["declaration.json", *text["data"]]
        if _git("status", "--porcelain", "--", *(str(where / name) for name in names)) != "":
            raise ProtocolError(f"{case}: commit the declaration and the data before the calculation.")
        declared = _git("log", "-1", "--format=%H", "--", str(where / "declaration.json"))
        if not declared:
            raise ProtocolError(f"{case}: git does not know the declaration.")
    found = compare(case, where)
    result = {
        "case": case,
        "declaration": {"revision": text["revision"], "sha256": digest(text), "commit": declared},
        "data": {name: text_digest(where / name) for name in text["data"]},
        "calculated": {"on": datetime.date.today().isoformat(), "library": __version__,
                       "models": {item["id"]: model_registry.model(item["id"]).revision for item in text["models"]},
                       "python": platform.python_version(), "system": platform.system()},
        "history": [], **_content(found)}
    path = where / "result.json"
    if path.exists():
        before = json.loads(path.read_text("utf-8"))
        changed = [name for name in ("declaration", "data") if before[name] != result[name]]
        if _moved(before["rows"], result["rows"], found.repeat):
            changed.append("computed values")
        result["history"] = before["history"]
        if changed:
            if not reason:
                raise ProtocolError(f"{case}: {' and '.join(changed)} changed since the calculation of "
                                    f"{before['calculated']['on']}. State the reason.")
            result["history"] = [*before["history"], {
                "reason": reason, "changed": changed, "declaration": before["declaration"],
                "calculated": before["calculated"], "summary": before["summary"]}]
        else:
            result["calculated"] = before["calculated"]
    write(path, result)
    return result


def _moved(stored: Any, new: Any, repeat: float) -> list[Difference]:
    """Where numbers calculated again are not the stored ones."""
    return [item for item in differences(stored, json.loads(json.dumps(new)), "physical", tolerance=repeat, floor=1e-6)
            if not (item.relative < math.inf and any(name in item.path for name in FRACTIONS)
                    and abs(item.first - item.second) <= repeat)]  # type: ignore[operator]


def _sampled(case: str, where: Path, stored: Mapping[str, Any]) -> list[str] | None:
    """Rows of ``sample`` against the stored rows of the same name; None if the case has none."""
    module = importlib.import_module(f"validation.{case}.comparison")
    if not hasattr(module, "sample"):
        return None
    found = module.sample(declaration(case, where), _data(case, where))

    def name(row: Mapping[str, Any]) -> str:
        return json.dumps([row["quantity"], row["condition"], row.get("split")], sort_keys=True)

    known = {name(row): row for row in stored["rows"]}
    rows = json.loads(json.dumps([_plain(row) for row in found.rows]))
    if not rows:
        return [f"{case}: the sample is empty."]
    missing = [row for row in rows if name(row) not in known]
    if missing:
        return [f"{case}: the result lacks the row {name(missing[0])}."]
    moved = _moved([known[name(row)] for row in rows], rows, found.repeat)
    first = moved[0] if moved else None
    return [] if first is None else [f"{case}: rows give other values now, first at {first.path}: {first.first} became {first.second}."]


def problems(case: str, folder: Path | None = None, *, recalculate: bool = True, complete: bool = False) -> list[str]:
    """Everything that breaks the protocol in a stored case; an empty list if nothing does.

    A case with a ``sample`` is calculated again in part, unless it is asked for ``complete``.
    """
    where = _folder(case, folder)
    text = declaration(case, where)
    path = where / "result.json"
    if not path.exists():
        return [f"{case}: declared, not calculated."]
    stored, found = json.loads(path.read_text("utf-8")), []
    if stored["declaration"]["sha256"] != digest(text):
        found.append(f"{case}: the declaration changed after the calculation.")
    for name in text["data"]:
        if stored["data"].get(name) != text_digest(where / name):
            found.append(f"{case}: {name} changed after the calculation.")
    part = _sampled(case, where, stored) if recalculate and not complete and not found else None
    found += part or []
    if recalculate and part is None and not found:
        again = compare(case, where)
        new = _content(again)
        for part in ("checks", "summary", "extra", "rows"):
            moved = _moved(stored[part], new[part], again.repeat)
            if moved:
                found.append(f"{case}: {part} give other values now, first at {moved[0].path}: "
                             f"{moved[0].first} became {moved[0].second}.")
    found += [f"{case}: check '{check['name']}' failed." for check in stored["checks"] if not check["passed"]]
    return found


def order(case: str) -> str | None:
    """What is wrong with the order of declaration and calculation in the history of git.

    Every revision of a declaration must be committed before the first result that belongs to it. None if that
    holds, or if this copy of the repository cannot tell (:func:`order_is_known`).
    """
    if not order_is_known(case):
        return None
    path = f"validation/{case}/result.json"
    first: dict[str, tuple[str, str]] = {}
    for commit in (_git("log", "--reverse", "--format=%H", "--", path) or "").split():
        text = _git("show", f"{commit}:{path}")
        if text:
            declared = json.loads(text)["declaration"]
            first.setdefault(declared["commit"], (commit, declared["sha256"]))
    for declared_in, (commit, sha) in first.items():
        if not _known(declared_in):
            continue
        if declared_in == commit or _git("merge-base", "--is-ancestor", declared_in, commit) is None:
            return f"{case}: the declaration was not committed before the first result."
        text = _git("show", f"{declared_in}:validation/{case}/declaration.json")
        if text is None or digest(json.loads(text)) != sha:
            return f"{case}: the committed declaration is not the one that was calculated."
    return None


def _known(commit: str) -> bool:
    """Whether this copy of the repository contains a commit."""
    return _git("cat-file", "-e", f"{commit}^{{commit}}") is not None


def order_is_known(case: str) -> bool:
    """Whether this copy of the repository contains the commit of the declaration."""
    path = FOLDER / case / "result.json"
    if not path.exists():
        return False
    return _known(json.loads(path.read_text("utf-8"))["declaration"]["commit"])
