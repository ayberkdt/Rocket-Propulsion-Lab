"""Life of a cooled chamber wall: worked examples of the reports, integrals written for the test, and what is refused.

The fired cylinders are in ``validation/cooled_cylinder_life``; none of them is used here.
"""

from __future__ import annotations

import math
from dataclasses import replace

import pytest

from rocket_propulsion.core.errors import DomainError, InputError
from rocket_propulsion.heat_transfer import wall_life as wl

INCH, PSI = 0.0254, 6894.757293168361
#: Strip of the cylinders in the examples of both reports.
STRIP = wl.WallStrip(0.0664 * INCH, 0.05 * INCH, 0.035 * INCH, 547.0 * PSI)
COPPER = [(100.0, 0.0227), (200.0, 0.0164), (1000.0, 0.00826), (10000.0, 0.00445)]
NARLOY = [(10.0, 0.18), (100.0, 0.059), (4000.0, 0.01), (5.0e5, 0.001)]


@pytest.mark.ykn_claim("rpl.wall_life#printed_examples", scope={"case": {"set": ["example of copper"]}},
                       oracle={"kind": "hand_derivation", "revision": "NASA CR-165585, Appendix A, example I"})
def test_copper_example_of_the_report() -> None:
    """Appendix A, example I: bulge 0.000294 in, thinning 0.0001263 in, necking after 103 cycles, thinning would go on for 289, fatigue after 132."""
    found = wl.strip_life(STRIP, thermal_strain_range=9.5e-6 * 780.0, plastic_strain_per_cycle=2.0 * 0.00751, bending_yield_pa=9000.0 * PSI, hardening=0.467, fatigue=COPPER)
    assert math.isclose(found.bulge_per_cycle_m / INCH, 0.000294, rel_tol=2e-3) and math.isclose(found.thinning_per_cycle_m / INCH, 0.0001263, rel_tol=2e-3)
    assert math.isclose(found.critical_thickness_m / INCH, 0.02194, rel_tol=1e-3)
    assert abs(found.cycles_to_necking - 103.0) < 1.0 and abs(found.thinning_stops_after - 289.0) < 1.0 and abs(found.cycles_to_fatigue - 132.0) < 1.0
    assert found.mode == "necking" and found.cycles == found.cycles_to_necking and [item.code for item in found.warnings] == ["life_not_predictive"]


@pytest.mark.ykn_claim("rpl.wall_life#printed_examples", scope={"case": {"set": ["example of NARloy-Z"]}},
                       oracle={"kind": "hand_derivation", "revision": "NASA CR-165585, Appendix A, example II"})
def test_narloy_example_of_the_report() -> None:
    """Example II: necking after 90 cycles, thinning stops after 88, 272 cycles of fatigue if it went on, and 747 more cycles at 2.2416 % if it stops."""
    found = wl.strip_life(STRIP, thermal_strain_range=0.00741, plastic_strain_per_cycle=2.0 * 0.004445, bending_yield_pa=30000.0 * PSI, hardening=0.18, fatigue=NARLOY)
    assert abs(found.cycles_to_necking - 90.0) < 1.0 and abs(found.thinning_stops_after - 88.0) < 1.0 and abs(found.cycles_to_fatigue - 272.0) < 1.0
    assert math.isclose(found.strain_range_last, 0.022416, rel_tol=6e-3)
    # The report adds 88 and 747 and leaves out the damage of the first 88 cycles; here it counts.
    assert 88.0 + 747.0 * 0.90 < found.cycles_if_thinning_stops < 88.0 + 747.0 * 0.97
    assert found.mode == "fatigue" and [item.code for item in found.warnings] == ["life_not_predictive", "rule_jumps_here"]


@pytest.mark.ykn_claim("rpl.wall_life#printed_examples", scope={"case": {"set": ["example with creep"]}},
                       oracle={"kind": "hand_derivation", "revision": "NASA CR-168261, example I"})
def test_creep_example_of_the_second_report() -> None:
    """Example I of NASA CR-168261: 3000 psi, four minutes hot at 1325 F. Bulge 0.00034 in, necking after 49 cycles, creep and fatigue use up the life in the ninth."""
    creep = wl.CreepLaw(6.65, 5.5225e-7, ((0.1, 6.0), (0.8, 4.0), (8.0, 2.5), (100.0, 1.5), (1000.0, 1.0)))
    strip = replace(STRIP, pressure_difference_pa=3000.0 * PSI)
    found = wl.strip_life(strip, thermal_strain_range=9.5e-6 * 865.0, plastic_strain_per_cycle=0.014454, bending_yield_pa=24500.0 * PSI, hardening=0.228, fatigue=NARLOY,
                          hot_time_s=240.0, creep=creep)
    assert math.isclose(found.bulge_per_cycle_m / INCH, 0.0003398, rel_tol=5e-3) and abs(found.cycles_to_necking - 49.0) < 1.0
    assert 8.0 < found.cycles_to_fatigue < 9.0 and found.creep_share > 0.98
    without = wl.strip_life(strip, thermal_strain_range=9.5e-6 * 865.0, plastic_strain_per_cycle=0.014454, bending_yield_pa=24500.0 * PSI, hardening=0.228, fatigue=NARLOY)
    assert without.cycles_to_fatigue > 5.0 * found.cycles_to_fatigue and without.creep_share == 0.0


@pytest.mark.ykn_claim("rpl.wall_life#yield_surface", kind="independent_numerical_test", scope={"case": {"set": ["strip of the first example"]}},
                       oracle={"kind": "independent_implementation", "revision": "integration of curvature and shear along the strip", "shared_dependencies": []})
def test_bulge_against_the_yield_surface_integrated_along_the_strip() -> None:
    """Curvature and shear follow from the normal of ``m + n^2/k = k`` with ``k = sqrt(1 - s^2)``. The formula drops moment and shear beside the tension; here they stay."""
    width, half, strain, strength = STRIP.channel_width_m, 0.5 * STRIP.thickness_m, 0.015, 9000.0 * PSI
    pressure = STRIP.pressure_difference_pa
    steps, slope, deflection = 4000, 0.0, 0.0
    step = 0.5 * width / steps
    for k in range(steps):
        x = (k + 0.5) * step
        moment = abs(pressure * (width * x / 2.0 - x * x / 2.0 - width * width / 12.0)) / (half * half * strength)
        shear = pressure * (0.5 * width - x) / (half * strength)
        reach = math.sqrt(1.0 - shear * shear)
        tension = math.sqrt(reach * (reach - moment))
        # Bending changes its sign in the middle of the half strip, so that its slope vanishes at the rib and at mid span.
        curvature = strain * reach / (tension * half) * (1.0 if x < 0.25 * width else -1.0)
        slope += curvature * step
        deflection += (slope + strain * shear * (tension * tension / (reach * reach) + 1.0) / tension) * step
    found = wl.strip_life(STRIP, thermal_strain_range=0.01, plastic_strain_per_cycle=strain, bending_yield_pa=strength, hardening=0.3, fatigue=COPPER)
    assert math.isclose(found.bulge_per_cycle_m, deflection, rel_tol=0.03)


@pytest.mark.parametrize(("hardening", "smallest"), [(0.18, 0.8), (0.467, 0.7), (0.3, 0.95)])
def test_strain_of_the_thinnest_place(hardening: float, smallest: float) -> None:
    """The force along the strip is constant and the stress grows with the strain to the power ``q``, so the strain follows the thickness to the power ``-1/q``."""
    count = 20000
    thickness = [smallest + (1.1 - smallest) * (k + 0.5) / count for k in range(count)]
    mean = math.fsum(value ** (-1.0 / hardening) for value in thickness) / count
    hoop = 0.01 * smallest ** (-1.0 / hardening) / mean
    expected = 2.0 / math.sqrt(3.0) * math.sqrt(hoop ** 2 + hoop * 0.01 + 1e-4)
    assert math.isclose(wl._strain_of_thinnest_place(0.01, hardening, smallest, 1.1), expected, rel_tol=1e-6)
    assert math.isclose(wl._strain_of_thinnest_place(0.01, hardening, 1.0, 1.0), 0.02, rel_tol=1e-12)


def test_damage_of_equal_cycles_and_of_a_strip_without_pressure() -> None:
    """Without thinning the life is that of the fatigue table at twice the average strain."""
    found = wl.strip_life(replace(STRIP, pressure_difference_pa=0.0), thermal_strain_range=0.00413, plastic_strain_per_cycle=0.0, bending_yield_pa=9000.0 * PSI, hardening=0.467,
                          fatigue=COPPER)
    assert math.isclose(found.cycles_if_thinning_stops, 1000.0, rel_tol=1e-9) and found.mode == "fatigue" and found.cycles_to_necking == math.inf
    small = wl.strip_life(replace(STRIP, pressure_difference_pa=0.0), thermal_strain_range=0.0005, plastic_strain_per_cycle=0.0, bending_yield_pa=9000.0 * PSI, hardening=0.467,
                          fatigue=COPPER)
    assert small.cycles_if_thinning_stops == math.inf


@pytest.mark.parametrize("key", wl.CHAMBER_METALS)
def test_tables_of_the_metals(key: str) -> None:
    metal = wl.chamber_metal(key)
    for table in (metal.yield_strength, metal.ultimate_strength, metal.modulus, metal.expansion):
        assert [t for t, _ in table] == sorted(t for t, _ in table)
    for temperature in (40.0, 130.0, 300.0, 600.0, 800.0):
        assert metal.at("yield_strength", temperature) < metal.at("ultimate_strength", temperature) < 5e8
        assert 7e10 < metal.at("modulus", temperature) < 1.5e11
    assert math.isclose(metal.at("expansion", 294.26), 0.0, abs_tol=1e-6)
    assert [n for n, _ in metal.fatigue] == sorted(n for n, _ in metal.fatigue) and metal.fatigue[0][1] > metal.fatigue[-1][1]
    with pytest.raises(DomainError) as caught:
        metal.at("yield_strength", 950.0)
    assert caught.value.code == "outside_property_table"


def test_hotter_thinner_and_weaker_walls_live_shorter() -> None:
    metal = wl.chamber_metal("ofhc_copper")

    def life(hot: float = 750.0, strip: wl.WallStrip = STRIP, jacket: float = 300.0) -> float:
        return wl.wall_life(strip, metal, hot_side_temperature_k=hot, temperature_drop_k=120.0, jacket_temperature_k=jacket).cycles_to_necking

    assert life(600.0) > life(700.0) > life(800.0)
    assert life(jacket=350.0) > life()
    assert life(strip=replace(STRIP, pressure_difference_pa=2.0 * STRIP.pressure_difference_pa)) < life()
    assert life(strip=replace(STRIP, channel_width_m=1.2 * STRIP.channel_width_m)) < life()


def test_strain_of_a_cycle_from_the_temperatures() -> None:
    """Expansion of the strip less that of the jacket, both between the hot and the cold moment, less the elastic strain of both yields."""
    metal = wl.chamber_metal("narloy_z")
    found = wl.wall_life(STRIP, metal, hot_side_temperature_k=800.0, temperature_drop_k=0.0, jacket_temperature_k=350.0, cold_strip_temperature_k=50.0, cold_jacket_temperature_k=90.0)
    grown = {at: metal.at("expansion", at) for at in (800.0, 350.0, 50.0, 90.0)}
    thermal = grown[800.0] - grown[350.0] - grown[50.0] + grown[90.0]
    strength = 0.5 * (metal.at("yield_strength", 800.0) + metal.at("yield_strength", 130.0))
    modulus = 0.5 * (metal.at("modulus", 800.0) + metal.at("modulus", 50.0))
    assert math.isclose(found.average_strain_range, thermal, rel_tol=1e-12)
    assert math.isclose(found.plastic_strain_per_cycle, 2.0 * (thermal - 2.0 * strength / modulus), rel_tol=1e-12)


def test_the_drop_through_the_strip_adds_the_strain_of_its_bending() -> None:
    """``E (e_hot - e_cold)^2 / (12 (1 - nu)^2 S)`` with the expansions on both sides, here for a drop of 200 K from 800 K."""
    metal = wl.chamber_metal("narloy_z")
    moment = {"jacket_temperature_k": 350.0, "cold_strip_temperature_k": 50.0, "cold_jacket_temperature_k": 90.0}
    found = wl.wall_life(STRIP, metal, hot_side_temperature_k=800.0, temperature_drop_k=200.0, **moment)
    even = wl.wall_life(STRIP, metal, hot_side_temperature_k=700.0, temperature_drop_k=0.0, **moment)
    strength = 0.5 * (metal.at("yield_strength", 700.0) + metal.at("yield_strength", 130.0))
    modulus = 0.5 * (metal.at("modulus", 700.0) + metal.at("modulus", 50.0))
    across = metal.at("expansion", 800.0) - metal.at("expansion", 600.0)
    bending = modulus * across ** 2 / (12.0 * (1.0 - metal.poisson_ratio) ** 2 * strength)
    assert found.average_strain_range == even.average_strain_range
    assert math.isclose(found.plastic_strain_per_cycle - even.plastic_strain_per_cycle, 2.0 * bending, rel_tol=1e-10)


def test_a_stress_outside_the_rupture_table_is_told() -> None:
    """Inside the table of the second report's example nothing is said. A table that starts above the stress of the strip or ends below it is told."""
    rows = ((0.1, 6.0), (0.8, 4.0), (8.0, 2.5), (100.0, 1.5), (1000.0, 1.0))
    strip = replace(STRIP, pressure_difference_pa=3000.0 * PSI)
    for table, told in ((rows, False), (rows[2:], True), (((0.01, 12.0), (0.1, 6.0)), True)):
        found = wl.strip_life(strip, thermal_strain_range=9.5e-6 * 865.0, plastic_strain_per_cycle=0.014454, bending_yield_pa=24500.0 * PSI, hardening=0.228, fatigue=NARLOY,
                              hot_time_s=240.0, creep=wl.CreepLaw(6.65, 5.5225e-7, table))
        assert ("rupture_beyond_table" in {warning.code for warning in found.warnings}) is told, table


def test_what_is_refused() -> None:
    metal = wl.chamber_metal("ofhc_copper")
    known = {"thermal_strain_range": 0.0074, "plastic_strain_per_cycle": 0.015, "bending_yield_pa": 6e7, "hardening": 0.4, "fatigue": COPPER}
    for wrong in ({"hardening": 1.0}, {"fatigue": COPPER[:1]}, {"fatigue": COPPER[::-1]}, {"bending_yield_pa": 0.0}, {"plastic_strain_per_cycle": -1.0}, {"hot_time_s": -1.0},
                  {"thermal_strain_range": 0.0}, {"hot_time_s": 5.0, "creep": wl.CreepLaw(0.5, 1.0)}, {"hot_time_s": 5.0, "creep": wl.CreepLaw(5.0, -1.0)},
                  {"hot_time_s": 5.0, "creep": wl.CreepLaw(5.0, 1.0, ((8.0, 2.5), (0.1, 6.0)))}, {"hot_time_s": 5.0, "creep": wl.CreepLaw(5.0, 1.0, ((8.0, 2.5),))}):
        with pytest.raises(DomainError):
            wl.strip_life(STRIP, **{**known, **wrong})  # type: ignore[arg-type]
    with pytest.raises(DomainError) as caught:
        wl.strip_life(replace(STRIP, pressure_difference_pa=8e7), **known)  # type: ignore[arg-type]
    assert caught.value.code == "strip_yields_under_pressure"
    with pytest.raises(DomainError) as caught:
        wl.wall_life(STRIP, metal, hot_side_temperature_k=330.0, temperature_drop_k=20.0, jacket_temperature_k=300.0)
    assert caught.value.code == "no_plastic_strain"
    for wrong in ({"hot_side_temperature_k": 1500.0}, {"temperature_drop_k": 900.0}, {"hot_side_temperature_k": 0.0}, {"cold_strip_temperature_k": 5.0}):
        with pytest.raises(DomainError):
            wl.wall_life(STRIP, metal, **{"hot_side_temperature_k": 750.0, "temperature_drop_k": 120.0, "jacket_temperature_k": 300.0, **wrong})  # type: ignore[arg-type]
    with pytest.raises(InputError):
        wl.chamber_metal("tin")
