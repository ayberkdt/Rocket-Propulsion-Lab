"""CAD outline, mesh and field exchange for the square cavity benchmark."""

from __future__ import annotations

from base64 import b64encode
from dataclasses import dataclass
from datetime import UTC, datetime
from io import StringIO
from itertools import pairwise
from math import atan2, cos, degrees, dist, fsum, hypot, isclose, isfinite, radians, sin, ulp
from struct import pack
from typing import TYPE_CHECKING, Literal
from xml.etree.ElementTree import Element, SubElement, tostring
from zlib import compress

from rocket_propulsion.core.errors import InputError

if TYPE_CHECKING:
    import numpy as np
    from numpy.typing import NDArray

    from .cavity import CavityResult
    from .cavity_grid_study import (
        CavityGridStudy,
        CavityPressureExtrapolation,
        CavityVelocityExtrapolation,
    )
    from .cavity_pressure import CavityPressure
    from .cavity_vortices import CavityVortex

DXF_MAX_BYTES = 65_536
_DXF_UNITS = {
    1: ("in", 0.0254),
    2: ("ft", 0.3048),
    4: ("mm", 0.001),
    5: ("cm", 0.01),
    6: ("m", 1.0),
}
_UNIT_TO_M = dict(_DXF_UNITS.values())
_SIDE_RANGE_M = (0.001, 100.0)
_SQUARE_RELATIVE_TOLERANCE = 1e-8
_ANGLE_TOLERANCE_DEG = degrees(_SQUARE_RELATIVE_TOLERANCE)
_BOUNDARY_NAMES = ("bottom", "right", "moving_lid", "left")
_Point = tuple[float, float]
_OutlineFormat = Literal["dxf", "step"]


@dataclass(frozen=True)
class CavityOutline:
    """A square's drawing bounds, side and canonical counterclockwise angle."""

    x_min_m: float = 0.0
    y_min_m: float = 0.0
    side_m: float = 1.0
    rotation_deg: float = 0.0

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
        if not _SIDE_RANGE_M[0] <= self.side_m <= _SIDE_RANGE_M[1]:
            raise InputError("Cavity side must be between 0.001 and 100 meters.", field="side_m")
        angle = self.rotation_deg
        if isinstance(angle, bool) or not isinstance(angle, (int, float)) or not -45 <= angle < 45:
            raise InputError("Rotation must be in [-45, 45) degrees.", field="rotation_deg")
        if max(ulp(value) for point in self.corners_m for value in point) > (
            self.side_m * _SQUARE_RELATIVE_TOLERANCE
        ):
            raise InputError(
                "CAD origin is too far from the cavity to resolve its sides.", field="dxf"
            )

    @property
    def direction_xy(self) -> tuple[float, float]:
        angle = radians(self.rotation_deg)
        return cos(angle), sin(angle)

    @property
    def grid_origin_m(self) -> tuple[float, float]:
        _, sine = self.direction_xy
        shift = sine * self.side_m
        return self.x_min_m + max(0.0, shift), self.y_min_m + max(0.0, -shift)

    @property
    def corners_m(self) -> tuple[tuple[float, float], ...]:
        x, y = self.grid_origin_m
        cosine, sine = self.direction_xy
        dx, dy = self.side_m * cosine, self.side_m * sine
        return ((x, y), (x + dx, y + dy), (x + dx - dy, y + dy + dx), (x - dy, y + dx))

    @property
    def moving_lid_m(self) -> tuple[_Point, _Point]:
        corners = self.corners_m
        return corners[3], corners[2]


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


def _length_unit(header: list[tuple[int, str]], units: str | None) -> float:
    if units is not None and (not isinstance(units, str) or units not in _UNIT_TO_M):
        raise InputError("Choose DXF units in, ft, mm, cm or m.", field="dxf_units")
    positions = [i for i, pair in enumerate(header) if pair == (9, "$INSUNITS")]
    code = 0
    if positions:
        next_index = positions[0] + 1
        if len(positions) != 1 or next_index == len(header) or header[next_index][0] != 70:
            raise InputError("DXF has a malformed or repeated $INSUNITS declaration.", field="dxf")
        try:
            code = int(header[next_index][1])
        except ValueError as error:
            raise InputError("DXF $INSUNITS must be an integer.", field="dxf") from error
    if code == 0:
        if units is None:
            raise InputError(
                "The DXF has no drawing units. Choose units for the drawing.", field="dxf_units"
            )
        return _UNIT_TO_M[units]
    if code not in _DXF_UNITS:
        raise InputError(
            "DXF units must be inches, feet, millimeters, centimeters or meters.", field="dxf"
        )
    name, scale = _DXF_UNITS[code]
    if units is not None and units != name:
        raise InputError(
            f"Selected units {units} conflict with the DXF declaration of {name}.",
            field="dxf_units",
        )
    return scale


def _model_space(attributes: dict[int, str]) -> bool:
    return int(attributes.get(67, "0")) == 0 and attributes.get(410, "Model").casefold() == "model"


def _model_space_xy(attributes: dict[int, str]) -> bool:
    return _model_space(attributes) and float(attributes.get(230, "1")) == 1.0


def _single_attributes(
    entity: list[tuple[int, str]], meaningful: set[int], name: str
) -> dict[int, str]:
    fields: dict[int, str] = {}
    for code, value in entity:
        if code in meaningful:
            if code in fields:
                raise ValueError(f"Repeated {name} attribute.")
            fields[code] = value
    return fields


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
            or not _model_space_xy(attributes)
            or int(attributes.get(70, "0")) not in (1, 129)
            or int(attributes.get(90, "0")) != 4
            or len(vertices) != 4
        ):
            raise ValueError(
                "DXF must contain one closed, flat model-space polyline with four vertices."
            )
    except ValueError as error:
        raise InputError(str(error), field="dxf") from error
    return vertices


def _line_endpoints(entity: list[tuple[int, str]], scale: float) -> tuple[_Point, _Point]:
    zero_only = {30, 31, 39, 210, 220}
    meaningful = zero_only | {10, 11, 20, 21, 67, 230, 410}
    try:
        fields = _single_attributes(entity, meaningful, "LINE")
        if not _model_space_xy(fields) or any(
            float(fields.get(code, "0")) != 0 for code in zero_only
        ):
            raise ValueError("DXF LINE entities must be flat in model-space XY.")
        start = (float(fields[10]) * scale, float(fields[20]) * scale)
        end = (float(fields[11]) * scale, float(fields[21]) * scale)
        if not all(isfinite(value) for value in (*start, *end)):
            raise ValueError("DXF LINE endpoint coordinates must be finite.")
    except KeyError as error:
        raise InputError("DXF LINE endpoints require x and y coordinates.", field="dxf") from error
    except ValueError as error:
        raise InputError(str(error), field="dxf") from error
    return start, end


def _line_perimeter(
    entities: list[tuple[int, str]], starts: list[int], scale: float
) -> list[_Point]:
    segments = [
        _line_endpoints(entities[start + 1 : end], scale)
        for start, end in zip(starts, starts[1:] + [len(entities)])
    ]
    return _perimeter_vertices(segments, "dxf")


def _perimeter_vertices(
    segments: list[tuple[_Point, _Point]], field: _OutlineFormat
) -> list[_Point]:
    label = "DXF LINE entities" if field == "dxf" else "STEP edges"
    endpoints = "DXF LINE endpoints" if field == "dxf" else "STEP edge endpoints"
    lengths = [dist(start, end) for start, end in segments]
    if min(lengths) <= 0 or not all(isfinite(length) for length in lengths):
        raise InputError(f"{label} must have positive, finite lengths.", field=field)
    tolerance = min(max(lengths), _SIDE_RANGE_M[1]) * _SQUARE_RELATIVE_TOLERANCE

    # CAD may list the edges in arbitrary order and direction.
    first, end = segments.pop(0)
    vertices = [first]
    while segments:
        vertices.append(end)
        matches = [
            (index, following)
            for index, (start, finish) in enumerate(segments)
            for endpoint, following in ((start, finish), (finish, start))
            if dist(end, endpoint) <= tolerance
        ]
        if len(matches) != 1:
            raise InputError(f"{endpoints} must join into one closed perimeter.", field=field)
        index, end = matches[0]
        segments.pop(index)
    if dist(end, first) > tolerance:
        raise InputError(f"{endpoints} must join into one closed perimeter.", field=field)
    return vertices


def _legacy_polyline(
    entities: list[tuple[int, str]], starts: list[int], scale: float
) -> list[_Point]:
    normal_fields = {67, 230, 410}
    zero_geometry = {30, 38, 39, 40, 41, 42, 43, 50, 71, 72, 73, 74, 210, 220}
    header_zero = zero_geometry | {10, 20, 75}
    vertices = []
    try:
        header = _single_attributes(
            entities[1 : starts[1]], header_zero | normal_fields | {70}, "POLYLINE"
        )
        if (
            not _model_space_xy(header)
            or int(header.get(70, "0")) not in (1, 129)
            or any(float(header.get(code, "0")) != 0 for code in header_zero)
        ):
            raise ValueError("DXF POLYLINE must be closed, straight and flat in model-space XY.")
        for start, end in pairwise(starts[1:]):
            vertex = _single_attributes(
                entities[start + 1 : end], zero_geometry | normal_fields | {10, 20, 70}, "VERTEX"
            )
            if (
                not _model_space_xy(vertex)
                or int(vertex.get(70, "0")) != 0
                or any(float(vertex.get(code, "0")) != 0 for code in zero_geometry)
            ):
                raise ValueError("DXF VERTEX must be a flat, straight polyline vertex.")
            x, y = float(vertex[10]) * scale, float(vertex[20]) * scale
            if not (isfinite(x) and isfinite(y)):
                raise ValueError("DXF VERTEX coordinates must be finite.")
            vertices.append((x, y))
        terminator = _single_attributes(entities[starts[-1] + 1 :], normal_fields, "SEQEND")
        if not _model_space_xy(terminator):
            raise ValueError("DXF SEQEND must belong to the model-space polyline.")
    except KeyError as error:
        raise InputError("DXF VERTEX requires x and y coordinates.", field="dxf") from error
    except ValueError as error:
        raise InputError(str(error), field="dxf") from error
    return vertices


def _layer_entities(
    entities: list[tuple[int, str]], starts: list[int], layer: str
) -> list[tuple[int, str]]:
    boundaries = [*starts, len(entities)]
    selected = []
    key = layer.casefold()
    sequence_child = {"POLYLINE": "VERTEX", "INSERT": "ATTRIB"}
    index = 0
    while index < len(starts):
        start = starts[index]
        name = entities[start][1]
        following = index + 1
        child = sequence_child.get(name)
        if child is not None:
            # Vertices and attributes stay with their owning entity.
            while following < len(starts) and entities[starts[following]][1] == child:
                following += 1
            if following < len(starts) and entities[starts[following]][1] == "SEQEND":
                following += 1
        try:
            fields = _single_attributes(
                entities[start + 1 : boundaries[index + 1]], {8, 67, 410}, name
            )
            if fields.get(8, "0").casefold() == key and _model_space(fields):
                selected.extend(entities[start : boundaries[following]])
        except ValueError as error:
            raise InputError(str(error), field="dxf") from error
        index = following
    if not selected:
        raise InputError(
            f"No model-space entities found on DXF layer {layer!r}.", field="dxf_layer"
        )
    return selected


def read_cavity_dxf(
    text: str, *, units: str | None = None, layer: str | None = None
) -> CavityOutline:
    """Read a square outline from a DXF, optionally selecting one model-space layer."""
    if layer is not None and (not isinstance(layer, str) or not layer.strip()):
        raise InputError("Choose a non-empty DXF layer name.", field="dxf_layer")
    sections = _sections(_pairs(text))
    scale = _length_unit(sections.get("HEADER", []), units)
    entities = sections.get("ENTITIES", [])
    starts = [index for index, (code, _) in enumerate(entities) if code == 0]
    if not starts or starts[0] != 0:
        raise InputError("DXF requires a square outline in its ENTITIES section.", field="dxf")
    if layer is not None:
        entities = _layer_entities(entities, starts, layer.strip())
        starts = [index for index, (code, _) in enumerate(entities) if code == 0]
    names = [entities[index][1] for index in starts]
    if names == ["LWPOLYLINE"]:
        vertices = _vertices(entities[1:], scale)
    elif names == ["POLYLINE", "VERTEX", "VERTEX", "VERTEX", "VERTEX", "SEQEND"]:
        vertices = _legacy_polyline(entities, starts, scale)
    elif names == ["LINE"] * 4:
        vertices = _line_perimeter(entities, starts, scale)
    else:
        raise InputError(
            "DXF must contain one square LWPOLYLINE, POLYLINE or set of four LINE entities.",
            field="dxf",
        )
    return _square_outline(vertices, "dxf")


def _square_outline(vertices: list[_Point], field: _OutlineFormat) -> CavityOutline:
    label = field.upper()
    edges = [
        (x1 - x0, y1 - y0) for (x0, y0), (x1, y1) in zip(vertices, vertices[1:] + vertices[:1])
    ]
    lengths = [hypot(dx, dy) for dx, dy in edges]
    side = fsum(length / 4 for length in lengths)
    if (
        not isfinite(side)
        or side <= 0.0
        or any(not isclose(length, side, rel_tol=_SQUARE_RELATIVE_TOLERANCE) for length in lengths)
    ):
        raise InputError(
            f"{label} requires four equal square sides in the supported size range.", field=field
        )
    rounded_side = min(max(side, _SIDE_RANGE_M[0]), _SIDE_RANGE_M[1])
    if abs(rounded_side - side) > 2 * max(ulp(value) for point in vertices for value in point):
        raise InputError(f"{label} square side must be between 0.001 and 100 meters.", field=field)
    turns = set()
    for (ax, ay), (bx, by) in zip(edges, edges[1:] + edges[:1]):
        ax, ay, bx, by = ax / side, ay / side, bx / side, by / side
        if abs(ax * bx + ay * by) > _SQUARE_RELATIVE_TOLERANCE:
            raise InputError(f"{label} outline must have four right angles.", field=field)
        turns.add(ax * by > ay * bx)
    if len(turns) != 1:
        raise InputError(
            f"{label} outline must visit all four corners in perimeter order.", field=field
        )

    # A square is invariant under quarter turns. Quadrupling the edge angles
    # before averaging makes the frame independent of start vertex and winding.
    angles = [4 * atan2(dy, dx) for dx, dy in edges]
    rotation = degrees(atan2(fsum(sin(a) for a in angles), fsum(cos(a) for a in angles))) / 4
    if abs(abs(rotation) - 45) <= _ANGLE_TOLERANCE_DEG:
        rotation = -45.0
    elif abs(rotation) <= _ANGLE_TOLERANCE_DEG:
        rotation = 0.0
    xs, ys = zip(*vertices)
    outline = CavityOutline(min(xs), min(ys), rounded_side, rotation)
    corners = outline.corners_m
    tolerance = 3 * side * _SQUARE_RELATIVE_TOLERANCE
    if any(min(hypot(x - cx, y - cy) for cx, cy in corners) > tolerance for x, y in vertices):
        raise InputError(f"{label} vertices do not resolve to a single square.", field=field)
    return outline


def cavity_dxf(outline: CavityOutline) -> str:
    """Write the cavity outline in meters as an AutoCAD R2000 ASCII DXF."""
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
    for px, py in outline.corners_m:
        pairs.extend(((10, format(px, ".17g")), (20, format(py, ".17g"))))
    pairs.extend(((0, "ENDSEC"), (0, "EOF")))
    return "".join(f"{code}\n{value}\n" for code, value in pairs)


def cavity_step(outline: CavityOutline, *, surface: bool = False) -> str:
    """Write an AP214 wireframe or planar face in drawing coordinates (millimeters)."""
    records: list[str] = []

    def record(entity: str) -> str:
        reference = f"#{len(records) + 1}"
        records.append(f"{reference}={entity};")
        return reference

    points = tuple((x * 1000, y * 1000) for x, y in outline.corners_m)
    coordinates = [record(f"CARTESIAN_POINT('',({x:.16E},{y:.16E},0.))") for x, y in points]
    vertices = [record(f"VERTEX_POINT('',{point})") for point in coordinates]
    edges = []
    for start, end in ((0, 1), (1, 2), (2, 3), (3, 0)):
        x, y = points[start]
        next_x, next_y = points[end]
        dx, dy = next_x - x, next_y - y
        length = hypot(dx, dy)
        direction = record(f"DIRECTION('',({dx / length:.16E},{dy / length:.16E},0.))")
        vector = record(f"VECTOR('',{direction},1.)")
        line = record(f"LINE('',{coordinates[start]},{vector})")
        edges.append(record(f"EDGE_CURVE('',{vertices[start]},{vertices[end]},{line},.T.)"))
    origin = record("CARTESIAN_POINT('',(0.,0.,0.))")
    z_axis = record("DIRECTION('',(0.,0.,1.))")
    x_axis = record("DIRECTION('',(1.,0.,0.))")
    placement = record(f"AXIS2_PLACEMENT_3D('',{origin},{z_axis},{x_axis})")

    if surface:
        oriented = [record(f"ORIENTED_EDGE('',*,*,{edge},.T.)") for edge in edges]
        loop = record(f"EDGE_LOOP('',({','.join(oriented)}))")
        boundary = record(f"FACE_OUTER_BOUND('',{loop},.T.)")
        plane = record(f"PLANE('',{placement})")
        face = record(f"ADVANCED_FACE('',({boundary}),{plane},.T.)")
        shell = record(f"OPEN_SHELL('',({face}))")
        model = record(f"SHELL_BASED_SURFACE_MODEL('',({shell}))")
        representation_type = "MANIFOLD_SURFACE_SHAPE_REPRESENTATION"
        label, filename = "surface", "square-cavity-surface.step"
    else:
        connected_edges = record(f"CONNECTED_EDGE_SET('',({','.join(edges)}))")
        model = record(f"EDGE_BASED_WIREFRAME_MODEL('',({connected_edges}))")
        representation_type = "EDGE_BASED_WIREFRAME_SHAPE_REPRESENTATION"
        label, filename = "outline", "square-cavity.step"

    millimeter = record("(LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.))")
    radian = record("(NAMED_UNIT(*) PLANE_ANGLE_UNIT() SI_UNIT($,.RADIAN.))")
    steradian = record("(NAMED_UNIT(*) SI_UNIT($,.STERADIAN.) SOLID_ANGLE_UNIT())")
    accuracy = record(
        f"UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-07),{millimeter},"
        "'distance_accuracy_value','')"
    )
    context = record(
        "(GEOMETRIC_REPRESENTATION_CONTEXT(3) "
        f"GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT(({accuracy})) "
        f"GLOBAL_UNIT_ASSIGNED_CONTEXT(({millimeter},{radian},{steradian})) "
        "REPRESENTATION_CONTEXT('',''))"
    )
    representation = record(f"{representation_type}('',({placement},{model}),{context})")

    application = record(
        "APPLICATION_CONTEXT('core data for automotive mechanical design processes')"
    )
    record(
        f"APPLICATION_PROTOCOL_DEFINITION('international standard','automotive_design',2000,{application})"
    )
    product_context = record(f"PRODUCT_CONTEXT('',{application},'mechanical')")
    product = record(f"PRODUCT('square-cavity','Square cavity','',({product_context}))")
    formation = record(f"PRODUCT_DEFINITION_FORMATION('','',{product})")
    definition_context = record(
        f"PRODUCT_DEFINITION_CONTEXT('part definition',{application},'design')"
    )
    definition = record(f"PRODUCT_DEFINITION('design','',{formation},{definition_context})")
    shape = record(f"PRODUCT_DEFINITION_SHAPE('','',{definition})")
    record(f"SHAPE_DEFINITION_REPRESENTATION({shape},{representation})")
    record(f"PRODUCT_RELATED_PRODUCT_CATEGORY('part',$,({product}))")

    timestamp = datetime.now(UTC).isoformat(timespec="seconds")
    return "\n".join(
        (
            "ISO-10303-21;",
            "HEADER;",
            f"FILE_DESCRIPTION(('Square cavity {label}'),'2;1');",
            f"FILE_NAME('{filename}','{timestamp}',(''),(''),'','Rocket Propulsion Lab','');",
            "FILE_SCHEMA(('AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }'));",
            "ENDSEC;",
            "DATA;",
            *records,
            "ENDSEC;",
            "END-ISO-10303-21;",
            "",
        )
    )


def _vtk_zlib(raw: bytes) -> str:
    block_size = 32_768
    blocks = [
        compress(raw[start : start + block_size], level=1)
        for start in range(0, len(raw), block_size)
    ]
    words = (len(blocks), block_size, len(raw) % block_size, *(len(block) for block in blocks))
    header = pack(f"<{len(words)}I", *words)
    # VTK encodes the compression header and the concatenated blocks separately.
    return (b64encode(header) + b64encode(b"".join(blocks))).decode("ascii")


def cavity_vti(
    result: CavityResult,
    outline: CavityOutline,
    *,
    compressed: bool = False,
    pressure: CavityPressure | None = None,
) -> str:
    """Write VTK ImageData in meters with optional inline zlib compression."""
    return _cavity_vtk(
        result, outline, compressed=compressed, pressure=pressure, explicit_points=False
    )


def cavity_vts(
    result: CavityResult,
    outline: CavityOutline,
    *,
    compressed: bool = False,
    pressure: CavityPressure | None = None,
) -> str:
    """Write VTK StructuredGrid with explicit drawing coordinates in meters."""
    return _cavity_vtk(
        result, outline, compressed=compressed, pressure=pressure, explicit_points=True
    )


def cavity_extrapolated_pressure_vts(
    study: CavityGridStudy, outline: CavityOutline, *, reynolds: float, compressed: bool = False
) -> str:
    """Write the center-zero Richardson pressure at common interior nodes in drawing axes."""
    import numpy as np

    estimate = study.pressure_extrapolation
    if estimate is None:
        raise InputError("An extrapolated VTS requires a pressure-enabled grid study.")
    labels = {
        "pressure_recovery": "richardson_extrapolation",
        "relative_pressure_reference": estimate.reference,
    }
    diagnostics = {
        "source_coarse_nodes": estimate.coarse_nodes,
        "source_coarse_vorticity_residual_inf": study.levels[0].vorticity_residual_inf,
        "correction_order": estimate.correction_order,
    }
    additional = estimate.additional_level
    if additional is not None and estimate.higher_correction_order is not None:
        labels["pressure_interior_quadrature"] = "quintic"
        labels["pressure_normal_quadrature"] = (
            "quintic" if study.wall_closure == "jensen" else "trapezoid"
        )
        diagnostics.update(
            source_coarsest_nodes=additional.nodes,
            source_coarsest_vorticity_residual_inf=additional.vorticity_residual_inf,
            higher_correction_order=estimate.higher_correction_order,
        )
    if estimate.tangential_correction_orders is not None:
        labels["pressure_tangential_quadrature"] = "septic"
        labels["pressure_interior_reconciliation"] = "constrained_edge_least_squares"
        first_order, second_order = estimate.tangential_correction_orders
        diagnostics.update(
            tangential_correction_order=first_order,
            tangential_higher_correction_order=second_order,
        )
    last = estimate.medium_nodes - 2
    root, piece = _extrapolated_vts_piece(
        study,
        estimate,
        outline,
        extent=f"1 {last} 1 {last} 0 0",
        reynolds=reynolds,
        labels=labels,
        scalar_diagnostics=diagnostics,
        compressed=compressed,
    )
    field_name = "extrapolated_relative_pressure_over_density_lid_speed_squared"
    data = SubElement(piece, "PointData", Scalars=field_name)
    _vtk_data_array(
        data, np.asarray(estimate.interior, dtype="<f8"), name=field_name, compressed=compressed
    )
    step = outline.side_m / (estimate.medium_nodes - 1)
    coordinate = np.arange(1, last + 1, dtype=np.float64) * step
    _vtk_structured_points(piece, outline, coordinate, compressed=compressed)
    return tostring(root, encoding="unicode", xml_declaration=True)


def cavity_extrapolated_velocity_vts(
    study: CavityGridStudy, outline: CavityOutline, *, reynolds: float, compressed: bool = False
) -> str:
    """Write the projected Richardson velocity at shared nodes in drawing axes."""
    import numpy as np

    estimate = study.velocity_extrapolation
    if estimate is None:
        raise InputError("An extrapolated velocity VTS requires a grid study.")
    last = estimate.medium_nodes - 1
    root, piece = _extrapolated_vts_piece(
        study,
        estimate,
        outline,
        extent=f"0 {last} 0 {last} 0 0",
        reynolds=reynolds,
        labels={
            "velocity_recovery": "richardson_extrapolation",
            "velocity_projection": "centered_divergence",
        },
        scalar_diagnostics={
            "interior_divergence_inf": estimate.interior_divergence_inf,
            "unprojected_interior_divergence_inf": estimate.unprojected_interior_divergence_inf,
        },
        compressed=compressed,
    )
    field_name = "extrapolated_velocity_over_lid_speed"
    data = SubElement(piece, "PointData", Vectors=field_name)
    velocity = _drawing_velocity(outline, np.asarray(estimate.u), np.asarray(estimate.v))
    _vtk_data_array(data, velocity, name=field_name, components=3, compressed=compressed)
    coordinate = np.arange(last + 1, dtype=np.float64) * (outline.side_m / last)
    _vtk_structured_points(piece, outline, coordinate, compressed=compressed)
    return tostring(root, encoding="unicode", xml_declaration=True)


def _extrapolated_vts_piece(
    study: CavityGridStudy,
    estimate: CavityPressureExtrapolation | CavityVelocityExtrapolation,
    outline: CavityOutline,
    *,
    extent: str,
    reynolds: float,
    labels: dict[str, str],
    compressed: bool,
    scalar_diagnostics: dict[str, float] | None = None,
) -> tuple[Element, Element]:
    root = Element("VTKFile", type="StructuredGrid", version="0.1", byte_order="LittleEndian")
    if compressed:
        root.set("header_type", "UInt32")
        root.set("compressor", "vtkZLibDataCompressor")
    grid = SubElement(root, "StructuredGrid", WholeExtent=extent)
    metadata = SubElement(grid, "FieldData")
    medium, fine = study.levels[-2:]
    _write_vtk_metadata(
        metadata,
        {
            "coordinate_units": "m",
            "solver_method": "steady-newton",
            "wall_closure": study.wall_closure,
            **labels,
        },
        {
            "reynolds": reynolds,
            "side_m": outline.side_m,
            "drawing_rotation_deg": outline.rotation_deg,
            "source_medium_nodes": estimate.medium_nodes,
            "source_fine_nodes": estimate.fine_nodes,
            "assumed_order": estimate.assumed_order,
            "source_medium_vorticity_residual_inf": medium.vorticity_residual_inf,
            "source_fine_vorticity_residual_inf": fine.vorticity_residual_inf,
            **(scalar_diagnostics or {}),
        },
        outline,
        integer_scalars=(
            "source_coarsest_nodes",
            "source_coarse_nodes",
            "source_medium_nodes",
            "source_fine_nodes",
            "assumed_order",
            "correction_order",
            "higher_correction_order",
            "tangential_correction_order",
            "tangential_higher_correction_order",
        ),
    )
    return root, SubElement(grid, "Piece", Extent=extent)


def cavity_vtp(
    result: CavityResult, outline: CavityOutline, vortices: dict[str, CavityVortex | None]
) -> str:
    """Write the resolved vortex centers as vertices in drawing coordinates in meters."""
    import numpy as np

    centers = [
        (number, name, vortex)
        for number, name in enumerate(("primary", "lower_left", "lower_right"), start=1)
        if (vortex := vortices[name]) is not None
    ]
    count = len(centers)
    root = Element("VTKFile", type="PolyData", version="0.1", byte_order="LittleEndian")
    grid = SubElement(root, "PolyData")
    metadata = _vtk_field_data(grid, result, outline, pressure=None)
    piece = SubElement(
        grid,
        "Piece",
        NumberOfPoints=str(count),
        NumberOfVerts=str(count),
        NumberOfLines="0",
        NumberOfStrips="0",
        NumberOfPolys="0",
    )
    data = SubElement(piece, "PointData", Scalars="vortex_id")
    position = np.asarray([vortex.position_over_side for _, _, vortex in centers], dtype="<f8")
    position = position.reshape(count, 2)
    strength = np.asarray([vortex.streamfunction_over_side_lid_speed for _, _, vortex in centers])
    identifiers = np.asarray([number for number, _, _ in centers], dtype=np.uint8)
    quadratic = np.asarray(
        [vortex.location_method == "quadratic" for _, _, vortex in centers], dtype=np.uint8
    )
    _vtk_data_array(data, identifiers, name="vortex_id", vtk_type="UInt8", compressed=False)
    _vtk_string_array(data, "vortex_name", [name for _, name, _ in centers])
    _vtk_data_array(data, quadratic, name="quadratic_fit", vtk_type="UInt8", compressed=False)
    _vtk_data_array(data, position, name="local_position_over_side", components=2, compressed=False)
    _vtk_data_array(data, strength, name="streamfunction_over_side_lid_speed", compressed=False)
    comparisons = [vortex.comparison for _, _, vortex in centers if vortex.comparison is not None]
    if comparisons and len(comparisons) == count:
        _vtk_string_array(metadata, "spectral_reference_doi", [comparisons[0].source_doi])
        table = np.asarray([item.source_table for item in comparisons], dtype=np.uint8)
        error = np.asarray([item.position_error_over_side for item in comparisons])
        _vtk_data_array(
            data, table, name="spectral_reference_table", vtk_type="UInt8", compressed=False
        )
        _vtk_data_array(data, error, name="spectral_position_error_over_side", compressed=False)

    x, y = outline.grid_origin_m
    cosine, sine = outline.direction_xy
    local_x, local_y = (position * outline.side_m).T
    points = np.zeros((count, 3), dtype="<f8")
    points[:, 0] = x + (cosine * local_x - sine * local_y)
    points[:, 1] = y + (sine * local_x + cosine * local_y)
    _vtk_data_array(SubElement(piece, "Points"), points, components=3, compressed=False)
    verts = SubElement(piece, "Verts")
    for name, indices in (("connectivity", range(count)), ("offsets", range(1, count + 1))):
        array = SubElement(verts, "DataArray", type="Int32", Name=name, format="ascii")
        array.text = " ".join(str(index) for index in indices)
    return tostring(root, encoding="unicode", xml_declaration=True)


def _boundary_field_ids(nodes: int) -> NDArray[np.int32]:
    import numpy as np

    spans = nodes - 1
    along = np.arange(spans, dtype=np.int32)
    # Counterclockwise, with each wall owning its starting corner.
    return np.stack(
        (along, along * nodes + spans, nodes * nodes - 1 - along, (spans - along) * nodes)
    )


def cavity_boundary_vtp(
    result: CavityResult, outline: CavityOutline, *, compressed: bool = False
) -> str:
    """Write one line per boundary grid interval, with the prescribed wall velocity."""
    import numpy as np

    n = result.case.nodes
    spans = n - 1
    field_ids = _boundary_field_ids(n).ravel()
    count = len(field_ids)
    point_ids = np.arange(count, dtype=np.int32)
    connectivity = np.column_stack((point_ids, np.roll(point_ids, -1)))
    offsets = 2 * (point_ids + 1)
    row, column = np.divmod(field_ids, n)
    step = outline.side_m / spans
    points = _drawing_points(outline, column * step, row * step)

    names = list(_BOUNDARY_NAMES)
    boundary_ids = np.repeat(np.arange(1, len(names) + 1, dtype=np.uint8), spans)
    velocity = np.zeros((count, 3), dtype=np.float64)
    velocity[boundary_ids == 3, :2] = outline.direction_xy

    root = Element("VTKFile", type="PolyData", version="0.1", byte_order="LittleEndian")
    if compressed:
        root.set("header_type", "UInt32")
        root.set("compressor", "vtkZLibDataCompressor")
    grid = SubElement(root, "PolyData")
    metadata = _vtk_field_data(grid, result, outline, pressure=None)
    _vtk_string_array(metadata, "boundary_name_by_id", names)
    piece = SubElement(
        grid,
        "Piece",
        NumberOfPoints=str(count),
        NumberOfVerts="0",
        NumberOfLines=str(count),
        NumberOfStrips="0",
        NumberOfPolys="0",
    )
    point_data = SubElement(piece, "PointData")
    _vtk_data_array(
        point_data, field_ids, name="field_point_id", vtk_type="Int32", compressed=compressed
    )
    cell_data = SubElement(
        piece, "CellData", Scalars="boundary_id", Vectors="wall_velocity_over_lid_speed"
    )
    _vtk_data_array(
        cell_data, boundary_ids, name="boundary_id", vtk_type="UInt8", compressed=compressed
    )
    _vtk_data_array(
        cell_data,
        velocity,
        name="wall_velocity_over_lid_speed",
        components=3,
        compressed=compressed,
    )
    _vtk_data_array(SubElement(piece, "Points"), points, components=3, compressed=compressed)
    lines = SubElement(piece, "Lines")
    for name, values in (("connectivity", connectivity), ("offsets", offsets)):
        _vtk_data_array(lines, values, name=name, vtk_type="Int32", compressed=compressed)
    return tostring(root, encoding="unicode", xml_declaration=True)


def _write_msh_entities(stream: StringIO, corner_points: NDArray[np.float64]) -> None:
    import numpy as np

    stream.write("$PhysicalNames\n5\n")
    stream.writelines(f'1 {tag} "{name}"\n' for tag, name in enumerate(_BOUNDARY_NAMES, start=1))
    stream.write('2 5 "cavity"\n$EndPhysicalNames\n')
    stream.write("$Entities\n4 4 1 0\n")
    stream.writelines(
        f"{tag} {x:.17g} {y:.17g} {z:.17g} 0\n"
        for tag, (x, y, z) in enumerate(corner_points, start=1)
    )
    for tag, point in enumerate(corner_points, start=1):
        end_tag = tag % 4 + 1
        end = corner_points[end_tag - 1]
        bounds = (*np.minimum(point, end), *np.maximum(point, end))
        box = " ".join(f"{value:.17g}" for value in bounds)
        stream.write(f"{tag} {box} 1 {tag} 2 {-tag} {end_tag}\n")
    bounds = (*corner_points.min(axis=0), *corner_points.max(axis=0))
    box = " ".join(f"{value:.17g}" for value in bounds)
    stream.write(f"1 {box} 1 5 4 1 2 3 4\n$EndEntities\n")


def cavity_msh(
    result: CavityResult, outline: CavityOutline, *, pressure: CavityPressure | None = None
) -> str:
    """Write the square's quadrilateral grid and nodal fields as Gmsh 4.1 ASCII."""
    import numpy as np

    nodes = result.case.nodes
    node_count = nodes * nodes
    coordinate = np.arange(nodes, dtype=np.float64) * (outline.side_m / (nodes - 1))
    points = _drawing_points(outline, coordinate[None, :], coordinate[:, None]).reshape(-1, 3)
    walls = _boundary_field_ids(nodes)
    corners = walls[:, 0]
    grid = np.arange(node_count, dtype=np.int32).reshape(nodes, nodes)
    interior = grid[1:-1, 1:-1].ravel()

    stream = StringIO()
    stream.write("$MeshFormat\n4.1 0 8\n$EndMeshFormat\n")
    stream.write("$Comments\ncoordinate_unit m\n$EndComments\n")
    _write_msh_entities(stream, points[corners])
    stream.write(f"$Nodes\n9 {node_count} 1 {node_count}\n")
    # Corner, curve and surface nodes belong to their lowest-dimensional entity.
    blocks = [(0, tag, ids) for tag, ids in enumerate(corners[:, None], start=1)]
    blocks.extend((1, tag, ids) for tag, ids in enumerate(walls[:, 1:], start=1))
    blocks.append((2, 1, interior))
    for dimension, tag, ids in blocks:
        stream.write(f"{dimension} {tag} 0 {ids.size}\n")
        np.savetxt(stream, ids + 1, fmt="%d")
        np.savetxt(stream, points[ids], fmt="%.17g")
    stream.write("$EndNodes\n")

    lower_left = grid[:-1, :-1].ravel()
    quads = np.column_stack(
        (lower_left, lower_left + 1, lower_left + nodes + 1, lower_left + nodes)
    )
    perimeter = walls.ravel()
    segments = np.column_stack((perimeter, np.roll(perimeter, -1)))
    element_count = len(segments) + len(quads)
    stream.write(f"$Elements\n5 {element_count} 1 {element_count}\n")
    first_tag = 1
    element_blocks = [(1, tag, 1, ids) for tag, ids in enumerate(np.split(segments, 4), start=1)]
    element_blocks.append((2, 1, 3, quads))
    for dimension, tag, element_type, ids in element_blocks:
        end_tag = first_tag + len(ids)
        stream.write(f"{dimension} {tag} {element_type} {len(ids)}\n")
        elements = np.column_stack((np.arange(first_tag, end_tag), ids + 1))
        np.savetxt(stream, elements, fmt="%d")
        first_tag = end_tag
    stream.write("$EndElements\n")

    # Use the same order as the node blocks for sequential readers. Tags still
    # correspond to the original row-major grid index plus one.
    point_order = np.concatenate([ids for _, _, ids in blocks])
    for name, values, _, components in _cavity_point_fields(result, outline, pressure):
        stream.write(f'$NodeData\n1\n"{name}"\n1\n0\n3\n0\n{components}\n{node_count}\n')
        rows = np.column_stack((point_order + 1, values.reshape(-1, components)[point_order]))
        np.savetxt(stream, rows, fmt=("%d", *("%.17g",) * components))
        stream.write("$EndNodeData\n")
    return stream.getvalue()


def _vtk_string_array(parent: Element, name: str, labels: list[str]) -> None:
    array = SubElement(
        parent, "Array", type="String", Name=name, NumberOfTuples=str(len(labels)), format="ascii"
    )
    # VTK inline ASCII string arrays store null-terminated strings as byte values.
    data = b"".join(label.encode("utf-8") + b"\0" for label in labels)
    array.text = " ".join(str(byte) for byte in data)


def _vtk_data_array(
    parent: Element,
    field: NDArray[np.float64] | NDArray[np.uint8] | NDArray[np.int32],
    *,
    name: str | None = None,
    vtk_type: str = "Float64",
    components: int = 1,
    compressed: bool,
) -> None:
    element = SubElement(parent, "DataArray", type=vtk_type)
    if name is not None:
        element.set("Name", name)
    element.set("format", "binary" if compressed else "ascii")
    if components > 1:
        element.set("NumberOfComponents", str(components))
    if compressed:
        dtype = {"UInt8": "u1", "Int32": "<i4", "Float64": "<f8"}[vtk_type]
        element.text = _vtk_zlib(field.astype(dtype, copy=False).tobytes())
    else:
        element.text = " ".join(format(value, ".17g") for value in field.flat)


def _vtk_field_data(
    grid: Element,
    result: CavityResult,
    outline: CavityOutline,
    pressure: CavityPressure | None,
) -> Element:
    metadata = SubElement(grid, "FieldData")
    case, diagnostics = result.case, result.diagnostics
    labels = {
        "coordinate_units": "m",
        "solver_method": diagnostics.method,
        "wall_closure": case.wall_closure,
    }
    scalars: dict[str, float] = {
        "reynolds": case.reynolds,
        "nodes_per_side": case.nodes,
        "side_m": outline.side_m,
        "drawing_rotation_deg": outline.rotation_deg,
        "steps": diagnostics.steps,
        "initialization_steps": diagnostics.initialization_steps,
        "requested_vorticity_residual_inf": case.tolerance,
        "vorticity_residual_inf": diagnostics.vorticity_residual_inf,
        "poisson_residual_inf": diagnostics.poisson_residual_inf,
        "interior_divergence_inf": diagnostics.interior_divergence_inf,
    }
    if diagnostics.pseudo_time is not None:
        scalars["pseudo_time"] = diagnostics.pseudo_time
    if pressure is not None:
        labels["relative_pressure_reference"] = "interior_mean_zero"
        scalars["pressure_gradient_fit_rms"] = pressure.gradient_fit_rms

    _write_vtk_metadata(
        metadata,
        labels,
        scalars,
        outline,
        integer_scalars=("nodes_per_side", "steps", "initialization_steps"),
    )
    return metadata


def _write_vtk_metadata(
    metadata: Element,
    labels: dict[str, str],
    scalars: dict[str, float],
    outline: CavityOutline,
    *,
    integer_scalars: tuple[str, ...],
) -> None:
    for name, label in labels.items():
        _vtk_string_array(metadata, name, [label])
    for name, value in scalars.items():
        array = SubElement(
            metadata,
            "DataArray",
            type="Int32" if name in integer_scalars else "Float64",
            Name=name,
            NumberOfTuples="1",
            format="ascii",
        )
        array.text = format(value, ".17g")
    lid = SubElement(
        metadata,
        "DataArray",
        type="Float64",
        Name="moving_lid_m",
        NumberOfTuples="2",
        NumberOfComponents="3",
        format="ascii",
    )
    lid.text = " ".join(
        format(value, ".17g") for x, y in outline.moving_lid_m for value in (x, y, 0)
    )


def _drawing_points(
    outline: CavityOutline, local_x: NDArray[np.float64], local_y: NDArray[np.float64]
) -> NDArray[np.float64]:
    import numpy as np

    x, y = outline.grid_origin_m
    cosine, sine = outline.direction_xy
    points = np.zeros((*np.broadcast_shapes(local_x.shape, local_y.shape), 3), dtype="<f8")
    points[..., 0] = x + (cosine * local_x - sine * local_y)
    points[..., 1] = y + (sine * local_x + cosine * local_y)
    return points


def _vtk_structured_points(
    piece: Element, outline: CavityOutline, coordinate: NDArray[np.float64], *, compressed: bool
) -> None:
    points = _drawing_points(outline, coordinate[None, :], coordinate[:, None])
    _vtk_data_array(SubElement(piece, "Points"), points, components=3, compressed=compressed)


def _drawing_velocity(
    outline: CavityOutline, u: NDArray[np.float64], v: NDArray[np.float64]
) -> NDArray[np.float64]:
    import numpy as np

    cosine, sine = outline.direction_xy
    velocity = np.zeros((*u.shape, 3), dtype="<f8")
    velocity[..., 0] = cosine * u - sine * v
    velocity[..., 1] = sine * u + cosine * v
    return velocity


def _cavity_point_fields(
    result: CavityResult, outline: CavityOutline, pressure: CavityPressure | None
) -> list[tuple[str, NDArray[np.float64] | NDArray[np.uint8], str, int]]:
    import numpy as np

    nodes = result.case.nodes
    mask = np.ones((nodes, nodes), dtype=np.uint8)
    mask[np.ix_([0, nodes - 1], [0, nodes - 1])] = 0
    fields: list[tuple[str, NDArray[np.float64] | NDArray[np.uint8], str, int]] = [
        ("velocity_over_lid_speed", _drawing_velocity(outline, result.u, result.v), "Float64", 3),
        ("streamfunction_over_side_lid_speed", result.streamfunction, "Float64", 1),
        ("vorticity_times_side_over_lid_speed", result.vorticity, "Float64", 1),
        ("vorticity_defined", mask, "UInt8", 1),
    ]
    if pressure is not None:
        values = np.zeros((nodes, nodes), dtype="<f8")
        values[1:-1, 1:-1] = pressure.interior
        defined = np.zeros((nodes, nodes), dtype=np.uint8)
        defined[1:-1, 1:-1] = 1
        fields.extend(
            (
                ("relative_pressure_over_density_lid_speed_squared", values, "Float64", 1),
                ("pressure_defined", defined, "UInt8", 1),
            )
        )
    return fields


def _cavity_vtk(
    result: CavityResult,
    outline: CavityOutline,
    *,
    compressed: bool,
    pressure: CavityPressure | None,
    explicit_points: bool,
) -> str:
    import numpy as np

    n = result.case.nodes
    grid_type = "StructuredGrid" if explicit_points else "ImageData"
    root = Element("VTKFile", type=grid_type, version="0.1", byte_order="LittleEndian")
    if compressed:
        root.set("header_type", "UInt32")
        root.set("compressor", "vtkZLibDataCompressor")
    extent = f"0 {n - 1} 0 {n - 1} 0 0"
    step = outline.side_m / (n - 1)
    x, y = outline.grid_origin_m
    cosine, sine = outline.direction_xy
    grid = SubElement(root, grid_type, WholeExtent=extent)
    if not explicit_points:
        grid.set("Spacing", f"{step:.17g} {step:.17g} 1")
        grid.set("Origin", f"{x:.17g} {y:.17g} 0")
        if outline.rotation_deg != 0:
            grid.set("Direction", f"{cosine:.17g} {-sine:.17g} 0 {sine:.17g} {cosine:.17g} 0 0 0 1")
    _vtk_field_data(grid, result, outline, pressure)
    piece = SubElement(grid, "Piece", Extent=extent)
    data = SubElement(piece, "PointData", Vectors="velocity_over_lid_speed")
    for name, field, vtk_type, components in _cavity_point_fields(result, outline, pressure):
        _vtk_data_array(
            data, field, name=name, vtk_type=vtk_type, components=components, compressed=compressed
        )
    if explicit_points:
        coordinate = np.arange(n, dtype=np.float64) * step
        _vtk_structured_points(piece, outline, coordinate, compressed=compressed)
    return tostring(root, encoding="unicode", xml_declaration=True)
