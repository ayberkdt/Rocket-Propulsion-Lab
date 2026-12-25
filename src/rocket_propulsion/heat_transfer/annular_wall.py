"""Steady radial and circumferential conduction for a sector-heated tube wall."""

from __future__ import annotations

import cmath
from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from itertools import pairwise
from math import cos, cosh, exp, fsum, isfinite, log1p, pi, radians, sin, sinh

from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.core.validation import integer, numeric_range_guard, real


@dataclass(frozen=True, slots=True)
class AnnularWallMean:
    heat_flux_into_fluid_w_m2: float
    inner_temperature_k: float
    outer_temperature_k: float
    ambient_heat_loss_w_per_m: float
    conductivity_w_m_k: float
    conductivity_inside_measured_range: bool


@dataclass(frozen=True, slots=True)
class AnnularWallPoint:
    angle_deg: float
    depth_from_inner_surface_m: float
    temperature_k: float


@dataclass(frozen=True, slots=True)
class AnnularWallObservation:
    inner_surfaces_k: tuple[float, ...]
    inner_heat_fluxes_w_m2: tuple[float, ...]


@dataclass(frozen=True, slots=True)
class AnnularWallFrequencyResponse:
    heat_flux_into_wall_per_inner_temperature_w_m2_k: complex
    sample_temperature_per_inner_temperature: complex


@numeric_range_guard("frequency_hz")
def annular_wall_frequency_response(
    inner_radius_m: float, thickness_m: float, conductivity_w_m_k: float, volumetric_heat_capacity_j_m3_k: float,
    frequency_hz: float, *, sample_depth_m: float, angular_order: int = 0,
    axial_wavenumber_rad_m: float = 0.0, outside_heat_transfer_w_m2_k: float = 0.0, radial_cells: int = 128,
) -> AnnularWallFrequencyResponse:
    """Linearized response to an imposed inner-surface temperature mode.

    Amplitudes use exp(i*omega*t). The outer surface exchanges heat with a
    fixed environment through the specified coefficient. The default models
    a fixed outer heat flux, with zero perturbation about its mean. Positive
    inner flux enters the wall. Sample depth is measured from the bore.
    """
    radius = real(inner_radius_m, "inner_radius_m")
    thickness = real(thickness_m, "thickness_m")
    conductivity = real(conductivity_w_m_k, "conductivity_w_m_k")
    heat_capacity = real(volumetric_heat_capacity_j_m3_k, "volumetric_heat_capacity_j_m3_k")
    frequency = real(frequency_hz, "frequency_hz")
    depth = real(sample_depth_m, "sample_depth_m")
    order = integer(angular_order, "angular_order")
    axial = real(axial_wavenumber_rad_m, "axial_wavenumber_rad_m")
    exterior = real(outside_heat_transfer_w_m2_k, "outside_heat_transfer_w_m2_k")
    cells = integer(radial_cells, "radial_cells")
    if min(radius, thickness, conductivity, heat_capacity) <= 0.0:
        raise InputError("Use positive wall dimensions, conductivity and volumetric heat capacity.")
    if not 0.0 <= depth <= thickness or min(frequency, order, axial, exterior) < 0 or not 2 <= cells <= 4096:
        raise InputError("Use an in-wall sample, nonnegative mode and boundary inputs, and 2–4096 radial cells.")

    wall_span = log1p(thickness / radius)
    sample = log1p(depth / radius)
    admittance = complex((radius + thickness) * exterior)
    if not (isfinite(wall_span) and cmath.isfinite(admittance)):
        raise DomainError("The outer wall condition is outside the numerical range.", code="numeric_range")
    if frequency == order == axial == 0:
        inner = admittance / (1.0 + wall_span * admittance / conductivity)
        return AnnularWallFrequencyResponse(inner / radius, 1.0 - sample * inner / conductivity)

    rate = complex(axial**2, 2.0 * pi * frequency * heat_capacity / conductivity)
    faces = sorted({i * wall_span / cells for i in range(cells)} | {sample, wall_span})
    amplitude = 1.0 + 0j
    for left, right in reversed(tuple(pairwise(faces))):
        # In log radius the flux variable is -k dT/dlog(r), continuous
        # across rings. Constant coefficients within each ring give an
        # exact two-point transfer with the midpoint value of r squared.
        decay = cmath.sqrt(order**2 + rate * radius**2 * exp(left + right))
        characteristic = conductivity * decay
        span = decay * (right - left)
        load = admittance / characteristic
        if left < sample:
            forward = cmath.exp(-span)
            amplitude *= 2.0 * forward / ((1.0 + load) + (1.0 - load) * forward**2)
        reflection = cmath.tanh(span)
        admittance = (admittance + characteristic * reflection) / (1.0 + load * reflection)
    inner = admittance / radius
    if not (cmath.isfinite(inner) and cmath.isfinite(amplitude)):
        raise DomainError("The wall frequency response is outside the numerical range.", code="numeric_range")
    return AnnularWallFrequencyResponse(inner, amplitude)


@dataclass(frozen=True, slots=True)
class LinearWallConductivity:
    intercept_w_m_k: float
    slope_w_m_k2: float
    measured_temperature_bounds_k: tuple[float, float]

    def __post_init__(self) -> None:
        lo, hi = (real(value, "measured_temperature_bounds_k") for value in self.measured_temperature_bounds_k)
        intercept = real(self.intercept_w_m_k, "intercept_w_m_k")
        slope = real(self.slope_w_m_k2, "slope_w_m_k2")
        if not 0.0 < lo < hi or min(intercept + lo * slope, intercept + hi * slope) <= 0.0:
            raise InputError("The conductivity curve must be positive over its ordered temperature bounds.")

    def at_temperature(self, temperature_k: float) -> tuple[float, bool]:
        lo, hi = self.measured_temperature_bounds_k
        clipped = max(lo, min(temperature_k, hi))
        return self.intercept_w_m_k + self.slope_w_m_k2 * clipped, lo <= temperature_k <= hi


@dataclass(frozen=True, slots=True)
class SectorHeatedWall:
    """Heat rates on equal angular sectors, per area of the inner reference cylinder.

    The first sector starts at azimuth 0 degrees and the sector index increases
    with azimuth. Ambient conductance is effective at the outer cylinder. The
    mean film is uniform. The optional inner mixing term adds conservative
    circumferential diffusion to the fluid-side thermal boundary. A prescribed
    harmonic film can instead provide the fluid-side response for each
    nonzero mode, starting at order one.
    """

    thickness_m: float
    conductivity_w_m_k: float
    sector_heat_flux_inner_reference_w_m2: tuple[float, ...]
    ambient_temperature_k: float = 293.15
    ambient_heat_transfer_coefficient_w_m2_k: float = 0.0
    conductivity_curve: LinearWallConductivity | None = None
    sector_gap_degrees: float = 0.0
    angular_fluid_mixing_ratio: float = 0.0
    angular_film_coefficients_w_m2_k: tuple[float, ...] | None = None

    def __post_init__(self) -> None:
        for name in ("thickness_m", "conductivity_w_m_k", "ambient_temperature_k",
                     "ambient_heat_transfer_coefficient_w_m2_k"):
            object.__setattr__(self, name, real(getattr(self, name), name))
        if min(self.thickness_m, self.conductivity_w_m_k, self.ambient_temperature_k) <= 0.0:
            raise InputError("Wall thickness, conductivity and ambient temperature must be positive.")
        if self.ambient_heat_transfer_coefficient_w_m2_k < 0.0:
            raise InputError("Ambient heat-transfer coefficient must be nonnegative.", field="ambient_heat_transfer_coefficient_w_m2_k")
        fluxes = tuple(real(flux, "sector_heat_flux_inner_reference_w_m2")
                       for flux in self.sector_heat_flux_inner_reference_w_m2)
        if not 1 <= len(fluxes) <= 72:
            raise InputError("Use between 1 and 72 equal angular heater sectors.")
        object.__setattr__(self, "sector_heat_flux_inner_reference_w_m2", fluxes)
        gap = real(self.sector_gap_degrees, "sector_gap_degrees")
        if not 0.0 <= gap < 360.0 / len(fluxes):
            raise InputError("The gap must be nonnegative and narrower than a sector.", field="sector_gap_degrees")
        object.__setattr__(self, "sector_gap_degrees", gap)
        mixing = real(self.angular_fluid_mixing_ratio, "angular_fluid_mixing_ratio")
        if not 0.0 <= mixing <= 1.0:
            raise InputError("The angular mixing ratio must lie between zero and one.", field="angular_fluid_mixing_ratio")
        object.__setattr__(self, "angular_fluid_mixing_ratio", mixing)
        if self.angular_film_coefficients_w_m2_k is not None:
            field = "angular_film_coefficients_w_m2_k"
            films = tuple(real(value, field) for value in self.angular_film_coefficients_w_m2_k)
            if not films or min(films) <= 0.0 or mixing != 0.0:
                raise InputError("Supply positive harmonic film coefficients with no additional angular mixing.", field=field)
            object.__setattr__(self, "angular_film_coefficients_w_m2_k", films)

    @property
    def mean_applied_flux_w_m2(self) -> float:
        return fsum(self.sector_heat_flux_inner_reference_w_m2) / len(self.sector_heat_flux_inner_reference_w_m2)

    def applied_flux_modes(self, count: int) -> tuple[tuple[float, float], ...]:
        """Integrate each contact arc exactly, preserving the power of every sector.

        The angle between successive sector centers is the nominal sector width.
        A gap removes contact symmetrically at the two edges of each sector.
        """
        return _applied_flux_modes(self.sector_heat_flux_inner_reference_w_m2, self.sector_gap_degrees, count)

    def reduce_uniform_sensor_ring(self, inner_radius_m: float, sensor_depth_m: float,
                                   junction_temperatures_k: Sequence[float], *, modes: int) -> AnnularWallObservation:
        """Reconstruct the inner temperature and flux with known net outer heating.

        Sensors span one full turn at uniform angles starting at zero. This is
        the inverse radial-azimuthal problem of a tube with thermocouples in its wall.
        The supplied net heater flux includes any independently determined loss.
        """
        radius = real(inner_radius_m, "inner_radius_m")
        depth = real(sensor_depth_m, "sensor_depth_m")
        temperatures = tuple(real(value, "junction_temperatures_k") for value in junction_temperatures_k)
        count = len(temperatures)
        modes = integer(modes, "modes")
        if radius <= 0.0 or not 0.0 <= depth <= self.thickness_m or not 0 <= 2 * modes < count:
            raise InputError("Use positive radius, an in-wall sensor depth and more than twice as many sensors as modes.")
        if self.ambient_heat_transfer_coefficient_w_m2_k != 0.0 or self.conductivity_curve is not None:
            raise InputError("Wall observation reduction requires prescribed net outer flux and cross-section conductivity.")
        log_wall = log1p(self.thickness_m / radius)
        log_sensor = log1p(depth / radius)
        conductivity = self.conductivity_w_m_k
        mean_flux = self.mean_applied_flux_w_m2
        angles = tuple(2.0 * pi * i / count for i in range(count))
        inner = [fsum(temperatures) / count - mean_flux * radius * log_sensor / conductivity] * count
        flux = [mean_flux] * count
        for n, (cosine_flux, sine_flux) in enumerate(self.applied_flux_modes(modes), start=1):
            cosines = tuple(cos(n * angle) for angle in angles)
            sines = tuple(sin(n * angle) for angle in angles)
            wall_distance = n * log_wall
            sensor_distance = n * (log_wall - log_sensor)
            radial_conductance = conductivity * n / radius
            for basis, outer_flux in ((cosines, cosine_flux), (sines, sine_flux)):
                sensor_mode = 2.0 / count * fsum(t * b for t, b in zip(temperatures, basis, strict=True))
                # In logarithmic radius, the mode is A cosh(n*x) + B sinh(n*x), with x=0 at the outside.
                b_outer = outer_flux / radial_conductance
                a_outer = (sensor_mode + b_outer * sinh(sensor_distance)) / cosh(sensor_distance)
                inner_mode = a_outer * cosh(wall_distance) - b_outer * sinh(wall_distance)
                inner_flux_mode = radial_conductance * (-a_outer * sinh(wall_distance) + b_outer * cosh(wall_distance))
                for i, value in enumerate(basis):
                    inner[i] += inner_mode * value
                    flux[i] += inner_flux_mode * value
        return AnnularWallObservation(tuple(inner), tuple(flux))

    def mean_state(self, inner_radius_m: float, bulk_temperature_k: float,
                   inner_heat_transfer_coefficient_w_m2_k: float) -> AnnularWallMean:
        radius = real(inner_radius_m, "inner_radius_m")
        bulk = real(bulk_temperature_k, "bulk_temperature_k")
        film = real(inner_heat_transfer_coefficient_w_m2_k, "inner_heat_transfer_coefficient_w_m2_k")
        if min(radius, bulk, film) <= 0.0:
            raise InputError("The inner radius, bulk temperature and inside film coefficient must be positive.")
        outer = radius + self.thickness_m
        outer_film = self.ambient_heat_transfer_coefficient_w_m2_k
        radial_geometry = radius * log1p(self.thickness_m / radius)
        outer_area_ratio = outer / radius
        transfer = (self.mean_applied_flux_w_m2 - outer_film * outer_area_ratio * (bulk - self.ambient_temperature_k))
        conductivity = self.conductivity_w_m_k
        in_range = True
        for _ in range(25):
            system_resistance = 1.0 / film + radial_geometry / conductivity
            flux = transfer / (1.0 + outer_film * outer_area_ratio * system_resistance)
            inner_temperature = bulk + flux / film
            outer_temperature = bulk + flux * system_resistance
            if self.conductivity_curve is None:
                break
            updated, in_range = self.conductivity_curve.at_temperature((inner_temperature + outer_temperature) / 2.0)
            if abs(updated - conductivity) < 1e-9:
                break
            conductivity = updated
        else:
            raise InputError("Wall conductivity iteration did not converge.", field="conductivity_curve")
        return AnnularWallMean(
            heat_flux_into_fluid_w_m2=flux, inner_temperature_k=inner_temperature,
            outer_temperature_k=outer_temperature,
            ambient_heat_loss_w_per_m=2.0 * pi * outer * outer_film * (outer_temperature - self.ambient_temperature_k),
            conductivity_w_m_k=conductivity, conductivity_inside_measured_range=in_range,
        )

    def temperatures_at(
        self, inner_radius_m: float, bulk_temperature_k: float, inner_heat_transfer_coefficient_w_m2_k: float,
        azimuths_deg: Sequence[float], *, depth_from_inner_surface_m: float, harmonics: int = 72,
    ) -> tuple[AnnularWallPoint, ...]:
        """Evaluate the exact radial basis for each Fourier mode of the heater loading."""
        base, angles, modes = self._temperature_spectrum(
            inner_radius_m, bulk_temperature_k, inner_heat_transfer_coefficient_w_m2_k,
            azimuths_deg, depth_from_inner_surface_m, harmonics,
        )
        return tuple(AnnularWallPoint(angle, depth_from_inner_surface_m, base + fsum(
            a * cos(n * radians(angle)) + b * sin(n * radians(angle)) for n, a, b in modes
        )) for angle in angles)

    def inner_heat_fluxes_at(self, inner_radius_m: float, bulk_temperature_k: float,
                             inner_heat_transfer_coefficient_w_m2_k: float, azimuths_deg: Sequence[float],
                             *, harmonics: int = 72) -> tuple[float, ...]:
        mean_wall, angles, modes = self._temperature_spectrum(
            inner_radius_m, bulk_temperature_k, inner_heat_transfer_coefficient_w_m2_k, azimuths_deg, 0.0, harmonics,
        )
        film = inner_heat_transfer_coefficient_w_m2_k
        mode_films = tuple((n, self._angular_film(film, n), a, b) for n, a, b in modes)
        return tuple(film * (mean_wall - bulk_temperature_k) + fsum(
            coefficient * (a * cos(n * radians(angle)) + b * sin(n * radians(angle)))
            for n, coefficient, a, b in mode_films
        ) for angle in angles)

    def _angular_film(self, mean_film: float, order: int) -> float:
        films = self.angular_film_coefficients_w_m2_k
        return mean_film * (1.0 + self.angular_fluid_mixing_ratio * order**2) if films is None else films[order - 1]

    def _temperature_spectrum(
        self, inner_radius_m: float, bulk_temperature_k: float, inner_heat_transfer_coefficient_w_m2_k: float,
        azimuths_deg: Sequence[float], depth_from_inner_surface_m: float, harmonics: int,
    ) -> tuple[float, tuple[float, ...], list[tuple[int, float, float]]]:
        averaged = self.mean_state(inner_radius_m, bulk_temperature_k, inner_heat_transfer_coefficient_w_m2_k)
        depth = real(depth_from_inner_surface_m, "depth_from_inner_surface_m")
        count = integer(harmonics, "harmonics")
        if not 0.0 <= depth <= self.thickness_m or not 8 <= count <= 256:
            raise InputError("Temperature sample depth must be inside the wall. Use 8 to 256 harmonics.")
        if self.angular_film_coefficients_w_m2_k is not None and len(self.angular_film_coefficients_w_m2_k) < count:
            raise InputError("Supply a film coefficient for every requested harmonic.", field="angular_film_coefficients_w_m2_k")
        angles = tuple(real(angle, "azimuths_deg") % 360.0 for angle in azimuths_deg)
        radius = inner_radius_m
        outer_radius = radius + self.thickness_m
        conductivity = averaged.conductivity_w_m_k
        log_wall = log1p(self.thickness_m / radius)
        log_depth = log1p(depth / radius)
        base = averaged.inner_temperature_k + averaged.heat_flux_into_fluid_w_m2 * radius * log_depth / conductivity

        fluxes = self.sector_heat_flux_inner_reference_w_m2
        if (self.sector_gap_degrees == 0.0 and all(flux == fluxes[0] for flux in fluxes)) or not any(fluxes):
            return base, angles, []
        coefficients: list[tuple[int, float, float]] = []
        for n, (cosine_flux, sine_flux) in enumerate(self.applied_flux_modes(count), start=1):
            mode_film = self._angular_film(inner_heat_transfer_coefficient_w_m2_k, n)
            biot = mode_film * radius / (conductivity * n)
            decay = exp(-2.0 * n * log_wall)
            outside_shape = (1.0 + biot) + (1.0 - biot) * decay
            outside_gradient = (1.0 + biot) - (1.0 - biot) * decay
            at_depth = ((1.0 + biot) * exp(n * (log_depth - log_wall))
                        + (1.0 - biot) * exp(-n * (log_depth + log_wall)))
            balance = (conductivity * n / outer_radius * outside_gradient
                       + self.ambient_heat_transfer_coefficient_w_m2_k * outside_shape)
            scale = radius / outer_radius * at_depth / balance
            coefficients.append((n, scale * cosine_flux, scale * sine_flux))

        return base, angles, coefficients


@lru_cache(maxsize=128)
def _applied_flux_modes(fluxes: tuple[float, ...], gap_degrees: float,
                        count: int) -> tuple[tuple[float, float], ...]:
    span = 2.0 * pi / len(fluxes)
    contact = span - radians(gap_degrees)
    centers = tuple((i + 0.5) * span for i in range(len(fluxes)))
    modes = []
    for n in range(1, count + 1):
        scale = 2.0 * sin(0.5 * n * contact) * span / (pi * n * contact)
        modes.append((
            scale * fsum(flux * cos(n * center) for flux, center in zip(fluxes, centers, strict=True)),
            scale * fsum(flux * sin(n * center) for flux, center in zip(fluxes, centers, strict=True)),
        ))
    return tuple(modes)
