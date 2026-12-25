"""Sensitivity measures against OpenTURNS, a program of other authors, on the same samples."""

from __future__ import annotations

import importlib.util
import math
import random
import unittest
from collections.abc import Callable
from operator import mul

from rocket_propulsion.studies.global_sensitivity import rank_sensitivity, sobol_indices
from rocket_propulsion.studies.sampling import ParameterRange

if importlib.util.find_spec("openturns") is not None:
    import openturns as ot


@unittest.skipUnless(importlib.util.find_spec("openturns"), "OpenTURNS is not installed")
class AgainstOpenTurns(unittest.TestCase):
    def test_rank_measures(self) -> None:
        """Independent and correlated inputs, and samples with ties."""
        chance = random.Random(7)
        for trial in range(20):
            names = [f"x{index}" for index in range(chance.randint(2, 6))]
            rows = [[chance.gauss(0.0, 1.0) for _ in names] for _ in range(chance.randint(30, 400))]
            if trial % 4 == 1:
                rows = [[row[0], *(0.6 * row[0] + 0.8 * value for value in row[1:])] for row in rows]
            weights = [chance.uniform(-2.0, 2.0) for _ in names]
            found = [math.exp(0.4 * math.fsum(map(mul, weights, row))) + 0.3 * chance.gauss(0.0, 1.0) for row in rows]
            if trial % 4 == 2:
                rows, found = [[round(value, 1) for value in row] for row in rows], [round(value, 1) for value in found]
            own = {item.parameter: item for item in rank_sensitivity({name: [row[index] for row in rows] for index, name in enumerate(names)},
                                                                      found).coefficients}
            other = ot.CorrelationAnalysis(ot.Sample(rows), ot.Sample([[value] for value in found]))
            for measure, values in (("spearman", other.computeSpearmanCorrelation()), ("prcc", other.computePRCC()), ("srrc", other.computeSRRC())):
                for name, value in zip(names, values, strict=True):
                    self.assertAlmostEqual(getattr(own[name], measure), value, places=12, msg=f"{measure} of {name} in trial {trial}")

    def test_total_indices(self) -> None:
        """The indices of single inputs come from other estimators in the two programs and agree with growing samples only."""
        def ishigami(point: dict[str, float]) -> float:
            return math.sin(point["a"]) + 7.0 * math.sin(point["b"]) ** 2 + 0.1 * point["c"] ** 4 * math.sin(point["a"])

        def velocity(point: dict[str, float]) -> float:
            return point["v"] * math.log(point["full"] / point["empty"]) - 40.0 * point["loss"]

        self.compare(ishigami, [ParameterRange(name, -math.pi, math.pi) for name in "abc"])
        self.compare(velocity, [ParameterRange("v", 2900.0, 3100.0), ParameterRange("full", 95.0, 105.0), ParameterRange("empty", 38.0, 42.0),
                                ParameterRange("loss", 0.0, 5.0)])

    def compare(self, model: Callable[[dict[str, float]], float], ranges: list[ParameterRange], size: int = 1024) -> None:
        """OpenTURNS gets the points that the library chose, in the order that it expects: A, B and B in one column of A."""
        calls: dict[tuple[float, ...], float] = {}

        def recorded(point: dict[str, float]) -> float:
            place = tuple(point[item.name] for item in ranges)
            calls[place] = model(point)
            return calls[place]

        own = {item.parameter: item for item in sobol_indices(recorded, ranges, base_samples=size, seed=11, bootstrap_resamples=0).indices}
        places, count = list(calls), len(ranges)
        self.assertEqual(len(places), size * (count + 2))
        step = count + 2 if places[0][1:] == places[2][1:] else 1  # the library runs the points of one row together, or all of A first
        first = places[::step][:size]
        second = places[1::step][:size] if step > 1 else places[size:2 * size]
        mixed = [(*a[:index], b[index], *a[index + 1:]) for index in range(count) for a, b in zip(first, second, strict=True)]
        rows = [*first, *second, *mixed]
        inputs, outputs = ot.Sample([list(row) for row in rows]), ot.Sample([[calls[row]] for row in rows])
        others = ot.JansenSensitivityAlgorithm(inputs, outputs, size).getTotalOrderIndices()
        # The two programs scale by the variance of different parts of the sample, so one factor is common to all inputs.
        factor = own[ranges[0].name].total / others[0]
        self.assertAlmostEqual(factor, 1.0, delta=0.05)
        for item, other in zip(ranges, others, strict=True):
            self.assertAlmostEqual(own[item.name].total, factor * other, places=12, msg=item.name)


if __name__ == "__main__":
    unittest.main()
