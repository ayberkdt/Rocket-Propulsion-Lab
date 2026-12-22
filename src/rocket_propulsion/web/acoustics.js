/* Rocket Propulsion Lab — injector elements and chamber acoustics.
 *
 * This file does not calculate: every number comes from the /api/v1/injection/* and
 * /api/v1/acoustics/* endpoints (api/injection_routes.py, api/acoustics_routes.py). It shows the
 * fields that belong to the selected options, turns metres into micrometres for two axes and
 * draws. Shared functions come from app.js
 * (calculate, renderResults, renderLineChart) and visuals.js (window.labCharts).   */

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

  // Fields with data-when="name=value" or "name!=value" follow the selection of that field.
  function bindConditions(form) {
    const targets = [...form.querySelectorAll("[data-when]")];
    if (!targets.length) return;
    const sync = () => {
      for (const target of targets) {
        const [, name, operator, value] = target.dataset.when.match(/^(\w+)(!?=)(.+)$/);
        const equal = form.elements.namedItem(name).value === value;
        target.hidden = operator === "=" ? !equal : equal;
        for (const input of target.querySelectorAll("input, select")) input.disabled = Boolean(input.closest("[hidden]"));
      }
    };
    form.addEventListener("change", sync);
    sync();
  }

  // Empty optional fields are left out, so that the endpoint chooses its own value.
  function filledFields(form) {
    return Object.fromEntries(Object.entries(formPayload(form)).filter(([, value]) => value !== ""));
  }

  const renderers = {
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
        { xLabel: "frequency (Hz)", yLabel: "|G| = (p_c/ṁ)|ṁ′/p′|" });
      warn("injector-passage-warning", []);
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
    scoped("chamber-modes", {
      ...data.chamber,
      least_stable_label: worst ? worst.name : "none in this range",
      worst_frequency_hz: worst?.frequency_hz, worst_growth_rate_s: worst?.growth_rate_s,
      verdict: worst ? (worst.stable ? "decays" : "grows: unstable") : null,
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
      const cells = [mode.name, formatValue(mode.frequency_hz, "frequency_hz"), formatValue(mode.growth_rate_s, "rate"),
        formatValue(mode.logarithmic_decrement, "decrement"), formatValue(mode.rigid_frequency_hz, "frequency_hz")];
      cells.forEach((text, index) => {
        const cell = document.createElement(index ? "td" : "th");
        if (!index) cell.scope = "row";
        cell.textContent = text;
        row.append(cell);
      });
      return row;
    }));
    for (const item of document.querySelectorAll("[data-module='chamber-modes'] [data-needs-absorbers]")) {
      item.hidden = !data.modes_without_absorbers;
    }
    const passage = data.passage?.resonances[0];
    warn("chamber-modes-warning", [...data.warnings,
      passage ? `First passage resonance: ${formatValue(passage.frequency_hz, "frequency_hz")} Hz.` : ""]);
    drawNeutralCurve(inputs);
  }

  let neutralRequest = 0;

  async function drawNeutralCurve(inputs) {
    const request = ++neutralRequest;
    const chart = byId("chamber-neutral-chart");
    chart.replaceChildren();
    const ignored = new Set(["maximum_tangential_order", "response_model", "interaction_index", "sensitive_time_lag_s",
      "element_count", "injection_time_lag_s", "injection_axial_velocity_m_s", "passage_length_m", "passage_diameter_m",
      "passage_sound_speed_m_s", "passage_drop_fraction"]);
    const payload = Object.fromEntries(Object.entries(inputs).filter(([name]) => !ignored.has(name)));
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
