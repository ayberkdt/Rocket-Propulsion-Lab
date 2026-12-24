"""The water rig of KIT: a nickel tube with six electric heaters, its instruments and its records.

:mod:`.rig` holds the drawing and the steady state, :mod:`.transient` the change in time, :mod:`.heater`
the heater blocks with their insulation, :mod:`.outlet_mixer` and :mod:`.pressure_sensor` what the
instruments see, and :mod:`.replay` runs a record through the model. The five modules ``tube_*`` were
written to test why the measured wall temperatures around the tube differ from the model: angular
transport in the film, axial momentum, developed energy flow, secondary flow and the thermal entry.

The comparison is closed. ``validation/kit_water/REPORT.md`` gives its result: 26 of 59 measured
pressure drops lie inside the published band, and the unheated side of the wall comes out colder than
measured in 72 of 84 cases. Nothing here is meant for another tube.

References
----------
.. [1] KIT-LAUBE-THESIS. The rig, its instruments and its records; full entry in ``docs/REFERENCES.md``.
"""

from . import (
    heater,
    outlet_mixer,
    pressure_sensor,
    replay,
    rig,
    transient,
    tube_angular_film,
    tube_axial_momentum,
    tube_developed_energy,
    tube_secondary_flow,
    tube_thermal_entry,
)

__all__ = [
    "heater", "outlet_mixer", "pressure_sensor", "replay", "rig", "transient", "tube_angular_film", "tube_axial_momentum",
    "tube_developed_energy", "tube_secondary_flow", "tube_thermal_entry",
]
