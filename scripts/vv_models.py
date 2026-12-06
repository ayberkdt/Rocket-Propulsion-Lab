"""Production calculation entry points used by the reference verification suite."""

from collections.abc import Callable
from dataclasses import asdict, dataclass

from rocket_propulsion.compressible import (
    NozzleAreaStation,
    calculate_isentropic,
    calculate_normal_shock,
    solve_thermally_perfect_nozzle,
    standard_atmosphere_pressure_pa,
)
from rocket_propulsion.core.units import get_unit, to_si
from rocket_propulsion.thermochemistry import (
    UNIVERSAL_GAS_CONSTANT_J_MOL_K,
    CeaEquilibriumProvider,
    CeaSubprocessAdapter,
    CombustionStream,
    Mixture,
    get_reactant,
    get_species,
    solve_combustion,
    solve_rocket_performance,
)
from rocket_propulsion.thermochemistry.kinetics import CALORIE_TH_J
from rocket_propulsion.thermodynamics import complete_frozen_gas_state


@dataclass(frozen=True)
class Model:
    calculate: Callable
    units: dict[str, str]
    provider: str | None = None


def _isentropic(**inputs):
    return asdict(calculate_isentropic(**inputs))


def _normal_shock(**inputs):
    return asdict(calculate_normal_shock(**inputs))


def _species(species, temperature_k, reference_temperature_k=298.15):
    gas = get_species(species)
    state = gas.properties(temperature_k)
    baseline = gas.properties(reference_temperature_k)
    return {
        "cp_molar_j_mol_k": state.cp_molar_j_mol_k,
        "cp_over_r": state.cp_molar_j_mol_k / UNIVERSAL_GAS_CONSTANT_J_MOL_K,
        "entropy_molar_j_mol_k": state.entropy_molar_j_mol_k,
        "enthalpy_increment_j_mol": state.enthalpy_molar_j_mol - baseline.enthalpy_molar_j_mol,
    }


def _atmosphere(altitude_m):
    return {"pressure_pa": standard_atmosphere_pressure_pa(altitude_m)}


def _acoustics(species, temperature_k, pressure_pa):
    state = complete_frozen_gas_state(
        Mixture.from_fractions({species: 1.0}),
        input_pair="TP",
        temperature_k=temperature_k,
        pressure_pa=pressure_pa,
    )
    return {"speed_of_sound_m_s": state.speed_of_sound_m_s}


def _thermal_nozzle(species, stagnation_temperature_k, area_ratio):
    stations = (
        NozzleAreaStation(0.0, 0.02),
        NozzleAreaStation(1.0, 0.01),
        NozzleAreaStation(2.0, 0.01 * area_ratio),
    )
    pressure = 200_000.0
    request = {
        "mixture": Mixture.from_fractions({species: 1.0}),
        "stations": stations,
        "stagnation_temperature_k": stagnation_temperature_k,
        "stagnation_pressure_pa": pressure,
    }
    expansion = solve_thermally_perfect_nozzle(**request, back_pressure_pa=0.0)
    shocked = solve_thermally_perfect_nozzle(
        **request, back_pressure_pa=expansion.thresholds.shock_at_exit_back_pressure_pa
    ).shock
    if shocked is None:
        raise ValueError("Expected a normal shock at the exit.")
    return {
        "mach": expansion.exit.mach,
        "temperature_k": expansion.exit.temperature_k,
        "pressure_total_ratio": expansion.exit.pressure_pa / pressure,
        "downstream_mach": shocked.downstream.mach,
        "shock_pressure_ratio": shocked.downstream.pressure_pa / shocked.upstream.pressure_pa,
        "shock_stagnation_pressure_ratio": shocked.stagnation_pressure_ratio,
    }


_EQUILIBRIUM_SPECIES = (
    "H2", "O2", "H2O", "OH", "H", "O", "N2", "CO", "CO2", "CH4",
    "N", "NO", "NO2", "N2O", "HO2", "H2O2",
)


def _cea_combustion(streams, control):
    provider = CeaEquilibriumProvider(CeaSubprocessAdapter.from_environment())
    inlets = tuple(
        CombustionStream.from_moles(stream["moles"], temperature_k=stream["temperature_k"])
        for stream in streams
    )
    result = solve_combustion(inlets, product_set="extended", provider=provider, **control)
    state = result.products
    fractions = {amount.species: amount.mole_fraction for amount in state.species}
    return {
        "provider_version": state.provider_version,
        "temperature_k": state.temperature_k,
        "pressure_pa": state.pressure_pa,
        "heat_transfer_j": result.heat_transfer_j,
        **{f"x_{species.lower()}": fractions.get(species, 0.0) for species in _EQUILIBRIUM_SPECIES},
    }


def _tdk_ideal(chamber_pressure_psia, oxidizer_fuel_ratio, area_ratio, fuel, oxidizer):
    """Our equilibrium path at a TDK 1985 ODE/ODF point: vacuum Isp, chamber temperature.

    TDK's ODE module computes ideal performance with shifting equilibrium, and ODF
    with the composition frozen at chamber (stagnation) conditions (NASA-CR-178628,
    PDF pp. 98, 155 and 167). Both are compared with the vacuum Isp of the local
    infinite-area-combustor solver. The reactant enthalpies are reported in
    thermochemical calories so that they can be set beside the printed cards.
    """
    fuel_record, oxidizer_record = get_reactant(fuel), get_reactant(oxidizer)
    reactants = {
        fuel_record.key: 1.0,
        oxidizer_record.key: oxidizer_fuel_ratio * fuel_record.molecular_mass_kg_mol
        / oxidizer_record.molecular_mass_kg_mol,
    }
    pressure = to_si(chamber_pressure_psia, "psi")
    results = {
        chemistry: solve_rocket_performance(
            reactants=reactants, chamber_pressure_pa=pressure, area_ratios=(area_ratio,),
            chemistry=chemistry)
        for chemistry in ("equilibrium", "frozen")
    }
    kelvin_per_rankine = get_unit("degF").scale_to_si
    return {
        "chamber_temperature_r": results["equilibrium"].chamber.temperature_k / kelvin_per_rankine,
        "isp_ode_vacuum_s": results["equilibrium"].exits[0].vacuum_specific_impulse_s,
        "isp_odf_vacuum_s": results["frozen"].exits[0].vacuum_specific_impulse_s,
        "fuel_enthalpy_cal_mol": fuel_record.enthalpy_j_mol / CALORIE_TH_J,
        "oxidizer_enthalpy_cal_mol": oxidizer_record.enthalpy_j_mol / CALORIE_TH_J,
    }


MODELS = {
    "isentropic": Model(_isentropic, {
        "pressure_total_ratio": "1", "density_total_ratio": "1",
        "temperature_total_ratio": "1", "area_critical_ratio": "1",
        "mach_angle_deg": "deg", "prandtl_meyer_deg": "deg",
    }),
    "normal-shock": Model(_normal_shock, {
        "downstream_mach": "1", "pressure_ratio": "1", "density_ratio": "1",
        "temperature_ratio": "1", "stagnation_pressure_ratio": "1",
    }),
    "species-thermo": Model(_species, {
        "cp_molar_j_mol_k": "J/(mol K)", "entropy_molar_j_mol_k": "J/(mol K)",
        "enthalpy_increment_j_mol": "J/mol", "cp_over_r": "1",
    }),
    "standard-atmosphere": Model(_atmosphere, {"pressure_pa": "Pa"}),
    "frozen-acoustics": Model(_acoustics, {"speed_of_sound_m_s": "m/s"}),
    "thermal-nozzle": Model(_thermal_nozzle, {
        "mach": "1", "temperature_k": "K", "pressure_total_ratio": "1",
        "downstream_mach": "1", "shock_pressure_ratio": "1",
        "shock_stagnation_pressure_ratio": "1",
    }),
    "tdk-1985-ideal": Model(_tdk_ideal, {
        "chamber_temperature_r": "R", "isp_ode_vacuum_s": "s", "isp_odf_vacuum_s": "s",
        "fuel_enthalpy_cal_mol": "cal_th/mol", "oxidizer_enthalpy_cal_mol": "cal_th/mol",
    }),
    "cea-combustion": Model(_cea_combustion, {
        "temperature_k": "K", "pressure_pa": "Pa", "heat_transfer_j": "J",
        **{f"x_{species.lower()}": "1" for species in _EQUILIBRIUM_SPECIES},
    }, provider="NASA CEA"),
}
