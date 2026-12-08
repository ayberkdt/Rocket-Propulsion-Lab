"""Import one planar square wireframe or face into the cavity benchmark."""

from __future__ import annotations

from io import BytesIO
from math import isfinite

from rocket_propulsion.core.errors import FeatureUnavailableError, InputError

from .cavity_exchange import CavityOutline, _perimeter_vertices, _Point, _square_outline

STEP_MAX_BYTES = 65_536
_XY_TOLERANCE_MM = 1e-8


def read_cavity_step(text: str) -> CavityOutline:
    """Read one square boundary from an ASCII STEP file with declared units."""
    if not isinstance(text, str) or not text.isascii() or len(text) > STEP_MAX_BYTES:
        raise InputError("STEP must be ASCII text no larger than 64 KiB.", field="step")
    source = text.strip()
    if not source.startswith("ISO-10303-21;") or not source.endswith("END-ISO-10303-21;"):
        raise InputError("Choose a complete ISO 10303-21 STEP file.", field="step")

    try:
        from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
        from OCP.GeomAbs import GeomAbs_Line, GeomAbs_Plane
        from OCP.IFSelect import IFSelect_RetDone
        from OCP.STEPControl import STEPControl_Reader
        from OCP.StepData import StepData_UndefinedEntity
        from OCP.TColStd import TColStd_SequenceOfAsciiString
        from OCP.TopAbs import TopAbs_COMPOUND, TopAbs_EDGE, TopAbs_FACE, TopAbs_SHELL, TopAbs_WIRE
        from OCP.TopoDS import TopoDS, TopoDS_Iterator
    except ImportError as error:
        raise FeatureUnavailableError(
            "STEP import requires the cavity-cad package extra (Open CASCADE).", field="step"
        ) from error

    segments: list[tuple[_Point, _Point]] = []
    try:
        reader = STEPControl_Reader()
        status = reader.ReadStream("cavity.step", BytesIO(source.encode("ascii")))
        if status != IFSelect_RetDone or not reader.WS().ModelCheckList(False).IsEmpty(True):
            raise InputError("The STEP file has invalid records or references.", field="step")
        model = reader.StepModel()
        if any(
            isinstance(model.Value(index), StepData_UndefinedEntity)
            for index in range(1, model.NbEntities() + 1)
        ):
            raise InputError("The STEP file contains an unsupported entity.", field="step")
        if reader.NbRootsForTransfer() != 1:
            raise InputError("STEP must contain one outline model.", field="step")

        units = TColStd_SequenceOfAsciiString()
        reader.FileUnits(units, TColStd_SequenceOfAsciiString(), TColStd_SequenceOfAsciiString())
        if units.Length() != 1:
            raise InputError("STEP must declare one drawing length unit.", field="step")
        reader.SetSystemLengthUnit(1.0)  # Open CASCADE's system length unit is in millimeters.
        if reader.TransferRoots() != 1 or not reader.WS().TransferReader().LastCheckList().IsEmpty(
            True
        ):
            raise InputError("The STEP outline could not be transferred.", field="step")

        outline = reader.OneShape()
        surface = outline
        # A STEP surface model can wrap one face in a shell or compound.
        while surface.ShapeType() in (TopAbs_COMPOUND, TopAbs_SHELL) and surface.NbChildren() == 1:
            surface = TopoDS_Iterator(surface).Value()
        if surface.ShapeType() == TopAbs_FACE:
            if BRepAdaptor_Surface(TopoDS.Face_s(surface)).GetType() != GeomAbs_Plane:
                raise InputError("STEP square faces must be planar.", field="step")
            boundary = TopoDS_Iterator(surface)
            if surface.NbChildren() != 1 or boundary.Value().ShapeType() != TopAbs_WIRE:
                raise InputError("A STEP square face must have one boundary wire.", field="step")
            outline = boundary.Value()

        shapes = [outline]
        while shapes:
            shape = shapes.pop()
            kind = shape.ShapeType()
            if kind in (TopAbs_COMPOUND, TopAbs_WIRE):
                children = TopoDS_Iterator(shape)
                while children.More():
                    shapes.append(children.Value())
                    children.Next()
                continue
            if kind != TopAbs_EDGE or len(segments) >= 4:
                raise InputError(
                    "STEP must contain one square wireframe or planar square face.", field="step"
                )
            curve = BRepAdaptor_Curve(TopoDS.Edge_s(shape))
            if curve.GetType() != GeomAbs_Line:
                raise InputError("STEP outline edges must be straight.", field="step")
            first = curve.Value(curve.FirstParameter()).Coord()
            last = curve.Value(curve.LastParameter()).Coord()
            if any(
                not all(isfinite(value) for value in point) or abs(point[2]) > _XY_TOLERANCE_MM
                for point in (first, last)
            ):
                raise InputError(
                    "STEP edges must be finite and lie in the drawing XY plane.", field="step"
                )
            segments.append(((first[0] / 1000, first[1] / 1000), (last[0] / 1000, last[1] / 1000)))
    except (RuntimeError, OverflowError) as error:
        raise InputError("The STEP geometry could not be read.", field="step") from error
    if len(segments) != 4:
        raise InputError("STEP must contain exactly four outline edges.", field="step")
    try:
        return _square_outline(_perimeter_vertices(segments, "step"), "step")
    except InputError as error:
        if error.field == "step":
            raise
        raise InputError(error.message, field="step") from error
