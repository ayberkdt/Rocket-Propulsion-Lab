"""Conservative water and metal energy balances in the KIT outlet path."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from math import fsum, isfinite

from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.core.validation import integer, real
from rocket_propulsion.thermodynamics.real_fluids import WallFluidIsobar


@dataclass(frozen=True, slots=True)
class KITOutletMixer:
    """Thermal inventory and exchange rates over the installed outlet path."""

    metal_heat_capacity_j_k: float
    water_to_metal_conductance_w_k: float
    metal_to_ambient_conductance_w_k: float = 0.0
    axial_cells: int = 6
    initial_water_temperature_k: float | None = None
    initial_metal_temperature_k: float | None = None

    def __post_init__(self) -> None:
        cells = integer(self.axial_cells, "outlet_mixer.axial_cells")
        if not 1 <= cells <= 24:
            raise InputError("Use 1 to 24 outlet mixer cells.", field="outlet_mixer.axial_cells")
        object.__setattr__(self, "axial_cells", cells)
        for name in ("metal_heat_capacity_j_k", "water_to_metal_conductance_w_k", "metal_to_ambient_conductance_w_k"):
            value = real(getattr(self, name), f"outlet_mixer.{name}")
            if value < 0.0 or (name == "metal_heat_capacity_j_k" and value == 0.0):
                raise InputError("Use positive metal capacity and nonnegative conductances.", field=f"outlet_mixer.{name}")
            object.__setattr__(self, name, value)
        for name in ("initial_water_temperature_k", "initial_metal_temperature_k"):
            value = getattr(self, name)
            if value is not None:
                value = real(value, f"outlet_mixer.{name}")
                if value <= 0.0:
                    raise InputError("Mixer initial temperatures must be positive.", field=f"outlet_mixer.{name}")
                object.__setattr__(self, name, value)


@dataclass(frozen=True, slots=True)
class KITOutletMixerState:
    water_temperature_k: tuple[float, ...]
    metal_temperature_k: tuple[float, ...]
    inlet_excess_enthalpy_j: float
    outlet_excess_enthalpy_j: float
    stored_water_energy_j: float
    stored_metal_energy_j: float
    ambient_loss_j: float
    energy_residual_j: float


@dataclass(slots=True)
class _ThermalOutletMixer:
    config: KITOutletMixer
    mass_kg: float
    isobar: WallFluidIsobar
    ambient_k: float
    upstream_initial_k: float
    root: Callable[..., float]
    initial_enthalpy: float = field(init=False)
    initial_metal_k: float = field(init=False)
    water_h: list[float] = field(init=False)
    metal_k: list[float] = field(init=False)
    energy_in: float = field(default=0.0, init=False)
    energy_out: float = field(default=0.0, init=False)
    ambient_energy: float = field(default=0.0, init=False)
    largest_residual_j: float = field(default=0.0, init=False)

    def __post_init__(self) -> None:
        water = self.config.initial_water_temperature_k or self.upstream_initial_k
        self.initial_metal_k = self.config.initial_metal_temperature_k or water
        self.initial_enthalpy = self.isobar.enthalpy_at_temperature(water)
        cells = self.config.axial_cells
        if min(self.mass_kg / cells, self.config.metal_heat_capacity_j_k / cells) <= 0.0:
            raise DomainError("The outlet mixer cell inventories must be representable.", field="outlet_mixer")
        self.water_h = [self.initial_enthalpy] * cells
        self.metal_k = [self.initial_metal_k] * cells

    def _storage(self) -> tuple[float, float]:
        n = self.config.axial_cells
        return (
            (self.mass_kg / n) * fsum(value - self.initial_enthalpy for value in self.water_h),
            (self.config.metal_heat_capacity_j_k / n) * fsum(value - self.initial_metal_k for value in self.metal_k),
        )

    def advance(self, dt: float, moved_mass_kg: float, inlet_enthalpy_j_kg: float) -> float:
        n = self.config.axial_cells
        water_mass = self.mass_kg / n
        water_rate = self.config.water_to_metal_conductance_w_k / n
        air_rate = self.config.metal_to_ambient_conductance_w_k / n
        metal_storage_rate = (self.config.metal_heat_capacity_j_k / n) / dt
        fixed_rate = metal_storage_rate + air_rate
        total_rate = fixed_rate + water_rate
        water_inventory = water_mass + moved_mass_kg
        if fixed_rate <= 0.0 or not isfinite(total_rate) or not isfinite(water_inventory):
            raise DomainError("The outlet mixer rates must be representable.", field="outlet_mixer")
        metal_water_weight = water_rate / total_rate
        loss_factor = dt * water_rate * (fixed_rate / total_rate) / water_inventory
        if not isfinite(loss_factor):
            raise DomainError("Outlet mixer heat exchange must be representable.", field="outlet_mixer")
        low, high = self.isobar.info.temperature_bounds_k
        enthalpy = self.isobar.enthalpy_at_temperature
        self.energy_in += moved_mass_kg * (inlet_enthalpy_j_kg - self.initial_enthalpy)
        cell_inlet = inlet_enthalpy_j_kg
        for i in range(n):
            old_water, old_metal = self.water_h[i], self.metal_k[i]
            mixed_h = old_water + (cell_inlet - old_water) * (moved_mass_kg / water_inventory)
            fixed_k = old_metal + (self.ambient_k - old_metal) * (air_rate / fixed_rate)
            if loss_factor > 0.0:
                def balance(temperature: float, reference_h: float = mixed_h, metal_k: float = fixed_k) -> float:
                    return enthalpy(temperature) - reference_h + loss_factor * (temperature - metal_k)

                at_low, at_high = balance(low), balance(high)
                if at_low > 1e-9 or at_high < -1e-9:
                    raise DomainError("Mixer water temperature leaves the liquid-property range.", field="outlet_mixer")
                if at_low >= 0.0:
                    water_k = low
                elif at_high <= 0.0:
                    water_k = high
                else:
                    water_k = self.root(balance, low, high, xtol=1e-12)
                self.water_h[i] = enthalpy(water_k)
            else:
                self.water_h[i] = mixed_h
                water_k = self.isobar.temperature_at_enthalpy(mixed_h)
            self.metal_k[i] = fixed_k + metal_water_weight * (water_k - fixed_k)
            cell_inlet = self.water_h[i]
        self.energy_out += moved_mass_kg * (cell_inlet - self.initial_enthalpy)
        self.ambient_energy += dt * air_rate * fsum(value - self.ambient_k for value in self.metal_k)
        self.largest_residual_j = max(self.largest_residual_j, abs(self._energy_residual(*self._storage())))
        return cell_inlet

    def _energy_residual(self, water_j: float, metal_j: float) -> float:
        return self.energy_in - self.energy_out - self.ambient_energy - water_j - metal_j

    def sample(self) -> KITOutletMixerState:
        water_j, metal_j = self._storage()
        return KITOutletMixerState(tuple(self.isobar.temperature_at_enthalpy(value) for value in self.water_h),
                                   tuple(self.metal_k), self.energy_in, self.energy_out, water_j, metal_j,
                                   self.ambient_energy, self._energy_residual(water_j, metal_j))
