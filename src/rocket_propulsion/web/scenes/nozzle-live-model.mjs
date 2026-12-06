/* nozzle-live-model.mjs — the state the live 3D nozzle view draws, computed in the browser from the
   calculator's own inputs so the view follows every keystroke (no API round trip).

   No new physics: every relation comes from the vendored Sunumatik modules (PROVENANCE.json), the
   same quasi-one-dimensional isentropic model as /api/v1/nozzle (tests/test_web_scenes.py checks Mₑ,
   pₑ, ṁ, uₑ and the throat state against that route):
     · contour      lule-model geometri(): chamber, 30° cone, 1.5 rt arc, 80 % Rao bell     [fizik.mjs]
     · Mₑ, pₑ, C_F  itkiKatsayisi (attached flow), ayrilmaliCF (Summerfield pw ≤ 0.4 pa)   [fizik.mjs]
     · regime, plume plumDurumu: Mj, jet boundary angle, shock-cell length (Pack), Mach disk
                    (Ashkenas–Sherman, Addy)                                                 [plum.mjs]
   Pure functions: no THREE, no DOM. */
import { machAlandan, basincOrani, sicaklikOrani, alanOrani, itkiKatsayisi, ayrilmaliCF, schmuckerMach }
  from "../vendor/sunumatik/presets/roket_motor_ortak/fizik.mjs";
import { egikSokDonme } from "../vendor/sunumatik/presets/roket_motor_ortak/lule.mjs";
import { plumDurumu } from "../vendor/sunumatik/presets/roket_3b_ortak/plum.mjs";
import { ayrilmaBandi } from "../vendor/sunumatik/presets/roket_3b_ortak/plum-fizik.mjs";
import { geometri } from "../vendor/sunumatik/presets/roket_lule_akis_3b/lule-model.mjs";

export const SUMMERFIELD = 0.4;
export const DEFAULTS = Object.freeze({
  area_ratio: 20, gamma: 1.22, throat_area_m2: 0.01, chamber_pressure_pa: 7e6,
  chamber_temperature_k: 3500, gas_constant_j_kg_k: 355, ambient_pressure_pa: 101325,
});
/** Area ratios the Rao angle table covers; outside it the bell angles are extrapolated. */
export const RAO_RANGE = Object.freeze([8, 50]);

/** Inputs from a form, URL or message; missing or non-positive values fall back to DEFAULTS. */
export function readCase(source) {
  const get = (key) => (source?.get ? source.get(key) : source?.[key]);
  const out = {};
  for (const [key, fallback] of Object.entries(DEFAULTS)) {
    const raw = get(key);
    const value = raw === null || raw === undefined || raw === "" ? NaN : Number(raw);
    const valid = key === "ambient_pressure_pa" ? value >= 0 : key === "area_ratio" || key === "gamma" ? value > 1 : value > 0;
    out[key] = valid && Number.isFinite(value) ? value : fallback;
  }
  return out;
}

/** Geometry in metres (throat radius from A*). Rebuilt only when ε or A* change. */
export function caseGeometry(c) {
  const rt = Math.sqrt(c.throat_area_m2 / Math.PI);
  return geometri(c.area_ratio, { rt });
}

/** Everything the scene shows for one case: numbers for the labels and the state the flow and
    plume layers take (the field names of lule-model durum(): Me, Mj, sinirAci, ayrilma, schmucker, plum). */
export function caseState(geo, c) {
  const g = c.gamma, pc = c.chamber_pressure_pa, pa = c.ambient_pressure_pa, T0 = c.chamber_temperature_k, R = c.gas_constant_j_kg_k;
  const attached = itkiKatsayisi(g, geo.eps, pc, pa);
  const withSeparation = ayrilmaliCF(g, geo.eps, pc, pa);
  const plum = plumDurumu({ g, eps: geo.eps, pc, pa, re: geo.re });
  const Me = attached.Me, pe = attached.pe;
  const throat = { M: 1, p: pc * basincOrani(1, g), T: T0 * sicaklikOrani(1, g) };
  const cStar = Math.sqrt(g * R * T0) / g / Math.sqrt((2 / (g + 1)) ** ((g + 1) / (g - 1)));
  const mdot = pc * geo.At / cStar;
  const Te = T0 * sicaklikOrani(Me, g);
  const ue = Me * Math.sqrt(g * R * Te);
  const schM = schmuckerMach(g, pc, pa, Me);
  const schmucker = schM ? { M: schM, eps: alanOrani(schM, g), x: geo.xAlan(alanOrani(schM, g)) } : null;
  let ayrilma = null;
  if (withSeparation.ayrik) {
    const x = geo.xAlan(withSeparation.epsAyrilma), Ms = machAlandan(withSeparation.epsAyrilma, g, "ust");
    const turn = egikSokDonme(Ms, g, 1 / SUMMERFIELD);   // separation shock: p2/p1 = pa / (0.4 pa)
    const wall = geo.egim(x);
    ayrilma = { eps: withSeparation.epsAyrilma, x, r: geo.R(x), M: Ms, duvarAci: wall, sokDonme: turn,
      jetAci: wall - (turn ?? wall), bant: ayrilmaBandi({ g, eps: geo.eps, pc, pa }).bant };
  }
  const regime = plum.tur;   // vakum | az | uyumlu | asiri | ayrik
  return {
    case: c, g, pa, pe, peOverPa: pa > 0 ? pe / pa : Infinity, Me, regime,
    throat, chamber: { p: pc, T: T0 }, exit: { M: Me, p: pe, T: Te, u: ue, r: geo.re },
    mdot, cStar, thrust: withSeparation.CF * pc * geo.At, CF: withSeparation.CF,
    Mj: plum.Mj, sinirAci: plum.sinirAci, machDiski: plum.machDiski, Ls: regime === "vakum" ? null : plum.Ls,
    ayrilma, schmucker, plum, extrapolatedBell: geo.eps < RAO_RANGE[0] || geo.eps > RAO_RANGE[1],
  };
}

/** One-line regime headline and the plume features worth naming for this regime. */
export function regimeSummary(s) {
  const ratio = Number.isFinite(s.peOverPa) ? s.peOverPa : null;
  switch (s.regime) {
    case "vakum": return { title: "Vacuum", detail: "no ambient pressure: the plume fans out with no shock cells", tone: "neutral" };
    case "az": return { title: "Underexpanded", detail: `pₑ/pₐ ${fixed(ratio, 2)}: expansion fans and shock diamonds${s.machDiski ? ", Mach disk" : ""}`, tone: "neutral" };
    case "uyumlu": return { title: "Ideally expanded", detail: "pₑ ≈ pₐ: straight jet edge, weak cells from the bell's exit angle", tone: "good" };
    case "asiri": return { title: "Overexpanded", detail: `pₑ/pₐ ${fixed(ratio, 2)}: lip shocks turn the jet inward, shock diamonds downstream`, tone: "warn" };
    case "ayrik": return { title: "Flow separates", detail: `pₑ/pₐ ${fixed(ratio, 2)} < 0.4: the jet leaves the wall at ε ${fixed(s.ayrilma?.eps, 1)} (Summerfield)`, tone: "bad" };
    default: return { title: s.regime, detail: "", tone: "neutral" };
  }
}

/** Short number for labels: significant digits, en-US grouping, SI prefix for pressure. */
export function fixed(value, digits) {
  return Number.isFinite(value) ? value.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits }) : "—";
}
export function pressure(pa) {
  if (!Number.isFinite(pa)) return "—";
  if (pa >= 1e6) return `${fixed(pa / 1e6, 2)} MPa`;
  if (pa >= 1e3) return `${fixed(pa / 1e3, pa >= 1e5 ? 0 : 1)} kPa`;
  return `${fixed(pa, 0)} Pa`;
}
