/* regen-adapter.mjs — /api/v1/regen-chamber result → the cooled-wall slice of the vendored
   roket_motor_3b regen section (roket_3b_ortak/parca/yanma.mjs kurKanalDilimi: inner contour [[r, y]]
   with y = 0 at the first station and negative downstream; N, w, h, t channel geometry).

   Nothing here re-solves the wall: the contour, channel width/height and hot-wall thickness, hot-wall
   temperature, heat flux and coolant temperature come from the API stations; the channel count is the
   solved form's. This module only reorders and interpolates them. Pure functions (no THREE, no DOM). */

/** Linear interpolation on ascending xs; clamps outside the range. */
export function interpolate(xs, ys, x) {
  if (x <= xs[0]) return ys[0];
  const last = xs.length - 1;
  if (x >= xs[last]) return ys[last];
  let lo = 0, hi = last;
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (xs[mid] <= x) lo = mid; else hi = mid; }
  return ys[lo] + (ys[hi] - ys[lo]) * (x - xs[lo]) / (xs[hi] - xs[lo]);
}

const argmax = (values) => values.reduce((best, v, i) => (v > values[best] ? i : best), 0);

/** Wall slice inputs and per-station profiles from the result. */
export function wallFromResult(data, channelCount) {
  const stations = data?.stations;
  if (!Array.isArray(stations) || stations.length < 3) throw new Error("The result has too few stations.");
  const xs = stations.map((s) => s.x_m);
  for (let i = 1; i < xs.length; i++) if (!(xs[i] > xs[i - 1])) throw new Error("Stations must increase in x.");
  const N = Math.round(Number(channelCount));
  if (!(N >= 1)) throw new Error("The channel count must be a positive integer.");
  const radii = stations.map((s) => s.radius_m);
  const throat = radii.indexOf(Math.min(...radii));
  const hot = stations.map((s) => s.hot_wall_temperature_k), flux = stations.map((s) => s.heat_flux_w_m2);
  const x0 = xs[0];
  return {
    x0, xs, radii, throat, N,
    // channel geometry at the throat (the API carries it per station; it is uniform in the workbench case)
    width: stations[throat].channel_width_m, height: stations[throat].channel_height_m, wall: stations[throat].hot_wall_thickness_m,
    uniformChannels: stations.every((s) => s.channel_width_m === stations[0].channel_width_m && s.channel_height_m === stations[0].channel_height_m),
    contour: stations.map((s) => [s.radius_m, -(s.x_m - x0)]),
    hot, flux, coolant: stations.map((s) => s.coolant_temperature_k),
    hottest: argmax(hot), peakFlux: argmax(flux),
    limit: data.wall_limit_temperature_k, maximum: data.maximum_hot_wall_temperature_k,
  };
}

/** Hot-wall temperature (K) at slice height y (y = −(x − x0)), linear between stations. */
export const hotWallAt = (wall, y) => interpolate(wall.xs, wall.hot, wall.x0 - y);

/** The slice sees at least `minimum` channel pitches: the vendored part draws floor(angle·N/2π) channels. */
export const sliceAngle = (N, minimum = 6) => Math.min(Math.PI / 2, Math.max(Math.PI / 3, (minimum * 2 * Math.PI) / N));
