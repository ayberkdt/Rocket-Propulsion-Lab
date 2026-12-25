"""Study R-4: networks, proofs and the pairing of modes, on cases whose answer is known."""

from __future__ import annotations

import json
import math
import unittest
from importlib.util import find_spec

if not (find_spec("numpy") and find_spec("scipy") and find_spec("flint")):
    raise unittest.SkipTest("the study needs numpy, scipy and python-flint")

import numpy as np

from research.r4_mode_searches import methods, proof, study
from research.r4_mode_searches.problems import FAMILIES, Duct, Flame, Network, Tube, draw


def pipe(*elements: Duct | Flame | Tube, inlet: float = 1.0, outlet: float = 1.0, coupling: float = 0.0) -> Network:
    return Network("known", 0, elements, inlet, outlet, (-0.5, 0.5, 1.0, 10.0), coupling)


class KnownNetworks(unittest.TestCase):
    def test_a_closed_pipe(self) -> None:
        found = proof.prove(pipe(Duct(0.3, 1.0, 1.0), Duct(0.7, 1.0, 1.0)), [])
        np.testing.assert_allclose(found.zeros, [1j * math.pi, 2j * math.pi, 3j * math.pi], atol=1e-14)
        self.assertEqual(found.winding, 3)

    def test_an_open_end_that_loses_energy(self) -> None:
        # exp(-2 s) R1 R2 = 1
        found = proof.prove(pipe(Duct(1.0, 1.0, 1.0), inlet=0.9, outlet=-0.8), [])
        rate = 0.5 * math.log(0.9 * 0.8)
        np.testing.assert_allclose(found.zeros, [complex(rate, (k + 0.5) * math.pi) for k in range(3)], atol=1e-14)

    def test_two_cans_without_a_flame(self) -> None:
        # The difference of the pressures feels the gap: tanh s = -2 y between closed ends, the sum does not.
        gap = 0.05
        found = proof.prove(pipe(Duct(1.0, 1.0, 1.0), coupling=gap), [])
        slow = -math.atanh(2.0 * gap)
        exact = sorted([complex(rate, k * math.pi) for k in (1, 2, 3) for rate in (0.0, slow)], key=lambda z: (z.imag, z.real))
        np.testing.assert_allclose(sorted(found.zeros, key=lambda z: (round(z.imag, 6), z.real)), exact, atol=1e-13)

    def test_two_identical_modes_cannot_be_proven(self) -> None:
        with self.assertRaises(proof.NotProven):
            proof.prove(pipe(Duct(1.0, 1.0, 1.0), coupling=1e-60), [])


class DrawnNetworks(unittest.TestCase):
    def test_function_and_matrix_vanish_together(self) -> None:
        for family in FAMILIES:
            for number in (0, 1):
                with self.subTest(family=family, number=number):
                    network = draw(family, number)
                    self.assertEqual(network, draw(family, number))
                    zeros = proof.prove(network, []).zeros
                    self.assertGreater(len(zeros), 1)
                    for zero in zeros:
                        sizes = np.linalg.svd(network.matrix(zero), compute_uv=False)
                        self.assertLess(sizes[-1], 1e-13 * sizes[0])
                    away = np.linalg.svd(network.matrix(zeros[0] + 0.05j), compute_uv=False)
                    self.assertGreater(away[-1], 1e-6 * away[0])

    def test_the_methods_find_an_easy_set(self) -> None:
        network = draw("long delays", 3)
        zeros = proof.prove(network, []).zeros
        for values in (methods.contour_integral(network, 6, 64), methods.counted_search(network), methods.start_grid(network, (12, 12))):
            self.assertEqual(study.judge(zeros, values), {"missed": [], "spurious": 0, "fastest_missed": False})


class Judgement(unittest.TestCase):
    ZEROS = (1.0 + 5.0j, -1.0 + 7.0j, -1.0 + 7.0001j)

    def test_pairs_are_one_to_one(self) -> None:
        self.assertEqual(study.judge(self.ZEROS, [1.0 + 5.001j, -1.0 + 7.0j]), {"missed": [2], "spurious": 0, "fastest_missed": False})
        self.assertEqual(study.judge(self.ZEROS, [-1.0 + 7.0j, -1.0 + 7.0j, 3.0 + 9.0j]),
                         {"missed": [0], "spurious": 1, "fastest_missed": True})
        self.assertEqual(study.judge(self.ZEROS, []), {"missed": [0, 1, 2], "spurious": 0, "fastest_missed": True})

    def test_rule(self) -> None:
        for low, high, outcome in ((0.012, 0.05, "supported"), (0.0, 0.009, "refuted"), (0.004, 0.02, "open")):
            self.assertEqual(study.decide({"low": low, "high": high}), outcome)


class Stored(unittest.TestCase):
    """The result in the repository, and what the report says about it."""

    DATA = json.loads(study.RESULT.read_text("utf-8"))

    def missed(self, method: str) -> list[int]:
        return [family["methods"][method]["all"]["missed"] for family in self.DATA["families"].values()]

    def test_it_belongs_to_declaration_and_code(self) -> None:
        self.assertEqual(study.problems_with_the_result(), [])
        self.assertEqual(self.DATA["decision"]["outcome"], "supported")

    def test_every_network_is_proven_twice(self) -> None:
        for name, family in self.DATA["families"].items():
            with self.subTest(family=name):
                self.assertEqual((family["problems"], family["proven"], family["same_with_320_bits"]), (300, 300, 300))
                self.assertTrue(13.5 < family["proof_over_search"] < 23.5)

    def test_what_the_report_says_about_each_method(self) -> None:
        self.assertEqual(self.missed("counted search"), [0, 0, 0])
        self.assertEqual(self.missed("contour integral, tutorials")[:2], [1, 0])
        self.assertAlmostEqual(self.DATA["families"]["two cans"]["methods"]["contour integral, tutorials"]["all"]["share"], 0.05, delta=0.005)
        self.assertGreater(self.missed("contour integral, known count")[0], 0.5 * self.missed("contour integral, defaults")[0])
        self.assertTrue(all(family["methods"]["start grid"]["isolated"]["missed"] == 0 for family in self.DATA["families"].values()))
        self.assertTrue(all(method["refused"] == 0 for family in self.DATA["families"].values() for method in family["methods"].values()))


if __name__ == "__main__":
    unittest.main()
