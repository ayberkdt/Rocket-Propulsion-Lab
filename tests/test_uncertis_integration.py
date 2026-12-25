"""The optional connection to Uncertis: closed forms for dependent inputs, and a clear answer without it."""

from __future__ import annotations

import importlib.util
import os
import sys
import unittest
from functools import partial
from unittest import mock

from rocket_propulsion.api.routes import dispatch_calculation
from rocket_propulsion.core.errors import FeatureUnavailableError, InputError
from rocket_propulsion.integrations.uncertis import _LogUniform, as_model, dependent_sensitivity
from rocket_propulsion.propulsion.burns import (
    CorrelationModel,
    DistributionKind,
    UncertainParameter,
    UncertaintyClass,
)

if os.environ.get("UNCERTIS_SOURCE"):
    sys.path.insert(0, os.environ["UNCERTIS_SOURCE"])
INSTALLED = importlib.util.find_spec("uncertis") is not None


def normal(name: str, mean: float, sigma: float) -> UncertainParameter:
    return UncertainParameter(name, mean, mean - 8.0 * sigma, mean + 8.0 * sigma, DistributionKind.TRUNCATED_NORMAL,
                              UncertaintyClass.ALEATORY, "test", "test", sigma)


class WithoutUncertis(unittest.TestCase):
    def test_the_answer_names_the_missing_package(self) -> None:
        with (mock.patch("rocket_propulsion.integrations.uncertis.import_module", side_effect=ImportError),
              self.assertRaises(FeatureUnavailableError) as caught):
            as_model(lambda request: request, (normal("a", 1.0, 0.1),), outputs={"y": "a"})
        self.assertEqual(caught.exception.code, "uncertis_not_installed")
        self.assertIn("Uncertis", str(caught.exception))


class LogUniform(unittest.TestCase):
    def test_moments_and_quantiles_are_those_of_the_density(self) -> None:
        law, steps = _LogUniform(0.5, 8.0), 20_000
        width = (law.upper - law.lower) / steps
        middle = [law.lower + (k + 0.5) * width for k in range(steps)]
        for name, found, expected in (("one", sum(map(law.pdf, middle)) * width, 1.0), ("mean", sum(x * law.pdf(x) for x in middle) * width, law.mean),
                                      ("variance", sum((x - law.mean) ** 2 * law.pdf(x) for x in middle) * width, law.variance)):
            with self.subTest(name):
                self.assertAlmostEqual(found / expected, 1.0, delta=1e-6)
        for probability in (0.0, 0.1, 0.5, 1.0):
            self.assertAlmostEqual(law.cdf(law.quantile(probability)), probability, places=12)
        self.assertEqual((law.pdf(0.4), law.pdf(9.0), law.cdf(0.4), law.cdf(9.0)), (0.0, 0.0, 0.0, 1.0))


@unittest.skipUnless(INSTALLED, "Uncertis is not installed (UNCERTIS_SOURCE may name its source folder)")
class DependentInputs(unittest.TestCase):
    NAMES = ("a", "b", "c")

    def test_linear_model_against_the_closed_form(self) -> None:
        """Three dependent normal inputs and ``y = 2 a - b + 0.5 c``."""
        from uncertis.uq.sensitivity.shapley import linear_gaussian_shapley
        weights, sigmas = (2.0, -1.0, 0.5), (0.3, 0.5, 0.8)
        matrix = ((1.0, 0.6, 0.0), (0.6, 1.0, -0.4), (0.0, -0.4, 1.0))
        model = as_model(lambda request: {"y": [sum(w * request[name] for w, name in zip(weights, self.NAMES))]},
                         tuple(normal(name, 1.0, sigma) for name, sigma in zip(self.NAMES, sigmas)),
                         outputs={"out": "y/0"}, correlation=CorrelationModel(self.NAMES, matrix, "test", "test"))
        found = dependent_sensitivity(model, "out", seed=3, variance_samples=8000, outer_samples=1200)
        exact = linear_gaussian_shapley(weights, tuple(
            tuple(matrix[i][j] * sigmas[i] * sigmas[j] for j in range(3)) for i in range(3)))
        # The closed form itself, written out for two inputs: b1^2 s1^2 (1 - r^2/2) + r b1 b2 s1 s2 + b2^2 s2^2 r^2/2.
        first = 4.0 * 0.09 * (1.0 - 0.18) + 0.6 * 2.0 * -1.0 * 0.3 * 0.5 + 0.25 * 0.18
        second = 0.25 * (1.0 - 0.18) + 0.6 * 2.0 * -1.0 * 0.3 * 0.5 + 4.0 * 0.09 * 0.18
        pair = linear_gaussian_shapley((2.0, -1.0), ((0.09, 0.09), (0.09, 0.25)))
        self.assertAlmostEqual(pair[0], first / (first + second), places=12)
        self.assertAlmostEqual(sum(found.effects), 1.0, places=12)
        for effect, error, true in zip(found.effects, found.standard_errors, exact):
            self.assertLess(abs(effect - true), 4.0 * error)
            self.assertLess(error, 0.03)
        self.assertEqual(found.evaluations, 8000 + 6 * 1200 * 3)

    def test_a_route_whose_inputs_depend_on_each_other(self) -> None:
        """Pressure and temperature of a chamber rise together, and the mass flow goes with ``p/sqrt(T)``."""
        parameters = (UncertainParameter("chamber_pressure_pa", 7.0e6, 6.6e6, 7.4e6, DistributionKind.UNIFORM,
                                         UncertaintyClass.ALEATORY, "test", "test"),
                      UncertainParameter("chamber_temperature_k", 3400.0, 3200.0, 3600.0, DistributionKind.TRIANGULAR,
                                         UncertaintyClass.EPISTEMIC, "test", "test"))
        correlation = CorrelationModel(("chamber_temperature_k", "chamber_pressure_pa"),
                                       ((1.0, 0.5), (0.5, 1.0)), "test", "test")
        model = as_model(partial(dispatch_calculation, "/api/v1/nozzle"), parameters,
                         base={"gamma": 1.2, "gas_constant_j_kg_k": 380.0, "throat_area_m2": 0.01, "area_ratio": 20.0,
                               "ambient_pressure_pa": 0.0},
                         outputs={"flow": "mass_flow_kg_s"}, correlation=correlation)
        found = dependent_sensitivity(model, "flow", variance_samples=400, outer_samples=60)
        self.assertEqual(found.names, ("chamber_pressure_pa", "chamber_temperature_k"))
        self.assertAlmostEqual(sum(found.effects), 1.0, places=12)
        self.assertGreater(found.variance, 0.0)

    def test_every_distribution_has_the_quantiles_of_the_package(self) -> None:
        shapes = (("a", DistributionKind.UNIFORM, None, None), ("b", DistributionKind.TRIANGULAR, None, None),
                  ("c", DistributionKind.LOG_UNIFORM, None, None), ("d", DistributionKind.TRUNCATED_NORMAL, 0.2, None),
                  ("e", DistributionKind.TRUNCATED_STUDENT_T, 0.1, 3))
        parameters = tuple(UncertainParameter(name, 1.1, 0.7, 1.9, kind, UncertaintyClass.ALEATORY, "t", "t", sigma, degrees)
                           for name, kind, sigma, degrees in shapes)
        model = as_model(dict, parameters, outputs={"a": "a"})
        for parameter, item in zip(parameters, model.inputs.inputs):
            for probability in (0.01, 0.3, 0.5, 0.9, 0.999):
                with self.subTest(kind=parameter.distribution, probability=probability):
                    self.assertAlmostEqual(item.distribution.quantile(probability),
                                           parameter.value_at_probability(probability), places=9)

    def test_refusals(self) -> None:
        pair = (normal("a", 1.0, 0.1), normal("b", 1.0, 0.1))
        with self.assertRaises(InputError):
            as_model(dict, pair, outputs={"y": "a"}, base={"a": 1.0})
        with self.assertRaises(InputError):
            as_model(dict, pair, outputs={})
        with self.assertRaises(InputError):
            as_model(dict, pair, outputs={"y": "a"},
                     correlation=CorrelationModel(("a", "c"), ((1.0, 0.1), (0.1, 1.0)), "t", "t"))
        with self.assertRaises(InputError):
            as_model(dict, pair, outputs={"y": "missing"}).evaluate((1.0, 1.0))


if __name__ == "__main__":
    unittest.main()
