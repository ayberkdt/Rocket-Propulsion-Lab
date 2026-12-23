/* Rocket Propulsion Lab — one engine through several calculators.
 *
 * "Carry on with" under a result fills the form of the next calculator. The filled fields stay linked:
 * when their source is solved again they follow, until one is edited by hand. A value that the source
 * does not know (the surface tension of a propellant, say) empties its field, so that nothing of
 * another fluid stays behind unseen.
 *
 * This file does not calculate. Every value is an input or a result of the source, half of one, the
 * smaller of two, or their sum or ratio. Shared functions come from app.js. */

(() => {
  // Calculators of the chain, each after all that can fill it.
  const NAMES = {
    "thrust-chamber-form": "Thrust chamber", "injector-holes-form": "Hole sizing", "plain-orifice-form": "Orifice regimes",
    "impinging-jets-form": "Impinging jets", "injector-passage-form": "Passage acoustics", "gas-post-form": "Gas posts",
    "propellant-vaporization-form": "Vaporization", "chamber-modes-form": "Chamber acoustics",
    "combustion-stability-form": "Chugging", "geometry-form": "Nozzle contour", "limit-cycle-form": "Limit cycle",
  };
  // These take independent sources: when one ends, the others still describe the same engine.
  const MERGES = new Set(["chamber-modes-form"]);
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
  step("chamber-modes-form", "limit-cycle-form", "Limit cycle", (data) => {
    // 1L, 2L, 3L … without a gap; absorbers that split a mode leave none of that name.
    const series = [];
    for (let n = 1; ; n++) {
      const mode = data.modes.find((item) => item.name === `${n}L`);
      if (!mode) break;
      series.push(mode);
    }
    return series.length < 2 ? null : {
      growth_rates_s: series.map((mode) => Number(mode.growth_rate_s.toPrecision(5))).join(", "),
      fundamental_frequency_hz: series[0].frequency_hz, gamma: data.chamber.gamma,
    };
  });

  /* ── links ──────────────────────────────────────────────────────── */

  const byId = (id) => document.getElementById(id);
  const results = new Map(); // form id → data and inputs of its last valid solve
  // Target form id → { applied: [{ item, linked }], fields: name → { from, text }, released: names, waiting }
  const links = new Map();

  const written = (value) => (value === null || value === undefined ? ""
    : typeof value === "string" && Number.isNaN(Number(value)) ? value : String(Number(Number(value).toPrecision(7))));
  const same = (a, b) => a === b || (a !== "" && b !== "" && Number(a) === Number(b));

  // The steps that fill the target of this one, farthest source first: what fills its source goes along.
  function chainOf(last) {
    const before = [];
    for (const { item: source } of links.get(last.from)?.applied ?? []) {
      const onward = STEPS.find((item) => item.from === source.from && item.to === last.to
        && (!item.role || !source.role || item.role === source.role));
      if (onward && !before.includes(onward)) before.push(onward);
    }
    return [...before, last].map((item, index) => ({ item, linked: index > 0 }));
  }

  function valuesOf({ item, linked }) {
    const { data, inputs } = results.get(item.from) ?? {};
    return data ? item.values(data, inputs, linked) : null;
  }

  // Fields of the target with their source; steps that no longer apply add nothing.
  function collect(applied) {
    const fields = new Map();
    for (const step of applied) {
      for (const [name, value] of Object.entries(valuesOf(step) ?? {})) {
        fields.set(name, { from: NAMES[step.item.from], text: written(value) });
      }
    }
    return fields;
  }

  function mark(form, name, source) {
    const field = form.elements.namedItem(name);
    if (!field) return;
    field.placeholder = "";
    field.closest("label").toggleAttribute("data-linked", Boolean(source));
    if (source) {
      field.title = `From ${source}`;
      field.setAttribute("aria-description", field.title);
    } else {
      field.removeAttribute("title");
      field.removeAttribute("aria-description");
    }
  }

  function release(form, reason = "") {
    for (const name of links.get(form.id)?.fields.keys() ?? []) mark(form, name);
    links.delete(form.id);
    describe(form, reason);
  }

  function describe(form, reason = "") {
    let note = byId(`${form.id}-links`);
    if (!note) {
      note = Object.assign(document.createElement("div"), { id: `${form.id}-links`, className: "handover-note" });
      const text = Object.assign(document.createElement("p"), { id: `${form.id}-links-text`, className: "form-note" });
      text.setAttribute("role", "status");
      const button = Object.assign(document.createElement("button"), { type: "button", className: "btn-secondary", textContent: "Unlink" });
      button.addEventListener("click", () => release(form));
      note.append(text, button);
      form.prepend(note);
    }
    const link = links.get(form.id);
    const sources = [...new Set([...(link?.fields.values() ?? [])].map(({ from }) => from))];
    note.hidden = !link && !reason;
    note.lastChild.hidden = !link;
    note.firstChild.textContent = !link ? reason : link.waiting
      ? `Waiting for a new result of ${link.waiting}.`
      : `The marked values follow ${sources.join(" and ")} until you edit them.`;
  }

  // Writes the values and solves again if one of them is new.
  function write(form, fields) {
    const link = links.get(form.id);
    let changed = false;
    for (const name of link.fields.keys()) {
      if (fields.has(name)) continue;
      link.fields.delete(name);
      mark(form, name);
    }
    for (const [name, entry] of fields) {
      const field = form.elements.namedItem(name);
      if (!field || link.released.has(name)) continue;
      if (!same(field.value, entry.text)) {
        field.value = entry.text;
        field.removeAttribute("aria-invalid");
        changed = true;
      }
      link.fields.set(name, entry);
      mark(form, name, entry.text && entry.from);
      if (!entry.text) field.placeholder = "not known here";
    }
    link.waiting = "";
    describe(form);
    // The form itself is the target: conditions update, and shell.mjs solves again after its delay.
    if (changed) form.dispatchEvent(new Event("change", { bubbles: true }));
    return changed;
  }

  function carryOn(item) {
    const form = byId(item.to);
    const chain = chainOf(item).filter(valuesOf);
    const fresh = collect(chain);
    // Links from other sources stay while they agree: a flame length beside an injector, but not two injectors.
    const kept = (links.get(form.id)?.applied ?? []).filter((old) => valuesOf(old) && !chain.some(({ item: next }) => next === old.item)
      && [...collect([old])].every(([name, { text }]) => !fresh.has(name) || same(text, fresh.get(name).text)));
    release(form);
    const applied = [...kept, ...chain];
    links.set(form.id, { applied, fields: new Map(), released: new Set(), waiting: "" });
    if (write(form, collect(applied))) initialSolves.delete(form);
    const view = form.closest("main > .view");
    const tab = byId(form.closest("[role='tabpanel'][data-pane]")?.getAttribute("aria-labelledby"));
    tab?.click();
    if (location.hash === `#${view.id}`) {
      window.scrollTo({ top: 0, behavior: "instant" });
      tab?.focus({ preventScroll: true });
    } else {
      location.hash = `#${view.id}`;
    }
  }

  // A new result: the linked forms follow, in the order of NAMES. A form that also depends on one that is
  // about to be solved again waits for it, so that it never mixes old and new values. A form that has
  // lost its own source no longer passes anything on.
  function follow(sourceId) {
    const pending = new Set();
    const lost = new Set();
    for (const targetId of Object.keys(NAMES)) {
      const link = links.get(targetId);
      const sources = link?.applied.map(({ item }) => item.from) ?? [];
      if (!sources.some((id) => id === sourceId || pending.has(id) || lost.has(id))) continue;
      const form = byId(targetId);
      const upstream = sources.find((id) => pending.has(id));
      if (upstream) {
        link.waiting = NAMES[upstream];
        pending.add(targetId);
        describe(form);
        continue;
      }
      const ended = link.applied.filter((step) => lost.has(step.item.from) || !valuesOf(step));
      link.applied = link.applied.filter((step) => !ended.includes(step));
      if (ended.length && !MERGES.has(targetId)) lost.add(targetId);
      if (!link.applied.length || lost.has(targetId)) {
        release(form, `No longer linked: ${NAMES[ended[0].item.from]} does not supply these values any more.`);
      } else if (write(form, collect(link.applied))) {
        pending.add(targetId);
      }
    }
  }

  function showSteps(form) {
    const { data, inputs } = results.get(form.id);
    for (const button of document.querySelectorAll(`[data-handover-from="${form.id}"]`)) {
      button.hidden = !STEPS[button.dataset.step].values(data, inputs, false);
    }
  }

  document.addEventListener("calculated", (event) => {
    const form = event.target;
    if (!(form.id in NAMES)) return;
    results.set(form.id, { data: event.detail, inputs: formPayload(form) });
    showSteps(form);
    follow(form.id);
  });

  // An edit by hand ends the link of that field.
  function edited(event) {
    const { form, name, value } = event.target;
    const link = form && links.get(form.id);
    if (!link?.fields.has(name) || same(value.trim().replace(",", "."), link.fields.get(name).text)) return;
    link.fields.delete(name);
    link.released.add(name);
    mark(form, name);
    if (link.fields.size) describe(form);
    else release(form);
  }
  document.addEventListener("input", edited);
  document.addEventListener("change", edited);

  for (const [index, item] of STEPS.entries()) {
    if (!item.label) continue;
    const panel = byId(item.from)?.closest("[data-module]")?.querySelector(".results-panel");
    if (!panel || !byId(item.to)) continue;
    let group = panel.querySelector(":scope > .handover");
    if (!group) {
      group = Object.assign(document.createElement("div"), { className: "result-group handover" });
      group.append(Object.assign(document.createElement("h3"), { textContent: "Carry on with" }),
        Object.assign(document.createElement("div"), { className: "handover-actions" }));
      panel.append(group);
    }
    const button = Object.assign(document.createElement("button"), {
      type: "button", className: "btn-secondary", textContent: item.label, disabled: true, hidden: true,
    });
    Object.assign(button.dataset, { currentResult: "", handoverFrom: item.from, step: index });
    button.addEventListener("click", () => carryOn(item));
    group.lastChild.append(button);
  }
})();
