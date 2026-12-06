"""DXF outline exchange and VTK field export for the square cavity benchmark."""

from __future__ import annotations

from dataclasses import dataclass
from math import isclose, isfinite, ulp
from typing import TYPE_CHECKING
from xml.etree.ElementTree import Element, SubElement, tostring

from rocket_propulsion.core.errors import InputError

if TYPE_CHECKING:
    from .cavity import CavityResult

DXF_MAX_BYTES = 65_536
_UNIT_TO_M = {1: 0.0254, 2: 0.3048, 4: 0.001, 5: 0.01, 6: 1.0}
_SQUARE_RELATIVE_TOLERANCE = 1e-8


@dataclass(frozen=True)
class CavityOutline:
    x_min_m: float = 0.0
    y_min_m: float = 0.0
    side_m: float = 1.0

    def __post_init__(self) -> None:
        for field in ("x_min_m", "y_min_m", "side_m"):
            value = getattr(self, field)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or abs(value) > 1e7
                or not isfinite(value)
            ):
                raise InputError(
                    f"{field} must be finite and within ±10 million meters.", field=field
                )
        if not 0.001 <= self.side_m <= 100.0:
            raise InputError("Cavity side must be between 0.001 and 100 meters.", field="side_m")
        if max(ulp(self.x_min_m), ulp(self.y_min_m)) > self.side_m * _SQUARE_RELATIVE_TOLERANCE:
            raise InputError(
                "CAD origin is too far from the cavity to resolve its sides.", field="dxf"
            )


def _pairs(text: str) -> list[tuple[int, str]]:
    if not isinstance(text, str) or not text.isascii() or len(text) > DXF_MAX_BYTES:
        raise InputError("DXF must be ASCII text no larger than 64 KiB.", field="dxf")
    lines = text.splitlines()
    if len(lines) % 2:
        raise InputError("DXF group code has no value.", field="dxf")
    try:
        pairs = [(int(code), value.strip()) for code, value in zip(lines[::2], lines[1::2])]
    except ValueError as error:
        raise InputError("DXF group codes must be integers.", field="dxf") from error
    return [(code, value) for code, value in pairs if code != 999]


def _sections(pairs: list[tuple[int, str]]) -> dict[str, list[tuple[int, str]]]:
    sections: dict[str, list[tuple[int, str]]] = {}
    start = 0
    while start < len(pairs):
        if start == len(pairs) - 1 and pairs[start] == (0, "EOF"):
            return sections
        if pairs[start] != (0, "SECTION") or start + 1 >= len(pairs) or pairs[start + 1][0] != 2:
            break
        name = pairs[start + 1][1]
        if name in sections:
            raise InputError(f"Duplicate DXF section {name}.", field="dxf")
        try:
            end = pairs.index((0, "ENDSEC"), start + 2)
        except ValueError as error:
            raise InputError(f"DXF section {name} is unclosed.", field="dxf") from error
        sections[name] = pairs[start + 2 : end]
        start = end + 1
    raise InputError("DXF requires complete sections and a final EOF marker.", field="dxf")


def _length_unit(header: list[tuple[int, str]]) -> float:
    positions = [i for i, pair in enumerate(header) if pair == (9, "$INSUNITS")]
    if len(positions) == 1:
        pos = positions[0]
        if pos + 1 < len(header) and header[pos + 1][0] == 70:
            try:
                return _UNIT_TO_M[int(header[pos + 1][1])]
            except (KeyError, ValueError):
                pass
    raise InputError(
        "DXF must declare inches, feet, millimeters, centimeters or meters.", field="dxf"
    )


def _vertices(entity: list[tuple[int, str]], scale: float) -> list[tuple[float, float]]:
    attributes: dict[int, str] = {}
    vertices: list[tuple[float, float]] = []
    x = None
    zero_only = {30, 38, 39, 40, 41, 42, 43, 210, 220}
    single = {67, 70, 90, 230, 410}
    try:
        for code, value in entity:
            if code in single:
                if code in attributes:
                    raise ValueError("Repeated polyline attribute.")
                attributes[code] = value
            elif code in zero_only:
                if float(value) != 0:
                    raise ValueError(
                        "DXF has elevation, thickness, width, a curved edge or an inclined plane."
                    )
            elif code == 10:
                if x is not None:
                    raise ValueError("Unpaired x coordinate.")
                x = float(value) * scale
            elif code == 20:
                y = float(value) * scale
                if x is None or not (isfinite(x) and isfinite(y)):
                    raise ValueError("Missing or non-finite vertex coordinate.")
                vertices.append((x, y))
                x = None
        if (
            x is not None
            or int(attributes.get(67, "0")) != 0
            or attributes.get(410, "Model").casefold() != "model"
            or int(attributes.get(70, "0")) not in (1, 129)
            or float(attributes.get(230, "1")) != 1.0
            or int(attributes.get(90, "0")) != 4
            or len(vertices) != 4
        ):
            raise ValueError(
                "DXF must contain one closed, flat model-space polyline with four vertices."
            )
    except ValueError as error:
        raise InputError(str(error), field="dxf") from error
    return vertices


def read_cavity_dxf(text: str) -> CavityOutline:
    """Read a single closed, axis-aligned square LWPOLYLINE in the XY plane."""
    sections = _sections(_pairs(text))
    scale = _length_unit(sections.get("HEADER", []))
    entities = sections.get("ENTITIES", [])
    if (
        not entities
        or entities[0] != (0, "LWPOLYLINE")
        or any(code == 0 for code, _ in entities[1:])
    ):
        raise InputError("DXF must contain exactly one LWPOLYLINE entity.", field="dxf")
    vertices = _vertices(entities[1:], scale)
    xs, ys = zip(*vertices)
    x_min, y_min, x_max, y_max = min(xs), min(ys), max(xs), max(ys)
    width, height = x_max - x_min, y_max - y_min
    if not isclose(width, height, rel_tol=_SQUARE_RELATIVE_TOLERANCE) or width <= 0.0:
        raise InputError("DXF outline must be square.", field="dxf")
    outline = CavityOutline(x_min, y_min, (width + height) / 2)
    tolerance = outline.side_m * _SQUARE_RELATIVE_TOLERANCE
    corner_ids: list[tuple[bool, bool]] = []
    for x, y in vertices:
        if (
            min(abs(x - x_min), abs(x - x_max)) > tolerance
            or min(abs(y - y_min), abs(y - y_max)) > tolerance
        ):
            raise InputError("DXF square must align with the drawing X and Y axes.", field="dxf")
        corner_ids.append((abs(x - x_max) <= tolerance, abs(y - y_max) <= tolerance))
    if len(set(corner_ids)) != 4 or any(
        (first[0] != second[0]) == (first[1] != second[1])
        for first, second in zip(corner_ids, corner_ids[1:] + corner_ids[:1])
    ):
        raise InputError("DXF outline must visit all four corners in perimeter order.", field="dxf")
    return outline


def cavity_dxf(outline: CavityOutline) -> str:
    """Write the cavity outline in meters as an AutoCAD R2000 ASCII DXF."""
    x, y, side = outline.x_min_m, outline.y_min_m, outline.side_m
    pairs: list[tuple[int, str | int]] = [
        (0, "SECTION"),
        (2, "HEADER"),
        (9, "$ACADVER"),
        (1, "AC1015"),
        (9, "$INSUNITS"),
        (70, 6),
        (0, "ENDSEC"),
        (0, "SECTION"),
        (2, "ENTITIES"),
        (0, "LWPOLYLINE"),
        (100, "AcDbEntity"),
        (8, "0"),
        (100, "AcDbPolyline"),
        (90, 4),
        (70, 1),
    ]
    for px, py in ((x, y), (x + side, y), (x + side, y + side), (x, y + side)):
        pairs.extend(((10, format(px, ".17g")), (20, format(py, ".17g"))))
    pairs.extend(((0, "ENDSEC"), (0, "EOF")))
    return "".join(f"{code}\n{value}\n" for code, value in pairs)


def cavity_vti(result: CavityResult, outline: CavityOutline) -> str:
    """Write a VTK ImageData XY plane with coordinates in meters and scaled fields."""
    n = result.case.nodes
    root = Element("VTKFile", type="ImageData", version="0.1", byte_order="LittleEndian")
    extent = f"0 {n - 1} 0 {n - 1} 0 0"
    step = format(outline.side_m / (n - 1), ".17g")
    image = SubElement(
        root,
        "ImageData",
        WholeExtent=extent,
        Spacing=f"{step} {step} 1",
        Origin=f"{outline.x_min_m:.17g} {outline.y_min_m:.17g} 0",
    )
    piece = SubElement(image, "Piece", Extent=extent)
    data = SubElement(piece, "PointData", Vectors="velocity_over_lid_speed")
    SubElement(
        data,
        "DataArray",
        type="Float64",
        Name="velocity_over_lid_speed",
        NumberOfComponents="3",
        format="ascii",
    ).text = " ".join(f"{u:.17g} {v:.17g} 0" for u, v in zip(result.u.flat, result.v.flat))
    for name, field in (
        ("streamfunction_over_side_lid_speed", result.streamfunction),
        ("vorticity_times_side_over_lid_speed", result.vorticity),
    ):
        SubElement(data, "DataArray", type="Float64", Name=name, format="ascii").text = " ".join(
            format(value, ".17g") for value in field.flat
        )
    SubElement(
        data, "DataArray", type="UInt8", Name="vorticity_defined", format="ascii"
    ).text = " ".join(
        "0" if i in (0, n - 1) and j in (0, n - 1) else "1" for j in range(n) for i in range(n)
    )
    return tostring(root, encoding="unicode", xml_declaration=True)
