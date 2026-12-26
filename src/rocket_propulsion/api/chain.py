"""One engine through several calculators: the declaration that the browser and Python share.

A thrust chamber fixes the flows and the chamber, an injector its holes and jets, the drops the length of the
flame, and all of them the sound in the chamber. :data:`STEPS` says which result fills which input of the next
calculator. ``scripts/build_handover.py`` writes the same steps into ``web/handover.js``.

Every value is an input or a result of the source, half of one, the smaller of two, their sum or their ratio.
Nothing is calculated here. A value that the source does not know, the surface tension of a propellant for example, is
declared as unknown: the browser empties the field, and :func:`run_chain` asks for it.

.. code-block:: python

    from rocket_propulsion.api.chain import run_chain

    found = run_chain({"design-thrust-chamber": {"propellant_pair": "LOX_CH4", "vacuum_thrust_n": 50e3, ...},
                       "acoustics-chamber-modes": {"combustion_length_m": 0.1}})
    found["acoustics-chamber-modes"].outputs["modes"][0]["frequency_hz"]
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from decimal import ROUND_HALF_UP, Context
from typing import Any

from rocket_propulsion.core.graph import (
    Choice,
    Combined,
    Condition,
    Constant,
    Converted,
    Expression,
    Filled,
    Graph,
    Node,
    NodeResult,
    Outcome,
    Step,
    Taken,
    result,
    taken,
)
from rocket_propulsion.core.model_registry import model
from rocket_propulsion.core.records import canonical_json

from .answers import answer

__all__ = ["CALCULATORS", "CONVERSIONS", "STEPS", "chain_graph", "run_chain", "unit_of"]

#: Models of the chain, each after all that can fill it, with the title and the form of their calculator.
CALCULATORS: tuple[tuple[str, str, str], ...] = (
    ("design-thrust-chamber", "Thrust chamber", "thrust-chamber-form"),
    ("design-injector-orifice", "Hole sizing", "injector-holes-form"),
    ("injection-plain-orifice", "Orifice regimes", "plain-orifice-form"),
    ("injection-impinging", "Impinging jets", "impinging-jets-form"),
    ("injection-passage", "Passage acoustics", "injector-passage-form"),
    ("injection-gas-post", "Gas posts", "gas-post-form"),
    ("coaxial-flame", "Coaxial flame", "coaxial-flame-form"),
    ("propellant-vaporization", "Vaporization", "propellant-vaporization-form"),
    ("acoustics-chamber-modes", "Chamber acoustics", "chamber-modes-form"),
    ("combustion-stability", "Chugging", "combustion-stability-form"),
    ("nozzle-contour", "Nozzle contour", "geometry-form"),
    ("nozzle-layer", "Boundary layer", "nozzle-layer-form"),
    ("loss-budget", "Loss budget", "loss-budget-form"),
    ("combustion-losses", "Loss chain", "combustion-losses-form"),
    ("acoustics-limit-cycle", "Limit cycle", "limit-cycle-form"),
    ("acoustics-triggering", "Triggering", "oscillation-branch-form"),
    ("regen-chamber", "Cooled wall", "regen-form"),
    ("wall-life", "Wall life", "wall-life-form"),
    ("expander-engine-balance", "Expander engine", "expander-engine-form"),
)

#: Units by the end of a name; what has none of these ends is a ratio, a count or a word.
_SUFFIXES = (("_kg_m3", "kg/m^3"), ("_kg_s", "kg/s"), ("_pa_s", "Pa*s"), ("_n_m", "N/m"), ("_m_s", "m/s"), ("_m2", "m^2"),
             ("_pa", "Pa"), ("_hz", "Hz"), ("_deg", "deg"), ("_k", "K"), ("_w", "W"), ("_m", "m"), ("_s", "s"))


def unit_of(name: str) -> str:
    """SI unit of a quantity from the end of its name; ``""`` for ratios, counts and words."""
    return next((unit for suffix, unit in _SUFFIXES if name.endswith(suffix)), "")


# Conversions with a name; ``web/handover.js`` has the same.

_FIVE_DIGITS = Context(prec=5, rounding=ROUND_HALF_UP)


def _longitudinal(modes: Sequence[Mapping[str, Any]]) -> list[Mapping[str, Any]]:
    """1L, 2L, 3L and so on without a gap; absorbers that split a mode leave none of that name."""
    by_name = {mode["name"]: mode for mode in reversed(modes)}
    found: list[Mapping[str, Any]] = []
    while (mode := by_name.get(f"{len(found) + 1}L")) is not None:
        found.append(mode)
    return found


CONVERSIONS: dict[str, Callable[[Any], Any]] = {
    "count_longitudinal": lambda modes: len(_longitudinal(modes)),
    "longitudinal_growth_rates": lambda modes: ", ".join(
        canonical_json(float(_FIVE_DIGITS.create_decimal(mode["growth_rate_s"]))).decode() for mode in _longitudinal(modes)),
    "first_longitudinal_frequency": lambda modes: _longitudinal(modes)[0]["frequency_hz"],
}


# Steps.

def _fill(**fields: Expression | Any) -> tuple[Filled, ...]:
    """Fields without a condition; a plain value is a constant."""
    return tuple(Filled(name, value if isinstance(value, Expression) else Constant(value)) for name, value in fields.items())


def _alone(**fields: Expression | Any) -> tuple[Filled, ...]:
    """Fields that are left out when an earlier step of the chain supplies the fluid."""
    return tuple(Filled(item.name, item.source, alone=True) for item in _fill(**fields))


def _when(*conditions: Condition, **fields: Expression | Any) -> tuple[Filled, ...]:
    return tuple(Filled(item.name, item.source, conditions) for item in _fill(**fields))


def _same(*names: str) -> tuple[Filled, ...]:
    """Inputs that both models call by the same name."""
    return tuple(Filled(name, taken(name)) for name in names)


def _of_propellant(role: str) -> list[Step]:
    """Steps from the thrust chamber that speak of one propellant."""
    source, title, flow = "design-thrust-chamber", role.capitalize(), result(f"propellants/{role}/mass_flow_kg_s")

    def state(name: str) -> Taken:
        return result(f"propellants/{role}/state/{name}")

    element = (*_same("chamber_pressure_pa"),
               *_fill(fluid=state("fluid"), fluid_temperature_k=state("temperature_k"), mass_flow_kg_s=flow,
                      total_mass_flow_kg_s=result("chamber/mass_flow_kg_s")))
    return [
        Step(source, "design-injector-orifice", (
            *_same("chamber_pressure_pa"), *_fill(mass_flow_kg_s=flow, density_kg_m3=state("density_kg_m3"), split="count",
                                                  hole_count=taken("element_count"))),
             (Condition(state("phase"), ("gas",), refused=True),), f"{title} holes", role),
        Step(source, "injection-passage", (*element, *_fill(element_count=taken("element_count"))),
             (Condition(state("phase"), ("liquid",)), Condition(state("fluid"), ("parahydrogen",), refused=True)),
             f"{title} passages", role),
        Step(source, "injection-gas-post", (*element, *_fill(post_count=taken("element_count"),
                                                             chamber_radius_m=result("chamber/geometry/chamber_radius_m"))),
             (Condition(state("phase"), ("gas",)),), f"{title} gas posts", role),
        Step(source, "injection-plain-orifice", _fill(viscosity_pa_s=state("viscosity_pa_s"),
                                                      vapor_pressure_pa=state("vapor_pressure_pa")), role=role),
        Step(source, "injection-impinging", _fill(liquid_viscosity_pa_s=state("viscosity_pa_s"),
                                                  gas_density_kg_m3=result("gas/density_kg_m3")), role=role),
    ]


def _phase(role: str, *words: str, refused: bool = False) -> Condition:
    return Condition(result(f"propellants/{role}/state/phase"), words, refused)


_FLUID, _FUELS = taken("fluid"), ("methane", "parahydrogen")
_IS_FUEL, _IS_OXIDIZER = Condition(_FLUID, _FUELS), Condition(_FLUID, _FUELS, refused=True)
_IS_STATED, _IS_NAMED = Condition(_FLUID, ("stated",)), Condition(_FLUID, ("stated",), refused=True)
_MODES = result("modes")

#: Every step. Those without a label only complete a longer chain.
STEPS: tuple[Step, ...] = (
    *_of_propellant("oxidizer"),
    *_of_propellant("fuel"),
    Step("design-thrust-chamber", "propellant-vaporization", (
        *_same("propellant_pair", "chamber_pressure_pa", "contraction_ratio"),
        *_fill(chamber_length_m=result("chamber/geometry/cylinder_length_m"))),
         (Condition(taken("propellant_pair"), ("LOX_CH4", "LOX_LH2")),), "Vaporization"),
    Step("design-thrust-chamber", "acoustics-chamber-modes", (
        *_same("propellant_pair", "chamber_pressure_pa", "oxidizer_fuel_ratio", "contraction_ratio", "convergent_half_angle_deg"),
        *_fill(mass_flow_kg_s=result("chamber/mass_flow_kg_s"), chamber_radius_m=result("chamber/geometry/chamber_radius_m"),
               chamber_length_m=result("chamber/geometry/cylinder_length_m"),
               # c* is proportional to the sound speed, so the combustion efficiency is a factor on both.
               sound_speed_factor=taken("characteristic_velocity_efficiency"),
               # Liquid methane or hydrogen boils around the oxygen jets before it burns.
               fuel_state=Choice(result("propellants/fuel/state/phase"), (("gas", "gas"), ("liquid", "vapor")), "liquid"),
               oxidizer_state=Choice(result("propellants/oxidizer/state/phase"), (("gas", "gas"),), "liquid")),
        *_when(_phase("fuel", "gas"), fuel_temperature_k=result("propellants/fuel/state/temperature_k")),
        *_when(_phase("oxidizer", "gas"), oxidizer_temperature_k=result("propellants/oxidizer/state/temperature_k"))),
         label="Chamber acoustics"),
    Step("design-thrust-chamber", "combustion-stability", (
        *_same("propellant_pair", "chamber_pressure_pa", "oxidizer_fuel_ratio", "contraction_ratio"),
        *_fill(chamber_radius_m=result("chamber/geometry/chamber_radius_m"),
               chamber_length_m=result("chamber/geometry/cylinder_length_m"))), label="Chugging"),
    Step("design-thrust-chamber", "nozzle-contour", (
        *_same("area_ratio"), *_fill(
            throat_area_m2=result("chamber/geometry/throat_area_m2"), gamma=result("gas/gamma"),
            chamber_radius_ratio=Combined("ratio", (result("chamber/geometry/chamber_radius_m"),
                                                    result("chamber/geometry/throat_radius_m"))))), label="Nozzle contour"),
    # The oxygen flows in the post and the fuel around it.
    Step("design-thrust-chamber", "coaxial-flame", (
        *_same("propellant_pair", "chamber_pressure_pa", "oxidizer_fuel_ratio", "element_count"),
        *_fill(mass_flow_kg_s=result("chamber/mass_flow_kg_s"), oxidizer_temperature_k=result("propellants/oxidizer/state/temperature_k"),
               fuel_temperature_k=result("propellants/fuel/state/temperature_k"))),
         (Condition(taken("propellant_pair"), ("LOX_CH4", "LOX_LH2")),), "Coaxial flame"),
    Step("design-thrust-chamber", "nozzle-layer", (
        *_same("propellant_pair", "chamber_pressure_pa", "oxidizer_fuel_ratio", "area_ratio"),
        *_fill(throat_area_m2=result("chamber/geometry/throat_area_m2"), chamber_length_m=result("chamber/geometry/cylinder_length_m"),
               chamber_radius_ratio=Combined("ratio", (result("chamber/geometry/chamber_radius_m"),
                                                       result("chamber/geometry/throat_radius_m"))))), label="Boundary layer"),
    Step("design-injector-orifice", "injection-plain-orifice", (
        *_same("density_kg_m3", "chamber_pressure_pa"), *_fill(
            diameter_m=result("holes/hole_diameter_m"),
            upstream_pressure_pa=Combined("sum", (taken("chamber_pressure_pa"), result("holes/whole_hole_pressure_drop_pa")))),
        *_alone(viscosity_pa_s=None, vapor_pressure_pa=None)), label="Orifice regimes"),
    Step("design-injector-orifice", "injection-impinging", (
        *_fill(jet_diameter_m=result("holes/hole_diameter_m"), jet_velocity_m_s=result("holes/whole_hole_injection_velocity_m_s"),
               liquid_density_kg_m3=taken("density_kg_m3"), surface_tension_n_m=None),
        *_alone(liquid_viscosity_pa_s=None, gas_density_kg_m3=None)), label="Impinging jets"),
    Step("design-injector-orifice", "injection-passage", (
        *_same("chamber_pressure_pa", "mass_flow_kg_s"), *_fill(
            passage_diameter_m=result("holes/hole_diameter_m"), element_count=result("holes/whole_hole_count"),
            inlet_pressure_drop_pa=result("holes/whole_hole_pressure_drop_pa")),
        *_alone(fluid="stated", density_kg_m3=taken("density_kg_m3"), sound_speed_m_s=None, total_mass_flow_kg_s=None)),
         label="Passage acoustics"),
    Step("injection-impinging", "propellant-vaporization", _fill(
        drop_radius_m=Combined("half", (result("sheet/drop_diameter_m"),)), injection_velocity_m_s=taken("jet_velocity_m_s")),
         label="Vaporization"),
    # The propellant that takes longer sets the length of the flame.
    Step("propellant-vaporization", "acoustics-chamber-modes", (
        *_same("propellant_pair", "chamber_pressure_pa", "chamber_length_m", "contraction_ratio"), *_fill(
            combustion_distribution="vaporization",
            generalized_length_m=Combined("smaller", (result("oxidizer_generalized_length_m"),
                                                      result("fuel_generalized_length_m"))))), label="Chamber acoustics"),
    # The entrainment does not change along the flame, so the oxygen burns evenly between injector and tip.
    Step("coaxial-flame", "acoustics-chamber-modes", (
        *_same("propellant_pair", "chamber_pressure_pa", "oxidizer_fuel_ratio", "mass_flow_kg_s"),
        *_fill(combustion_distribution="uniform", combustion_length_m=result("flame/length_m"))), label="Chamber acoustics"),
    Step("nozzle-layer", "loss-budget", _fill(boundary_layer_efficiency=result("loss/efficiency")), label="Loss budget"),
    Step("nozzle-layer", "combustion-losses", (
        *_same("propellant_pair", "chamber_pressure_pa", "area_ratio", "oxidizer_fuel_ratio"),
        *_fill(boundary_layer_decrement_s=result("loss/loss_s"))), label="Loss chain"),
    Step("injection-passage", "acoustics-chamber-modes", (
        *_same("chamber_pressure_pa", "element_count", "passage_length_m", "passage_diameter_m"), *_fill(
            mass_flow_kg_s=taken("total_mass_flow_kg_s"), response_model="injection",
            passage_flow_share=Combined("ratio", (taken("mass_flow_kg_s"), taken("total_mass_flow_kg_s"))),
            passage_density_kg_m3=result("fluid/density_kg_m3"), passage_sound_speed_m_s=result("fluid/sound_speed_m_s"),
            passage_drop_fraction=Combined("ratio", (taken("inlet_pressure_drop_pa"), taken("chamber_pressure_pa"))),
            passage_exit_drop_fraction=Combined("ratio", (taken("exit_pressure_drop_pa"), taken("chamber_pressure_pa"))))),
         label="Chamber acoustics"),
    Step("injection-gas-post", "acoustics-chamber-modes", (
        *_same("chamber_pressure_pa", "chamber_radius_m", "post_count", "post_length_m", "post_diameter_m", "post_inlet"),
        *_fill(mass_flow_kg_s=taken("total_mass_flow_kg_s"), response_model="gas_post",
               post_propellant=Choice(_FLUID, tuple((fluid, "fuel") for fluid in _FUELS), "oxidizer")),
        *_when(Condition(taken("post_inlet"), ("plenum",)), post_inlet_loss=taken("post_inlet_loss")),
        *_when(_IS_FUEL, fuel_state="gas", fuel_temperature_k=taken("fluid_temperature_k")),
        *_when(_IS_OXIDIZER, oxidizer_state=Choice(_FLUID, (("stated", "stated"),), "gas")),
        *_when(_IS_OXIDIZER, _IS_NAMED, oxidizer_temperature_k=taken("fluid_temperature_k")),
        *_when(_IS_STATED, oxidizer_density_kg_m3=result("fluid/density_kg_m3"),
               oxidizer_sound_speed_m_s=result("fluid/sound_speed_m_s")),
        Filled("propellant_pair", Choice(_FLUID, (("methane", "LOX_CH4"),), "LOX_LH2"), (_IS_FUEL,), alone=True)),
         label="Chamber acoustics"),
    Step("acoustics-chamber-modes", "acoustics-limit-cycle", _fill(
        growth_rates_s=Converted("longitudinal_growth_rates", _MODES),
        fundamental_frequency_hz=Converted("first_longitudinal_frequency", _MODES), gamma=result("chamber/gamma")),
         (Condition(Converted("count_longitudinal", _MODES), (0, 1), refused=True),), "Limit cycle"),
    # What the growth rate gains at an amplitude is not known from a linear calculation: the table stays as it is.
    Step("acoustics-chamber-modes", "acoustics-triggering", _fill(
        growth_rates_s=Converted("longitudinal_growth_rates", _MODES),
        fundamental_frequency_hz=Converted("first_longitudinal_frequency", _MODES), gamma=result("chamber/gamma")),
         (Condition(Converted("count_longitudinal", _MODES), (0, 1), refused=True),), "Triggering"),
    Step("regen-chamber", "wall-life", _fill(
        channel_width_m=result("hottest_station/channel_width_m"), rib_width_m=result("hottest_station/rib_width_m"),
        strip_thickness_m=result("hottest_station/hot_wall_thickness_m"), pressure_difference_pa=result("hottest_station/pressure_difference_pa"),
        hot_side_temperature_k=result("hottest_station/hot_wall_temperature_k"), temperature_drop_k=result("hottest_station/temperature_drop_k")),
         label="Wall life"),
    Step("regen-chamber", "expander-engine-balance", (
        *_same("chamber_pressure_pa"),
        *_fill(fuel_flow_kg_s=result("coolant_flow_kg_s"), jacket_heat_w=result("total_heat_load_w"),
               jacket_pressure_drop_pa=result("coolant_pressure_drop_pa"))),
         (Condition(taken("coolant"), ("parahydrogen",)),), "Expander engine"),
)


# Running the chain from Python.

#: Fields of a calculator that its route does not read: they are kept for the steps behind it.
_KEPT = {"design-injector-orifice": {"chamber_pressure_pa": "Pa", "split": ""}}


def _request(name: str, inputs: Mapping[str, Any]) -> dict[str, Any]:
    """Request to the route from the fields of a calculator."""
    request = {key: value for key, value in inputs.items() if key not in _KEPT.get(name, {})}
    if name in ("acoustics-limit-cycle", "acoustics-triggering") and isinstance(rates := request.get("growth_rates_s"), str):
        request["growth_rates_s"] = [float(rate) for rate in rates.split(",")]
    return request


def _paths(expression: Expression) -> list[str]:
    """Results that an expression reads."""
    if isinstance(expression, Taken):
        return [expression.path] if expression.kind == "result" else []
    if isinstance(expression, Combined):
        return [path for part in expression.parts for path in _paths(part)]
    return _paths(expression.of) if isinstance(expression, Choice | Converted) else []


def _node(name: str) -> Node:
    """A calculator as a node: units of its inputs from the registry, those of its results from their names."""
    described = model(name)
    route = described.routes[0]
    paths = {path for step in STEPS if step.source == name
             for expression in (*(item.source for item in step.fields), *(c.of for item in step.fields for c in item.when),
                                *(c.of for c in step.when)) for path in _paths(expression)}

    def run(inputs: Mapping[str, Any], upstream: Sequence[str]) -> Outcome:
        body = answer(route, _request(name, inputs), upstream=upstream)
        warnings = tuple(dict.fromkeys(item["code"] for item in body["record"]["warnings"]))
        return Outcome(body["data"], warnings, _assumptions(name, body["data"]), body["record"])

    return Node(name, described.id, described.revision, {**{item["name"]: item["unit"] for item in described.inputs}, **_KEPT.get(name, {})},
                {path: unit_of(path) for path in paths}, run)


def _assumptions(name: str, data: Mapping[str, Any]) -> dict[str, str]:
    """What the burned gas starts from, the one pair in which models of this chain can contradict each other.

    The size of a chamber and the chugging relations count from the propellants in the tank. The acoustics can count from
    the propellants as they enter; for liquids that is the same.
    """
    if name in ("design-thrust-chamber", "combustion-stability"):
        return {"propellant_enthalpy": "storage"}
    if name == "acoustics-chamber-modes":
        return {"propellant_enthalpy": "injected" if data["chamber"]["propellant_enthalpy_rise_j_kg"] else "storage"}
    return {}


def chain_graph(names: Sequence[str] | None = None) -> Graph:
    """The calculators, or some of them, with all steps between them.

    Parameters
    ----------
    names : sequence of str, optional
        Identifiers from :data:`CALCULATORS`.

    Returns
    -------
    Graph
    """
    chosen = [name for name, _, _ in CALCULATORS if names is None or name in names]
    return Graph([_node(name) for name in chosen], [step for step in STEPS if step.source in chosen and step.target in chosen],
                 CONVERSIONS)


def run_chain(values: Mapping[str, Mapping[str, Any]], *, role: str = "oxidizer") -> dict[str, NodeResult]:
    """Run the calculators for which inputs are given, in the order of the chain.

    Parameters
    ----------
    values : mapping
        Inputs by model. A model takes part when it is named; an empty mapping is enough where the chain fills all.
    role : {"oxidizer", "fuel"}, optional
        Propellant whose injector the chain follows.

    Returns
    -------
    dict of str to NodeResult
        Results with their records, the warnings of the whole path and contradictions between assumptions.

    Raises
    ------
    GraphError
        ``unknown_name`` for a model that is not in the chain, ``missing_input`` for a value that nothing supplies.
    """
    graph = chain_graph(tuple(values))
    unknown = set(values) - set(graph.nodes)
    if unknown:
        raise KeyError(f"The chain has no model called {', '.join(sorted(unknown))}.")
    other = {"oxidizer": "fuel", "fuel": "oxidizer"}[role]
    graph.steps = tuple(step for step in graph.steps if step.role != other)
    return graph.run(values)
