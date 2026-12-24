"""A chain of models: what one result hands to the next calculation, in which order, and what is run again.

Four concepts are enough.

* An *expression* says where a value comes from: a result or an input of another model, a constant, half of a
  value, the smaller of two, a sum, a ratio, a choice by a word or a named conversion. It is data, so that the
  browser can evaluate the same declaration, and it knows its unit.
* A *step* fills inputs of one model from the inputs and results of another one.
* A *node* is a model with its inputs, outputs, units and assumptions. A :class:`Coupled` node holds models that
  need each other, with a solver and a residual. It is the only place where a cycle is allowed.
* A *graph* orders the nodes, refuses cycles, contradictory sources and wrong units, and runs them.

A graph describes one-way transfer. It passes warnings on with the place where they arose, compares the
assumptions of the models on a path, and runs again only what has changed. It is no optimiser and has no file
format of its own: the results of the models carry the records of :mod:`.records`.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from math import isfinite
from typing import Any, Literal

from .errors import ConvergenceError, DomainError, InputError
from .records import canonical_json, digest, with_upstream

__all__ = ["Choice", "Combined", "Condition", "Constant", "Converted", "Coupled", "Expression", "Filled", "Graph", "GraphError", "Node",
           "Outcome", "Step", "Taken", "dimension", "result", "taken"]


class GraphError(DomainError):
    """A chain that cannot be run as declared.

    The code is ``cycle``, ``unit_mismatch``, ``two_sources``, ``unknown_name`` or ``missing_input``.
    """

    default_code = "graph"


# Units.

_BASE = {"m": (1, 0, 0, 0), "kg": (0, 1, 0, 0), "s": (0, 0, 1, 0), "K": (0, 0, 0, 1), "1": (0, 0, 0, 0), "rad": (0, 0, 0, 0),
         "deg": (0, 0, 0, 0), "Hz": (0, 0, -1, 0), "N": (1, 1, -2, 0), "Pa": (-1, 1, -2, 0), "J": (2, 1, -2, 0), "W": (2, 1, -3, 0)}

Dimension = tuple[int, int, int, int]


def dimension(unit: str) -> Dimension:
    """Powers of metre, kilogram, second and kelvin in a unit such as ``"W/(m^2*K)"``.

    Parameters
    ----------
    unit : str
        Products and quotients of SI units with whole powers.

    Returns
    -------
    tuple of int

    Raises
    ------
    GraphError
        For a unit that is not known.
    """
    def power(text: str) -> Dimension:
        total = [0, 0, 0, 0]
        for factor in text.split("*"):
            name, _, exponent = factor.partition("^")
            if name not in _BASE:
                raise GraphError(f"The unit {unit!r} is not known.", code="unknown_name", field="unit")
            for place, base in enumerate(_BASE[name]):
                total[place] += base * int(exponent or 1)
        return total[0], total[1], total[2], total[3]

    above, *below = unit.replace(" ", "").replace("(", "").replace(")", "").split("/")
    return _divided(power(above), power("*".join(below))) if below else power(above)


def _divided(a: Dimension, b: Dimension) -> Dimension:
    return a[0] - b[0], a[1] - b[1], a[2] - b[2], a[3] - b[3]


# Expressions.

@dataclass(frozen=True, slots=True)
class _Scope:
    """What an expression may look at: a finished model and the named conversions."""

    inputs: Mapping[str, Any]
    outputs: Any
    conversions: Mapping[str, Callable[[Any], Any]]


class Expression:
    """Where a value comes from. The value is None when its source does not know it."""

    __slots__ = ()

    def value(self, scope: _Scope) -> Any:
        """Evaluate the expression."""
        raise NotImplementedError

    def unit(self, node: Node) -> Dimension | None:
        """Dimension of the value, None for words, for settings and for what the node does not declare."""
        raise NotImplementedError

    def data(self) -> Any:
        """The expression as JSON."""
        raise NotImplementedError


@dataclass(frozen=True, slots=True)
class Taken(Expression):
    """An input or a result of the source; ``path`` separates the levels of a result by ``/``."""

    kind: Literal["input", "result"]
    path: str

    def value(self, scope: _Scope) -> Any:
        found: Any = scope.inputs if self.kind == "input" else scope.outputs
        for name in self.path.split("/"):
            if not isinstance(found, Mapping) or name not in found:
                return None
            found = found[name]
        return None if found == "" else found

    def unit(self, node: Node) -> Dimension | None:
        declared = (node.inputs if self.kind == "input" else node.outputs).get(self.path)
        if declared is None:
            raise GraphError(f"{node.name} has no {self.kind} called {self.path}.", code="unknown_name", field=self.path)
        return None if declared == "" else dimension(declared)

    def data(self) -> Any:
        return {self.kind: self.path}


@dataclass(frozen=True, slots=True)
class Constant(Expression):
    """A word or a number; None empties a field because the source does not know the value."""

    word: Any

    def value(self, scope: _Scope) -> Any:
        return self.word

    def unit(self, node: Node) -> Dimension | None:
        return None

    def data(self) -> Any:
        return {"constant": self.word}


@dataclass(frozen=True, slots=True)
class Combined(Expression):
    """``half``, ``smaller``, ``sum`` or ``ratio`` of values; unknown when one of them is."""

    operation: Literal["half", "smaller", "sum", "ratio"]
    parts: tuple[Expression, ...]

    def value(self, scope: _Scope) -> Any:
        found = [part.value(scope) for part in self.parts]
        if any(item is None for item in found):
            return None
        numbers = [float(item) for item in found]
        if self.operation == "half":
            return 0.5 * numbers[0]
        if self.operation == "smaller":
            return min(numbers)
        return numbers[0] + numbers[1] if self.operation == "sum" else numbers[0] / numbers[1] if numbers[1] else None

    def unit(self, node: Node) -> Dimension | None:
        units = [part.unit(node) for part in self.parts]
        if self.operation == "ratio":
            return None if units[0] is None or units[1] is None else _divided(units[0], units[1])
        if len(set(units)) > 1:
            raise GraphError(f"{node.name}: {self.operation} of values with different units.", code="unit_mismatch")
        return units[0]

    def data(self) -> Any:
        return {self.operation: [part.data() for part in self.parts]}


@dataclass(frozen=True, slots=True)
class Choice(Expression):
    """A value for each word that ``of`` may have, and one for all others."""

    of: Expression
    cases: tuple[tuple[str, Any], ...]
    otherwise: Any

    def value(self, scope: _Scope) -> Any:
        return dict(self.cases).get(self.of.value(scope), self.otherwise)

    def unit(self, node: Node) -> Dimension | None:
        self.of.unit(node)
        return None

    def data(self) -> Any:
        return {"choice": self.of.data(), "cases": dict(self.cases), "otherwise": self.otherwise}


@dataclass(frozen=True, slots=True)
class Converted(Expression):
    """A conversion with a name, which the graph and the browser each implement."""

    name: str
    of: Expression

    def value(self, scope: _Scope) -> Any:
        found = self.of.value(scope)
        return None if found is None else scope.conversions[self.name](found)

    def unit(self, node: Node) -> Dimension | None:
        self.of.unit(node)
        return None

    def data(self) -> Any:
        return {"convert": self.name, "of": self.of.data()}


def result(path: str) -> Taken:
    """A result of the source."""
    return Taken("result", path)


def taken(name: str) -> Taken:
    """An input of the source."""
    return Taken("input", name)


# Steps.

@dataclass(frozen=True, slots=True)
class Condition:
    """Holds when a value is one of some words; ``refused`` turns it round."""

    of: Expression
    words: tuple[Any, ...]
    refused: bool = False

    def holds(self, scope: _Scope) -> bool:
        """Evaluate the condition."""
        return (self.of.value(scope) in self.words) != self.refused

    def data(self) -> Any:
        """The condition as JSON."""
        return {"of": self.of.data(), "refuse" if self.refused else "accept": list(self.words)}


@dataclass(frozen=True, slots=True)
class Filled:
    """One input of the target. ``alone`` leaves it out when an earlier step of the chain already supplies the fluid."""

    name: str
    source: Expression
    when: tuple[Condition, ...] = ()
    alone: bool = False


@dataclass(frozen=True, slots=True)
class Step:
    """What a finished model hands to another one.

    Attributes
    ----------
    source, target : str
        Names of the nodes.
    fields : tuple of Filled
        Inputs of the target.
    when : tuple of Condition
        The step applies only if all of them hold.
    label, role : str or None
        Text of the button in the browser, and the propellant the step speaks of.
    """

    source: str
    target: str
    fields: tuple[Filled, ...]
    when: tuple[Condition, ...] = ()
    label: str | None = None
    role: str | None = None

    def values(self, inputs: Mapping[str, Any], outputs: Any, *, linked: bool = False,
               conversions: Mapping[str, Callable[[Any], Any]] | None = None) -> dict[str, Any] | None:
        """Inputs for the target, or None when the step does not apply.

        Parameters
        ----------
        inputs, outputs : mapping
            Of the source.
        linked : bool, optional
            An earlier step of the same chain already supplies the fluid and the chamber.
        conversions : mapping, optional
            Functions for :class:`Converted`.
        """
        scope = _Scope(inputs, outputs, conversions or {})
        if not all(condition.holds(scope) for condition in self.when):
            return None
        return {item.name: item.source.value(scope) for item in self.fields
                if not (linked and item.alone) and all(condition.holds(scope) for condition in item.when)}

    def data(self) -> dict[str, Any]:
        """The step as JSON."""
        fields = [{"name": item.name, "from": item.source.data(), **({"when": [c.data() for c in item.when]} if item.when else {}),
                   **({"alone": True} if item.alone else {})} for item in self.fields]
        return {"from": self.source, "to": self.target, "label": self.label, "role": self.role,
                "when": [condition.data() for condition in self.when], "fields": fields}


# Nodes.

@dataclass(frozen=True, slots=True)
class Outcome:
    """What a model returns to the graph.

    Attributes
    ----------
    outputs : JSON value
    warnings : tuple of str
        Codes, without a place.
    assumptions : mapping
        Pairs that hold for this result, for example ``{"propellant_enthalpy": "injected"}``.
    record : mapping or None
        Record of the calculation, if the model writes one. Its ``defaults`` count as inputs for the next step.
    """

    outputs: Any
    warnings: tuple[str, ...] = ()
    assumptions: Mapping[str, str] = field(default_factory=dict)
    record: Mapping[str, Any] | None = None


@dataclass(frozen=True, slots=True)
class Node:
    """A model in a graph.

    Attributes
    ----------
    name, model : str
        Name in the graph, and identifier of the model behind it.
    revision : int
        A new revision makes every stored result of the node old.
    inputs, outputs : mapping of str to str
        Names (outputs with ``/`` between the levels) with their units; ``""`` for words and settings.
    run : callable
        Takes the inputs as a mapping and the record keys of the results that were used.
    """

    name: str
    model: str
    revision: int
    inputs: Mapping[str, str]
    outputs: Mapping[str, str]
    run: Callable[[Mapping[str, Any], Sequence[str]], Outcome]


@dataclass(frozen=True, slots=True)
class NodeResult:
    """A finished node.

    Attributes
    ----------
    inputs, outputs
        What it took and what it gave.
    record : mapping or None
        Record of the calculation; its ``upstream`` names the records in front of it.
    key : str
        Digest of model, revision and inputs; equal keys mean equal calculations.
    warnings : tuple of str
        Own ones as ``code@node``, then those of the nodes in front of it.
    assumptions : mapping
        Pair by name, each with its word and the node that states it.
    conflicts : tuple of str
        Assumptions for which two nodes on a path state different words.
    """

    inputs: Mapping[str, Any]
    outputs: Any
    record: Mapping[str, Any] | None
    key: str
    warnings: tuple[str, ...]
    assumptions: Mapping[str, tuple[str, str]]
    conflicts: tuple[str, ...]

    def scope(self, conversions: Mapping[str, Callable[[Any], Any]]) -> _Scope:
        """What a step may look at; an input that was left out counts with the default of the model."""
        defaults = self.record["defaults"] if self.record else {}
        return _Scope({**defaults, **{name: value for name, value in self.inputs.items() if value not in (None, "")}}, self.outputs, conversions)

    def handed_on(self, step: Step, linked: bool, conversions: Mapping[str, Callable[[Any], Any]]) -> dict[str, Any] | None:
        """What a step takes from this node."""
        scope = self.scope(conversions)
        return step.values(scope.inputs, scope.outputs, linked=linked, conversions=conversions)


class Graph:
    """Nodes and steps in an order in which they can be run.

    Parameters
    ----------
    nodes : sequence of Node
    steps : sequence of Step
    conversions : mapping, optional
        Functions for :class:`Converted`, by name.

    Raises
    ------
    GraphError
        For a cycle, a wrong unit, an unknown name or two nodes with one name.
    """

    def __init__(self, nodes: Sequence[Node], steps: Sequence[Step],
                 conversions: Mapping[str, Callable[[Any], Any]] | None = None) -> None:
        self.nodes = {node.name: node for node in nodes}
        self.steps, self.conversions = tuple(steps), dict(conversions or {})
        if len(self.nodes) != len(nodes):
            raise GraphError("Two nodes have the same name.", code="unknown_name")
        for step in self.steps:
            self._check(step)
        self.order = self._sorted()
        #: Results by key. Emptying it changes the time of a run and nothing else.
        self.store: dict[str, Outcome] = {}
        #: Names of the nodes that the last run had to calculate.
        self.calculated: list[str] = []

    def _check(self, step: Step) -> None:
        for name in (step.source, step.target):
            if name not in self.nodes:
                raise GraphError(f"There is no node called {name}.", code="unknown_name")
        source, target = self.nodes[step.source], self.nodes[step.target]
        for item in step.fields:
            if item.name not in target.inputs:
                raise GraphError(f"{target.name} has no input called {item.name}.", code="unknown_name", field=item.name)
            given, wanted = item.source.unit(source), target.inputs[item.name]
            if given is not None and wanted and given != dimension(wanted):
                raise GraphError(f"{source.name} hands a value with another unit to {target.name}, {item.name} in {wanted}.",
                                 code="unit_mismatch", field=item.name)
        for condition in (*step.when, *(condition for item in step.fields for condition in item.when)):
            condition.of.unit(source)

    def _sorted(self) -> tuple[str, ...]:
        waiting = {name: {step.source for step in self.steps if step.target == name} for name in self.nodes}
        order: list[str] = []
        while waiting:
            ready = [name for name, sources in waiting.items() if not sources]  # in the order of the declaration
            if not ready:
                raise GraphError(f"These models need each other: {', '.join(waiting)}. Declare them as a coupled block.", code="cycle",
                                 details={"nodes": list(waiting)})
            order += ready
            for name in ready:
                del waiting[name]
            for sources in waiting.values():
                sources.difference_update(ready)
        return tuple(order)

    def run(self, values: Mapping[str, Mapping[str, Any]], *, only: Sequence[str] | None = None) -> dict[str, NodeResult]:
        """Run the nodes in order.

        Parameters
        ----------
        values : mapping
            Inputs by node. What a step fills wins over them; a step may also leave a field unknown.
        only : sequence of str, optional
            Nodes that are wanted. Whatever they need runs too. All nodes without it.

        Returns
        -------
        dict of str to NodeResult

        Raises
        ------
        GraphError
            ``two_sources`` when two steps give different values for one input, ``missing_input`` when an input stays
            unknown that a step was to fill.
        """
        wanted = set(self.nodes if only is None else only)
        for name in reversed(self.order):
            if name in wanted:
                wanted |= {step.source for step in self.steps if step.target == name}
        found: dict[str, NodeResult] = {}
        self.calculated = []
        for name in self.order:
            if name in wanted:
                found[name] = self._run_node(name, dict(values.get(name, {})), found)
        return found

    def _run_node(self, name: str, inputs: dict[str, Any], found: Mapping[str, NodeResult]) -> NodeResult:
        node, filled, used, closed = self.nodes[name], dict[str, tuple[Any, str]](), list[str](), list[Step]()
        for step in (step for step in self.steps if step.target == name):
            values = found[step.source].handed_on(step, bool(used), self.conversions)
            if values is None:
                closed.append(step)
            for key, value in (values or {}).items():
                known = filled.get(key)
                if known is not None and None not in (value, known[0]) and canonical_json(value) != canonical_json(known[0]):
                    raise GraphError(f"{step.source} and {known[1]} give different values for {key} of {name}.", code="two_sources",
                                     field=key)
                if known is None or known[0] is None:
                    filled[key] = value, step.source
            if values is not None and step.source not in used:
                used.append(step.source)
        inputs |= {key: value for key, (value, _) in filled.items() if value is not None or key not in inputs}
        unknown = [key for key in filled if inputs.get(key) is None]
        if unknown:
            raise GraphError(f"{name} needs {', '.join(unknown)}, which {filled[unknown[0]][1]} does not know.", code="missing_input",
                             field=unknown[0], details={"unknown": unknown})
        key = digest({"model": node.model, "revision": node.revision, "inputs": inputs})
        upstream = [str(record["record_key"]) for source in used if (record := found[source].record)]
        if key not in self.store:
            try:
                self.store[key] = node.run(inputs, upstream)
            except InputError as error:
                raise self._explained(name, error, closed, found) from error
            self.calculated.append(name)
        outcome = self.store[key]
        if outcome.record and outcome.record["upstream"] != upstream:  # the same calculation behind other records
            outcome = replace(outcome, record=with_upstream(outcome.record, upstream))
        warnings = [f"{code}@{name}" for code in outcome.warnings]
        assumptions = {pair: (word, name) for pair, word in outcome.assumptions.items()}
        conflicts: list[str] = []
        for source in used:
            earlier = found[source]
            warnings += [warning for warning in earlier.warnings if warning not in warnings]
            conflicts += [conflict for conflict in earlier.conflicts if conflict not in conflicts]
            for pair, (word, place) in earlier.assumptions.items():
                own = assumptions.setdefault(pair, (word, place))
                conflict = f"{pair}: {own[0]} at {own[1]}, {word} at {place}"
                if own[0] != word and conflict not in conflicts:
                    conflicts.append(conflict)
        return NodeResult(inputs, outcome.outputs, outcome.record, key, tuple(warnings), assumptions, tuple(conflicts))

    def _explained(self, name: str, error: InputError, closed: Sequence[Step], found: Mapping[str, NodeResult]) -> DomainError:
        """The refusal of a model; if a step that does not apply was to fill the input, with the reason why it does not."""
        for step in closed:
            if error.code == "missing_field" and error.field in {item.name for item in step.fields}:
                scope = found[step.source].scope(self.conversions)
                reasons = [f"{condition.of.path} is {condition.of.value(scope)}" for condition in step.when
                           if isinstance(condition.of, Taken) and not condition.holds(scope)]
                return GraphError(f"{name} needs {error.field}. The step from {step.source} that fills it does not apply"
                                  f"{': ' + ', '.join(reasons) if reasons else ''}.", code="missing_input", field=error.field,
                                  details={"unknown": [error.field]})
        return error


# Models that need each other.

@dataclass(frozen=True, slots=True)
class Coupled:
    """Models that need each other, solved together by fixed-point iteration.

    Attributes
    ----------
    nodes, steps
        The models and all steps between them.
    start : mapping of (str, str) to float
        First values for some inputs, by node and name, such that without the steps that fill them no cycle is left.
    tolerance : float
        Largest accepted relative change of these inputs over one round.
    maximum_rounds : int
    share : float
        Part of a change that is taken over. Below 1 it calms an iteration that swings.
    """

    nodes: tuple[Node, ...]
    steps: tuple[Step, ...]
    start: Mapping[tuple[str, str], float]
    tolerance: float = 1e-9
    maximum_rounds: int = 200
    share: float = 1.0

    def node(self, name: str, model: str, revision: int) -> Node:
        """The block as one node; inputs and outputs carry the name of their model in front."""
        cut = {place for step in self.steps for item in step.fields if (place := (step.target, item.name)) in self.start}
        if cut != set(self.start):
            raise GraphError("Every start value needs a step that fills its input.", code="unknown_name")
        forward = [Step(step.source, step.target, fields, step.when) for step in self.steps
                   if (fields := tuple(item for item in step.fields if (step.target, item.name) not in cut))]
        inner = Graph(self.nodes, forward)
        for step in self.steps:
            inner._check(step)
        filled = {(step.target, item.name) for step in self.steps for item in step.fields}

        def solve(inputs: Mapping[str, Any], upstream: Sequence[str]) -> Outcome:
            values: dict[str, dict[str, Any]] = {item.name: {} for item in self.nodes}
            for key, value in inputs.items():
                owner, _, variable = key.partition("/")
                values[owner][variable] = value
            unknowns = dict(self.start)
            for rounds in range(1, self.maximum_rounds + 1):
                for (owner, variable), value in unknowns.items():
                    values[owner][variable] = value
                found, residual = inner.run(values), 0.0
                for step in self.steps:
                    given = found[step.source].handed_on(step, False, {}) or {}
                    for item in step.fields:
                        place = step.target, item.name
                        if place in unknowns:
                            new, old = float(given[item.name]), unknowns[place]
                            residual = max(residual, abs(new - old) / max(abs(new), abs(old), 1e-300))
                            unknowns[place] = old + self.share * (new - old)
                if not isfinite(residual):
                    break
                if residual <= self.tolerance:
                    outputs: dict[str, Any] = {owner: item.outputs for owner, item in found.items()}
                    outputs["coupling"] = {"rounds": rounds, "residual": residual}
                    return Outcome(outputs, tuple(warning.partition("@")[0] for item in found.values() for warning in item.warnings),
                                   {pair: word for item in found.values() for pair, (word, _) in item.assumptions.items()})
            raise ConvergenceError(f"{name} did not settle in {self.maximum_rounds} rounds.",
                                   details={"residual": residual, "tolerance": self.tolerance})

        return Node(name, model, revision,
                    {f"{item.name}/{key}": unit for item in self.nodes for key, unit in item.inputs.items() if (item.name, key) not in filled},
                    {**{f"{item.name}/{key}": unit for item in self.nodes for key, unit in item.outputs.items()},
                     "coupling/rounds": "1", "coupling/residual": "1"}, solve)

