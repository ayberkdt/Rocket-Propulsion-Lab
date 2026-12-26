/* Rocket Propulsion Lab — heat transfer, regenerative cooling and combustion products.
 *
 * This file does not calculate: every number comes from the /api/v1/heat-*, /regen-chamber, /nozzle-layer,
 * /cooling-channels, /transpiration-cooling, /wall-life, /combustion-stability, /propellant-vaporization,
 * /fluctuating-flame, /combustion-products and /combustion-losses endpoints (api/thermal_routes.py, layer_routes.py,
 * channel_routes.py, wall_life_routes.py, flame_routes.py, combustion_dynamics_routes.py). It only
 * converts units for display (m → mm, a decimal logarithm) and draws. Shared functions come from app.js (calculate,
 * renderResults, renderLineChart, bindConditions, filledFields) and visuals.js (window.labCharts).   */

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

  function bars(id, rows, unit, xLabel) {
    window.labCharts.renderBars(byId(id), rows.map((row) => ({
      label: row.label, segments: [{ value: row.value, slot: row.slot || 1, name: row.name || "" }],
    })), { unit, xLabel });
  }

  let wallTable;
  let kitRun;
  let kitReplay;

  function kitRigPayload(form) {
    const payload = formPayload(form);
    const { nickel_inner_diameter_mm: inner, nickel_outer_diameter_mm: outer } = payload;
    delete payload.nickel_inner_diameter_mm;
    delete payload.nickel_outer_diameter_mm;
    if (inner || outer) {
      payload.nickel_dimensions = { inner_diameter_m: inner ? Number(inner) / 1000 : 0.0171 };
      if (outer) payload.nickel_dimensions.outer_diameter_m = Number(outer) / 1000;
    }
    const { upstream_ambient_coefficient: upstream, downstream_ambient_coefficient: downstream } = payload;
    delete payload.upstream_ambient_coefficient;
    delete payload.downstream_ambient_coefficient;
    if (upstream || downstream) {
      payload.unheated_ambient_heat_transfer_coefficients_w_m2_k = [Number(upstream || 0), Number(downstream || 0)];
    }
    if (payload.outlet_calorimetry_temperature_k === "") delete payload.outlet_calorimetry_temperature_k;
    if (payload.heater_input_gain === "") delete payload.heater_input_gain;
    return payload;
  }

  function renderKitReplayChannel() {
    const name = byId("kit-water-replay-channel").value;
    const channel = kitReplay?.channels.find((candidate) => candidate.channel === name);
    if (!channel) return;
    const calorimetry = kitReplay.recorded_calorimetry?.find((record) => record.outlet_channel === name);
    const modeledEnergy = calorimetry?.post_mixer_model ?? calorimetry?.nickel_model;
    const ranges = calorimetry?.measurement_ranges;
    const showRange = (range) => range == null ? null
      : `${formatValue(range.lower_j, "energy_j")} – ${formatValue(range.upper_j, "energy_j")}`;
    const mixing = kitReplay.settings?.angular_fluid_mixing_ratio;
    scoped("kit-water-replay", {
      ...kitReplay, ...kitReplay.comparison_start_state, ...kitReplay.outlet_transport,
      ...channel, ...calorimetry, ...modeledEnergy,
      modeled_energy_boundary: calorimetry?.post_mixer_model != null ? "Post-mixer measurement point" : "Nickel tube exit",
      angular_mixing_model_label: mixing != null
        ? `β = ${formatValue(mixing, "angular_fluid_mixing_ratio")}`
        : (kitReplay.settings?.angular_mixing_model === "kit_buoyancy" ? "KIT natural convection" : "Constant film coefficient"),
      pressure_observation_model_label: kitReplay.settings?.pressure_observation_model === "lumped_inertial"
        ? "Includes flow inertia" : "Instantaneous steady pressure",
      electrical_energy_range: showRange(ranges?.electrical_energy),
      water_enthalpy_gain_range: showRange(ranges?.water_enthalpy_gain),
      energy_remainder_range: showRange(ranges?.energy_remainder),
    });
    byId("kit-water-replay-start-separator").hidden = !(kitReplay.settings?.heater_separator_heat_capacity_j_k > 0);
    byId("kit-water-replay-outlet-transport").hidden = kitReplay.outlet_transport == null;
    byId("kit-water-replay-calorimetry").hidden = calorimetry == null;
    byId("kit-water-replay-energy-ranges").hidden = ranges == null;
    const missing = [...(ranges?.missing_electrical_uncertainty_channels ?? []),
      ...(ranges?.missing_water_uncertainty_channels ?? [])];
    const outside = ranges?.temperature_band_outside_table_channels ?? [];
    const unavailable = byId("kit-water-replay-energy-unavailable");
    unavailable.hidden = !missing.length && !outside.length;
    unavailable.textContent = [
      missing.length ? `Channels with missing uncertainty information (${missing.join(", ")}).` : "",
      outside.length ? `Channels whose temperature band exceeds the property table (${outside.join(", ")}).` : "",
    ].filter(Boolean).join(" ");
    byId("kit-water-replay-nickel-energy").hidden = modeledEnergy == null;
    byId("kit-water-replay-coverage").textContent = channel.uncertainty_count
      ? `${channel.within_reported_uncertainty} / ${channel.uncertainty_count}` : "No uncertainty entered";
    const pressureResponse = channel.pressure_sensor_response;
    const impulseLine = channel.pressure_impulse_line_properties;
    const hasPressureResponse = pressureResponse != null || impulseLine != null;
    const hasResponse = channel.sensor_response != null || hasPressureResponse;
    byId("kit-water-replay-model-legend").textContent = hasResponse ? "sensor estimate" : "model";
    byId("kit-water-replay-physical-legend").hidden = !hasResponse;
    byId("kit-water-replay-physical-legend").textContent = hasPressureResponse ? "physical pressure difference" : "physical temperature";
    byId("kit-water-replay-response-result").hidden = !hasResponse;
    if (pressureResponse) {
      const delay = pressureResponse.transport_delay_s > 0
        ? ` Transmission delay ${formatValue(pressureResponse.transport_delay_s, "time_s")} s.` : "";
      byId("kit-water-replay-response-result").textContent =
        `Natural frequency ${formatValue(pressureResponse.natural_frequency_hz, "frequency_hz")} Hz, damping ratio ${formatValue(pressureResponse.damping_ratio, "damping_ratio")}.${delay} RMSE for physical pressure difference ${channel.physical_rmse.toFixed(3)} Pa, with sensor response ${channel.rmse.toFixed(3)} Pa.`;
    } else if (impulseLine) {
      const waveSpeed = (line) => formatValue(line.effective_wave_speed_m_s, "velocity_m_s");
      const description = impulseLine.upstream
        ? `Wave speed in the inlet line ${waveSpeed(impulseLine.upstream)} m/s, in the exit line ${waveSpeed(impulseLine.downstream)} m/s.`
        : `Wave speed in the measurement line ${waveSpeed(impulseLine)} m/s.`;
      const head = impulseLine.hydrostatic_differential_pa
        ? ` Hydrostatic contribution ${impulseLine.hydrostatic_differential_pa.toFixed(2)} Pa.` : "";
      byId("kit-water-replay-response-result").textContent =
        `${description}${head} RMSE for pressure difference at the plug ${channel.physical_rmse.toFixed(3)} Pa, with line response ${channel.rmse.toFixed(3)} Pa.`;
    } else if (hasResponse) {
      const response = channel.sensor_response;
      const mount = response.mount_conductance_fraction > 0
        ? ` Sensor connection ${formatValue(response.mount_temperature_k, "temperature_k")} K, share of total conductance %${formatValue(100 * response.mount_conductance_fraction, "percent")}.` : "";
      byId("kit-water-replay-response-result").textContent =
        `Sensor time constant ${formatValue(response.time_constant_s, "time_s")} s. RMSE for physical temperature ${channel.physical_rmse.toFixed(3)} K, with sensor response ${channel.rmse.toFixed(3)} K.${mount}`;
    }
    const traces = [
      [channel.points, "time_s", "predicted", 1, { points: channel.count === 1 }],
      [channel.points, "time_s", "measured", 2, { points: true }],
    ];
    if (hasResponse) traces.push([channel.points, "time_s", "physical_prediction", 3, { points: channel.count === 1 }]);
    line("kit-water-replay-chart", traces, { xLabel: "t (s)", yLabel: channel.unit });
  }

  function renderKitReplayDiagnosticFrame() {
    const details = kitReplay?.diagnostics;
    if (!details) return;
    const frame = details.frames[Number(byId("kit-water-replay-diagnostic-time").value)];
    if (!frame) return;
    const active = new Set(frame.planes.filter((plane) => plane.rayleigh_to_threshold_ratio > 1).map((plane) => plane.number));
    drawKitGeometry(byId("kit-water-replay-geometry"), details.geometry, null, active);
    byId("kit-water-replay-frame-command").textContent = formatValue(frame.commanded_electrical_power_w, "power_w");
    byId("kit-water-replay-frame-contact").textContent = formatValue(frame.modeled_nickel_contact_power_w, "power_w");
    const pieceTelemetry = kitReplay.settings?.heater_command_layout === "axial_pieces";
    byId("kit-water-replay-piece-power").hidden = !pieceTelemetry;
    byId("kit-water-replay-piece-contact").hidden = !pieceTelemetry;
    if (pieceTelemetry) {
      const pieceTotals = (pieces) => pieces.map((row) => formatValue(row.reduce((sum, power) => sum + power, 0), "power_w")).join(" · ");
      byId("kit-water-replay-frame-piece-power").textContent = pieceTotals(frame.commanded_power_by_piece_w);
      byId("kit-water-replay-frame-piece-contact").textContent = pieceTotals(frame.modeled_contact_power_by_piece_w);
    }
    byId("kit-water-replay-frame-storage").textContent = formatValue(frame.modeled_stored_heater_energy_j, "energy_j");
    byId("kit-water-replay-separator").hidden = !(kitReplay.settings?.heater_separator_heat_capacity_j_k > 0);
    byId("kit-water-replay-frame-separator").textContent = formatValue(frame.modeled_stored_separator_energy_j, "energy_j");
    const axialFlows = frame.modeled_axial_heat_flow_by_sector_w;
    byId("kit-water-replay-axial").hidden = axialFlows == null;
    byId("kit-water-replay-frame-axial").textContent = axialFlows?.map((power) => formatValue(power, "power_w")).join(" · ") ?? "—";
    const inertia = frame.flow_inertia;
    byId("kit-water-replay-frame-inertia").hidden = inertia == null;
    if (inertia) {
      byId("kit-water-replay-frame-flow").textContent = formatValue(inertia.mass_flow_kg_s, "mass_flow_kg_s");
      byId("kit-water-replay-frame-flow-rate").textContent = formatValue(inertia.mass_flow_derivative_kg_s2, "mass_flow_derivative");
      byId("kit-water-replay-frame-inertial-pressure").textContent = formatValue(inertia.nickel_span_pa, "pressure_pa");
    }
    const currentChannel = kitReplay.channels.find((channel) => channel.channel === byId("kit-water-replay-channel").value);
    const point = currentChannel?.points.find((sample) => sample.time_s === frame.time_s);
    byId("kit-water-replay-frame-residual").textContent = point
      ? `${formatValue(point.residual, "residual")} ${currentChannel.unit}` : "No measurement at this time";
    const screened = frame.planes.some((plane) => plane.rayleigh_to_threshold_ratio != null);
    const activeNames = details.geometry.wall_planes.filter((plane) => active.has(plane.number)).map((plane) => plane.nickname);
    byId("kit-water-replay-active-planes").textContent = activeNames.length
      ? activeNames.join(", ") : screened ? "None" : "No threshold calculation at this time";
  }

  function renderKitReplayDiagnostics() {
    const details = kitReplay.diagnostics;
    byId("kit-water-replay-diagnostics").hidden = details == null;
    if (!details) return;
    const select = byId("kit-water-replay-diagnostic-time");
    select.replaceChildren(...details.frames.map((frame, index) => new Option(
      `${formatValue(frame.time_s, "time_s")} s`, index,
    )));
    const commandSteps = [];
    for (const command of details.power_commands) {
      const last = commandSteps.at(-1);
      if (last && last.power_kw !== command.commanded_electrical_power_w / 1000) {
        commandSteps.push({ time_s: command.time_s, power_kw: last.power_kw });
      }
      commandSteps.push({ time_s: command.time_s, power_kw: command.commanded_electrical_power_w / 1000 });
    }
    const contacts = details.frames.map((frame) => ({ time_s: frame.time_s, power_kw: frame.modeled_nickel_contact_power_w / 1000 }));
    line("kit-water-replay-contact-chart", [
      [commandSteps, "time_s", "power_kw", 1],
      [contacts, "time_s", "power_kw", 2, { points: true }],
    ], { xLabel: "t (s)", yLabel: "Power (kW)" });
    renderKitReplayDiagnosticFrame();
  }

  function drawKitGeometry(svg, geometry, selected, active = new Set()) {
    const x = (position) => 28 + (position / geometry.nickel_length_m) * 644;
    const add = (tag, attrs, label) => {
      const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
      for (const [name, value] of Object.entries(attrs)) node.setAttribute(name, value);
      if (label) node.textContent = label;
      svg.appendChild(node);
    };
    const start = x(geometry.heating_start_m);
    const end = x(geometry.heating_start_m + geometry.effective_heated_length_m);
    svg.setAttribute("viewBox", "0 0 700 106");
    svg.replaceChildren();
    for (const [from, to, diameter] of geometry.drawn_outer_diameter_spans_m ?? [[0, geometry.nickel_length_m, 0.0196]]) {
      const height = 17 * diameter / 0.0196;
      add("rect", { class: "kit-rig-tube", x: x(from), y: 47.5 - height / 2, width: x(to) - x(from), height });
    }
    add("rect", { class: "kit-rig-heated", x: start, y: 39, width: end - start, height: 17 });
    for (const plane of geometry.wall_planes) {
      const position = x(plane.from_nickel_inlet_m);
      const labelY = plane.number % 2 ? 23 : 13;
      const selectedClass = plane.number === selected ? " kit-rig-selected" : "";
      const activeClass = active.has(plane.number) ? " kit-rig-active" : "";
      add("line", { class: `kit-rig-mark${selectedClass}${activeClass}`, x1: position, x2: position, y1: labelY + 4, y2: 48 });
      add("text", { class: `kit-rig-text${selectedClass}${activeClass}`, x: position, y: labelY }, plane.nickname);
    }
    add("text", { class: "kit-rig-text", x: (28 + start) / 2, y: 75 }, "Unheated inlet");
    add("text", { class: "kit-rig-text", x: (start + end) / 2, y: 75 }, "Heated section");
    add("text", { class: "kit-rig-text", x: 28, y: 98 }, "0 m");
    add("text", { class: "kit-rig-text", x: 664, y: 98 }, `${geometry.nickel_length_m.toFixed(3)} m`);
  }

  function renderKitPlane() {
    if (!kitRun) return;
    const index = Number(byId("kit-water-plane").value) || 9;
    const plane = kitRun.planes[index - 1];
    const mixingRatio = plane.angular_fluid_mixing_ratio;
    const rayleighRatio = plane.buoyancy_rayleigh_to_threshold_ratio;
    let mixingStatus = "A constant film coefficient was used.";
    if (mixingRatio > 0 || kitRun.angular_mixing_model === "specified_ratio") {
      mixingStatus = `${plane.geometry.nickname} for circumferential heat-spreading coefficient β = ${mixingRatio.toFixed(3)}.`;
      if (rayleighRatio != null) {
        mixingStatus += ` Rayleigh number is  ${rayleighRatio.toFixed(2)} × the empirical threshold.`;
      }
    } else if (kitRun.angular_mixing_model !== "uniform_film") {
      mixingStatus = "This condition is outside the KIT calibration range. A constant film coefficient was used.";
    }
    byId("kit-water-mixing-result").textContent = mixingStatus;
    drawKitGeometry(byId("kit-water-geometry"), kitRun.geometry, index);
    line("kit-water-angle-chart", [
      [plane.inner_surface, "angle_deg", "temperature_k", 1, { points: true }],
      [plane.embedded_thermocouples, "angle_deg", "temperature_k", 2, { points: true }],
    ], { xLabel: "φ (°)", yLabel: "T (K)" });
    warn("kit-water-warning", [
      !plane.inner_wall_within_catalogue_temperature_range && "In this plane the inner surface exceeds the temperature range of the fluid property table.",
      plane.conductivity_temperature_in_measured_range === false && "In this plane the nickel conductivity was held at the limit of the measured range.",
    ]);
  }

  const renderers = {
    "heat-conduction-form": ["/api/v1/heat-conduction", (data) => {
      scoped("heat-conduction", data);
      line("conduction-history-chart", [
        [data.history, "time_s", "hot_surface_k", 1], [data.history, "time_s", "cold_surface_k", 2],
      ], { xLabel: "t (s)", yLabel: "T (K)" });
      const picks = [data.profiles[0], data.profiles[Math.floor(data.profiles.length / 2)], data.profiles[data.profiles.length - 1]];
      line("conduction-profile-chart", picks.map((profile, index) => [profile.points, "x_mm", "temperature_k", [1, 3, 2][index]]),
        { xLabel: "x (mm, from coolant face)", yLabel: "T (K)" });
      warn("conduction-warning", data.warnings || []);
    }],

    "heat-convection-form": ["/api/v1/heat-convection", (data) => {
      scoped("heat-convection", data.transport);
      line("convection-h-chart", [
        [data.sweep, "mass_flux_kg_m2_s", "gnielinski", 1],
        [data.sweep, "mass_flux_kg_m2_s", "dittus_boelter", 2],
        [data.sweep, "mass_flux_kg_m2_s", "colburn", "reference"],
      ], { xLabel: "G (kg/(m²·s))", yLabel: "h (W/(m²·K))" });
      warn("convection-warning", data.transport.warnings || []);
    }],

    "heat-radiation-form": ["/api/v1/heat-radiation", (data) => {
      scoped("heat-radiation", data);
      line("radiation-emissivity-chart", [[data.sweep, "emissivity", "wall_temperature_k", 1, { points: true }]],
        { xLabel: "ε", yLabel: "T_w (K)" });
    }],

    "kit-water-rig-form": ["/api/v1/kit-water-rig", (data) => {
      kitRun = data;
      byId("kit-outlet-calorimetry-result").hidden = data.outlet_calorimetry == null;
      scoped("kit-water-rig", { ...data, ...data.pressure_reduction, ...data.outlet_calorimetry,
        kit_outlet_temperature_k: data.downstream_unheated.outlet.temperature_k });
      const selection = byId("kit-water-plane");
      const previous = Number(selection.value) || 9;
      selection.replaceChildren(...data.planes.map(({ geometry }) =>
        new Option(`${geometry.nickname} · ${geometry.from_nickel_inlet_m.toFixed(2)} m`, geometry.number)));
      selection.value = previous;
      renderKitPlane();
      const pressure = (segment, offset) => [
        { x: offset, p: segment.inlet.pressure_pa / 1000 },
        ...segment.stations.map(({ x_m, bulk }) => ({ x: offset + x_m, p: bulk.pressure_pa / 1000 })),
      ];
      const { geometry } = data;
      const start = geometry.heating_start_m;
      const end = start + geometry.effective_heated_length_m;
      line("kit-water-pressure-chart", [
        [[...pressure(data.upstream_unheated, 0), { x: start, p: data.heated_section.inlet.pressure_pa / 1000 }], "x", "p", "reference"],
        [[...pressure(data.heated_section, start), { x: end, p: data.heated_section.outlet.pressure_pa / 1000 }], "x", "p", 1],
        [[...pressure(data.downstream_unheated, end), { x: geometry.nickel_length_m, p: data.downstream_unheated.outlet.pressure_pa / 1000 }], "x", "p", "reference"],
      ], { xLabel: "x (m, nickel tube inlet)", yLabel: "p (kPa)" });
    }, (form) => {
      const payload = kitRigPayload(form);
      if (payload.heater_layout === "individual") {
        payload.heater_powers_w = new FormData(form).getAll("sector_power_w").map(Number);
        delete payload.sector_power_w;
        delete payload.heater_layout;
      }
      return payload;
    }],

    "kit-water-transient-form": ["/api/v1/kit-water-transient", (data) => {
      const last = data.frames.at(-1);
      const rayleighRatio = last.planes[8].buoyancy_rayleigh_to_threshold_ratio;
      const heater = last.electrical_heaters;
      const formatPowers = (powers) => powers?.map((power) => formatValue(Number(power.toFixed(2)) || 0, "power_w")).join(" · ");
      scoped("kit-water-transient", { ...data, ...last, ...heater, buoyancy_rayleigh_to_threshold_ratio: rayleighRatio,
        contact_power_by_sector_text: formatPowers(heater?.contact_power_by_sector_w),
        separator_heat_flow_text: formatPowers(heater?.separator_heat_flow_by_interface_w),
        axial_heat_flow_text: formatPowers(heater?.axial_heat_flow_by_sector_w) });
      byId("kit-transient-rayleigh-result").hidden = rayleighRatio == null;
      byId("kit-transient-specified-mixing").hidden = data.angular_fluid_mixing_ratio == null;
      byId("kit-transient-dispersion-result").hidden = !(last.applied_axial_diffusivity_m2_s > 0);
      const electrical = Boolean(last.electrical_heaters);
      byId("kit-heater-stored-result").hidden = !electrical;
      byId("kit-heater-sector-contact-result").hidden = !electrical;
      byId("kit-heater-separator-result").hidden = heater?.separator_heat_flow_by_interface_w == null;
      byId("kit-heater-axial-result").hidden = heater?.axial_heat_flow_by_sector_w == null;
      byId("kit-heater-separator-energy").hidden = !(data.heater_separator_heat_capacity_j_k > 0);
      byId("kit-water-heater-power-figure").hidden = !electrical;
      const timeline = data.frames.map((frame) => {
        const pm9 = frame.planes[8];
        return { time_s: frame.time_s, outlet_k: frame.outlet_temperature_k,
          top_k: pm9.junction_temperature_k[3], bottom_k: pm9.junction_temperature_k[9],
          electrical_kw: frame.heater_power_w / 1000, contact_kw: frame.electrical_heaters?.net_contact_power_w / 1000 };
      });
      line("kit-water-transient-chart", [
        [timeline, "time_s", "outlet_k", 1], [timeline, "time_s", "top_k", 2], [timeline, "time_s", "bottom_k", 3],
      ], { xLabel: "t (s)", yLabel: "T (K)" });
      if (electrical) {
        const commanded = [];
        for (const sample of timeline) {
          const prior = commanded.at(-1);
          if (prior && prior.electrical_kw !== sample.electrical_kw) {
            commanded.push({ time_s: sample.time_s, electrical_kw: prior.electrical_kw });
          }
          commanded.push(sample);
        }
        line("kit-water-heater-power-chart", [
          [commanded, "time_s", "electrical_kw", 1], [timeline, "time_s", "contact_kw", 2],
        ], { xLabel: "t (s)", yLabel: "Power (kW)" });
      }
    }, (form) => {
      const payload = kitRigPayload(form);
      if ("sector_contact_resistance" in payload) {
        payload.heater_contact_resistances_by_sector_m2_k_w = new FormData(form).getAll("sector_contact_resistance").map(Number);
        delete payload.sector_contact_resistance;
      }
      return payload;
    }],

    "regen-form": ["/api/v1/regen-chamber", (data) => {
      scoped("regen-solver", data);
      const stations = data.stations.map((row) => ({ ...row, x_mm: row.x_m * 1000 }));
      line("regen-temperature-chart", [
        [stations, "x_mm", "hot_wall_temperature_k", 1],
        [stations, "x_mm", "cold_wall_temperature_k", 2],
        [stations, "x_mm", "coolant_temperature_k", 3],
      ], { xLabel: "x (mm, throat = 0)", yLabel: "T (K)" });
      line("regen-flux-chart", [[stations, "x_mm", "heat_flux_w_m2", 4]], { xLabel: "x (mm)", yLabel: "q (W/m²)" });
      line("regen-pressure-chart", [[stations, "x_mm", "coolant_pressure_pa", 5]], { xLabel: "x (mm)", yLabel: "p (Pa)" });
      wallTable = data.table;
      renderEffects("regen-effects", data.derivatives, [["maximum_hot_wall_temperature_k_per_unit"], ["total_heat_load_w_per_unit", 1e-3],
        ["coolant_outlet_temperature_k_per_unit"], ["coolant_pressure_drop_pa_per_unit", 1e-3]]);
      warn("regen-warning", [...(data.warnings || []), ...(data.layer?.warnings || []),
        data.layer ? `The boundary layer costs ${formatValue(data.layer.loss_s, "loss_s")} s of specific impulse.` : ""]);
    }, filledFields],

    "nozzle-layer-form": ["/api/v1/nozzle-layer", (data) => {
      const range = data.measured_heat_load_w;
      scoped("nozzle-layer", { ...data, ...data.loss,
        measured_range: range ? range.map((value) => formatValue(value, "heat_load_w")).join(" to ") : null });
      const stations = data.stations.map((row) => ({ ...row, x_mm: row.x_m * 1000 }));
      line("nozzle-layer-flux-chart", [[stations, "x_mm", "heat_flux_w_m2", 1],
        ...(data.bartz_heat_load_w === null ? [] : [[stations, "x_mm", "bartz_heat_flux_w_m2", 2]])], { xLabel: "x (mm, throat = 0)", yLabel: "q (W/m²)" });
      line("nozzle-layer-shear-chart", [[stations, "x_mm", "wall_shear_pa", 3]], { xLabel: "x (mm)", yLabel: "τ (Pa)" });
      line("nozzle-layer-thickness-chart", ["momentum", "displacement", "energy"].map((name, index) =>
        [stations.map((row) => ({ x: row.x_mm, y: row[`${name}_thickness_m`] * 1000 })), "x", "y", index + 1]), { xLabel: "x (mm)", yLabel: "thickness (mm)" });
      warn("nozzle-layer-warning", data.warnings);
    }, filledFields],

    "cooling-channels-form": ["/api/v1/cooling-channels", (data) => {
      const { robust, nominal } = data;
      scoped("cooling-channels", { ...data, robust_drop: robust.pressure_drop_pa, robust_wall: robust.wall_temperature_k,
        robust_wall_high: robust.wall_temperature_at_upper_end_k, nominal_drop: nominal.pressure_drop_pa,
        nominal_wall_high: nominal.wall_temperature_at_upper_end_k,
        deciding: [...new Set(data.limits_that_decide.map((item) => item.limit))].join(", ") || "the range of the channels" });
      const designs = [[robust, 1], [nominal, 2]];
      const along = (rows, key, scale) => (rows || []).map((row) => ({ x: row.x_m * 1000, y: row[key] * scale }));
      line("cooling-channels-wall-chart", designs.map(([design, slot]) => [along(design.stations_at_upper_end, "hot_wall_temperature_k", 1), "x", "y", slot]),
        { xLabel: "x (mm, throat = 0)", yLabel: "T (K)" });
      for (const name of ["width", "height"]) {
        line(`cooling-channels-${name}-chart`, designs.map(([design, slot]) => [along(design.channels, `${name}_m`, 1000), "x", "y", slot]),
          { xLabel: "x (mm)", yLabel: `${name} (mm)` });
      }
      warn("cooling-channels-warning", [...data.warnings, `The wall was asked to hold ${formatValue(data.highest_heat_flux_factor, "factor")} times the calculated heat flux.`]);
    }, filledFields],

    "combustion-products-form": ["/api/v1/combustion-products", (data) => {
      scoped("combustion-products", {
        ...data.dissociation,
        vacuum_specific_impulse_s: data.vacuum_specific_impulse_s,
        stoichiometric_oxidizer_fuel_ratio: data.stoichiometry.stoichiometric_oxidizer_fuel_ratio,
      });
      const chamber = data.stations[0];
      bars("products-chamber-chart", chamber.leading_species.slice(0, 8).map((row) => ({
        label: row.species.replace(/\d/g, (digit) => "₀₁₂₃₄₅₆₇₈₉"[digit]), value: row.mole_fraction, slot: 1, name: "mole fraction",
      })), "", "Mole fraction (chamber)");
      const names = { chamber: "Chamber", throat: "Throat", exit: "Exit" };
      bars("products-radical-chart", data.stations.map((station, index) => ({
        label: names[station.name] || station.name, value: station.radical_mole_fraction, slot: [4, 2, 3][index] || 1, name: "radical",
      })), "", "Total radical mole fraction");
      warn("products-warning", data.warnings || []);
    }],

    "combustion-losses-form": ["/api/v1/combustion-losses", (data) => {
      scoped("combustion-losses", { ...data.chain, ...data.finite_area_combustor });
      const chain = data.chain;
      bars("losses-chain-chart", [
        { label: "Kinetic (ODK)", value: chain.kinetic_loss_s, slot: 1 },
        { label: "Divergence (2D)", value: chain.divergence_loss_s, slot: 2 },
        { label: "Boundary layer", value: chain.boundary_layer_loss_s, slot: 3 },
        { label: "Energy release (c*)", value: chain.energy_release_loss_s, slot: 4 },
      ].map((row) => ({ ...row, name: "loss" })), "s", "Isp loss (s)");
      const kinetics = data.kinetics ? data.kinetics.stations : [];
      line("losses-radicals-chart", kinetics.length ? [
        [kinetics, "area_ratio", "x_H", 1], [kinetics, "area_ratio", "x_OH", 2],
      ] : [], { xLabel: "A/A*", yLabel: "mole fraction" });
      warn("losses-warning", data.kinetics ? data.kinetics.warnings : ["Finite-rate chemistry is for LOX/LH₂ only; kinetic efficiency was taken as 1."]);
    }],
  };

  renderers["transpiration-form"] = ["/api/v1/transpiration-cooling", (data) => {
    scoped("transpiration", data.required);
    line("transpiration-wall-chart", [[data.sweep, "coolant_mass_flux_kg_m2_s", "wall_temperature_k", 1]],
      { xLabel: "ṁ″ (kg/(m²·s))", yLabel: "wall T (K)" });
    line("transpiration-blowing-chart", [[data.sweep, "coolant_mass_flux_kg_m2_s", "blowing_correction", 2]],
      { xLabel: "ṁ″ (kg/(m²·s))", yLabel: "h/h*" });
    warn("transpiration-warning", data.warnings || []);
  }];

  renderers["combustion-stability-form"] = ["/api/v1/combustion-stability", (data) => {
    const chug = data.chugging;
    const oneT = data.modes.find((mode) => mode.name === "1T");
    scoped("combustion-stability", {
      verdict: chug.unconditionally_stable ? "unconditionally stable (K ≤ 1)" : (chug.stable ? "stable" : "unstable"),
      gain: chug.gain,
      critical_time_lag_s: chug.critical_time_lag_s,
      neutral_frequency_hz: chug.neutral_frequency_hz,
      residence_time_s: data.chamber.residence_time_s,
      first_tangential_hz: oneT ? oneT.frequency_hz : null,
    });
    bars("stability-modes-chart", data.modes.slice(0, 8).map((mode, index) => ({
      label: mode.name, value: mode.frequency_hz, slot: mode.name.includes("T") || mode.name.includes("R") ? 2 : 1,
      name: mode.name.includes("T") || mode.name.includes("R") ? "transverse/mixed" : "longitudinal",
    })), "Hz", "Frequency (Hz)");
    line("stability-nyquist-chart", [[data.nyquist.curve, "real", "imaginary", 1]],
      { xLabel: "Re f(iω)", yLabel: "Im f(iω)" });
    const zeros = data.nyquist.right_half_plane_zeros;
    warn("stability-warning", [`Nyquist: in the right half-plane ${zeros} root${zeros ? " (unstable)" : ""}; the −1 point must not be encircled. Rigid feed; use feed_coupled_stability in the Python API for feed-line resonances.`]);
  }];

  renderers["fluctuating-flame-form"] = ["/api/v1/fluctuating-flame", (data) => {
    const mean = data.mean.flamelet ?? data.mean.equilibrium;
    scoped("fluctuating-flame", { ...data, mean_k: mean.temperature_k, at_the_mean_k: mean.temperature_at_the_mean_k,
      lost_k: mean.temperature_at_the_mean_k - mean.temperature_k, equilibrium_mean_k: data.mean.equilibrium.temperature_k,
      hottest_k: data.highest.flamelet, equilibrium_hottest_k: data.highest.equilibrium, extinction_1_s: data.extinction?.dissipation_1_s });
    line("fluctuating-flame-chart", [["flamelet_k", 1], ["equilibrium_k", 2], ["unreacted_k", 3]].map(([y, slot]) => [
      data.profile.map((row) => ({ x: row.mixture_fraction, y: row[y] ?? NaN })), "x", "y", slot]),
    { xLabel: "mass of hydrogen over all", yLabel: "T (K)" });
    line("fluctuating-flame-mixture-chart", [[data.distribution, "mixture_fraction", "probability_density", 1]],
      { xLabel: "mass of hydrogen over all", yLabel: "probability density" });
    warn("fluctuating-flame-warning", data.warnings);
  }];

  renderers["wall-life-form"] = ["/api/v1/wall-life", (data) => {
    scoped("wall-life", data.life);
    line("wall-life-chart", [["narloy_z", 1], ["ofhc_copper", 2], ["amzirc_half_hard", 3]].map(([y, slot]) => [
      data.curve.map((row) => ({ x: row.hot_side_temperature_k, y: row[y] > 0 ? Math.log10(row[y]) : NaN })), "x", "y", slot]),
    { xLabel: "hot side of the wall (K)", yLabel: "log₁₀ of the firings" });
    warn("wall-life-warning", data.warnings);
  }, filledFields];

  renderers["propellant-vaporization-form"] = ["/api/v1/propellant-vaporization", (data) => {
    scoped("propellant-vaporization", { ...data.result, oxidizer_generalized_length_m: data.oxidizer_generalized_length_m,
      fuel_generalized_length_m: data.fuel_generalized_length_m });
    line("vaporization-length-chart", [
      [data.sweep, "chamber_length_m", "oxidizer_percent_vaporized", 1],
      [data.sweep, "chamber_length_m", "fuel_percent_vaporized", 2],
    ], { xLabel: "L (m)", yLabel: "vaporized mass (%)" });
    warn("vaporization-warning", data.properties.fuel ? [] : ["Hydrogen is injected as a gas; it is treated as fully vaporized."]);
  }];

  byId("kit-water-plane")?.addEventListener("change", renderKitPlane);
  byId("kit-water-replay-channel")?.addEventListener("change", () => {
    renderKitReplayChannel();
    renderKitReplayDiagnosticFrame();
  });
  byId("kit-water-replay-diagnostic-time")?.addEventListener("change", renderKitReplayDiagnosticFrame);
  byId("kit-water-replay-form")?.addEventListener("submit", (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    calculate(form, "/api/v1/kit-water-replay", (data) => {
      kitReplay = data;
      const channels = byId("kit-water-replay-channel");
      channels.replaceChildren(...data.channels.map((channel) =>
        new Option(`${channel.channel} · ${channel.unit}`, channel.channel)));
      byId("kit-water-replay-figure").hidden = false;
      renderKitReplayChannel();
      renderKitReplayDiagnostics();
    }, async () => {
      const input = form.elements.namedItem("replay_file");
      const [file] = input.files;
      const [csvFile] = form.elements.namedItem("telemetry_file").files;
      if (!file) throw new Error("Select a JSON settings file.");
      if (file.size + (csvFile?.size || 0) >= 1024 * 1024) throw new Error("Total file size must be under 1 MB.");
      let payload;
      try {
        payload = JSON.parse(await file.text());
      } catch {
        throw new Error("File does not contain valid JSON.");
      }
      if (!payload || typeof payload !== "object" || Array.isArray(payload)) throw new Error("JSON must contain a settings object.");
      if (!("include_diagnostics" in payload)) payload.include_diagnostics = true;
      if (csvFile) {
        if ("samples" in payload || "telemetry_csv" in payload) throw new Error("Provide the measurements in a file.");
        payload.telemetry_csv = await csvFile.text();
      }
      return payload;
    });
  });
  const kitFrictionModel = byId("kit-water-rig-form")?.elements.namedItem("pressure_friction_model");
  kitFrictionModel?.addEventListener("change", () => {
    kitFrictionModel.form.elements.namedItem("nickel_absolute_roughness_m").disabled = kitFrictionModel.value !== "colebrook";
  });
  const kitLayout = byId("kit-water-rig-form")?.elements.namedItem("heater_layout");
  kitLayout?.addEventListener("change", () => {
    const individual = kitLayout.value === "individual";
    kitLayout.form.elements.namedItem("heater_flux_w_m2").disabled = individual;
    const sectorPowers = byId("kit-water-sector-powers");
    sectorPowers.hidden = !individual;
    sectorPowers.querySelectorAll("input").forEach((input) => { input.disabled = !individual; });
  });
  const kitHeaterMode = byId("kit-water-transient-form")?.elements.namedItem("heater_input_mode");
  const kitAdvection = byId("kit-water-transient-form")?.elements.namedItem("advection_scheme");
  kitAdvection?.addEventListener("change", () => {
    kitAdvection.form.elements.namedItem("outlet_temperature_model").disabled = kitAdvection.value === "implicit_upwind";
  });
  const kitDispersionModel = byId("kit-water-transient-form")?.elements.namedItem("axial_dispersion_model");
  kitDispersionModel?.addEventListener("change", () => {
    kitDispersionModel.form.elements.namedItem("axial_thermal_diffusivity_m2_s").disabled = kitDispersionModel.value === "taylor";
  });
  const kitContactMode = byId("kit-contact-mode");
  function syncKitContact() {
    const electrical = kitHeaterMode.value === "electrical";
    const individual = electrical && kitContactMode.value === "sector";
    byId("kit-contact-sector-option").hidden = !electrical;
    const sectorValues = byId("kit-contact-sector-values");
    sectorValues.hidden = !individual;
    sectorValues.querySelectorAll("input").forEach((input) => { input.disabled = !individual; });
    kitHeaterMode.form.elements.namedItem("heater_contact_resistance_m2_k_w").disabled = !electrical || individual;
    kitHeaterMode.form.elements.namedItem("heater_separator_conductance_w_k").disabled = !electrical;
    kitHeaterMode.form.elements.namedItem("heater_separator_heat_capacity_j_k").disabled = !electrical;
    kitHeaterMode.form.elements.namedItem("heater_axial_conductance_w_k").disabled = !electrical;
    kitHeaterMode.form.elements.namedItem("heater_axial_cells_per_piece").disabled = !electrical;
    kitHeaterMode.form.elements.namedItem("heater_aluminum_conductivity_w_m_k").disabled = !electrical;
    kitHeaterMode.form.elements.namedItem("heater_radial_model").disabled = !electrical;
    byId("kit-heater-separator-control").hidden = !electrical;
    byId("kit-heater-contact-note").hidden = !electrical || individual;
  }
  kitContactMode?.addEventListener("change", syncKitContact);
  kitHeaterMode?.addEventListener("change", () => {
    const electrical = kitHeaterMode.value === "electrical";
    const angularMixing = kitHeaterMode.form.elements.namedItem("angular_mixing_model");
    angularMixing.querySelector('option[value="kit_calibrated"]').disabled = electrical;
    if (electrical && angularMixing.value === "kit_calibrated") angularMixing.value = "uniform_film";
    syncKitContact();
  });
  for (const id of ["kit-water-rig-form", "kit-water-transient-form"]) {
    const form = byId(id);
    const model = form?.elements.namedItem("angular_mixing_model");
    model?.addEventListener("change", () => {
      const ratio = form.elements.namedItem("angular_fluid_mixing_ratio");
      ratio.disabled = model.value !== "specified_ratio";
      ratio.closest("div").hidden = ratio.disabled;
    });
  }

  byId("regen-table-export").addEventListener("click", () => {
    if (wallTable) downloadText("cooled-wall.csv", wallTable, "text/csv;charset=utf-8");
  });

  // These take long; they start when they are asked for.
  const waiting = new Set(["kit-water-transient-form", "cooling-channels-form"]);
  for (const [formId, [endpoint, render, readPayload]] of Object.entries(renderers)) {
    const form = byId(formId);
    if (!form) continue;
    bindConditions(form);
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      calculate(form, endpoint, render, readPayload);
    });
    if (!waiting.has(formId)) queueInitialSolve(form);
  }
})();
