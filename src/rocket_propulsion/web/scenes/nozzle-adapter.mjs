/* nozzle-adapter.mjs — /api/v1/nozzle-contour result → the geometry and GPU tables that the
   vendored Sunumatik nozzle-flow layers expect (presets/roket_lule_akis_3b: lule-model.mjs
   geometri() and akisTablolari(), consumed by lule-akis-gpu.mjs akisKur and lule-motor.mjs).

   Nothing here re-derives the flow: contour, local Mach number and static/total temperature come
   from the API stations; this module only interpolates them onto the evenly spaced tables the
   shaders sample. Pure functions (no THREE, no DOM), so Node can check them. */

const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

/** Linear interpolation on ascending xs; clamps outside the range. */
export function interpolate(xs, ys, x) {
  if (x <= xs[0]) return ys[0];
  const last = xs.length - 1;
  if (x >= xs[last]) return ys[last];
  let lo = 0, hi = last;
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (xs[mid] <= x) lo = mid; else hi = mid;
  }
  const w = (x - xs[lo]) / (xs[hi] - xs[lo]);
  return ys[lo] + w * (ys[hi] - ys[lo]);
}

/** Geometry object with the fields of lule-model.mjs geometri(); x runs from the injector face
    (negative) through the throat (0) to the exit plane (L). */
export function geometryFromContour(data) {
  const stations = data.stations;
  if (!Array.isArray(stations) || stations.length < 3) throw new Error("The contour has too few stations.");
  const xs = stations.map((s) => s.x_m), rs = stations.map((s) => s.radius_m);
  for (let i = 1; i < xs.length; i++) if (!(xs[i] > xs[i - 1])) throw new Error("Contour stations must increase in x.");
  const rt = data.throat_radius_m, re = data.exit_radius_m, rc = data.chamber_radius_m;
  const xEnj = xs[0], L = xs[xs.length - 1], eps = data.area_ratio;
  const R = (x) => interpolate(xs, rs, clamp(x, xEnj, L));
  const egim = (x) => { const h = 1e-3 * rt; return Math.atan2(R(x + h) - R(x - h), 2 * h); };
  /** x in the diverging section where the local area ratio equals e (bisection). */
  const xAlan = (e) => {
    if (!(e > 1)) return 0;
    if (e >= eps) return L;
    let a = 0, b = L;
    for (let i = 0; i < 60; i++) { const m = 0.5 * (a + b); if ((R(m) / rt) ** 2 < e) a = m; else b = m; }
    return 0.5 * (a + b);
  };
  let thetaN = 0;
  for (const x of xs) if (x > 0) thetaN = Math.max(thetaN, egim(x));
  const deg = 180 / Math.PI;
  return {
    eps, rt, rc, re, L, xEnj, kontur: stations.map((s) => [s.x_m, s.radius_m]), At: Math.PI * rt * rt,
    thetaN: thetaN * deg, thetaE: egim(L - 1e-3 * rt) * deg, raoGecerli: true, raoDisarida: false, xAlan, egim, R,
  };
}

/** GPU tables with the layout of lule-model.mjs akisTablolari(): area table [R, dR/dx, M, u_display]
    on evenly spaced x, and the inverse flight-time table. M and u come from the API stations.
    u_display = (u/a0)^exponent is the display time compression used by the vendored scene. */
export function flowTables(geo, data, { n = 512, extension = null, exponent = 0.6 } = {}) {
  const stations = data.stations;
  const xs = stations.map((s) => s.x_m);
  const machs = stations.map((s) => s.mach);
  const temperatures = stations.map((s) => s.temperature_total_ratio);
  const x0 = geo.xEnj, x1 = geo.L + (extension ?? 1.4 * geo.re);
  const exitMach = machs[machs.length - 1];
  const exitSpeed = exitMach * Math.sqrt(temperatures[temperatures.length - 1]);
  const area = new Float32Array(n * 4), xGrid = new Float64Array(n), shown = new Float64Array(n);
  for (let i = 0; i < n; i++) {
    const x = x0 + (x1 - x0) * i / (n - 1);
    xGrid[i] = x;
    const inside = x <= geo.L;
    const h = 0.5 * (x1 - x0) / (n - 1);
    const a = Math.max(x0, x - h), b = Math.min(geo.L, x + h);
    const slope = inside && b > a ? (geo.R(b) - geo.R(a)) / (b - a) : 0;
    const mach = inside ? interpolate(xs, machs, x) : exitMach;
    const speed = inside ? mach * Math.sqrt(interpolate(xs, temperatures, x)) : exitSpeed;
    shown[i] = Math.max(1e-3, speed) ** exponent;
    area.set([inside ? geo.R(x) : geo.re, slope, mach, shown[i]], i * 4);
  }
  const tau = new Float64Array(n);
  for (let i = 1; i < n; i++) tau[i] = tau[i - 1] + (xGrid[i] - xGrid[i - 1]) * 0.5 * (1 / shown[i] + 1 / shown[i - 1]);
  const total = tau[n - 1], time = new Float32Array(n * 4);
  let j = 0;
  for (let k = 0; k < n; k++) {
    const target = total * k / (n - 1);
    while (j < n - 2 && tau[j + 1] < target) j++;
    const w = clamp((target - tau[j]) / Math.max(1e-12, tau[j + 1] - tau[j]), 0, 1);
    const x = xGrid[j] + (xGrid[j + 1] - xGrid[j]) * w;
    time.set([(x - x0) / (x1 - x0), 0, 0, 0], k * 4);
  }
  return { n, x0, x1, alan: area, zaman: time, T: total, us: exponent };
}
