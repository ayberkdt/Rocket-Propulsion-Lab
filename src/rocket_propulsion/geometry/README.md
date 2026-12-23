# Geometry

Parametric geometry that connects dimensions to the compressible-flow core.

`nozzle_contour.py` generates conical or explicitly preliminary Hermite C-D
profiles. `rao.py` supplies an endpoint-tangent Rao/TOP approximation and
`moc.py` constructs a planar characteristic net and maps it to a round
nozzle, which is not an axisymmetric solution. Every model returns the same
immutable `NozzleContour` station contract.

`contour_flow.py` marches the axisymmetric Euler equations through any of these
contours and returns the thrust efficiency and the exit plane. The model and its
checks are in [`docs/NOZZLE_CONTOUR_FLOW.md`](../../../docs/NOZZLE_CONTOUR_FLOW.md).

`comparison.py` reports length, surface area, computed divergence loss, exit
flow and mesh evidence on a common basis. `export.py` emits CSV, standalone SVG, ASCII
DXF, and closed revolved ASCII STL. These are engineering exchange artifacts,
not manufacturing drawings; MOC model fidelity and refinement residuals remain
part of the result.

