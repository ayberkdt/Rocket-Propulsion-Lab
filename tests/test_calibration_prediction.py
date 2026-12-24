"""Intervals for engines that were not tested: known truth, another program, and a refusal with a reason."""

from __future__ import annotations

import importlib.util
import json
import random
import unittest
from fractions import Fraction
from math import atan, fsum, pi, sqrt

import numpy as np
from scipy import stats
from scipy.optimize import brentq

from rocket_propulsion.api.routes import dispatch_calculation
from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.propulsion.burns import (
    CalibrationScope,
    DistributionKind,
    UncertainParameter,
    UncertaintyClass,
    prediction,
)
from rocket_propulsion.propulsion.burns.ensemble_serialization import (
    _parameter_from_dict,
    _parameter_to_dict,
)
from rocket_propulsion.propulsion.burns.marginal_numerics import student_quantile
from scripts import calibration_coverage as study

STORED = json.loads(study.OUTPUT.read_text("utf-8"))


class StudentQuantile(unittest.TestCase):
    def test_closed_forms(self) -> None:
        """One and two degrees of freedom have elementary quantiles."""
        self.assertEqual(student_quantile(0.75, 1), 1.0)
        self.assertEqual(student_quantile(0.5, 7), 0.0)
        for probability in (0.55, 0.9, 0.975, 0.9995):
            with self.subTest(probability=probability):
                exact = Fraction(probability)
                self.assertAlmostEqual(atan(student_quantile(probability, 1)) / pi + 0.5, probability, places=15)
                a = 2 * exact - 1
                self.assertAlmostEqual(student_quantile(probability, 2) / sqrt(2 * a * a / (1 - a * a)), 1.0, places=14)
                self.assertEqual(student_quantile(1 - exact, 2), -student_quantile(exact, 2))

    def test_against_scipy(self) -> None:
        for degrees in (3, 4, 5, 9, 10, 57, 100, 1000):
            for probability in (0.6, 0.9, 0.975, 0.999):
                with self.subTest(degrees=degrees, probability=probability):
                    self.assertAlmostEqual(student_quantile(probability, degrees) / stats.t.ppf(probability, degrees), 1.0,
                                           places=9)

    def test_truncated_law(self) -> None:
        law = UncertainParameter("scale", 1.0, 0.95, 1.2, DistributionKind.TRUNCATED_STUDENT_T, UncertaintyClass.ALEATORY,
                                 "test", "test", 0.03, 3)
        low, high = (stats.t.cdf((edge - 1.0) / 0.03, 3) for edge in (law.lower, law.upper))
        for probability in (0.001, 0.2, 0.5, 0.8, 0.999):
            with self.subTest(probability=probability):
                expected = 1.0 + 0.03 * stats.t.ppf(low + probability * (high - low), 3)
                self.assertAlmostEqual(law.value_at_probability(probability), expected, places=10)

    def test_refusals(self) -> None:
        for arguments in ((0.0, 3), (1.0, 3), (0.9, 0), (0.9, 1001), (0.9, 2.0)):
            with self.subTest(arguments=arguments), self.assertRaises(DomainError):
                student_quantile(*arguments)
        common = ("scale", 1.0, 0.9, 1.1)
        rest = (UncertaintyClass.ALEATORY, "test", "test")
        for kind, sigma, degrees in ((DistributionKind.TRUNCATED_STUDENT_T, 0.01, None),
                                     (DistributionKind.TRUNCATED_STUDENT_T, None, 3),
                                     (DistributionKind.TRUNCATED_STUDENT_T, 0.01, 0),
                                     (DistributionKind.TRUNCATED_NORMAL, 0.01, 3),
                                     (DistributionKind.UNIFORM, None, 3)):
            with self.subTest(kind=kind, degrees=degrees), self.assertRaises(DomainError):
                UncertainParameter(*common, kind, *rest, sigma, degrees)

    def test_documents_keep_the_degrees_and_older_ones_their_form(self) -> None:
        student = UncertainParameter("scale", 1.0, 0.9, 1.1, DistributionKind.TRUNCATED_STUDENT_T,
                                     UncertaintyClass.ALEATORY, "test", "test", 0.02, 5)
        self.assertEqual(_parameter_from_dict(_parameter_to_dict(student)), student)
        uniform = UncertainParameter("scale", 1.0, 0.9, 1.1, DistributionKind.UNIFORM, UncertaintyClass.ALEATORY, "t", "t")
        self.assertNotIn("degrees_of_freedom", _parameter_to_dict(uniform))
        self.assertEqual(_parameter_from_dict(_parameter_to_dict(uniform)), uniform)


class Coverage(unittest.TestCase):
    def test_stored_study(self) -> None:
        rows = STORED["rows"]
        self.assertEqual({row["engines"] for row in rows}, set(study.ENGINES))
        for row in rows:
            with self.subTest(engines=row["engines"], between=row["spread_between_engines"]):
                if row["engines"] == 2:
                    self.assertIsNone(row["new_engine"])
                    continue
                self.assertGreaterEqual(row["new_engine"], 0.94)
                if row["standard_uncertainty"] < 0.5 * row["spread_between_engines"] and row["engines"] >= 6:
                    self.assertLessEqual(row["new_engine"], 0.97)
                self.assertGreaterEqual(row["another_burn_of_an_engine"], 0.93)
                self.assertLess(row["former_distribution"], row["new_engine"])

    def test_stored_study_of_model_discrepancy(self) -> None:
        rows = STORED["model_discrepancy"]
        self.assertEqual({row["cases"] for row in rows}, set(study.CASES))
        for row in rows:
            with self.subTest(row=row):
                self.assertGreaterEqual(row["new_case"], 0.93)

    def test_a_part_of_the_study_of_model_discrepancy_again(self) -> None:
        for cases in (4, 20):
            again = study.discrepancy_row((cases, (0.010, 0.010), 400, 31))
            with self.subTest(cases=cases):  # with k - 2 degrees of freedom it was 0.89 for 20 cases
                self.assertGreaterEqual(again["new_case"], 0.92)

    def test_a_part_of_the_study_again(self) -> None:
        for engines in (3, 6):
            again = study.row((engines, study.SPREADS[0], 150, 77))
            with self.subTest(engines=engines):  # one standard deviation of the share is 0.018
                self.assertTrue(0.90 <= again["new_engine"] <= 0.99)

    @unittest.skipUnless(importlib.util.find_spec("statsmodels"), "statsmodels is not installed")
    def test_against_statsmodels(self) -> None:
        """The variance between engines and the consensus come from a program of other authors."""
        from numpy import array
        from statsmodels.stats.meta_analysis import combine_effects
        rng = random.Random(5)
        for index in range(60):
            engines = rng.randint(3, 15)
            result, _ = study.campaign(rng, engines, study.SPREADS[index % 2], burns=rng.randint(2, 4))
            means = array([1.0e3 * item.mean_scale for item in result.engine_summaries])
            variances = array([1.0e6 * item.modeled_variance_of_mean for item in result.engine_summaries])
            fit = combine_effects(means, variances, method_re="iterated", atol=1e-6, maxiter=5000)
            with self.subTest(index=index, engines=engines):
                self.assertAlmostEqual(1.0e-3 * fit.mean_effect_re, result.predict().centre, places=9)
                self.assertAlmostEqual(1.0e-3 * fit.sd_eff_w_re / result.consensus_standard_uncertainty, 1.0, places=4)
                self.assertAlmostEqual(1.0e-6 * max(fit.tau2, 0.0), result.between_engine_process_variance, delta=1e-9)


class Distribution(unittest.TestCase):
    """``propulsion.burns.prediction`` against Student's distribution and against chi-square quantiles of SciPy."""

    def test_equal_groups_without_measurement_errors_give_student(self) -> None:
        rng = random.Random(2)
        for count in (3, 4, 6, 15, 60):
            values = [rng.gauss(1.0, 0.01) for _ in range(count)]
            centre = fsum(values) / count
            error = sqrt(fsum((value - centre) ** 2 for value in values) / (count - 1) * (1.0 + 1.0 / count))
            parts = prediction.further_group(tuple(((value, 0.0),) for value in values))
            for coverage in (0.6, 0.9, 0.95, 0.99):
                with self.subTest(count=count, coverage=coverage):
                    exact = error * stats.t.ppf(0.5 + 0.5 * coverage, count - 1)
                    self.assertAlmostEqual(prediction.half_width(parts, centre, coverage) / exact, 1.0, delta=3e-4)
            scale, degrees = prediction.as_student(parts, centre, 0.95)
            self.assertAlmostEqual(scale / error, 1.0, delta=0.01)
            self.assertLessEqual(abs(degrees - (count - 1)), 1 + count // 20)

    def test_burns_of_one_engine_give_student(self) -> None:
        groups = (((1.0, 0.0), (1.01, 0.0)), ((1.03, 0.0), (1.02, 0.0), (1.035, 0.0)))
        squares = 0.5 * 0.01**2 + fsum((value - 1.0283333333333333) ** 2 for value in (1.03, 1.02, 1.035))
        for number, burns, centre in ((0, 2, 1.005), (1, 3, 1.0283333333333333)):
            exact = sqrt(squares / 3 * (1.0 + 1.0 / burns)) * stats.t.ppf(0.975, 3)
            self.assertAlmostEqual(prediction.half_width(prediction.further_value(groups, number), centre, 0.95) / exact, 1.0, delta=3e-4)

    def test_measurement_errors_as_large_as_the_spread(self) -> None:
        """The same distribution once more: even steps of probability, and the root search of SciPy."""
        rng = random.Random(11)
        for count, spread, error in ((4, 0.01, 0.01), (9, 0.004, 0.01), (20, 0.01, 0.01), (20, 0.02, 0.004)):
            cases = []
            for _ in range(count):
                stated = error * rng.uniform(0.5, 1.5)
                cases.append((rng.gauss(1.0, spread) + rng.gauss(0.0, stated), stated**2))
            values, variances = (np.array(column) for column in zip(*cases, strict=True))

            def weighted(between: float, values: np.ndarray = values, variances: np.ndarray = variances) -> tuple[float, float, float]:
                weights = 1.0 / (between + variances)
                mean = float((weights * values).sum() / weights.sum())
                return float((weights * (values - mean) ** 2).sum()), mean, 1.0 / float(weights.sum())

            shares = (np.arange(3000) + 0.5) / 3000
            normals = []
            for target in stats.chi2.ppf(shares, count - 1):
                between = 0.0 if weighted(0.0)[0] <= target else brentq(lambda b, target=target: weighted(b)[0] - target, 0.0, 10.0, xtol=1e-15)
                _, mean, variance = weighted(between)
                normals.append((mean, sqrt(between + variance)))
            means, errors = (np.array(column) for column in zip(*normals, strict=True))
            centre = weighted(0.0001)[1]
            parts = prediction.further_group(tuple((case,) for case in cases))
            for coverage in (0.7, 0.95):
                def beyond(h: float, coverage: float = coverage, centre: float = centre, means: np.ndarray = means, errors: np.ndarray = errors) -> float:
                    return float((stats.norm.cdf((centre + h - means) / errors) - stats.norm.cdf((centre - h - means) / errors)).mean()) - coverage

                reach = brentq(beyond, 1e-6, 5.0)
                with self.subTest(count=count, spread=spread, coverage=coverage):
                    self.assertAlmostEqual(prediction.half_width(parts, centre, coverage) / reach, 1.0, delta=3e-3)

    def test_two_uncertain_variances(self) -> None:
        """Engines with several burns: random draws of both values of chi-square."""
        result, _ = study.campaign(random.Random(3), 7, (0.006, 0.005, 0.006))
        chance = np.random.default_rng(5)
        burns = [[(item.value, item.standard_uncertainty**2) for item in result.measurements if item.engine_id == engine.engine_id]
                 for engine in result.engine_summaries]

        def solve(target: float, groups: list[list[tuple[float, float]]]) -> float:
            def squares(variance: float) -> float:
                total = 0.0
                for group in groups:
                    weights = [1.0 / (variance + own) for _, own in group]
                    mean = fsum(w * x for w, (x, _) in zip(weights, group, strict=True)) / fsum(weights)
                    total += fsum(w * (x - mean) ** 2 for w, (x, _) in zip(weights, group, strict=True))
                return total - target
            return 0.0 if squares(0.0) <= 0.0 else brentq(squares, 0.0, 100.0, xtol=1e-14)

        draws = []
        for inner, outer in zip(chance.chisquare(14, 4000), chance.chisquare(6, 4000), strict=True):
            within = solve(inner, burns)
            means = []
            for group in burns:
                weights = [1.0 / (within + own) for _, own in group]
                means.append((fsum(w * x for w, (x, _) in zip(weights, group, strict=True)) / fsum(weights), 1.0 / fsum(weights)))
            between = solve(outer, [means])
            weights = [1.0 / (between + own) for _, own in means]
            centre = fsum(w * x for w, (x, _) in zip(weights, means, strict=True)) / fsum(weights)
            draws += list(chance.normal(centre, sqrt(between + within + 1.0 / fsum(weights)), 25))
        reach = float(np.quantile(np.abs(np.array(draws) - result.consensus_scale), 0.95))
        found = result.predict()
        self.assertAlmostEqual(0.5 * (found.upper - found.lower) / reach, 1.0, delta=0.02)


class Limits(unittest.TestCase):
    def test_two_engines_give_a_reason(self) -> None:
        result, _ = study.campaign(random.Random(1), 2, study.SPREADS[0])
        for call in (result.predict, result.residual_uncertain_parameter):
            with self.subTest(call=call.__name__), self.assertRaises(DomainError) as caught:
                call()
            self.assertEqual(caught.exception.code, "too_few_groups")
            self.assertIn("one difference", str(caught.exception))
        self.assertIsNotNone(result.predict(scope=CalibrationScope.SAME_ENGINE, engine_id="E1"))
        self.assertIsNotNone(result.residual_uncertain_parameter(scope=CalibrationScope.SAME_ENGINE))

    def test_interval_of_a_measured_value_is_wider(self) -> None:
        result, _ = study.campaign(random.Random(4), 6, study.SPREADS[1])
        plain, measured = result.predict(), result.predict(measurement_standard_uncertainty=0.01)
        self.assertAlmostEqual(measured.standard_error ** 2 / (plain.standard_error ** 2 + 1e-4), 1.0, delta=0.05)
        self.assertGreater(measured.upper, plain.upper)
        self.assertIn("errors common to all measurements", plain.not_included)
        for arguments in ({"coverage": 0.2}, {"coverage": 1.0}, {"engine_id": "E1"},
                          {"scope": CalibrationScope.SAME_ENGINE}, {"scope": CalibrationScope.SAME_ENGINE, "engine_id": "?"},
                          {"measurement_standard_uncertainty": -1.0}):
            with self.subTest(arguments=arguments), self.assertRaises(DomainError):
                result.predict(**arguments)

    def test_route(self) -> None:
        answer = dispatch_calculation("/api/v1/transient/calibration", {"coverage": 0.9})
        found = answer["prediction"]["new_engine"]
        self.assertTrue(found["lower"] < answer["summary"]["consensus_scale"] < found["upper"])
        self.assertEqual(len(answer["prediction"]["another_burn"]), answer["summary"]["engine_count"])
        self.assertEqual(answer["residual_parameters"]["population"]["distribution"], "truncated-student-t")
        rows = answer["inputs"]["measurements"]
        engines = sorted({row["engine_id"] for row in rows})[:2]
        two = dispatch_calculation("/api/v1/transient/calibration",
                                   {"measurements": [row for row in rows if row["engine_id"] in engines]})
        self.assertIsNone(two["prediction"]["new_engine"])
        self.assertIn("one difference", two["prediction"]["new_engine_refused"])
        self.assertIsNone(two["residual_parameters"]["population"])


if __name__ == "__main__":
    unittest.main()
