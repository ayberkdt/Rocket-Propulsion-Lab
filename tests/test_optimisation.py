"""Constrained optimiser: quadratic problems, published test problems, scenarios, and what it says when it fails.

Independent references: the conditions of Karush, Kuhn and Tucker, SciPy's SLSQP and trust-constr, and problems with a solution on paper.
"""

from __future__ import annotations

import math
import unittest
from itertools import pairwise

import numpy as np
import pytest
from scipy.optimize import minimize

from rocket_propulsion.core.errors import ConvergenceError, DomainError, InputError
from rocket_propulsion.studies.optimisation import (
    DesignVariable,
    Evaluation,
    _bfgs,
    _Problem,
    optimise,
    quadratic_program,
)


def solve(function, limits, low, high, start, **options):
    """Optimum of a problem in x1, x2, ... with the limits as a list. No design outside the ranges may be asked for."""
    names = [f"x{k + 1}" for k in range(len(start))]

    def model(values, scenario):
        x = [values[name] for name in names]
        assert all(a <= value <= b for value, a, b in zip(x, low, high, strict=True)), x
        return Evaluation(function(x), {f"c{k + 1}": value for k, value in enumerate(limits(x))})

    return optimise(model, [DesignVariable(*item) for item in zip(names, low, high, start, strict=True)], **options)


#: Function, limits, bounds and start of problems 43, 71, 76 and 100 of Hock and Schittkowski, with their best values.
PROBLEMS = {
    "43": (lambda x: x[0] ** 2 + x[1] ** 2 + 2 * x[2] ** 2 + x[3] ** 2 - 5 * x[0] - 5 * x[1] - 21 * x[2] + 7 * x[3],
           lambda x: [x[0] ** 2 + x[1] ** 2 + x[2] ** 2 + x[3] ** 2 + x[0] - x[1] + x[2] - x[3] - 8,
                      x[0] ** 2 + 2 * x[1] ** 2 + x[2] ** 2 + 2 * x[3] ** 2 - x[0] - x[3] - 10,
                      2 * x[0] ** 2 + x[1] ** 2 + x[2] ** 2 + 2 * x[0] - x[1] - x[3] - 5], [-5.0] * 4, [5.0] * 4, [0.0] * 4, -44.0),
    "71": (lambda x: x[0] * x[3] * (x[0] + x[1] + x[2]) + x[2],
           lambda x: [25 - x[0] * x[1] * x[2] * x[3], sum(a * a for a in x) - 40, 40 - sum(a * a for a in x)],
           [1.0] * 4, [5.0] * 4, [1.0, 5.0, 5.0, 1.0], 17.0140173),
    "76": (lambda x: x[0] ** 2 + 0.5 * x[1] ** 2 + x[2] ** 2 + 0.5 * x[3] ** 2 - x[0] * x[2] + x[2] * x[3] - x[0] - 3 * x[1] + x[2] - x[3],
           lambda x: [x[0] + 2 * x[1] + x[2] + x[3] - 5, 3 * x[0] + x[1] + 2 * x[2] - x[3] - 4, 1.5 - x[1] - 4 * x[2]],
           [0.0] * 4, [10.0] * 4, [0.5] * 4, -4.681818181),
    "100": (lambda x: (x[0] - 10) ** 2 + 5 * (x[1] - 12) ** 2 + x[2] ** 4 + 3 * (x[3] - 11) ** 2 + 10 * x[4] ** 6 + 7 * x[5] ** 2 + x[6] ** 4
            - 4 * x[5] * x[6] - 10 * x[5] - 8 * x[6],
            lambda x: [(2 * x[0] ** 2 + 3 * x[1] ** 4 + x[2] + 4 * x[3] ** 2 + 5 * x[4]) / 127 - 1,
                       (7 * x[0] + 3 * x[1] + 10 * x[2] ** 2 + x[3] - x[4]) / 282 - 1,
                       (23 * x[0] + x[1] ** 2 + 6 * x[5] ** 2 - 8 * x[6]) / 196 - 1,
                       (4 * x[0] ** 2 + x[1] ** 2 - 3 * x[0] * x[1] + 2 * x[2] ** 2 + 5 * x[5] - 11 * x[6]) / 50],
            [-10.0] * 7, [10.0] * 7, [1.0, 2.0, 0.0, 4.0, 0.0, 1.0, 1.0], 680.6300573),
}


class Quadratic(unittest.TestCase):
    def test_conditions_of_an_optimum(self):
        """300 random problems with up to 7 unknowns and 24 rows, many of them touching: gradient, rows and multipliers."""
        chance = np.random.default_rng(3)
        for _ in range(300):
            size, count = int(chance.integers(1, 8)), int(chance.integers(0, 25))
            base = chance.normal(size=(size, size))
            matrix = base @ base.T + chance.choice([1e-3, 0.1, 1.0]) * np.eye(size)
            gradient, rows = 10.0 * chance.normal(size=size), chance.normal(size=(count, size))
            bounds = rows @ chance.normal(size=size) + chance.exponential(size=count) * chance.choice([0.0, 1.0], size=count)
            found = quadratic_program(matrix.tolist(), gradient.tolist(), rows.tolist(), bounds.tolist())
            x, weights = np.array(found.x), np.array(found.multipliers)
            slack = bounds - rows @ x
            self.assertLess(np.abs(matrix @ x + gradient + rows.T @ weights).max(), 1e-7)
            self.assertGreater(min(slack, default=1.0), -1e-8)
            self.assertGreaterEqual(min(weights, default=0.0), 0.0)
            self.assertLess(max(np.abs(weights * slack), default=0.0), 1e-6)

    def test_refusals(self):
        for code, given in (("infeasible", ([[1.0]], [0.0], [[1.0], [-1.0]], [-1.0, -1.0])), ("not_convex", ([[0.0]], [1.0], [], [])),
                            ("infeasible", ([[1.0]], [0.0], [[0.0]], [-1.0]))):
            with self.assertRaises(DomainError) as caught:
                quadratic_program(*given)
            self.assertEqual(caught.exception.code, code)


class Published(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.constrained_optimisation#published_problems", scope={"case": {"set": ["four problems of Hock and Schittkowski"]}},
                           oracle={"kind": "exact_solution", "revision": "published optima, and SLSQP of SciPy"})
    def test_hock_and_schittkowski(self):
        """The published values, and the same point as SciPy's program."""
        for name, (function, limits, low, high, start, best) in PROBLEMS.items():
            with self.subTest(name):
                found = solve(function, limits, low, high, start, iterations=300)
                self.assertTrue(found.converged)
                self.assertLess(found.iterations, 30)  # without the corrections for curved limits problem 43 takes two hundred
                self.assertAlmostEqual(found.objective, best, delta=2e-6 * abs(best))
                self.assertLess(found.largest_violation, 1e-6)
                other = minimize(function, start, method="SLSQP", bounds=list(zip(low, high, strict=True)), options={"ftol": 1e-12, "maxiter": 500},
                                 constraints=[{"type": "ineq", "fun": lambda x, k=k, limits=limits: -limits(list(x))[k]}
                                              for k in range(len(limits(start)))])
                self.assertAlmostEqual(other.fun, found.objective, delta=1e-5 * abs(best))
                np.testing.assert_allclose(list(found.values.values()), other.x, atol=2e-3)

    def test_price_of_a_limit(self):
        """The multiplier is what the objective loses when the limit gives way by one unit."""
        function, limits, low, high, start, _ = PROBLEMS["43"]
        found = solve(function, limits, low, high, start)
        price = {item.name: item.price for item in found.active}
        self.assertAlmostEqual(price["c1"], 1.0, delta=1e-4)
        self.assertAlmostEqual(price["c3"], 2.0, delta=1e-4)
        self.assertEqual([item.name for item in found.active], ["c3", "c1"])  # the most expensive first
        eased = solve(function, lambda x: [value - (0.001 if k == 2 else 0.0) for k, value in enumerate(limits(x))], low, high, start)
        self.assertAlmostEqual((found.objective - eased.objective) / 0.001, 2.0, delta=0.01)

    def test_curved_valley(self):
        """Rosenbrock's function inside the unit circle, against trust-constr."""
        def function(x):
            return 100.0 * (x[1] - x[0] ** 2) ** 2 + (1.0 - x[0]) ** 2 + 1.0

        found = solve(function, lambda x: [x[0] ** 2 + x[1] ** 2 - 1.0], [-1.5] * 2, [1.5] * 2, [-1.2, 1.0], iterations=300)
        other = minimize(function, [-1.2, 1.0], method="trust-constr", options={"gtol": 1e-10, "maxiter": 3000},
                         constraints=[{"type": "ineq", "fun": lambda x: 1.0 - x[0] ** 2 - x[1] ** 2}])
        self.assertAlmostEqual(found.objective, other.fun, delta=1e-6)


class Descent(unittest.TestCase):
    """How the search moves, not only where it ends."""

    def test_it_never_climbs(self):
        """Every further step leaves the objective as it is or lowers it, although the model of the objective is wrong far from the optimum."""
        def valley(x):
            return 100.0 * (x[1] - x[0] ** 2) ** 2 + (1.0 - x[0]) ** 2

        for name, function, start in (
                ("valley", valley, [-1.2, 1.0]), ("valley, other side", valley, [1.4, -1.4]),
                ("roots", lambda x: math.hypot(1.0, 3.0 * x[0]) + 0.1 * math.hypot(1.0, 20.0 * x[1]), [1.3, 1.4]),
                ("waves", lambda x: math.sin(3.0 * x[0]) + math.sin(4.0 * x[1]) + 0.1 * (x[0] ** 2 + x[1] ** 2) + 3.0, [1.0, -1.0])):
            reached = [solve(function, lambda x: [], [-1.5] * 2, [1.5] * 2, start, iterations=count).objective for count in range(1, 40)]
            with self.subTest(name):
                self.assertTrue(all(later <= earlier + 1e-12 for earlier, later in pairwise(reached)))
                self.assertLess(reached[-1], reached[0] - 0.1)

    def test_along_a_curved_ridge(self):
        """The larger of two functions that are equal on the unit circle. A step along the tangent climbs on both sides; its corrections follow the circle.

        The optimum lies at (1, 0). Without corrections the search takes hundreds of steps or gives up.
        """
        for steepness in (10.0, 100.0):
            def model(values, side, steepness=steepness):
                bend = values["x"] ** 2 + values["y"] ** 2 - 1.0
                return Evaluation(3.0 - values["x"] + (2.0 + float(side) * steepness) * bend, {})

            for start in ((math.cos(1.0), math.sin(1.0)), (math.cos(2.5), math.sin(2.5)), (0.1, 2.0)):
                with self.subTest(steepness=steepness, start=start):
                    found = optimise(model, [DesignVariable(name, -3.0, 3.0, value) for name, value in zip("xy", start, strict=True)],
                                     scenarios=("1", "-1"), objective="worst")
                    self.assertTrue(found.converged)
                    self.assertAlmostEqual(found.objective, 2.0, delta=1e-5)
                    self.assertAlmostEqual(found.values["x"], 1.0, delta=1e-4)
                    self.assertLess(found.iterations, 20)


class Slopes(unittest.TestCase):
    """Differences between designs, in variables scaled to their range."""

    @staticmethod
    def problem(model, step: float = 1e-3) -> _Problem:
        found = _Problem(model, (DesignVariable("a", 1.0, 5.0), DesignVariable("b", -2.0, 0.0)), ("first", "second"), "nominal", step, None)
        found.at([0.5, 0.5])
        return found

    @staticmethod
    def bowl(values, scenario):
        """Second-order functions; 4 and 2 are the ranges of the variables."""
        a, b, more = values["a"], values["b"], 1.0 if scenario == "first" else 2.0
        return Evaluation(more * a * a + 3.0 * a * b, {"one": a - more * b * b, "two": a * b})

    def exact(self, z):
        a, b = 1.0 + 4.0 * z[0], -2.0 + 2.0 * z[1]
        return ([{"first": 4.0 * (2.0 * a + 3.0 * b), "second": 4.0 * (4.0 * a + 3.0 * b)}, {"first": 6.0 * a, "second": 6.0 * a}],
                [[4.0, 4.0 * b, 4.0, 4.0 * b], [-4.0 * b, 2.0 * a, -8.0 * b, 2.0 * a]])

    def test_three_designs_are_exact_for_a_parabola(self):
        """Inside the range one on each side, at its ends and less than a step from them two on the inner side."""
        problem = self.problem(self.bowl)
        for z in ([0.3, 0.6], [0.0, 1.0], [1.0, 0.0], [0.0004, 0.9994]):
            found, expected = problem.slopes(z, problem.at(z), True), self.exact(z)
            for k in range(2):
                with self.subTest(z=z, variable=k):
                    for scenario, value in expected[0][k].items():
                        self.assertAlmostEqual(found[0][k][scenario], value, delta=1e-8)
                    np.testing.assert_allclose(found[1][k], expected[1][k], atol=1e-8)

    def test_two_designs_on_the_way(self):
        """The slope of the chord to the next design, or to the one before at the upper end."""
        problem = self.problem(self.bowl)
        for z, side in (([0.3, 0.6], 1.0), ([0.0, 0.0], 1.0), ([1.0, 1.0], -1.0)):
            asked = problem.evaluations
            found = problem.slopes(z, problem.at(z), False)
            for k in range(2):
                beside = [value + side * 1e-3 * (k == i) for i, value in enumerate(z)]
                chord = [(there - here) / (side * 1e-3) for there, here in zip(problem.at(beside)[1], problem.at(z)[1], strict=True)]
                np.testing.assert_allclose(found[1][k], chord, atol=1e-9)
            self.assertLessEqual(problem.evaluations - asked, 2 * 3)

    def test_beside_designs_that_do_not_exist(self):
        """Where the model refuses one side the other one is used; where it refuses both the variable is named."""
        def upper(values, scenario):
            if values["a"] > 3.0:
                raise DomainError("no such design", field="a")
            return self.bowl(values, scenario)

        def nowhere_else(values, scenario):
            if values["b"] != -1.0:
                raise DomainError("no such design", field="b")
            return self.bowl(values, scenario)

        for both_sides, delta in ((True, 1e-8), (False, 0.05)):
            problem = self.problem(upper)
            found = problem.slopes([0.5, 0.5], problem.at([0.5, 0.5]), both_sides)
            self.assertAlmostEqual(found[0][0]["first"], self.exact([0.5, 0.5])[0][0]["first"], delta=delta)
            alone = self.problem(nowhere_else)
            with self.assertRaises(ConvergenceError) as caught:
                alone.slopes([0.5, 0.5], alone.at([0.5, 0.5]), both_sides)
            self.assertEqual((caught.exception.code, caught.exception.field), ("no_derivative", "b"))


class SecondDerivatives(unittest.TestCase):
    """The matrix of the quadratic model after a step ``s`` along which the gradient changed by ``y``."""

    def test_update(self):
        """It maps the step to the change. Where that would bend the model the wrong way or hardly at all, Powell's mean keeps a fifth of the old curvature."""
        chance, damped = np.random.default_rng(4), 0
        for _ in range(40):
            size = int(chance.integers(1, 6))
            root = chance.normal(size=(size, size))
            matrix, step, change = root @ root.T + 0.1 * np.eye(size), chance.normal(size=size), chance.normal(size=size)
            found = np.array(_bfgs(matrix.tolist(), step.tolist(), change.tolist()))
            np.testing.assert_allclose(found, found.T, atol=1e-9)
            self.assertGreater(np.linalg.eigvalsh(found).min(), 0.0)
            bent, measured = step @ matrix @ step, step @ change
            if measured >= 0.2 * bent:
                np.testing.assert_allclose(found @ step, change, atol=1e-8)
            else:
                damped += 1
                self.assertAlmostEqual(step @ found @ step / bent, 0.2, delta=1e-9)
                share = 0.8 * bent / (bent - measured)
                np.testing.assert_allclose(found @ step, share * change + (1.0 - share) * matrix @ step, atol=1e-8)
        self.assertGreater(damped, 10)
        self.assertEqual(_bfgs([[1.0]], [0.0], [1.0]), [[1.0]])


class Conditions(unittest.TestCase):
    """At the end of every run the conditions of an optimum hold, checked with derivatives on paper."""

    @pytest.mark.ykn_claim("rpl.constrained_optimisation#published_problems", scope={"case": {"set": ["80 random problems"]}},
                           oracle={"kind": "hand_derivation", "revision": "conditions of Karush, Kuhn and Tucker with derivatives on paper"})
    def test_random_problems_with_scenarios(self):
        """80 curved problems with up to 6 unknowns, 5 limits and 3 scenarios."""
        chance = np.random.default_rng(1)
        for number in range(80):
            size, count, cases = int(chance.integers(1, 7)), int(chance.integers(0, 6)), int(chance.integers(1, 4))
            mode = "worst" if number % 2 else "nominal"
            centre, stiff = chance.normal(size=(cases, size)), chance.uniform(0.3, 2.0, size=(cases, size))
            plane, bend = chance.normal(size=(cases, count, size)), 0.3 * chance.normal(size=(cases, count, size))
            level = chance.uniform(0.5, 2.5, size=(cases, count))
            names = [f"x{k}" for k in range(size)]

            def model(values, scenario, names=names, centre=centre, stiff=stiff, plane=plane, bend=bend, level=level):
                x, s = np.array([values[name] for name in names]), int(scenario)
                return Evaluation(float(np.sum(stiff[s] * (x - centre[s]) ** 2) + 0.5 * np.sin(2.0 * x @ centre[s]) + 3.0),
                                  {f"g{k}": float(value) for k, value in enumerate(plane[s] @ x + bend[s] @ x**2 - level[s])})

            found = optimise(model, [DesignVariable(name, -3.0, 3.0, 0.0) for name in names], objective=mode, iterations=200,
                             scenarios=[str(s) for s in range(cases)])
            with self.subTest(number=number):
                self.assertTrue(found.converged)
                self.assertLess(found.largest_violation, 1.001e-6)
                x = np.array([found.values[name] for name in names])
                slopes = np.array([2.0 * stiff[s] * (x - centre[s]) + np.cos(2.0 * x @ centre[s]) * centre[s] for s in range(cases)])
                rest = np.zeros(size)
                for item in found.active:
                    s, k = int(item.scenario), int(item.name[1:])
                    rest += item.price * (plane[s, k] + 2.0 * bend[s, k] * x)
                    self.assertLess(item.price * abs(item.value), 1e-4, "a price for a limit that does not decide")
                inside = np.abs(x) < 3.0 - 1e-6
                if mode == "nominal":
                    self.assertLess(np.abs((slopes[0] + rest)[inside]).max(initial=0.0), 1e-3)
                else:
                    # Some mean of the slopes of those scenarios that have the largest objective balances the limits.
                    values = [found.objective_by_scenario[str(s)] for s in range(cases)]
                    top = [s for s in range(cases) if values[s] > max(values) - 1e-4]
                    table = np.vstack([slopes[top].T[inside], 1e3 * np.ones(len(top))])
                    shares = np.linalg.lstsq(table, np.append(-rest[inside], 1e3), rcond=None)[0]
                    self.assertLess(np.abs(table[:-1] @ shares + rest[inside]).max(initial=0.0), 1e-3)
                    self.assertGreater(min(shares), -1e-3)

    def test_the_search_goes_on_until_the_limit_is_reached(self):
        """The slope of the objective is balanced by the price of a limit as soon as the limit is in sight. Here that was once the
        end of the search, 3e-4 in front of the limit."""
        for a, b, c, d, level, step in ((-2.1, 1.9, -1.8, -0.63, 1.0, -1.0), (1.7, 1.6, 1.6, -0.45, 1.1, 1.0), (-1.6, 1.8, -1.6, -0.18, 0.8, -1.0)):
            with self.subTest(a=a):
                found = solve(lambda x, a=a, b=b: b * (x[0] - a) ** 2 + 0.5 * math.sin(2.0 * a * x[0]) + 3.0,
                              lambda x, c=c, d=d, level=level: [c * x[0] + d * x[0] ** 2 - level], [-3.0], [3.0], [0.0])
                self.assertTrue(found.converged)
                # The root of the limit on the side where the search began.
                root = min(np.roots([d, c, -level]).real, key=abs)
                self.assertEqual(math.copysign(1.0, root), step)
                self.assertAlmostEqual(found.values["x1"], root, delta=1e-6)

    def test_a_limit_with_a_small_slope(self):
        """One unit of the limit is worth a hundred of the objective, more than the search assumes at first: it must raise its penalty until the limit holds."""
        found = solve(lambda x: x[0] + 1.0, lambda x: [0.01 * (0.5 - x[0])], [0.0], [1.0], [0.9])
        self.assertTrue(found.converged)
        self.assertAlmostEqual(found.values["x1"], 0.5, delta=1e-4)
        self.assertAlmostEqual(found.active[0].price, 100.0, delta=1e-3)

    def test_a_start_far_outside_the_limits(self):
        """The region of the first steps cannot reach the feasible designs. The way there must not spoil the search."""
        found = solve(lambda x: (x[0] - 1.0) ** 2 + 0.1 * (x[1] + x[0]) ** 2 + 1.0,
                      lambda x: [1.0 - x[0] * x[1] / 400.0, x[0] / x[1] - 0.5], [0.5, 0.5], [60.0, 60.0], [1.0, 1.0])
        self.assertTrue(found.converged)
        self.assertLess(found.iterations, 40)
        # On the hyperbola x y = 400 with y >= 2 x, both limits decide at x = sqrt(200), or only the first one.
        curve = np.linspace(5.0, math.sqrt(200.0), 200001)
        self.assertAlmostEqual(found.objective, float(np.min((curve - 1.0) ** 2 + 0.1 * (curve + 400.0 / curve) ** 2 + 1.0)), delta=1e-4)


class Scenarios(unittest.TestCase):
    """A bar of width b and height h under a load that is known within a band: smallest area with a limited stress ``6 F l/(b h^2)``."""

    @staticmethod
    def beam(values, scenario):
        load = {"nominal": 1.0, "strong": 1.4, "weak": 0.7}[scenario]
        b, h = values["b"], values["h"]
        return Evaluation(b * h, {"stress": load / (b * h * h) - 1.0, "slender": h / (4.0 * b) - 1.0})

    VARIABLES = (DesignVariable("b", 0.05, 3.0, 1.0), DesignVariable("h", 0.05, 5.0, 2.0))

    def by_hand(self, load: float) -> float:
        """Both limits decide: h = 4 b and b h^2 = load."""
        b = (load / 16.0) ** (1.0 / 3.0)
        return 4.0 * b * b

    def test_the_worst_load_decides(self):
        nominal = optimise(self.beam, self.VARIABLES)
        self.assertAlmostEqual(nominal.objective, self.by_hand(1.0), delta=1e-6)
        safe = optimise(self.beam, self.VARIABLES, scenarios=("nominal", "strong", "weak"))
        self.assertAlmostEqual(safe.objective, self.by_hand(1.4), delta=1e-6)
        self.assertEqual({(item.name, item.scenario) for item in safe.active if item.name == "stress"}, {("stress", "strong")})
        self.assertGreater(self.beam(nominal.values, "strong").limits["stress"], 0.3)

    def test_the_largest_objective(self):
        """``max |x - a|`` over three places: the middle of the outer ones, where two scenarios weigh the same."""
        places = {"left": 1.0, "middle": 1.5, "right": 4.0}

        def model(values, scenario):
            return Evaluation((values["x"] - places[scenario]) ** 2, {})

        found = optimise(model, [DesignVariable("x", 0.0, 10.0, 9.0)], scenarios=tuple(places), objective="worst")
        self.assertAlmostEqual(found.values["x"], 2.5, delta=1e-5)
        self.assertAlmostEqual(found.objective, 2.25, delta=1e-5)
        self.assertAlmostEqual(found.objective_by_scenario["left"], found.objective_by_scenario["right"], delta=1e-4)
        self.assertTrue(found.converged)
        # In other units the objective is another number and the search the same.
        for size in (1e-6, 1e6):
            other = optimise(lambda values, scenario, size=size: Evaluation(size * model(values, scenario).objective, {}),
                             [DesignVariable("x", 0.0, 10.0, 9.0)], scenarios=tuple(places), objective="worst")
            self.assertTrue(other.converged)
            self.assertAlmostEqual(other.values["x"], found.values["x"], delta=1e-9)
            self.assertAlmostEqual(other.residual, found.residual, delta=1e-9)

    def test_many_limits_along_a_wall(self):
        """Eighty stations with one limit each: the two that touch decide."""
        places = np.linspace(0.0, 1.0, 81)

        def model(values, scenario):
            shape = values["a"] + values["c"] * places
            return Evaluation(values["a"] + 0.4 * values["c"], {f"station {k}": float(math.sin(3.0 * x) - y) for k, (x, y) in enumerate(
                zip(places, shape, strict=True))})

        found = optimise(model, [DesignVariable("a", -5.0, 5.0, 3.0), DesignVariable("c", -5.0, 5.0, 0.0)])
        self.assertTrue(found.converged)
        # Smallest straight line above the sine at x = 0.4: the tangent there, as far as the stations let it.
        self.assertAlmostEqual(found.objective, math.sin(1.2), delta=2e-4)


class StatedDerivatives(unittest.TestCase):
    """A model that knows its derivatives is asked for fewer designs and ends at the same one."""

    def setUp(self):
        self.places = {"left": -1.0, "right": 2.0}

    def model(self, values, scenario):
        a, b, place = values["a"], values["b"], self.places[scenario]
        return Evaluation(1.0 + (a - place) ** 2 + 3.0 * (b - 0.5 * a) ** 2, {"disc": a * a + b * b - 1.5, "line": place * (a + 2.0 * b) - 2.0})

    def slopes(self, values, scenario):
        a, b, place = values["a"], values["b"], self.places[scenario]
        return {"a": Evaluation(2.0 * (a - place) - 3.0 * (b - 0.5 * a), {"disc": 2.0 * a, "line": place}),
                "b": Evaluation(6.0 * (b - 0.5 * a), {"disc": 2.0 * b, "line": 2.0 * place})}

    VARIABLES = (DesignVariable("a", -3.0, 5.0, 0.3), DesignVariable("b", -2.0, 2.0, -1.0))

    def test_the_same_optimum_with_fewer_designs(self):
        for objective in ("nominal", "worst"):
            for scenarios in (("left", "right"), ("right", "left")):
                with self.subTest(objective=objective, first=scenarios[0]):
                    asked = {"scenarios": scenarios, "objective": objective}
                    plain, stated = (optimise(self.model, self.VARIABLES, derivatives=by, **asked) for by in (None, self.slopes))
                    self.assertTrue(plain.converged and stated.converged)
                    self.assertAlmostEqual(stated.objective, plain.objective, delta=1e-7)
                    for name in "ab":
                        self.assertAlmostEqual(stated.values[name], plain.values[name], delta=1e-5)
                    prices = [{(item.name, item.scenario): item.price for item in found.active} for found in (plain, stated)]
                    self.assertEqual(prices[0].keys(), prices[1].keys())
                    for key, price in prices[0].items():
                        self.assertAlmostEqual(prices[1][key], price, delta=1e-4)
                    self.assertLess(3 * stated.evaluations, plain.evaluations)

    def test_differences_where_the_model_has_none(self):
        """Derivatives that the model refuses, everywhere or in places, are replaced and change nothing."""
        def never(values, scenario):
            raise DomainError("not known", field="a")

        def sometimes(values, scenario):
            return never(values, scenario) if values["a"] > 0.5 else self.slopes(values, scenario)

        plain, refused = (optimise(self.model, self.VARIABLES, scenarios=("right",), derivatives=by) for by in (None, never))
        self.assertEqual((refused.values, refused.evaluations), (plain.values, plain.evaluations))
        mixed = optimise(self.model, self.VARIABLES, scenarios=("right",), derivatives=sometimes)
        self.assertAlmostEqual(mixed.objective, plain.objective, delta=1e-7)
        self.assertLess(mixed.evaluations, plain.evaluations)

    def test_derivatives_of_other_limits_are_an_error(self):
        def swapped(values, scenario):
            return {name: Evaluation(item.objective, dict(reversed(item.limits.items()))) for name, item in self.slopes(values, scenario).items()}

        with self.assertRaises(InputError) as caught:
            optimise(self.model, self.VARIABLES, scenarios=("left",), derivatives=swapped)
        self.assertEqual(caught.exception.code, "limits_change")


class Honesty(unittest.TestCase):
    def test_no_design_obeys_the_limits(self):
        found = solve(lambda x: x[0], lambda x: [x[0] - 1.0, 2.0 - x[0]], [0.0], [3.0], [0.5])
        self.assertFalse(found.converged)
        self.assertAlmostEqual(found.largest_violation, 0.5, delta=1e-4)
        self.assertEqual([note.code for note in found.warnings], ["no_feasible_design"])

    def test_several_optima(self):
        """A cosine with a slope: one start ends in the wrong valley, eight do not."""
        def function(x):
            return 3.0 + math.cos(x[0]) + 0.1 * x[0]

        alone = solve(function, lambda x: [], [0.0], [20.0], [15.0])
        many = solve(function, lambda x: [], [0.0], [20.0], [15.0], starts=8)
        self.assertGreater(alone.objective, many.objective + 0.5)
        self.assertIn("several_optima", [note.code for note in many.warnings])
        self.assertEqual(len(many.others), 7)
        self.assertAlmostEqual(math.sin(many.values["x1"]), 0.1, delta=1e-5)
        # The same with a negative objective. Valleys of the same depth, above zero and at zero, are no other optima.
        for shift, slope, told in ((-9.0, 0.1, True), (3.0, 0.0, False), (1.0, 0.0, False)):
            found = solve(lambda x, a=shift, b=slope: a + math.cos(x[0]) + b * x[0], lambda x: [], [0.0], [18.0], [15.0], starts=8)
            self.assertEqual("several_optima" in [note.code for note in found.warnings], told, (shift, slope))

    def test_a_start_that_ends_outside_the_limits(self):
        """The limit has a valley that stays above zero and one that does not. The objective is smaller in the first, but only the second holds a design."""
        found = solve(lambda x: 1.0 + x[0], lambda x: [math.cos(4.0 * math.pi * x[0]) + 1.5 - x[0]], [0.0], [1.0], [0.2], starts=6)
        self.assertTrue(found.converged)
        self.assertEqual((found.largest_violation < 1e-6, found.values["x1"] > 0.6), (True, True))
        lost = [item for item in found.others if item[1] > 1e-6]
        self.assertTrue(lost)
        for objective, violation in lost:
            self.assertLess(objective, found.objective)
            # The bottom of the first valley, where 4 pi sin(4 pi x) = -1.
            place = 0.25 + math.asin(1.0 / (4.0 * math.pi)) / (4.0 * math.pi)
            self.assertAlmostEqual(violation, math.cos(4.0 * math.pi * place) + 1.5 - place, delta=1e-6)

    def test_an_edge_is_found_but_not_confirmed(self):
        """Down with a slope of one and up with three: the design is right, but no derivative vanishes there, and the result says so."""
        found = solve(lambda x: 1.0 + max(0.3 - x[0], 3.0 * (x[0] - 0.3)), lambda x: [], [0.0], [1.0], [0.9])
        self.assertAlmostEqual(found.values["x1"], 0.3, delta=1e-6)
        self.assertGreater(found.residual, 0.01)
        self.assertFalse(found.converged)
        self.assertEqual([note.code for note in found.warnings], ["optimum_not_confirmed"])

    def test_the_end_of_the_range(self):
        found = solve(lambda x: -x[0] + (x[1] - 1.0) ** 2, lambda x: [], [0.0, 0.0], [2.0, 3.0], [1.0, 0.5])
        self.assertEqual((found.values["x1"], found.at_bounds), (2.0, ("x1",)))
        self.assertAlmostEqual(found.values["x2"], 1.0, delta=1e-6)
        self.assertTrue(found.converged)

    def test_designs_that_the_model_refuses(self):
        """The root of a negative number does not exist; the optimum lies next to it."""
        def model(values, scenario):
            if values["x"] < 1.0:
                raise DomainError("no such design", field="x")
            return Evaluation(values["x"] + 1.0, {})

        found = optimise(model, [DesignVariable("x", 0.0, 4.0, 3.0)])
        self.assertAlmostEqual(found.values["x"], 1.0, delta=1e-3)
        with self.assertRaisesRegex(DomainError, "no such design") as caught:
            optimise(model, [DesignVariable("x", 0.0, 4.0, 0.5)])
        self.assertEqual(caught.exception.code, "start_refused")
        some = optimise(model, [DesignVariable("x", 0.0, 4.0, 0.5)], starts=5).warnings
        self.assertRegex(next(note.message for note in some if note.code == "starts_refused"), r"^The model refused [1-4] of 5 start designs\.$")

    def test_too_few_steps(self):
        function, limits, low, high, start, _ = PROBLEMS["100"]
        found = solve(function, limits, low, high, start, iterations=8)
        self.assertFalse(found.converged)

    def test_inputs(self):
        variable = DesignVariable("x", 0.0, 1.0)
        self.assertEqual(variable.start, 0.5)

        def flat(values, scenario):
            return Evaluation(1.0, {})

        for wrong in (lambda: optimise(flat, []), lambda: optimise(flat, [variable, variable]), lambda: optimise(flat, [variable], scenarios=()),
                      lambda: optimise(flat, [variable], objective="best"),
                      lambda: optimise(lambda values, scenario: Evaluation(1.0, {f"{values['x']:.6f}": 0.0}), [variable])):
            with self.assertRaises(InputError):
                wrong()
        for wrong in (lambda: DesignVariable("x", 1.0, 1.0), lambda: DesignVariable("x", 0.0, 1.0, 2.0),
                      lambda: optimise(flat, [variable], tolerance=0.0), lambda: optimise(flat, [variable], starts=0)):
            with self.assertRaises(DomainError):
                wrong()


if __name__ == "__main__":
    unittest.main()
