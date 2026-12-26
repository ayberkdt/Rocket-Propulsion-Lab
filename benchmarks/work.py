"""Count the function calls of the main calculations and compare them with the stored counts.

Time on a shared machine varies by a factor of two; the number of calls does not vary at all. A change that makes a
calculation slower by doing more shows in the count, and the pipeline refuses it until the count is stored on purpose.
"""

from __future__ import annotations

import importlib
import json
import platform
import sys
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

import rocket_propulsion
from rocket_propulsion.api.routes import dispatch_calculation

STORED = Path(__file__).with_name("work.json")
PACKAGE = str(Path(rocket_propulsion.__file__).parent)
#: Growth that the check accepts. Last digits differ between platforms and can move an iteration by one step.
TOLERANCE = 0.03


def _equilibrium() -> None:
    chemistry = importlib.import_module("rocket_propulsion.thermochemistry")
    pair = chemistry.get_propellant_pair("LOX_CH4")
    for ratio in (2.9, 3.4, 3.9):
        chemistry.LocalEquilibriumProvider().solve(chemistry.EquilibriumProblem.hp(
            chemistry.reactants_for_mass_ratio(pair, ratio), pressure_pa=7e6))


def _storable() -> None:
    """Five mixtures of nitrogen tetroxide and monomethylhydrazine: four elements and 36 species, each mixture for the first time."""
    chemistry = importlib.import_module("rocket_propulsion.thermochemistry")
    for oxidizer in (1.0, 1.1, 1.2, 1.3, 1.4):
        chemistry.LocalEquilibriumProvider().solve(chemistry.EquilibriumProblem.hp({"N2O4(L)": oxidizer, "CH6N2(L)": 1.0}, pressure_pa=1e6))


def kinetic_impulse(tolerance: float) -> float:
    """Vacuum impulse in seconds of a small nozzle for hydrogen and oxygen, from the integrator for stiff equations."""
    chemistry = importlib.import_module("rocket_propulsion.thermochemistry")
    kinetics = importlib.import_module("rocket_propulsion.thermochemistry.nozzle_kinetics")
    found = kinetics.solve_nozzle_kinetics(
        reactants=chemistry.reactants_for_mass_ratio(chemistry.get_propellant_pair("LOX_LH2"), 6.0), chamber_pressure_pa=2e6, rtol=tolerance,
        nozzle=kinetics.HyperbolicNozzle(throat_radius_m=0.02, contraction_area_ratio=3.0, exit_area_ratio=40.0,
                                         convergent_half_angle_deg=30.0, divergent_half_angle_deg=15.0))
    return float(found.vacuum_specific_impulse_s)


def _states() -> None:
    """States of six fluids near the critical point and far from it, each fluid without earlier answers."""
    fluids = importlib.import_module("rocket_propulsion.thermodynamics.real_fluids")
    for key in fluids.REFERENCE_FLUID_KEYS:
        fluid = fluids.RealFluid(fluids.reference_fluid_model(key))
        for heat, press in ((0.98, 1.02), (1.0, 1.05), (1.02, 1.0), (0.8, 3.0), (1.5, 0.2), (1.9, 5.0)):
            fluid.state_tp(heat * fluid.model.t_crit_k, press * fluid.model.p_crit_pa)


def _saturation() -> None:
    fluids = importlib.import_module("rocket_propulsion.thermodynamics.real_fluids")
    fluid = fluids.RealFluid(fluids.reference_fluid_model("oxygen"))
    for step in range(12):
        fluid.saturation_t(70.0 + 7.0 * step)


def _route(name: str, **inputs: Any) -> Callable[[], None]:
    def run() -> None:
        dispatch_calculation(f"/api/v1/{name}", dict(inputs))
    return run


def _channels() -> None:
    """The example of the route, which is smaller than its default."""
    examples = json.loads((Path(__file__).parents[1] / "tests" / "reference_data" / "route_examples.json").read_text("utf-8"))
    dispatch_calculation("/api/v1/cooling-channels", examples["/api/v1/cooling-channels"])


CASES: dict[str, Callable[[], object]] = {
    "equilibrium of three mixtures": _equilibrium,
    "equilibrium of five storable mixtures": _storable,
    "rocket performance": _route("rocket-performance"),
    "combustion losses": _route("combustion-losses"),
    "cooling march": _route("regen-chamber"),
    "cooling march, two-dimensional wall": _route("regen-chamber", wall_model="2d"),
    "contour with marched flow": _route("nozzle-contour", throat_area_m2=0.01, area_ratio=20.0, contour="bell"),
    "chamber modes, uniform gas": _route("acoustics/chamber-modes"),
    "chamber modes, layered gas": _route("acoustics/chamber-modes", gas_profile="layered"),
    "chamber modes with absorbers": _route("acoustics/chamber-modes", gas_profile="layered", absorber_type="quarter_wave"),
    "neutral curve": _route("acoustics/neutral-curve"),
    "vaporising spray": _route("propellant-vaporization"),
    "sweep of the mixture ratio": _route("of-sweep", chamber_pressure_pa=7e6, point_count=9),
    "nozzle with finite reaction rates": lambda: kinetic_impulse(1e-6),
    "states of real fluids": _states,
    "saturation curve": _saturation,
    "blowdown of a tank": _route("transient/blowdown"),
    "entry into an atmosphere": _route("entry"),
    "limit cycle": _route("acoustics/limit-cycle"),
    "boundary layer of a nozzle": _route("nozzle-layer"),
    "cooling channels for a band of the heat flux": _channels,
    "modes of Pogo": _route("acoustics/pogo"),
}


def clear_caches() -> None:
    """Empty every cache of the package, so that a count does not depend on what ran before."""
    for name, module in list(sys.modules.items()):
        if name.startswith("rocket_propulsion"):
            for item in list(vars(module).values()):
                if callable(getattr(item, "cache_clear", None)):
                    item.cache_clear()


def count(run: Callable[[], object]) -> Counter[str]:
    """Calls of the named functions of the package during one run, by function."""
    found: Counter[Any] = Counter()

    def profile(frame: Any, event: str, _argument: Any) -> None:
        code = frame.f_code
        # Comprehensions are functions in Python 3.11 and no longer in 3.12.
        if event == "call" and code.co_name[0] != "<" and code.co_filename.startswith(PACKAGE):
            found[code] += 1

    run()  # imports and data files
    clear_caches()
    sys.setprofile(profile)
    try:
        run()
    finally:
        sys.setprofile(None)
    named: Counter[str] = Counter()
    for code, number in found.items():
        path = Path(code.co_filename).relative_to(PACKAGE).with_suffix("").as_posix()
        named[f"{path}:{code.co_qualname}"] += number
    return named


def measure(names: list[str] | None = None) -> dict[str, dict[str, Any]]:
    """Counts of all cases with the five functions that are called most."""
    answer = {}
    for name in names or list(CASES):
        found = count(CASES[name])
        answer[name] = {"calls": sum(found.values()), "most_called": dict(found.most_common(5))}
    return answer


def write() -> None:
    """Store the counts of this version."""
    text = {"schema": 1, "library": rocket_propulsion.__version__, "python": platform.python_version(),
            "cases": measure()}
    STORED.write_text(json.dumps(text, indent=1) + "\n", encoding="utf-8", newline="\n")


def compare(found: dict[str, dict[str, Any]]) -> tuple[list[str], list[str]]:
    """Cases that do more than stored, and cases that do clearly less."""
    stored = json.loads(STORED.read_text("utf-8"))["cases"]
    more, less = [], []
    for name, item in found.items():
        if name not in stored:
            more.append(f"{name}: not stored")
            continue
        change = item["calls"] / stored[name]["calls"] - 1.0
        line = f"{name}: {item['calls']} calls against {stored[name]['calls']} ({100 * change:+.1f} %)"
        if change > TOLERANCE:
            more.append(line)
        elif change < -TOLERANCE:
            less.append(line)
    more += [f"{name}: stored, but no longer a case" for name in stored if name not in CASES]
    return more, less
