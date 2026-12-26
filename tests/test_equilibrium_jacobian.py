"""Independent high-precision checks of the Gibbs element-balance Jacobian."""

import unittest
from fractions import Fraction
from itertools import permutations
from math import log

import mpmath as mp

from rocket_propulsion.thermochemistry import get_species
from rocket_propulsion.thermochemistry.gibbs import IdealGasEquilibrium, _MomentSystem


class EquilibriumJacobianAttacks(unittest.TestCase):
    def test_jacobian_matches_independent_high_precision_residuals(self):
        candidates = tuple(
            get_species(key) for key in ("H2", "O2", "H2O", "OH", "H", "O", "CO", "CO2", "CH4")
        )
        inventory = {"C": 1, "H": 4, "O": 4}
        for order in permutations(inventory):
            for at_pressure in (False, True):
                with self.subTest(elements=order, at_pressure=at_pressure), mp.workdps(90):
                    model = IdealGasEquilibrium(
                        {element: Fraction(inventory[element]) for element in order}, candidates
                    )
                    vertex = next(vertex for vertex in model.mixtures.corners if min(vertex.amounts) > 0)
                    moment = _MomentSystem(vertex)
                    atoms = mp.matrix([
                        [dict(species.formula).get(element, 0) for species in model.species]
                        for element in order
                    ])
                    basis = mp.matrix([
                        [atoms[i, j] for j in vertex.basis.indices] for i in range(len(order))
                    ])
                    transform = basis ** -1
                    columns = transform * atoms
                    targets = transform * mp.matrix([
                        mp.mpf(inventory[element]) / max(inventory.values()) for element in order
                    ])
                    base = tuple(log(i + 1) for i in range(len(model.species)))
                    state = (0.23, -0.19, 0.51) + ((-0.2,) if at_pressure else ())

                    def residual(
                        parameters, *, at_pressure=at_pressure, base=base, columns=columns, targets=targets
                    ):
                        offset = parameters[-1] if at_pressure else 0
                        amounts = [
                            mp.exp(base[j] + offset + mp.fsum(
                                columns[i, j] * parameters[i] for i in range(columns.rows)
                            ))
                            for j in range(len(base))
                        ]
                        values = []
                        for i in range(columns.rows):
                            positive = mp.fsum(
                                max(0, columns[i, j]) * amount for j, amount in enumerate(amounts)
                            )
                            negative = mp.fsum(
                                max(0, -columns[i, j]) * amount for j, amount in enumerate(amounts)
                            )
                            values.append(mp.log(positive) - mp.log(negative + targets[i]))
                        if at_pressure:
                            values.append(mp.log(mp.fsum(amounts)) - offset)
                        return values

                    baseline = tuple(map(mp.mpf, state))
                    expected = residual(baseline)
                    value, jacobian, _ = moment.evaluate(
                        moment.weights(base, state, at_pressure), state[-1] if at_pressure else None
                    )
                    for row in range(len(value)):
                        self.assertAlmostEqual(value[row], float(expected[row]), delta=2e-13)
                        for column in range(len(state)):
                            def perturb(
                                coordinate, *, row=row, column=column, baseline=baseline, residual=residual
                            ):
                                sample = list(baseline)
                                sample[column] = coordinate
                                return residual(sample)[row]

                            slope = mp.diff(perturb, baseline[column])
                            self.assertAlmostEqual(jacobian[row][column], float(slope), delta=2e-12)
