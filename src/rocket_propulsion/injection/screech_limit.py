"""Hydrogen velocity below which engines with coaxial oxygen-hydrogen elements begin to screech: a rule from the 113 transitions of one engine.

NASA cooled the hydrogen of an engine with 421 coaxial elements until the first tangential mode began to oscillate [1]_ [2]_. The velocity of the hydrogen at that moment depends on one thing that was varied, the bore of
the oxygen tube::

    u_H = u_0 (D_O/D_0)^b

It does not depend on the chamber pressure (0.9 to 3.5 MPa), the contraction ratio (1.5 to 4.5), the flow per element and the area of the hydrogen annulus: their exponents are zero within twice their standard errors. With the mixture ratio (3 to 7.8) it rises weakly, exponent 0.22 +- 0.08, which the rule leaves out.
The constants, the exponent and the error for an injector that is not among them are calculated from the firings by ``scripts/screech_rule.py`` and stored beside this module.

It is an observation, not a theory. The feed coupling of Feiler and Heidmann and the chamber modes of this library do not give it (``validation/nasa_screech``). Every firing was made in a chamber of 0.27 m, so nothing
here says how the limit changes with the size of the chamber or the frequency of its modes. Recessed oxygen tubes were far more stable than the rule.

References
----------
.. [1] NASA-TN-D-3373-WANHAINEN-1966. J. P. Wanhainen, H. C. Parish and E. W. Conrad, NASA TN D-3373, 1966, Table II, https://ntrs.nasa.gov/citations/19660011747
.. [2] NASA-TN-D-4733-WANHAINEN-1968. J. P. Wanhainen, C. E. Feiler and C. J. Morgan, NASA TN D-4733, 1968, Table II, https://ntrs.nasa.gov/citations/19680021046
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from importlib.resources import files
from typing import Any

from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.core.metadata import WarningMessage
from rocket_propulsion.core.validation import numeric_range_guard
from rocket_propulsion.thermodynamics.real_fluids import reference_fluid

from ._checks import positive

__all__ = ["ScreechLimit", "screech_limit"]


@lru_cache(maxsize=1)
def _rule() -> dict[str, Any]:
    return json.loads(files("rocket_propulsion.injection").joinpath("data", "screech_rule.json").read_text("utf-8"))


@dataclass(frozen=True, slots=True)
class ScreechLimit:
    """Hydrogen velocity and temperature at which screech begins.

    Attributes
    ----------
    hydrogen_velocity_m_s : float
        Below it the engine is expected to screech.
    velocity_range_m_s : tuple of float
        Holds 90 % of the transitions of injectors that are not among the firings.
    hydrogen_temperature_k : float
        Temperature at which the given flow leaves the annulus with that velocity. Colder hydrogen is slower.
    temperature_range_k : tuple of float
        For both ends of the range of the velocity.
    warnings : tuple of WarningMessage
    """

    hydrogen_velocity_m_s: float
    velocity_range_m_s: tuple[float, float]
    hydrogen_temperature_k: float
    temperature_range_k: tuple[float, float]
    warnings: tuple[WarningMessage, ...]


def _temperature(flux_kg_m2_s: float, velocity_m_s: float, pressure_pa: float) -> float:
    """Temperature of parahydrogen whose density is the flux over the velocity; the ends of the equation of state if none is inside."""
    fluid, density = reference_fluid("parahydrogen"), flux_kg_m2_s / velocity_m_s
    low, high = 20.0, 900.0
    for _ in range(60):
        middle = 0.5 * (low + high)
        low, high = (middle, high) if fluid.state_tp(middle, pressure_pa).density_kg_m3 > density else (low, middle)
    return 0.5 * (low + high)


@numeric_range_guard("oxygen_bore_m")
def screech_limit(*, oxygen_bore_m: float, hydrogen_area_m2: float, hydrogen_flow_kg_s: float, pressure_pa: float) -> ScreechLimit:
    """Hydrogen velocity and temperature at which an engine with coaxial elements begins to screech [1]_ [2]_.

    Parameters
    ----------
    oxygen_bore_m : float
        Diameter of the oxygen tube at its end, 1.32 to 2.79 mm.
    hydrogen_area_m2 : float
        Section of all annuli at their end.
    hydrogen_flow_kg_s : float
        Flow through all annuli.
    pressure_pa : float
        Chamber pressure at the injector.

    References
    ----------
    .. [1] NASA-TN-D-3373-WANHAINEN-1966, Table II, https://ntrs.nasa.gov/citations/19660011747
    .. [2] NASA-TN-D-4733-WANHAINEN-1968, Table II, https://ntrs.nasa.gov/citations/19680021046
    """
    rule = _rule()
    bore, pressure = positive(oxygen_bore_m, "oxygen_bore_m"), positive(pressure_pa, "pressure_pa")
    flux = positive(hydrogen_flow_kg_s, "hydrogen_flow_kg_s") / positive(hydrogen_area_m2, "hydrogen_area_m2")
    smallest, largest = rule["range"]["bore_m"]
    if not 0.99 * smallest <= bore <= 1.01 * largest:
        raise DomainError(f"The firings have oxygen bores of {1e3 * smallest:.2f} to {1e3 * largest:.2f} mm; the rule is not continued beyond them.", code="outside_the_firings", field="oxygen_bore_m")
    if pressure > 2e7:
        raise DomainError("The pressure lies far beyond the firings.", code="outside_the_firings", field="pressure_pa")
    velocity = rule["velocity_m_s"] * (bore / rule["bore_m"]) ** rule["exponent"]
    ends = (velocity * rule["factor"]["lower"], velocity * rule["factor"]["upper"])
    warnings = [WarningMessage("one_engine", "The rule comes from one engine with a chamber of 0.27 m whose first tangential mode screeched near 3400 Hz. How the limit changes with the chamber is not known.", "warning")]
    low, high = rule["range"]["pressure_pa"]
    if not low <= pressure <= high:
        warnings.append(WarningMessage("outside_the_firings", f"The firings had {1e-6 * low:.1f} to {1e-6 * high:.1f} MPa.", "warning", "pressure_pa"))
    return ScreechLimit(velocity, ends, _temperature(flux, velocity, pressure), (_temperature(flux, ends[0], pressure), _temperature(flux, ends[1], pressure)), tuple(warnings))
