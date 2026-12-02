"""Compare plug transport and thermal mixer response for a controlled inlet pulse."""

from __future__ import annotations

import json
from dataclasses import asdict

from rocket_propulsion.heat_transfer.kit_heater import KITElectricalHeater
from rocket_propulsion.heat_transfer.kit_outlet_mixer import KITOutletMixer
from rocket_propulsion.heat_transfer.kit_water_replay import (
    DRIVER_CHANNELS,
    MIXED_OUTLET_CHANNEL,
    KITTelemetrySample,
    replay_kit_water,
)
from rocket_propulsion.heat_transfer.kit_water_rig import KIT_SOURCE
from scripts.kit_water_pressure_vv import FIXTURES, ROOT

OUTPUT = ROOT / "verification/kit_water_outlet_mixer"
VOLUME_M3 = 0.00016
DURATION_S = 40.0
OBSERVATION_STEP_S = 0.5
NICKEL_OUTLET = "water.outlet_temperature_k"


def verify() -> dict:
    rows = json.loads((FIXTURES / "kit_sector_water.json").read_text(encoding="utf-8"))["runs"]
    row = next(item for item in rows if item["layout"] == "top" and item["row"] == 60)
    inlet, flow = row["inlet_temperature_k"], row["mass_flow_kg_s"]
    samples = [
        KITTelemetrySample(time, DRIVER_CHANNELS[0], temperature)
        for time, temperature in ((0.0, inlet), (2.0, inlet + 5.0), (14.0, inlet))
    ]
    driver_values = (flow,) + (0.0,) * 6
    samples.extend(KITTelemetrySample(0.0, name, value)
                   for name, value in zip(DRIVER_CHANNELS[1:], driver_values, strict=True))
    samples.extend(
        KITTelemetrySample(i * OBSERVATION_STEP_S, channel, inlet)
        for i in range(round(DURATION_S / OBSERVATION_STEP_S) + 1)
        for channel in (NICKEL_OUTLET, MIXED_OUTLET_CHANNEL)
    )
    scenarios = (
        ("Plug", None, 0.125),
        ("Adiabatic cells", KITOutletMixer(180.0, 0.0, axial_cells=6), 0.125),
        ("Thermal mixer", KITOutletMixer(180.0, 25.0, 4.0, axial_cells=6), 0.125),
        ("Thermal mixer, refined step", KITOutletMixer(180.0, 25.0, 4.0, axial_cells=6), 0.0625),
    )
    runs = []
    for label, mixer, dt in scenarios:
        result = replay_kit_water(
            samples, duration_s=DURATION_S, electrical_heater=KITElectricalHeater(3.2258e-5),
            time_step_s=dt, axial_cells=28, radial_cells=4, harmonics=8, ambient_temperature_k=inlet,
            advection_scheme="superbee_remap", outlet_temperature_model="advected_face",
            outlet_hold_up_volume_m3=VOLUME_M3, outlet_mixer=mixer, maximum_calorimetry_gap_s=OBSERVATION_STEP_S,
        )
        assert result.outlet_transport is not None
        channels = {entry.channel: entry for entry in result.channels}
        peak = max(channels[MIXED_OUTLET_CHANNEL].points, key=lambda point: point.predicted)
        ledger = next(entry for entry in result.recorded_calorimetry if entry.outlet_channel == MIXED_OUTLET_CHANNEL)
        runs.append({
            "case": label, "time_step_s": dt, "peak_rise_k": peak.predicted - inlet, "peak_time_s": peak.time_s,
            "outlet_transport": asdict(result.outlet_transport),
            "post_mixer_energy": asdict(ledger.post_mixer_model) if ledger.post_mixer_model is not None else None,
            "traces": [
                {"time_s": a.time_s, "nickel_temperature_k": a.predicted, "mixed_temperature_k": b.predicted}
                for a, b in zip(channels[NICKEL_OUTLET].points, channels[MIXED_OUTLET_CHANNEL].points, strict=True)
            ],
        })
    return {"worksheet_row": row["row"], "inlet_k": inlet, "mass_flow_kg_s": flow, "runs": runs}


def _summary(evidence: dict) -> str:
    plug, adiabatic, thermal, refined = evidence["runs"]
    ambient_j = thermal["outlet_transport"]["final_mixer_state"]["ambient_loss_j"]
    maximum_residual = thermal["outlet_transport"]["largest_mixer_energy_residual_j"]
    refine_error = max(abs(a["mixed_temperature_k"] - b["mixed_temperature_k"])
                       for a, b in zip(thermal["traces"], refined["traces"], strict=True))
    lines = [
        "# KIT post-mixer response to a water-temperature pulse", "",
        ("The inlet temperature rises by 5 K for twelve seconds with the water flow of workbook case 60. "
         "The heater stays off. The 160 mL hold-up and 180 J/K metal capacity are trial values. The thermal case "
         "uses 25 W/K between water and metal and 4 W/K between metal and room. The room starts at the inlet baseline "
         "temperature. The archive provides steady test summaries."), "",
        "| Outlet model | Peak rise | Time of peak |",
        "| --- | ---: | ---: |",
    ]
    for run in (plug, adiabatic, thermal):
        lines.append(f"| {run['case']} | {run['peak_rise_k']:.3f} K | {run['peak_time_s']:.1f} s |")
    lines.extend([
        "",
        (f"The thermal mixer releases {ambient_j:.1f} J to the room. Its maximum absolute energy residual is "
         f"{maximum_residual:.2e} J. Halving the maximum time step from 0.125 s to 0.0625 s changes the "
         f"post-mixer trace by up to {refine_error:.3f} K."), "",
        (f"[KIT mixer and probes]({KIT_SOURCE}#page=58) · [NOV mixer specification](https://www.nov.com/products/km-mixers) "
         "· [Trial histories](evidence.json)"),
    ])
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    evidence = verify()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "evidence.json").write_text(json.dumps(evidence, allow_nan=False, indent=2) + "\n", encoding="utf-8")
    report = _summary(evidence)
    (OUTPUT / "summary.md").write_text(report, encoding="utf-8")
    print(report)
