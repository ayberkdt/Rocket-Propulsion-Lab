/* Steps of web/handover.js up to release 0.10, written by hand. tests/test_chain.py compares the declared
 * steps with them on recorded inputs. */

const ROLES = ["oxidizer", "fuel"];
const title = (role) => role[0].toUpperCase() + role.slice(1);

// Each step: from, to, the text of its button (none: it only completes a longer chain), the propellant
// it speaks of, and values(data, inputs, linked) → fields of the target, or null when it does not
// apply. linked: another step of the same chain already supplies the fluid and the chamber.
const STEPS = [];
const step = (from, to, label, values, role) => STEPS.push({ from, to, label, values, role });

for (const role of ROLES) {
  const enters = (data) => data.propellants[role].state;
  step("thrust-chamber-form", "injector-holes-form", `${title(role)} holes`, (data, inputs) =>
    (enters(data)?.phase === "gas" ? null : {
      mass_flow_kg_s: data.propellants[role].mass_flow_kg_s, density_kg_m3: enters(data)?.density_kg_m3,
      chamber_pressure_pa: inputs.chamber_pressure_pa, split: "count", hole_count: inputs.element_count,
    }), role);
  step("thrust-chamber-form", "injector-passage-form", `${title(role)} passages`, (data, inputs) =>
    (enters(data)?.phase !== "liquid" || enters(data).fluid === "parahydrogen" ? null : {
      fluid: enters(data).fluid, fluid_temperature_k: enters(data).temperature_k, element_count: inputs.element_count,
      chamber_pressure_pa: inputs.chamber_pressure_pa, mass_flow_kg_s: data.propellants[role].mass_flow_kg_s,
      total_mass_flow_kg_s: data.chamber.mass_flow_kg_s,
    }), role);
  step("thrust-chamber-form", "gas-post-form", `${title(role)} gas posts`, (data, inputs) =>
    (enters(data)?.phase !== "gas" ? null : {
      fluid: enters(data).fluid, fluid_temperature_k: enters(data).temperature_k, post_count: inputs.element_count,
      chamber_pressure_pa: inputs.chamber_pressure_pa, mass_flow_kg_s: data.propellants[role].mass_flow_kg_s,
      total_mass_flow_kg_s: data.chamber.mass_flow_kg_s, chamber_radius_m: data.chamber.geometry.chamber_radius_m,
    }), role);
  step("thrust-chamber-form", "plain-orifice-form", null, (data) => ({
    viscosity_pa_s: enters(data)?.viscosity_pa_s, vapor_pressure_pa: enters(data)?.vapor_pressure_pa,
  }), role);
  step("thrust-chamber-form", "impinging-jets-form", null, (data) => ({
    liquid_viscosity_pa_s: enters(data)?.viscosity_pa_s, gas_density_kg_m3: data.gas.density_kg_m3,
  }), role);
}
step("thrust-chamber-form", "propellant-vaporization-form", "Vaporization", (data, inputs) =>
  (inputs.propellant_pair === "LOX_RP1" ? null : {
    propellant_pair: inputs.propellant_pair, chamber_pressure_pa: inputs.chamber_pressure_pa,
    chamber_length_m: data.chamber.geometry.cylinder_length_m, contraction_ratio: inputs.contraction_ratio,
  }));
step("thrust-chamber-form", "chamber-modes-form", "Chamber acoustics", (data, inputs) => {
  const state = (role) => data.propellants[role].state;
  return {
    propellant_pair: inputs.propellant_pair, chamber_pressure_pa: inputs.chamber_pressure_pa,
    oxidizer_fuel_ratio: inputs.oxidizer_fuel_ratio, mass_flow_kg_s: data.chamber.mass_flow_kg_s,
    chamber_radius_m: data.chamber.geometry.chamber_radius_m, chamber_length_m: data.chamber.geometry.cylinder_length_m,
    contraction_ratio: inputs.contraction_ratio, convergent_half_angle_deg: inputs.convergent_half_angle_deg,
    // c* is proportional to the sound speed, so the combustion efficiency is a factor on both.
    sound_speed_factor: inputs.characteristic_velocity_efficiency,
    // Liquid methane or hydrogen boils around the oxygen jets before it burns.
    fuel_state: { gas: "gas", liquid: "vapor" }[state("fuel")?.phase] ?? "liquid",
    ...(state("fuel")?.phase === "gas" ? { fuel_temperature_k: state("fuel").temperature_k } : {}),
    oxidizer_state: state("oxidizer")?.phase === "gas" ? "gas" : "liquid",
    ...(state("oxidizer")?.phase === "gas" ? { oxidizer_temperature_k: state("oxidizer").temperature_k } : {}),
  };
});
step("thrust-chamber-form", "combustion-stability-form", "Chugging", (data, inputs) => ({
  propellant_pair: inputs.propellant_pair, chamber_pressure_pa: inputs.chamber_pressure_pa,
  oxidizer_fuel_ratio: inputs.oxidizer_fuel_ratio, contraction_ratio: inputs.contraction_ratio,
  chamber_radius_m: data.chamber.geometry.chamber_radius_m, chamber_length_m: data.chamber.geometry.cylinder_length_m,
}));
step("thrust-chamber-form", "geometry-form", "Nozzle contour", (data, inputs) => ({
  throat_area_m2: data.chamber.geometry.throat_area_m2, area_ratio: inputs.area_ratio, gamma: data.gas.gamma,
  chamber_radius_ratio: data.chamber.geometry.chamber_radius_m / data.chamber.geometry.throat_radius_m,
}));

step("injector-holes-form", "plain-orifice-form", "Orifice regimes", ({ holes }, inputs, linked) => ({
  diameter_m: holes.hole_diameter_m, density_kg_m3: inputs.density_kg_m3, chamber_pressure_pa: inputs.chamber_pressure_pa,
  upstream_pressure_pa: Number(inputs.chamber_pressure_pa) + holes.whole_hole_pressure_drop_pa,
  ...(linked ? {} : { viscosity_pa_s: null, vapor_pressure_pa: null }),
}));
step("injector-holes-form", "impinging-jets-form", "Impinging jets", ({ holes }, inputs, linked) => ({
  jet_diameter_m: holes.hole_diameter_m, jet_velocity_m_s: holes.whole_hole_injection_velocity_m_s,
  liquid_density_kg_m3: inputs.density_kg_m3, surface_tension_n_m: null,
  ...(linked ? {} : { liquid_viscosity_pa_s: null, gas_density_kg_m3: null }),
}));
step("injector-holes-form", "injector-passage-form", "Passage acoustics", ({ holes }, inputs, linked) => ({
  passage_diameter_m: holes.hole_diameter_m, element_count: holes.whole_hole_count,
  inlet_pressure_drop_pa: holes.whole_hole_pressure_drop_pa, chamber_pressure_pa: inputs.chamber_pressure_pa,
  mass_flow_kg_s: inputs.mass_flow_kg_s,
  ...(linked ? {} : { fluid: "stated", density_kg_m3: inputs.density_kg_m3, sound_speed_m_s: null, total_mass_flow_kg_s: null }),
}));
step("impinging-jets-form", "propellant-vaporization-form", "Vaporization", (data, inputs) => ({
  drop_radius_m: 0.5 * data.sheet.drop_diameter_m, injection_velocity_m_s: inputs.jet_velocity_m_s,
}));
// The propellant that takes longer sets the length of the flame.
step("propellant-vaporization-form", "chamber-modes-form", "Chamber acoustics", (data, inputs) => ({
  propellant_pair: inputs.propellant_pair, chamber_pressure_pa: inputs.chamber_pressure_pa,
  chamber_length_m: inputs.chamber_length_m, contraction_ratio: inputs.contraction_ratio,
  combustion_distribution: "vaporization",
  generalized_length_m: Math.min(data.oxidizer_generalized_length_m, data.fuel_generalized_length_m),
}));
step("injector-passage-form", "chamber-modes-form", "Chamber acoustics", (data, inputs) => ({
  chamber_pressure_pa: inputs.chamber_pressure_pa, mass_flow_kg_s: inputs.total_mass_flow_kg_s,
  response_model: "injection", element_count: inputs.element_count,
  passage_flow_share: inputs.mass_flow_kg_s / inputs.total_mass_flow_kg_s,
  passage_length_m: inputs.passage_length_m, passage_diameter_m: inputs.passage_diameter_m,
  passage_density_kg_m3: data.fluid.density_kg_m3, passage_sound_speed_m_s: data.fluid.sound_speed_m_s,
  passage_drop_fraction: inputs.inlet_pressure_drop_pa / inputs.chamber_pressure_pa,
  passage_exit_drop_fraction: inputs.exit_pressure_drop_pa / inputs.chamber_pressure_pa,
}));
step("gas-post-form", "chamber-modes-form", "Chamber acoustics", (data, inputs, linked) => {
  const role = { methane: "fuel", parahydrogen: "fuel" }[inputs.fluid] ?? "oxidizer";
  const stated = inputs.fluid === "stated";
  return {
    chamber_pressure_pa: inputs.chamber_pressure_pa, chamber_radius_m: inputs.chamber_radius_m,
    mass_flow_kg_s: inputs.total_mass_flow_kg_s, response_model: "gas_post", post_propellant: role,
    post_count: inputs.post_count, post_length_m: inputs.post_length_m, post_diameter_m: inputs.post_diameter_m,
    post_inlet: inputs.post_inlet, ...(inputs.post_inlet === "plenum" ? { post_inlet_loss: inputs.post_inlet_loss } : {}),
    [`${role}_state`]: stated ? "stated" : "gas",
    ...(stated ? { [`${role}_density_kg_m3`]: data.fluid.density_kg_m3, [`${role}_sound_speed_m_s`]: data.fluid.sound_speed_m_s }
      : { [`${role}_temperature_k`]: inputs.fluid_temperature_k }),
    ...(linked || role === "oxidizer" ? {} : { propellant_pair: inputs.fluid === "methane" ? "LOX_CH4" : "LOX_LH2" }),
  };
});
const series = (data) => {
  // 1L, 2L, 3L … without a gap; absorbers that split a mode leave none of that name.
  const found = [];
  for (let n = 1; ; n++) {
    const mode = data.modes.find((item) => item.name === `${n}L`);
    if (!mode) break;
    found.push(mode);
  }
  return found.length < 2 ? null : {
    growth_rates_s: found.map((mode) => Number(mode.growth_rate_s.toPrecision(5))).join(", "),
    fundamental_frequency_hz: found[0].frequency_hz, gamma: data.chamber.gamma,
  };
};
step("chamber-modes-form", "limit-cycle-form", "Limit cycle", series);

step("thrust-chamber-form", "coaxial-flame-form", "Coaxial flame", (data, inputs) => (
  !["LOX_CH4", "LOX_LH2"].includes(inputs.propellant_pair) ? null : {
    propellant_pair: inputs.propellant_pair, chamber_pressure_pa: inputs.chamber_pressure_pa, oxidizer_fuel_ratio: inputs.oxidizer_fuel_ratio,
    element_count: inputs.element_count, mass_flow_kg_s: data.chamber.mass_flow_kg_s,
    oxidizer_temperature_k: data.propellants.oxidizer.state?.temperature_k ?? null,
    fuel_temperature_k: data.propellants.fuel.state?.temperature_k ?? null,
  }));
step("thrust-chamber-form", "nozzle-layer-form", "Boundary layer", ({ chamber }, inputs) => ({
  propellant_pair: inputs.propellant_pair, chamber_pressure_pa: inputs.chamber_pressure_pa, oxidizer_fuel_ratio: inputs.oxidizer_fuel_ratio,
  area_ratio: inputs.area_ratio, throat_area_m2: chamber.geometry.throat_area_m2, chamber_length_m: chamber.geometry.cylinder_length_m,
  chamber_radius_ratio: chamber.geometry.chamber_radius_m / chamber.geometry.throat_radius_m,
}));
step("coaxial-flame-form", "chamber-modes-form", "Chamber acoustics", (data, inputs) => ({
  propellant_pair: inputs.propellant_pair, chamber_pressure_pa: inputs.chamber_pressure_pa, oxidizer_fuel_ratio: inputs.oxidizer_fuel_ratio,
  mass_flow_kg_s: inputs.mass_flow_kg_s, combustion_distribution: "uniform", combustion_length_m: data.flame.length_m,
}));
step("nozzle-layer-form", "loss-budget-form", "Loss budget", ({ loss }) => ({ boundary_layer_efficiency: loss.efficiency }));
step("nozzle-layer-form", "combustion-losses-form", "Loss chain", ({ loss }, inputs) => ({
  propellant_pair: inputs.propellant_pair, chamber_pressure_pa: inputs.chamber_pressure_pa, area_ratio: inputs.area_ratio,
  oxidizer_fuel_ratio: inputs.oxidizer_fuel_ratio, boundary_layer_decrement_s: loss.loss_s,
}));
step("chamber-modes-form", "oscillation-branch-form", "Triggering", series);
step("regen-form", "wall-life-form", "Wall life", ({ hottest_station: place }) => ({
  channel_width_m: place.channel_width_m, rib_width_m: place.rib_width_m, strip_thickness_m: place.hot_wall_thickness_m,
  pressure_difference_pa: place.pressure_difference_pa, hot_side_temperature_k: place.hot_wall_temperature_k,
  temperature_drop_k: place.temperature_drop_k,
}));
step("regen-form", "expander-engine-form", "Expander engine", (data, inputs) => (inputs.coolant !== "parahydrogen" ? null : {
  chamber_pressure_pa: inputs.chamber_pressure_pa, fuel_flow_kg_s: data.coolant_flow_kg_s, jacket_heat_w: data.total_heat_load_w,
  jacket_pressure_drop_pa: data.coolant_pressure_drop_pa,
}));

module.exports = STEPS;
