"""The four solvers reach their order on chosen solutions, and broken copies of them do not."""

from __future__ import annotations

import json
import sys
import unittest
from collections.abc import Iterator
from contextlib import contextmanager
from math import log2
from pathlib import Path
from types import ModuleType

import pytest

from rocket_propulsion.acoustics import gas_profile
from rocket_propulsion.core.errors import RocketPropulsionError
from rocket_propulsion.geometry import contour_flow
from rocket_propulsion.heat_transfer import channel_wall, regen_chamber
from scripts import manufactured_solutions as studies

STORED = json.loads(studies.OUTPUT.read_text("utf-8"))
#: The separate integration of the coolant pressure takes half a minute, so its result is stored.
REFERENCE = {"reference": STORED["cooling_march"]["reference_outlet_pressure_pa"]}


@contextmanager
def broken(module: ModuleType, old: str, new: str) -> Iterator[ModuleType]:
    """A copy of a module in which one line is changed."""
    source = Path(str(module.__file__)).read_text("utf-8")
    assert source.count(old) >= 1, old
    name = module.__name__ + "_broken"
    copy = ModuleType(name)
    copy.__dict__.update({"__file__": module.__file__, "__package__": module.__package__})
    sys.modules[name] = copy
    try:
        exec(compile(source.replace(old, new, 1), f"{module.__name__} with one fault", "exec"), copy.__dict__)  # noqa: S102
        yield copy
    finally:
        del sys.modules[name]


class Stored(unittest.TestCase):
    @pytest.mark.ykn_claim("rpl.acoustics_chamber_modes#planes_second_order", scope={"case": {"set": ["chosen gas profile, stored errors"]}},
                           oracle={"kind": "manufactured_solution", "revision": "trapped mode of a chosen profile"})
    @pytest.mark.ykn_claim("rpl.regen_chamber#heat_load_first_order", scope={"case": {"set": ["chosen wall flux, stored errors"]}},
                           oracle={"kind": "manufactured_solution", "revision": "chosen wall flux with an elementary integral"})
    def test_every_quantity_reaches_the_order_of_its_scheme(self) -> None:
        self.assertEqual(set(STORED), set(studies.STUDIES))
        for name, study in STORED.items():
            for quantity, found in study["quantities"].items():
                with self.subTest(study=name, quantity=quantity):
                    self.assertTrue(found["reached"])
                    self.assertGreaterEqual(found["orders"][-1], study["design_order"] - studies.MARGIN)

    @pytest.mark.ykn_claim("rpl.acoustics_chamber_modes#planes_second_order", scope={"case": {"set": ["chosen gas profile, solved again"]}},
                           oracle={"kind": "manufactured_solution", "revision": "trapped mode of a chosen profile"})
    @pytest.mark.ykn_claim("rpl.regen_chamber#heat_load_first_order", scope={"case": {"set": ["chosen wall flux, solved again"]}},
                           oracle={"kind": "manufactured_solution", "revision": "chosen wall flux with an elementary integral"})
    def test_the_stored_errors_come_from_this_code(self) -> None:
        self.assertAlmostEqual(studies._reference_pressure(25), REFERENCE["reference"], delta=250.0)
        for name, study in studies.STUDIES.items():
            options = REFERENCE if name == "cooling_march" else {}
            for level in (0, 1):
                errors = study.errors(study.grids[level], **options)  # type: ignore[call-arg]
                for quantity, error in errors.items():
                    with self.subTest(study=name, quantity=quantity, grid=study.grids[level]):
                        stored = STORED[name]["quantities"][quantity]["errors"][level]
                        self.assertAlmostEqual(error / stored, 1.0, delta=0.006)


class Faults(unittest.TestCase):
    """One changed line of the real source each. The order must fall by more than the margin."""

    def order(self, name: str, errors) -> float:
        """Lowest order of the study between its middle grids; 0 for a solver that breaks down."""
        try:
            coarse, fine = (errors(grid) for grid in studies.STUDIES[name].grids[1:3])
        except RocketPropulsionError:
            return 0.0
        return min(log2(coarse[quantity] / fine[quantity]) for quantity in coarse)

    def check(self, name: str, module: ModuleType, faults: tuple[tuple[str, str], ...], **options) -> None:
        study = studies.STUDIES[name]
        for old, new in faults:
            with self.subTest(fault=new), broken(module, old, new) as copy:
                self.assertLess(self.order(name, lambda grid, copy=copy: study.errors(grid, copy, **options)),
                                study.design_order - 2.0 * studies.MARGIN)

    def test_contour_flow(self) -> None:
        self.check("contour_flow", contour_flow, (
            ("change_r[k] = flux_r - next_r + pressures[k] * width", "change_r[k] = flux_r - next_r"),
            ("normal = v - shift * u", "normal = v"),
            ("halves[k] = 0.5 * (previous if", "halves[k] = 0.0 * (previous if"),
            ("[value + 0.5 * step * (one + two)", "[value + step * one")))

    def test_wall_section(self) -> None:
        self.check("wall_section", channel_wall, (
            # Radiation put into the first cell instead of its surface.
            ("rhs[cell] += sizes[face] * hot_drive", "rhs[cell] += sizes[face] * t_aw + (q_rad + q_imposed) * dy[pattern.kinds[face][1]]"),
            ("dy[int(name[3])] / (0.5 * dz[one] / conductivity[one] + 0.5 * dz[two] / conductivity[two])",
             "dy[int(name[3])] * conductivity[one] / (0.5 * (dz[one] + dz[two]))"),
            ("conductivity[one] * dz[one] / (0.5 * (dy[int(two > 0)] + dy[int(two > 1)]))", "conductivity[one] * dz[one] / dy[int(two > 0)]"),
            ("dz[1] / (0.5 * dy[1] / k + 1.0 / h_cool)", "dz[1] * h_cool")))

    def test_cooling_march(self) -> None:
        self.check("cooling_march", regen_chamber, (
            ("return sqrt((there.x_m - here.x_m) ** 2 + (there.radius_m - here.radius_m) ** 2)",
             "return abs(there.x_m - here.x_m)"),
            ("return bulk.pressure - viscous - momentum", "return bulk.pressure - viscous"),
            ("* mean_velocity**2 / 2.0)", "* mean_velocity**2)")), **REFERENCE)

    def test_layered_chamber(self) -> None:
        self.check("layered_chamber", gas_profile, (
            ("states = [*(state(burned) for burned in edges[:-1])", "states = [*(state(burned) for burned in centres)"),
            ("GasLayer(a / density, b / speed, u)", "GasLayer(a / density, 1.0, u)")))


if __name__ == "__main__":
    unittest.main()
