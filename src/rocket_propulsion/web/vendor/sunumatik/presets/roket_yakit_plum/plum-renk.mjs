/* plum-renk.mjs — Plüm renginin fiziği: kara cisim (is / Al₂O₃) + hat ışıması (CH*, C₂ Swan, …) → doğrusal sRGB.
   Kaynak: core/light-math.mjs (Planck, CIE 1931 renk eşleme fonksiyonları, PROPELLANTS: is oranı, görünürlük, hatlar).
   Buradaki tek ek: sıcaklığa bağlı emisyon tablosu (LUT) ve spektrum çizimi için S(λ).

   Model (sunum düzeyi, açık): j(λ, T) = görünürlük · [is · B(λ, T) / B̄(3000 K) + (1 − is) · Σ hat_i(λ) · g(T)]
     B: Planck; B̄(3000 K): 3000 K kara cismin görünür parlaklığı (Y) — normalleştirme
     g(T) = smoothstep(800, 3000, T): hat ışımasının sıcak bölgelerde artması (kimyasal ışıma kinetiği modellenmez)
   Yakıt eşlemesi: LOX/RP-1 → kerolox, LOX/LH₂ → hydrolox, LOX/CH₄ → methalox, NTO/MMH → hypergolic, APCP → solid. */

import { PROPELLANTS, planck, cieXYZ, xyzToLinearSRGB, blackbodyRGB } from '../core/light-math.mjs';

export const PLUM_YAKIT = Object.freeze([
  { id: 'LOX_RP1', lm: 'kerolox', satir: 0, kisa: 'LOX/RP-1', renk: '#fd9e6f' },
  { id: 'LOX_LH2', lm: 'hydrolox', satir: 1, kisa: 'LOX/LH₂', renk: '#48a7fe' },
  { id: 'LOX_CH4', lm: 'methalox', satir: 2, kisa: 'LOX/CH₄', renk: '#40dbaa' },
  { id: 'NTO_MMH', lm: 'hypergolic', satir: 3, kisa: 'NTO/MMH', renk: '#e371b5' },
  { id: 'APCP', lm: 'solid', satir: 4, kisa: 'APCP', renk: '#55dcfe' },
]);

const sm = (a, b, x) => { const t = Math.min(1, Math.max(0, (x - a) / (b - a))); return t * t * (3 - 2 * t); };
const Y3000 = cieXYZ((nm) => planck(nm * 1e-9, 3000))[1];

/** Spektral ışınım S(λ) (göreli) — spektrum şeridi için. */
export function spektrum(lm, T, nm) {
  const p = PROPELLANTS[lm];
  const bb = p.soot * planck(nm * 1e-9, T) / Y3000 * 1e-0;
  let hat = 0; for (const L of p.lines) { const d = (nm - L.nm) / 2.5; hat += (L.w ?? 1) * Math.exp(-0.5 * d * d); }
  return p.opacity * (bb * 120 + (1 - p.soot) * hat * sm(800, 3000, T));
}
/** j(T) doğrusal sRGB (görünürlük dahil). */
export function emisyonRGB(lm, T) {
  const xyz = cieXYZ((nm) => spektrum(lm, T, nm), { step: 5 });
  return xyzToLinearSRGB(xyz).map((v) => Math.max(0, v));
}
/** Görünen renk (parlaklık 1'e normalleştirilmiş) — örnek kare için. */
export function gorunenRenk(lm, T) {
  const c = emisyonRGB(lm, T); const m = Math.max(...c) || 1; return c.map((v) => v / m);
}
/** 6 × 256 RGBA Float32 tablo: T ∈ [300, 4000] K. Satır 5 = boş (yedek). */
export function lutKur() {
  const veri = new Float32Array(256 * 6 * 4);
  for (const y of PLUM_YAKIT) {
    for (let i = 0; i < 256; i++) {
      const T = 300 + 3700 * i / 255;
      const c = emisyonRGB(y.lm, T);
      const o = (y.satir * 256 + i) * 4;
      veri[o] = c[0]; veri[o + 1] = c[1]; veri[o + 2] = c[2]; veri[o + 3] = 1;
    }
  }
  return veri;
}
/** Soğurma katsayısı (görsel): isli plüm opak, hidrojen saydam. */
export const kappa = (lm) => 0.04 + 1.1 * PROPELLANTS[lm].soot;
export const parcacik = (lm) => (lm === 'solid' ? 1 : 0);
export { blackbodyRGB, PROPELLANTS };
