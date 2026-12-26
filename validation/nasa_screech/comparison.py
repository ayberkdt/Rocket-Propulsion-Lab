"""Rows of the comparison with the hydrogen temperatures at which NASA's engine with 421 elements began to screech.

Four models get their constants from the tests of one injector and predict the transition temperature of all others: twelve injectors at one operating point, and the first one at other pressures and contraction
ratios.

* ``velocity ratio``: the hydrogen is so and so many times faster than the oxygen (NASA TN D-3373 [1]_).
* ``correlation``: a constant ``u_H D_O^1.25/(O/F)^(1/2)`` (NASA TN D-4733 [2]_), whose exponents were fitted to all these tests.
* ``feed coupling``: the sum of responses of Feiler and Heidmann [3]_ with their response of oxygen, and a fitted time lag.
* ``chamber``: the first tangential mode of this library, with the nozzle, the same feed coupling, and drops of oxygen whose half-life grows with the bore to the power 3/2; time lag and half-life are fitted.

References
----------
.. [1] NASA-TN-D-3373-WANHAINEN-1966. NASA TN D-3373, 1966, https://ntrs.nasa.gov/citations/19660011747
.. [2] NASA-TN-D-4733-WANHAINEN-1968. NASA TN D-4733, 1968, https://ntrs.nasa.gov/citations/19680021046
.. [3] NASA-TN-D-4040-FEILER-HEIDMANN-1967. NASA TN D-4040, 1967, https://ntrs.nasa.gov/citations/19670019411
"""

from __future__ import annotations

import cmath
import json
import math
import statistics
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from functools import cache, cached_property
from itertools import pairwise
from typing import Any

from rocket_propulsion.acoustics.chamber_modes import chamber_modes
from rocket_propulsion.acoustics.combustion_response import FixedFlameTemperature
from rocket_propulsion.acoustics.spray_response import SprayResponse
from rocket_propulsion.api import acoustics_routes
from rocket_propulsion.injection.gas_dome import GasDome
from rocket_propulsion.thermodynamics.real_fluids import reference_fluid

from .. import protocol
from ..protocol import Comparison, Row

SOURCE = "data/tests.json"
INCH, POUND, PSI, RANKINE = 0.0254, 0.45359237, 6894.757293168361, 5.0 / 9.0
#: Hydrogen temperatures of the search, K.
TEMPERATURES = tuple(28.0 * (350.0 / 28.0) ** (k / 40.0) for k in range(41))


@dataclass(frozen=True)
class Test:
    """One firing in SI units."""

    number: int
    report: str
    injector: str
    group: str
    outcome: str
    temperature_k: float
    pressure_pa: float
    hydrogen_kg_s: float
    oxygen_kg_s: float
    oxygen_bore_m: float
    hydrogen_area_m2: float
    contraction_ratio: float
    engine: tuple[tuple[str, float], ...]

    @property
    def mixture_ratio(self) -> float:
        return self.oxygen_kg_s / self.hydrogen_kg_s

    @property
    def flow_kg_s(self) -> float:
        return self.oxygen_kg_s + self.hydrogen_kg_s

    def size(self, name: str) -> float:
        return dict(self.engine)[name]

    @cached_property
    def modes(self) -> tuple[complex, complex, complex, complex]:
        """Complex growth rate of the first tangential mode over a uniform response ``R``: ``s_0 + a (R - R_0) + b (R - R_0)^2``, as ``R_0, s_0, a, b``."""
        problem = _chamber(round(self.pressure_pa, -3), round(self.mixture_ratio, 2), self.contraction_ratio, self.size("chamber_diameter_in") * INCH, self.size("cylinder_length_in") * INCH,
                           self.size("convergent_half_angle_deg"))
        return problem

    def growth(self, response: Callable[[complex], complex]) -> float:
        """Growth rate of the first tangential mode when the response is taken on the axis of steady oscillations.

        It is exact where it vanishes, which is all that a transition needs. The frequency is sought within 15 % of that at the uniform response.
        """
        centre, start, slope, bend = self.modes
        low, high = 0.85 * start.imag, 1.15 * start.imag

        def at(omega: float) -> complex:
            change = response(1j * omega) - centre
            return start + change * (slope + bend * change)

        omega = start.imag
        found = at(omega)
        # Secant steps for the frequency, kept inside the window.
        last, off = omega, found.imag - omega
        omega = min(max(found.imag, low), high)
        for _ in range(40):
            found = at(omega)
            now = found.imag - omega
            if abs(now) < 1e-7 * omega or omega in (low, high) and abs(omega - last) < 1e-9 * omega:
                break
            step = -now * (omega - last) / (now - off) if now != off else 0.5 * now
            last, off = omega, now
            omega = min(max(omega + min(max(step, -0.05 * omega), 0.05 * omega), low), high)
        return found.real

    def dome(self, temperature_k: float) -> GasDome:
        """The hydrogen side of the injector with gas of a temperature."""
        density, sound = _hydrogen(round(temperature_k, 6), round(self.pressure_pa, -2))
        area, entrance = self.hydrogen_area_m2, self.size("annulus_entrance_area_in2") * INCH ** 2
        inertia = self.size("annulus_length_in") * INCH / entrance + self.size("exit_length_in") * INCH / area
        return GasDome(self.size("hydrogen_dome_in3") * INCH ** 3, entrance, area, inertia, density, sound, self.hydrogen_kg_s)


@cache
def _hydrogen(temperature_k: float, pressure_pa: float) -> tuple[float, float]:
    state = reference_fluid("parahydrogen").state_tp(temperature_k, pressure_pa)
    return state.density_kg_m3, state.speed_of_sound_m_s


@cache
def _chamber(pressure_pa: float, mixture_ratio: float, contraction: float, diameter_m: float, length_m: float, angle_deg: float) -> tuple[complex, complex, complex, complex]:
    problem = acoustics_routes._problem({"propellant_pair": "LOX_LH2", "fuel_temperature_k": 60.0, "chamber_pressure_pa": pressure_pa, "oxidizer_fuel_ratio": mixture_ratio, "chamber_radius_m": 0.5 * diameter_m,
                                         "chamber_length_m": length_m, "contraction_ratio": contraction, "convergent_half_angle_deg": angle_deg,
                                         "throat_curvature_ratio": 0.5, "entrance_curvature_ratio": 0.5, "combustion_distribution": "uniform",
                                         "combustion_planes": 8})
    chamber, fixed = problem.bare, FixedFlameTemperature(problem.gas["gamma"])(0j)
    near = chamber.rigid_frequency_hz(1, 1, 0)

    def solved(response: complex) -> complex:
        found = [mode for mode in chamber_modes(chamber, tangential_order=1, minimum_frequency_hz=0.8 * near, maximum_frequency_hz=1.2 * near, response=lambda s: response + fixed)]
        mode = min(found, key=lambda item: abs(item.frequency_hz - near))
        return complex(mode.growth_rate_s, 2.0 * math.pi * mode.frequency_hz)

    first, second = solved(1.0), solved(1.5)
    centre = 1.0 - 0.5 * first.real / (second.real - first.real)
    middle, more, less = solved(centre), solved(centre + 0.4), solved(centre - 0.4)
    return centre, middle, (more - less) / 0.8, (more + less - 2.0 * middle) / 0.32


def tests(data: Mapping[str, Any], engine: tuple[tuple[str, float], ...]) -> list[Test]:
    """All firings."""
    found = []
    for item in data["injectors"]:
        for number, temperature, pressure, hydrogen, oxygen, _, _, _, outcome in item["rows"]:
            found.append(Test(number, "TN D-3373", item["name"], "injectors", outcome, temperature * RANKINE, pressure * PSI, hydrogen * POUND, oxygen * POUND, item["oxygen_diameter_in"] * INCH,
                              item["hydrogen_area_in2"] * INCH ** 2, dict(engine)["contraction_ratio_of_the_first_report"], engine))
    first = next(item for item in data["injectors"] if item["name"] == data["reference_injector"])
    for series in data["operating_points"]:
        for number, temperature, pressure, _, _, hydrogen, oxygen, _, outcome in series["rows"]:
            found.append(Test(number, "TN D-4733", f"contraction ratio {series['contraction_ratio']}", "operating points", outcome, temperature * RANKINE, pressure * PSI, hydrogen * POUND, oxygen * POUND,
                              first["oxygen_diameter_in"] * INCH, first["hydrogen_area_in2"] * INCH ** 2, series["contraction_ratio"], engine))
    return found


# Models -----------------------------------------------------------------------------------------------------------------------------

#: Excess of a test over its limit at a hydrogen temperature: positive means unstable.
Excess = Callable[[Test, float], float]


def velocity_ratio(limit: float) -> Excess:
    def excess(test: Test, temperature_k: float) -> float:
        fast = test.hydrogen_kg_s / (_hydrogen(round(temperature_k, 6), round(test.pressure_pa, -2))[0] * test.hydrogen_area_m2)
        slow = test.oxygen_kg_s / (OXYGEN_DENSITY * test.size("elements") * math.pi / 4.0 * test.oxygen_bore_m ** 2)
        return 1.0 - fast / slow / limit
    return excess


def correlation(limit: float) -> Excess:
    def excess(test: Test, temperature_k: float) -> float:
        fast = test.hydrogen_kg_s / (_hydrogen(round(temperature_k, 6), round(test.pressure_pa, -2))[0] * test.hydrogen_area_m2)
        return 1.0 - fast * (test.oxygen_bore_m / 1e-3) ** 1.25 / math.sqrt(test.mixture_ratio) / limit
    return excess


#: Oxygen as NASA TN D-3373 has it in its velocities, kg/m^3.
OXYGEN_DENSITY = 1206.0


@cache
def _impedance(test: Test, temperature_k: float) -> tuple[complex, complex, complex]:
    """``A, B, C`` of ``-(m/m_H)/p_c Z(s) = A + B s + C/s`` of the injector, from three values of :meth:`GasDome.admittance`."""
    dome, scale = test.dome(temperature_k), 2.0e4
    one, two, three = (-1.0 / dome.admittance(s, total_mass_flow_kg_s=test.flow_kg_s, chamber_pressure_pa=test.pressure_pa) for s in (scale + 0j, -scale + 0j, 2.0 * scale + 0j))
    constant, odd = 0.5 * (one + two), 0.5 * (one - two)
    rising = (three - constant - 0.5 * odd) / 1.5
    return constant, rising / scale, (odd - rising) * scale


def _hydrogen_response(test: Test, temperature_k: float, lag_s: float, s: complex) -> complex:
    """Relative change of the burned hydrogen over the relative chamber pressure, as a share of the whole flow."""
    constant, rising, falling = _impedance(test, temperature_k)
    return cmath.exp(-s * lag_s) / (constant + rising * s + falling / s)


def feed_coupling(lag_s: float, oxygen_response: float = 0.55, nozzle_response: float = -0.833) -> Excess:
    """Sum of responses at the frequency of the rigid cylinder [3]_."""
    def excess(test: Test, temperature_k: float) -> float:
        s = 1j * test.modes[1].imag
        return nozzle_response + test.oxygen_kg_s / test.flow_kg_s * oxygen_response + _hydrogen_response(test, temperature_k, lag_s, s).real
    return excess


def drops(half_life_s: float) -> SprayResponse:
    """Oxygen at 300 psi, NASA TN D-3749 Table I, injected at 140 R."""
    return SprayResponse(half_life_s, 275.0 / 300.0, 0.421 * 234.0 / (6.5 * 63.8), 6.5, 24.0, 140.0 / 234.0)


def chamber(lag_s: float, half_life_s: float) -> Excess:
    """Growth rate of the first tangential mode, 1/s."""
    known: dict[Test, tuple[complex, complex, complex, float, float]] = {}

    def oxygen(test: Test) -> Callable[[complex], complex]:
        if test not in known:
            reference = 300.0 * PSI / 1.89
            life = half_life_s * (test.oxygen_bore_m / (0.052 * INCH)) ** 1.5 / math.sqrt(test.pressure_pa / test.contraction_ratio / reference)
            omega = test.modes[1].imag
            spray, step = drops(life), 0.04 * omega
            low, middle, high = (spray(1j * omega + 1j * k * step) for k in (-1, 0, 1))
            known[test] = (middle, (high - low) / (2j * step), (high + low - 2.0 * middle) / (1j * step) ** 2, omega, test.oxygen_kg_s / test.flow_kg_s)
        middle, slope, bend, omega, share = known[test]
        return lambda s: share * (middle + (s - 1j * omega) * (slope + 0.5 * bend * (s - 1j * omega)))

    def excess(test: Test, temperature_k: float) -> float:
        drop_response = oxygen(test)
        return test.growth(lambda s: drop_response(s) + _hydrogen_response(test, temperature_k, lag_s, s))
    return excess


def transition(excess: Excess, test: Test) -> float | None:
    """Highest hydrogen temperature below which the test is unstable; None if it is stable down to 28 K."""
    values = [excess(test, temperature) for temperature in TEMPERATURES]
    if values[-1] > 0.0:
        return math.inf
    for (low, below), (high, above) in reversed(list(pairwise(zip(TEMPERATURES, values, strict=True)))):
        if below > 0.0 >= above:
            for _ in range(40):
                middle = 0.5 * (low + high)
                low, high = (middle, high) if excess(test, middle) > 0.0 else (low, middle)
            return 0.5 * (low + high)
    return None


def difference(found: float | None, test: Test) -> float:
    """Relative difference of the transition temperature; one for a missing transition."""
    return 1.0 if found is None or math.isinf(found) else abs(found / test.temperature_k - 1.0)


MODELS = ("velocity ratio", "correlation", "feed coupling", "chamber")


class Candidate:
    """A model with every choice of its constants, solved once for every firing."""

    def __init__(self, name: str, text: Mapping[str, Any]) -> None:
        self.name = name
        self.rule = {"velocity ratio": velocity_ratio, "correlation": correlation}.get(name)
        lags = [1e-6 * k for k in range(*text["fit"]["lag_us"])]
        self.choices: dict[tuple[float, ...], Excess] = {}
        if name == "feed coupling":
            self.choices = {(lag,): feed_coupling(lag) for lag in lags}
        if name == "chamber":
            self.choices = {(lag, 1e-6 * life): chamber(lag, 1e-6 * life) for life in text["fit"]["half_life_us"] for lag in lags}
        self.solved: dict[tuple[tuple[float, ...], Test], float | None] = {}

    def transition(self, constants: tuple[float, ...], test: Test) -> float | None:
        if self.rule is not None:
            return transition(self.rule(constants[0]), test)
        if (constants, test) not in self.solved:
            self.solved[constants, test] = transition(self.choices[constants], test)
        return self.solved[constants, test]

    def fitted(self, chosen: Sequence[Test]) -> tuple[float, ...]:
        """Constants from some transitions."""
        if self.rule is not None:
            # The limit at which each test sits exactly on its measured temperature.
            one = self.rule(1.0)
            return (statistics.median(1.0 - one(test, test.temperature_k) for test in chosen),)
        return min(self.choices, key=lambda constants: statistics.median(difference(self.transition(constants, test), test) for test in chosen))


def _firings(text: Mapping[str, Any], data: Mapping[str, Any]) -> list[Test]:
    stored = data[SOURCE]
    engine = tuple((name, float(value)) for name, value in stored["engine"].items() if isinstance(value, int | float))
    return tests({**stored, "reference_injector": text["inputs"]["reference_injector"]}, engine)


def _row(split: str, name: str, test: Test, found: float | None, role: str) -> Row:
    where = {"test": test.number, "report": test.report, "injector": test.injector, "group": test.group, "model": name, "mixture_ratio": round(test.mixture_ratio, 2)}
    if found is None or math.isinf(found):
        where["no_transition"] = "stable" if found is None else "unstable"
        found = TEMPERATURES[0] if found is None else TEMPERATURES[-1]
    return Row("hydrogen temperature at the transition", where, test.temperature_k, found, role=role, split=split)


def sample(text: Mapping[str, Any], data: Mapping[str, Any]) -> Comparison:
    """Every ninth transition with the constants that the stored result has for the reference injector. Finding the constants again takes four minutes."""
    constants = json.loads((protocol.FOLDER / "nasa_screech" / "result.json").read_text("utf-8"))["extra"]["constants"]
    rules = {"velocity ratio": velocity_ratio, "correlation": correlation, "feed coupling": feed_coupling, "chamber": chamber}
    chosen = [test for test in _firings(text, data) if test.outcome == "transition"][::9]
    return Comparison([_row("reference injector", name, test, transition(excess, test), "fitted" if test.injector == text["inputs"]["reference_injector"] else "predicted")
                       for name in MODELS for excess in (rules[name](*constants[name]["reference injector"]),) for test in chosen])


def compare(text: Mapping[str, Any], data: Mapping[str, Any]) -> Comparison:
    """Transition temperature of every firing with four models, in both splits."""
    limit, firings = text["inputs"]["limit"], _firings(text, data)
    moving = [test for test in firings if test.outcome == "transition"]
    first = [test for test in moving if test.injector == text["inputs"]["reference_injector"]]
    injectors = list(dict.fromkeys(test.injector for test in moving if test.group == "injectors"))
    rows: list[Row] = []
    extra: dict[str, Any] = {"constants": {}, "right_side": {}, "within_the_limit": {}}

    for name in MODELS:
        model = Candidate(name, text)
        constants = model.fitted(first)
        extra["constants"][name] = {"reference injector": list(constants)}
        within = {group: {"within": 0, "of": 0} for group in ("injectors", "operating points")}
        for test in moving:
            found, known = model.transition(constants, test), test in first
            rows.append(_row("reference injector", name, test, found, "fitted" if known else "predicted"))
            if not known:
                within[test.group]["of"] += 1
                within[test.group]["within"] += difference(found, test) <= limit
        extra["within_the_limit"][name] = within
        still = [test for test in firings if test.outcome != "transition"]
        right = 0
        for test in still:
            found = model.transition(constants, test)
            right += (found is None or found <= test.temperature_k) == (test.outcome == "stable")
        extra["right_side"][name] = {"right": right, "of": len(still)}
        inside = 0
        for left_out in injectors:
            others = model.fitted([test for test in moving if test.group == "injectors" and test.injector != left_out])
            extra["constants"][name][f"without {left_out}"] = list(others)
            for test in moving:
                if test.injector == left_out:
                    found = model.transition(others, test)
                    rows.append(_row("all other injectors", name, test, found, "predicted"))
                    inside += difference(found, test) <= limit
        extra["within_the_limit"][name]["injectors, constants from all others"] = {"within": inside, "of": sum(test.group == "injectors" for test in moving)}
    return Comparison(rows, extra=extra)
