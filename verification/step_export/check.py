"""Read the STEP files of :mod:`rocket_propulsion.geometry.step_export` with OpenCASCADE.

    PYTHONPATH=src python -m verification.step_export.check --write

It needs the package ``cadquery-ocp``, which is no dependency of this repository. ``comparison.json`` keeps what the kernel found: whether the body is
valid, how many solids and faces it has, its volume, its surface and its centre. ``tests/test_step_export.py`` compares the library with these numbers.
"""

from __future__ import annotations

import argparse
import json
import math
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from rocket_propulsion.geometry import generate_nozzle_contour
from rocket_propulsion.geometry.step_export import (
    StepSolid,
    export_nozzle_step,
    solid_of_revolution,
)

OUTPUT = Path(__file__).with_name("comparison.json")


def _nozzle(contour: str, **options: Any) -> StepSolid:
    return export_nozzle_step(generate_nozzle_contour(throat_area_m2=0.01, area_ratio=8.0, gamma=1.2, contour=contour, chamber_radius_ratio=2.0,
                                                      station_count=101), **options)


def _chamber() -> tuple[list[float], list[float]]:
    """Cylinder, cone with a corner at both ends, throat arc and cone."""
    x = [-0.30, -0.20, -0.12] + [-0.12 + 0.12 * k / 8 for k in range(1, 9)]
    r = [0.1, 0.1, 0.1] + [0.1 - 0.05 * k / 8 for k in range(1, 9)]
    for k in range(1, 13):
        angle = math.radians(15.0) * k / 12
        x.append(0.04 * math.sin(angle))
        r.append(0.05 + 0.04 * (1.0 - math.cos(angle)))
    for k in range(1, 6):
        x.append(x[22] + 0.05 * k)
        r.append(r[22] + 0.05 * k * math.tan(math.radians(15.0)))
    return x, r


#: Name and maker of every body.
CASES: dict[str, Callable[[], StepSolid]] = {
    "cylinder": lambda: solid_of_revolution([0.0, 1.0], [0.5, 0.5]),
    "narrowing cone": lambda: solid_of_revolution([0.0, 1.0], [0.5, 0.2]),
    "widening cone": lambda: solid_of_revolution([0.0, 1.0], [0.2, 0.5]),
    "tube with a wall of 10 mm": lambda: solid_of_revolution([0.0, 1.0], [0.5, 0.5], wall_thickness_m=0.01),
    "conical nozzle": lambda: _nozzle("conical"),
    "wall of the conical nozzle, 3 mm": lambda: _nozzle("conical", wall_thickness_m=0.003),
    "bell nozzle": lambda: _nozzle("preliminary"),
    "wall of the bell nozzle, 3 mm": lambda: _nozzle("preliminary", wall_thickness_m=0.003),
    "chamber with corners": lambda: solid_of_revolution(*_chamber()),
    "wall of the chamber, thicker at the throat": lambda: solid_of_revolution(
        *_chamber(), wall_thickness_m=[0.004 + 0.006 * math.exp(-(x / 0.05) ** 2) for x in _chamber()[0]]),
}


def read(text: str) -> dict[str, Any]:
    """What the kernel makes of a file."""
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.STEPControl import STEPControl_Reader
    from OCP.TopAbs import TopAbs_FACE, TopAbs_SOLID
    from OCP.TopExp import TopExp_Explorer

    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "body.step"
        path.write_text(text, "ascii")
        reader = STEPControl_Reader()
        if reader.ReadFile(str(path)) != IFSelect_RetDone:
            return {"valid": False}
        reader.TransferRoots()
    shape = reader.OneShape()

    def count(kind: Any) -> int:
        explorer, found = TopExp_Explorer(shape, kind), 0
        while explorer.More():
            found += 1
            explorer.Next()
        return found

    body, skin = GProp_GProps(), GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, body, 1e-10, False, False)
    BRepGProp.SurfaceProperties_s(shape, skin, 1e-10)
    centre = body.CentreOfMass()
    return {"valid": bool(BRepCheck_Analyzer(shape).IsValid()), "solids": count(TopAbs_SOLID), "faces": count(TopAbs_FACE),
            "volume_m3": 1e-9 * body.Mass(), "surface_m2": 1e-6 * skin.Mass(), "centre_m": [1e-3 * centre.X(), 1e-3 * centre.Y(), 1e-3 * centre.Z()]}


def main() -> None:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--write", action="store_true", help="store the result")
    arguments = parser.parse_args()
    cases = []
    for name, make in CASES.items():
        solid = make()
        found = read(solid.text)
        cases.append({"name": name, "kernel": found, "library": {"volume_m3": solid.volume_m3, "faces": solid.faces}})
        print(f"{name}: valid {found['valid']}, volume {found.get('volume_m3', 0.0) / solid.volume_m3 - 1.0:+.1e}")
    if arguments.write:
        from importlib.metadata import version

        OUTPUT.write_text(json.dumps({"kernel": f"OpenCASCADE of cadquery-ocp {version('cadquery-ocp')}", "cases": cases}, indent=1) + "\n", "utf-8")


if __name__ == "__main__":
    main()
