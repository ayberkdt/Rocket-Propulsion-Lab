/* Rocket Propulsion Lab — thrust chamber, injector elements and chamber acoustics.
 *
 * This file does not calculate: every number comes from the /api/v1/design/*, /api/v1/injection/*
 * and /api/v1/acoustics/* endpoints (api/design_routes.py, api/injection_routes.py,
 * api/acoustics_routes.py, api/oscillation_routes.py, api/pogo_routes.py). It scales a few axes and draws. Shared functions come
 * from app.js (calculate, renderResults, renderLineChart, bindConditions, filledFields) and visuals.js
 * (window.labCharts).   */

(() => {
  const byId = (id) => document.getElementById(id);

  function scoped(moduleName, values) {
    renderResults(document.querySelector(`[data-module="${moduleName}"]`), values);
  }

  function line(id, series, labels) {
    renderLineChart(byId(id), series.map(([data, x, y, slot, extra = {}]) => ({
      data, x, y, className: `series-${slot}`, ...extra,
    })), labels);
  }

  function warn(id, messages) {
    const node = byId(id);
    if (node) node.textContent = messages.filter(Boolean).map((item) => item.message || item).join(" ");
  }

  const renderers = {
    "thrust-chamber-form": ["/api/v1/design/thrust-chamber", (data) => {
      const { geometry } = data.chamber;
      const { oxidizer, fuel } = data.propellants;
      scoped("thrust-chamber", {
        ...geometry, ...data.chamber, oxidizer_element_flow: oxidizer.element_mass_flow_kg_s, fuel_element_flow: fuel.element_mass_flow_kg_s,
        oxidizer_phase: oxidizer.state?.phase, oxidizer_density: oxidizer.state?.density_kg_m3,
        fuel_phase: fuel.state?.phase, fuel_density: fuel.state?.density_kg_m3,
      });
      line("thrust-chamber-chart", [[[{ x: 0, y: 0 }, { x: 0, y: geometry.chamber_radius_m },
        { x: geometry.cylinder_length_m, y: geometry.chamber_radius_m },
        { x: geometry.injector_to_throat_length_m, y: geometry.throat_radius_m }], "x", "y", 1]],
      { xLabel: "distance from the injector face (m)", yLabel: "radius (m)" });
      warn("thrust-chamber-warning", [...data.warnings,
        fuel.fluid ? "" : "No equation of state is available for this fuel; its density has to be entered where it is needed."]);
    }],
    "injector-holes-form": ["/api/v1/design/injector-orifice", (data, inputs) => {
      scoped("injector-holes", { ...data.holes, drop_fraction: data.holes.whole_hole_pressure_drop_pa / inputs.chamber_pressure_pa });
      warn("injector-holes-warning", data.warnings);
    }],
    "plain-orifice-form": ["/api/v1/injection/plain-orifice", (data) => {
      scoped("plain-orifice", data.flow);
      const regimes = ["attached", "cavitating", "flipped"];
      line("plain-orifice-chart", regimes.map((regime, index) => [
        data.curve.map((point) => ({ x: point.chamber_pressure_pa, y: point.regime === regime ? point.mass_flow_kg_s : NaN })),
        "x", "y", index + 1,
      ]), { xLabel: "chamber pressure (Pa)", yLabel: "mass flow per hole (kg/s)" });
      warn("plain-orifice-warning", data.warnings);
    }],
    "flashing-injection-form": ["/api/v1/injection/flashing", (data) => {
      scoped("flashing-injection", { ...data.inlet, ...data.flow, critical_flow_kg_s: data.critical_flow_kg_s,
        critical_pressure_drop_pa: data.critical_pressure_drop_pa });
      line("flashing-chart", ["incompressible", "equilibrium", "nonequilibrium"].map((model, index) =>
        [data.curve, "pressure_drop_pa", `${model}_flow_kg_s`, index + 1]),
      { xLabel: "pressure drop (Pa)", yLabel: "mass flow (kg/s)" });
      warn("flashing-injection-warning", data.warnings);
    }],
    "swirl-injector-form": ["/api/v1/injection/swirl", (data) => {
      scoped("swirl-injector", { ...data.injector, ...data.flow, geometric_constant: data.geometric_constant,
        chamber_radius_m: data.chamber_radius_m });
      line("swirl-gain-chart", [[data.response, "frequency_hz", "magnitude", 1]],
        { xLabel: "frequency (Hz)", yLabel: "|Π| = (ṁ′/ṁ)/(Δp′/Δp)" });
      line("swirl-phase-chart", [[data.response, "frequency_hz", "phase_deg", 2]],
        { xLabel: "frequency (Hz)", yLabel: "phase (°)" });
      warn("swirl-injector-warning", data.warnings);
    }],
    "impinging-jets-form": ["/api/v1/injection/impinging", (data) => {
      scoped("impinging-jets", { ...data.sheet, ...(data.unlike || {}), sauter_mean_diameter_m: data.sauter_mean_diameter_m });
      line("impinging-sheet-chart", [[data.outline.map((point) => ({ x: point.azimuth_deg, y: 1e6 * point.thickness_m })),
        "x", "y", 1]], { xLabel: "azimuth from the resultant (°)", yLabel: "sheet thickness (µm)" });
      line("impinging-drop-chart", [[data.distribution.map((point) => ({ x: 1e6 * point.diameter_m, y: point.volume_fraction })),
        "x", "y", 2]], { xLabel: "drop diameter (µm)", yLabel: "volume fraction in smaller drops" });
      warn("impinging-jets-warning", [...data.warnings,
        data.unlike ? "" : "Opposed jets have no resultant; the unlike-doublet balance is left out."]);
    }],
    "injector-passage-form": ["/api/v1/injection/passage", (data) => {
      const [first, second] = data.modes;
      scoped("injector-passage", { ...data, ...data.fluid,
        first_resonance_hz: first?.frequency_hz, first_decay_s: first?.growth_rate_s, second_resonance_hz: second?.frequency_hz,
        inlet_label: first ? `${first.inlet} end` : "matched: no reflection" });
      line("passage-chart", [[data.curve, "frequency_hz", "magnitude", 1], [data.curve, "frequency_hz", "matched_magnitude", 2]],
        { xLabel: "frequency (Hz)", yLabel: "|G|, relative flow / pressure" });
      warn("injector-passage-warning", []);
    }],
    "gas-post-form": ["/api/v1/injection/gas-post", (data) => {
      const [first, second] = data.modes;
      scoped("gas-post", { ...data, ...data.fluid, first_resonance_hz: first?.frequency_hz, first_decay_s: first?.growth_rate_s,
        second_resonance_hz: second?.frequency_hz });
      line("gas-post-chart", [[data.curve, "frequency_hz", "magnitude", 1]],
        { xLabel: "frequency (Hz)", yLabel: "|G|, relative flow / pressure" });
      warn("gas-post-warning", []);
    }],
    "gas-dome-form": ["/api/v1/injection/gas-dome", (data) => {
      scoped("gas-dome", { ...data, ...data.fluid, peak_magnitude: data.peak.magnitude, peak_frequency_hz: data.peak.frequency_hz });
      line("gas-dome-chart", [[data.curve, "frequency_hz", "magnitude", 1]], { xLabel: "frequency (Hz)", yLabel: "|G|, relative flow / pressure" });
      line("gas-dome-temperature-chart", [[data.temperature_curve, "temperature_k", "largest_response", 1]], { xLabel: "temperature of the gas (K)", yLabel: "largest |G|" });
      warn("gas-dome-warning", data.warnings);
    }],
    "coaxial-flame-form": ["/api/v1/injection/coaxial-flame", (data) => {
      const { flame } = data;
      scoped("coaxial-flame", { ...flame, ...data.element,
        length_range: `${formatValue(flame.shortest_m, "length_m")} to ${formatValue(flame.longest_m, "length_m")}` });
      line("coaxial-flame-gap-chart", [[data.gap_curve, "gap_m", "length_m", 1], [data.gap_curve, "gap_m", "shortest_m", 2],
        [data.gap_curve, "gap_m", "longest_m", 2]].map(([rows, x, y, slot]) => [rows.map((row) => ({ x: 1e3 * row[x], y: 1e3 * (row[y] ?? NaN) })), "x", "y", slot]),
      { xLabel: "width of the fuel gap (mm)", yLabel: "flame length (mm)" });
      line("coaxial-flame-burned-chart", [["nominal", 1], ["shortest", 2], ["longest", 2]].map(([y, slot]) => [
        data.burned.map((row) => ({ x: 1e3 * row.x_m, y: row[y] })), "x", "y", slot]),
      { xLabel: "distance from the injector (mm)", yLabel: "burned share of the oxygen" });
      warn("coaxial-flame-warning", data.warnings);
    }],
    "pogo-form": ["/api/v1/acoustics/pogo", (data) => {
      const { worst, margin } = data;
      const growing = worst?.growth_rate_1_s > 0;
      scoped("pogo", { ...margin, worst_growth: worst?.growth_rate_1_s, worst_frequency: worst?.frequency_hz, worst_share: worst?.structural_share,
        verdict: worst ? (growing ? "grows: unstable" : "decays") : "no mode in the window" });
      line("pogo-accumulator-chart", ["oxidizer", "fuel"].map((role, index) => [data.accumulator_curves[role], "volume_m3", "growth_rate_1_s", index + 1]),
        { xLabel: "volume of the accumulator (m³)", yLabel: "growth rate (1/s)" });
      line("pogo-frequency-chart", [[data.frequency_curve.map((row) => ({ x: row.structural_frequency_hz, y: row.growth_rate_1_s ?? NaN })), "x", "y", 1]],
        { xLabel: "frequency of the structure (Hz)", yLabel: "growth rate (1/s)" });
      byId("pogo-modes-body").replaceChildren(...data.modes.map((mode) => {
        const row = document.createElement("tr");
        for (const key of ["frequency_hz", "growth_rate_1_s", "damping_ratio", "structural_share"]) {
          const cell = document.createElement("td");
          cell.textContent = formatValue(mode[key], key);
          row.append(cell);
        }
        return row;
      }));
      warn("pogo-warning", data.warnings);
    }],
    "chamber-modes-form": ["/api/v1/acoustics/chamber-modes", renderChamberModes],
    "nozzle-admittance-form": ["/api/v1/acoustics/nozzle-admittance", (data) => {
      scoped("nozzle-admittance", data);
      line("admittance-chart", [[data.curve, "frequency_hz", "real", 1], [data.curve, "frequency_hz", "imaginary", 2]],
        { xLabel: "frequency (Hz)", yLabel: "y = ρc u′/p′" });
      line("admittance-flux-chart", [[data.curve, "frequency_hz", "net_energy_flux", 3]],
        { xLabel: "frequency (Hz)", yLabel: "energy flux / (|p′|²/2ρc)" });
      warn("nozzle-admittance-warning", data.curve.some((point) => point.real < 0)
        ? ["Re y is negative at low frequency although energy still leaves through the nozzle; the flux decides, not Re y."] : []);
    }],
    "limit-cycle-form": ["/api/v1/acoustics/limit-cycle", (data) => {
      const [amplitude_1, amplitude_2, amplitude_3] = data.amplitudes;
      scoped("limit-cycle", { ...data, amplitude_1, amplitude_2, amplitude_3 });
      line("limit-cycle-chart", [[data.waveform, "phase", "pressure", 1]],
        { xLabel: "time over the period of 1L", yLabel: "p′ / mean pressure" });
      warn("limit-cycle-warning", [...data.warnings,
        data.peak_to_peak ? "" : "Every mode is damped: the oscillation dies out."]);
    }, readGrowthRates],
    "oscillation-branch-form": ["/api/v1/acoustics/oscillation-branch", (data) => {
      scoped("oscillation-branch", { ...data, missing_damping_s: Math.max(0, -data.margin_s) });
      line("oscillation-branch-chart", [[true, 1], [false, 2]].map(([stable, slot]) => [
        // The state where the kind changes belongs to both lines, so that they meet.
        data.branch.map((row, k) => ({ x: row.growth_rate_s, y: row.stable === stable || (data.branch[k - 1]?.stable === stable) ? row.amplitude : NaN })), "x", "y", slot]),
      { xLabel: "growth rate of a small oscillation (1/s)", yLabel: "p′ / mean pressure" });
      warn("oscillation-branch-warning", data.warnings);
    }, (form) => ({ ...filledFields(form), growth_rates_s: readGrowthRates(form).growth_rates_s })],
  };

  function readGrowthRates(form) {
    const payload = formPayload(form);
    const rates = payload.growth_rates_s.split(/[\s,;]+/).filter(Boolean).map(Number);
    if (rates.length < 2 || rates.some((rate) => !Number.isFinite(rate))) {
      throw new Error("Enter at least two growth rates, separated by commas.");
    }
    return { ...payload, growth_rates_s: rates };
  }

  function renderChamberModes(data, inputs) {
    const worst = data.least_stable;
    const tangential = data.modes.find((mode) => /^1T(-a)?$/.test(mode.name));
    const shift = tangential && 100 * (tangential.rigid_frequency_hz / tangential.uniform_gas_frequency_hz - 1);
    scoped("chamber-modes", {
      ...data.chamber,
      least_stable_label: worst ? worst.name : "none in this range",
      worst_frequency_hz: worst?.frequency_hz, worst_growth_rate_s: worst?.growth_rate_s,
      verdict: worst ? (worst.stable ? "decays" : "grows: unstable") : null,
      cold_gas_shift: tangential ? `${shift > -0.05 ? "0" : shift.toFixed(1).replace("-", "−")} %` : null,
    });
    const parts = [["combustion_response", 1, "combustion response"], ["gas_generation", 2, "gas generation"],
      ["nozzle", 3, "nozzle"], ["absorbers", 4, "absorbers"]];
    const used = parts.filter(([key]) => data.modes.some((mode) => Math.abs(mode.budget[key]) > 0.5));
    // At most nine bars: the least damped modes, in order of frequency.
    const shown = [...data.modes].sort((a, b) => b.growth_rate_s - a.growth_rate_s).slice(0, 9)
      .sort((a, b) => a.frequency_hz - b.frequency_hz);
    window.labCharts.renderBars(byId("chamber-budget-chart"), shown.map((mode) => ({
      label: mode.name, segments: used.map(([key, slot, name]) => ({ value: mode.budget[key], slot, name })),
    })), { unit: "1/s", xLabel: "growth rate α (1/s); negative is damping" });
    const series = [[data.modes, "frequency_hz", "growth_rate_s", 1, { points: true }]];
    if (data.modes_without_absorbers) {
      series.push([data.modes_without_absorbers, "frequency_hz", "growth_rate_s", 3, { points: true }]);
    }
    line("chamber-plane-chart", series, { xLabel: "frequency (Hz)", yLabel: "growth rate α (1/s)" });
    byId("chamber-modes-body").replaceChildren(...data.modes.map((mode) => {
      const row = document.createElement("tr");
      const error = mode.growth_rate_total_error_s;
      const [growth, spread] = [mode.growth_rate_s, error ?? 0].map((value) => (
        formatValue(error === null ? value : Number(value.toFixed(error < 10 ? 1 : 0)), "rate")));
      const cells = [mode.name, formatValue(mode.frequency_hz, "frequency_hz"), error === null ? growth : `${growth} ± ${spread}`,
        formatValue(mode.logarithmic_decrement, "decrement"), formatValue(mode.rigid_frequency_hz, "frequency_hz"),
        formatValue(mode.uniform_gas_frequency_hz, "frequency_hz")];
      cells.forEach((text, index) => {
        const cell = document.createElement(index ? "td" : "th");
        if (!index) cell.scope = "row";
        cell.textContent = text;
        row.append(cell);
      });
      return row;
    }));
    renderEffects("chamber-effects", data.derivatives?.inputs, [["growth_rate_s_per_unit"], ["frequency_hz_per_unit"]]);
    for (const item of document.querySelectorAll("[data-module='chamber-modes'] [data-needs-absorbers]")) {
      item.hidden = !data.modes_without_absorbers;
    }
    const { sound_speed_m_s: hot } = data.chamber;
    const gas = data.gas_profile ?? [0, inputs.chamber_length_m].map((position) => ({ position_m: Number(position), sound_speed_m_s: hot }));
    line("chamber-gas-chart", [
      [gas.map((row) => ({ x: row.position_m, y: row.sound_speed_m_s / hot })), "x", "y", 1],
      ...(data.gas_profile ? [[gas, "position_m", "velocity_ratio", 2], [gas, "position_m", "burned_fraction", 3]] : []),
    ], { xLabel: "distance from the injector face (m)", yLabel: "relative to the burned gas" });
    const element = (data.passage ?? data.gas_post)?.resonances[0];
    warn("chamber-modes-warning", [...data.warnings, element ? `First resonance of the ${data.passage ? "passages" : "posts"}: ${
      formatValue(element.frequency_hz, "frequency_hz")} Hz.` : ""]);
    drawNeutralCurve(inputs);
  }

  let neutralRequest = 0;

  async function drawNeutralCurve(inputs) {
    const request = ++neutralRequest;
    const chart = byId("chamber-neutral-chart");
    chart.replaceChildren();
    // The curve asks which time lag would sustain the mode, so the response of the form does not enter.
    const responseField = /^(response|passage|post|injection|interaction|sensitive|vapor|vaporization|heat|flow|flame|element|mass|maximum)_|^derivatives$/;
    const payload = Object.fromEntries(Object.entries(inputs).filter(([name]) => !responseField.test(name)));
    const response = await fetch("/api/v1/acoustics/neutral-curve", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
      signal: AbortSignal.timeout(120_000),
    }).catch(() => null);
    const body = await response?.json().catch(() => null);
    if (request !== neutralRequest) return;
    const curves = response?.ok ? body.data.curves : [];
    // Far from the minimum the index grows without bound; the chart shows the region near it.
    const lowest = Math.min(...curves.map((curve) => curve.minimum_interaction_index ?? Infinity));
    line("chamber-neutral-chart", curves.map((curve) => [
      curve.points.filter((point) => point.interaction_index < 5 * lowest), "time_lag_s", "interaction_index",
      curve.chamber === "bare" ? 1 : 2,
    ]), { xLabel: "sensitive time lag τ (s)", yLabel: "interaction index n" });
    const relevant = curves.filter((curve) => curve.minimum_interaction_index
      && curve.chamber === (curves.some((item) => item.chamber === "absorbers") ? "absorbers" : "bare"));
    const best = relevant.sort((a, b) => a.minimum_interaction_index - b.minimum_interaction_index)[0];
    for (const key of ["minimum_interaction_index", "critical_time_lag_s"]) {
      const node = document.querySelector(`[data-module="chamber-modes"] [data-key="${key}"]`);
      node.textContent = formatValue(best?.[key], key);
    }
  }

  // A propellant pair brings its usual mixture ratio and fuel temperature.
  for (const formId of ["thrust-chamber-form", "coaxial-flame-form"]) {
    const pair = byId(formId).elements.namedItem("propellant_pair");
    pair.addEventListener("change", () => {
      const { ratio, fuelTemperature } = pair.selectedOptions[0].dataset;
      pair.form.elements.namedItem("oxidizer_fuel_ratio").value = ratio;
      if (fuelTemperature) pair.form.elements.namedItem("fuel_temperature_k").value = fuelTemperature;
    });
  }

  for (const [formId, [endpoint, render, readPayload = filledFields]] of Object.entries(renderers)) {
    const form = byId(formId);
    if (!form) continue;
    bindConditions(form);
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      calculate(form, endpoint, render, readPayload);
    });
    queueInitialSolve(form);
  }
})();
