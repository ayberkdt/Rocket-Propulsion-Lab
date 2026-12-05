"""Run traceable reference comparisons and write an auditable JSON report."""

from __future__ import annotations

import argparse
import json
import platform
import re
import sys
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from hashlib import sha256
from math import isfinite
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from rocket_propulsion.core.errors import FeatureUnavailableError

from .vv_models import MODELS

ROOT = Path(__file__).resolve().parents[1]
REFERENCE_ROOT = ROOT / "tests" / "reference_data" / "vv"
SOURCE_KINDS = {"experiment", "published_calculation", "independent_solver"}


@dataclass(frozen=True)
class Source:
    title: str
    url: str
    kind: str
    revision: str
    artifact_sha256: str


@dataclass(frozen=True)
class Metric:
    unit: str
    absolute_tolerance: float
    relative_tolerance: float
    rationale: str
    reference_uncertainty_kind: str | None = None
    reference_coverage: float | None = None


@dataclass(frozen=True)
class Case:
    identifier: str
    dataset: str
    model: str
    location: str
    inputs: dict[str, Any]
    expected: dict[str, float]
    reference_uncertainties: dict[str, float]
    metrics: dict[str, Metric]
    source: Source
    applicability: str


@dataclass(frozen=True)
class Catalog:
    cases: tuple[Case, ...]
    fixture_digests: dict[str, str]


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key {key!r}.")
        result[key] = value
    return result


def _number(value, description):
    if not isinstance(value, (float, int)) or isinstance(value, bool) or not isfinite(value):
        raise ValueError(f"{description} must be finite and numeric.")
    return float(value)


def _finite_float(text):
    return _number(float(text), text)


def _text(value, description):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{description} requires a nonempty string.")
    return value


def _identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value):
        raise ValueError(f"Expected a stable lowercase identifier, got {value!r}.")
    return value


def _source(raw):
    source = Source(**raw)
    for key, value in raw.items():
        _text(value, key)
    parsed = urlsplit(source.url)
    if parsed.scheme != "https" or not parsed.netloc or parsed.username or parsed.password:
        raise ValueError("Sources require a public HTTPS URL.")
    if source.kind not in SOURCE_KINDS:
        raise ValueError(f"Unrecognized source kind {source.kind!r}.")
    if not re.fullmatch(r"[a-f0-9]{64}", source.artifact_sha256):
        raise ValueError("Source artifact SHA-256 is missing or invalid.")
    return source


def _metric(raw, unit, kind, applicable):
    metric = Metric(**raw)
    if metric.unit != unit:
        raise ValueError(f"Metric unit {metric.unit!r} differs from model unit {unit!r}.")
    _text(metric.rationale, "Tolerance rationale")
    atol = _number(metric.absolute_tolerance, "Absolute tolerance")
    rtol = _number(metric.relative_tolerance, "Relative tolerance")
    if min(atol, rtol) < 0 or (applicable == "acceptance" and max(atol, rtol) == 0):
        raise ValueError("Acceptance tolerances must be nonnegative and include a positive bound.")
    uncertainty, coverage = metric.reference_uncertainty_kind, metric.reference_coverage
    if kind == "experiment":
        if uncertainty not in {"standard", "expanded"}:
            raise ValueError("An experiment requires an uncertainty convention.")
        if coverage is not None and not 0 < _number(coverage, "Reported experimental coverage") <= 1:
            raise ValueError("Reference coverage must be in (0, 1].")
    elif uncertainty is not None or coverage is not None:
        raise ValueError("Measurement uncertainties belong to experimental sources.")
    return metric


def _dataset(raw):
    dataset = _identifier(raw["id"])
    model = raw["model"]
    if model not in MODELS:
        raise ValueError(f"Unknown calculation entry point {model!r}.")
    source = _source(raw["source"])
    applicability = raw["applicability"]
    if applicability not in {"acceptance", "observation"}:
        raise ValueError(f"Unknown applicability {applicability!r}.")
    units = MODELS[model].units
    if not raw["metrics"] or raw["metrics"].keys() - units.keys():
        raise ValueError("A dataset must define metrics supported by its calculation.")
    metrics = {
        name: _metric(specification, units[name], source.kind, applicability)
        for name, specification in raw["metrics"].items()
    }
    if not isinstance(raw["rows"], list) or not raw["rows"]:
        raise ValueError("A dataset must have at least one reference row.")
    cases = []
    for row in raw["rows"]:
        row_id = _identifier(row["id"])
        if not isinstance(row["inputs"], dict) or not row["inputs"]:
            raise ValueError(f"{row_id}: model inputs must be a nonempty object.")
        if row["expected"].keys() != metrics.keys():
            raise ValueError(f"{row_id}: reference fields must exactly match the declared metrics.")
        expected = {name: _number(value, name) for name, value in row["expected"].items()}
        uncertainties = {
            name: _number(value, "Reference uncertainty")
            for name, value in row.get("reference_uncertainties", {}).items()
        }
        if source.kind == "experiment":
            if uncertainties.keys() != metrics.keys() or any(
                value <= 0 for value in uncertainties.values()
            ):
                raise ValueError(f"{row_id}: every experimental quantity needs a positive uncertainty.")
        elif uncertainties:
            raise ValueError(f"{row_id}: measurement uncertainties require an experiment.")
        for name, value in expected.items():
            limit = _limit(value, metrics[name])
            if applicability == "acceptance" and (not isfinite(limit) or limit <= 0):
                raise ValueError(f"{row_id}: {name} needs a positive finite acceptance limit.")
        cases.append(Case(
            identifier=f"{dataset}-{row_id}",
            dataset=dataset,
            model=model,
            location=_text(row["location"], "Reference locator"),
            inputs=row["inputs"],
            expected=expected,
            reference_uncertainties=uncertainties,
            metrics=metrics,
            source=source,
            applicability=applicability,
        ))
    return dataset, cases


def load_catalog(directory: Path = REFERENCE_ROOT) -> Catalog:
    """Read pinned reference data and reject invalid or ambiguous fixtures."""
    digests = {}
    cases = []
    seen_datasets = set()
    seen_cases = set()
    for path in sorted(directory.glob("*.json")):
        data = path.read_bytes()
        digests[path.name] = sha256(data).hexdigest()
        try:
            fixture = json.loads(
                data, object_pairs_hook=_unique_object,
                parse_float=_finite_float, parse_constant=_finite_float,
            )
            if type(fixture["schema_version"]) is not int or fixture["schema_version"] != 1:
                raise ValueError("Unsupported fixture schema.")
            if not isinstance(fixture["datasets"], list) or not fixture["datasets"]:
                raise ValueError("Fixture needs at least one dataset.")
            for definition in fixture["datasets"]:
                dataset, rows = _dataset(definition)
                if dataset in seen_datasets:
                    raise ValueError(f"Duplicate dataset {dataset!r}.")
                seen_datasets.add(dataset)
                for case in rows:
                    if case.identifier in seen_cases:
                        raise ValueError(f"Duplicate case {case.identifier!r}.")
                    seen_cases.add(case.identifier)
                    cases.append(case)
        except (KeyError, AttributeError, TypeError, ValueError, OverflowError) as error:
            raise ValueError(f"{path.name}: {error}") from error
    if not cases:
        raise ValueError(f"No reference cases found in {directory}.")
    return Catalog(tuple(cases), digests)


def _limit(reference, metric):
    return metric.absolute_tolerance + metric.relative_tolerance * abs(reference)


def _comparison(actual, reference, metric, applicability, uncertainty):
    value = _number(actual, "Model output")
    error = value - reference
    if not isfinite(error):
        raise ValueError("Model/reference difference exceeds the report range.")
    limit = _limit(reference, metric) if applicability == "acceptance" else None
    ratio = abs(error) / limit if limit is not None else None
    relative_error = None if reference == 0 else error / abs(reference)
    if ratio is not None and not isfinite(ratio):
        raise ValueError("Normalized model/reference difference exceeds the report range.")
    return {
        "unit": metric.unit,
        "expected": reference,
        "actual": value,
        "signed_error": error,
        "absolute_error": abs(error),
        "relative_error": relative_error if relative_error is None or isfinite(relative_error) else None,
        "acceptance_limit": limit,
        "normalized_error": ratio,
        "reference_uncertainty": uncertainty,
        "reference_uncertainty_kind": metric.reference_uncertainty_kind,
        "reference_coverage": metric.reference_coverage,
        "tolerance_rationale": metric.rationale,
        "passed": None if limit is None else abs(error) <= limit,
    }


def evaluate_case(case: Case) -> dict:
    """Evaluate one physical reference row with separate errors and uncertainty."""
    model = MODELS[case.model]
    record = {
        "id": case.identifier,
        "model": case.model,
        "dataset": case.dataset,
        "source": asdict(case.source),
        "location": case.location,
        "applicability": case.applicability,
        "inputs": case.inputs,
        "provider": model.provider,
        "metrics": {},
    }
    try:
        actual = model.calculate(**case.inputs)
        if model.provider is not None:
            record["provider_version"] = _text(actual["provider_version"], "Provider version")
        record["metrics"] = {
            name: _comparison(
                actual[name], expected, case.metrics[name], case.applicability,
                case.reference_uncertainties.get(name),
            )
            for name, expected in case.expected.items()
        }
    except FeatureUnavailableError as error:
        status = "skipped" if model.provider is not None else "error"
        return record | {"status": status, "detail": str(error)}
    except Exception as error:  # noqa: BLE001 - preserve the other reference rows in the report
        return record | {"status": "error", "detail": f"{type(error).__name__}: {error}"}
    if case.applicability == "observation":
        status = "observed"
    else:
        status = "pass" if all(item["passed"] for item in record["metrics"].values()) else "fail"
    return record | {"status": status}


def _implementation_digest():
    files = list((ROOT / "src").rglob("*.py"))
    files += list((ROOT / "src").rglob("*.json"))
    files += sorted((ROOT / "scripts").glob("vv*.py"))
    digest = sha256()
    for path in sorted(files):
        digest.update(path.relative_to(ROOT).as_posix().encode())
        digest.update(b"\0")
        digest.update(sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def make_report(catalog: Catalog, *, require_external: bool = False) -> dict:
    results = [evaluate_case(case) for case in catalog.cases]
    totals = Counter(result["status"] for result in results)
    required_skips = [
        result["id"] for result in results
        if result["status"] == "skipped" and require_external
    ]
    external_acceptance_cases = sum(
        result["provider"] is not None and result["applicability"] == "acceptance"
        for result in results
    )
    gate_errors = []
    if not (totals["pass"] or totals["fail"]):
        gate_errors.append("No acceptance case was evaluated.")
    if require_external and not external_acceptance_cases:
        gate_errors.append("The catalog contains no external acceptance cases.")
    source_counts: dict[str, Counter] = {}
    for result in results:
        source_counts.setdefault(result["source"]["kind"], Counter())[result["status"]] += 1
    return {
        "schema_version": 1,
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "implementation_sha256": _implementation_digest(),
        "fixture_sha256": catalog.fixture_digests,
        "require_external": require_external,
        "gate_passed": not (totals["error"] or totals["fail"] or required_skips or gate_errors),
        "gate_errors": gate_errors,
        "required_skips": required_skips,
        "counts": dict(totals),
        "counts_by_source_kind": {kind: dict(counts) for kind, counts in source_counts.items()},
        "comparison_count": sum(len(row["metrics"]) for row in results),
        "cases": results,
    }


def format_summary(report: dict) -> str:
    counts = Counter(record["status"] for record in report["cases"])
    acceptance_count = counts["pass"] + counts["fail"]
    if not report["gate_passed"]:
        verdict = "Reference gate failed. See the case outcomes and diagnostics below."
    elif acceptance_count:
        verdict = "Reference gate passed for the evaluated acceptance cases."
    else:
        verdict = "No acceptance case was evaluated."
    rows = [
        "# Engineering reference verification",
        "",
        verdict,
        "",
        f"Evidence recorded at `{report['generated_at_utc']}`.",
        f"The acceptance count is **{acceptance_count}** ({counts['pass']} passed, {counts['fail']} failed).",
        f"The observation count is **{counts['observed']}**. These cases report discrepancies without an acceptance verdict.",
        f"Skipped cases ({counts['skipped']}) and calculation errors ({counts['error']}) are listed below when present.",
        "",
        "| Dataset | Passed | Failed | Error | Skipped | Observed | Worst error / tolerance |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    datasets: dict[str, list[dict]] = {}
    for record in report["cases"]:
        datasets.setdefault(record["dataset"], []).append(record)
    for name, records in datasets.items():
        dataset_counts = Counter(record["status"] for record in records)
        ratios = [
            metric["normalized_error"]
            for record in records for metric in record["metrics"].values()
            if metric["normalized_error"] is not None
        ]
        worst = f"{max(ratios):.4g}" if ratios else "-"
        rows.append(
            f"| {name} | {dataset_counts['pass']} | {dataset_counts['fail']} | {dataset_counts['error']} | "
            f"{dataset_counts['skipped']} | {dataset_counts['observed']} | {worst} |"
        )
    rows += ["", f"The run executed {report['comparison_count']} numerical comparisons.", ""]
    observations = (
        (abs(metric["relative_error"]), record["id"], name)
        for record in report["cases"] if record["status"] == "observed"
        for name, metric in record["metrics"].items()
        if metric["relative_error"] is not None
    )
    largest = max(observations, default=None)
    if largest is not None:
        error, case_id, name = largest
        rows.append(f"Largest observational relative discrepancy is {error:.2%} in `{case_id}` (`{name}`).")
        rows.append("")
    rows.extend(f"- {message}" for message in report["gate_errors"])
    for record in report["cases"]:
        if record["status"] in {"error", "skipped"}:
            rows.append(f"- {record['id']} ({record['status']}): {record['detail']}")
        elif record["status"] == "fail":
            failed = [name for name, metric in record["metrics"].items() if not metric["passed"]]
            rows.append(f"- {record['id']} failed {', '.join(failed)}.")
    return "\n".join(rows).rstrip("\n") + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", type=Path, help="Write the complete numerical evidence.")
    parser.add_argument("--markdown", type=Path, help="Write the dataset summary.")
    parser.add_argument("--require-external", action="store_true",
                        help="Require external acceptance cases and fail on external skips.")
    args = parser.parse_args()
    try:
        report = make_report(load_catalog(), require_external=args.require_external)
        summary = format_summary(report)
        for path, contents in (
            (args.json, json.dumps(report, allow_nan=False, indent=2) + "\n"),
            (args.markdown, summary),
        ):
            if path is not None:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(contents, encoding="utf-8")
    except (ValueError, OSError) as error:
        print(f"Reference verification setup failed: {error}", file=sys.stderr)
        return 2
    print(summary)
    return 0 if report["gate_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
