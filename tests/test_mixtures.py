"""Mixtures of real fluids: derivatives, thermodynamic identities, CoolProp, phase boundaries, and what is refused.

The measured densities are in ``validation/lng_density``; none of them is used here.
"""

from __future__ import annotations

import math
import random

import pytest

from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.thermodynamics.real_fluids import mixtures as mx
from rocket_propulsion.thermodynamics.real_fluids import reference_fluid

GAS = {"methane": 0.90, "ethane": 0.06, "propane": 0.02, "nitrogen": 0.02}
BLENDS = (GAS, {"methane": 0.5, "nitrogen": 0.5}, {"nitrogen": 0.05, "oxygen": 0.95}, {"ethane": 0.4, "propane": 0.6}, {"methane": 0.7, "propane": 0.3})
STATES = ((120.0, 5.0e6), (150.0, 2.0e7), (290.0, 1.0e6), (280.0, 5.0e7))


@pytest.mark.parametrize("name", ["methane", "nitrogen", "oxygen"])
def test_one_component_is_the_pure_fluid(name: str) -> None:
    fluid, mixture = reference_fluid(name), mx.FluidMixture({name: 1.0})
    for temperature, pressure in STATES:
        pure, mixed = fluid.state_tp(temperature, pressure), mixture.state_tp(temperature, pressure)
        # The equations of the pure fluids use their own gas constants, which differ by a few millionths.
        for field in ("density_kg_m3", "cp_j_kg_k", "cv_j_kg_k", "speed_of_sound_m_s"):
            assert math.isclose(getattr(mixed, field), getattr(pure, field), rel_tol=3e-5), field


@pytest.mark.parametrize("name", ["ethane", "propane"])
def test_components_that_only_mixtures_use_against_coolprop(name: str) -> None:
    state = pytest.importorskip("CoolProp").AbstractState("HEOS", name.capitalize())
    import CoolProp
    fluid = mx.mixture_component(name)
    for temperature, pressure in ((110.0, 1.0e5), (250.0, 3.0e6), (400.0, 1.0e6), (320.0, 2.0e7)):
        found = fluid.state_tp(temperature, pressure)
        state.update(CoolProp.PT_INPUTS, pressure, temperature)
        assert math.isclose(found.density_kg_m3, state.rhomass(), rel_tol=1e-9)
        assert math.isclose(found.speed_of_sound_m_s, state.speed_sound(), rel_tol=1e-8)
        assert math.isclose(found.cp_j_kg_k, state.cpmass(), rel_tol=1e-8)
    line = fluid.saturation_t(200.0)
    state.update(CoolProp.QT_INPUTS, 0.0, 200.0)
    assert math.isclose(line.pressure_pa, state.p(), rel_tol=1e-6)


@pytest.mark.ykn_claim("rpl.fluid_mixture#coolprop", kind="independent_numerical_test", scope={"case": {"set": ["states of four blends"]}},
                       oracle={"kind": "independent_implementation", "revision": "CoolProp, HEOS mixtures", "shared_dependencies": []})
@pytest.mark.parametrize("blend", BLENDS)
def test_states_against_coolprop(blend: dict[str, float]) -> None:
    coolprop = pytest.importorskip("CoolProp")
    state = coolprop.AbstractState("HEOS", "&".join(name.capitalize() for name in blend))
    state.set_mole_fractions(list(blend.values()))
    # CoolProp takes the gas constant of 2018 for mixtures; that of the model is larger by 1.13e-6.
    mixture = mx.FluidMixture(blend)
    for temperature, pressure in STATES:
        found = mixture.state_tp(temperature, pressure)
        state.specify_phase(coolprop.iphase_liquid if found.density_kg_m3 > 200.0 else coolprop.iphase_gas)
        state.update(coolprop.DmolarT_INPUTS, found.density_kg_m3 / found.molar_mass_kg_mol, temperature)
        assert math.isclose(found.molar_mass_kg_mol, state.molar_mass(), rel_tol=1e-7)
        assert math.isclose(found.pressure_pa, state.p(), rel_tol=1e-4) and math.isclose(found.pressure_pa, pressure, rel_tol=1e-10)
        assert math.isclose(found.cp_j_kg_k, state.cpmass(), rel_tol=1e-5) and math.isclose(found.speed_of_sound_m_s, state.speed_sound(), rel_tol=5e-6)
        for k, name in enumerate(blend):
            assert math.isclose(found.fugacity_coefficients[name], state.fugacity_coefficient(k), rel_tol=1e-4)


@pytest.mark.ykn_claim("rpl.fluid_mixture#coolprop", kind="independent_numerical_test", scope={"case": {"set": ["bubble and dew points of four blends"]}},
                       oracle={"kind": "independent_implementation", "revision": "CoolProp, HEOS mixtures", "shared_dependencies": []})
@pytest.mark.parametrize(("blend", "temperatures"), [(GAS, (110.0, 150.0)), (BLENDS[1], (100.0, 130.0)), (BLENDS[2], (90.0, 120.0)), (BLENDS[3], (200.0, 280.0))])
def test_phase_boundaries_against_coolprop(blend: dict[str, float], temperatures: tuple[float, float]) -> None:
    coolprop = pytest.importorskip("CoolProp")
    state = coolprop.AbstractState("HEOS", "&".join(name.capitalize() for name in blend))
    state.set_mole_fractions(list(blend.values()))
    mixture = mx.FluidMixture(blend)
    for temperature in temperatures:
        for quality, found in ((0.0, mixture.bubble_point(temperature)), (1.0, mixture.dew_point(temperature))):
            state.update(coolprop.QT_INPUTS, quality, temperature)
            assert math.isclose(found.pressure_pa, state.p(), rel_tol=1e-5), (temperature, quality)
            assert math.isclose(found.liquid_density_kg_m3 if quality == 0.0 else found.vapor_density_kg_m3, state.rhomass(), rel_tol=1e-5)


@pytest.mark.parametrize("blend", BLENDS)
def test_derivatives_by_differences(blend: dict[str, float]) -> None:
    """Pressure slope, energy and the fugacities follow from one function; differences of that function know nothing of the formulas."""
    mixture = mx.FluidMixture(blend)
    own, temperature, density = mixture._own, 170.0, 1.6 * mixture._own.rho
    slope = own.pressure(temperature, density)[1]
    step = 1e-5 * density
    assert math.isclose(slope, (own.pressure(temperature, density + step)[0] - own.pressure(temperature, density - step)[0]) / (2.0 * step), rel_tol=1e-7)
    tau, delta = own.t / temperature, density / own.rho
    here = own.residual(tau, delta)
    h = 1e-5
    up, down = own.residual(tau + h, delta), own.residual(tau - h, delta)
    assert math.isclose(here[3], (up[0] - down[0]) / (2.0 * h), rel_tol=1e-8, abs_tol=1e-9)
    assert math.isclose(here[4], (up[3] - down[3]) / (2.0 * h), rel_tol=1e-7, abs_tol=1e-8)
    assert math.isclose(here[5], (up[1] - down[1]) / (2.0 * h), rel_tol=1e-7, abs_tol=1e-8)
    # n ar(T, V, n) differentiated by the amount of one component, in a volume of 1/density.
    amounts = list(mixture.x)

    def whole(n: list[float]) -> float:
        total = math.fsum(n)
        blended = mx._Composition(mixture, [value / total for value in n])
        return total * blended.residual(blended.t / temperature, density * total / blended.rho)[0]

    escaping = own.escaping(temperature, density)
    for k in range(len(amounts)):
        more, less = list(amounts), list(amounts)
        more[k] += 1e-6
        less[k] -= 1e-6
        assert math.isclose(escaping[k] - math.log(density), (whole(more) - whole(less)) / 2e-6, rel_tol=1e-6, abs_tol=1e-6), mixture.names[k]


def test_enthalpy_entropy_and_heat_capacity_fit_together() -> None:
    mixture = mx.FluidMixture(GAS)
    for temperature, pressure in STATES:
        here = mixture.state_tp(temperature, pressure)
        warm, cold = mixture.state_tp(temperature + 0.01, pressure), mixture.state_tp(temperature - 0.01, pressure)
        assert math.isclose((warm.enthalpy_j_kg - cold.enthalpy_j_kg) / 0.02, here.cp_j_kg_k, rel_tol=1e-6)
        assert math.isclose((warm.entropy_j_kg_k - cold.entropy_j_kg_k) / 0.02, here.cp_j_kg_k / temperature, rel_tol=1e-6)
        high, low = mixture.state_tp(temperature, 1.0001 * pressure), mixture.state_tp(temperature, 0.9999 * pressure)
        volume_slope = (1.0 / warm.density_kg_m3 - 1.0 / cold.density_kg_m3) / 0.02
        assert math.isclose((high.entropy_j_kg_k - low.entropy_j_kg_k) / (2e-4 * pressure), -volume_slope, rel_tol=1e-5)


@pytest.mark.ykn_claim("rpl.fluid_mixture#split", scope={"case": {"set": ["four blends between bubble and dew point"]}},
                       oracle={"kind": "hand_derivation", "revision": "balance of each component, equal fugacities"})
@pytest.mark.parametrize("blend", BLENDS)
def test_split_conserves_every_component_and_meets_the_boundaries(blend: dict[str, float]) -> None:
    mixture = mx.FluidMixture(blend)
    temperature = 250.0 if "methane" not in blend and "oxygen" not in blend else 125.0
    bubble, dew = mixture.bubble_point(temperature), mixture.dew_point(temperature)
    assert dew.pressure_pa < bubble.pressure_pa and dew.vapor_fraction == 1.0 and bubble.vapor_fraction == 0.0
    last = 1.0
    for share in (0.02, 0.3, 0.7, 0.98):
        pressure = dew.pressure_pa ** (1.0 - share) * bubble.pressure_pa ** share
        found = mixture.flash(temperature, pressure)
        assert 0.0 < found.vapor_fraction < last
        last = found.vapor_fraction
        for name, value in blend.items():
            assert math.isclose((1.0 - last) * found.liquid[name] + last * found.vapor[name], value, rel_tol=1e-10)
        liquid, vapor = mx.FluidMixture(found.liquid).state_tp(temperature, pressure, phase="liquid"), mx.FluidMixture(found.vapor).state_tp(temperature, pressure, phase="vapor")
        for name in blend:
            assert math.isclose(found.liquid[name] * liquid.fugacity_coefficients[name], found.vapor[name] * vapor.fugacity_coefficients[name], rel_tol=2e-6)
        with pytest.raises(DomainError) as caught:
            mixture.state_tp(temperature, pressure)
        assert caught.value.code == "two_phase"
    for pressure in (0.9 * dew.pressure_pa, 1.05 * bubble.pressure_pa):
        with pytest.raises(DomainError) as caught:
            mixture.flash(temperature, pressure)
        assert caught.value.code == "one_phase"
        assert mixture.state_tp(temperature, pressure).phase == ("vapor" if pressure < dew.pressure_pa else "liquid")


def test_random_blends_conserve_and_order() -> None:
    draw = random.Random(9)
    for _ in range(12):
        parts = [draw.random() for _ in range(3)]
        rest = 0.4 * draw.random()
        blend = {"methane": 1.0 - rest, **{name: rest * part / math.fsum(parts) for name, part in zip(("ethane", "propane", "nitrogen"), parts, strict=True)}}
        mixture = mx.FluidMixture(blend)
        bubble, dew = mixture.bubble_point(130.0), mixture.dew_point(130.0)
        assert dew.pressure_pa < bubble.pressure_pa
        assert bubble.vapor["nitrogen"] > blend["nitrogen"] and bubble.vapor["propane"] < blend["propane"]
        assert math.isclose(math.fsum(bubble.vapor.values()), 1.0, rel_tol=1e-12)


def test_what_is_refused() -> None:
    for wrong in ({"methane": 0.5}, {"methane": 1.2, "ethane": -0.2}, {}, {"methane": math.nan}):
        with pytest.raises(DomainError):
            mx.FluidMixture(wrong)
    with pytest.raises(InputError):
        mx.FluidMixture({"water": 1.0})
    with pytest.raises(InputError):
        mx.mixture_component("water")
    mixture = mx.FluidMixture(GAS)
    for temperature, pressure in ((50.0, 1e6), (700.0, 1e6), (120.0, 0.0), (120.0, 1e12), (math.inf, 1e6)):
        with pytest.raises(DomainError):
            mixture.state_tp(temperature, pressure)
    with pytest.raises(InputError):
        mixture.state_tp(120.0, 1e6, phase="solid")  # type: ignore[arg-type]
    with pytest.raises(DomainError) as caught:
        mixture.state_tp(120.0, 5e6, phase="vapor")
    assert caught.value.code == "no_such_phase"
