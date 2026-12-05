/* blowdown-adapter.mjs — /api/v1/transient/blowdown result → the state of the vendored blowdown tank
   (roket_3b_ortak/parca/tank.mjs kurBlowdownTanki: ayarla({f, B}) with f the drained share of the
   liquid and B = tank volume / initial gas volume).

   Nothing here re-integrates the burn: time, ullage volume, remaining propellant, tank pressure and
   thrust come from the API history; this module only reads them at a point of the burn. The tank
   volume is the computed initial gas plus liquid volume, V = V_u0 + m0/ρ; the sphere of that volume is
   the modelled shape (the calculator has no tank geometry). Pure functions (no THREE, no DOM). */

const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

/** Linear interpolation on ascending xs; clamps outside the range. */
export function interpolate(xs, ys, x) {
  if (x <= xs[0]) return ys[0];
  const last = xs.length - 1;
  if (x >= xs[last]) return ys[last];
  let lo = 0, hi = last;
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (xs[mid] <= x) lo = mid; else hi = mid; }
  return ys[lo] + (ys[hi] - ys[lo]) * (x - xs[lo]) / (xs[hi] - xs[lo]);
}

/** Tank and history from the result: volumes (m³), the sphere's inner radius (m), blowdown ratio B. */
export function tankFromResult(data) {
  const inputs = data?.inputs, history = data?.series?.history;
  if (!inputs || !history?.columns) throw new Error("The result has no blowdown history.");
  const columns = history.columns;
  for (const name of ["time_s", "ullage_volume_m3", "remaining_propellant_mass_kg", "supply_pressure_pa", "delivered_thrust_n"]) {
    if (!Array.isArray(columns[name]) || columns[name].length < 2) throw new Error(`The history lacks ${name}.`);
  }
  const time = columns.time_s;
  for (let i = 1; i < time.length; i++) if (!(time[i] > time[i - 1])) throw new Error("History times must increase.");
  const gas0 = inputs.initial_ullage_volume_m3, liquid0 = inputs.initial_propellant_mass_kg / inputs.propellant_density_kg_m3;
  const volume = gas0 + liquid0;
  return {
    volume, gas0, liquid0, density: inputs.propellant_density_kg_m3, exponent: inputs.polytropic_exponent,
    radius: Math.cbrt((3 * volume) / (4 * Math.PI)), ratio: volume / gas0,
    duration: time[time.length - 1], columns, cutoff: data.summary?.cutoff_reason ?? null,
  };
}

/** State at burn time t (s): API values interpolated, plus f for the vendored tank. */
export function stateAt(tank, t) {
  const c = tank.columns, time = clamp(t, 0, tank.duration);
  const at = (name) => interpolate(c.time_s, c[name], time);
  const gas = at("ullage_volume_m3");
  return {
    time, gas, liquid: tank.volume - gas,
    mass: at("remaining_propellant_mass_kg"), pressure: at("supply_pressure_pa"), thrust: at("delivered_thrust_n"),
    drained: clamp((gas - tank.gas0) / tank.liquid0, 0, 1),
  };
}

/** Display clock → burn time: the burn plays in `play` s, holds `hold` s at cutoff, then repeats. */
export function burnTime(tank, displayTime, { play = 12, hold = 2 } = {}) {
  const cycle = ((displayTime % (play + hold)) + play + hold) % (play + hold);
  return Math.min(1, cycle / play) * tank.duration;
}
