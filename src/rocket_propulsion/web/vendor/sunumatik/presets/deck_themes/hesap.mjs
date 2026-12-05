/* Sunum temaları — temaların grafiklerindeki sayıların hesabı (saf; scripts/validate-temalar.mjs sınar).
 *
 *   tsiolkovsky(Isp, R)     Δv = Isp g0 ln R  (R = m0 / mf)
 *   alanOrani(M, γ)         izantropik lüle A/A* = (1/M) [(2/(γ+1)) (1 + (γ−1)/2 M²)]^((γ+1)/(2(γ−1)))
 *   machAlan(ε, γ)          A/A* = ε → süpersonik M (ikiye bölme)
 *   lule(…)                 de Laval kesiti: yakınsak koni, boğaz yayı, ıraksak çan (parabolik yaklaşım); eksen boyunca M(x)
 *   kepler(M, e)            Kepler denklemi E − e sin E = M (Newton); gerçek anomali
 *   esitAlan(e, n)          eşit zaman aralıklarında yörünge konumları (Kepler 2. yasası: eşit alan)
 *   periyot(h)              dairesel yörünge periyodu T = 2π √(a³/μ)
 *   yerIzi(i, h, dakika)    dönen Dünya üstünde dairesel yörüngenin yer izi (enlem, boylam)
 *   haversine(a, b)         büyük çember uzaklığı (küresel Dünya, R = 6 371 km)
 */
export const G0 = 9.80665;
export const DUNYA = { mu: 398600.4418, R: 6378.137, Rort: 6371.0, omega: 7.2921159e-5 };   // km³/s², km, km, rad/s

export const tsiolkovsky = (Isp, R) => Isp * G0 * Math.log(R) / 1000;                   // km/s
export function alanOrani(M, g = 1.2) {
  return (1 / M) * ((2 / (g + 1)) * (1 + (g - 1) / 2 * M * M)) ** ((g + 1) / (2 * (g - 1)));
}
export function machAlan(eps, g = 1.2) {
  let a = 1, b = 20;
  for (let i = 0; i < 100; i++) { const c = (a + b) / 2; if (alanOrani(c, g) < eps) a = c; else b = c; }
  return (a + b) / 2;
}
/** lüle kesiti (boğaz yarıçapı 1 birim): yakınsak bölüm boğaza teğet girer (r' = 0), ıraksak çan parabol: boğazda
 *  30°, çıkışta 8° eğim; uzunluk çıkış alan oranını tam sağlayacak biçimde Ld = 2(Re − 1)/(tan 30° + tan 8°) */
export function lule({ eps = 16, g = 1.2, Rc = 2.4, n = 120 } = {}) {
  const Re = Math.sqrt(eps), t0 = Math.tan(30 * Math.PI / 180), te = Math.tan(8 * Math.PI / 180);
  const Lc = 1.6 * (Rc - 1) / t0, Ld = 2 * (Re - 1) / (t0 + te), x0 = -Lc - 0.8, pts = [];
  for (let i = 0; i <= n; i++) {
    const x = x0 + (Ld - x0) * i / n;
    const r = x <= -Lc ? Rc : x <= 0 ? 1 + (Rc - 1) * (-x / Lc) ** 1.6 : 1 + t0 * x + (te - t0) * x * x / (2 * Ld);
    pts.push({ x, r, M: x <= 0 ? machSesalti(r * r, g) : machAlan(Math.max(1 + 1e-9, r * r), g) });
  }
  return { pts, Re, Lc, Ld, Me: machAlan(eps, g), eps, g };
}
function machSesalti(A, g) { let a = 1e-4, b = 1; for (let i = 0; i < 80; i++) { const c = (a + b) / 2; if (alanOrani(c, g) > A) a = c; else b = c; } return (a + b) / 2; }

/* ── yörünge ── */
export function kepler(M, e) { let E = M + e * Math.sin(M); for (let i = 0; i < 30; i++) E -= (E - e * Math.sin(E) - M) / (1 - e * Math.cos(E)); return E; }
export const gercekAnomali = (E, e) => 2 * Math.atan2(Math.sqrt(1 + e) * Math.sin(E / 2), Math.sqrt(1 - e) * Math.cos(E / 2));
/** n eşit zaman aralığında konumlar (a = 1, odak orijinde); her dilimin alanı πab/n */
export function esitAlan(e, n = 12) {
  return Array.from({ length: n + 1 }, (_, k) => { const E = kepler(2 * Math.PI * k / n, e), nu = gercekAnomali(E, e), r = 1 - e * Math.cos(E); return { x: r * Math.cos(nu), y: r * Math.sin(nu), r, nu }; });
}
export const periyot = h => 2 * Math.PI * Math.sqrt((DUNYA.R + h) ** 3 / DUNYA.mu);          // s
export function yerIzi(iDer, h, dakika = 200, adim = 1, lon0 = 0) {
  const i = iDer * Math.PI / 180, n = 2 * Math.PI / periyot(h), pts = [];
  for (let t = 0; t <= dakika * 60; t += adim * 60) {
    const u = n * t, lat = Math.asin(Math.sin(i) * Math.sin(u)), lon = Math.atan2(Math.cos(i) * Math.sin(u), Math.cos(u)) - DUNYA.omega * t + lon0 * Math.PI / 180;
    pts.push([((lon * 180 / Math.PI + 540) % 360) - 180, lat * 180 / Math.PI]);
  }
  return pts;
}
export function haversine([la1, lo1], [la2, lo2], R = DUNYA.Rort) {
  const r = Math.PI / 180, dla = (la2 - la1) * r, dlo = (lo2 - lo1) * r;
  const a = Math.sin(dla / 2) ** 2 + Math.cos(la1 * r) * Math.cos(la2 * r) * Math.sin(dlo / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(a));
}
/* gezi rotası: şehir merkezlerinin yaklaşık koordinatları (derece) */
export const ROTA = [
  { ad: 'İstanbul', k: [41.01, 28.98] },
  { ad: 'Göreme', k: [38.64, 34.83] },
  { ad: 'Konya', k: [37.87, 32.48] },
  { ad: 'Antalya', k: [36.89, 30.71] },
];

/** ideal lüle özeti (izantropik, donmuş bileşim): çıkış Mach, p0/pe, T0/Te ve vakum itki katsayısı
 *  CF = √[ 2γ²/(γ−1) · (2/(γ+1))^((γ+1)/(γ−1)) · (1 − (pe/p0)^((γ−1)/γ)) ] + (pe/p0) ε */
export function luleOzet(eps = 16, g = 1.2) {
  const Me = machAlan(eps, g), k = 1 + (g - 1) / 2 * Me * Me, pOran = k ** (g / (g - 1)), tOran = k;
  const CF = Math.sqrt(2 * g * g / (g - 1) * (2 / (g + 1)) ** ((g + 1) / (g - 1)) * (1 - pOran ** (-(g - 1) / g))) + eps / pOran;
  return { eps, g, Me, pOran, tOran, CF };
}
