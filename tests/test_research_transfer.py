"""Study R-1: the closed forms of the calibration, the fast model of the combustor and the stored outcome."""

from __future__ import annotations

import math
import unittest
from importlib.util import find_spec
from typing import ClassVar

if not (find_spec("numpy") and find_spec("scipy")):
    raise unittest.SkipTest("the study needs numpy and scipy")

import numpy as np
from scipy.special import ndtr

from research.r1_transfer import inference as inf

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


if __name__ == "__main__":
    unittest.main()
