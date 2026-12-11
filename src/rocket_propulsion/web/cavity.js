const form = document.getElementById("cavity-form");
const submit = form.querySelector('[type="submit"]');
const message = document.getElementById("cavity-message");
const results = document.getElementById("cavity-results");
const fieldDownload = document.getElementById("cavity-field-download");
const pressureView = document.getElementById("cavity-pressure-view");
const vortexDownload = document.querySelector('[data-export="vtp"]');
const drawing = form.elements.drawing;
const drawingUnits = form.elements.dxf_units;
const unitsControl = document.getElementById("cavity-dxf-unit-control");
const drawingLayer = form.elements.dxf_layer;
const layerControl = document.getElementById("cavity-dxf-layer-control");
let revision = 0;
let current = null;

const isStepDrawing = (file) => /\.(?:step|stp)$/i.test(file.name);

function status(text, tone = "") {
  message.textContent = text;
  message.className = tone ? `form-message ${tone}` : "form-message";
}

function clearResult() {
  current = null;
  results.hidden = true;
}

function handleEdit() {
  revision++;
  const fineGrid = form.elements.nodes.value === "257";
  const incompatibleGrid = fineGrid && form.elements.method.value !== "steady-newton";
  const gridMessage = incompatibleGrid ? "The 257-node grid requires Steady Newton." : "";
  form.elements.nodes.setCustomValidity(gridMessage);
  const levels = fineGrid ? "65, 129 and 257" : "33, 65 and 129";
  document.getElementById("cavity-grid-note").textContent =
    `Compare ${levels} nodes per side with Steady Newton at the selected Reynolds number.`;
  const file = drawing.files[0];
  const hasDxf = Boolean(file && !isStepDrawing(file));
  form.elements.side_m.disabled = Boolean(file);
  drawingUnits.disabled = !hasDxf;
  unitsControl.hidden = !hasDxf;
  drawingLayer.disabled = !hasDxf;
  layerControl.hidden = !hasDxf;
  clearResult();
  status(submit.disabled
    ? "Settings changed. The previous solve is still running."
    : gridMessage || "Settings changed. Solve to refresh the field.");
}

form.addEventListener("input", handleEdit);
form.addEventListener("change", (event) => {
  if (event.target === drawing) {
    drawingUnits.value = "";
    drawingLayer.value = "";
    handleEdit();
  }
});

function drawField(id, n, intensity) {
  const canvas = document.getElementById(id);
  canvas.width = canvas.height = n;
  const context = canvas.getContext("2d");
  if (!context) throw new Error("The browser could not display the field.");
  const pixels = context.createImageData(n, n);
  for (let j = 0; j < n; j++) {
    for (let i = 0; i < n; i++) {
      const value = intensity(i, j);
      const magnitude = Math.min(1, Math.abs(value));
      const negative = value < 0;
      const index = 4 * ((n - j - 1) * n + i);
      pixels.data[index] = 20 + (negative ? 49 : 231) * magnitude;
      pixels.data[index + 1] = 27 + (negative ? 135 : 188) * magnitude;
      pixels.data[index + 2] = 44 + (negative ? 202 : 104) * magnitude;
      pixels.data[index + 3] = 255;
    }
  }
  context.putImageData(pixels, 0, 0);
}

function renderPressure(data) {
  const solved = data.pressure;
  const panel = document.getElementById("cavity-pressure");
  panel.hidden = !solved;
  if (!solved) return;
  const estimate = data.grid_study?.pressure_extrapolation;
  pressureView.closest("label").hidden = !estimate;
  const extrapolation = pressureView.value === "extrapolated" ? estimate : null;
  const pressure = extrapolation ?? solved;
  let low = Infinity, high = -Infinity;
  for (const row of pressure.interior) {
    low = Math.min(low, ...row);
    high = Math.max(high, ...row);
  }
  const scale = Math.max(Math.abs(low), Math.abs(high)) || 1;
  drawField("cavity-pressure-field", pressure.interior.length, (i, j) =>
    pressure.interior[j][i] / scale);
  document.getElementById("cavity-pressure-range").textContent =
    `${low.toPrecision(4)} to ${high.toPrecision(4)}`;
  document.getElementById("cavity-pressure-fit-row").hidden = Boolean(extrapolation);
  document.getElementById("cavity-pressure-fit").textContent = solved.gradient_fit_rms.toExponential(2);
  const additionalNodes = extrapolation?.additional_level
    ? `${extrapolation.additional_level.nodes}, ` : "";
  document.getElementById("cavity-pressure-note").textContent = extrapolation
    ? `Richardson estimate from the ${additionalNodes}${extrapolation.coarse_nodes}, ${extrapolation.medium_nodes}, and ${extrapolation.fine_nodes} grids, shown on the ${extrapolation.medium_nodes}-node grid. Pressure is zero at the cavity center and scaled by ρU².`
    : "Blue is below the interior mean and gold is above it. The map shows interior nodes with pressure scaled by ρU².";
  const comparison = pressure.spectral_comparison;
  document.getElementById("cavity-pressure-reference").hidden = !comparison;
  const profiles = comparison?.centerlines;
  const pressureErrors = (label, profile) =>
    gridSampleRow(label, [profile.rms_error, profile.maximum_absolute_error]);
  document.getElementById("cavity-pressure-reference-rows").replaceChildren(...(profiles ? [
    pressureErrors("Vertical", profiles.p_at_mid_x),
    pressureErrors("Horizontal", profiles.p_at_mid_y),
    pressureErrors(`Near lid (${comparison.near_lid.sample_count})`, comparison.near_lid),
  ] : []));
}

pressureView.addEventListener("change", () => {
  if (current) renderPressure(current);
});

function renderVortices(vortices, nodes) {
  const labels = [
    ["primary", "P", "Primary"],
    ["lower_left", "L", "Lower left"],
    ["lower_right", "R", "Lower right"],
  ];
  const hasReference = labels.some(([key]) => vortices[key]?.comparison);
  const markers = [], rows = [], legend = [];
  const pixelCenter = (coordinate) => 100 * ((nodes - 1) * coordinate + 0.5) / nodes;
  for (const [key, symbol, label] of labels) {
    const vortex = vortices[key];
    const row = document.createElement("tr");
    const heading = document.createElement("th");
    heading.scope = "row";
    heading.textContent = `${symbol} · ${label}`;
    row.append(heading);
    let position = "Unresolved";
    if (vortex) {
      const [x, y] = vortex.position_over_side;
      const marker = document.createElement("span");
      marker.className = "cavity-vortex-marker";
      marker.textContent = symbol;
      marker.style.left = `${pixelCenter(x)}%`;
      marker.style.top = `${pixelCenter(1 - y)}%`;
      markers.push(marker);
      legend.push(`${symbol} ${label.toLowerCase()}`);
      const method = vortex.location_method === "grid-node" ? " · grid node" : "";
      position = `(${x.toFixed(4)}, ${y.toFixed(4)})${method}`;
    }
    const cells = [position, vortex?.streamfunction_over_side_lid_speed.toPrecision(4) ?? "—"];
    if (hasReference) cells.push(vortex?.comparison?.position_error_over_side.toExponential(2) ?? "—");
    for (const value of cells) row.insertCell().textContent = value;
    rows.push(row);
  }
  document.getElementById("cavity-vortex-markers").replaceChildren(...markers);
  document.getElementById("cavity-vortex-rows").replaceChildren(...rows);
  document.getElementById("cavity-vortex-error-title").hidden = !hasReference;
  document.getElementById("cavity-vortex-reference").hidden = !hasReference;
  const legendNode = document.getElementById("cavity-vortex-legend");
  legendNode.hidden = !legend.length;
  legendNode.textContent = legend.join(" · ");
}

function gridSampleRow(name, samples) {
  const row = document.createElement("tr");
  const header = document.createElement("th");
  header.scope = "row";
  header.textContent = name;
  row.append(header);
  for (const value of samples) {
    const cell = document.createElement("td");
    cell.textContent = value.toPrecision(5);
    row.append(cell);
  }
  return row;
}

function renderGridStudy(study) {
  document.getElementById("cavity-grid-study").hidden = !study;
  if (!study) return;
  const columns = document.getElementById("cavity-grid-columns").children;
  study.levels.forEach((level, index) => { columns[index + 1].textContent = level.nodes; });
  const labels = {
    u_over_lid_speed: "u / U",
    v_over_lid_speed: "v / U",
    streamfunction_over_side_lid_speed: "ψ / (L U)",
  };
  const trends = {
    unresolved: "Changes within roundoff",
    oscillatory: "Oscillatory changes",
    "non-decreasing": "Changes did not decrease",
  };
  const quantities = Object.entries(study.center_estimates).map(([key, estimate]) =>
    [labels[key], estimate]);
  const difference = study.pressure_difference;
  const pressureNote = document.getElementById("cavity-grid-pressure-note");
  pressureNote.hidden = !difference;
  if (difference) {
    quantities.push(["Δp / (ρ U²)", difference.estimate]);
    pressureNote.textContent =
      `Pressure at (${difference.to_point_over_side.join(", ")}) minus pressure at (${difference.from_point_over_side.join(", ")}). Local coordinates are divided by the side length.`;
  }
  const rows = [], estimates = [];
  for (const [name, estimate] of quantities) {
    rows.push(gridSampleRow(name, estimate.samples));
    const group = document.createElement("div");
    const label = document.createElement("dt");
    label.textContent = `${name} fine-grid GCI`;
    const value = document.createElement("dd");
    if (estimate.fine_grid_gci_percent !== null) {
      value.textContent = `${estimate.fine_grid_gci_percent.toPrecision(3)}% · p ${estimate.observed_order.toFixed(2)}`;
    } else if (estimate.fine_grid_gci_absolute !== null) {
      value.textContent = `${estimate.fine_grid_gci_absolute.toPrecision(3)} absolute · p ${estimate.observed_order.toFixed(2)}`;
    } else {
      value.textContent = trends[estimate.trend];
    }
    group.append(label, value);
    estimates.push(group);
  }
  document.getElementById("cavity-grid-samples").replaceChildren(...rows);
  const ghia = study.ghia_centerline_errors;
  const ghiaRows = document.getElementById("cavity-grid-ghia");
  const ghiaHeading = ghiaRows.firstElementChild;
  ghiaRows.hidden = !ghia;
  ghiaRows.replaceChildren(ghiaHeading, ...(ghia ? [
    gridSampleRow("u / U", ghia.u_at_mid_x.rms_error),
    gridSampleRow("v / U", ghia.v_at_mid_y.rms_error),
  ] : []));
  const spectral = study.spectral_pressure_errors;
  const spectralRows = document.getElementById("cavity-grid-spectral-pressure");
  spectralRows.hidden = !spectral;
  spectralRows.replaceChildren(spectralRows.firstElementChild, ...(spectral ? [
    gridSampleRow(`Vertical (${spectral.p_at_mid_x.sample_count})`, spectral.p_at_mid_x.rms_error),
    gridSampleRow(`Horizontal (${spectral.p_at_mid_y.sample_count})`, spectral.p_at_mid_y.rms_error),
  ] : []));
  document.getElementById("cavity-grid-estimates").replaceChildren(...estimates);
  const change = study.centerline_changes.at(-1);
  document.getElementById("cavity-grid-change").textContent =
    `Largest shared centerline changes from ${change.coarse_nodes} to ${change.fine_nodes} nodes · u ${change.u_at_mid_x_maximum_absolute_change.toPrecision(3)} · v ${change.v_at_mid_y_maximum_absolute_change.toPrecision(3)}.`;
}

function renderVelocityEstimate(data) {
  const panel = document.getElementById("cavity-velocity-estimate");
  const estimate = data.grid_study?.velocity_extrapolation;
  panel.hidden = !estimate;
  if (!estimate) return;
  const { u, v, medium_nodes, fine_nodes } = estimate;
  drawField("cavity-velocity-estimate-field", medium_nodes, (i, j) => Math.hypot(u[j][i], v[j][i]));
  document.getElementById("cavity-velocity-estimate-note").textContent =
    `Projected second-order Richardson estimate at shared nodes of the ${medium_nodes} and ${fine_nodes} grids. Speed is scaled by the lid speed.`;
  document.getElementById("cavity-velocity-estimate-divergence").textContent =
    `${estimate.unprojected_interior_divergence_inf.toExponential(2)} → ${estimate.interior_divergence_inf.toExponential(2)}`;
  const comparison = estimate.spectral_comparison;
  document.getElementById("cavity-velocity-estimate-reference").hidden = !comparison;
  if (comparison) {
    const { u_at_mid_x, v_at_mid_y } = comparison.centerlines;
    const errors = ({ fine, extrapolated }) => `${fine.rms_error.toPrecision(3)} → ${extrapolated.rms_error.toPrecision(3)}`;
    document.getElementById("cavity-velocity-estimate-errors").textContent =
      `u ${errors(u_at_mid_x)} · v ${errors(v_at_mid_y)}`;
  }
  panel.querySelector("[data-export]").hidden = !data.extrapolated_velocity_vts;
}

function renderResult(data) {
  const { u, v } = data.velocity_over_lid_speed;
  drawField("cavity-field", u.length, (i, j) => Math.hypot(u[j][i], v[j][i]));
  renderVortices(data.vortices ?? {}, u.length);
  pressureView.value = "solved";
  renderPressure(data);
  const { side_m: side, rotation_deg: rotation } = data.outline_m;
  const wall = data.case.wall_closure === "jensen" ? "Jensen" : "Thom";
  const orientation = rotation ? ` Drawing rotation: ${rotation.toFixed(2)}°. VTK uses drawing coordinates.` : "";
  document.getElementById("cavity-field-note").textContent =
    `Gold marks speeds at or above the lid speed. Grid: ${data.case.nodes} × ${data.case.nodes}. Side: ${side.toPrecision(6)} m. Wall vorticity: ${wall}.${orientation}`;
  document.getElementById("cavity-residual").textContent = data.diagnostics.vorticity_residual_inf.toExponential(2);
  document.getElementById("cavity-divergence").textContent = data.diagnostics.interior_divergence_inf.toExponential(2);
  const reference = data.ghia_centerline_comparison;
  document.getElementById("cavity-reference").textContent = reference
    ? `u ${reference.u_at_mid_x.rms_error.toFixed(4)} · v ${reference.v_at_mid_y.rms_error.toFixed(4)}`
    : "Available at Re 100, 400 and 1000";
  const lines = data.centerlines;
  const rows = lines.coordinate_over_side.map((coordinate, index) => {
    const row = document.createElement("tr");
    for (const value of [coordinate, lines.u_over_lid_speed_at_mid_x[index], lines.v_over_lid_speed_at_mid_y[index]]) {
      const cell = document.createElement("td");
      cell.textContent = value.toFixed(6);
      row.append(cell);
    }
    return row;
  });
  document.getElementById("cavity-centerline").replaceChildren(...rows);
  renderGridStudy(data.grid_study);
  renderVelocityEstimate(data);
  const fieldFormat = data.msh ? "msh" : data.vts ? "vts" : "vti";
  fieldDownload.dataset.export = fieldFormat;
  fieldDownload.textContent = `Solved field (${fieldFormat.toUpperCase()})`;
  vortexDownload.disabled = !data.vtp || !Object.values(data.vortices ?? {}).some(Boolean);
  document.getElementById("cavity-extrapolated-export").hidden = !data.extrapolated_vts;
  current = data;
  results.hidden = false;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (submit.disabled) return;
  const submittedRevision = ++revision;
  clearResult();
  submit.disabled = true;
  const method = form.elements.method.value;
  const includeGridStudy = form.elements.include_grid_study.checked;
  const includePressure = form.elements.include_pressure.checked;
  const fieldFormat = form.elements.field_export.value;
  const solveMessage = method === "steady-newton"
    ? "Solving with steady Newton."
    : "Solving in pseudo-time. Fine grids can take several minutes.";
  status(includeGridStudy ? `${solveMessage} Comparing grids.` : solveMessage);
  try {
    const request = {
      reynolds: Number(form.elements.reynolds.value),
      nodes: Number(form.elements.nodes.value),
      method,
      wall_closure: form.elements.wall_closure.value,
      include_step: true,
      include_step_face: true,
      include_field: true,
      include_vtp: true,
      include_boundary_vtp: true,
      compress_boundary_vtp: true,
      [`include_${fieldFormat}`]: true,
      include_pressure: includePressure,
      include_grid_study: includeGridStudy,
      include_extrapolated_vts: includePressure && includeGridStudy,
      compress_extrapolated_vts: true,
      include_extrapolated_velocity_vts: includeGridStudy,
      compress_extrapolated_velocity_vts: true,
    };
    if (fieldFormat !== "msh") request[`compress_${fieldFormat}`] = true;
    if (includeGridStudy && request.nodes === 257) request.tolerance = 1e-7;
    const file = drawing.files[0];
    if (file) {
      if (file.size > 65_536) throw new Error("The CAD file must be 64 KiB or smaller.");
      const text = await file.text();
      if (isStepDrawing(file)) {
        request.step = text;
      } else {
        request.dxf = text;
        if (drawingUnits.value) request.dxf_units = drawingUnits.value;
        if (drawingLayer.value.trim()) request.dxf_layer = drawingLayer.value.trim();
      }
    } else {
      request.side_m = Number(form.elements.side_m.value);
    }
    if (submittedRevision !== revision) return;
    const timeout = method === "steady-newton" ? 120_000 : request.nodes === 129 ? 900_000 : 300_000;
    const response = await fetch("/api/v1/verification/cavity", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(request),
      signal: AbortSignal.timeout(timeout),
    });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error?.message ?? "The cavity could not be solved.");
    if (submittedRevision !== revision) return;
    renderResult(payload.data);
    const diagnostics = payload.data.diagnostics;
    const unit = diagnostics.method === "steady-newton" ? "Newton iterations" : "pseudo-time steps";
    status(`Converged in ${diagnostics.steps.toLocaleString("en-US")} ${unit}.`, "success");
  } catch (error) {
    if (submittedRevision === revision) status(error.message, "error");
  } finally {
    submit.disabled = false;
    if (submittedRevision !== revision) status("Settings changed. Solve to refresh the field.");
  }
});

const downloadTypes = new Map([
  ["dxf", "application/dxf"],
  ["step", "model/step"],
  ["step_face", "model/step"],
  ["vti", "application/xml"],
  ["vtp", "application/xml"],
  ["boundary_vtp", "application/xml"],
  ["vts", "application/xml"],
  ["msh", "application/octet-stream"],
  ["extrapolated_vts", "application/xml"],
  ["extrapolated_velocity_vts", "application/xml"],
]);
const downloadNames = {
  step_face: "square-cavity-surface.step",
  vtp: "square-cavity-vortices.vtp",
  boundary_vtp: "square-cavity-boundaries.vtp",
  extrapolated_vts: "square-cavity-extrapolated-pressure.vts",
  extrapolated_velocity_vts: "square-cavity-extrapolated-velocity.vts",
};

results.addEventListener("click", (event) => {
  const format = event.target.closest("[data-export]")?.dataset.export;
  const type = downloadTypes.get(format);
  if (!type || !current?.[format]) return;
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([current[format]], { type }));
  link.download = downloadNames[format] ?? `square-cavity.${format}`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 0);
});
