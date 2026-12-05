/* low-thrust-model.mjs — Düşük itkili (elektrikli) transfer laboratuvarı, SAF model.

   SAYISAL: düzlemsel iki-cisim + sürekli teğetsel itki (RK4, ivme a_T = T/m(t), ṁ = −T/(g₀ Isp)),
   Dünya gölgesi opsiyonel (silindirik gölge: itki kesilir), hedef yarıçapa ulaşınca durur; ΔV = ∫ a_T dt.
   ANALİTİK: Edelbaum (1961) dairesel→dairesel eğiklik değişimli transfer ΔV = √(v₀² + v₁² − 2v₀v₁cos(πΔi/2));
   eş-düzlemde ΔV = |v₀ − v₁| (spiral limiti, T/m → 0). Karşılaştırma: Hohmann (impulsif) ΔV ve süre; Tsiolkovsky
   kütle oranı. Sayısal sonuç Edelbaum limitine T/m küçüldükçe yaklaşır; denetim scripts/validate-astro.mjs.
   İtki düşük olduğu sürece a(t) ≈ dairesel; eksantriklik küçük kalır (HUD'da raporlanır). */

import { MU, R_E, OMEGA_E } from '../core/astro-orbit.mjs';
export { MU, R_E };
export const G0 = 9.80665e-3;   // km/s²

export const VEHICLES = Object.freeze({
  hallGeo: { label: 'GEO haberleşme uydusu · Hall itici', m0: 5000, thrust: .6, isp: 1800 },          // N, s
  ionSmall: { label: 'Küçük uydu · iyon itici', m0: 500, thrust: .05, isp: 3000 },
  cubesat: { label: 'CubeSat · elektrosprey', m0: 12, thrust: .001, isp: 1200 },
  cargo: { label: 'Kargo çekici · yüksek güç Hall', m0: 20000, thrust: 5, isp: 2500 },
});
export const SCENARIOS = Object.freeze({
  gtoLikeLeoGeo: { label: 'LEO → GEO (eş-düzlem)', r0: 6678.137, r1: 42164.17, di: 0, vehicle: 'hallGeo', shadow: false },
  leoGeoIncl: { label: 'LEO → GEO, Δi = 28,5° (Edelbaum)', r0: 6678.137, r1: 42164.17, di: 28.5, vehicle: 'hallGeo', shadow: false },
  leoGeoShadow: { label: 'LEO → GEO, gölgede itki yok', r0: 6678.137, r1: 42164.17, di: 0, vehicle: 'hallGeo', shadow: true },
  leoRaise: { label: 'LEO 400 → 800 km (CubeSat)', r0: 6778.137, r1: 7178.137, di: 0, vehicle: 'cubesat', shadow: false },
  meoIon: { label: 'LEO → MEO 20 200 km (iyon)', r0: 6878.137, r1: 26578.137, di: 0, vehicle: 'ionSmall', shadow: false },
  cargoGeo: { label: 'LEO → GEO kargo (5 N)', r0: 6678.137, r1: 42164.17, di: 0, vehicle: 'cargo', shadow: false },
});

export const vCirc = r => Math.sqrt(MU / r);
/** Edelbaum ΔV (km/s): v₀, v₁ dairesel hızlar, Δi derece. */
export function edelbaumDv(r0, r1, diDeg) { const v0 = vCirc(r0), v1 = vCirc(r1), a = diDeg * Math.PI / 180; return Math.sqrt(v0 * v0 + v1 * v1 - 2 * v0 * v1 * Math.cos(Math.PI / 2 * a)); }
/** Hohmann ΔV (eş-düzlem) ve süre. */
export function hohmann(r0, r1) { const at = (r0 + r1) / 2, v0 = vCirc(r0), v1 = vCirc(r1), vp = Math.sqrt(MU * (2 / r0 - 1 / at)), va = Math.sqrt(MU * (2 / r1 - 1 / at)); return { dv: Math.abs(vp - v0) + Math.abs(v1 - va), tof: Math.PI * Math.sqrt(at ** 3 / MU) }; }
/** Tsiolkovsky: kütle oranı ve yakıt. */
export function propellant(m0, dv, isp) { const mf = m0 * Math.exp(-dv / (G0 * isp)); return { mf, mp: m0 - mf, ratio: mf / m0 }; }

/**
 * simulateSpiral({ r0, r1, di, vehicle, shadow, dt, maxDays, sunDir }) → { samples:[{t, r, v, a, e, m, dv, thrustOn, inc}], dvTotal, tof, mf, mp, edelbaum, hohmann, revs, eMax, aT0, aT1, dutyCycle, reached }
 * Eğiklik değişimi Edelbaum yaw kanunuyla (β sabit ~ optimal: tan β₀ = sin(πΔi/2)/(v₀/v₁ − cos(πΔi/2))) — düzlem-dışı
 * bileşen ortalama eğiklik değişimi olarak analitik entegre edilir (düzlemsel simülasyon + Edelbaum eğiklik yasası).
 */
export function simulateSpiral({ r0, r1, di = 0, vehicle = 'hallGeo', shadow = false, dt = null, maxDays = 900, sunDir = [1, 0], sunRate = SUN_RATE, stepsPerRev = 200 } = {}) {
  const V = typeof vehicle === 'object' && vehicle ? vehicle : (VEHICLES[vehicle] ?? VEHICLES.hallGeo); const T = V.thrust / 1000;   // kN → km·kg/s² ; a = T/m km/s²
  const mdot = V.thrust / (G0 * 1000 * V.isp);                                    // kg/s  (T[N] / (g0[m/s²]·Isp))
  const outward = r1 > r0, v0c = vCirc(r0), v1c = vCirc(r1), sgn = outward ? 1 : -1;
  const a0 = T / V.m0; const stepFor = a => dt ?? Math.max(5, Math.min(600, 2 * Math.PI * Math.sqrt(Math.abs(a) ** 3 / MU) / stepsPerRev));   // adım: yörünge büyüdükçe büyür
  /* Edelbaum yaw: β₀ (radyan); eğiklik ΔV ile DOĞRUSAL artmaz — kapalı biçim edelbaumInc (düzlem değişiminin çoğu yüksek irtifada) */
  const dvEd = edelbaumDv(r0, r1, di), diRad = di * Math.PI / 180;
  const beta0 = di > 0 ? Math.atan2(Math.sin(Math.PI / 2 * diRad), v0c / v1c - Math.cos(Math.PI / 2 * diRad)) : 0;
  const incAt = dv => di > 0 ? Math.min(di, edelbaumInc(v0c, beta0, dv)) : 0;
  /* Güneş yönü (gölge): yerberi-merkezli eylemsiz çerçevede yılda bir tur döner (n☉ = 2π / 365,256 gün; ekliptik eğikliği yok
     sayılır, Güneş yörünge düzleminde = en kötü tutulma). Sabit Güneş yönü yüzlerce günlük spiralde itkiyi hep aynı yayda keser
     ve yapay bir eksantriklik (e ≈ 0,2) biriktirir. */
  const sun0 = Math.atan2(sunDir[1], sunDir[0]);
  /* RK4, skaler (dizi ayırmasız): ivme = merkezî çekim + teğetsel itki (on ise) */
  let x = r0, y = 0, vx = 0, vy = v0c, m = V.m0, t = 0, dv = 0, onTime = 0; const samples = [], path = []; /* path: [t, x, y, on] her 2 adımda (çizim için yoğun iz) */ let eMax = 0, revs = 0, reached = false;
  let r = 0, v = 0, a = 0, e = 0;
  const state = () => { r = Math.hypot(x, y); v = Math.hypot(vx, vy); const eps = v * v / 2 - MU / r; a = -MU / (2 * eps); const hz = x * vy - y * vx; e = Math.sqrt(Math.max(0, 1 - hz * hz / (MU * a))); };
  const inShadow = (px, py, tt) => { if (!shadow) return false; const th = sun0 + sunRate * tt, sx = Math.cos(th), sy = Math.sin(th); return (px * sx + py * sy) < 0 && Math.abs(px * sy - py * sx) < R_E; };
  let ax = 0, ay = 0;   // f çıktısı (hız bileşenleri girdi olarak döner)
  const f = (px, py, pvx, pvy, aT, on) => { const rr = Math.hypot(px, py), vv = Math.hypot(pvx, pvy); const g = -MU / (rr * rr * rr); const tx = on ? aT * sgn * pvx / vv : 0, ty = on ? aT * sgn * pvy / vv : 0; ax = g * px + tx; ay = g * py + ty; };
  const maxT = maxDays * 86400; let k = 0, h = stepFor(r0);
  while (t < maxT) {
    state(); h = stepFor(a);
    const on = !inShadow(x, y, t);
    /* Edelbaum: düzlem-içi bileşen cos β, düzlem-dışı sin β; β(t): tan β = sin β₀ v₀ / (v₀ cos β₀ − ΔV) */
    const vEff = v0c; const beta = di > 0 ? Math.atan2(vEff * Math.sin(beta0), vEff * Math.cos(beta0) - dv) : 0;
    const aT = T / m, aIn = aT * Math.cos(beta);
    if (k % 2 === 0) path.push(t, x, y, on ? 1 : 0);
    if (k % 25 === 0) samples.push({ t, x, y, r, v, a, e, m, dv, thrustOn: on, inc: incAt(dv), beta: beta * 180 / Math.PI });
    if (outward ? a >= r1 : a <= r1) { reached = true; break; }
    f(x, y, vx, vy, aIn, on); const k1x = vx, k1y = vy, k1vx = ax, k1vy = ay;
    const x2 = x + .5 * h * k1x, y2 = y + .5 * h * k1y, vx2 = vx + .5 * h * k1vx, vy2 = vy + .5 * h * k1vy; f(x2, y2, vx2, vy2, aIn, on); const k2x = vx2, k2y = vy2, k2vx = ax, k2vy = ay;
    const x3 = x + .5 * h * k2x, y3 = y + .5 * h * k2y, vx3 = vx + .5 * h * k2vx, vy3 = vy + .5 * h * k2vy; f(x3, y3, vx3, vy3, aIn, on); const k3x = vx3, k3y = vy3, k3vx = ax, k3vy = ay;
    const x4 = x + h * k3x, y4 = y + h * k3y, vx4 = vx + h * k3vx, vy4 = vy + h * k3vy; f(x4, y4, vx4, vy4, aIn, on); const k4x = vx4, k4y = vy4, k4vx = ax, k4vy = ay;
    const ang0 = Math.atan2(y, x);
    x = x + h / 6 * (k1x + 2 * k2x + 2 * k3x + k4x); y = y + h / 6 * (k1y + 2 * k2y + 2 * k3y + k4y); vx = vx + h / 6 * (k1vx + 2 * k2vx + 2 * k3vx + k4vx); vy = vy + h / 6 * (k1vy + 2 * k2vy + 2 * k3vy + k4vy); t += h; k++;
    if (on) { dv += aT * h; m -= mdot * h; onTime += h; }
    const ang1 = Math.atan2(y, x); if (ang0 > 0 && ang1 < 0 && Math.abs(ang0 - ang1) > Math.PI) revs++;
    eMax = Math.max(eMax, e);
  }
  state(); samples.push({ t, x, y, r, v, a, e, m, dv, thrustOn: false, inc: incAt(dv), beta: 0 });
  const hoh = hohmann(r0, r1);
  path.push(t, x, y, 0);
  return { samples, path: Float64Array.from(path), dvTotal: dv, tof: t, mf: m, mp: V.m0 - m, edelbaum: dvEd, edelbaumCoplanar: Math.abs(v0c - v1c), hohmann: hoh, hohmannProp: propellant(V.m0, hoh.dv, 320), revs, eMax, eEnd: e, aT0: a0, aT1: T / m, dutyCycle: t ? onTime / t : 1, reached, vehicle: V, r0, r1, di, steps: k, thrustToWeight: a0 / (MU / (r0 * r0)), shadow: !!shadow, sun0, sunRate };
}
/** Güneş'in yerberi-merkezli eylemsiz çerçevedeki açısal hızı (rad/s): bir yıldızıl yılda bir tur. */
export const SUN_RATE = 2 * Math.PI / (365.25636 * 86400);
/** Edelbaum eğiklik birikimi (derece): di/dΔV = (2/π) sin β / v, v sin β = v₀ sin β₀ sabit ⇒
    Δi(ΔV) = (2/π)·[atan2(ΔV − v₀ cos β₀, v₀ sin β₀) + π/2 − β₀]. ΔV toplamında hedef Δi'ye eşit; ΔV ile doğrusal DEĞİL. */
export function edelbaumInc(v0, beta0, dv) { return 2 / Math.PI * (Math.atan2(dv - v0 * Math.cos(beta0), v0 * Math.sin(beta0)) + Math.PI / 2 - beta0) * 180 / Math.PI; }

/* ───────────── sayfa sahneleri için kapalı biçimler (saf; lt-sahneler.mjs ve validate-low-thrust.mjs kullanır) ───────────── */
/** Dairesel yörünge periyodu (s). */
export const orbitPeriod = r => 2 * Math.PI * Math.sqrt(r ** 3 / MU);
/** Edelbaum başlangıç sapma açısı β₀ (radyan): tan β₀ = sin(πΔi/2) / (v₀/v₁ − cos(πΔi/2)). */
export function edelbaumBeta0(v0, v1, diDeg) { const a = Math.PI / 2 * diDeg * Math.PI / 180; return diDeg > 0 ? Math.atan2(Math.sin(a), v0 / v1 - Math.cos(a)) : 0; }
/** Edelbaum sapma açısı β(ΔV) (radyan): tan β = v₀ sin β₀ / (v₀ cos β₀ − ΔV). */
export function edelbaumBeta(v0, beta0, dv) { return beta0 > 0 ? Math.atan2(v0 * Math.sin(beta0), v0 * Math.cos(beta0) - dv) : 0; }
/** Edelbaum anlık dairesel hız v(ΔV) = √(v₀² − 2v₀ΔV cos β₀ + ΔV²) (km/s). */
export function edelbaumSpeed(v0, beta0, dv) { return Math.sqrt(Math.max(0, v0 * v0 - 2 * v0 * dv * Math.cos(beta0) + dv * dv)); }
/** Sabit itkide birikimli ΔV(t) = −g₀ Isp ln(1 − ṁ t / m₀) (km/s); t saniye, thrust N, m0 kg. ṁ = T/(g₀ Isp). */
export function dvOfTime(t, { m0, thrust, isp }) { const mdot = thrust / (G0 * 1000 * isp); return -G0 * isp * Math.log(Math.max(1e-12, 1 - mdot * t / m0)); }
/** Sabit itkide ΔV için gereken süre (s): t = m₀(1 − e^{−ΔV/(g₀ Isp)}) / ṁ. */
export function timeForDv(dv, { m0, thrust, isp }) { const mdot = thrust / (G0 * 1000 * isp); return m0 * (1 - Math.exp(-dv / (G0 * isp))) / mdot; }
/** Jet gücü P = T g₀ Isp / (2η) (W); T N, η itici verimi. */
export function jetPower(thrust, isp, eta = .5) { return thrust * G0 * 1000 * isp / (2 * eta); }
/** Sabit güçte itki T = 2ηP / (g₀ Isp) (N). */
export function thrustFromPower(P, isp, eta = .5) { return 2 * eta * P / (G0 * 1000 * isp); }
/** Dairesel yörüngede silindirik gölge payı (Güneş yörünge düzleminde = en kötü durum): asin(R_E / r) / π. */
export function shadowFraction(r) { return Math.asin(Math.min(1, R_E / r)) / Math.PI; }

/* Gerçek görevler ve iticiler — her sayı bu oturumda okunan kaynaktan (URL); okunamayan alan null = "doğrulanmadı".
   kaynak: sayfadaki "Ayrıntı ve kaynak" katında ve README'de aynen listelenir. */
export const THRUSTERS = Object.freeze([
  { id: 'pps1350', ad: 'PPS-1350 (SMART-1)', thrust: .068, isp: 1640, power: 1200, kaynak: 'https://en.wikipedia.org/wiki/SMART-1' },
  { id: 'spt100', ad: 'SPT-100', thrust: .083, isp: null, power: null, kaynak: 'https://en.wikipedia.org/wiki/Hall-effect_thruster' },
  { id: 'spt140', ad: 'SPT-140 (Psyche)', thrust: .280, isp: 1800, power: 4500, kaynak: 'https://en.wikipedia.org/wiki/Psyche_(spacecraft)' },
  { id: 'nstar', ad: 'NSTAR (Dawn)', thrust: .090, isp: 3100, power: null, kaynak: 'https://en.wikipedia.org/wiki/Dawn_(spacecraft)' },
  { id: 'xips25', ad: 'XIPS-25 (Boeing 702)', thrust: .165, isp: 3500, power: 4500, kaynak: 'https://en.wikipedia.org/wiki/XIPS-25' },
]);
export const MISSIONS = Object.freeze([
  { id: 'smart1', ad: 'SMART-1', hedef: 'Ay yörüngesi', m0: 367, xe: 82, dv: 3.9, sureAy: 13.6, itici: 'PPS-1350 · 68 mN · 1 640 s', baslangic: '27 Eyl 2003', varis: '15 Kas 2004',
    not: 'Ay yakalanması 15 Kas 2004; 3,9 km/s görev sonu toplamı (yakalanmaya kadar 2,74 km/s, 26 Eki 2004).', kaynak: ['https://www.esa.int/Science_Exploration/Space_Science/SMART-1_overview', 'https://en.wikipedia.org/wiki/SMART-1'] },
  { id: 'dawn', ad: 'Dawn', hedef: 'Vesta → Ceres', m0: 1217.7, xe: 425, dv: 11, sureAy: 46, itici: 'NSTAR · 90 mN · 3 100 s', baslangic: '27 Eyl 2007', varis: '16 Tem 2011 · 6 Mar 2015',
    not: 'Süre: fırlatmadan Vesta yörüngesine 46 ay; Ceres\'e 90 ay. 5,9 yıl itici çalışma süresi (Eyl 2018).', kaynak: ['https://science.nasa.gov/mission/dawn/technology/ion-propulsion/', 'https://en.wikipedia.org/wiki/Dawn_(spacecraft)'] },
  { id: 'abs3a', ad: 'ABS-3A (Boeing 702SP)', hedef: 'GTO → GEO', m0: 1954, xe: null, dv: null, sureAy: 6, itici: 'XIPS-25 · 165 mN · 3 500 s', baslangic: '2 Mar 2015', varis: 'Ağu/Eyl 2015',
    not: 'İlk tam elektrikli ticari GEO uydusu; yörünge yükseltme ≈ 6 ay (kimyasalla birkaç hafta). Ksenon kütlesi ve ΔV: doğrulanmadı.', kaynak: ['https://spaceflightnow.com/2015/03/17/innovative-satellites-begin-maneuvers-with-all-electric-thrusters/', 'https://en.wikipedia.org/wiki/Boeing_702', 'https://en.wikipedia.org/wiki/XIPS-25'] },
  { id: 'psyche', ad: 'Psyche', hedef: '(16) Psyche asteroidi', m0: 2608, xe: 922, dv: null, sureAy: 70, itici: '4 × SPT-140 · 280 mN · 1 800 s · 4,5 kW', baslangic: '13 Eki 2023', varis: 'Ağu 2029',
    not: 'Toplam ΔV: doğrulanmadı. Yolculuk ≈ 5,8 yıl, 3,6 milyar km.', kaynak: ['https://science.nasa.gov/mission/psyche/', 'https://en.wikipedia.org/wiki/Psyche_(spacecraft)'] },
]);
