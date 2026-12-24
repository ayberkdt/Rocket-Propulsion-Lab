"""Intervals for engines that were not tested: known truth, another program, and a refusal with a reason."""

from __future__ import annotations

import importlib.util
import json
import random
import unittest
from fractions import Fraction
from math import atan, pi, sqrt

from scipy import stats

from rocket_propulsion.api.routes import dispatch_calculation
from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.propulsion.burns import (
    CalibrationScope,
    DistributionKind,
    UncertainParameter,
    UncertaintyClass,
)
from rocket_propulsion.propulsion.burns.calibration import predictive_degrees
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
                self.assertTrue(0.93 <= row["new_engine"] <= 0.98)
                if row["engines"] >= 6:
                    self.assertLessEqual(row["new_engine"], 0.97)
                self.assertTrue(0.93 <= row["another_burn_of_an_engine"] <= 0.97)
                self.assertLess(row["former_distribution"], row["new_engine"])

    def test_a_part_of_the_study_again(self) -> None:
        for engines in (3, 6):
            again = study.row((engines, study.SPREADS[0], 400, 77))
            with self.subTest(engines=engines):
                self.assertTrue(0.91 <= again["new_engine"] <= 0.98)

    @unittest.skipUnless(importlib.util.find_spec("statsmodels"), "statsmodels is not installed")
    def test_against_statsmodels_and_scipy(self) -> None:
        """The variance between engines, the consensus and the half-width come from two programs of other authors."""
        from numpy import array
        from statsmodels.stats.meta_analysis import combine_effects
        rng = random.Random(5)
        for index in range(60):
            engines = rng.randint(3, 15)
            result, _ = study.campaign(rng, engines, study.SPREADS[index % 2], burns=rng.randint(2, 4))
            means = array([1.0e3 * item.mean_scale for item in result.engine_summaries])
            variances = array([1.0e6 * item.modeled_variance_of_mean for item in result.engine_summaries])
            fit = combine_effects(means, variances, method_re="iterated", atol=1e-6, maxiter=5000)
            between = 1.0e-6 * (max(fit.tau2, 0.0) + fit.sd_eff_w_re ** 2)
            within, degrees = result.within_engine_process_variance, engines - 2
            degrees = max(degrees, int((between + within) ** 2 / (
                between ** 2 / degrees + within ** 2 / result.within_degrees_of_freedom)))
            half = stats.t.ppf(0.975, degrees) * sqrt(between + within)
            found = result.predict()
            with self.subTest(index=index, engines=engines):
                self.assertAlmostEqual(1.0e-3 * fit.mean_effect_re, found.centre, places=9)
                self.assertAlmostEqual(0.5 * (found.upper - found.lower) / half, 1.0, places=5)
                self.assertEqual(found.degrees_of_freedom, degrees)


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

    def test_degrees_of_freedom(self) -> None:
        """All of the variance between engines leaves ``k - 2``, all of it between burns ``N - k``."""
        self.assertEqual(predictive_degrees(6, "engine", between=1.0, sampling=False), 4)
        self.assertEqual(predictive_degrees(6, "engine", between=0.0, within=1.0, within_degrees=12, sampling=False), 12)
        self.assertEqual(predictive_degrees(6, "engine", between=1.0, within=1.0, within_degrees=12, sampling=False), 12)
        self.assertEqual(predictive_degrees(3, "engine", between=1.0, within=1e-6, within_degrees=6, sampling=False), 1)
        with self.assertRaises(DomainError):
            predictive_degrees(3, "engine", between=1.0, within=1e-6, within_degrees=6, sampling=True)
        self.assertEqual(predictive_degrees(3, "engine", between=0.0, within=0.0, sampling=False), 1)

    def test_interval_of_a_measured_value_is_wider(self) -> None:
        result, _ = study.campaign(random.Random(4), 6, study.SPREADS[1])
        plain, measured = result.predict(), result.predict(measurement_standard_uncertainty=0.01)
        self.assertAlmostEqual(measured.standard_error ** 2, plain.standard_error ** 2 + 1e-4, places=12)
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
