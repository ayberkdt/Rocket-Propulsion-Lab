"""The written-out mechanism against the loops over its table: the same numbers to the last bit."""

from __future__ import annotations

import random
import unittest
from collections.abc import Sequence
from math import exp, fsum, log

from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.thermochemistry.kinetics import (
    ArrheniusRate,
    Mechanism,
    Reaction,
    ThirdBody,
    TroeFalloff,
    _compile,
    _forward_constant,
)
from rocket_propulsion.thermochemistry.kinetics_mechanisms import gri30_h2o2_mechanism
from rocket_propulsion.thermochemistry.mixtures import REFERENCE_PRESSURE_PA
from rocket_propulsion.thermochemistry.nasa_polynomials import UNIVERSAL_GAS_CONSTANT_J_MOL_K
from rocket_propulsion.thermochemistry.rate_program import ReactionTable, program
from rocket_propulsion.thermochemistry.species import get_species


class Loops:
    """The same functions as loops over the reactions, which is how the equations read."""

    def __init__(self, mechanism: Mechanism) -> None:
        index = {key: position for position, key in enumerate(mechanism.species)}
        self.species, self.size, self.reactions = [get_species(key) for key in mechanism.species], len(mechanism.species), mechanism.reactions
        self.reactants = [[(index[key], count) for key, count in reaction.reactants] for reaction in mechanism.reactions]
        self.products = [[(index[key], count) for key, count in reaction.products] for reaction in mechanism.reactions]
        self.net = [[(index[key], change) for key, change in reaction.net_stoichiometry.items()] for reaction in mechanism.reactions]
        self.efficiencies: list[list[float] | None] = []
        for reaction in mechanism.reactions:
            if reaction.third_body is None:
                self.efficiencies.append(None)
                continue
            given = dict(reaction.third_body.efficiencies)
            self.efficiencies.append([given.get(key, reaction.third_body.default_efficiency) for key in mechanism.species])

    def thermo(self, t: float) -> tuple[list[float], list[float], list[float]]:
        heat, enthalpy, entropy = [], [], []
        for species in self.species:
            part = next(item for item in species.intervals if t < item.maximum_temperature_k or item is species.intervals[-1])
            a1, a2, a3, a4, a5, a6, a7, b1, b2 = part.coefficients
            inverse, inverse2, log_t, t2, t3, t4 = 1.0 / t, 1.0 / (t * t), log(t), t * t, t * t * t, t * t * t * t
            heat.append(a1 * inverse2 + a2 * inverse + a3 + a4 * t + a5 * t2 + a6 * t3 + a7 * t4)
            enthalpy.append(-a1 * inverse2 + a2 * log_t * inverse + a3 + a4 * t / 2.0 + a5 * t2 / 3.0 + a6 * t3 / 4.0 + a7 * t4 / 5.0 + b1 * inverse)
            entropy.append(-a1 * inverse2 / 2.0 - a2 * inverse + a3 * log_t + a4 * t + a5 * t2 / 2.0 + a6 * t3 / 3.0 + a7 * t4 / 4.0 + b2)
        return heat, enthalpy, entropy

    def equilibrium_constants(self, t: float, h: Sequence[float], s: Sequence[float]) -> list[float]:
        scale = log(REFERENCE_PRESSURE_PA / (UNIVERSAL_GAS_CONSTANT_J_MOL_K * t))
        return [exp(min(-fsum(change * (h[i] - s[i]) for i, change in net) + sum(change for _, change in net) * scale, 700.0)) for net in self.net]

    def _body(self, j: int, c: Sequence[float]) -> float | None:
        efficiencies = self.efficiencies[j]
        return None if efficiencies is None else fsum(a * b for a, b in zip(efficiencies, c, strict=True))

    def rates(self, t: float, c: Sequence[float], multiplier: float, constants: Sequence[float]) -> tuple[list[float], ...]:
        coefficients, forward, reverse, made = [], [], [], [0.0] * self.size
        for j, reaction in enumerate(self.reactions):
            third = self._body(j, c)
            k = _forward_constant(reaction, t, third)[0] * multiplier
            ahead, back = k, k / constants[j]
            for i, order in self.reactants[j]:
                ahead *= c[i] ** order
            for i, order in self.products[j]:
                back *= c[i] ** order
            if third is not None and reaction.falloff is None:
                ahead, back = ahead * third, back * third
            coefficients.append(k)
            forward.append(ahead)
            reverse.append(back)
            for i, change in self.net[j]:
                made[i] += change * (ahead - back)
        return coefficients, forward, reverse, made

    def rates_jacobian(self, t: float, c: Sequence[float], multiplier: float, constants: Sequence[float]) -> list[list[float]]:
        def product(orders: Sequence[tuple[int, int]], without: int | None = None) -> float:
            value = 1.0 if without is None else self._slope(orders, without, c)
            for i, order in orders:
                if i != without:
                    value *= c[i] ** order
            return value

        found = [[0.0] * self.size for _ in range(self.size)]
        for j, reaction in enumerate(self.reactions):
            third = self._body(j, c)
            k, slope = (value * multiplier for value in _forward_constant(reaction, t, third))
            inverse = 1.0 / constants[j]
            simple = third is not None and reaction.falloff is None
            factor = third if third is not None and simple else 1.0
            change = [0.0] * self.size
            for orders, sign in ((self.reactants[j], 1.0), (self.products[j], -inverse)):
                for i in {i for i, _ in orders}:
                    change[i] += sign * k * factor * product(orders, i)
            efficiencies = self.efficiencies[j]
            if efficiencies is not None:
                difference = product(self.reactants[j]) - inverse * product(self.products[j])
                for i in range(self.size):
                    change[i] += (k if simple else slope) * efficiencies[i] * difference
            for i, count in self.net[j]:
                found[i] = [value + count * other for value, other in zip(found[i], change, strict=True)]
        return found

    @staticmethod
    def _slope(orders: Sequence[tuple[int, int]], k: int, c: Sequence[float]) -> float:
        order = sum(count for i, count in orders if i == k)
        return order * c[k] ** (order - 1)


def odd_mechanism() -> Mechanism:
    """Reactions that the real ones do not have: three molecules of one kind, bodies without effect, no exponent, no energy, a species on both sides."""
    fast, plain = ArrheniusRate(3.0e2, -1.5, 2.0e4), ArrheniusRate(7.0, 0.0, 0.0)
    return Mechanism("odd", ("H2", "O2", "H2O", "OH", "H", "N2"), (
        Reaction("3H=H+H2", (("H", 3),), (("H", 1), ("H2", 1)), fast),
        Reaction("2H2+O2=2H2O", (("H2", 2), ("O2", 1)), (("H2O", 2),), plain),
        Reaction("H2+M=2H+M", (("H2", 1),), (("H", 2),), ArrheniusRate(5.0, 0.5, -1.0e3), ThirdBody((("N2", 0.0), ("H2O", 12.0)))),
        Reaction("OH+H(+M)=H2O(+M)", (("OH", 1), ("H", 1)), (("H2O", 1),), fast, ThirdBody((("H2", 2.5),), 0.0), TroeFalloff(ArrheniusRate(9.0e3, -1.0, 1.0e3), 0.6, 100.0, 1.0e3, 2.0e3)),
        Reaction("2OH=H2+O2", (("OH", 2),), (("H2", 1), ("O2", 1)), ArrheniusRate(2.0, 1.0, 5.0e3)),
    ))


class ProgramTests(unittest.TestCase):
    def test_every_number_is_the_one_of_the_loops(self) -> None:
        random_numbers = random.Random(20261226)
        for name, mechanism in (("hydrogen and oxygen", gri30_h2o2_mechanism()), ("with nitrogen", gri30_h2o2_mechanism(True)), ("odd", odd_mechanism())):
            loops, written = Loops(mechanism), _compile(mechanism)
            coldest = max(species.minimum_temperature_k for species in loops.species)
            for _ in range(300):
                temperature = random_numbers.uniform(coldest, 6000.0)
                concentrations = [10.0 ** random_numbers.uniform(-9.0, 3.0) if random_numbers.random() > 0.15 else 0.0 for _ in mechanism.species]
                multiplier = random_numbers.choice((1.0, 0.0, 1.7))
                state = loops.thermo(temperature)
                constants = loops.equilibrium_constants(temperature, *state[1:])
                with self.subTest(mechanism=name, temperature=temperature):
                    self.assertEqual(written.thermo(temperature), state)
                    self.assertEqual(written.equilibrium_constants(temperature, *state[1:]), constants)
                    self.assertEqual(written.rates(temperature, concentrations, multiplier, constants), loops.rates(temperature, concentrations, multiplier, constants))
                    self.assertEqual(written.rates_jacobian(temperature, concentrations, multiplier, constants), loops.rates_jacobian(temperature, concentrations, multiplier, constants))

    def test_the_edges_of_the_data(self) -> None:
        mechanism = gri30_h2o2_mechanism()
        loops, written = Loops(mechanism), _compile(mechanism)
        for temperature in (300.0, 1000.0, 6000.0):
            self.assertEqual(written.thermo(temperature), loops.thermo(temperature))
        for temperature, named in ((250.0, "HO2"), (150.0, "H2"), (6000.1, "H2")):
            with self.assertRaises(DomainError) as caught:
                written.thermo(temperature)
            self.assertEqual((caught.exception.code, caught.exception.details["species"]), ("property_temperature_out_of_range", named))
        for temperature in (0.0, -1.0, float("nan"), float("inf")):
            with self.assertRaises(DomainError):
                written.thermo(temperature)

    def test_only_finite_numbers_are_written(self) -> None:
        table = ReactionTable([(0, 1)], [(0, 1)], [(0, 0)], None, (float("inf"), 0.0, 0.0), None)
        with self.assertRaises(InputError):
            program([get_species("H2")], [table])


if __name__ == "__main__":
    unittest.main()
