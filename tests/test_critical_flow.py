"""Critical flow of a boiling propellant: limits, slopes, an independent program, and what must not be accepted.

The measurements are in ``validation/cryogenic_choked_flow``; none of them is used here.
"""

from __future__ import annotations

from math import inf, isclose, sqrt

import pytest

from rocket_propulsion.core.errors import DomainError
from rocket_propulsion.thermodynamics import critical_flow as cf
from rocket_propulsion.thermodynamics.real_fluids import helmholtz, reference_fluid

FLUIDS = ("nitrogen", "oxygen", "methane", "parahydrogen")


def _states(name: str) -> list[tuple[float, float]]:
    """Inlets of every kind: cold liquid, liquid near saturation, liquid near the critical point, dense gas, gas."""
    model = reference_fluid(name).model
    tc, pc = model.t_crit_k, model.p_crit_pa
    states = [(0.65 * tc, 0.9 * pc), (0.8 * tc, 0.45 * pc), (0.93 * tc, 0.75 * pc), (0.97 * tc, 1.4 * pc), (1.03 * tc, 1.2 * pc), (1.05 * tc, 2.0 * pc),
              (1.3 * tc, 1.5 * pc), (1.6 * tc, 0.3 * pc)]
    return states


@pytest.mark.ykn_claim("rpl.propellant_critical_flow#largest_flux", kind="independent_numerical_test", scope={"case": {"set": ["eight inlets of each of four fluids"]}},
                       oracle={"kind": "independent_implementation", "revision": "CoolProp, largest flux by golden section", "shared_dependencies": []})
@pytest.mark.parametrize("name", FLUIDS)
def test_equilibrium_flow_is_the_largest_flux_of_the_isentrope(name: str) -> None:
    """The condition ``G^2 = -1/(dv/dp)_s`` and the largest flux over the pressure are the same thing; the second is calculated by CoolProp."""
    coolprop = pytest.importorskip("CoolProp")
    state = coolprop.AbstractState("HEOS", {"nitrogen": "Nitrogen", "oxygen": "Oxygen", "methane": "Methane", "parahydrogen": "ParaHydrogen"}[name])
    fluid = reference_fluid(name)
    for temperature, pressure in _states(name):
        found = cf.critical_flow(fluid, temperature_k=temperature, pressure_pa=pressure).equilibrium
        state.update(coolprop.PT_INPUTS, pressure, temperature)
        entropy, enthalpy = state.smass(), state.hmass()

        def flux(at: float, entropy: float = entropy, enthalpy: float = enthalpy) -> float:
            state.update(coolprop.PSmass_INPUTS, at, entropy)
            return state.rhomass() * sqrt(max(2.0 * (enthalpy - state.hmass()), 0.0))

        low, high, golden = 0.5 * found.pressure_pa, min(1.5 * found.pressure_pa, pressure), 0.5 * (sqrt(5.0) - 1.0)
        for _ in range(60):
            left, right = high - golden * (high - low), low + golden * (high - low)
            if flux(left) < flux(right):
                low = left
            else:
                high = right
        assert isclose(found.mass_flux_kg_m2_s, flux(0.5 * (low + high)), rel_tol=3e-6), (temperature, pressure)
        assert isclose(found.pressure_pa, 0.5 * (low + high), rel_tol=1e-4)


@pytest.mark.ykn_claim("rpl.propellant_critical_flow#equations", scope={"case": {"set": ["nitrogen at 1 kPa"]}},
                       oracle={"kind": "exact_solution", "revision": "choked flow of a perfect gas"})
def test_gas_at_low_pressure_flows_like_a_perfect_gas() -> None:
    """At 1 kPa nitrogen of 300 K is a perfect gas with a heat capacity ratio of 1.4 to one part in ten thousand."""
    fluid = reference_fluid("nitrogen")
    found = cf.critical_flow(fluid, temperature_k=300.0, pressure_pa=1.0e3)
    ratio, gas = 1.4, fluid.model.gas_constant_j_mol_k / fluid.model.molar_mass_kg_mol
    expected = 1.0e3 * sqrt(ratio / (gas * 300.0)) * (2.0 / (ratio + 1.0)) ** ((ratio + 1.0) / (2.0 * (ratio - 1.0)))
    assert isclose(found.equilibrium.mass_flux_kg_m2_s, expected, rel_tol=1e-4)
    assert isclose(found.equilibrium.pressure_pa / 1.0e3, (2.0 / 2.4) ** 3.5, rel_tol=1e-4)
    assert found.delayed_boiling is None and found.recommended == "equilibrium" and found.best is found.equilibrium


@pytest.mark.parametrize("name", FLUIDS)
def test_slopes_along_the_saturation_line_against_differences(name: str) -> None:
    fluid = reference_fluid(name)
    temperature = 0.85 * fluid.model.t_crit_k
    line = fluid.saturation_t(temperature)
    entropy = 0.7 * line.liquid.entropy_j_kg_k + 0.3 * line.vapor.entropy_j_kg_k
    here = cf._mixture(fluid, temperature, entropy)
    step = 1e-4 * temperature
    low, high = cf._mixture(fluid, temperature - step, entropy), cf._mixture(fluid, temperature + step, entropy)
    rise = high.pressure - low.pressure
    assert isclose(here.compressibility, -(high.volume - low.volume) / rise, rel_tol=1e-6)
    assert isclose(here.liquid_entropy_slope, (high.liquid.entropy_j_kg_k - low.liquid.entropy_j_kg_k) / rise, rel_tol=1e-6)
    # At constant entropy the enthalpy changes by v dp.
    assert isclose((high.enthalpy - low.enthalpy) / rise, here.volume, rel_tol=1e-6)


@pytest.mark.ykn_claim("rpl.propellant_critical_flow#equations", scope={"case": {"set": ["cold liquids of four fluids"]}},
                       oracle={"kind": "hand_derivation", "revision": "Eqs. (A11) to (A22) of NASA TP-1484"})
@pytest.mark.parametrize("name", FLUIDS)
def test_delayed_boiling_solves_its_two_equations(name: str) -> None:
    """Momentum of a liquid without vapor, and the flux of Eq. (A22), written out again from the state at the throat pressure."""
    fluid = reference_fluid(name)
    for temperature, pressure in _states(name)[:4]:
        found = cf.critical_flow(fluid, temperature_k=temperature, pressure_pa=pressure)
        point = found.delayed_boiling
        assert point is not None and found.recommended == "delayed_boiling" and found.best is point and found.saturation_pressure_pa is not None
        start = fluid.saturation_p(found.saturation_pressure_pa)
        volume = 1.0 / start.liquid.density_kg_m3
        momentum = 2.0 * (found.enthalpy_j_kg - start.liquid.enthalpy_j_kg + volume * (found.saturation_pressure_pa - point.pressure_pa))
        assert isclose((point.mass_flux_kg_m2_s * volume) ** 2, momentum, rel_tol=1e-6)
        throat, step = fluid.saturation_p(point.pressure_pa), 1e-4 * point.pressure_pa
        slope = (fluid.saturation_p(point.pressure_pa + step).liquid.entropy_j_kg_k
                 - fluid.saturation_p(point.pressure_pa - step).liquid.entropy_j_kg_k) / (2.0 * step)
        quality = (found.entropy_j_kg_k - throat.liquid.entropy_j_kg_k) / (throat.vapor.entropy_j_kg_k - throat.liquid.entropy_j_kg_k)
        assert isclose(point.vapor_quality, quality, rel_tol=1e-6)
        rate = min(quality / 0.14, 1.0) * (1.0 / throat.vapor.density_kg_m3 - volume) * slope
        assert isclose(point.mass_flux_kg_m2_s ** 2, (start.vapor.entropy_j_kg_k - start.liquid.entropy_j_kg_k) / rate, rel_tol=1e-4)


@pytest.mark.parametrize("name", FLUIDS)
def test_order_of_the_limits(name: str) -> None:
    """Boiling at once gives the smaller flow, and no liquid flows faster than one that never boils."""
    fluid = reference_fluid(name)
    for temperature, pressure in _states(name)[:4]:
        found = cf.critical_flow(fluid, temperature_k=temperature, pressure_pa=pressure)
        assert found.delayed_boiling is not None
        slow, fast = found.equilibrium, found.delayed_boiling
        assert slow.mass_flux_kg_m2_s <= fast.mass_flux_kg_m2_s * (1.0 + 1e-9)
        assert fast.mass_flux_kg_m2_s < sqrt(2.0 * found.density_kg_m3 * pressure)
        for point in (slow, fast):
            assert 0.0 < point.pressure_pa < pressure and point.temperature_k < temperature and 0.0 <= point.vapor_quality < 1.0


@pytest.mark.parametrize("name", FLUIDS)
def test_flow_grows_with_pressure_and_falls_with_temperature(name: str) -> None:
    fluid = reference_fluid(name)
    tc, pc = fluid.model.t_crit_k, fluid.model.p_crit_pa
    by_pressure = [cf.critical_flow(fluid, temperature_k=0.9 * tc, pressure_pa=share * pc).best.mass_flux_kg_m2_s for share in (0.6, 0.8, 1.1, 1.6)]
    by_temperature = [cf.critical_flow(fluid, temperature_k=share * tc, pressure_pa=1.2 * pc).best.mass_flux_kg_m2_s
                      for share in (0.7, 0.8, 0.9, 0.98, 1.02, 1.1, 1.3)]
    assert by_pressure == sorted(by_pressure) and by_temperature == sorted(by_temperature, reverse=True)


def test_inlets_on_both_sides_of_the_critical_entropy_join() -> None:
    """Just above and below the entropy of the critical point the calculated flow is the same."""
    fluid = reference_fluid("nitrogen")
    critical = fluid.saturation_t(0.9999 * fluid.model.t_crit_k)
    middle = 0.5 * (critical.liquid.entropy_j_kg_k + critical.vapor.entropy_j_kg_k)
    pressure, low, high = 4.0e6, 127.0, 135.0
    for _ in range(60):
        temperature = 0.5 * (low + high)
        low, high = (temperature, high) if fluid.state_tp(temperature, pressure).entropy_j_kg_k < middle else (low, temperature)
    sides = [cf.critical_flow(fluid, temperature_k=temperature + shift, pressure_pa=pressure) for shift in (-0.01, 0.01)]
    assert {side.saturation_side for side in sides} == {"liquid", "vapor"}
    assert isclose(sides[0].equilibrium.mass_flux_kg_m2_s, sides[1].equilibrium.mass_flux_kg_m2_s, rel_tol=5e-3)


def test_close_to_saturation_the_two_limits_part_and_the_result_says_so() -> None:
    fluid = reference_fluid("nitrogen")
    near = cf.critical_flow(fluid, temperature_k=100.0, pressure_pa=1.001 * fluid.saturation_t(100.0).pressure_pa)
    far = cf.critical_flow(fluid, temperature_k=100.0, pressure_pa=5.0e6)
    assert "close_to_saturation" in [warning.code for warning in near.warnings] and "close_to_saturation" not in [warning.code for warning in far.warnings]
    assert near.delayed_boiling is not None and near.delayed_boiling.mass_flux_kg_m2_s > 1.5 * near.equilibrium.mass_flux_kg_m2_s
    assert far.delayed_boiling is not None and isclose(far.delayed_boiling.mass_flux_kg_m2_s, far.equilibrium.mass_flux_kg_m2_s, rel_tol=2e-3)
    assert near.equilibrium.place == "two_phase" and far.equilibrium.place == "first_bubble"


def test_what_is_refused() -> None:
    fluid = reference_fluid("nitrogen")
    for wrong in ({"temperature_k": 0.0}, {"temperature_k": inf}, {"pressure_pa": -1.0}, {"pressure_pa": 1e300}):
        with pytest.raises(DomainError):
            cf.critical_flow(fluid, **{"temperature_k": 100.0, "pressure_pa": 3.0e6, **wrong})
    with pytest.raises(DomainError) as caught:
        cf.critical_flow("nitrogen", temperature_k=100.0, pressure_pa=3.0e6)  # type: ignore[arg-type]
    assert caught.value.field == "fluid"
    with pytest.raises(DomainError):
        cf.critical_flow(fluid, temperature_k=100.0, pressure_pa=fluid.saturation_t(100.0).pressure_pa)
    # A liquid just above its triple point has a vapor pressure that no expansion of this kind reaches with a flow of vapor.
    with pytest.raises(DomainError):
        cf.critical_flow(fluid, temperature_k=63.2, pressure_pa=5.0e6)


class _Scanned(helmholtz.RealFluid):
    """Saturation from the search over the whole isotherm, as before the start from the ancillary equations."""

    __slots__ = ()

    def _near_ancillaries(self, temperature: float, tau: float, pressure: float) -> None:
        return None


@pytest.mark.parametrize("name", FLUIDS)
def test_saturation_from_the_ancillary_equations_is_that_of_the_search(name: str) -> None:
    model = reference_fluid(name).model
    quick, slow = helmholtz.RealFluid(model), _Scanned(model)
    for share in (0.0, 0.03, 0.2, 0.5, 0.8, 0.95, 0.99, 0.999):
        temperature = model.t_min_k + share * (model.t_crit_k - model.t_min_k)
        one, other = quick.saturation_t(temperature), slow.saturation_t(temperature)
        assert isclose(one.pressure_pa, other.pressure_pa, rel_tol=1e-11)
        assert isclose(one.liquid.density_kg_m3, other.liquid.density_kg_m3, rel_tol=1e-9)
        assert isclose(one.vapor.density_kg_m3, other.vapor.density_kg_m3, rel_tol=1e-9)


def test_saturation_does_not_depend_on_what_was_asked_before() -> None:
    model = reference_fluid("methane").model
    fresh, used = helmholtz.RealFluid(model), helmholtz.RealFluid(model)
    for temperature in (180.0, 100.0, 150.1, 149.9):
        used.saturation_t(temperature)
    assert fresh.saturation_t(150.0) == used.saturation_t(150.0)
