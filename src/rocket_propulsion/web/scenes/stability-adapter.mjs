/* stability-adapter.mjs — /api/v1/combustion-stability result → the acoustic mode shapes drawn by
   scenes/stability-modes.mjs (the field of the vendored roket_motor_kararsizlik scene, fed this case).

   Nothing here recomputes a frequency: mode names, frequencies, transverse eigenvalues s_mn and the
   chamber sound speed come from the API. The shape is the closed-end rigid-cylinder mode that the
   API's frequencies assume (NASA SP-194 Eq. 3.5.1-19):
       p'(r, θ, z) / p'max = J_m(s r/rc) / max|J_m| · cos(jπ z/L) · cos(mθ)
   with m tangential order, s the API eigenvalue (s = 0 for pure longitudinal modes) and j the
   longitudinal order. Pure functions (no THREE, no DOM), so Node can check them. */
import { besselJ } from "../vendor/sunumatik/presets/roket_motor_ortak/fizik.mjs";

/** "1T", "2L", "1R", "1T1R1L" → {m, radial, j}: tangential order, radial order, longitudinal order. */
export function parseModeName(name) {
  const order = (letter) => {
    const match = new RegExp(`(\\d+)${letter}`).exec(name);
    return match ? Number(match[1]) : 0;
  };
  if (!/^(\d+[TRL])+$/.test(name)) throw new Error(`Unknown mode name: ${name}`);
  return { m: order("T"), radial: order("R"), j: order("L") };
}

/** The modes to offer: the `count` lowest by frequency, each with its shape indices. */
export function modesFromResult(data, count = 4) {
  if (!Array.isArray(data?.modes) || !data.modes.length) throw new Error("The result has no chamber modes.");
  return [...data.modes]
    .sort((a, b) => a.frequency_hz - b.frequency_hz)
    .slice(0, count)
    .map((mode) => ({ ...parseModeName(mode.name), name: mode.name, frequency: mode.frequency_hz, s: mode.eigenvalue }));
}

/** Radial factor J_m(s r/rc) normalised to max |J_m| on 0 ≤ r ≤ rc (1 for s = 0). */
export function radialShape(m, s) {
  if (!(s > 0)) return () => 1;
  let peak = 0;
  for (let i = 0; i <= 400; i++) peak = Math.max(peak, Math.abs(besselJ(m, (s * i) / 400)));
  return (rOverRc) => besselJ(m, s * rOverRc) / peak;
}

/** p'/p'max at (r/rc, θ, z/L) for phase φ (standing wave: cos φ). */
export function pressureField(mode) {
  const radial = radialShape(mode.m, mode.s);
  return (rOverRc, theta, zOverL, phase = 0) =>
    radial(rOverRc) * Math.cos(mode.j * Math.PI * zOverL) * Math.cos(mode.m * theta) * Math.cos(phase);
}

/** Where p' = 0, from the shape: nodal planes z/L, nodal diameters θ (rad), nodal circles r/rc. */
export function nodes(mode) {
  const planes = Array.from({ length: mode.j }, (_, k) => (2 * k + 1) / (2 * mode.j));
  const diameters = Array.from({ length: mode.m }, (_, k) => ((2 * k + 1) * Math.PI) / (2 * mode.m));
  const circles = [];
  if (mode.s > 0) {   // zeros of J_m(x) for 0 < x < s → r/rc = x/s
    let x0 = 1e-6, f0 = besselJ(mode.m, x0);
    for (let x = 0.01; x < mode.s; x += 0.01) {
      const f = besselJ(mode.m, x);
      if (f0 * f < 0) {
        let a = x - 0.01, b = x;
        for (let i = 0; i < 60; i++) { const c = 0.5 * (a + b); if (besselJ(mode.m, a) * besselJ(mode.m, c) <= 0) b = c; else a = c; }
        circles.push(0.5 * (a + b) / mode.s);
      }
      x0 = x; f0 = f;
    }
  }
  return { planes, diameters, circles };
}

/** One readable line on where the nodes are (lengths in cm). */
export function describeNodes(mode, chamberLength) {
  const { planes, diameters, circles } = nodes(mode);
  const parts = [];
  if (planes.length) parts.push(`${planes.length === 1 ? "nodal plane" : `${planes.length} nodal planes`} at z = ${planes.map((z) => (z * chamberLength * 100).toFixed(1)).join(", ")} cm`);
  if (diameters.length) parts.push(`${diameters.length === 1 ? "1 nodal diameter" : `${diameters.length} nodal diameters`}`);
  if (circles.length) parts.push(`${circles.length === 1 ? "nodal circle" : `${circles.length} nodal circles`} at r/rc = ${circles.map((r) => r.toFixed(3)).join(", ")}`);
  return parts.length ? parts.join(" · ") : "no node";
}
