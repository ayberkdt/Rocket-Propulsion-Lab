"""Study R-1: the closed forms of the calibration, the fast model of the combustor and the stored outcome."""

from __future__ import annotations

import json
import math
import unittest
from importlib.util import find_spec
from types import SimpleNamespace
from typing import ClassVar

if not (find_spec("numpy") and find_spec("scipy")):
    raise unittest.SkipTest("the study needs numpy and scipy")

import numpy as np
from scipy.ndimage import map_coordinates
from scipy.special import ndtr, stdtr

from research.r1_transfer import inference as inf
from research.r1_transfer import study

LENGTHS = (0.1905, 0.1651, 0.1397, 0.1016)


def brute_force(tests: inf.Tests, model: dict[float, float], ratio: float, length: float | None, target: float,
                values: np.ndarray, scatters: np.ndarray) -> tuple[float, np.ndarray]:
    """Density of the data, and of a new test, by adding up over the scatter instead of the closed form."""
    known, silent = tests.measured, tests.silent
    order = [*known, *silent, target]
    single = [value for item in known for value in tests.values[item]]
    owner = [item for item in known for _ in tests.values[item]]
    evidence, new = 0.0, np.zeros(values.size)
    step = np.gradient(np.log(scatters))
    for s, weight in zip(scatters, step, strict=True):
        error = (ratio * s) ** 2 * inf.correlation(order, order, length)
        place = [order.index(item) for item in owner]
        matrix = error[np.ix_(place, place)] + s ** 2 * np.eye(len(single))
        residual = np.array(single) - np.array([model[item] for item in owner])
        inverse = np.linalg.inv(matrix)
        density = math.exp(-0.5 * residual @ inverse @ residual - 0.5 * float(np.linalg.slogdet(matrix)[1]))
        others = [order.index(target), *(order.index(item) for item in silent)]
        cross = error[np.ix_(others, place)]
        centre = np.array([model[target], *(model[item] for item in silent)]) + cross @ inverse @ residual
        cover = error[np.ix_(others, others)] + s ** 2 * np.eye(len(others)) - cross @ inverse @ cross.T
        law = np.exp(-0.5 * (values - centre[0]) ** 2 / cover[0, 0]) / math.sqrt(2.0 * math.pi * cover[0, 0])
        share = 1.0
        if silent:
            share = float(ndtr(-centre[1] / math.sqrt(cover[1, 1])))
            slope = cover[1, 0] / cover[0, 0]
            law = law * ndtr(-(centre[1] + slope * (values - centre[0])) / math.sqrt(cover[1, 1] - slope * cover[1, 0]))
        evidence += weight * density * share
        new += weight * density * law
    return evidence, new


class ClosedForms(unittest.TestCase):
    TESTS = inf.Tests({0.1905: (), 0.1651: (165.0, 148.0), 0.1397: (270.0, 247.0)})
    MODEL: ClassVar = {0.1905: (30.0, -20.0), 0.1651: (150.0, 190.0), 0.1397: (240.0, 180.0), 0.1016: (140.0, 60.0)}

    def test_likelihood_and_prediction_equal_a_sum_over_the_scatter(self) -> None:
        values = np.linspace(-1500.0, 1800.0, 3301)
        scatters = np.geomspace(0.02, 2e5, 3000)
        columns = {length: np.array(item) for length, item in self.MODEL.items()}
        for ratio, length in ((0.0, None), (1.3, None), (0.7, 0.03), (4.0, 0.08)):
            with self.subTest(ratio=ratio, length=length):
                law = inf.Law(((ratio, length),))
                rows = inf.log_likelihood(self.TESTS, columns, law)
                sums = [brute_force(self.TESTS, {k: v[n] for k, v in self.MODEL.items()}, ratio, length, 0.1016, values, scatters)
                        for n in range(2)]
                self.assertAlmostEqual(float(rows[0] - rows[1]), math.log(sums[0][0] / sums[1][0]), places=5)
                for n, (evidence, density) in enumerate(sums):
                    weights = np.eye(2)[n]
                    found = inf.predict(self.TESTS, columns, law, weights, 0.1016, values)
                    np.testing.assert_allclose(found.density, density / evidence, atol=1e-7)

    def test_a_given_scatter_is_the_normal_law(self) -> None:
        values = np.linspace(-600.0, 900.0, 3001)
        columns = {length: np.array(item[:1]) for length, item in self.MODEL.items()}
        law = inf.Law(((0.7, 0.03),), scatter=40.0)
        _, density = brute_force(self.TESTS, {k: v[0] for k, v in self.MODEL.items()}, 0.7, 0.03, 0.1016, values,
                                 np.array([40.0, 40.0001]))
        found = inf.predict(self.TESTS, columns, law, np.ones(1), 0.1016, values)
        np.testing.assert_allclose(found.density, density / np.trapezoid(density, values), atol=1e-6)

    def test_score(self) -> None:
        values = np.linspace(-800.0, 1200.0, 8001)
        normal = inf.Prediction(values, np.exp(-0.5 * ((values - 100.0) / 50.0) ** 2))
        unit = 0.6
        exact = 50.0 * (unit * (2.0 * float(ndtr(unit)) - 1.0) + 2.0 * math.exp(-0.5 * unit ** 2) / math.sqrt(2.0 * math.pi)
                        - 1.0 / math.sqrt(math.pi))
        self.assertAlmostEqual(normal.score(130.0), exact, delta=1e-3)
        self.assertAlmostEqual(normal.quantile(0.975), 100.0 + 1.959964 * 50.0, delta=1e-2)
        self.assertGreater(normal.score(None), 0.0)
        self.assertLess(inf.Prediction(values, np.exp(-0.5 * ((values + 300.0) / 50.0) ** 2)).score(None), 1e-6)


class FitToAll(unittest.TestCase):
    """The fall of the growth rate between two lengths that are fired again."""

    TESTS = inf.Tests({0.1397: (270.0, 247.0), 0.1016: (318.0, 179.0), 0.0953: (37.0,)})
    MODEL: ClassVar = {0.1397: (240.0, 180.0), 0.1016: (190.0, 260.0), 0.0953: (170.0, 120.0)}

    def direct(self, law: inf.Law, model: tuple[float, ...]) -> float:
        """From the covariance of the eight single firings instead of the means of the lengths."""
        owner = [length for length, values in self.TESTS.values.items() for _ in values]
        residual = np.array([value - model[list(self.MODEL).index(length)] for length, values in self.TESTS.values.items() for value in values])
        again, contrast = [0.1016, 0.1016, 0.0953], np.array([0.5, 0.5, -1.0])
        centre = float(contrast @ np.array([model[list(self.MODEL).index(length)] for length in again]))
        densities, shares = [], []
        for ratio, length in law.nodes:
            matrix = ratio ** 2 * inf.correlation(owner, owner, length) + np.eye(5)
            cross = ratio ** 2 * inf.correlation(again, owner, length)
            shape = ratio ** 2 * inf.correlation(again, again, length) + np.eye(3) - cross @ np.linalg.solve(matrix, cross.T)
            squares = float(residual @ np.linalg.solve(matrix, residual))
            place = centre + float(contrast @ cross @ np.linalg.solve(matrix, residual))
            densities.append(np.linalg.det(matrix) ** -0.5 * squares ** -2.5)
            shares.append(stdtr(5, (place - (248.5 - 37.0)) / math.sqrt(contrast @ shape @ contrast * squares / 5.0)))
        return float(np.average(shares, weights=densities))

    def test_the_share_is_that_of_the_single_firings(self) -> None:
        models = {length: np.array(values) for length, values in self.MODEL.items()}
        fitted = SimpleNamespace(weights=np.array([0.3, 0.7]), models={"rate": models})
        for name, law in (("no error", inf.Law.none()), ("error", inf.Law(((0.6, 0.03), (1.7, 0.012))))):
            with self.subTest(name):
                found = study.fit_to_all({"rate": self.TESTS}, fitted, law)
                expected = sum(weight * self.direct(law, tuple(values[k] for values in self.MODEL.values())) for k, weight in enumerate((0.3, 0.7)))
                self.assertAlmostEqual(found["fall"]["share_at_least_as_large"], expected, places=12)
                self.assertAlmostEqual(found["fall"]["measured_1_s"], 211.5)
                self.assertEqual([row["post_length_mm"] for row in found["new_tests"]], [139.7, 101.6, 95.3])


class Interpolation(unittest.TestCase):
    def test_weights_of_one_axis_are_those_of_scipy(self) -> None:
        source = np.random.default_rng(1)
        table, place = source.normal(size=12), np.append(source.uniform(0.0, 11.0, 60), [0.0, 11.0])
        for rule, order, mode in ((study._cubic, 3, "mirror"), (study._linear, 1, "nearest")):
            with self.subTest(order=order):
                np.testing.assert_allclose(rule(place, 12) @ table, map_coordinates(table, [place], order=order, prefilter=False, mode=mode), atol=1e-12)


class Stored(unittest.TestCase):
    """The result in the repository, and what the report says about it."""

    DATA = json.loads(study.RESULT.read_text("utf-8"))

    def test_it_belongs_to_declaration_data_and_code(self) -> None:
        self.assertEqual(study.problems(), [])
        self.assertEqual(self.DATA["decision"], {"covered_without": 4, "covered_with": 4, "supported": False})

    def test_the_method_passed_the_requirement_of_the_declaration(self) -> None:
        held = [row["parameters_held"][name] for row in self.DATA["synthetic"] if "wrong" not in row["name"] for name in study.NAMES]
        self.assertGreaterEqual(min(held), 88)
        self.assertEqual((min(held), max(held)), (92, 97))

    def test_what_the_rule_can_see(self) -> None:
        self.assertEqual([row["supported"] for row in self.DATA["synthetic"]], [2, 1, 3, 9])

    def test_the_model_against_its_rivals(self) -> None:
        found = self.DATA["left_out"]
        best = [min(("without", "mean", "interpolation"), key=lambda name, k=k: found[name][k]["score"]) for k in range(5)]
        self.assertEqual(best, ["without"] * 4 + ["mean"])
        self.assertLess(self.DATA["scores"]["without"], 0.55 * self.DATA["scores"]["interpolation"])
        self.assertLess(self.DATA["scores"]["without"], self.DATA["scores"]["with"])
        self.assertEqual(sum(row["low"] < 0.0 < row["high"] for row in found["without"]), 3)

    def test_the_miss_does_not_depend_on_the_grid(self) -> None:
        ends = [row["high"] for row in self.DATA["afterwards"]["finer_grids_at_101_6_mm"][1:]]
        self.assertTrue(all(307.0 < end < 309.0 for end in ends), ends)

    def test_two_ranges_of_the_lag_one_period_apart(self) -> None:
        short, long = (row for row in self.DATA["afterwards"]["ranges_of_the_lag"] if row["model"] == "without")
        apart = 0.5 * (sum(long["lag_s"]) - sum(short["lag_s"]))
        self.assertAlmostEqual(apart * 1310.0, 1.0, delta=0.15)
        self.assertGreater(min(short["share"], long["share"]), 0.3)

    def test_the_flame_length_does_not_carry_over(self) -> None:
        found = self.DATA["third_combustor"]
        self.assertFalse(any(found["carries_over"].values()))
        self.assertTrue(all(found["bands_hz"][name][1] < 4500.0 for name in found["carries_over"]))
        self.assertGreater(found["bands_hz"]["uniform gas"][0], 4500.0)


if __name__ == "__main__":
    unittest.main()
