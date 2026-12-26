"""HTTP route for oscillations that a small disturbance does not start: steady states over the growth rate, and how hard one has to push.

The handler translates JSON to :mod:`rocket_propulsion.acoustics.triggering`, which documents the equations and their sources; ``docs/NONLINEAR_OSCILLATIONS.md`` shows
where the numbers of the table can come from. The answer is strict JSON.
"""

from __future__ import annotations

from typing import Any

from rocket_propulsion.acoustics.triggering import (
    LongitudinalModes,
    SteadyOscillation,
    oscillation_branch,
    tabulated_change,
)
from rocket_propulsion.api.acoustics_routes import _about, _rates, _table
from rocket_propulsion.api.aero_routes import _clean, _number, _positive
from rocket_propulsion.core.errors import InputError
from rocket_propulsion.core.metadata import WarningMessage
from rocket_propulsion.core.validation import numeric_range_guard

#: Example of the guide: heptane drops in a longitudinal wave, amplitude of the pressure and gain of the growth rate in 1/s.
_GAINS = [[0.0, 0.0], [0.03, 21.0], [0.06, 95.0], [0.08, 197.0], [0.10, 439.0], [0.12, 208.0], [0.14, -30.0], [0.17, -265.0], [0.20, -401.0], [0.25, -523.0]]


@numeric_range_guard("gain_table")
def oscillation_branch_route(payload: dict[str, Any]) -> dict[str, Any]:
    """Steady longitudinal oscillations when the growth rate depends on the amplitude, and the push that starts one [1]_.

    Parameters
    ----------
    payload : dict
        growth_rates_s : list of float, default [-118, -1299, -1059]
            Growth rates of small oscillations of 1L, 2L, ..., 2 to 16 of them; the harmonics must be damped.
        fundamental_frequency_hz, gamma : float, default 1050, 1.2
        gain_table : list of [amplitude, gain]
            Pressure amplitude of 1L over the chamber pressure, from zero, and what the growth rate of 1L gains there in 1/s. By default the example of the guide.

    Returns
    -------
    dict
        ``here`` with every steady oscillation at the given growth rate, ``trigger_amplitude`` between the quiet state and the large one, ``turning_points``,
        ``lowest_growth_rate_s`` below which nothing can start an oscillation, and the ``branch``.

    References
    ----------
    .. [1] CULICK-1976. F. E. C. Culick, Acta Astronautica 3, 715-757, 1976.
    """
    rates = _rates(payload.get("growth_rates_s", [-118.0, -1299.0, -1059.0]), "growth_rates_s")
    amplitudes, gains = _table(payload if "gain_table" in payload else {"gain_table": _GAINS}, "gain_table", ("amplitude", "growth_change_s"))
    if any(amplitude > 1.0 for amplitude in amplitudes):
        raise InputError("An amplitude above the chamber pressure has no meaning here.", field="gain_table")
    with _about("gain_table"):
        change = tabulated_change(amplitudes, gains)
    system = LongitudinalModes(tuple(rates), _positive(payload, "fundamental_frequency_hz", 1050.0), _number(payload, "gamma", 1.2), change=change)
    branch = oscillation_branch(system, largest_amplitude=amplitudes[-1])

    def row(state: SteadyOscillation) -> dict[str, Any]:
        return {"growth_rate_s": state.growth_rate_s, "amplitude": state.amplitudes[0], "second_amplitude": state.amplitudes[1], "stable": state.stable,
                "frequency_shift_hz": state.frequency_shift_hz}

    here = branch.at(rates[0])
    lowest = min(state.growth_rate_s for state in (*branch.points, *branch.turning_points))
    trigger = branch.trigger_amplitude(rates[0])
    warnings = [WarningMessage("invented_gains", "The oscillation follows from the table alone. How the combustion of an engine answers a strong wave has to be measured or calculated; "
                               "no measured pulse test was compared with this.", "info", "gain_table")]
    if rates[0] < 0.0 and trigger is not None:
        warnings.append(WarningMessage("can_be_triggered", "Every small oscillation dies out, and a strong push starts one that stays.", "warning", "growth_rates_s"))
    if branch.ended != "stopped" and not here and rates[0] >= 0.0:
        warnings.append(WarningMessage("branch_ended", f"The oscillations could not be followed to this growth rate: {branch.ended}.", "warning", "gain_table"))
    return _clean({
        "here": [row(state) for state in here], "trigger_amplitude": trigger, "loudest_stable_amplitude": max((state.amplitudes[0] for state in here if state.stable), default=None),
        "turning_points": [{name: value for name, value in row(state).items() if name != "stable"} for state in branch.turning_points], "lowest_growth_rate_s": lowest, "margin_s": lowest - rates[0], "steepening_rate_s": system.steepening_rate_s,
        "branch": [row(state) for state in branch.points], "warnings": warnings})


OSCILLATION_ROUTES = {"/api/v1/acoustics/oscillation-branch": oscillation_branch_route}
