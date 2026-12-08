/* Rocket Propulsion Lab — chart interaction and extra visuals.
 *
 * This layer does not calculate: every number comes from the Python API. Sweeps call existing endpoints
 * (normal-shock, oblique-shock, duct-flow, rocket-equation, nozzle-contour) with different
 * inputs; the browser only scales, counts (histogram) and draws.
 *
 * Sunumatik desenleri (vendor/sunumatik, PROVENANCE.json):
 *   · chart-theme.css series slots (--color-data-N) and dash patterns as secondary encoding
 *   · hover_effects "m-ipucu" (value tooltip), "k-odak" (fade the rest),
 *     "k-kaldir" (card lift) — sizes adapted to this app, ≤ 300 ms
 *   · grafik-cekirdek 1–2–2.5–5 tick rule (app.js axisTicks) and typographic minus
 * Shared functions come from app.js: formatValue, svgElement, axisTicks, chartTick.     */

(() => {
  const W = 720;
  const H = 280;

  /* ── helpers ──────────────────────────────────────────────────────── */

  const el = (tag, attributes = {}, text = "") => svgElement(tag, attributes, text);
  const fmt = (value) => formatValue(value, "value");
  // On-chart labels: four significant digits (datawiz: no excess digits); tooltips keep fmt.
  const shortNumber = new Intl.NumberFormat("en-US", { maximumSignificantDigits: 4 });
  const short = (value) => shortNumber.format(value);
  const linspace = (a, b, n) => Array.from({ length: n }, (_, i) => a + (b - a) * i / (n - 1));

  async function post(url, body) {
    const response = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
      signal: AbortSignal.timeout(30_000),
    });
    const payload = await response.json();
    if (!response.ok) throw new Error(apiErrorMessage(payload, "Request failed."));
    return payload.data;
  }

  /** Run a complete sweep with bounded concurrency; never cache a partial curve. */
  async function pool(factories, limit = 2) {
    const results = new Array(factories.length).fill(null);
    let next = 0;
    let failure;
    async function worker() {
      while (!failure && next < factories.length) {
        const index = next++;
        try { results[index] = await factories[index](); } catch (error) { failure = error; }
      }
    }
    await Promise.all(Array.from({ length: Math.min(limit, factories.length) }, worker));
    if (failure) throw failure;
    return results;
  }

  const cache = new Map();
  function cached(key, factory) {
    if (!cache.has(key)) cache.set(key, factory().catch((error) => { cache.delete(key); throw error; }));
    return cache.get(key);
  }

  const byId = (id) => document.getElementById(id);
  const values = (form) => Object.fromEntries(new FormData(form).entries());

  /** Linear axis object compatible with app.js axisTicks (fraction ↔ value). */
  function linearAxis(lower, upper) {
    const span = upper - lower || 1;
    return { tick: (fraction) => lower + fraction * span, fraction: (v) => (v - lower) / span };
  }

  /* ── ipucu (m-ipucu) ───────────────────────────────────────────────── */

  const tip = document.createElement("div");
  tip.className = "chart-tip";
  tip.setAttribute("role", "status");
  tip.hidden = true;
  document.body.append(tip);

  function showTip(html, clientX, clientY) {
    tip.innerHTML = html;
    tip.hidden = false;
    const box = tip.getBoundingClientRect();
    const x = Math.min(window.innerWidth - box.width - 12, clientX + 14);
    const y = clientY - box.height - 14 < 8 ? clientY + 18 : clientY - box.height - 14;
    tip.style.transform = `translate(${Math.max(8, x)}px, ${y}px)`;
  }
  const hideTip = () => { tip.hidden = true; };
  const escape = (text) => String(text).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

  function viewBoxPoint(svg, event) {
    const matrix = svg.getScreenCTM();
    if (!matrix) return null;
    const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse());
    return { x: point.x, y: point.y };
  }

  /* ── pointer read-out and series emphasis on line charts ──────────── */

  function legendNames(svg) {
    return [...(svg.closest("figure")?.querySelectorAll(".chart-legend span") || [])].map((s) => s.textContent);
  }

  function bindLineHover(svg) {
    if (svg.__hoverBound) return;
    svg.__hoverBound = true;
    svg.addEventListener("pointermove", (event) => {
      const chart = svg.__chart;
      if (!chart) return;
      const p = viewBoxPoint(svg, event);
      const { left, top, width, height } = chart.plot;
      svg.querySelector(".chart-hover")?.remove();
      if (!p || p.x < left || p.x > left + width || p.y < top || p.y > top + height) { hideTip(); return; }
      const names = legendNames(svg);
      const group = el("g", { class: "chart-hover chart-deco" });
      const rows = [];
      let anchorX = null;
      chart.series.forEach((series, index) => {
        let best = null;
        for (const point of series.points) {
          const d = Math.abs(chart.xScale(point.x) - p.x);
          if (!best || d < best.d) best = { d, point };
        }
        if (!best || best.d > width / 8) return;
        const cx = chart.xScale(best.point.x);
        const cy = chart.yScale(best.point.y);
        anchorX ??= { cx, x: best.point.x };
        group.append(el("circle", { cx: cx.toFixed(1), cy: cy.toFixed(1), r: 4.5, class: `hover-dot ${series.className}`, "data-series-slot": series.className.replace("series-", "") }));
        rows.push(`<span class="tip-row"><i class="tip-swatch ${series.className}"></i>${escape(names[index] || chart.yLabel)}<b>${fmt(best.point.y)}</b></span>`);
      });
      if (!anchorX) { hideTip(); return; }
      group.prepend(el("line", { x1: anchorX.cx, x2: anchorX.cx, y1: top, y2: top + height, class: "hover-guide" }));
      svg.append(group);
      showTip(`<span class="tip-head">${escape(chart.xLabel)} = ${fmt(anchorX.x)}</span>${rows.join("")}`, event.clientX, event.clientY);
    });
    svg.addEventListener("pointerleave", () => { svg.querySelector(".chart-hover")?.remove(); hideTip(); });
  }

  // k-odak: hovering a legend series fades the others.
  document.addEventListener("pointerover", (event) => {
    const item = event.target.closest?.(".chart-legend span");
    if (!item) return;
    const figure = item.closest("figure");
    const index = [...item.parentElement.children].indexOf(item);
    figure.querySelectorAll(".series-line").forEach((line, i) => line.classList.toggle("is-dimmed", i !== index));
  });
  document.addEventListener("pointerout", (event) => {
    const item = event.target.closest?.(".chart-legend span");
    if (item) item.closest("figure").querySelectorAll(".is-dimmed").forEach((line) => line.classList.remove("is-dimmed"));
  });

  // Bars, points and area bands: every element with data-tip shows a tooltip.
  document.addEventListener("pointermove", (event) => {
    const target = event.target.closest?.("[data-tip]");
    if (target && target.closest(".sci-chart")) showTip(target.dataset.tip, event.clientX, event.clientY);
  });
  document.addEventListener("pointerout", (event) => {
    if (event.target.closest?.("[data-tip]")) hideTip();
  });

  /* ── solved-state marker ─────────────────────────────────────────── */

  function setMarker(id, marker) {
    const svg = byId(id);
    if (!svg) return;
    svg.__marker = marker;
    drawMarker(svg);
  }

  function drawMarker(svg) {
    svg.querySelector(".chart-marker")?.remove();
    const chart = svg.__chart;
    const marker = svg.__marker;
    if (!chart || !marker || !Number.isFinite(marker.x)) return;
    const { top, height, left, width } = chart.plot;
    const cx = chart.xScale(marker.x);
    if (cx < left - 1 || cx > left + width + 1) return;
    const group = el("g", { class: "chart-marker chart-deco" });
    group.append(el("line", { x1: cx, x2: cx, y1: top, y2: top + height, class: "marker-line" }));
    for (const y of marker.ys || []) {
      if (Number.isFinite(y)) group.append(el("circle", { cx, cy: chart.yScale(y), r: 5.5, class: "marker-dot" }));
    }
    const anchor = cx > left + width * 0.75 ? "end" : "start";
    group.append(el("text", { x: cx + (anchor === "end" ? -6 : 6), y: top + 13, "text-anchor": anchor, class: "marker-label" }, marker.label));
    svg.append(group);
  }

  /* ── effects on new drawings: reveal + interaction + marker ──────── */

  function decorate(svg) {
    if (svg.__chart) { bindLineHover(svg); drawMarker(svg); }
    if (!svg.__revealed) {
      svg.__revealed = true;
      svg.classList.add("is-revealing");
      setTimeout(() => svg.classList.remove("is-revealing"), 320);
    }
  }

  new MutationObserver((records) => {
    const touched = new Set();
    for (const record of records) {
      const svg = record.target;
      if (!(svg instanceof SVGSVGElement) || !svg.classList.contains("sci-chart")) continue;
      // Only a real redraw counts. Adding or removing our own hover/marker layers must not
      // re-trigger decorate(), or marker redraws would feed this observer forever.
      const nodes = [...record.addedNodes, ...record.removedNodes];
      if (nodes.every((node) => node.classList?.contains("chart-deco"))) continue;
      touched.add(svg);
    }
    touched.forEach(decorate);
  }).observe(document.querySelector("main"), { childList: true, subtree: true });

  /* ── shared SVG drawing pieces ──────────────────────────────────── */

  function frame(svg) {
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.replaceChildren();
  }

  function gridAndAxes(svg, plot, xAxis, yAxis, { xLabel, yLabel, xTicks = true, yTicks = true, integerX = false }) {
    if (xTicks) {
      for (const { fraction, label } of axisTicks(xAxis, { integer: integerX })) {
        const x = plot.left + fraction * plot.width;
        svg.append(el("line", { x1: x, x2: x, y1: plot.top, y2: plot.top + plot.height, class: "chart-grid-line" }),
          el("text", { x, y: plot.top + plot.height + 20, "text-anchor": "middle", class: "chart-tick" }, label));
      }
    }
    if (yTicks) {
      for (const { fraction, label } of axisTicks(yAxis)) {
        const y = plot.top + (1 - fraction) * plot.height;
        svg.append(el("line", { x1: plot.left, x2: plot.left + plot.width, y1: y, y2: y, class: "chart-grid-line" }),
          el("text", { x: plot.left - 10, y: y + 4, "text-anchor": "end", class: "chart-tick" }, label));
      }
    }
    svg.append(
      el("line", { x1: plot.left, x2: plot.left + plot.width, y1: plot.top + plot.height, y2: plot.top + plot.height, class: "chart-axis" }),
      el("line", { x1: plot.left, x2: plot.left, y1: plot.top, y2: plot.top + plot.height, class: "chart-axis" }),
    );
    if (xLabel) svg.append(el("text", { x: plot.left + plot.width / 2, y: H - 8, "text-anchor": "middle", class: "chart-axis-title" }, xLabel));
    if (yLabel) svg.append(el("text", { x: 16, y: plot.top + plot.height / 2, "text-anchor": "middle", transform: `rotate(-90 16 ${plot.top + plot.height / 2})`, class: "chart-axis-title" }, yLabel));
  }

  /**
   * Horizontal bars from zero. rows: [{label, segments: [{value, slot, name}]}].
   * Stacked segments share a row; negative values extend left of zero.
   */
  /** Splits a label longer than 22 characters at the space nearest its middle. */
  function wrapLabel(text) {
    if (text.length <= 22 || !text.includes(" ")) return [text];
    const middle = text.length / 2;
    let cut = -1;
    for (let i = 0; i < text.length; i++) if (text[i] === " " && (cut < 0 || Math.abs(i - middle) < Math.abs(cut - middle))) cut = i;
    return [text.slice(0, cut), text.slice(cut + 1)];
  }

  function renderBars(svg, rows, { unit, xLabel }) {
    frame(svg);
    if (!rows.length) return;
    // Stacked segments carry meaning by colour; name them on the chart so colour is not the
    // only cue (datawiz: renk tek ipucu olamaz).
    const kinds = new Map();
    for (const row of rows) for (const s of row.segments) if (s.name && !kinds.has(s.slot)) kinds.set(s.slot, s.name);
    const stacked = rows.some((row) => row.segments.length > 1);
    const top = stacked ? 34 : 12;
    // Category labels: long ones wrap onto two lines; the left margin fits the longest line.
    const lines = rows.map((row) => wrapLabel(String(row.label)));
    const longest = Math.max(...lines.flat().map((line) => line.length));
    const left = Math.round(Math.min(Math.max(longest * 6.8 + 24, 96), W * 0.4));
    const plot = { left, top, width: W - left - 64, height: H - top - 48 };
    if (stacked) {
      let x = plot.left;
      for (const [slot, name] of kinds) {
        svg.append(el("rect", { x, y: 8, width: 14, height: 14, rx: 3, class: `bar series-${slot} legend-key`, "data-series-slot": slot }),
          el("text", { x: x + 20, y: 19, class: "bar-label" }, name));
        x += 34 + name.length * 7.5;
      }
    }
    const totals = rows.map((row) => row.segments.reduce((sum, s) => sum + Math.max(0, s.value), 0));
    const negatives = rows.map((row) => row.segments.reduce((sum, s) => sum + Math.min(0, s.value), 0));
    const xMax = Math.max(...totals, 0);
    const xMin = Math.min(...negatives, 0);
    // headroom for the end-of-bar value label
    const xAxis = linearAxis(xMin, xMax === xMin ? xMin + 1 : xMax * 1.2);
    gridAndAxes(svg, plot, xAxis, null, { xLabel, yTicks: false });
    const band = plot.height / rows.length;
    const barHeight = Math.min(34, band * 0.62);
    const zero = plot.left + xAxis.fraction(0) * plot.width;
    rows.forEach((row, index) => {
      const cy = plot.top + band * (index + 0.5);
      const label = el("text", { x: plot.left - 12, y: cy + 4 - (lines[index].length - 1) * 7, "text-anchor": "end", class: "bar-label" });
      lines[index].forEach((line, n) => label.append(el("tspan", { x: plot.left - 12, dy: n ? 14 : 0 }, line)));
      svg.append(label);
      let positive = 0;
      let negative = 0;
      for (const segment of row.segments) {
        const start = segment.value >= 0 ? positive : negative + segment.value;
        if (segment.value >= 0) positive += segment.value; else negative += segment.value;
        const x0 = plot.left + xAxis.fraction(start) * plot.width;
        const width = Math.abs(segment.value) / (xAxis.tick(1) - xAxis.tick(0)) * plot.width;
        svg.append(el("rect", {
          x: x0.toFixed(1), y: (cy - barHeight / 2).toFixed(1), width: Math.max(0.5, width).toFixed(1), height: barHeight.toFixed(1),
          rx: 3, class: `bar series-${segment.slot}`, "data-series-slot": segment.slot,
          "data-tip": `<span class="tip-head">${escape(row.label)}</span><span class="tip-row"><i class="tip-swatch series-${segment.slot}"></i>${escape(segment.name || "")}<b>${fmt(segment.value)} ${escape(unit)}</b></span>`,
        }));
      }
      const end = plot.left + xAxis.fraction(positive) * plot.width;
      svg.append(el("text", { x: end + 6, y: cy + 4, class: "bar-value" }, `${short(positive + negative)} ${unit}`.trim()));
    });
    svg.append(el("line", { x1: zero, x2: zero, y1: plot.top, y2: plot.top + plot.height, class: "chart-axis" }));
  }

  /** Vertical histogram from zero with optional reference lines [{x, label}]. */
  function renderHistogram(svg, samples, { xLabel, references = [] }) {
    frame(svg);
    const finite = samples.filter(Number.isFinite);
    if (finite.length < 2) return;
    const min = Math.min(...finite);
    const max = Math.max(...finite);
    const bins = Math.max(5, Math.min(30, Math.ceil(Math.sqrt(finite.length))));
    const width = (max - min) / bins || 1;
    const counts = new Array(bins).fill(0);
    for (const value of finite) counts[Math.min(bins - 1, Math.floor((value - min) / width))] += 1;
    const plot = { left: 72, top: 16, width: W - 72 - 20, height: H - 16 - 48 };
    const xAxis = linearAxis(min, max);
    const yAxis = linearAxis(0, Math.max(...counts) * 1.08);
    gridAndAxes(svg, plot, xAxis, yAxis, { xLabel, yLabel: "Sample count" });
    counts.forEach((count, index) => {
      const x0 = plot.left + index / bins * plot.width;
      const h = count / yAxis.tick(1) * plot.height;
      svg.append(el("rect", {
        x: (x0 + 1).toFixed(1), y: (plot.top + plot.height - h).toFixed(1), width: Math.max(1, plot.width / bins - 2).toFixed(1), height: h.toFixed(1),
        class: "bar series-1", "data-series-slot": "1",
        "data-tip": `<span class="tip-head">${fmt(min + index * width)} – ${fmt(min + (index + 1) * width)}</span><span class="tip-row">Sample<b>${count}</b></span>`,
      }));
    });
    for (const reference of references) {
      const x = plot.left + xAxis.fraction(reference.x) * plot.width;
      svg.append(el("line", { x1: x, x2: x, y1: plot.top, y2: plot.top + plot.height, class: "marker-line" }),
        el("text", { x: x + 5, y: plot.top + 12, class: "marker-label" }, reference.label));
    }
  }

  /** Min–max ranges per row (dumbbell), slot per category. */
  function renderRanges(svg, rows, { xLabel, unit }) {
    frame(svg);
    if (!rows.length) return;
    const plot = { left: 168, top: 12, width: W - 168 - 70, height: H - 12 - 48 };
    const low = Math.min(...rows.map((r) => r.min));
    const high = Math.max(...rows.map((r) => r.max));
    const pad = (high - low) * 0.06 || 1;
    const xAxis = linearAxis(low - pad, high + pad);
    gridAndAxes(svg, plot, xAxis, null, { xLabel, yTicks: false });
    const band = plot.height / rows.length;
    rows.forEach((row, index) => {
      const cy = plot.top + band * (index + 0.5);
      const x0 = plot.left + xAxis.fraction(row.min) * plot.width;
      const x1 = plot.left + xAxis.fraction(row.max) * plot.width;
      const tipText = `<span class="tip-head">${escape(row.label)}</span><span class="tip-row"><i class="tip-swatch series-${row.slot}"></i>${escape(row.group)}<b>${fmt(row.min)}–${fmt(row.max)} ${escape(unit)}</b></span>`;
      svg.append(
        el("text", { x: plot.left - 12, y: cy + 4, "text-anchor": "end", class: "bar-label" }, row.label),
        el("line", { x1: x0, x2: x1, y1: cy, y2: cy, class: `range-line series-${row.slot}`, "data-series-slot": row.slot, "data-tip": tipText }),
        el("circle", { cx: x0, cy, r: 6, class: `range-end series-${row.slot}`, "data-series-slot": row.slot, "data-tip": tipText }),
        el("circle", { cx: x1, cy, r: 6, class: `range-end series-${row.slot}`, "data-series-slot": row.slot, "data-tip": tipText }),
        el("text", { x: x1 + 10, y: cy + 4, class: "bar-value" }, `${short(row.min)}–${short(row.max)}`),
      );
    });
  }

  /* Mach colour: the 3D scenes' map (vendor/sunumatik/.../lule-akis-gpu.mjs MACH_HARITASI, Moreland
     cool–warm, red subsonic → grey sonic → blue supersonic), log-symmetric about M = 1 over 1/4.5…4.5.
     Copied, not imported: this file is a classic script. One Mach encoding across 2D and 3D. */
  const MACH_STOPS = ["#b40426", "#d65244", "#ee8468", "#f7ac8e", "#f2cbb7", "#dddcdc",
    "#c0d4f5", "#9ebeff", "#7b9ff9", "#5977e3", "#3b4cc0"];
  const machPosition = (mach) => Math.min(1, Math.max(0, 0.5 + Math.log(mach) / (2 * Math.log(4.5))));
  function machColor(mach) {
    const at = machPosition(mach) * (MACH_STOPS.length - 1);
    const i = Math.min(MACH_STOPS.length - 2, Math.floor(at));
    return `color-mix(in oklab, ${MACH_STOPS[i + 1]} ${Math.round((at - i) * 100)}%, ${MACH_STOPS[i]})`;
  }

  /**
   * Axisymmetric flow field: the contour drawn at true aspect ratio, each station
   * interval filled by its mean Mach number on the 3D scenes' Mach map.
   */
  function renderMachField(svg, stations, { caption } = {}) {
    if (!svg) return;
    frame(svg);
    const valid = stations.filter((s) => Number.isFinite(s.x_m) && Number.isFinite(s.radius_m) && Number.isFinite(s.mach));
    if (valid.length < 2) return;
    const xMin = Math.min(...valid.map((s) => s.x_m));
    const xMax = Math.max(...valid.map((s) => s.x_m));
    const rMax = Math.max(...valid.map((s) => s.radius_m));
    const machMin = Math.min(...valid.map((s) => s.mach));
    const machMax = Math.max(...valid.map((s) => s.mach));
    const margin = { left: 24, right: 150, top: 18, bottom: 18 };
    const scale = Math.min((W - margin.left - margin.right) / (xMax - xMin), (H - margin.top - margin.bottom) / (2 * rMax));
    const cx = margin.left + ((W - margin.left - margin.right) - (xMax - xMin) * scale) / 2;
    const cy = H / 2;
    const X = (x) => cx + (x - xMin) * scale;
    const R = (r) => r * scale;
    for (let i = 0; i < valid.length - 1; i += 1) {
      const a = valid[i];
      const b = valid[i + 1];
      const mach = (a.mach + b.mach) / 2;
      svg.append(el("polygon", {
        points: [[X(a.x_m), cy - R(a.radius_m)], [X(b.x_m), cy - R(b.radius_m)], [X(b.x_m), cy + R(b.radius_m)], [X(a.x_m), cy + R(a.radius_m)]]
          .map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(" "),
        class: "field-strip",
      // thin outline in the same colour: no anti-aliasing seam between neighbouring bands
        style: `--strip: ${machColor(mach)}; fill: var(--strip); stroke: var(--strip); stroke-width: 0.8`,
        "data-tip": `<span class="tip-head">x = ${fmt(a.x_m)} m</span><span class="tip-row">Mach<b>${fmt(mach)}</b></span><span class="tip-row">r<b>${fmt(a.radius_m)} m</b></span><span class="tip-row">p/p₀<b>${fmt(a.pressure_total_ratio)}</b></span>`,
      }));
    }
    const wall = (sign) => valid.map((s, i) => `${i ? "L" : "M"}${X(s.x_m).toFixed(1)},${(cy + sign * R(s.radius_m)).toFixed(1)}`).join(" ");
    svg.append(
      el("path", { d: wall(-1), class: "field-wall" }),
      el("path", { d: wall(1), class: "field-wall" }),
      el("line", { x1: X(xMin), x2: X(xMax), y1: cy, y2: cy, class: "field-axis" }),
    );
    const throat = valid.reduce((best, s) => (s.radius_m < best.radius_m ? s : best));
    svg.append(el("text", { x: X(throat.x_m), y: cy - R(throat.radius_m) - 8, "text-anchor": "middle", class: "field-label" }, "throat · M = 1"));
    const exit = valid.at(-1);
    svg.append(el("text", { x: X(exit.x_m) + 8, y: cy + 4, class: "field-label" }, `Mₑ = ${exit.mach.toFixed(2)}`));
    // colour key: the 3D scale's log ticks inside this field's range, highest first
    const legendX = W - 118;
    svg.append(el("text", { x: legendX, y: 30, class: "field-label" }, caption || "Local Mach"));
    const ticks = [4, 2, 1, 0.5, 0.25].filter((mach) => mach <= machMax * 1.15 && mach >= machMin * 0.85);
    ticks.forEach((mach, i) => {
      svg.append(
        el("rect", { x: legendX, y: 42 + i * 26, width: 22, height: 22, rx: 3, class: "field-strip", style: `fill: ${machColor(mach)}` }),
        el("text", { x: legendX + 30, y: 57 + i * 26, class: "chart-tick" }, mach === 1 ? "1 · sonic" : String(mach)),
      );
    });
  }

  /** Line chart via app.js renderLineChart plus a state marker. */
  function lineChart(id, series, labels, marker) {
    const svg = byId(id);
    if (!svg) return;
    svg.__marker = marker || null;
    renderLineChart(svg, series, labels);
  }

  /* ── module-specific visuals ─────────────────────────────────────── */

  const handlers = {
    "isentropic-form"(data, form) {
      const label = `M = ${fmt(data.mach)}`;
      const onReferenceCurve = Number(form.elements.gamma.value) === 1.4;
      setMarker("isentropic-ratios-chart", onReferenceCurve
        ? { x: data.mach, ys: [data.pressure_total_ratio, data.temperature_total_ratio, data.density_total_ratio], label } : null);
      setMarker("area-mach-chart", onReferenceCurve ? { x: data.mach, ys: [data.area_critical_ratio], label } : null);
    },

    async "shock-form"(data, form, isCurrent) {
      const gamma = Number(values(form).gamma);
      const sweep = await cached(`normal:${gamma}`, async () => {
        const machs = linspace(1.02, 5, 40);
        const rows = await pool(machs.map((m) => () => post("/api/v1/normal-shock", { upstream_mach: m, gamma })));
        return rows.map((row, i) => ({ m1: machs[i], ...row }));
      });
      if (!isCurrent()) return;
      const m1 = Number(values(form).upstream_mach);
      lineChart("normal-shock-jump-chart", [
        { data: sweep, x: "m1", y: "pressure_ratio", className: "series-1" },
        { data: sweep, x: "m1", y: "temperature_ratio", className: "series-2" },
        { data: sweep, x: "m1", y: "density_ratio", className: "series-3" },
      ], { xLabel: "M₁", yLabel: "Jump ratio" }, { x: m1, ys: [data.pressure_ratio, data.temperature_ratio, data.density_ratio], label: `M₁ = ${fmt(m1)}` });
      lineChart("normal-shock-loss-chart", [
        { data: sweep, x: "m1", y: "downstream_mach", className: "series-1" },
        { data: sweep, x: "m1", y: "stagnation_pressure_ratio", className: "series-2" },
      ], { xLabel: "M₁", yLabel: "Dimensionless" }, { x: m1, ys: [data.downstream_mach, data.stagnation_pressure_ratio], label: `M₁ = ${fmt(m1)}` });
    },

    async "oblique-shock-form"(data, form, isCurrent) {
      const input = values(form);
      const m1 = Number(input.upstream_mach);
      const gamma = Number(input.gamma);
      const thetaMax = data.maximum_turning_angle_deg;
      const sweep = await cached(`oblique:${m1}:${gamma}`, async () => {
        const thetas = linspace(0.2, thetaMax * 0.999, 32);
        const call = (branch) => pool(thetas.map((t) => () => post("/api/v1/oblique-shock", { upstream_mach: m1, turning_angle_deg: t, branch, gamma })));
        const [weak, strong] = await Promise.all([call("weak"), call("strong")]);
        return {
          weak: weak.map((row, i) => ({ theta: thetas[i], beta: row.wave_angle_deg })),
          strong: strong.map((row, i) => ({ theta: thetas[i], beta: row.wave_angle_deg })),
        };
      });
      if (!isCurrent()) return;
      const theta = Number(input.turning_angle_deg);
      lineChart("oblique-shock-polar-chart", [
        { data: sweep.weak, x: "theta", y: "beta", className: "series-1" },
        { data: sweep.strong, x: "theta", y: "beta", className: "series-2" },
      ], { xLabel: "Flow deflection θ (°)", yLabel: "Shock angle β (°)" }, { x: theta, ys: [data.wave_angle_deg], label: `θ = ${fmt(theta)}°` });
    },

    async "duct-flow-form"(data, form, isCurrent) {
      const input = values(form);
      const gamma = Number(input.gamma);
      const sweep = await cached(`duct:${input.model}:${gamma}`, async () => {
        const machs = [...linspace(0.12, 0.98, 22), ...linspace(1.02, 3, 18)];
        const rows = await pool(machs.map((m) => () => post("/api/v1/duct-flow", { model: input.model, mach: m, gamma })));
        return rows.map((row, i) => ({ mach: machs[i], ...row }));
      });
      if (!isCurrent()) return;
      const mach = Number(input.mach);
      lineChart("duct-flow-chart", [
        { data: sweep, x: "mach", y: "temperature_critical_ratio", className: "series-1" },
        { data: sweep, x: "mach", y: "pressure_critical_ratio", className: "series-2" },
        { data: sweep, x: "mach", y: "stagnation_pressure_critical_ratio", className: "series-3" },
      ], { xLabel: "Mach", yLabel: "Ratio to sonic reference" }, { x: mach, ys: [data.temperature_critical_ratio, data.pressure_critical_ratio, data.stagnation_pressure_critical_ratio], label: `M = ${fmt(mach)}` });
      const caption = byId("duct-flow-chart")?.closest("figure")?.querySelector("figcaption");
      if (caption) caption.textContent = input.model === "fanno" ? "Fanno line" : "Rayleigh line";
    },

    async "rocket-form"(data, form, isCurrent) {
      const ve = data.effective_exhaust_velocity_m_s;
      const sweep = await cached(`rocket:${ve}`, async () => {
        const ratios = linspace(1.05, 12, 36);
        const rows = await pool(ratios.map((ratio) => () => post("/api/v1/rocket-equation", { initial_mass_kg: ratio, final_mass_kg: 1, effective_exhaust_velocity_m_s: ve })));
        return rows.map((row) => ({ ratio: row.mass_ratio, dv: row.delta_v_m_s }));
      });
      if (!isCurrent()) return;
      lineChart("rocket-dv-chart", [{ data: sweep, x: "ratio", y: "dv", className: "series-1" }],
        { xLabel: "Mass ratio m₀/mₓ", yLabel: "Ideal Δv (m/s)" }, { x: data.mass_ratio, ys: [data.delta_v_m_s], label: `m₀/mₓ = ${fmt(data.mass_ratio)}` });
    },

    "thrust-form"(data) {
      renderBars(byId("thrust-parts-chart"), [
        { label: "Momentum thrust", segments: [{ value: data.momentum_thrust_n, slot: 1, name: "ṁ·Vₑ" }] },
        { label: "Pressure thrust", segments: [{ value: data.pressure_thrust_n, slot: 2, name: "(pₑ − pₐ)·Aₑ" }] },
        { label: "Total thrust", segments: [{ value: data.total_thrust_n, slot: 3, name: "F" }] },
      ], { unit: "N", xLabel: "Thrust (N)" });
    },

    async "nozzle-form"(data, form, isCurrent) {
      const input = values(form);
      const geometry = await cached(`field:${input.area_ratio}:${input.gamma}:${input.throat_area_m2}`, () => post("/api/v1/nozzle-contour", {
        contour: "rao", throat_area_m2: input.throat_area_m2, area_ratio: input.area_ratio, gamma: input.gamma,
        half_angle_deg: 15, chamber_radius_ratio: 2.5, bell_length_fraction: 0.8, characteristic_count: 20,
        throat_angle_deg: 30, exit_angle_deg: 8, station_count: 121, axisymmetric_correction: true,
        include_exports: false, include_comparison: false, angular_segments: 32,
      }));
      if (isCurrent()) renderMachField(byId("nozzle-field-chart"), geometry.stations);
    },

    "geometry-form"(data) {
      renderMachField(byId("geometry-field-chart"), data.stations);
    },

    "equilibrium-sweep-form"(data) {
      const peak = data.points.reduce((best, p) => (p.equilibrium_vacuum_specific_impulse_s > best.equilibrium_vacuum_specific_impulse_s ? p : best));
      const label = `highest Isp · O/F = ${fmt(peak.oxidizer_fuel_ratio)}`;
      setMarker("of-isp-chart", { x: peak.oxidizer_fuel_ratio, ys: [peak.equilibrium_vacuum_specific_impulse_s], label });
      setMarker("of-temperature-chart", { x: peak.oxidizer_fuel_ratio, ys: [peak.adiabatic_flame_temperature_k], label });
    },

    "loss-budget-form"(data) {
      const terms = data.terms.filter((t) => t.enabled).sort((a, b) => b.thrust_loss_n - a.thrust_loss_n);
      renderBars(byId("loss-terms-chart"), terms.map((t) => ({ label: t.label, segments: [{ value: t.thrust_loss_n, slot: 2, name: "Thrust loss" }] })),
        { unit: "N", xLabel: "Thrust loss by term (N)" });
    },

    "staging-form"(data) {
      const rows = data.stages.map((stage, i) => ({
        label: `${i + 1}. stage · ${stage.name}`,
        segments: [
          { value: stage.propellant_mass_kg, slot: 1, name: "Propellant" },
          { value: stage.dry_mass_kg, slot: 2, name: "Dry structure" },
        ],
      }));
      rows.push({ label: "Payload", segments: [{ value: data.payload_mass_kg, slot: 3, name: "Payload" }] });
      renderBars(byId("staging-mass-chart"), rows, { unit: "kg", xLabel: "Mass (kg)" });
    },

    "engine-cycle-form"(data) {
      renderBars(byId("cycle-power-chart"), [
        { label: "Pump power", segments: [{ value: data.pump_power_w, slot: 1, name: "Required" }] },
        { label: "Turbine power", segments: [{ value: data.turbine_power_w, slot: 2, name: "Supplied" }] },
      ], { unit: "W", xLabel: "Shaft power (W)" });
    },

    "uncertainty-form"(data) {
      renderHistogram(byId("uncertainty-histogram-chart"), data.samples.map((s) => s.output), {
        xLabel: "Δv (m/s)",
        references: [
          { x: data.output_percentiles.p05, label: "P05" },
          { x: data.output_percentiles.p95, label: "P95" },
        ],
      });
    },

    "burn-form"(data) {
      const final = Object.fromEntries(data.final_state.tank_masses_kg);
      const names = { oxidizer: "Oxidizer", fuel: "Fuel" };
      renderBars(byId("burn-tank-chart"), data.summary.consumed_by_tank_kg.map(([tank, consumed]) => ({
        label: names[tank] || tank,
        segments: [
          { value: consumed, slot: 2, name: "Consumed" },
          { value: final[tank], slot: 1, name: "Remaining" },
        ],
      })), { unit: "kg", xLabel: "Tank mass (kg)" });
    },

    "rocket-performance-form"(data) {
      const chamber = data.result.chamber.mole_fractions.slice(0, 8);
      renderBars(byId("performance-species-chart"), chamber.map(([species, fraction]) => ({
        label: species,
        segments: [{ value: fraction, slot: 1, name: "mole fraction" }],
      })), { unit: "", xLabel: "Mole fraction" });
    },

    "propellant-form"(data) {
      const slots = { liquid: 1, solid: 2, hybrid: 3 };
      const groups = { liquid: "Liquid–liquid", solid: "Solid", hybrid: "Hybrid" };
      const rows = [...data.records].sort((a, b) => b.vacuum_isp_max_s - a.vacuum_isp_max_s).map((r) => ({
        label: r.name, min: r.vacuum_isp_min_s, max: r.vacuum_isp_max_s, slot: slots[r.category] || 4, group: groups[r.category] || r.category,
      }));
      renderRanges(byId("propellant-isp-chart"), rows, { xLabel: "Representative vacuum Isp (s)", unit: "s" });
    },
  };

  const supplementaryCharts = {
    "shock-form": ["normal-shock-jump-chart", "normal-shock-loss-chart"],
    "oblique-shock-form": ["oblique-shock-polar-chart"],
    "duct-flow-form": ["duct-flow-chart"],
    "rocket-form": ["rocket-dv-chart"],
    "nozzle-form": ["nozzle-field-chart"],
  };

  document.addEventListener("calculated", async (event) => {
    const form = event.target;
    const handler = handlers[form.id];
    if (!handler) return;
    const isCurrent = currentCalculation(form);
    const figures = (supplementaryCharts[form.id] ?? []).map((id) => {
      const figure = byId(id).closest("figure");
      let status = figure.querySelector(".chart-status");
      if (!status) {
        status = Object.assign(document.createElement("p"), { className: "form-message chart-status" });
        status.setAttribute("role", "status");
        figure.append(status);
      }
      figure.dataset.chartState = "pending";
      status.textContent = "Updating chart…";
      return { figure, status };
    });
    try {
      await handler(event.detail, form, isCurrent);
      if (!isCurrent()) return;
      for (const { figure, status } of figures) {
        delete figure.dataset.chartState;
        status.textContent = "";
      }
    } catch {
      if (!isCurrent()) return;
      for (const { figure, status } of figures) {
        figure.dataset.chartState = "failed";
        status.textContent = "Chart could not be drawn. Solve again to retry.";
      }
      if (!figures.length) {
        const message = form.querySelector(".form-message");
        message.textContent += " A chart could not be drawn.";
      }
    }
  });

  /* ── overview: live nozzle flow field ────────────────────────────── */

  async function overviewHero() {
    const svg = byId("overview-field-chart");
    if (!svg) return;
    const [geometry, nozzle] = await Promise.all([
        post("/api/v1/nozzle-contour", {
          contour: "rao", throat_area_m2: 0.01, area_ratio: 25, gamma: 1.22, half_angle_deg: 15,
          chamber_radius_ratio: 2.5, bell_length_fraction: 0.8, characteristic_count: 20, throat_angle_deg: 30,
          exit_angle_deg: 8, station_count: 121, axisymmetric_correction: true, include_exports: false,
          include_comparison: false, angular_segments: 32,
        }),
        post("/api/v1/nozzle", {
          chamber_pressure_pa: 7e6, chamber_temperature_k: 3500, throat_area_m2: 0.01, area_ratio: 25,
          ambient_pressure_pa: 0, gamma: 1.22, gas_constant_j_kg_k: 355,
        }),
    ]);
    renderMachField(svg, geometry.stations);
    const set = (id, value) => { const node = byId(id); if (node) node.textContent = value; };
    set("hero-thrust", fmt(nozzle.thrust_n));
    set("hero-isp", nozzle.specific_impulse_s.toFixed(1));
    set("hero-exit-mach", nozzle.exit_mach.toFixed(2));
    set("hero-mdot", nozzle.mass_flow_kg_s.toFixed(2));
  }
  bindViewResource("genel-bakis", "overview-example-status", overviewHero, "the overview example");

  // transient.js draws its bar, range and histogram charts with the same renderers.
  window.labCharts = { renderBars, renderRanges, renderHistogram };
})();
