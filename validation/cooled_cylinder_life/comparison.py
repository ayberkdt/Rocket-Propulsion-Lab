"""Rows of the comparison with cooled cylinders that were fired until they failed."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from itertools import product
from math import isfinite
from typing import Any

from rocket_propulsion.heat_transfer.wall_life import (
    ChamberMetal,
    WallLife,
    WallStrip,
    chamber_metal,
    wall_life,
)

from ..protocol import Comparison, Row

SOURCE = "data/cylinders.json"
#: Declared inputs and their bands: pressure difference, back side at the hot moment, strip at the end of the chill-down.
PRESSURE_PA, BACK_K, COLD_K = 547.0 * 6894.757293168361, 350.0, 33.0
DROPS, PRESSURES, BACKS = (0.75, 1.0, 1.25), (0.8, 1.0, 1.2), (300.0, 350.0, 400.0)
#: Declared limit: factor and share of the cylinders. Lives longer than this are stored as this.
FACTOR, SHARE, LONGEST = 3.0, 0.80, 1.0e6


def _prolonged(metal: ChamberMetal) -> ChamberMetal:
    """The metal with the last values of its strength and stiffness kept up to 1200 K, as declared; the expansion follows its last line."""
    def kept(points: tuple[tuple[float, float], ...]) -> tuple[tuple[float, float], ...]:
        return (*points, (1200.0, points[-1][1]))

    (x0, y0), (x1, y1) = metal.expansion[-2:]
    return replace(metal, yield_strength=kept(metal.yield_strength), ultimate_strength=kept(metal.ultimate_strength), modulus=kept(metal.modulus),
                   expansion=(*metal.expansion, (1200.0, y1 + (1200.0 - x1) * (y1 - y0) / (x1 - x0))))


def _ranks(values: list[float]) -> list[float]:
    order = sorted(values)
    return [order.index(value) + 0.5 * (order.count(value) - 1) for value in values]


def _correlation(first: list[float], second: list[float]) -> float:
    a, b = _ranks(first), _ranks(second)
    mean = (len(a) - 1) / 2.0
    top = sum((x - mean) * (y - mean) for x, y in zip(a, b, strict=True))
    return float(top / (sum((x - mean) ** 2 for x in a) * sum((y - mean) ** 2 for y in b)) ** 0.5)


def compare(text: Mapping[str, Any], data: Mapping[str, Any]) -> Comparison:
    """Life of every cylinder with thermocouples."""
    stored = data[SOURCE]
    shape, flux = stored["geometry"], stored["operation"]["throat_heat_flux_mw_m2"] * 1e6
    rows, inside, failed, pairs, survivor = [], 0, 0, [], {}
    for cylinder, key, length, cycles, broke, hot, reach in stored["rows"]:
        table = chamber_metal(key)
        metal, last = _prolonged(table), table.yield_strength[-1][0]
        thickness = shape["wall_thickness_cm"] / 100.0
        drop = flux * thickness / table.thermal_conductivity_w_m_k

        def life(drop_factor: float = 1.0, pressure_factor: float = 1.0, back: float = BACK_K, metal: ChamberMetal = metal, hot: float = hot, reach: float = reach,
                 drop: float = drop, thickness: float = thickness) -> WallLife:
            strip = WallStrip(shape["channel_width_cm"] / 100.0, shape["rib_width_cm"] / 100.0, thickness, pressure_factor * PRESSURE_PA)
            return wall_life(strip, metal, hot_side_temperature_k=hot, temperature_drop_k=drop_factor * drop, jacket_temperature_k=back, cold_strip_temperature_k=COLD_K,
                             cold_jacket_temperature_k=COLD_K + reach - (hot - back))

        nominal, others = life(), [life(*choice) for choice in product(DROPS, PRESSURES, BACKS)]
        group = "beyond the tables" if hot - 0.5 * drop > last else "inside the tables"
        for model, of in (("rule", lambda item: item.cycles), ("necking", lambda item: item.cycles_to_necking), ("fatigue", lambda item: item.cycles_if_thinning_stops)):
            value = min(of(nominal), LONGEST)
            band = [min(of(item), LONGEST) for item in others]
            rows.append(Row("cycles to failure", {"cylinder": cylinder, "metal": key, "length_cm": length, "failed": broke, "hot_side_k": hot, "range_k": reach, "group": group,
                                                  "model": model, "mode": nominal.mode}, float(cycles), value, None, (min(band), max(band))))
        rule = min(nominal.cycles, LONGEST)
        if broke:
            failed += 1
            inside += 1.0 / FACTOR <= rule / cycles <= FACTOR
            pairs.append((float(cycles), rule))
        else:
            survivor = {"cylinder": cylinder, "cycles_without_failure": cycles, "calculated": rule if isfinite(rule) else LONGEST, "holds": rule > cycles / FACTOR}
    return Comparison(rows, extra={"declared_limit": {"factor": FACTOR, "declared_share": SHARE, "cylinders": failed, "within_the_limit": inside, "holds": inside >= SHARE * failed},
                                   "survivor": survivor, "rank_correlation": _correlation(*(list(side) for side in zip(*pairs, strict=True)))})
