"""A reaction mechanism written out as straight lines of Python.

A mechanism is a table, and a loop over a table spends most of its time on finding out what to do next. Here the loops are written out once: every rate coefficient, third body, rate and entry of the Jacobian [1]_
becomes a line with its numbers in place, and Python compiles the text. Factors of one, terms of zero and powers that occur twice are left out.

Every line does what the loop would do, in the same order, so the answers are the same to the last bit. ``tests/test_rate_program.py`` has the loops and compares.

Only numbers go into the text, by :func:`repr`, and no name from a mechanism does.

References
----------
.. [1] NASA-RP-1328. K. Radhakrishnan, "LSENS -- A General Chemical Kinetics and Sensitivity Analysis Code for Homogeneous Gas-Phase Reactions. I. Theory and Numerical Solution Procedures", NASA RP-1328, 1994, chapter 2. https://ntrs.nasa.gov/citations/19950008642
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from math import exp, fsum, isfinite, log
from typing import Any, NoReturn

from rocket_propulsion.core.constants import MOLAR_GAS_CONSTANT_J_MOL_K
from rocket_propulsion.core.errors import DomainError, InputError

from .mixtures import REFERENCE_PRESSURE_PA
from .nasa_polynomials import UNIVERSAL_GAS_CONSTANT_J_MOL_K
from .species import Species

__all__ = ["ReactionTable", "program"]

#: Species by their place in the mechanism, with their number of moles.
Orders = Sequence[tuple[int, int]]


@dataclass(frozen=True, slots=True)
class ReactionTable:
    """One reaction with indices for its species.

    Attributes
    ----------
    reactants, products, net : sequence of (int, int)
        Place of the species and its moles; ``net`` has the change of moles.
    efficiencies : sequence of float or None
        Efficiency of every species as third body.
    arrhenius : tuple of float
        Factor in SI units, exponent of the temperature and activation energy in J/mol.
    forward : callable or None
        ``f(temperature, third_body)`` with the rate coefficient and its derivative with the third body, for a reaction with falloff.
    """

    reactants: Orders
    products: Orders
    net: Orders
    efficiencies: Sequence[float] | None
    arrhenius: tuple[float, float, float]
    forward: Callable[[float, float | None], tuple[float, float]] | None


def _number(value: float) -> str:
    if not isfinite(value):
        raise InputError("A mechanism must have finite numbers.", field="mechanism")
    return repr(value) if value >= 0.0 else f"({value!r})"


def _product(orders: Orders) -> list[str]:
    return [f"c{i}" if order == 1 else f"c{i}**{order}" for i, order in orders]


def _joined(factors: Sequence[str]) -> str:
    return "*".join(factors) or "1.0"


def _grouped(factors: Sequence[str]) -> list[str]:
    """Factors that the loop multiplies with each other before they meet the rest."""
    return [f"({_joined(factors)})"] if len(factors) > 1 else list(factors)


def _sum(terms: Sequence[tuple[int, str]]) -> str:
    """Sum of whole multiples in the given order."""
    text = ""
    for count, name in terms:
        size = "" if abs(count) == 1 else f"{abs(count)}*"
        text += (f"{'-' if count < 0 else ''}" if not text else f" {'-' if count < 0 else '+'} ") + size + name
    return text or "0.0"


def _polynomials(species: Sequence[Species]) -> list[str]:
    """``cp/R``, ``h/(R T)`` and ``s0/R`` of all species; those with the same ranges share their tests."""
    lines = ["def thermo(t):", " if not 0.0 < t < 1e300: refuse(-1, t)", " t2 = t*t; t3 = t*t*t; t4 = t*t*t*t; u = 1.0/t; u2 = 1.0/t2; w = log(t)"]
    groups: dict[tuple[tuple[float, float], ...], list[int]] = {}
    for i, item in enumerate(species):
        groups.setdefault(tuple((part.minimum_temperature_k, part.maximum_temperature_k) for part in item.intervals), []).append(i)
    for edges, members in groups.items():
        for position, (low, high) in enumerate(edges):
            last = position == len(edges) - 1
            lines.append(f" {'el' if position else ''}if {_number(low)} <= t {'<=' if last else '<'} {_number(high)}:")
            for i in members:
                a1, a2, a3, a4, a5, a6, a7, b1, b2 = species[i].intervals[position].coefficients
                for name, terms in ((f"p{i}", ((a1, "{}*u2"), (a2, "{}*u"), (a3, "{}"), (a4, "{}*t"), (a5, "{}*t2"), (a6, "{}*t3"), (a7, "{}*t4"))),
                                    (f"h{i}", ((-a1, "{}*u2"), (a2, "{}*w*u"), (a3, "{}"), (a4, "{}*t/2.0"), (a5, "{}*t2/3.0"), (a6, "{}*t3/4.0"), (a7, "{}*t4/5.0"), (b1, "{}*u"))),
                                    (f"s{i}", ((-a1, "{}*u2/2.0"), (-a2, "{}*u"), (a3, "{}*w"), (a4, "{}*t"), (a5, "{}*t2/2.0"), (a6, "{}*t3/3.0"), (a7, "{}*t4/4.0"), (b2, "{}")))):
                    lines.append(f"  {name} = " + (" + ".join(form.format(_number(value)) for value, form in terms if value != 0.0) or "0.0"))
        lines.append(f" else: refuse({members[0]}, t)")
    names = range(len(species))
    lines.append(f" return [{', '.join(f'p{i}' for i in names)}], [{', '.join(f'h{i}' for i in names)}], [{', '.join(f's{i}' for i in names)}]")
    return lines


def _constants(size: int, reactions: Sequence[ReactionTable]) -> list[str]:
    """Equilibrium constants from ``h/(R T)`` and ``s0/R``."""
    lines = ["def equilibrium_constants(t, h, s):", f" scale = log({_number(REFERENCE_PRESSURE_PA)}/({_number(UNIVERSAL_GAS_CONSTANT_J_MOL_K)}*t))"]
    lines += [f" g{i} = h[{i}] - s[{i}]" for i in range(size)]
    for j, reaction in enumerate(reactions):
        change = fsum(count for _, count in reaction.net)
        terms = ", ".join(f"{'-' if count < 0 else ''}{'' if abs(count) == 1 else f'{abs(count)}*'}g{i}" for i, count in reaction.net)
        lines.append(f" x{j} = -fsum(({terms},))" + (f" + {_number(change)}*scale" if change else ""))
    return [*lines, f" return [{', '.join(f'exp(x{j} if not x{j} > 700.0 else 700.0)' for j in range(len(reactions)))}]"]


def _coefficients(size: int, reactions: Sequence[ReactionTable]) -> tuple[list[str], list[str | None]]:
    """Third bodies ``m`` and rate coefficients ``k``, with their derivatives ``d`` for reactions with falloff."""
    lines = [f" {', '.join(f'c{i}' for i in range(size))}, = c", f" {', '.join(f'e{j}' for j in range(len(reactions)))}, = constants", f" rt = {_number(MOLAR_GAS_CONSTANT_J_MOL_K)}*t"]
    bodies: dict[tuple[float, ...], str] = {}
    parts: dict[str, str] = {}
    third: list[str | None] = []

    def once(text: str) -> str:
        if text not in parts:
            parts[text] = f"q{len(parts)}"
            lines.append(f" {parts[text]} = {text}")
        return parts[text]

    for j, reaction in enumerate(reactions):
        if reaction.efficiencies is None:
            third.append(None)
        else:
            key = tuple(reaction.efficiencies)
            if key not in bodies:
                bodies[key] = f"m{len(bodies)}"
                terms = [f"c{i}" if value == 1.0 else f"{_number(value)}*c{i}" for i, value in enumerate(key) if value != 0.0]
                lines.append(f" {bodies[key]} = fsum(({', '.join(terms)},))" if terms else f" {bodies[key]} = 0.0")
            third.append(bodies[key])
        if reaction.forward is not None:
            lines += [f" k{j}, d{j} = forward[{j}](t, {third[-1]})", f" k{j} *= multiplier; d{j} *= multiplier"]
            continue
        factor, exponent, energy = reaction.arrhenius
        factors = [_number(factor), *([once(f"t**{_number(exponent)}")] if exponent != 0.0 else []), *([once(f"exp({_number(-energy)}/rt)")] if energy != 0.0 else [])]
        lines.append(f" k{j} = {_joined(factors)}*multiplier")
    return lines, third


def _rates(size: int, reactions: Sequence[ReactionTable]) -> list[str]:
    """Rate coefficients, forward and reverse rates and the production of every species."""
    found, third = _coefficients(size, reactions)
    lines = ["def rates(t, c, multiplier, constants):", *found]
    for j, reaction in enumerate(reactions):
        body = [third[j] or ""] if third[j] and reaction.forward is None else []
        lines += [f" f{j} = {_joined([f'k{j}', *_product(reaction.reactants), *body])}", f" r{j} = {_joined([f'k{j}/e{j}', *_product(reaction.products), *body])}", f" n{j} = f{j} - r{j}"]
    made = [_sum([(count, f"n{j}") for j, reaction in enumerate(reactions) for i, count in reaction.net if i == k]) for k in range(size)]
    every = range(len(reactions))
    return [*lines, f" return [{', '.join(f'k{j}' for j in every)}], [{', '.join(f'f{j}' for j in every)}], [{', '.join(f'r{j}' for j in every)}], [{', '.join(made)}]"]


def _slope(orders: Orders, k: int) -> list[str]:
    """Factors of the derivative of a product of concentrations with that of species ``k``."""
    order = 0
    for i, count in orders:
        order += count if i == k else 0
    first = [] if order == 1 else [f"{order}", f"c{k}" if order == 2 else f"c{k}**{order - 1}"]
    return [*first, *_product([(i, count) for i, count in orders if i != k])]


def _jacobian(size: int, reactions: Sequence[ReactionTable]) -> list[str]:
    """Derivatives of the production of every species with every concentration."""
    found, third = _coefficients(size, reactions)
    lines = ["def rates_jacobian(t, c, multiplier, constants):", *found]
    entries: list[list[list[tuple[int, str]]]] = [[[] for _ in range(size)] for _ in range(size)]
    for j, reaction in enumerate(reactions):
        body = [third[j] or ""] if third[j] and reaction.forward is None else []
        lines.append(f" i{j} = 1.0/e{j}")
        parts: dict[int, list[str]] = {}
        for orders, front in ((reaction.reactants, [f"k{j}"]), (reaction.products, [f"-i{j}", f"k{j}"])):
            for k in {i for i, _ in orders}:
                parts.setdefault(k, []).append(_joined([*front, *body, *_grouped(_slope(orders, k))]))
        if reaction.efficiencies is not None:
            lines.append(f" x{j} = {_joined(_product(reaction.reactants))} - {_joined([f'i{j}', *_grouped(_product(reaction.products))])}")
            scale, shared = f"k{j}" if reaction.forward is None else f"d{j}", dict[float, str]()
            for k, value in enumerate(reaction.efficiencies):
                if value != 0.0:
                    if value not in shared:
                        shared[value] = f"z{j}_{len(shared)}"
                        lines.append(f" {shared[value]} = {_joined([scale, *([] if value == 1.0 else [_number(value)]), f'x{j}'])}")
                    parts.setdefault(k, []).append(shared[value])
        for k, terms in parts.items():
            name = terms[0]
            if len(terms) > 1 or not name.startswith("z"):
                name = f"y{j}_{k}"
                lines.append(f" {name} = {' + '.join(terms)}")
            for i, count in reaction.net:
                entries[i][k].append((count, name))
    return [*lines, " return [" + ",\n  ".join(f"[{', '.join(_sum(entry) for entry in row)}]" for row in entries) + "]"]


def program(species: Sequence[Species], reactions: Sequence[ReactionTable]) -> dict[str, Callable[..., Any]]:
    """Functions of one mechanism.

    Parameters
    ----------
    species : sequence of Species
        In the order of the mechanism.
    reactions : sequence of ReactionTable

    Returns
    -------
    dict of str to callable
        ``thermo(t)``, ``equilibrium_constants(t, h, s)``, ``rates(t, c, multiplier, constants)`` and ``rates_jacobian(t, c, multiplier, constants)``, as :class:`.kinetics.Mechanism` uses them.
    """

    def refuse(i: int, t: float) -> NoReturn:
        if i < 0:
            raise DomainError("Temperature must be finite and positive.", field="temperature_k")
        item = species[i]
        raise DomainError(f"Temperature for {item.key} must be in [{item.minimum_temperature_k:g}, {item.maximum_temperature_k:g}] K.", code="property_temperature_out_of_range", field="temperature_k",
                          details={"species": item.key, "temperature_k": t})

    size = len(species)
    text = "\n".join([*_polynomials(species), *_constants(size, reactions), *_rates(size, reactions), *_jacobian(size, reactions)])
    space: dict[str, Any] = {"exp": exp, "fsum": fsum, "log": log, "refuse": refuse, "forward": [reaction.forward for reaction in reactions]}
    exec(compile(text, "<mechanism>", "exec"), space)  # noqa: S102 - the text has numbers and the names above, nothing from outside
    return {name: space[name] for name in ("thermo", "equilibrium_constants", "rates", "rates_jacobian")}
