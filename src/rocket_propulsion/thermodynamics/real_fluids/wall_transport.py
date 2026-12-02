"""Single-phase viscosity and thermal properties from NIST WebBook isobars."""

from __future__ import annotations

import json
from bisect import bisect_right
from dataclasses import dataclass
from functools import cache
from importlib.resources import files
from math import exp, log

from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.core.validation import real


@dataclass(frozen=True, slots=True)
class WallFluidProperties:
    density_kg_m3: float
    enthalpy_j_kg: float
    cp_j_kg_k: float
    viscosity_pa_s: float
    conductivity_w_m_k: float
    sound_speed_m_s: float

    @property
    def kinematic_viscosity_m2_s(self) -> float:
        return self.viscosity_pa_s / self.density_kg_m3

    @property
    def prandtl_number(self) -> float:
        return self.cp_j_kg_k * self.viscosity_pa_s / self.conductivity_w_m_k


@dataclass(frozen=True, slots=True)
class TransportTableSource:
    url: str
    sha256: str


@dataclass(frozen=True, slots=True)
class TransportTableInfo:
    fluid: str
    cas: str
    phase: str
    temperature_bounds_k: tuple[float, float]
    pressure_bounds_pa: tuple[float, float]
    temperature_count: int
    pressure_count: int
    sources: tuple[TransportTableSource, ...]


def _interval(axis: tuple[float, ...], value: float, field: str) -> tuple[int, float]:
    if not axis[0] <= value <= axis[-1]:
        raise DomainError(f"{field} {value:g} is outside [{axis[0]:g}, {axis[-1]:g}].",
                          code="outside_transport_table", field=field)
    lo = min(bisect_right(axis, value) - 1, len(axis) - 2)
    return lo, (value - axis[lo]) / (axis[lo + 1] - axis[lo])


def _linear(low: float, high: float, weight: float) -> float:
    if weight == 1.0:
        return high
    return low + weight * (high - low)


def _log_linear(low: float, high: float, weight: float) -> float:
    if weight == 0.0:
        return low
    if weight == 1.0:
        return high
    return exp(_linear(log(low), log(high), weight))


@dataclass(frozen=True, slots=True)
class WallFluidIsobar:
    """Prepared temperature interpolator at a fixed pressure in one phase."""

    info: TransportTableInfo
    pressure_pa: float
    _temperature_k: tuple[float, ...]
    _enthalpy_j_kg: tuple[float, ...]
    _values: tuple[tuple[float, ...], ...]

    def at_temperature(self, temperature_k: float) -> WallFluidProperties:
        temperature = real(temperature_k, "temperature_k")
        lo, weight = _interval(self._temperature_k, temperature, "temperature_k")
        low, high = self._values[lo], self._values[lo + 1]
        if weight == 0.0:
            return WallFluidProperties(*low)
        if weight == 1.0:
            return WallFluidProperties(*high)
        return WallFluidProperties(
            density_kg_m3=_linear(low[0], high[0], weight),
            enthalpy_j_kg=_linear(low[1], high[1], weight),
            cp_j_kg_k=_linear(low[2], high[2], weight),
            viscosity_pa_s=_log_linear(low[3], high[3], weight),
            conductivity_w_m_k=_linear(low[4], high[4], weight),
            sound_speed_m_s=_linear(low[5], high[5], weight),
        )

    def enthalpy_at_temperature(self, temperature_k: float) -> float:
        """Evaluate only enthalpy using the same table interpolation as a full state."""
        temperature = real(temperature_k, "temperature_k")
        lo, weight = _interval(self._temperature_k, temperature, "temperature_k")
        low = self._enthalpy_j_kg[lo]
        return low if weight == 0.0 else _linear(low, self._enthalpy_j_kg[lo + 1], weight)

    def viscosity_at_temperature(self, temperature_k: float) -> float:
        """Evaluate only dynamic viscosity at the isobar pressure."""
        temperature = real(temperature_k, "temperature_k")
        lo, weight = _interval(self._temperature_k, temperature, "temperature_k")
        return _log_linear(self._values[lo][3], self._values[lo + 1][3], weight)

    def temperature_at_enthalpy(self, enthalpy_j_kg: float) -> float:
        enthalpy = real(enthalpy_j_kg, "enthalpy_j_kg")
        lo, weight = _interval(self._enthalpy_j_kg, enthalpy, "enthalpy_j_kg")
        return _linear(self._temperature_k[lo], self._temperature_k[lo + 1], weight)


@dataclass(frozen=True, slots=True)
class _TransportTable:
    info: TransportTableInfo
    temperatures: tuple[float, ...]
    pressures: tuple[float, ...]
    values: tuple[tuple[tuple[float, ...], ...], ...]


@cache
def _tables() -> dict[str, _TransportTable]:
    resource = files(__package__).joinpath("data", "wall_transport.json")
    raw = json.loads(resource.read_text(encoding="utf-8"))
    if raw["schema_version"] != 1:
        raise ValueError("Unsupported wall transport table schema.")
    tables = {}
    for fluid, data in raw["fluids"].items():
        temperatures = tuple(data["temperature_k"])
        pressures = tuple(data["pressure_pa"])
        info = TransportTableInfo(
            fluid=fluid, cas=data["cas"], phase=data["phase"],
            temperature_bounds_k=(temperatures[0], temperatures[-1]),
            pressure_bounds_pa=(pressures[0], pressures[-1]),
            temperature_count=len(temperatures), pressure_count=len(pressures),
            sources=tuple(TransportTableSource(**source) for source in data["sources"]),
        )
        values = tuple(tuple(tuple(row) for row in isobar) for isobar in data["values"])
        tables[fluid] = _TransportTable(info, temperatures, pressures, values)
    return tables


def wall_transport_catalog() -> tuple[TransportTableInfo, ...]:
    """Enumerate installed fluids, single-phase ranges and row provenance."""
    return tuple(table.info for table in _tables().values())


def wall_fluid_isobar(fluid: str, pressure_pa: float) -> WallFluidIsobar:
    """Prepare temperature lookups at a supported pressure in Pa."""
    if not isinstance(fluid, str):
        raise InputError("fluid must be a transport catalogue key.", field="fluid")
    name = fluid.strip().lower().replace(" ", "_")
    table = _tables().get(name)
    if table is None:
        raise InputError(f"Unknown wall transport fluid {fluid!r}.", field="fluid",
                         details={"available_fluids": list(_tables())})
    pressure = real(pressure_pa, "pressure_pa")
    lo, weight = _interval(table.pressures, pressure, "pressure_pa")
    values = tuple(
        tuple(_linear(a, b, weight) for a, b in zip(low, high, strict=True))
        for low, high in zip(table.values[lo], table.values[lo + 1], strict=True)
    )
    return WallFluidIsobar(table.info, pressure, table.temperatures, tuple(row[1] for row in values), values)


def wall_transport_tp(fluid: str, temperature_k: float, pressure_pa: float) -> WallFluidProperties:
    """Evaluate tabulated transport and thermodynamic properties at T and p."""
    return wall_fluid_isobar(fluid, pressure_pa).at_temperature(temperature_k)
