"""Growth rates from a flame transfer function, as a flow simulation or a driven rig delivers it.

``flame_transfer_function.csv`` lists gain and phase of the relative heat release over the relative
pressure at 23 frequencies. The chamber modes need the response at complex frequencies. The fit turns
the table into a sum of delayed answers, which is defined there, and says how well the table fixes it:
the search ends where modes decay too fast for the table. Replace the file by your own table. The phase
counts with exp(i omega t), so a delay makes it negative.

The table and the chamber are illustrative.
"""

import csv
from pathlib import Path

from rocket_propulsion.acoustics.chamber_modes import (
    AcousticChamber,
    CombustionPlane,
    chamber_modes,
)
from rocket_propulsion.acoustics.nozzle_admittance import conical_convergent
from rocket_propulsion.acoustics.transfer_function import fit_transfer_function

with (Path(__file__).parent / "flame_transfer_function.csv").open(encoding="utf-8") as file:
    rows = [[float(value) for value in row.values()]
            for row in csv.DictReader(line for line in file if not line.startswith("#"))]
frequencies, gains, phases = zip(*rows)
flame = fit_transfer_function(frequencies, gains, phases)
print(f"{len(rows)} rows from {frequencies[0]:.0f} to {frequencies[-1]:.0f} Hz; fit within "
      f"{100.0 * flame.rms_error:.1f} % (mean) and {100.0 * flame.maximum_error:.1f} % (largest); "
      f"good for modes that decay by up to {-flame.minimum_growth_rate_s:.0f} 1/s")

nozzle = conical_convergent(throat_radius_m=0.10 / 3**0.5, contraction_ratio=3.0, half_angle_deg=30.0,
                            throat_curvature_ratio=1.0, entrance_curvature_ratio=0.8)
chamber = AcousticChamber(radius_m=0.10, length_m=0.30, sound_speed_m_s=1277.0, density_kg_m3=5.14, gamma=1.197,
                          nozzle=nozzle, combustion=tuple(CombustionPlane(0.01 + 0.02 * k, 0.2) for k in range(5)))
print("mode    without the flame        with the flame")
for order, top in ((0, 3800.0), (1, 4900.0)):
    quiet, driven = (chamber_modes(chamber, tangential_order=order, maximum_frequency_hz=top, response=response,
                                   minimum_growth_rate_s=flame.minimum_growth_rate_s) for response in (None, flame))
    for before, after in zip(quiet, driven, strict=True):
        note = "" if flame.covers(after.frequency_hz) else "  outside the table"
        print(f"{after.name:5s} {before.frequency_hz:6.0f} Hz {before.growth_rate_s:+6.0f} 1/s"
              f"   {after.frequency_hz:6.0f} Hz {after.growth_rate_s:+6.0f} 1/s"
              f"  {'grows' if after.growth_rate_s > 0.0 else 'decays'}{note}")
