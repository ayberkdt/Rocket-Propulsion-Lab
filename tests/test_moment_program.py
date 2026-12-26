"""The written-out balances give the bits of the loops."""

from __future__ import annotations

import math
import random
import unittest
from fractions import Fraction
from unittest import mock

from rocket_propulsion.thermochemistry import gibbs, moment_program
from rocket_propulsion.thermochemistry.equilibrium import (
    EquilibriumProblem,
    LocalEquilibriumProvider,
)
from rocket_propulsion.thermochemistry.starting_mixtures import Formulas, Mixtures


def systems(source: random.Random, count: int):
    """Balances of random species over one to four elements, some with an amount of zero."""
    while count:
        elements = source.randint(1, 4)
        columns = [tuple(Fraction(source.choice((1, 2))) if i == element else Fraction(0) for i in range(elements)) for element in range(elements)]
        for _ in range(source.randint(1, 9)):
            column = tuple(Fraction(source.choice((0, 0, 1, 1, 2, 3, Fraction(39, 20)))) for _ in range(elements))
            columns += [column] if any(column) else []
        mixtures = Mixtures(Formulas(tuple(columns)), tuple(Fraction(source.randint(1, 3)) for _ in range(elements)))
        corners = [corner for corner in mixtures.corners if len(columns) > elements]
        if corners:
            count -= 1
            yield gibbs._MomentSystem(source.choice(corners))


class SameBits(unittest.TestCase):
    def test_random_species(self) -> None:
        source, empty = random.Random(5), 0
        for system in systems(source, 150):
            empty += not all(system.occupied)
            for at_pressure in (True, False):
                balance, weigh = moment_program.program(system.columns, system.occupied, at_pressure)
                for _ in range(6):
                    base = [source.uniform(-60.0, 60.0) for _ in system.columns]
                    state = [source.uniform(-20.0, 20.0) for _ in range(system.size + at_pressure)]
                    weights = system.weights(base, state, at_pressure)
                    self.assertEqual(repr(weigh(base, state)), repr(weights))
                    total = state[-1] if at_pressure else None
                    self.assertEqual(repr(balance(weights, system.log_amounts, total)), repr(system.evaluate(weights, total)))
        self.assertGreater(empty, 10)

    def test_a_basis_is_written_out_once_it_is_used_often(self) -> None:
        reactants = {"CH4(L)": 1.0, "O2(L)": 1.7}
        problems = [EquilibriumProblem.tp(reactants, temperature_k=1500.0 + 40.0 * k, pressure_pa=2e6) for k in range(30)]
        provider = LocalEquilibriumProvider()
        answers = []
        for limit in (10**9, 0, moment_program.WORTHWHILE):
            gibbs._usage.cache_clear()
            with mock.patch.object(gibbs, "WORTHWHILE", limit), mock.patch.object(gibbs, "program", side_effect=moment_program.program) as written:
                answers.append([provider.solve(problem) for problem in problems])
                self.assertEqual(written.called, limit < 10**9)
                self.assertLess(written.call_count, 12)
        gibbs._usage.cache_clear()
        self.assertEqual(answers[0], answers[1])
        self.assertEqual(answers[0], answers[2])
        self.assertTrue(math.isfinite(answers[0][0].gamma))


if __name__ == "__main__":
    unittest.main()
