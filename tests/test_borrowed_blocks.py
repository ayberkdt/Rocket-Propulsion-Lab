"""Blocks carried over from Uncertis and YKN: origin, use, notice, and the same numbers as the original.

    UNCERTIS_SOURCE=/path/to/uncertis YKN_SOURCE=/path/to/ykn python -m pytest tests/test_borrowed_blocks.py

Without these two variables the comparison with the originals is skipped; the rest runs everywhere.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import math
import os
import random
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
RECORD = json.loads((ROOT / "verification" / "borrowed_blocks.json").read_text("utf-8"))
BLOCKS = {block["here"]: block for block in RECORD["blocks"]}


def _folder(source: str) -> Path | None:
    """Folder of the original package, or None. The variable may name the repository or its ``src``."""
    named = os.environ.get(f"{source.upper()}_SOURCE")
    if not named:
        return None
    folder = Path(named)
    return folder.parent if folder.name == "src" else folder


def _original(module: str) -> Any:
    folder = _folder(module.partition(".")[0])
    if folder is None:
        pytest.skip("the original package is not named")
    if str(folder / "src") not in sys.path:
        sys.path.insert(0, str(folder / "src"))
    return importlib.import_module(module)


@pytest.mark.parametrize("name", BLOCKS)
def test_origin_use_and_notice(name: str) -> None:
    block, source = BLOCKS[name], RECORD["sources"][BLOCKS[name]["source"]]
    module, _, function = name.rpartition(".")
    assert callable(getattr(importlib.import_module(module), function))
    user = Path(str(importlib.import_module(block["used_by"]).__file__)).read_text("utf-8")
    assert user.count(function) >= (2 if block["used_by"] != module else 3), f"{name} is carried but not used"
    notice = (ROOT / source["notice"]).read_text("utf-8")
    assert "BSD 3-Clause License" in notice and "Redistributions of source code must retain" in notice
    head = Path(str(importlib.import_module(module).__file__)).read_text("utf-8")
    assert Path(source["notice"]).name in head and "Copyright (c) 2026" in head, f"{module} does not name its notice"
    assert len(source["commit"]) == 40 and len(block["digest"]) == 64 and block["changes"]


@pytest.mark.parametrize("name", BLOCKS)
def test_the_named_file_is_the_one_that_was_read(name: str) -> None:
    block = BLOCKS[name]
    folder = _folder(block["source"])
    if folder is None:
        pytest.skip("the original package is not named")
    text = (folder / block["file"]).read_bytes()
    if hashlib.sha256(text).hexdigest() != block["digest"]:
        pytest.skip("the original has moved on since; the comparison of the numbers below still runs")
    assert all(f"{item}" in text.decode() for item in block["names"])


def test_predictions_give_the_numbers_of_uncertis() -> None:
    from rocket_propulsion.core import predictive as here

    law, scoring = _original("uncertis.stats.inference.bayesian.conjugate"), _original("uncertis.uq.validation.scoring")
    averaging, kernel = _original("uncertis.uq.validation.model_averaging"), _original("uncertis.inverse.nonlinear.discrepancy")
    draw = random.Random(17)
    for _ in range(200):
        nu, t = 10.0 ** draw.uniform(0.0, 3.0), draw.gauss(0.0, 3.0)
        assert math.isclose(here.student_cdf(t, nu), law.student_t_cdf(t, nu), rel_tol=1e-10)
        x = draw.uniform(0.0, 5.0)
        assert math.isclose(here.matern_five_halves(x), kernel.discrepancy_kernel("matern52", (0.0,), (x,), (1.0,), 1.0), rel_tol=1e-13)
        low, high, seen, share = -draw.random(), draw.random(), draw.gauss(0.0, 1.0), draw.uniform(0.5, 0.99)
        assert math.isclose(here.interval_score(low, high, seen, share), scoring.interval_score(low, high, seen, 1.0 - share), rel_tol=1e-9)
    for _ in range(5):
        table = [[draw.gauss(0.0, 1.5) for _ in range(3)] for _ in range(12)]
        one, other = here.stacking_weights(table), averaging.stacking_weights(table)
        assert all(math.isclose(a, b, abs_tol=1e-6) for a, b in zip(one.weights, other.weights, strict=True))
        assert math.isclose(one.log_score, other.log_score, rel_tol=1e-8)


def test_curves_and_eigenvalues_give_the_numbers_of_uncertis() -> None:
    from rocket_propulsion.core import continuation as here

    there, linalg = _original("uncertis.dynamics.continuation"), _original("uncertis.numerics.linalg")
    draw = random.Random(8)
    for _ in range(10):
        a, b, c = draw.uniform(0.5, 2.0), draw.uniform(1.0, 5.0), draw.uniform(-0.5, 0.5)

        def problem(u: Any, a: float = a, b: float = b, c: float = c) -> tuple[list[float], list[list[float]]]:
            return [a * u[0] ** 3 - b * u[0] + c - u[1]], [[3.0 * a * u[0] ** 2 - b, -1.0]]

        start = [-3.0, problem([-3.0, 0.0])[0][0]]
        folds = {"fold": lambda point: point.tangent[-1]}
        one, other = here.trace_curve(problem, start, tests=folds, scale=[1.0, 10.0], max_points=120), there.trace_curve(problem, start, tests=folds, scale=[1.0, 10.0], max_points=120, branch_points=False)
        assert len(one.events) == len(other.events) == 2
        for mine, theirs in zip(one.events, other.events, strict=True):
            assert math.isclose(mine.location.point[1], theirs.location.point[1], rel_tol=1e-9, abs_tol=1e-9)
        n = draw.randint(2, 9)
        matrix = [[draw.gauss(0.0, 1.0) for _ in range(n)] for _ in range(n)]
        mine, theirs = here.eigenvalues(matrix), list(linalg.eigen_nonsymmetric(matrix)[0])
        for value in mine:
            nearest = min(theirs, key=lambda item, value=value: abs(complex(item) - value))
            assert abs(complex(nearest) - value) < 1e-9
            theirs.remove(nearest)


def test_the_incomplete_beta_function_gives_the_numbers_of_uncertis() -> None:
    from rocket_propulsion.core.predictive import regularized_incomplete_beta

    there = _original("uncertis.stats.distributions._special")
    draw = random.Random(5)
    for _ in range(300):
        a, b, x = 10.0 ** draw.uniform(-2.0, 3.0), 10.0 ** draw.uniform(-2.0, 3.0), draw.random()
        assert math.isclose(regularized_incomplete_beta(x, a, b), there.regularized_beta(x, a, b), rel_tol=1e-9, abs_tol=1e-15)


def test_linear_bounds_give_the_numbers_of_ykn() -> None:
    from fractions import Fraction

    from rocket_propulsion.core.errors import DomainError
    from rocket_propulsion.core.linear_bounds import LinearRow, largest

    there = _original("ykn.evidence.linear")
    draw, counts = random.Random(11), {"answer": 0, "contradiction": 0, "no bound": 0}
    for _ in range(80):
        names = [f"x{k}" for k in range(draw.randint(1, 5))]
        rows = [({name: Fraction(draw.randint(-6, 6), draw.randint(1, 4)) for name in names}, Fraction(draw.randint(-5, 12))) for _ in range(draw.randint(3, 12))]
        goal = {name: Fraction(draw.randint(-3, 3)) for name in names}
        theirs = [there.Row(terms, bound) for terms, bound in rows]
        point = there.point(theirs)
        try:
            mine = largest([LinearRow(terms, bound) for terms, bound in rows], goal)
        except DomainError:
            assert there.largest(theirs, goal) is None
            counts["no bound"] += 1
            continue
        if mine.bound is None:
            assert isinstance(point, there.Conflict)
            counts["contradiction"] += 1
        else:
            other = there.largest(theirs, goal)
            assert other is not None and other.bound == mine.bound
            counts["answer"] += 1
    assert min(counts.values()) > 3
