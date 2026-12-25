"""Repeat an earlier calculation from its record.

    python -m scripts.replay answer.json
    python -m scripts.replay answer.json --provenance origin.jsonld

The file holds an answer of a route (``data`` and ``record``), a record alone or a workspace. The script reads from the
record which source files the model had. If they are still the same, it calculates here. Otherwise it looks for the commit
of the repository that has them and calculates with the library of that commit, in a temporary worktree. Then it compares:
the key of the calculation, the digest of the numbers, and the numbers themselves if the file holds them.

With ``--provenance`` nothing is repeated. The script writes where the numbers of the file come from, in the terms of W3C PROV.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from rocket_propulsion.core.equality import ROUNDING_LIMIT, differences
from rocket_propulsion.core.model_registry import source_state
from rocket_propulsion.core.provenance import provenance
from rocket_propulsion.core.records import with_upstream

ROOT = Path(__file__).resolve().parents[1]
LOCK = "src/rocket_propulsion/models/sources.lock.json"
#: Runs with the library of any commit that writes records.
PROGRAM = ("import json, sys; from rocket_propulsion.api.answers import answer; from rocket_propulsion.core.model_registry import model; "
           "record = json.load(sys.stdin); json.dump(answer(model(record['model']['id']).routes[0], record['inputs'], "
           "upstream=record['upstream']), sys.stdout)")


def git(*arguments: str, repository: Path) -> str:
    return subprocess.run(["git", *arguments], cwd=repository, capture_output=True, text=True, check=True, encoding="utf-8").stdout


def commit_of(record: Mapping[str, Any], repository: Path = ROOT) -> str | None:
    """Newest commit of any branch whose files behind the model are those of the record, None if there is none."""
    model = record["model"]
    for commit in git("log", "--all", "--format=%H", "--", LOCK, repository=repository).split():
        entry = json.loads(git("show", f"{commit}:{LOCK}", repository=repository))["models"].get(model["id"])
        if entry and entry["digest"] == model["source_digest"]:
            return commit
    return None


def calculate(record: Mapping[str, Any], source: Path) -> dict[str, Any]:
    """The same request to the library in ``source``."""
    done = subprocess.run([sys.executable, "-I", "-c", f"import sys; sys.path.insert(0, {str(source)!r}); {PROGRAM}"],
                          input=json.dumps(record), capture_output=True, text=True, check=False, encoding="utf-8")
    if done.returncode:
        raise RuntimeError(done.stderr.strip().splitlines()[-1])
    return json.loads(done.stdout)


def replay(record: Mapping[str, Any], data: Any = None, repository: Path = ROOT) -> dict[str, Any]:
    """Repeat one calculation.

    Parameters
    ----------
    record : mapping
        Record of the calculation.
    data : JSON value, optional
        Its numbers, for a comparison when their digest differs.
    repository : Path, optional
        Clone of the repository with its history.

    Returns
    -------
    dict
        ``outcome`` (``changed_record``, ``no_source``, ``other_calculation``, ``bitwise``, ``rounding``, ``different`` or
        ``digest_differs``), ``commit`` (None for the library as it is), ``largest_difference`` and ``environment``.
    """
    found: dict[str, Any] = {"model": record["model"]["id"], "revision": record["model"]["revision"], "commit": None}
    if with_upstream(record, record["upstream"])["record_key"] != record["record_key"]:
        return {**found, "outcome": "changed_record"}
    if source_state(record["model"]["id"])["source_digest"] == record["model"]["source_digest"] and repository == ROOT:
        again = calculate(record, repository / "src")
    elif (commit := commit_of(record, repository)) is None:
        return {**found, "outcome": "no_source"}
    else:
        found["commit"] = commit
        with tempfile.TemporaryDirectory() as folder:
            tree = Path(folder) / "library"
            git("worktree", "add", "--detach", str(tree), commit, repository=repository)
            try:
                again = calculate(record, tree / "src")
            finally:
                git("worktree", "remove", "--force", str(tree), repository=repository)
    found["environment"] = {name: [record["environment"][name], again["record"]["environment"][name]] for name in ("python", "system", "machine")
                            if record["environment"][name] != again["record"]["environment"][name]}
    if again["record"]["record_key"] != record["record_key"]:
        return {**found, "outcome": "other_calculation"}
    if again["record"]["output_digest"] == record["output_digest"]:
        return {**found, "outcome": "bitwise", "largest_difference": 0.0}
    if data is None:
        return {**found, "outcome": "digest_differs"}
    largest = max((item.relative for item in differences(data, again["data"], "physical", tolerance=1e-17)), default=0.0)
    return {**found, "outcome": "rounding" if largest <= ROUNDING_LIMIT else "different", "largest_difference": largest}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", type=Path)
    parser.add_argument("--provenance", type=Path, metavar="FILE", help="write the origin of the numbers to a file and repeat nothing")
    chosen = parser.parse_args()
    content = json.loads(chosen.file.read_text("utf-8"))
    items = content.get("cases") or [content if "record" in content else {"record": content}]
    if chosen.provenance:
        document = provenance(item["record"] for item in items if item.get("record"))
        chosen.provenance.write_text(json.dumps(document, indent=1, ensure_ascii=False) + "\n", "utf-8")
        return 0 if document["@graph"] else 1
    outcomes = [replay(item["record"], item.get("data")) for item in items if item.get("record")]
    print(json.dumps(outcomes, indent=1, ensure_ascii=False))
    return 0 if outcomes and all(item["outcome"] in ("bitwise", "rounding") for item in outcomes) else 1


if __name__ == "__main__":
    raise SystemExit(main())
