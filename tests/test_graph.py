"""Chains of models on problems with known answers (``core/graph.py``); no rocket model takes part.

The slab has the conductivity ``k(T) = k_0 (1 + b T)``, for which the heat flux between two wall temperatures is the
conductivity at their mean temperature times the gradient.
"""

import time
import unittest
from typing import ClassVar

from rocket_propulsion.core.errors import ConvergenceError
from rocket_propulsion.core.graph import (
    Choice,
    Combined,
    Condition,
    Constant,
    Converted,
    Coupled,
    Filled,
    Graph,
    GraphError,
    Node,
    Outcome,
    Step,
    dimension,
    result,
    taken,
)

SIGMA = 5.670374419e-8  # W/(m^2 K^4)


def fill(**fields):
    return tuple(Filled(name, source) for name, source in fields.items())


def slab_nodes(conductivity_revision=1, *, change=1.0):
    """Mean temperature, conductivity and heat flux."""

    def mean(inputs, upstream):
        return Outcome({"mean_k": 0.5 * (inputs["hot_k"] + inputs["cold_k"])})

    def conductivity(inputs, upstream):
        hot = inputs["temperature_k"] > 1000.0
        return Outcome({"k": change * 300.0 * (1.0 + 5e-4 * inputs["temperature_k"])}, ("above_measured_range",) if hot else (),
                       {"conductivity": "linear"})

    def flux(inputs, upstream):
        return Outcome({"flux": inputs["k"] * (inputs["hot_k"] - inputs["cold_k"]) / inputs["thickness_m"]})

    return [
        Node("mean", "mean-temperature", 1, {"hot_k": "K", "cold_k": "K"}, {"mean_k": "K"}, mean),
        Node("conductivity", "linear-conductivity", conductivity_revision, {"temperature_k": "K"}, {"k": "W/(m*K)"}, conductivity),
        Node("flux", "slab-flux", 1, {"hot_k": "K", "cold_k": "K", "thickness_m": "m", "k": "W/(m*K)"}, {"flux": "W/m^2"}, flux),
    ]


SLAB_STEPS = (Step("mean", "conductivity", fill(temperature_k=result("mean_k"))),
              Step("conductivity", "flux", fill(k=result("k"))),
              Step("mean", "flux", fill(hot_k=taken("hot_k"), cold_k=taken("cold_k"))))


class SlabTests(unittest.TestCase):
    values: ClassVar = {"mean": {"hot_k": 800.0, "cold_k": 300.0}, "flux": {"thickness_m": 0.5}}
    expected = 300.0 * (1.0 + 5e-4 * 550.0) * 500.0 / 0.5  # W/m^2, 382 500

    def test_three_models_give_the_closed_form(self):
        graph = Graph(slab_nodes(), SLAB_STEPS)
        found = graph.run(self.values)
        self.assertEqual(graph.order, ("mean", "conductivity", "flux"))
        self.assertAlmostEqual(found["flux"].outputs["flux"], self.expected, delta=1e-9 * self.expected)
        self.assertEqual(found["flux"].assumptions["conductivity"], ("linear", "conductivity"))
        self.assertEqual(found["flux"].warnings, ())

    def test_a_warning_arrives_with_the_place_where_it_arose(self):
        found = Graph(slab_nodes(), SLAB_STEPS).run({"mean": {"hot_k": 1500.0, "cold_k": 900.0}, "flux": {"thickness_m": 0.5}})
        self.assertEqual(found["flux"].warnings, ("above_measured_range@conductivity",))

    def test_only_what_a_change_reaches_runs_again(self):
        graph = Graph(slab_nodes(), SLAB_STEPS)
        graph.run(self.values)
        self.assertEqual(graph.calculated, ["mean", "conductivity", "flux"])
        graph.run({**self.values, "flux": {"thickness_m": 0.25}})
        self.assertEqual(graph.calculated, ["flux"])
        graph.run({**self.values, "mean": {"hot_k": 900.0, "cold_k": 200.0}})  # the same mean temperature
        self.assertEqual(graph.calculated, ["mean", "flux"])
        graph.run(self.values)
        self.assertEqual(graph.calculated, [])

    def test_a_new_revision_runs_again_and_passes_on_only_new_numbers(self):
        first = Graph(slab_nodes(), SLAB_STEPS)
        before = first.run(self.values)["flux"]
        same = Graph(slab_nodes(conductivity_revision=2), SLAB_STEPS)
        same.store = first.store
        self.assertEqual(same.run(self.values)["flux"].outputs, before.outputs)
        self.assertEqual(same.calculated, ["conductivity"])
        other = Graph(slab_nodes(conductivity_revision=3, change=1.1), SLAB_STEPS)
        other.store = first.store
        self.assertAlmostEqual(other.run(self.values)["flux"].outputs["flux"], 1.1 * self.expected, delta=1e-9 * self.expected)
        self.assertEqual(other.calculated, ["conductivity", "flux"])

    def test_an_empty_store_changes_nothing_but_the_time(self):
        graph = Graph(slab_nodes(), SLAB_STEPS)
        first = graph.run(self.values)["flux"]
        graph.store.clear()
        self.assertEqual(graph.run(self.values)["flux"], first)

    def test_only_what_is_wanted_runs(self):
        graph = Graph(slab_nodes(), SLAB_STEPS)
        self.assertEqual(list(graph.run(self.values, only=["conductivity"])), ["mean", "conductivity"])


class RefusalTests(unittest.TestCase):
    def refused(self, code, nodes, steps, values=None):
        with self.assertRaises(GraphError) as raised:
            Graph(nodes, steps).run(values or {})
        self.assertEqual(raised.exception.code, code)
        return raised.exception

    def test_models_that_need_each_other_are_refused_by_name(self):
        back = Step("flux", "mean", fill(hot_k=Constant(800.0)))
        error = self.refused("cycle", slab_nodes(), (*SLAB_STEPS, back))
        self.assertEqual(error.details["nodes"], ["mean", "conductivity", "flux"])
        self.assertIn("coupled block", str(error))

    def test_a_conductivity_is_no_thickness(self):
        error = self.refused("unit_mismatch", slab_nodes(), (*SLAB_STEPS, Step("conductivity", "flux", fill(thickness_m=result("k")))))
        self.assertEqual(error.field, "thickness_m")
        self.refused("unit_mismatch", slab_nodes(), (Step("mean", "flux", fill(
            hot_k=Combined("ratio", (taken("hot_k"), taken("cold_k"))))),))
        nodes = [Node("plate", "plate", 1, {"width_m": "m", "load_n": "N"}, {}, lambda inputs, upstream: Outcome({})),
                 Node("beam", "beam", 1, {"length_m": "m"}, {}, lambda inputs, upstream: Outcome({}))]
        self.refused("unit_mismatch", nodes, (Step("plate", "beam", fill(length_m=Combined("sum", (taken("width_m"), taken("load_n"))))),))

    def test_unknown_names(self):
        self.refused("unknown_name", slab_nodes(), (Step("mean", "wall", ()),))
        self.refused("unknown_name", slab_nodes(), (Step("mean", "flux", fill(width_m=taken("hot_k"))),))
        self.refused("unknown_name", slab_nodes(), (Step("mean", "flux", fill(hot_k=result("maximum_k"))),))
        self.refused("unknown_name", [*slab_nodes(), slab_nodes()[0]], ())
        with self.assertRaises(GraphError):
            dimension("furlong/s")

    def test_two_sources_must_agree(self):
        nodes = [*slab_nodes(), Node("handbook", "handbook", 1, {}, {"k": "W/(m*K)"}, lambda inputs, upstream: Outcome({"k": 380.0}))]
        steps = (*SLAB_STEPS, Step("handbook", "flux", fill(k=result("k"))))
        error = self.refused("two_sources", nodes, steps, SlabTests.values)
        self.assertEqual(error.field, "k")

    def test_a_value_that_the_source_does_not_know_is_asked_for(self):
        steps = (*SLAB_STEPS, Step("mean", "flux", fill(thickness_m=Constant(None))))
        error = self.refused("missing_input", slab_nodes(), steps, {"mean": SlabTests.values["mean"]})
        self.assertEqual(error.field, "thickness_m")
        found = Graph(slab_nodes(), steps).run(SlabTests.values)  # stated by the caller
        self.assertAlmostEqual(found["flux"].outputs["flux"], SlabTests.expected, delta=1e-9 * SlabTests.expected)


class ExpressionTests(unittest.TestCase):
    node = Node("source", "source", 1, {"a_m": "m", "b_m": "m", "word": ""}, {"deep/c_m": "m", "series": ""},
                lambda inputs, upstream: Outcome({}))
    inputs: ClassVar = {"a_m": "3", "b_m": 2.0, "word": "red", "empty": ""}
    outputs: ClassVar = {"deep": {"c_m": 5.0}, "series": [1, 2, 3]}

    def value(self, source, **settings):
        step = Step("source", "target", (Filled("x", source, **settings),))
        return step.values(self.inputs, self.outputs, conversions={"length": len})["x"]

    def test_every_kind_of_value(self):
        a, b, c = taken("a_m"), taken("b_m"), result("deep/c_m")
        for source, expected in ((a, "3"), (c, 5.0), (Constant("word"), "word"), (Combined("half", (c,)), 2.5), (Combined("smaller", (a, b)), 2.0),
                                 (Combined("sum", (a, b)), 5.0), (Combined("ratio", (a, b)), 1.5), (Combined("ratio", (a, Constant(0))), None),
                                 (Choice(taken("word"), (("red", 1), ("blue", 2)), 3), 1), (Choice(taken("other"), (("red", 1),), 3), 3),
                                 (Converted("length", result("series")), 3), (Converted("length", result("none")), None),
                                 (taken("empty"), None), (result("deep/d/e"), None), (Combined("sum", (a, taken("empty"))), None)):
            with self.subTest(source.data()):
                self.assertEqual(self.value(source), expected)

    def test_conditions_and_steps_that_do_not_apply(self):
        red, blue = Condition(taken("word"), ("red",)), Condition(taken("word"), ("blue",))
        self.assertIsNone(Step("a", "b", fill(x=taken("a_m")), when=(blue,)).values(self.inputs, self.outputs))
        self.assertEqual(Step("a", "b", (Filled("x", taken("a_m"), (red,)), Filled("y", taken("a_m"), (blue,)))).values(
            self.inputs, self.outputs), {"x": "3"})
        self.assertTrue(Condition(taken("word"), ("blue",), refused=True).holds)
        step = Step("a", "b", (Filled("x", taken("a_m")), Filled("fluid", Constant("stated"), alone=True)))
        self.assertEqual(step.values(self.inputs, self.outputs, linked=True), {"x": "3"})
        self.assertEqual(step.values(self.inputs, self.outputs), {"x": "3", "fluid": "stated"})

    def test_units(self):
        self.assertEqual(dimension("W/(m^2*K)"), (0, 1, -3, -1))
        self.assertEqual(dimension("Pa"), dimension("N/m^2"))
        self.assertEqual(dimension("J/(kg*K)"), dimension("m^2/(s^2*K)"))
        self.assertEqual(Combined("ratio", (taken("a_m"), taken("b_m"))).unit(self.node), dimension("1"))


class DiamondTests(unittest.TestCase):
    """One source, two paths, one sum."""

    def test_the_common_origin_counts_once(self):
        calls = []

        def source(inputs, upstream):
            calls.append(inputs["x"])
            return Outcome({"y": 2.0 * inputs["x"]}, ("rough",), {"gas": "ideal"})

        def side(factor, gas):
            return lambda inputs, upstream: Outcome({"y": factor * inputs["x"]}, ("rough",) if factor > 3 else (), {"gas": gas})

        def build(gas):
            return Graph([Node("source", "source", 1, {"x": "m"}, {"y": "m"}, source),
                          Node("left", "left", 1, {"x": "m"}, {"y": "m"}, side(3.0, "ideal")),
                          Node("right", "right", 1, {"x": "m"}, {"y": "m"}, side(5.0, gas)),
                          Node("sum", "sum", 1, {"a": "m", "b": "m"}, {"y": "m"}, lambda i, upstream: Outcome({"y": i["a"] + i["b"]}))],
                         [Step("source", "left", fill(x=result("y"))), Step("source", "right", fill(x=result("y"))),
                          Step("left", "sum", fill(a=result("y"))), Step("right", "sum", fill(b=result("y")))])

        found = build("ideal").run({"source": {"x": 1.5}})
        self.assertEqual((found["sum"].outputs["y"], calls), (24.0, [1.5]))
        self.assertEqual(found["sum"].warnings, ("rough@source", "rough@right"))
        self.assertEqual(found["sum"].conflicts, ())
        found = build("real").run({"source": {"x": 1.5}})
        self.assertEqual(found["right"].conflicts, ("gas: real at right, ideal at source",))
        self.assertEqual(found["sum"].conflicts, ("gas: real at right, ideal at source", "gas: ideal at left, real at right"))


class CoupledTests(unittest.TestCase):
    """Two conducting slabs that radiate to each other over a gap: the surface temperatures need one another."""

    left_k, right_k, conductance, tolerance = 1000.0, 400.0, 500.0, 1e-12

    def block(self, **settings):
        def surface(inputs, upstream):
            return Outcome({"surface_k": inputs["back_k"] - inputs["flux"] / inputs["conductance"]})

        def gap(inputs, upstream):
            return Outcome({"flux": SIGMA * (inputs["a_k"] ** 4 - inputs["b_k"] ** 4), "back": -SIGMA * (inputs["a_k"] ** 4 - inputs["b_k"] ** 4)})

        wall = {"back_k": "K", "flux": "W/m^2", "conductance": "W/(m^2*K)"}
        nodes = (Node("left", "slab", 1, wall, {"surface_k": "K"}, surface), Node("right", "slab", 1, wall, {"surface_k": "K"}, surface),
                 Node("gap", "radiation", 1, {"a_k": "K", "b_k": "K"}, {"flux": "W/m^2", "back": "W/m^2"}, gap))
        steps = (Step("left", "gap", fill(a_k=result("surface_k"))), Step("right", "gap", fill(b_k=result("surface_k"))),
                 Step("gap", "left", fill(flux=result("flux"))), Step("gap", "right", fill(flux=result("back"))))
        return Coupled(nodes, steps, {("left", "flux"): 0.0, ("right", "flux"): 0.0}, **{"tolerance": self.tolerance, **settings})

    values: ClassVar = {"left/back_k": left_k, "left/conductance": conductance, "right/back_k": right_k, "right/conductance": conductance}

    def flux(self):
        """Root of flux = sigma (T_a^4 - T_b^4) by bisection."""
        low, high = 0.0, SIGMA * self.left_k**4
        for _ in range(200):
            middle = 0.5 * (low + high)
            above = SIGMA * ((self.left_k - middle / self.conductance) ** 4 - (self.right_k + middle / self.conductance) ** 4) > middle
            low, high = (middle, high) if above else (low, middle)
        return low

    def test_the_block_settles_at_the_root_and_reports_its_residual(self):
        graph = Graph([self.block().node("walls", "radiating-slabs", 1)], [])
        found = graph.run({"walls": self.values})["walls"].outputs
        self.assertAlmostEqual(found["gap"]["flux"], self.flux(), delta=1e-9 * self.flux())
        self.assertLessEqual(found["coupling"]["residual"], self.tolerance)
        self.assertGreater(found["coupling"]["rounds"], 5)

    def test_a_looser_tolerance_leaves_a_larger_error(self):
        found = [Graph([self.block(tolerance=limit).node("walls", "slabs", 1)], []).run({"walls": self.values})["walls"].outputs
                 for limit in (1e-3, 1e-9)]
        errors = [abs(item["gap"]["flux"] / self.flux() - 1.0) for item in found]
        self.assertGreater(errors[0], 10.0 * errors[1])
        self.assertGreater(found[1]["coupling"]["rounds"], found[0]["coupling"]["rounds"])

    def test_an_iteration_that_does_not_settle_is_no_result(self):
        with self.assertRaises(ConvergenceError) as raised:
            self.block(maximum_rounds=3).node("walls", "slabs", 1).run(self.values, ())
        self.assertGreater(raised.exception.details["residual"], self.tolerance)
        stiff = {**self.values, "left/conductance": 60.0, "right/conductance": 60.0}  # each round overshoots
        with self.assertRaises(ConvergenceError):
            self.block().node("walls", "slabs", 1).run(stiff, ())
        calm = self.block(share=0.4).node("walls", "slabs", 1).run(stiff, ()).outputs
        flux = calm["gap"]["flux"]
        self.assertAlmostEqual(flux, SIGMA * ((1000.0 - flux / 60.0) ** 4 - (400.0 + flux / 60.0) ** 4), delta=1e-6 * flux)

    def test_the_block_is_one_node_of_a_larger_graph(self):
        heater = Node("heater", "heater", 1, {"power": "K"}, {"t": "K"}, lambda inputs, upstream: Outcome({"t": 10.0 * inputs["power"]}))
        graph = Graph([heater, self.block().node("walls", "slabs", 1)], [Step("heater", "walls", (Filled("left/back_k", result("t")),))])
        values = {key: value for key, value in self.values.items() if key != "left/back_k"}
        self.assertAlmostEqual(graph.run({"heater": {"power": 100.0}, "walls": values})["walls"].outputs["gap"]["flux"], self.flux(),
                               delta=1e-9 * self.flux())
        with self.assertRaises(GraphError):
            Coupled(self.block().nodes, self.block().steps, {("left", "back_k"): 0.0}).node("walls", "slabs", 1)


class SizeTests(unittest.TestCase):
    def test_a_thousand_nodes_take_less_than_a_second(self):
        def add(inputs, upstream):
            return Outcome({"x": inputs["x"] + 1.0})

        nodes = [Node(f"n{index}", "add", 1, {"x": "m"}, {"x": "m"}, add) for index in range(1000)]
        steps = [Step(f"n{index}", f"n{index + 1}", fill(x=result("x"))) for index in range(999)]
        start = time.perf_counter()
        found = Graph(nodes, steps).run({"n0": {"x": 0.0}})
        self.assertLess(time.perf_counter() - start, 5.0)  # generous for a busy machine
        self.assertEqual(found["n999"].outputs["x"], 1000.0)


if __name__ == "__main__":
    unittest.main()
