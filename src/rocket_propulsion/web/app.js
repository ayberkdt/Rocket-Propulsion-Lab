// Results: six significant digits (no excess precision), decimal point, thousands grouped.
const numberFormatter = new Intl.NumberFormat("en-US", {
  maximumSignificantDigits: 6,
});

function formatValue(value, key) {
  if (value === null || value === undefined) return "—";
  if (typeof value === "string") {
    const labels = {
      adapted: "ideally expanded",
      underexpanded: "underexpanded",
      overexpanded: "overexpanded",
      compression: "compression",
      expansion: "expansion",
      "no-flow": "no flow",
      unchoked: "unchoked",
      "just-choked": "newly choked",
      "internal-normal-shock": "normal shock in the nozzle",
      "shock-at-exit": "normal shock at exit",
      design: "design point",
      target_reached: "target reached",
      tank_reserve: "tank reserve",
      dry_mass_floor: "dry mass limit",
      maximum_duration: "maximum duration",
      minimum_supply_pressure: "lowest feed pressure",
      liquid: "liquid",
      vapor: "vapor",
      supercritical: "supercritical",
      propellant_reserve: "propellant reserve",
    };
    return labels[value] || value;
  }
  if (key.endsWith("_deg")) return `${numberFormatter.format(value)}°`;
  const magnitude = Math.abs(value);
  if ((magnitude > 0 && magnitude < 1e-5) || magnitude >= 1e7) {
    const [mantissa, exponent] = Number(value).toExponential(6).split("e");
    const power = [...String(Number(exponent))].map((digit) => SUPERSCRIPT_DIGITS[digit]).join("");
    return `${mantissa}×10${power}`;
  }
  return numberFormatter.format(value);
}

function formPayload(form) {
  const payload = Object.fromEntries(new FormData(form).entries());
  if (form.id === "loss-budget-form" && "correlation_matrix" in payload) {
    payload.correlation_matrix = JSON.parse(payload.correlation_matrix);
  }
  return payload;
}

// Fields with data-when="name=value", "name=value|other" or "name!=value" follow the selection of that field.
function bindConditions(form) {
  const targets = [...form.querySelectorAll("[data-when]")];
  if (!targets.length) return;
  const sync = () => {
    for (const target of targets) {
      const [, name, operator, value] = target.dataset.when.match(/^(\w+)(!?=)(.+)$/);
      const equal = value.split("|").includes(form.elements.namedItem(name).value);
      target.hidden = operator === "=" ? !equal : equal;
    }
    for (const input of form.querySelectorAll("[data-when] :is(input, select, textarea)")) {
      input.disabled = Boolean(input.closest("[data-when][hidden]"));
    }
  };
  form.addEventListener("change", sync);
  sync();
}

// Empty optional fields are left out, so that the endpoint chooses its own value. Tables become lists of rows.
function filledFields(form) {
  return Object.fromEntries(Object.entries(formPayload(form)).filter(([, value]) => value !== "").map(([name, value]) =>
    [name, form.elements.namedItem(name).tagName === "TEXTAREA" ? readTable(form.elements.namedItem(name)) : value]));
}

function readTable(field) {
  const rows = field.value.split("\n").map((text) => text.trim()).filter(Boolean)
    .map((text) => text.split(/[\s,;]+/).filter(Boolean).map(Number));
  if (rows.some((row) => row.length !== rows[0].length || row.some((value) => !Number.isFinite(value)))) {
    throw new Error("Each row of the table needs the same number of values, separated by commas or spaces, with a decimal point.");
  }
  return rows;
}

function announceResult(form, data) {
  // Lets the visual layer (visuals.js) draw extra charts from the same API result.
  form.dispatchEvent(new CustomEvent("calculated", { bubbles: true, detail: data }));
}

function apiErrorMessage(payload, fallback) {
  if (typeof payload?.error === "string") return payload.error;
  if (payload?.error?.message) return payload.error.message;
  return fallback;
}

function renderResults(module, data) {
  module.querySelectorAll("[data-key]").forEach((element) => {
    // A nested workbench owns its own fields: re-solving the normal shock must not
    // overwrite the oblique-shock results that share keys such as downstream_mach.
    if (element.closest("[data-module]") !== module) return;
    const key = element.dataset.key;
    element.textContent = formatValue(data[key], key);
  });
}

const SVG_NAMESPACE = "http://www.w3.org/2000/svg";

function svgElement(tag, attributes = {}, text = "") {
  const element = document.createElementNS(SVG_NAMESPACE, tag);
  for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
  if (text) element.textContent = text;
  return element;
}

const INPUT_LABELS = {
  chamber_pressure_pa: "Chamber pressure (Pa)", oxidizer_fuel_ratio: "Mixture ratio", chamber_radius_m: "Chamber radius (m)",
  chamber_length_m: "Cylindrical length (m)", contraction_ratio: "Contraction ratio", convergent_half_angle_deg: "Convergent half-angle",
  sound_speed_factor: "Sound speed factor", combustion_length_m: "Flame length (m)", interaction_index: "Interaction index n",
  sensitive_time_lag_s: "Sensitive time lag (s)", absorber_tuning_frequency_hz: "Tuning of the absorbers (Hz)",
  absorber_diameter_m: "Aperture diameter (m)", absorber_position_m: "Slot centre from the face (m)", throat_area_m2: "Throat area (m²)",
  area_ratio: "Area ratio", coolant_inlet_temperature_k: "Coolant inlet temperature (K)", coolant_inlet_pressure_pa: "Coolant inlet pressure (Pa)",
  coolant_mass_flow_kg_s: "Coolant flow (kg/s)", channel_width_m: "Channel width (m)", channel_height_m: "Channel height (m)",
  hot_wall_thickness_m: "Hot wall thickness (m)", roughness_m: "Roughness (m)", channel_helix_angle_deg: "Helix angle",
  heat_flux_factor: "True / calculated heat flux",
};

// One row per input with the change that 1 % more of it makes; largest effect on the first quantity on top.
function renderEffects(id, rows, columns) {
  const container = document.getElementById(id);
  container.hidden = !rows?.length;
  if (container.hidden) return;
  const effect = (row, [key, scale = 1]) => 0.01 * row.value * row[key] * scale;
  const sorted = [...rows].sort((a, b) => Math.abs(effect(b, columns[0])) - Math.abs(effect(a, columns[0])));
  container.querySelector("tbody").replaceChildren(...sorted.map((row) => {
    const line = document.createElement("tr");
    const texts = [INPUT_LABELS[row.input] ?? row.input, formatValue(row.value, row.input),
      ...columns.map((column) => tickFormatter.format(Number(effect(row, column).toPrecision(3))).replace("-", "−"))];
    texts.forEach((text, index) => {
      const cell = document.createElement(index ? "td" : "th");
      if (!index) cell.scope = "row";
      cell.textContent = text;
      line.append(cell);
    });
    return line;
  }));
}

const tickFormatter = new Intl.NumberFormat("en-US", { maximumSignificantDigits: 4 });
const SUPERSCRIPT_DIGITS = { "-": "⁻", 0: "⁰", 1: "¹", 2: "²", 3: "³", 4: "⁴", 5: "⁵", 6: "⁶", 7: "⁷", 8: "⁸", 9: "⁹" };

function chartTick(value) {
  // Decimal point on every axis; very large or small ticks use m×10ⁿ, never "e+".
  const magnitude = Math.abs(value);
  if (magnitude >= 1e9 || (magnitude > 0 && magnitude < 0.001)) {
    const [mantissa, exponent] = value.toExponential(1).split("e");
    const power = [...String(Number(exponent))].map((digit) => SUPERSCRIPT_DIGITS[digit]).join("");
    return `${mantissa}×10${power}`;
  }
  return tickFormatter.format(Number(value.toPrecision(4)));
}

// Series classes map onto the Sunumatik chart theme slots (chart-theme.css):
// colour from --color-data-N, plus a dash pattern per slot so colour is never the only cue.
const SERIES_SLOTS = { "series-1": "1", "series-2": "2", "series-3": "3" };

function seriesAttributes(className) {
  const slot = SERIES_SLOTS[className];
  const attributes = { class: `chart-line series-line ${className}` };
  if (slot) attributes["data-series-slot"] = slot;
  return attributes;
}

function chartAxis(values, paddingFraction) {
  let minimum = Infinity;
  let maximum = -Infinity;
  for (const value of values) {
    minimum = Math.min(minimum, value);
    maximum = Math.max(maximum, value);
  }
  const scale = Math.max(Math.abs(minimum), Math.abs(maximum)) || 1;
  let lower = minimum / scale;
  let upper = maximum / scale;
  const padding = (upper - lower || 1) * paddingFraction;
  const finiteLimit = Number.MAX_VALUE / scale;
  lower = Math.max(-finiteLimit, lower - padding);
  upper = Math.min(finiteLimit, upper + padding);
  return {
    fraction: value => (value / scale - lower) / (upper - lower),
    // Axis ticks are approximate display values. Keep their final conversion
    // finite even at the last binary cell; model values are never changed.
    tick: fraction => Math.max(-Number.MAX_VALUE, Math.min(Number.MAX_VALUE,
      ((1 - fraction) * lower + fraction * upper) * scale)),
  };
}

function axisTicks(axis, { count = 5, integer = false } = {}) {
  // Round 1–2–2.5–5 steps in real units with one decimal count per axis. When the
  // padded range is not a finite real span (±MAX_VALUE, subnormal), fall back to
  // six evenly spaced fractions so every coordinate and label stays finite.
  const lower = axis.tick(0);
  const upper = axis.tick(1);
  const span = upper - lower;
  const power = Number.isFinite(span) && span > 0 ? 10 ** Math.floor(Math.log10(span / count)) : 0;
  const magnitude = Math.max(Math.abs(lower), Math.abs(upper));
  if (!Number.isFinite(power) || power === 0 || magnitude >= 1e9 || magnitude < 1e-3) {
    return [0, 0.2, 0.4, 0.6, 0.8, 1].map((fraction) => ({ fraction, label: chartTick(axis.tick(fraction)) }));
  }
  const niceStep = [1, 2, 2.5, 5, 10].map((factor) => factor * power).find((candidate) => span / candidate <= count + 1);
  // Discrete x (stage, term, sample index) never shows fractional ticks.
  const step = integer ? Math.max(1, Math.ceil(niceStep)) : niceStep;
  // Large axes (≥ 10⁵) share one engineering power of ten so labels stay short: 2.5×10⁶.
  const exponent = magnitude >= 1e5 ? 3 * Math.floor(Math.log10(magnitude) / 3) : 0;
  const unit = 10 ** exponent;
  const suffix = exponent ? `×10${[...String(exponent)].map((digit) => SUPERSCRIPT_DIGITS[digit]).join("")}` : "";
  const scaledStep = step / unit;
  const decimals = Math.max(0, -Math.floor(Math.log10(scaledStep) + 1e-9))
    + (Math.abs(step / power - 2.5) < 1e-9 ? 1 : 0);
  const formatter = new Intl.NumberFormat("en-US", { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
  const ticks = [];
  for (let index = Math.ceil(lower / step - 1e-9); index * step <= upper + step * 1e-9; index += 1) {
    const value = index * step;
    const label = value === 0 ? "0" : `${formatter.format(value / unit)}${suffix}`;
    ticks.push({ fraction: (value - lower) / span, label });
  }
  return ticks;
}

function renderLineChart(svg, series, { xLabel, yLabel }) {
  const width = 720;
  const height = 280;
  const margin = { top: 16, right: 20, bottom: 48, left: 72 };
  const plotWidth = width - margin.left - margin.right;
  const plotHeight = height - margin.top - margin.bottom;
  const allPoints = series.flatMap((item) => item.data.map((point) => ({
    x: Number(point[item.x]),
    y: Number(point[item.y]),
  }))).filter((point) => Number.isFinite(point.x) && Number.isFinite(point.y));
  svg.replaceChildren();
  if (!allPoints.length) return;

  const xAxis = chartAxis(allPoints.map(point => point.x), 0.03);
  const yAxis = chartAxis(allPoints.map(point => point.y), 0.08);
  const xScale = value => margin.left + xAxis.fraction(value) * plotWidth;
  const yScale = value => margin.top + plotHeight - yAxis.fraction(value) * plotHeight;
  svg.setAttribute("viewBox", `0 0 ${width} ${height}`);

  for (const { fraction, label } of axisTicks(xAxis, { integer: series.some((item) => item.points && item.data.every((point) => Number.isInteger(Number(point[item.x])))) })) {
    const x = margin.left + fraction * plotWidth;
    svg.append(
      svgElement("line", { x1: x, y1: margin.top, x2: x, y2: margin.top + plotHeight, class: "chart-grid-line" }),
      svgElement("text", { x, y: margin.top + plotHeight + 20, "text-anchor": "middle", class: "chart-tick" }, label),
    );
  }
  for (const { fraction, label } of axisTicks(yAxis)) {
    const y = margin.top + (1 - fraction) * plotHeight;
    svg.append(
      svgElement("line", { x1: margin.left, y1: y, x2: margin.left + plotWidth, y2: y, class: "chart-grid-line" }),
      svgElement("text", { x: margin.left - 10, y: y + 4, "text-anchor": "end", class: "chart-tick" }, label),
    );
  }
  svg.append(
    svgElement("line", { x1: margin.left, y1: margin.top + plotHeight, x2: margin.left + plotWidth, y2: margin.top + plotHeight, class: "chart-axis" }),
    svgElement("line", { x1: margin.left, y1: margin.top, x2: margin.left, y2: margin.top + plotHeight, class: "chart-axis" }),
    svgElement("text", { x: margin.left + plotWidth / 2, y: height - 8, "text-anchor": "middle", class: "chart-axis-title" }, xLabel),
    svgElement("text", { x: 16, y: margin.top + plotHeight / 2, "text-anchor": "middle", transform: `rotate(-90 16 ${margin.top + plotHeight / 2})`, class: "chart-axis-title" }, yLabel),
  );

  series.forEach((item, index) => {
    const className = item.className || `series-${index + 1}`;
    if (item.points) {
      // Discrete x (stage, loss term, sample index): markers, not a line between categories.
      for (const point of item.data) {
        const x = Number(point[item.x]);
        const y = Number(point[item.y]);
        if (!Number.isFinite(x) || !Number.isFinite(y)) continue;
        const marker = seriesAttributes(className);
        marker.class = `series-marker ${className}`;
        svg.append(svgElement("circle", { ...marker, cx: xScale(x).toFixed(2), cy: yScale(y).toFixed(2), r: 4 }));
      }
      return;
    }
    let drawing = false;
    const parts = [];
    for (const point of item.data) {
      const x = Number(point[item.x]);
      const y = Number(point[item.y]);
      if (!Number.isFinite(x) || !Number.isFinite(y)) { drawing = false; continue; }
      parts.push(`${drawing ? "L" : "M"}${xScale(x).toFixed(2)},${yScale(y).toFixed(2)}`);
      drawing = true;
    }
    const path = parts.join(" ");
    svg.append(svgElement("path", { d: path, ...seriesAttributes(className) }));
  });
  // Scales and data for the pointer read-out and state markers (visuals.js).
  svg.__chart = {
    xScale, yScale, xLabel, yLabel,
    plot: { left: margin.left, top: margin.top, width: plotWidth, height: plotHeight },
    series: series.map((item, index) => ({
      className: item.className || `series-${index + 1}`,
      points: item.data.map((point) => ({ x: Number(point[item.x]), y: Number(point[item.y]) }))
        .filter((point) => Number.isFinite(point.x) && Number.isFinite(point.y)),
    })),
  };
}

function renderPolytropicCharts(data) {
  renderLineChart(
    document.getElementById("pv-chart"),
    [{ data: data.path, x: "specific_volume_m3_kg", y: "pressure_pa", className: "series-1" }],
    { xLabel: "v (m³/kg)", yLabel: "p (Pa)" },
  );
  renderLineChart(
    document.getElementById("ts-chart"),
    [{ data: data.path, x: "entropy_change_j_kg_k", y: "temperature_k", className: "series-2" }],
    { xLabel: "Δs (J/kg·K)", yLabel: "T (K)" },
  );
}

let latestGeometryExports = null;

function renderGeometryExportScope(exports) {
  const units = exports?.coordinate_unit === "m"
    ? "Coordinates in metres: select meters as the unit when importing the STL. The STEP file carries its unit, millimetres."
    : "STL files carry no unit: verify the import unit.";
  document.getElementById("geometry-export-scope-note").textContent =
    `STL: surface of the closed flow volume — no wall thickness or manufacturing drawing. STEP: solid with smooth surfaces, the flow volume or the wall around it. ${units} Physical validation of flow and hardware is open. In the SVG view the axes scale separately.`;
}

function renderGeometryComparison(records = []) {
  const body = document.getElementById("geometry-comparison-body");
  body.replaceChildren();
  records.forEach((record) => {
    const row = document.createElement("tr");
    [
      record.contour,
      formatValue(record.diverging_length_m, "diverging_length_m"),
      formatValue(record.surface_area_m2, "surface_area_m2"),
      formatValue(record.estimated_divergence_efficiency, "estimated_divergence_efficiency"),
      formatValue(record.exit_flow_angle_deg, "exit_flow_angle_deg"),
      record.mean_exit_mach == null ? "—" : `${record.mean_exit_mach.toFixed(2)} ± ${record.mean_exit_mach_error.toFixed(2)}`,
      record.exit_samples?.length
        ? record.exit_samples.map((sample) => `${sample.mach.toFixed(2)} ± ${sample.mach_error.toFixed(2)}`).join(" / ") : "—",
      record.minimum_total_pressure_ratio == null ? "—" : record.minimum_total_pressure_ratio.toFixed(2),
    ].forEach((value) => row.append(textElement("td", value)));
    body.append(row);
  });
}

function renderNozzleGeometry(data) {
  const mirrored = data.stations.map((point) => ({ ...point, mirrored_radius_m: -point.radius_m }));
  renderLineChart(
    document.getElementById("nozzle-characteristic-chart"),
    (data.characteristic_lines || []).map((line) => ({
      data: line,
      x: "x_m",
      y: "radius_m",
      className: "series-1",
    })),
    { xLabel: "x (m)", yLabel: "r (m)" },
  );
  renderLineChart(
    document.getElementById("nozzle-contour-chart"),
    [
      { data: data.stations, x: "x_m", y: "radius_m", className: "series-neutral" },
      { data: mirrored, x: "x_m", y: "mirrored_radius_m", className: "series-neutral" },
    ],
    { xLabel: "x (m)", yLabel: "r (m)" },
  );
  renderLineChart(
    document.getElementById("nozzle-mach-chart"),
    [{ data: data.stations, x: "x_m", y: "mach", className: "series-1" }],
    { xLabel: "x (m)", yLabel: "Mach" },
  );
  renderLineChart(
    document.getElementById("nozzle-state-chart"),
    [
      { data: data.stations, x: "x_m", y: "pressure_total_ratio", className: "series-1" },
      { data: data.stations, x: "x_m", y: "temperature_total_ratio", className: "series-2" },
      { data: data.exit_flow?.wall_samples || [], x: "x_m", y: "pressure_total_ratio", className: "series-3" },
    ],
    { xLabel: "x (m)", yLabel: "Static / total" },
  );
  latestGeometryExports = data.exports || null;
  renderGeometryExportScope(latestGeometryExports);
  renderGeometryComparison(data.comparison);
}

async function downloadGeometryExport(format) {
  const form = document.getElementById("geometry-form");
  const isCurrent = currentCalculation(form);
  if (!isCurrent()) return;
  if (!latestGeometryExports?.[format]) {
    const payload = formPayload(form);
    payload.include_exports = "true";
    payload.include_comparison = "false";
    const response = await fetch("/api/v1/nozzle-contour", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(apiErrorMessage(result, "Export could not be generated."));
    if (!isCurrent()) return;
    latestGeometryExports = result.data.exports;
    renderGeometryExportScope(latestGeometryExports);
  }
  const mediaTypes = {
    csv: "text/csv;charset=utf-8",
    svg: "image/svg+xml;charset=utf-8",
    dxf: "application/dxf;charset=utf-8",
    stl: "model/stl;charset=utf-8",
    step: "model/step;charset=utf-8",
  };
  const content = latestGeometryExports?.[format];
  if (typeof content !== "string" || !content) throw new Error("The result has no export in this format.");
  downloadText(`rocket-nozzle.${format}`, content, mediaTypes[format]);
}

function renderLossBudget(data) {
  document.getElementById("loss-band-low").textContent = formatValue(data.delivered_thrust_band_n[0], "thrust_n");
  document.getElementById("loss-band-high").textContent = formatValue(data.delivered_thrust_band_n[1], "thrust_n");
  const ispBand = data.delivered_specific_impulse_band_s || [];
  document.getElementById("loss-isp-band-low").textContent = formatValue(ispBand[0], "specific_impulse_s");
  document.getElementById("loss-isp-band-high").textContent = formatValue(ispBand[1], "specific_impulse_s");
  const basis = data.operating_basis === "fixed-pressure-area"
    ? "Fixed Pc × At: c*, flow and thrust coefficients act separately; real-gas nozzle flow is not solved."
    : "Fixed flow rate: the \"discharge\" multiplier scales F and Isp; it is not the real throat discharge coefficient.";
  const warnings = (data.warnings || []).map(w => `
${w.message}`).join("");
  document.getElementById("loss-scope-note").textContent = `${basis} Flow ratio ${formatValue(data.mass_flow_ratio, "mass_flow_ratio")}. Bands are first-order covariance, not a validated confidence/coverage interval.${warnings}`;
  const terms = data.terms.map((term, index) => ({ ...term, index: index + 1 }));
  renderLineChart(
    document.getElementById("loss-budget-chart"),
    [{ data: terms, x: "index", y: "thrust_loss_n", className: "series-2", points: true }],
    { xLabel: "Term order", yLabel: "Thrust loss (N)" },
  );
}

function renderTwoPhaseBand(data) {
  document.getElementById("two-phase-thrust-low").textContent = formatValue(data.thrust_range_n[0], "thrust_n");
  document.getElementById("two-phase-thrust-high").textContent = formatValue(data.thrust_range_n[1], "thrust_n");
  document.getElementById("two-phase-isp-low").textContent = formatValue(data.specific_impulse_range_s[0], "specific_impulse_s");
  document.getElementById("two-phase-isp-high").textContent = formatValue(data.specific_impulse_range_s[1], "specific_impulse_s");
  const definition = data.coupling_definition === "specific-kinetic-energy-ratio"
    ? "Input: particle/gas kinetic energy ratio per unit mass (converted to a velocity ratio)."
    : "Input: particle/gas exit velocity ratio.";
  const pressure = data.reference_pressure_thrust_n === 0
    ? "Zero pressure thrust is an input assumption, not proof of matched expansion."
    : `Pressure thrust held at ${formatValue(data.reference_pressure_thrust_n, "thrust_n")} N.`;
  const sign = data.contains_nonpositive_thrust
    ? " One end has zero or negative thrust; nozzle/back-pressure compatibility is not solved." : "";
  const warnings = (data.warnings || []).map(w => `
${w.message}`).join("");
  document.getElementById("two-phase-scope-note").textContent = `${definition} ${pressure}${sign} Flow rate and gas exit state fixed; particle lag is not solved. This range is not a validated bound or confidence/coverage interval.${warnings}`;
}

function renderNozzleThermal(data) {
  const cooling = data.cooling || {};
  document.getElementById("coolant-outlet-temperature").textContent = formatValue(cooling.outlet_temperature_k, "temperature_k");
  document.getElementById("coolant-pressure-drop").textContent = formatValue(cooling.pressure_drop_pa, "pressure_pa");
  document.getElementById("coolant-energy-residual").textContent = formatValue(cooling.displayed_temperature_energy_residual_w, "residual_w");
  const wall = cooling.wall_conduction;
  document.getElementById("wall-hot-temperature").textContent = wall ? formatValue(wall.hot_wall_temperature_k, "temperature_k") : "no wall selected";
  document.getElementById("wall-limit-temperature").textContent = wall
    ? `${formatValue(wall.wall_limit_temperature_k, "temperature_k")} · ${wall.wall_limit_exceeded ? "EXCEEDED" : "not exceeded"}`
    : "—";
  const limit = cooling.temperature_limit_exceeded === true
    ? "Coolant temperature limit EXCEEDED (the shown exit temperature may round to the same value as the limit)."
    : cooling.temperature_limit_exceeded === false ? "Coolant temperature limit not exceeded; boiling and hardware are not checked." : "No coolant temperature limit verdict is available.";
  const regime = cooling.flow_regime === "transition"
    ? " Transition regime: Swamee–Jain is not a validated transition correlation."
    : cooling.flow_regime === "laminar" ? ` Laminar f·Re = ${formatValue(cooling.inputs?.laminar_darcy_poiseuille_number, "coefficient")} (64 is a circular-equivalent assumption).` : "";
  document.getElementById("coolant-scope-note").textContent = `${limit}${regime} Constant properties, equal flow per channel.`;
  renderLineChart(
    document.getElementById("heat-flux-chart"),
    [{ data: data.stations, x: "x_m", y: "heat_flux_w_m2", className: "series-2" }],
    { xLabel: "x (m)", yLabel: "q'' (W/m²)" },
  );
  renderLineChart(
    document.getElementById("adiabatic-wall-chart"),
    [{ data: data.stations, x: "x_m", y: "adiabatic_wall_temperature_k", className: "series-1" }],
    { xLabel: "x (m)", yLabel: "Taw (K)" },
  );
  const warnings = [
    ...(data.warnings || []), ...(cooling.warnings || []),
    ...(cooling.coolant_selection?.warnings || []), ...(cooling.wall_conduction?.warnings || []),
  ];
  const signed = data.contains_negative_heat_flux
    ? " At some points heat flows from the wall to the gas; negative flux and total load are preserved." : "";
  document.getElementById("thermal-warning").textContent = `The Bartz calculation uses the given wall temperature and gas properties; no conjugate wall/coolant solution is performed.${signed} A zero balance is an identity of the integral ledger; it is not a measured energy closure. Continuous profile error and physical/hardware adequacy are not validated. ${warnings.map((warning) => warning.message).join(" ")}`;
}

let latestStagingResult = null;
let latestCycleResult = null;
let latestUncertaintyResult = null;
let latestBurnInput = null;
let latestBurnResult = null;
let loadedWorkspace = null;

function burnRequest(form) {
  const values = formPayload(form);
  const request = {
    provider: {
      family: "bipropellant",
      name: "UI constant bipropellant point",
      delivered_thrust_n: values.delivered_thrust_n,
      ideal_thrust_n: values.ideal_thrust_n,
      system_specific_impulse_s: values.system_specific_impulse_s,
      chamber_specific_impulse_s: values.chamber_specific_impulse_s,
      oxidizer_fuel_ratio: values.oxidizer_fuel_ratio,
      dump_mass_flow_kg_s: values.dump_mass_flow_kg_s,
      dump_role: values.dump_role,
      chamber_pressure_pa: values.chamber_pressure_pa,
      ambient_pressure_pa: 0,
      oxidizer_tank_id: "oxidizer",
      fuel_tank_id: "fuel",
      oxidizer_key: "oxidizer",
      fuel_key: "fuel",
    },
    definition: {
      name: values.profile_mode === "piecewise" ? "UI profiled burn" : "UI constant burn",
      initial_mass_kg: values.initial_mass_kg,
      protected_dry_mass_kg: values.protected_dry_mass_kg,
      maximum_duration_s: values.maximum_duration_s,
      cant_efficiency: values.cant_efficiency,
      target: { kind: values.target_kind, value: values.target_value },
      tanks: [
        {
          tank_id: "oxidizer",
          propellant_key: "oxidizer",
          role: "oxidizer",
          loaded_mass_kg: values.oxidizer_loaded_mass_kg,
          reserve_mass_kg: values.oxidizer_reserve_mass_kg,
        },
        {
          tank_id: "fuel",
          propellant_key: "fuel",
          role: "fuel",
          loaded_mass_kg: values.fuel_loaded_mass_kg,
          reserve_mass_kg: values.fuel_reserve_mass_kg,
        },
      ],
    },
  };
  if (values.profile_mode === "piecewise") {
    const segments = [];
    if (values.ramp_up_s > 0) {
      segments.push({ duration_s: values.ramp_up_s, start_throttle: 0, end_throttle: 1, phase: "ramp-up" });
    }
    if (values.steady_duration_s > 0) {
      segments.push({ duration_s: values.steady_duration_s, start_throttle: 1, end_throttle: 1, phase: "steady" });
    }
    if (values.ramp_down_s > 0) {
      segments.push({ duration_s: values.ramp_down_s, start_throttle: 1, end_throttle: 0, phase: "ramp-down" });
    }
    request.schedule = { name: "UI ramp-steady-ramp schedule", segments };
  }
  return request;
}

function renderBurn(data, request = null) {
  const module = document.querySelector('[data-module="burn"]');
  renderResults(module, {
    ...data.summary,
    fidelity_level: data.schema === "rocket_propulsion_burn_v2" ? "L1 · profiled" : "L0 · constant",
  });
  latestBurnResult = data;
  latestBurnInput = request;
  renderLineChart(
    document.getElementById("burn-mass-chart"),
    [{ data: data.profile, x: "time_s", y: "vehicle_mass_kg", className: "series-1" }],
    { xLabel: "t (s)", yLabel: "Vehicle mass (kg)" },
  );
  renderLineChart(
    document.getElementById("burn-thrust-chart"),
    [{ data: data.profile, x: "time_s", y: "delivered_thrust_n", className: "series-2" }],
    { xLabel: "t (s)", yLabel: "Thrust (N)" },
  );
  const finalTanks = Object.fromEntries(data.final_state.tank_masses_kg);
  const table = document.getElementById("burn-tank-body");
  table.replaceChildren();
  data.summary.consumed_by_tank_kg.forEach(([tankId, consumed]) => {
    const row = document.createElement("tr");
    [tankId, formatValue(consumed, "mass_kg"), formatValue(finalTanks[tankId], "mass_kg")]
      .forEach((value) => row.append(textElement("td", value)));
    table.append(row);
  });
  const workspaceMessage = document.getElementById("workspace-message");
  if (workspaceMessage) workspaceMessage.textContent = "Burn case is ready to be added to the workspace file.";
}

function runBurn(form) {
  let simulationRequest;
  return runCalculation(form, "Solving engine operating point…", async (isLatest) => {
    const request = burnRequest(form);
    const pointResponse = await fetch("/api/v1/engine-operating-point", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(request.provider),
      signal: AbortSignal.timeout(120_000),
    });
    const pointPayload = await calculationResponse(pointResponse, "Operating point could not be solved.");
    if (!isLatest()) return;
    simulationRequest = {
      definition: request.definition,
      operating_point: pointPayload.data,
    };
    if (request.schedule) simulationRequest.schedule = request.schedule;
    const response = await fetch("/api/v1/burn/simulate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(simulationRequest),
      signal: AbortSignal.timeout(120_000),
    });
    return calculationResponse(response, "Burn solution could not be completed.");
  }, (payload) => {
    renderBurn(payload.data, simulationRequest);
    return payload.data.summary.target_achieved ? { message: "Burn target closed analytically." } : {
      message: `Target not reached: ${formatValue(payload.data.summary.cutoff_reason, "cutoff_reason")}.`,
      tone: "warning",
    };
  });
}

function renderStaging(data) {
  const grid = data.refinement_performed
    ? (data.refinement_grid_nested ? "Mass difference between two nested grids shown." : "Grids not nested: the difference is not an error bound.")
    : "One grid only: no mesh difference is available.";
  document.getElementById("staging-scope-note").textContent = `Lightest stack on the Δv grid, constant Isp and structural ratio. ${grid}`;
  document.getElementById("workspace-message").textContent = "System analyses are ready to be added to the workspace file.";
  const stages = data.stages.map((stage, index) => ({ ...stage, index: index + 1 }));
  renderLineChart(
    document.getElementById("staging-chart"),
    [{ data: stages, x: "index", y: "delta_v_m_s", className: "series-3", points: true }],
    { xLabel: "Stage order", yLabel: "Δv (m/s)" },
  );
  latestStagingResult = data;
}

function updateCycleControls(form) {
  const cycle = form.elements.cycle.value;
  const names = ["propellant_density_kg_m3", "pump_efficiency", "turbine_efficiency",
    "turbine_inlet_temperature_k", "turbine_specific_heat_j_kg_k", "turbine_gamma", "turbine_pressure_ratio"];
  for (const name of names) form.elements[name].disabled = cycle === "pressure-fed";
  form.elements.pump_feed_policy.disabled = cycle !== "gas-generator";
}

function renderEngineCycle(data, inputs) {
  document.getElementById("workspace-message").textContent = "System analyses are ready to be added to the workspace file.";
  let scope;
  if (data.cycle === "pressure-fed") {
    scope = data.pressure_fed_supply_sufficient === true
      ? "Supply pressure meets the injector target."
      : "Supply pressure does not meet the injector target; the feed state is not achieved.";
  } else {
    scope = data.cycle === "gas-generator" && data.inputs?.pump_feed_policy === "external-gg-feed"
      ? "GG flow comes from a separate source, outside this balance."
      : "Flows balanced in the shared pump/turbine model.";
  }
  const messages = (data.warnings || []).map(warning => `
${warning.message}`).join("");
  document.getElementById("cycle-scope-note").textContent = `${scope}${messages}`;
  latestCycleResult = { ...data, submittedInputs: inputs };
}

function tableRow(cells) {
  const row = document.createElement("tr");
  for (const [value, key] of cells) {
    const cell = document.createElement("td");
    cell.textContent = formatValue(value, key);
    row.append(cell);
  }
  return row;
}

function renderExpanderEngine(data) {
  const place = Object.fromEntries(data.stations.map((station) => [station.name, station]));
  renderResults(document.querySelector('[data-module="expander-engine"]'),
    { ...data.balance, fuel_discharge_pa: place["fuel pump discharge"].pressure_pa });
  renderLineChart(document.getElementById("expander-engine-chart"), [{ data: data.curve, x: "heat_w", y: "bypass_share", className: "series-1" }],
    { xLabel: "heat of the jacket (W)", yLabel: "fuel past the turbine" });
  document.getElementById("expander-engine-body").replaceChildren(...data.stations.map((station) => tableRow([
    [station.name, "name"], [station.mass_flow_kg_s, "mass_flow_kg_s"], [station.pressure_pa, "pressure_pa"], [station.temperature_k, "temperature_k"]])));
  document.getElementById("expander-engine-warning").textContent = data.warnings.map((warning) => warning.message).join(" ");
}

function renderModelError(data) {
  const { factor, measured_value: measured, deviations } = data;
  renderResults(document.querySelector('[data-module="model-error"]'), { ...data, ...deviations, measured_median: measured.median,
    measured_lower: measured.lower, measured_upper: measured.upper, factor_median: factor.median, experiment_count: data.experiments.length });
  const places = data.values.map((value) => value.place);
  // Without a change over the place the range is the same everywhere: a straight line from end to end.
  const curve = data.curve.length ? data.curve : [Math.min(...places), Math.max(...places)].map((place) => ({ place, ...factor }));
  renderLineChart(document.getElementById("model-error-chart"), [
    { data: data.values, x: "place", y: "factor", className: "series-1", points: true }, { data: curve, x: "place", y: "median", className: "series-2" },
    { data: curve, x: "place", y: "lower", className: "series-3" }, { data: curve, x: "place", y: "upper", className: "series-3" },
  ], { xLabel: "place in the domain", yLabel: "measured / computed" });
  document.getElementById("model-error-warning").textContent = data.warnings.map((warning) => warning.message).join(" ");
}

function renderUncertainty(data, inputs) {
  document.getElementById("workspace-message").textContent = "System analyses are ready to be added to the workspace file.";
  document.getElementById("uncertainty-p05").textContent = formatValue(data.output_percentiles.p05, "delta_v_m_s");
  document.getElementById("uncertainty-p95").textContent = formatValue(data.output_percentiles.p95, "delta_v_m_s");
  const sensitivity = document.getElementById("uncertainty-sensitivity");
  sensitivity.replaceChildren();
  for (const record of data.sensitivity) {
    const item = document.createElement("li");
    item.textContent = record.correlation === null
      ? `${record.parameter}: undefined (input or output is constant); no ranking.`
      : `${record.rank}. ${record.parameter}: Pearson r = ${formatValue(record.correlation, "correlation")}`;
    sensitivity.append(item);
  }
  document.getElementById("uncertainty-inference").textContent =
    "P05/P95 are sample percentiles; not a confidence interval. Pearson scans only linear relationships; it does not provide physical validation."
    + (data.method === "latin-hypercube" ? " Latin hypercube rows are dependent." : "");
  const samples = data.samples.map((sample, index) => ({ index: index + 1, output: sample.output }));
  renderLineChart(
    document.getElementById("uncertainty-chart"),
    [{ data: samples, x: "index", y: "output", className: "series-1", points: true }],
    { xLabel: "Sample", yLabel: "Δv (m/s)" },
  );
  latestUncertaintyResult = { ...data, submittedInputs: inputs };
}

// Last answer of every form that was solved, by the id of the form.
const solvedCalculations = new Map();

// Numbers of an answer by name; one level of nesting is written as outer/inner.
function scalarResults(data) {
  const numbers = {};
  for (const [name, value] of Object.entries(data ?? {})) {
    if (typeof value === "number") numbers[name] = value;
    else if (value && typeof value === "object" && !Array.isArray(value)) {
      for (const [inner, item] of Object.entries(value)) if (typeof item === "number") numbers[`${name}/${inner}`] = item;
    }
  }
  return numbers;
}

function solvedCase(formId, { data, meta, record }) {
  const form = document.getElementById(formId);
  const title = form.closest(".module")?.querySelector("h2")?.textContent.trim() || meta.model;
  return {
    case_id: formId.replace(/-form$/, ""), name: title, model: record.model.id, inputs: { ...record.defaults, ...record.inputs },
    results: scalarResults(data), model_versions: { [record.model.id]: String(record.model.revision) },
    warnings: record.warnings.map(({ message, code }) => message || code), record,
  };
}

function analysisWorkspace() {
  const cases = [];
  const recordOf = (formId) => solvedCalculations.get(formId)?.record ?? null;
  if (latestStagingResult) cases.push({
    case_id: "staging",
    name: "Stage optimization",
    model: "staging-optimizer",
    inputs: latestStagingResult.inputs,
    results: {
      initial_mass_kg: latestStagingResult.initial_mass_kg,
      payload_fraction: latestStagingResult.payload_fraction,
      achieved_delta_v_m_s: latestStagingResult.achieved_delta_v_m_s,
      artifact: latestStagingResult,
    },
    model_versions: { "staging-optimizer": "2.0" },
    record: recordOf("staging-form"),
    warnings: [...(latestStagingResult.active_constraints || []), "Conditional finite-grid optimum; continuous optimum and hardware are unqualified."],
  });
  if (latestCycleResult) cases.push({
    case_id: "engine-cycle",
    name: "Engine cycle",
    model: latestCycleResult.cycle,
    inputs: latestCycleResult.submittedInputs,
    results: {
      pump_power_w: latestCycleResult.pump_power_w,
      turbine_power_w: latestCycleResult.turbine_power_w,
      delivered_mass_fraction: latestCycleResult.delivered_mass_fraction,
    },
    model_versions: { "engine-cycle": "2.0", "cycle-numerics": latestCycleResult.numerical_policy },
    record: recordOf("engine-cycle-form"),
    warnings: (latestCycleResult.warnings || []).map((warning) => warning.message),
  });
  if (latestUncertaintyResult) cases.push({
    case_id: "uncertainty",
    name: "Δv uncertainty",
    model: latestUncertaintyResult.method,
    inputs: latestUncertaintyResult.submittedInputs,
    results: {
      output_mean: latestUncertaintyResult.output_mean,
      output_standard_deviation: latestUncertaintyResult.output_standard_deviation,
      p05: latestUncertaintyResult.output_percentiles.p05,
      p95: latestUncertaintyResult.output_percentiles.p95,
    },
    model_versions: { "uncertainty": "2.0", "sampling-numerics": latestUncertaintyResult.sampling_numerics,
      "summary-numerics": latestUncertaintyResult.summary_numerics },
    record: recordOf("uncertainty-form"),
    warnings: latestUncertaintyResult.warnings,
  });
  if (latestBurnResult && latestBurnInput) cases.push({
    case_id: "standalone-burn",
    name: latestBurnResult.definition.name,
    model: "standalone-constant-burn",
    inputs: latestBurnInput,
    results: {
      artifact: latestBurnResult,
      duration_s: latestBurnResult.summary.duration_s,
      consumed_propellant_kg: latestBurnResult.summary.consumed_propellant_kg,
      delivered_total_impulse_n_s: latestBurnResult.summary.delivered_total_impulse_n_s,
      ideal_delta_v_m_s: latestBurnResult.summary.ideal_delta_v_m_s,
      result_hash: latestBurnResult.result_hash,
    },
    model_versions: { "standalone-constant-burn": "analytic_constant_binary_ledgers_decimal1100_v2" },
    record: recordOf("burn-form"),
    warnings: latestBurnResult.warnings || [],
  });
  const own = new Set(["staging-form", "engine-cycle-form", "uncertainty-form", "burn-form"]);
  for (const [formId, payload] of solvedCalculations) if (!own.has(formId)) cases.push(solvedCase(formId, payload));
  return {
    schema_version: 3,
    name: "Rocket Propulsion Lab workspace",
    cases,
    dataset_versions: Object.fromEntries(cases.flatMap(({ record }) => (record?.data ?? []).map(({ id, sha256 }) => [id, sha256]))),
    notes: "Generated in the browser.",
  };
}

function downloadText(filename, content, mediaType) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([content], { type: mediaType }));
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 0);
}

async function normalizedWorkspace(workspace, includeReport = false) {
  const response = await fetch("/api/v1/workspace", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ workspace_json: JSON.stringify(workspace), include_report: includeReport }),
  });
  const payload = await response.json();
  if (!response.ok) throw new Error(apiErrorMessage(payload, "Workspace file could not be validated."));
  return payload.data;
}

function renderThermalProperties(data) {
  const module = document.querySelector('[data-module="thermal-properties"]');
  renderResults(module, data.properties);
  renderLineChart(
    document.getElementById("thermal-cp-chart"),
    [
      { data: data.curve, x: "temperature_k", y: "cp_j_kg_k", className: "series-1" },
      { data: data.curve, x: "temperature_k", y: "cv_j_kg_k", className: "series-2" },
      { data: data.calorically_perfect_reference.curve, x: "temperature_k", y: "cp_j_kg_k", className: "series-reference" },
    ],
    { xLabel: "T (K)", yLabel: "J/(kg·K)" },
  );
  renderLineChart(
    document.getElementById("thermal-gamma-chart"),
    [
      { data: data.curve, x: "temperature_k", y: "gamma", className: "series-1" },
      { data: data.calorically_perfect_reference.curve, x: "temperature_k", y: "gamma", className: "series-reference" },
    ],
    { xLabel: "T (K)", yLabel: "γ" },
  );
  renderLineChart(
    document.getElementById("thermal-enthalpy-chart"),
    [
      { data: data.curve, x: "temperature_k", y: "enthalpy_j_kg", className: "series-3" },
      { data: data.calorically_perfect_reference.curve, x: "temperature_k", y: "enthalpy_j_kg", className: "series-reference" },
    ],
    { xLabel: "T (K)", yLabel: "h (J/kg)" },
  );
}

function renderEquilibriumSweep(data) {
  const module = document.querySelector('[data-module="equilibrium-sweep"]');
  const points = data.points.map((point) => ({
    ...point,
    molecular_mass_g_mol: point.molecular_mass_kg_mol * 1000,
  }));
  const peak = points.reduce((best, point) => (
    point.equilibrium_vacuum_specific_impulse_s > best.equilibrium_vacuum_specific_impulse_s
      ? point
      : best
  ));
  renderResults(module, {
    peak_ratio: peak.oxidizer_fuel_ratio,
    peak_temperature_k: peak.adiabatic_flame_temperature_k,
    peak_cstar_m_s: peak.characteristic_velocity_m_s,
    peak_frozen_isp_s: peak.frozen_vacuum_specific_impulse_s,
    peak_equilibrium_isp_s: peak.equilibrium_vacuum_specific_impulse_s,
    peak_element_residual: peak.maximum_element_relative_residual,
    provider_label: `${data.provider} · ${data.provider_version}`,
  });
  renderLineChart(
    document.getElementById("of-temperature-chart"),
    [{ data: points, x: "oxidizer_fuel_ratio", y: "adiabatic_flame_temperature_k", className: "series-1" }],
    { xLabel: "O/F", yLabel: "T₍c₎ (K)" },
  );
  renderLineChart(
    document.getElementById("of-cstar-chart"),
    [{ data: points, x: "oxidizer_fuel_ratio", y: "characteristic_velocity_m_s", className: "series-2" }],
    { xLabel: "O/F", yLabel: "c* (m/s)" },
  );
  renderLineChart(
    document.getElementById("of-molecular-mass-chart"),
    [{ data: points, x: "oxidizer_fuel_ratio", y: "molecular_mass_g_mol", className: "series-1" }],
    { xLabel: "O/F", yLabel: "M (g/mol)" },
  );
  renderLineChart(
    document.getElementById("of-gamma-chart"),
    [{ data: points, x: "oxidizer_fuel_ratio", y: "gamma", className: "series-3" }],
    { xLabel: "O/F", yLabel: "γ" },
  );
  renderLineChart(
    document.getElementById("of-isp-chart"),
    [
      { data: points, x: "oxidizer_fuel_ratio", y: "equilibrium_vacuum_specific_impulse_s", className: "series-1" },
      { data: points, x: "oxidizer_fuel_ratio", y: "frozen_vacuum_specific_impulse_s", className: "series-reference" },
    ],
    { xLabel: "O/F", yLabel: "Isp,vac (s)" },
  );
  renderLineChart(
    document.getElementById("of-cf-chart"),
    [
      { data: points, x: "oxidizer_fuel_ratio", y: "equilibrium_thrust_coefficient", className: "series-1" },
      { data: points, x: "oxidizer_fuel_ratio", y: "frozen_thrust_coefficient", className: "series-reference" },
    ],
    { xLabel: "O/F", yLabel: "C₍F₎" },
  );
}

function renderOffDesignNozzle(data) {
  const module = document.querySelector('[data-module="nozzle-off-design"]');
  renderResults(module, {
    ...data,
    shock_x_fraction: data.shock?.x_fraction,
    separation_status: data.separation.predicted ? "possible separation" : "threshold not exceeded",
    exit_ambient_ratio: data.separation.exit_to_ambient_pressure_ratio,
  });
  const warning = document.getElementById("off-design-warning");
  const messages = data.warnings.map((item) => item.message);
  messages.push(data.altitude_sweep.warning);
  warning.textContent = messages.join(" ");

  const pressureProfile = data.profile.map((point) => ({
    ...point,
    pressure_chamber_ratio: point.pressure_pa / data.chamber_pressure_pa,
  }));
  const maximumMach = Math.max(...data.profile.map((point) => point.mach), 1);
  const maximumPressureRatio = Math.max(
    ...pressureProfile.map((point) => point.pressure_chamber_ratio),
    1,
  );
  const shockMach = data.shock ? [
    { x_fraction: data.shock.x_fraction, mach: 0 },
    { x_fraction: data.shock.x_fraction, mach: maximumMach },
  ] : [];
  const shockPressure = data.shock ? [
    { x_fraction: data.shock.x_fraction, pressure_chamber_ratio: 0 },
    { x_fraction: data.shock.x_fraction, pressure_chamber_ratio: maximumPressureRatio },
  ] : [];
  const machSeries = [
    { data: data.profile, x: "x_fraction", y: "mach", className: "series-1" },
  ];
  const pressureSeries = [
    { data: pressureProfile, x: "x_fraction", y: "pressure_chamber_ratio", className: "series-1" },
  ];
  if (shockMach.length) {
    machSeries.push({ data: shockMach, x: "x_fraction", y: "mach", className: "series-2" });
    pressureSeries.push({ data: shockPressure, x: "x_fraction", y: "pressure_chamber_ratio", className: "series-2" });
  }
  renderLineChart(
    document.getElementById("off-design-mach-chart"),
    machSeries,
    { xLabel: "x / L", yLabel: "Mach" },
  );
  renderLineChart(
    document.getElementById("off-design-pressure-chart"),
    pressureSeries,
    { xLabel: "x / L", yLabel: "p / p₀" },
  );
  const altitude = data.altitude_sweep.points;
  renderLineChart(
    document.getElementById("altitude-thrust-chart"),
    [{ data: altitude, x: "altitude_m", y: "thrust_n", className: "series-1" }],
    { xLabel: "Altitude (m)", yLabel: "F (N)" },
  );
  renderLineChart(
    document.getElementById("altitude-isp-chart"),
    [{ data: altitude, x: "altitude_m", y: "specific_impulse_s", className: "series-3" }],
    { xLabel: "Altitude (m)", yLabel: "Isp (s)" },
  );
  renderLineChart(
    document.getElementById("altitude-pressure-ratio-chart"),
    [{ data: altitude, x: "altitude_m", y: "chamber_to_ambient_pressure_ratio", className: "series-reference" }],
    { xLabel: "Altitude (m)", yLabel: "p₀ / pₐ" },
  );
}

async function loadIsentropicCharts() {
  const response = await fetch("/api/v1/isentropic-sweep", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ gamma: 1.4, minimum_mach: 0.05, maximum_mach: 5, point_count: 121 }),
    signal: AbortSignal.timeout(15_000),
  });
  const payload = await calculationResponse(response, "Reference charts could not be loaded.");
  const points = payload.data.points;
  renderLineChart(
    document.getElementById("isentropic-ratios-chart"),
    [
      { data: points, x: "mach", y: "pressure_total_ratio", className: "series-1" },
      { data: points, x: "mach", y: "temperature_total_ratio", className: "series-2" },
      { data: points, x: "mach", y: "density_total_ratio", className: "series-3" },
    ],
    { xLabel: "Mach", yLabel: "Dimensionless ratio" },
  );
  renderLineChart(
    document.getElementById("area-mach-chart"),
    [{ data: points, x: "mach", y: "area_critical_ratio", className: "series-1" }],
    { xLabel: "Mach", yLabel: "A / A*" },
  );
}

function renderRocketPerformance(data) {
  const module = document.querySelector('[data-module="rocket-performance"]');
  const result = data.result;
  const exits = result.exits.map((item) => ({
    area_ratio: item.area_ratio,
    vacuum_specific_impulse_s: item.vacuum_specific_impulse_s,
    exit_temperature_k: item.station.temperature_k,
  }));
  const near40 = result.exits.reduce((best, item) => (
    Math.abs(item.area_ratio - 40) < Math.abs(best.area_ratio - 40) ? item : best
  ));
  const percent = (value) => `${(value * 100).toFixed(4)} %`;
  renderResults(module, {
    isp_40: near40.vacuum_specific_impulse_s,
    chamber_temperature_k: result.chamber.temperature_k,
    chamber_molecular_mass_g_mol: result.chamber.molecular_mass_kg_mol * 1000,
    characteristic_velocity_m_s: result.characteristic_velocity_m_s,
    throat_pressure_ratio: result.throat.pressure_pa / result.chamber_pressure_pa,
    throat_temperature_k: result.throat.temperature_k,
    cea_isp_difference: data.differences
      ? data.differences.vacuum_specific_impulse.map(percent).join(" · ")
      : (data.cea.available ? "no comparison selected" : "CEA package is not installed"),
    provider_label: `${result.provider} · ${result.provider_version} · ${result.chemistry === "frozen" ? "frozen" : "shifting equilibrium"}`,
  });
  renderLineChart(
    document.getElementById("performance-isp-chart"),
    [{ data: exits, x: "area_ratio", y: "vacuum_specific_impulse_s", className: "series-1", points: true }],
    { xLabel: "Aₑ/A*", yLabel: "Isp,vac (s)" },
  );
  renderLineChart(
    document.getElementById("performance-temperature-chart"),
    [{ data: exits, x: "area_ratio", y: "exit_temperature_k", className: "series-2", points: true }],
    { xLabel: "Aₑ/A*", yLabel: "Tₑ (K)" },
  );
}

function renderNozzleChemistry(data) {
  const module = document.querySelector('[data-module="nozzle-chemistry"]');
  const gas = data.equivalent_gas;
  renderResults(module, {
    regime: data.off_design.regime,
    equivalent_gamma: gas.gamma,
    equivalent_gas_constant: gas.gas_constant_j_kg_k,
    chamber_temperature_k: gas.chamber_temperature_k,
    specific_impulse_s: data.off_design.specific_impulse_s,
    thrust_n: data.off_design.thrust_n,
    separation_status: data.off_design.separation.predicted ? "possible separation" : "threshold not exceeded",
    calibration_residual: `${(gas.vacuum_isp_relative_residual * 100).toFixed(2)} %`,
  });
  const altitude = data.altitude_sweep.points;
  renderLineChart(
    document.getElementById("chemistry-altitude-thrust-chart"),
    [{ data: altitude, x: "altitude_m", y: "thrust_n", className: "series-1" }],
    { xLabel: "Altitude (m)", yLabel: "F (N)" },
  );
  renderLineChart(
    document.getElementById("chemistry-altitude-isp-chart"),
    [{ data: altitude, x: "altitude_m", y: "specific_impulse_s", className: "series-3" }],
    { xLabel: "Altitude (m)", yLabel: "Isp (s)" },
  );
}

/* ── model & sources: meta.model / assumptions / validity / references of each result ── */
let referenceIndex = null;   // references.json: route labels resolved to docs/REFERENCES.md entries
function loadReferenceIndex() {
  referenceIndex ??= fetch("/references.json").then((r) => (r.ok ? r.json() : null)).catch(() => null);
  return referenceIndex;
}

function bound(range) {
  const unit = range.unit && range.unit !== "1" ? ` ${range.unit}` : "";
  const name = range.quantity.replaceAll("_", " ");
  const low = range.minimum ?? null, high = range.maximum ?? null;
  const lowSign = range.inclusive_minimum === false ? "<" : "≤";
  const highSign = range.inclusive_maximum === false ? "<" : "≤";
  if (low !== null && high !== null) return `${low} ${lowSign} ${name} ${highSign} ${high}${unit}`;
  if (low !== null) return `${name} ${range.inclusive_minimum === false ? ">" : "≥"} ${low}${unit}`;
  if (high !== null) return `${name} ${highSign} ${high}${unit}`;
  return name;
}

const ERROR_SOURCES = { numerical: "Solution method", parameter: "Inputs", measurement: "Measurements", data: "Property data", model: "Equations" };

// One line of the error statement: what is known about one source of error.
function errorStatement(item) {
  const share = (value) => (item.relative ? `${formatValue(100 * value, "percent")} %` : `${formatValue(value, "value")}${item.unit ? ` ${item.unit}` : ""}`);
  const known = item.lower !== undefined ? `${share(item.lower)} to ${share(item.upper)}` : item.value !== undefined ? share(item.value) : "stated in the result";
  const state = { quantified: known, unknown: "unknown", not_applicable: "does not apply", not_stated_by_source: "not stated by the source" }[item.status];
  return `${ERROR_SOURCES[item.source]}: ${state} (${item.basis})`;
}

function recordSection(record) {
  const line = Object.assign(document.createElement("p"), { className: "model-note" });
  const button = Object.assign(document.createElement("button"), { type: "button", className: "btn-secondary", textContent: "Copy record" });
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(JSON.stringify(record, null, 1));
      button.textContent = "Copied";
    } catch {
      button.textContent = "Copying is blocked";
    }
  });
  line.append(`Record ${record.record_key.slice(0, 12)} names the inputs, the sources and the data behind this result. `, button);
  return line;
}

async function renderSources(form, meta, isCurrent, record = null) {
  let panel = form.querySelector(":scope > .model-sources");
  if (!meta?.model) {
    panel?.querySelector(".model-body").replaceChildren();
    return;
  }
  if (!panel) {
    panel = document.createElement("details");
    panel.className = "model-sources";
    panel.append(Object.assign(document.createElement("summary"), { textContent: "About this model" }));
    // The form's static method note moves in here: the form keeps inputs, the action and status only.
    // Notes with an id are live status lines and stay where they are.
    const about = Object.assign(document.createElement("div"), { className: "model-about" });
    about.append(...form.querySelectorAll(":scope > p.form-note:not([id])"));
    // A view's "Model assumptions" block belongs here too, when the view has this one workbench.
    const host = form.parentElement?.classList.contains("workbench") ? form.parentElement.parentElement : null;
    if (host && host.querySelectorAll(":scope > .workbench").length === 1) {
      for (const block of host.querySelectorAll(":scope > details.model-notes")) {
        for (const paragraph of block.querySelectorAll("p")) paragraph.classList.add("form-note");
        about.append(...block.querySelectorAll("p"));
        block.remove();
      }
    }
    panel.append(about, Object.assign(document.createElement("div"), { className: "model-body" }));
    form.append(panel);
  }
  const body = panel.querySelector(":scope > .model-body");
  body.replaceChildren();
  const index = await loadReferenceIndex();
  if (!isCurrent()) return;
  const section = (title, items) => {
    if (!items.length) return [];
    const list = document.createElement("ul");
    list.append(...items);
    return [Object.assign(document.createElement("h4"), { textContent: title }), list];
  };
  const item = (text) => Object.assign(document.createElement("li"), { textContent: text });
  const sources = (meta.references ?? []).map((label) => {
    const entry = index?.references?.[label];
    const li = document.createElement("li");
    if (!entry) { li.textContent = label; return li; }
    // Long entries are cut at a word near 180 characters; the full citation stays in the tooltip.
    const short = entry.text.length > 180 ? `${entry.text.slice(0, 180).replace(/\s+\S*$/, "")}…` : entry.text;
    if (entry.url) {
      li.append(Object.assign(document.createElement("a"), { href: entry.url, textContent: short, title: entry.text, target: "_blank", rel: "noopener" }));
    } else {
      Object.assign(li, { textContent: short, title: entry.text });
    }
    return li;
  });
  body.replaceChildren(
    Object.assign(document.createElement("p"), { className: "model-name", textContent: `${meta.model} · revision ${meta.version}` }),
    ...section("Check these inputs", (record?.warnings ?? []).filter(({ code }) => code === "unknown_input" || code === "outside_declared_range").map(({ message }) => item(message))),
    ...section("Assumptions", (meta.assumptions ?? []).map(item)),
    ...section("Valid for", (meta.validity ?? []).map((range) => item(bound(range)))),
    ...section("What is known about the error", Object.entries(record?.uncertainty ?? {}).flatMap(([output, items]) => items
      .filter(({ source }) => output === "*" || record.uncertainty["*"].find((known) => known.source === source).basis !== items.find((own) => own.source === source).basis)
      .map((own) => item((output === "*" ? "" : `${output.replaceAll("_", " ")} – `) + errorStatement(own))))),
    ...(sources.length
      ? section("Sources", sources)
      : [Object.assign(document.createElement("p"), { className: "model-note", textContent: "No source is registered for this model yet." })]),
    ...(record ? [recordSection(record)] : []),
  );
}

const calculationStates = new WeakMap();

function calculationState(form) {
  if (!calculationStates.has(form)) {
    const module = form.closest("[data-module]");
    const surfaces = [...module.querySelectorAll(
      ".results-panel, .chart-grid, figure.chart-figure, .catalog-grid, .table-wrap",
    )].filter((surface) => {
      if (form.contains(surface) || surface.closest("[data-module]") !== module) return false;
      return !surface.parentElement.closest(".results-panel, .chart-grid, figure.chart-figure");
    });
    calculationStates.set(form, {
      revision: 0,
      running: false,
      hasResult: false,
      message: form.querySelector(".form-message"),
      module,
      form,
      surfaces: surfaces.map((surface) => {
        const notice = document.createElement("p");
        notice.className = "result-status";
        notice.hidden = true;
        surface.prepend(notice);
        return { surface, notice };
      }),
    });
  }
  return calculationStates.get(form);
}

function setCalculationState(state, phase, message, tone = "") {
  state.phase = phase;
  if (state.message.textContent !== message) state.message.textContent = message;
  state.message.className = tone ? `form-message ${tone}` : "form-message";
  const current = phase === "current";
  const busy = phase === "pending";
  state.form.querySelector(".model-sources")?.toggleAttribute("data-model-stale", !current);
  for (const button of state.module.querySelectorAll("[data-current-result]")) button.disabled = !current;
  for (const { surface, notice } of state.surfaces) {
    surface.dataset.stale = String(!current);
    surface.dataset.resultState = phase;
    surface.toggleAttribute("data-result-incomplete", Boolean(state.incomplete));
    surface.setAttribute("aria-busy", String(busy));
    notice.hidden = current;
    notice.textContent = current ? "" : state.incomplete
      ? "Result could not be displayed. Solve again to retry."
      : state.hasResult
      ? "Previous result · inputs are not yet verified."
      : busy ? "Waiting for result…" : "No result for these inputs.";
  }
}

function markCalculationEdited(form) {
  const state = calculationState(form);
  state.revision++;
  setCalculationState(state, "stale", "Inputs changed. Results need recalculation.");
}

function markCalculationInvalid(form, field) {
  const state = calculationState(form);
  state.revision++;
  state.message.id ||= `${form.id}-status`;
  field.setAttribute("aria-invalid", "true");
  field.setAttribute("aria-errormessage", state.message.id);
  const name = field.labels?.[0]?.querySelector("span")?.textContent.trim();
  setCalculationState(state, "invalid", [name, field.validationMessage].filter(Boolean).join(": "), "error");
}

function currentCalculation(form) {
  const state = calculationState(form);
  const revision = state.revision;
  return () => state.revision === revision && state.phase === "current";
}

async function runCalculation(form, progress, request, render) {
  const state = calculationState(form);
  if (state.running) return;
  const button = form.querySelector("button[type='submit']");
  const revision = ++state.revision;
  const isLatest = () => state.revision === revision;
  state.running = true;
  button.disabled = true;
  setCalculationState(state, "pending", progress);
  try {
    const payload = await request(isLatest);
    if (!isLatest()) return;
    state.incomplete = true;
    const outcome = render(payload) ?? {};
    state.incomplete = false;
    state.hasResult = true;
    setCalculationState(state, "current", outcome.message ?? "Solved.", outcome.tone ?? "success");
    if (payload.record) solvedCalculations.set(form.id, payload);
    announceResult(form, payload.data);
    renderSources(form, payload.meta, currentCalculation(form), payload.record).catch(() => {
      if (isLatest()) state.message.textContent += " Model notes are unavailable.";
    });
  } catch (error) {
    if (isLatest()) setCalculationState(state, "failed", error.message, "error");
  } finally {
    state.running = false;
    button.disabled = false;
  }
}

async function calculationResponse(response, fallback) {
  const payload = await response.json();
  if (!response.ok || !payload?.data) throw new Error(apiErrorMessage(payload, fallback));
  return payload;
}

function calculate(form, endpoint, onSuccess = null, readPayload = formPayload) {
  let inputs;
  return runCalculation(form, "Solving…", async (isLatest) => {
    inputs = await readPayload(form);
    if (!isLatest()) return;
    const response = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(inputs),
      signal: AbortSignal.timeout(120_000),
    });
    return calculationResponse(response, "Calculation could not be completed.");
  }, (payload) => {
    renderResults(form.closest("[data-module]"), payload.data);
    onSuccess?.(payload.data, inputs);
  });
}

const initialSolves = new Set();

function queueInitialSolve(form) {
  initialSolves.add(form);
}

// Called after routing and after a sub-calculator tab is selected.
function solveView(view) {
  for (const form of initialSolves) {
    if (!view.contains(form) || form.closest("[hidden]")) continue;
    initialSolves.delete(form);
    if (form.checkValidity()) form.requestSubmit();
  }
}

document.addEventListener("submit", (event) => initialSolves.delete(event.target), true);

function bindViewResource(viewId, messageId, load, description) {
  const status = document.getElementById(messageId);
  const retry = status.nextElementSibling;
  let phase = "idle";
  async function start() {
    if (phase === "pending" || phase === "done") return;
    const retrying = !retry.hidden;
    phase = "pending";
    status.textContent = `Loading ${description}…`;
    if (retrying) retry.setAttribute("aria-disabled", "true");
    try {
      await load();
      phase = "done";
      status.textContent = retrying ? "Loaded." : "";
      if (document.activeElement === retry) {
        status.tabIndex = -1;
        status.focus({ preventScroll: true });
      }
      retry.hidden = true;
    } catch {
      phase = "failed";
      status.textContent = `Could not load ${description}.`;
      retry.hidden = false;
    } finally {
      retry.removeAttribute("aria-disabled");
    }
  }
  document.getElementById(viewId).addEventListener("rpl-view-shown", start);
  retry.addEventListener("click", start);
}

const calculators = [
  ["isentropic-form", "/api/v1/isentropic"],
  ["shock-form", "/api/v1/normal-shock"],
  ["oblique-shock-form", "/api/v1/oblique-shock"],
  ["thermo-form", "/api/v1/ideal-gas"],
  ["thermal-properties-form", "/api/v1/thermal-properties", renderThermalProperties],
  ["equilibrium-sweep-form", "/api/v1/of-sweep", renderEquilibriumSweep],
  ["rocket-performance-form", "/api/v1/rocket-performance", renderRocketPerformance],
  ["nozzle-chemistry-form", "/api/v1/nozzle-chemistry", renderNozzleChemistry],
  ["stagnation-form", "/api/v1/stagnation"],
  ["process-form", "/api/v1/thermo-process"],
  ["polytropic-form", "/api/v1/polytropic", renderPolytropicCharts],
  ["duct-flow-form", "/api/v1/duct-flow"],
  ["nozzle-form", "/api/v1/nozzle"],
  ["off-design-nozzle-form", "/api/v1/nozzle-off-design", renderOffDesignNozzle],
  ["geometry-form", "/api/v1/nozzle-contour", renderNozzleGeometry],
  ["loss-budget-form", "/api/v1/loss-budget", renderLossBudget],
  ["two-phase-form", "/api/v1/two-phase-band", renderTwoPhaseBand],
  ["nozzle-thermal-form", "/api/v1/nozzle-thermal", renderNozzleThermal],
  ["staging-form", "/api/v1/staging", renderStaging],
  ["engine-cycle-form", "/api/v1/engine-cycle", renderEngineCycle],
  ["uncertainty-form", "/api/v1/uncertainty", renderUncertainty],
  ["expander-engine-form", "/api/v1/expander-engine", renderExpanderEngine, filledFields],
  ["model-error-form", "/api/v1/model-error", renderModelError, filledFields],
  ["rocket-form", "/api/v1/rocket-equation"],
  ["thrust-form", "/api/v1/thrust"],
];

// A catalog coolant supplies cp, density and viscosity: the hand-entry fields are disabled
// so the form omits them and the API fills them from the cited catalog record.
const thermalCoolant = document.getElementById("thermal-coolant");
thermalCoolant.addEventListener("change", () => {
  const catalog = thermalCoolant.value !== "";
  const form = thermalCoolant.form;
  form.elements.coolant_density_kg_m3.disabled = catalog;
  form.elements.coolant_dynamic_viscosity_pa_s.disabled = catalog && thermalCoolant.value !== "rp-1";
  form.elements.coolant_specific_heat_j_kg_k.disabled = catalog && thermalCoolant.value !== "rp-1";
});

const cycleForm = document.getElementById("engine-cycle-form");
cycleForm.addEventListener("change", () => updateCycleControls(cycleForm));
updateCycleControls(cycleForm);

for (const [formId, endpoint, onSuccess, readPayload] of calculators) {
  const form = document.getElementById(formId);
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    calculate(form, endpoint, onSuccess, readPayload);
  });
  queueInitialSolve(form);
}

const burnForm = document.getElementById("burn-form");
burnForm.addEventListener("submit", (event) => {
  event.preventDefault();
  runBurn(burnForm);
});
queueInitialSolve(burnForm);

document.getElementById("burn-json").addEventListener("click", () => {
  if (latestBurnResult && currentCalculation(burnForm)()) {
    downloadText(
      "rocket-burn.json",
      `${JSON.stringify(latestBurnResult, null, 2)}\n`,
      "application/json;charset=utf-8",
    );
  }
});

document.getElementById("burn-report").addEventListener("click", async () => {
  const isCurrent = currentCalculation(burnForm);
  if (!latestBurnResult || !isCurrent()) return;
  const message = document.getElementById("burn-export-message");
  try {
    const response = await fetch("/api/v1/burn/report", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ burn_result: latestBurnResult }),
    });
    const payload = await response.json();
    if (!response.ok) throw new Error(apiErrorMessage(payload, "Burn report could not be generated."));
    if (!isCurrent()) return;
    downloadText("rocket-burn-report.html", payload.data.html, "text/html;charset=utf-8");
    message.textContent = "Burn HTML report downloaded.";
    message.className = "form-message success";
  } catch (error) {
    message.textContent = error.message;
    message.className = "form-message error";
  }
});

document.getElementById("burn-sidera").addEventListener("click", async () => {
  const isCurrent = currentCalculation(burnForm);
  if (!latestBurnResult || !isCurrent()) return;
  const message = document.getElementById("sidera-message");
  const mode = document.getElementById("sidera-mode").value;
  try {
    const response = await fetch("/api/v1/burn/export/sidera", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        burn_result: latestBurnResult,
        t_start_s: document.getElementById("sidera-start").value,
        frame: document.getElementById("sidera-frame").value,
        mode,
        direction: ["sidera-x", "sidera-y", "sidera-z"].map(
          (id) => document.getElementById(id).value,
        ),
      }),
    });
    const payload = await response.json();
    if (!response.ok) throw new Error(apiErrorMessage(payload, "Sidera plan could not be generated."));
    if (!isCurrent()) return;
    downloadText(
      "sidera-maneuver-plan.json",
      `${JSON.stringify(payload.data, null, 2)}\n`,
      "application/json;charset=utf-8",
    );
    message.textContent = mode === "exact"
      ? "Exact constant-burn Sidera plan downloaded."
      : "Approximate equivalent-constant Sidera plan downloaded; review the manifest warnings.";
    message.className = "form-message success";
  } catch (error) {
    message.textContent = error.message;
    message.className = "form-message error";
  }
});

async function loadSideraCapabilities(remaining = 6) {
  const label = document.getElementById("sidera-capability");
  try {
    const response = await fetch("/api/v1/integrations/sidera/capabilities", { signal: AbortSignal.timeout(5000) });
    const payload = await response.json();
    if (!response.ok) throw new Error("Capability query failed.");
    const capability = payload.data;
    if (capability.status === "checking") {
      label.textContent = remaining > 0
        ? "Checking Sidera capabilities. JSON export is available."
        : "Sidera availability is still unknown. Reopen this section to check again.";
      if (remaining > 0) setTimeout(() => {
        if (label.closest("details").open) loadSideraCapabilities(remaining - 1);
      }, 500);
      return;
    }
    label.textContent = capability.constant_burn_exact
      ? `Native Sidera ${capability.version}: exact constant burn is supported.`
      : "Native Sidera is unavailable; JSON export can still be generated.";
  } catch (error) {
    label.textContent = error.message;
  }
}
document.querySelector(".sidera-export").addEventListener("toggle", (event) => {
  if (event.target.open) loadSideraCapabilities();
});

document.querySelectorAll("[data-geometry-export]").forEach((button) => {
  button.addEventListener("click", async () => {
    try {
      await downloadGeometryExport(button.dataset.geometryExport);
    } catch (error) {
      const message = document.getElementById("geometry-export-message");
      message.textContent = error.message;
      message.className = "form-message error";
    }
  });
});

document.getElementById("workspace-save").addEventListener("click", async () => {
  const message = document.getElementById("workspace-message");
  try {
    const data = await normalizedWorkspace(loadedWorkspace || analysisWorkspace());
    loadedWorkspace = data.workspace;
    downloadText("rocket-study.rplab.json", data.normalized_json, "application/json;charset=utf-8");
    message.textContent = `${loadedWorkspace.cases.length} workspace with cases downloaded.`;
  } catch (error) {
    message.textContent = error.message;
  }
});

document.getElementById("workspace-report").addEventListener("click", async () => {
  const message = document.getElementById("workspace-message");
  try {
    const data = await normalizedWorkspace(loadedWorkspace || analysisWorkspace(), true);
    loadedWorkspace = data.workspace;
    downloadText("rocket-study-report.html", data.report.html, "text/html;charset=utf-8");
    message.textContent = "Printable HTML report downloaded.";
  } catch (error) {
    message.textContent = error.message;
  }
});

document.getElementById("workspace-open").addEventListener("change", async (event) => {
  const message = document.getElementById("workspace-message");
  const [file] = event.target.files;
  if (!file) return;
  try {
    const data = await normalizedWorkspace(JSON.parse(await file.text()));
    loadedWorkspace = data.workspace;
    const burnCase = loadedWorkspace.cases.find(
      (item) => item.model === "standalone-constant-burn" && item.results?.artifact,
    );
    if (burnCase) renderBurn(burnCase.results.artifact, burnCase.inputs);
    const changed = loadedWorkspace.cases.filter((item) => data.case_states[item.case_id] === "other_revision");
    message.textContent = `${loadedWorkspace.name}: ${loadedWorkspace.cases.length} case opened.`
      + (changed.length ? ` Solve again, the model has changed since: ${changed.map((item) => item.name).join(", ")}.` : "");
  } catch (error) {
    message.textContent = error.message;
  }
});

document.getElementById("workspace-duplicate").addEventListener("click", async () => {
  const message = document.getElementById("workspace-message");
  try {
    const workspace = structuredClone(loadedWorkspace || analysisWorkspace());
    if (!workspace.cases.length) throw new Error("No case found to duplicate.");
    const copy = structuredClone(workspace.cases[0]);
    const identifiers = new Set(workspace.cases.map((item) => item.case_id));
    let suffix = 1;
    while (identifiers.has(`${copy.case_id}-copy-${suffix}`)) suffix += 1;
    copy.case_id = `${copy.case_id}-copy-${suffix}`;
    copy.name = `${copy.name} copy ${suffix}`;
    workspace.cases.push(copy);
    const data = await normalizedWorkspace(workspace);
    loadedWorkspace = data.workspace;
    message.textContent = `${copy.name} generated; total ${loadedWorkspace.cases.length} vaka.`;
  } catch (error) {
    message.textContent = error.message;
  }
});

bindViewResource("isentropic", "isentropic-charts-status", loadIsentropicCharts, "reference charts");

const equilibriumPair = document.getElementById("equilibrium-pair");
equilibriumPair.addEventListener("change", () => {
  const form = document.getElementById("equilibrium-sweep-form");
  const ranges = {
    LOX_LH2: [4, 8],
    LOX_CH4: [2, 5],
    LOX_RP1: [2, 3.5],
    NTO_MMH: [1.2, 2.6],
  };
  const [minimum, maximum] = ranges[equilibriumPair.value];
  form.elements.minimum_ratio.value = minimum;
  form.elements.maximum_ratio.value = maximum;
});

const pairReferences = {};
let chemistryCapabilities;

function loadChemistryCapabilities() {
  chemistryCapabilities ??= fetch("/api/v1/chemistry-capabilities", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}",
      signal: AbortSignal.timeout(10_000),
  }).then((response) => calculationResponse(response, "Chemistry capabilities could not be read."))
    .then((payload) => {
    for (const pair of payload.data.propellant_pairs) pairReferences[pair.key] = pair.reference_oxidizer_fuel_ratio;
    const library = payload.data.providers.find((item) => item.key === "cea-library");
    const option = document.querySelector('#performance-provider option[value="compare"]');
    if (library && library.available && option) {
      option.disabled = false;
      option.textContent = `Local + NASA CEA ${library.version}`;
    }
    }).catch((error) => {
      chemistryCapabilities = undefined;
      throw error;
    });
  return chemistryCapabilities;
}
bindViewResource("performance", "chemistry-capabilities-status", loadChemistryCapabilities, "optional chemistry providers");

const performancePair = document.getElementById("performance-pair");
performancePair.addEventListener("change", () => {
  const reference = pairReferences[performancePair.value];
  if (reference) performancePair.form.elements.oxidizer_fuel_ratio.value = reference;
});

async function openPerformance(pairKey) {
  const isCatalogCurrent = currentCalculation(propellantForm);
  const message = propellantForm.querySelector(".form-message");
  try {
    await loadChemistryCapabilities();
    if (!isCatalogCurrent()) return;
    const reference = pairReferences[pairKey];
    if (!Number.isFinite(reference)) throw new Error("The selected pair has no reference mixture ratio.");
    const form = performancePair.form;
    performancePair.value = pairKey;
    form.elements.oxidizer_fuel_ratio.value = reference;
    performancePair.dispatchEvent(new Event("change", { bubbles: true }));
    window.location.hash = "#performance";
  } catch (error) {
    if (isCatalogCurrent()) {
      message.textContent = error.message;
      message.className = "form-message error";
    }
  }
}

const categoryLabels = { liquid: "Liquid–liquid", solid: "Solid", hybrid: "Hybrid" };

function textElement(tag, text, className) {
  const element = document.createElement(tag);
  element.textContent = text;
  if (className) element.className = className;
  return element;
}

function tradeColumn(title, items) {
  const column = document.createElement("div");
  column.append(textElement("h4", title));
  const list = document.createElement("ul");
  for (const item of items) list.append(textElement("li", item));
  column.append(list);
  return column;
}

function propellantCard(record) {
  const card = document.createElement("article");
  card.className = "propellant-card";

  const header = document.createElement("header");
  const titleBlock = document.createElement("div");
  titleBlock.append(textElement("span", record.key.toUpperCase(), "eyebrow"));
  titleBlock.append(textElement("h3", record.name));
  header.append(titleBlock, textElement("span", categoryLabels[record.category], "category-tag"));

  const isp = document.createElement("div");
  isp.className = "isp-range";
  isp.append(
    textElement("span", "REPRESENTATIVE VACUUM ISP"),
    textElement("strong", `${record.vacuum_isp_min_s}–${record.vacuum_isp_max_s} s`),
  );

  const details = document.createElement("dl");
  for (const [label, value] of [
    ["Fuel", record.fuel],
    ["Oxidizer", record.oxidizer],
    ["Storage", record.storage],
    ["Ignition", record.ignition],
    ["Mixture note", record.mixture_ratio_note],
  ]) {
    const row = document.createElement("div");
    row.append(textElement("dt", label), textElement("dd", value));
    details.append(row);
  }

  if (record.published_isp_s !== null) {
    const row = document.createElement("div");
    row.append(
      textElement("dt", "NASA KSC sample Isp"),
      textElement("dd", `${record.published_isp_s} s · ${record.published_isp_source}`),
    );
    details.append(row);
  }

  const trades = document.createElement("div");
  trades.className = "trade-list";
  trades.append(
    tradeColumn("Strengths", record.strengths),
    tradeColumn("Limitations", record.limitations),
  );

  const chemistry = document.createElement("div");
  chemistry.className = "computability";
  chemistry.append(textElement("p", record.computability_note));
  if (record.thermochemistry_pair) {
    const action = textElement("button", "Calculate performance", "btn-secondary");
    action.type = "button";
    action.dataset.currentResult = "";
    action.addEventListener("click", () => openPerformance(record.thermochemistry_pair));
    chemistry.append(action);
  }
  card.append(header, isp, details, trades, chemistry);
  return card;
}

function loadPropellants(form) {
  const grid = document.getElementById("propellant-grid");
  return runCalculation(form, "Loading catalog…", async () => {
    const response = await fetch("/api/v1/propellants", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(formPayload(form)),
    });
    return calculationResponse(response, "Catalog could not be loaded.");
  }, (payload) => {
    for (const card of grid.querySelectorAll(".propellant-card")) card.remove();
    grid.append(...payload.data.records.map(propellantCard));
    return { message: `${payload.data.count} system(s) shown.` };
  });
}

const propellantForm = document.getElementById("propellant-form");
propellantForm.addEventListener("submit", (event) => {
  event.preventDefault();
  loadPropellants(propellantForm);
});
queueInitialSolve(propellantForm);

