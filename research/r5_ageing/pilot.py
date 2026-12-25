"""Pilot for R-5: draw ten packages, run the examples of their documentation, sort what comes out.

    PYTHONPATH=src python -m research.r5_ageing.pilot run --folder NEW_FOLDER
    PYTHONPATH=src python -m research.r5_ageing.pilot summary

The run needs PyPI, GitHub and ``uv``, takes about 20 minutes, and executes code of the drawn packages; use a container and
a user without rights. The examples get no network: their requests go to a port where nobody answers.
``result.json`` keeps the packages, their versions and the outcome of each claim. A later run draws the same packages as
long as PyPI offers the same archives, but tests what is current then.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import random
import re
import shutil
import subprocess
import tarfile
import urllib.error
import urllib.request
import zipfile
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
RESULT = HERE / "result.json"
LIST = "https://raw.githubusercontent.com/hugovk/top-pypi-packages/main/top-pypi-packages.min.json"
SEED, PACKAGES, LARGEST_BYTES, CLAIMS, BEFORE = 20261224, 10, 50_000_000, 60, "2023-12-24"
FIELDS = ("Physics", "Chemistry", "Astronomy", "Atmospheric Science", "Hydrology")
NUMBER = re.compile(r"(?<![\w.])[-+]?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?(?![\w])")
#: A decimal number, but neither a version (1.2.3) nor an address.
DECIMAL = re.compile(r"(?<![\w.])[-+]?\d*\.\d+(?![\w]*\.\d)")
VERSION = re.compile(r"\b\d+(?:\.\d+){2,}\b")
NETWORK = re.compile(r"URLError|HTTPError|ConnectionError|ProxyError|MaxRetryError|Temporary failure|getaddrinfo|Network is unreachable|"
                     r"urlopen|SSLError|ConnectTimeout|403 Forbidden|407 |RemoteDisconnected|socket.timeout", re.IGNORECASE)


# -------------------------------------------------------------------- numbers
def numbers(text: str) -> list[tuple[float, float]]:
    """Numbers of a printed text with one unit of their last digit."""
    found = []
    for match in NUMBER.finditer(VERSION.sub(" ", text.replace(",", " "))):
        written = match.group()
        digits, _, power = written.lower().partition("e")
        places = len(digits.partition(".")[2])
        found.append((float(written), 10.0 ** (int(power or 0) - places)))
    return found


def compare(want: str, got: str) -> str:
    """Outcome of an example that ran."""
    if " ".join(want.split()) == " ".join(got.split()):
        return "same text"
    expected, printed = numbers(want.replace("...", " ")), numbers(got)
    if "..." in want and len(printed) >= len(expected) > 0:  # the authors left something out: look for the numbers in their order
        place = 0
        for value, _ in printed:
            if place < len(expected) and abs(value - expected[place][0]) <= 1.0001 * expected[place][1]:
                place += 1
        return "same numbers" if place == len(expected) else "other numbers"
    if len(expected) != len(printed):
        return "other shape"
    near = all(abs(b - a) <= 1.0001 * unit or (math.isnan(a) and math.isnan(b)) for (a, unit), (b, _) in zip(expected, printed, strict=True))
    return "same numbers" if near else "other numbers"


def judge(rows: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Outcome of each claim of one file."""
    found, offline = [], False
    first: dict[str, Any] | None = None
    for row in rows:
        problem = row.get("error")
        needs_network = bool(problem and (NETWORK.search(" ".join(problem)) or "://" in row.get("source", "")))
        offline = offline or needs_network
        if problem and first is None:
            first = {"line": row["line"], "kind": problem[0], "message": problem[1], "source": row.get("source", "")[:160]}
        if not DECIMAL.search(row["want"]) or "Traceback (most recent call last)" in row["want"]:
            continue
        if row.get("skipped"):
            outcome, kind = "skipped by the authors", ""
        elif needs_network or (offline and problem and problem[0] == "NameError"):
            outcome, kind = "not decidable here", ""
        elif problem:
            outcome, kind = "error", problem[0]
        else:
            outcome, kind = compare(row["want"], row["got"]), ""
        found.append({"line": row["line"], "outcome": outcome,
                      **({"kind": kind, "message": problem[1], "first_failure_of_the_file": first} if kind and problem else {}),
                      **({"want": row["want"].strip()[:160], "got": row.get("got", "").strip()[:160]} if outcome.startswith("other") else {})})
    return found


# ------------------------------------------------------------------- packages
def fetch(address: str, limit: int = LARGEST_BYTES) -> bytes:
    with urllib.request.urlopen(address, timeout=60) as answer:
        return bytes(answer.read(limit + 1))


def about(name: str) -> dict[str, Any] | None:
    try:
        return dict(json.loads(fetch(f"https://pypi.org/pypi/{name}/json")))
    except (urllib.error.URLError, TimeoutError, ValueError):
        return None


def archive(files: Sequence[dict[str, Any]]) -> dict[str, Any] | None:
    return next((item for item in files if item["packagetype"] == "sdist" and item["size"] <= LARGEST_BYTES and not item["yanked"]), None)


def unpack(item: dict[str, Any], folder: Path) -> Path:
    """Source archive in an empty folder of its own; links and paths that lead out of it are not unpacked."""
    folder.mkdir(parents=True)
    packed = folder.parent / f"{folder.name}.{'zip' if item['filename'].endswith('.zip') else 'tar'}"
    packed.write_bytes(fetch(item["url"]))
    if packed.suffix == ".zip":
        with zipfile.ZipFile(packed) as source:
            source.extractall(folder)
    else:
        with tarfile.open(packed) as source:
            source.extractall(folder, filter="data")
    return folder


def documents(folder: Path) -> list[Path]:
    """Documentation files that print a decimal number after an interpreter example."""
    found = []
    for path in sorted(folder.rglob("*")):
        if path.suffix.lower() in {".rst", ".md", ".txt"} and path.is_file() and not path.is_symlink():
            text = path.read_text("utf-8", errors="replace")
            if ">>> " in text and DECIMAL.search(text):
                found.append(path)
    return found


def run_file(python: Path, path: Path, home: Path) -> list[dict[str, Any]]:
    command = [str(python), "-I", str(HERE / "run_examples.py"), str(path)]
    try:
        done = subprocess.run(command, cwd=path.parent, env={"PATH": os.environ["PATH"], "HOME": str(home), "MPLBACKEND": "Agg", "https_proxy": "http://127.0.0.1:9", "http_proxy": "http://127.0.0.1:9"}, capture_output=True, text=True,
                              timeout=120, check=False)
        return list(json.loads(done.stdout[done.stdout.index("[{"):])) if "[{" in done.stdout else []
    except (subprocess.TimeoutExpired, ValueError):
        return []


def install(name: str, known: dict[str, Any], folder: Path, *until: str) -> tuple[Path, bool]:
    """Environment with the current release and the extras that documentation usually needs; ``until`` asks for an older day."""
    subprocess.run(["uv", "venv", "--python", "3.12", "--quiet", str(folder)], check=True)
    python = folder / "bin" / "python"
    wanted = [extra for extra in known["info"].get("provides_extra") or [] if extra in {"all", "doc", "docs", "test", "tests"}]
    for request in ([f"{name}[{','.join(wanted)}]"] if wanted else []) + [name]:
        done = subprocess.run(["uv", "pip", "install", "--quiet", "--python", str(python), *until, request],
                              capture_output=True, text=True, timeout=900, check=False)
        if done.returncode == 0:
            return python, True
    return python, False


def older(known: dict[str, Any]) -> tuple[str, dict[str, Any]] | None:
    """Last release before the day three years ago."""
    found = [(files[0]["upload_time"], version, item) for version, files in known["releases"].items() if files
             and files[0]["upload_time"] < BEFORE and (item := archive(files)) and not re.search(r"[a-z]", version)]
    return max(found, key=lambda row: row[0])[1:] if found else None


def study(name: str, known: dict[str, Any], folder: Path) -> dict[str, Any] | None:
    """Claims of one package, or None if it prints too few numbers."""
    current = archive(known["urls"])
    if current is None:
        return None
    today = unpack(current, folder / "today")
    texts = documents(today)
    from .run_examples import examples

    def printed(paths: Sequence[Path]) -> int:
        total = 0
        for path in paths:
            try:
                total += sum(bool(DECIMAL.search(item.want)) for item in examples(path.read_text("utf-8", errors="replace")))
            except ValueError:
                continue
        return total

    if printed(texts) < 5:
        return None
    python, installed = install(name, known, folder / "environment")
    record: dict[str, Any] = {"package": name, "version": known["info"]["version"], "uploaded": current["upload_time"][:10], "installed": installed, "ages": {}}
    before = older(known)
    sources = [("today", known["info"]["version"], today)]
    if before is not None:
        sources.append(("three years", before[0], unpack(before[1], folder / "before")))
    home = folder / "home"
    home.mkdir()
    for age, version, place in sources if installed else []:
        claims: list[dict[str, Any]] = []
        silent = []
        for path in documents(place):
            rows = run_file(python, path, home)
            if not rows:
                silent.append(str(path.relative_to(place)))
            claims += [{"file": str(path.relative_to(place)), **item} for item in judge(rows)]
            if len(claims) >= CLAIMS:
                break
        record["ages"][age] = {"version": version, "claims": claims[:CLAIMS], "files_without_an_answer": silent}
    return record


def then(folder: Path) -> list[dict[str, Any]]:
    """The documentation of three years ago with everything as it was on that day. Not declared; added after the first run."""
    found = []
    for item in json.loads(RESULT.read_text("utf-8"))["packages"]:
        known = about(item["package"])
        before = older(known) if known else None
        if known is None or before is None:
            continue
        place = folder / item["package"]
        python, installed = install(item["package"], known, place / "environment", "--exclude-newer", f"{BEFORE}T00:00:00Z")
        claims: list[dict[str, Any]] = []
        texts = unpack(before[1], place / "before")
        for path in documents(texts) if installed else []:
            claims += [{"file": str(path.relative_to(texts)), **row} for row in judge(run_file(python, path, place))]
            if len(claims) >= CLAIMS:
                break
        found.append({"package": item["package"], "version": before[0], "installed": installed, "claims": claims[:CLAIMS]})
        print(item["package"], before[0], installed, Counter(row["outcome"] for row in claims[:CLAIMS]), flush=True)
    return found


def repeat(folder: Path) -> dict[str, Any]:
    """The packages of the stored result once more, without drawing."""
    stored = dict(json.loads(RESULT.read_text("utf-8")))
    for k, item in enumerate(stored["packages"]):
        known = about(item["package"])
        assert known is not None
        record = study(item["package"], known, folder / item["package"])
        assert record is not None
        stored["packages"][k] = record
        print(item["package"], record["version"], flush=True)
    return stored


def draw(folder: Path) -> dict[str, Any]:
    listed = json.loads(fetch(LIST))
    names = [row["project"] for row in listed["rows"][:15000]]
    random.Random(SEED).shuffle(names)
    taken, seen = [], []
    for visited, name in enumerate(names, 1):
        known = about(name)
        if known is None or not any("Scientific/Engineering" in text and text.rsplit(" :: ", 1)[-1] in FIELDS for text in known["info"].get("classifiers") or []):
            continue
        place = folder / re.sub(r"[^A-Za-z0-9_.-]", "_", name)
        try:
            record = study(name, known, place)
        except (OSError, tarfile.TarError, zipfile.BadZipFile, subprocess.SubprocessError) as error:
            record, reason = None, type(error).__name__
        else:
            reason = "fewer than five printed numbers or no archive"
        seen.append({"package": name, "taken": record is not None, **({} if record else {"reason": reason})})
        print(visited, name, "taken" if record else reason, flush=True)
        if record is not None:
            taken.append(record)
        for part in ("environment", "home"):
            shutil.rmtree(place / part, ignore_errors=True)
        if len(taken) == PACKAGES:
            break
    return {"list_updated": listed["last_update"], "visited": visited, "of_the_fields": seen, "packages": taken}


# -------------------------------------------------------------------- summary
def cause(claim: dict[str, Any]) -> str:
    """Why an example could not be run, from the first failure of its file."""
    first = claim["first_failure_of_the_file"]
    kind, message = first["kind"], first["message"]
    if kind in ("ModuleNotFoundError", "ImportError"):
        return "needs a package that it does not name as an extra"
    if kind == "FileNotFoundError" or "must be a file path" in message:
        return "needs a file that is not there"
    if kind in ("ProxyError", "NameResolveError", "DALServiceError", "EOFError", "ClientConnectorError"):
        return "needs a service or a login"
    if kind == "NameError":
        return "uses a name that the page sets up in another form"
    return "fails for another reason"


def share(packages: Sequence[Sequence[str]]) -> dict[str, Any]:
    """Share of claims that hold, with an interval from draws of whole packages."""
    kept = [[text for text in part if text not in ("not decidable here", "skipped by the authors")] for part in packages]
    kept = [part for part in kept if part]
    if not kept:
        return {"claims": 0}
    held = [sum(text in ("same text", "same numbers") for text in part) for part in kept]
    source, values = random.Random(SEED), []
    for _ in range(4000):
        pick = [source.randrange(len(kept)) for _ in kept]
        values.append(sum(held[k] for k in pick) / sum(len(kept[k]) for k in pick))
    values.sort()
    return {"packages": len(kept), "claims": sum(map(len, kept)), "held": sum(held), "share": sum(held) / sum(map(len, kept)),
            "low": values[100], "high": values[3899], "by_package": sorted(round(a / len(b), 3) for a, b in zip(held, kept, strict=True))}


def summary(packages: Sequence[dict[str, Any]], old: Sequence[dict[str, Any]] = ()) -> dict[str, Any]:
    found = {}
    sources = {age: [item["ages"][age]["claims"] for item in packages if age in item["ages"]] for age in ("today", "three years")}
    if old:
        sources["three years, with the releases of that day"] = [item["claims"] for item in old]
    for age, parts in sources.items():
        found[age] = {**share([[claim["outcome"] for claim in part] for part in parts]),
                      "outcomes": dict(Counter(claim["outcome"] for part in parts for claim in part).most_common()),
                      "causes": dict(Counter(cause(claim) for part in parts for claim in part if claim["outcome"] == "error").most_common()),
                      "kinds_of_error": dict(Counter(claim["kind"] for part in parts for claim in part if claim["outcome"] == "error").most_common())}
    return found


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m research.r5_ageing.pilot", description=(__doc__ or "").splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("summary", help="add up the stored claims again")
    order = commands.add_parser("run", help="draw and run the packages")
    order.add_argument("--folder", type=Path, required=True, help="folder for archives and environments; it must not exist")
    order.add_argument("--same-packages", action="store_true", help="take the packages of the stored result and draw none")
    order.add_argument("--then", action="store_true", help="run the older documentation with the releases of its day")
    arguments = parser.parse_args()
    if arguments.command == "summary":
        stored = json.loads(RESULT.read_text("utf-8"))
        RESULT.write_text(json.dumps({**stored, "summary": summary(stored["packages"], stored.get("then", ()))}, indent=1, ensure_ascii=False) + "\n", "utf-8")
        return
    arguments.folder.mkdir(parents=True)
    if arguments.then:
        stored = json.loads(RESULT.read_text("utf-8"))
        stored["then"] = then(arguments.folder)
        RESULT.write_text(json.dumps({**stored, "summary": summary(stored["packages"], stored["then"])}, indent=1, ensure_ascii=False) + "\n", "utf-8")
        return
    result = repeat(arguments.folder) if arguments.same_packages else draw(arguments.folder)
    result["summary"] = summary(result["packages"])
    RESULT.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", "utf-8")
    print(json.dumps(result["summary"], indent=1))


if __name__ == "__main__":
    main()
