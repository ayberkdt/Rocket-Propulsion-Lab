/* tek-model.mjs — Tek yakıtlı itici: ayrışma termokimyası, ideal lüle, blowdown, darbe biti, yatak yüklemesi.
   SAF modül (DOM yok): sayfa (tek-sahneler.mjs) ve denetim.mjs aynı fonksiyonları kullanır.

   Termokimya roket_yakit_atlas/veri/uret_yakit_verisi.py ile AYNI varsayım ve sayılarla kurulur (o betik atlasın
   yakit-verisi.json'unu üretir; denetim.mjs buradaki sonucu o tabloyla karşılaştırır):
     hidrazin   3 N₂H₄(s) → 4(1−x) NH₃ + (1+2x) N₂ + 6x H₂      (Sutton & Biblarz amonyak ayrışma bağıntısı)
                ΔHf N₂H₄(s) = +50,63 kJ/mol (NIST-JANAF; atlas README'sine göre o çalışmada okundu)
     peroksit   w H₂O₂(s) + (1−w) H₂O(s) → H₂O(g) + ½ O₂        ΔHf H₂O₂(s) −187,78, H₂O(s) −285,83 kJ/mol
     enerji dengesi  Σ nᵢ·hᵢ(Tc) = H_reaktan  (hᵢ: NASA Glenn polinomları, nasa9-veri.mjs), ikiye bölme
     genleşme   donmuş bileşim, ideal gaz, γ = cp/(cp − R) oda sıcaklığında; c* = √(γRT)/(γ·√((2/(γ+1))^((γ+1)/(γ−1))))
                vakum C_F = C_F,momentum + (pe/pc)·ε  →  Isp = C_F·c★/g₀
   Ayrışma dışındaki modeller:
     blowdown   basınçlandırıcı gaz politropik genleşir: p·Vⁿ = sabit (n = 1 izotermal … n = γ adyabatik)
                besleme: ṁ = K·√(ρ·(p_tank − pc)),  lüle: ṁ = pc·A_t/c*  →  pc için kapalı biçim (ikinci derece)
     darbe      oda dolumu birinci derece: τ = L★·c★/(R·Tc);  itki biti I = ∫F dt = F·t_açık (τ'dan bağımsız)
     yatak      yükleme G = ṁ/A_yatak;  kalış süresi t = φ·L·ρ_gaz/G,  ρ_gaz = pc·M/(R·Tc)  */

import { TUR, RU } from './nasa9-veri.mjs';

export const G0 = 9.80665;
export const DHF = Object.freeze({ N2H4_s: 50630, H2O2_s: -187780, H2O_s: -285830 });   // J/mol (uret_yakit_verisi.py ile aynı)
export const M_N2H4 = 32.04516, M_H2O2 = 34.0147, M_H2O_S = 18.0153;                       // g/mol

/* ───────── NASA9 ───────── */
const aralik = (k, T) => { const A = TUR[k].aralik; for (const a of A) if (T <= a[1]) return a[2]; return A[A.length - 1][2]; };
/** cp (J/mol·K) */
export function cp(k, T) { const a = aralik(k, T); return RU * (a[0] / (T * T) + a[1] / T + a[2] + a[3] * T + a[4] * T * T + a[5] * T ** 3 + a[6] * T ** 4); }
/** mutlak entalpi h (J/mol; 298,15 K'de oluşum entalpisi) */
export function h(k, T) { const a = aralik(k, T); return RU * T * (-a[0] / (T * T) + a[1] * Math.log(T) / T + a[2] + a[3] * T / 2 + a[4] * T * T / 3 + a[5] * T ** 3 / 4 + a[6] * T ** 4 / 5 + a[7] / T); }
export const Mmol = (k) => TUR[k].M;

/* ───────── stokiyometri ───────── */
/** 3 N₂H₄ başına ürün molleri. */
export const hidrazinUrun = (x) => ({ NH3: 4 * (1 - x), N2: 1 + 2 * x, H2: 6 * x });
/** 1 kg karışım (kütlece w H₂O₂) başına ürün molleri. */
export const peroksitUrun = (w) => { const n1 = w / (M_H2O2 / 1000), n2 = (1 - w) / (M_H2O_S / 1000); return { H2O: n1 + n2, O2: 0.5 * n1, _n1: n1, _n2: n2 }; };
export const atomlar = (mol) => ({ N: (mol.NH3 ?? 0) + 2 * (mol.N2 ?? 0), H: 3 * (mol.NH3 ?? 0) + 2 * (mol.H2 ?? 0) + 2 * (mol.H2O ?? 0), O: (mol.H2O ?? 0) + 2 * (mol.O2 ?? 0) });
const temiz = (mol) => Object.fromEntries(Object.entries(mol).filter(([k, v]) => !k.startsWith('_') && v > 0));
export function molKesri(mol) { const m = temiz(mol), n = Object.values(m).reduce((a, b) => a + b, 0); return Object.fromEntries(Object.entries(m).map(([k, v]) => [k, v / n])); }
export function ortMol(mol) { const m = temiz(mol), n = Object.values(m).reduce((a, b) => a + b, 0); return Object.entries(m).reduce((a, [k, v]) => a + v * Mmol(k), 0) / n; }
export const hKarisim = (mol, T) => Object.entries(temiz(mol)).reduce((a, [k, v]) => a + v * h(k, T), 0);
export function cpKarisim(mol, T) { const m = temiz(mol), n = Object.values(m).reduce((a, b) => a + b, 0); return Object.entries(m).reduce((a, [k, v]) => a + v * cp(k, T), 0) / n; }

/** Adyabatik sıcaklık: Σ n·h(T) = hReak (ikiye bölme, 300–3000 K; uret_yakit_verisi.py ile aynı aralık). */
export function adyabatik(mol, hReak) {
  let lo = 300, hi = 3000;
  for (let i = 0; i < 100; i++) { const T = 0.5 * (lo + hi); if (hKarisim(mol, T) > hReak) hi = T; else lo = T; }
  return 0.5 * (lo + hi);
}

/* ───────── ideal donmuş lüle ───────── */
export const gammaFn = (g) => Math.sqrt(g) * (2 / (g + 1)) ** ((g + 1) / (2 * (g - 1)));       // Γ(γ): c* = √(RT)/Γ
export function machAlan(eps, g) {
  const f = (Ma) => (1 / Ma) * ((2 / (g + 1)) * (1 + 0.5 * (g - 1) * Ma * Ma)) ** (0.5 * (g + 1) / (g - 1)) - eps;
  let lo = 1.0001, hi = 50;
  for (let i = 0; i < 200; i++) { const m = 0.5 * (lo + hi); if (f(m) < 0) lo = m; else hi = m; }
  return 0.5 * (lo + hi);
}
/** T (K), M (g/mol), γ, ε → { cstar, cf, isp, pePc, Me } (vakum). */
export function idealLule(T, M, g, eps) {
  const R = RU / (M / 1000), gp = (g + 1) / (g - 1);
  const cstar = Math.sqrt(g * R * T) / (g * Math.sqrt((2 / (g + 1)) ** gp));
  const Me = machAlan(eps, g), pePc = (1 + 0.5 * (g - 1) * Me * Me) ** (-g / (g - 1));
  const cf = Math.sqrt(2 * g * g / (g - 1) * (2 / (g + 1)) ** gp * (1 - pePc ** ((g - 1) / g))) + pePc * eps;
  return { cstar, cf, isp: cf * cstar / G0, pePc, Me };
}

/* ───────── tek yakıtlılar ───────── */
function sonuc(mol, hReak, eps, ek) {
  const Tc = adyabatik(mol, hReak), M = ortMol(mol), cpm = cpKarisim(mol, Tc), g = cpm / (cpm - RU);
  return { ...ek, mol: temiz(mol), kesir: molKesri(mol), Tc, M, cp: cpm, gamma: g, eps, ...idealLule(Tc, M, g, eps), artik: (hKarisim(mol, Tc) - hReak) / Math.abs(hReak) };
}
/** Hidrazin, amonyak ayrışma kesri x ∈ [0, 1]. */
export const hidrazin = (x, eps = 50) => sonuc(hidrazinUrun(x), 3 * DHF.N2H4_s, eps, { x });
/** Hidrojen peroksit, kütlece derişim w (0,85 … 0,98). */
export function peroksit(w, eps = 50) { const u = peroksitUrun(w); return sonuc(u, u._n1 * DHF.H2O2_s + u._n2 * DHF.H2O_s, eps, { w }); }
/** Isp(x) tepe yeri (altın oran araması) — c* ve Isp'nin x'e zayıf bağlılığı. */
export function tepeX(alan = 'isp', eps = 50) {
  const f = (x) => hidrazin(x, eps)[alan]; let a = 0, b = 1; const fi = (Math.sqrt(5) - 1) / 2;
  for (let i = 0; i < 60; i++) { const c = b - fi * (b - a), d = a + fi * (b - a); if (f(c) > f(d)) b = d; else a = c; }
  const x = 0.5 * (a + b); return { x, deger: f(x) };
}

/** Yatak boyunca profil (z ∈ [0, 1]): ilk bölüm (z < zb) sıvı ısınır, buharlaşır ve N₂H₄ ayrışır — sıcaklık yükselişinin
 *  BİÇİMİ temsilîdir (kinetik çözülmez); ikinci bölümde x(z) = xSon·(1 − e^(−k·s))/(1 − e^(−k)) (birinci derece, k temsilî)
 *  ve HER istasyonda T(z) = adyabatik(x(z)) enerji dengesinden gelir. */
export function yatakProfili(z, xSon, { zb = 0.22, k = 2.2, Tgiris = 298, on = 1 } = {}) {
  const T0 = hidrazin(0).Tc;
  if (z < zb) { const u = z / zb, s = u * u * (3 - 2 * u); return { x: 0, ilerleme: s, T: Tgiris + (T0 - Tgiris) * s ** (1 / on), bolge: 1 }; }
  const s = (z - zb) / (1 - zb), x = xSon * (1 - Math.exp(-k * s)) / (1 - Math.exp(-k));
  return { x, ilerleme: 1, T: hidrazin(x).Tc, bolge: 2 };
}

/* ───────── itici boyutlandırma ───────── */
/** F (N), pc (Pa) ve bir ayrışma sonucu r → boğaz alanı, debi, çaplar. */
export function boyut(F, pc, r) {
  const At = F / (r.cf * pc), mdot = pc * At / r.cstar;
  return { At, dt: 2 * Math.sqrt(At / Math.PI), de: 2 * Math.sqrt(At * r.eps / Math.PI), mdot, kontrol: F / (G0 * r.isp) };
}
/** Yatak yüklemesi G (kg/m²s) ve gaz kalış süresi (s). φ: boşluk oranı. */
export function yatak(mdot, D, L, pc, r, phi = 0.35) {
  const A = Math.PI * D * D / 4, G = mdot / A, rho = pc * (r.M / 1000) / (RU * r.Tc);
  return { A, G, rho, kalis: phi * L * rho / G, hiz: G / (rho * phi) };
}

/* ───────── blowdown ───────── */
/** Politropik tank basıncı: gaz hacmi Vg0'dan Vg'ye. */
export const politropik = (p0, Vg0, Vg, n) => p0 * (Vg0 / Vg) ** n;
/** dp/dV = −n·p/V sayısal (RK4) — kapalı biçimin bağımsız denetimi. */
export function politropikRK4(p0, Vg0, Vg, n, adim = 400) {
  let p = p0, V = Vg0; const dV = (Vg - Vg0) / adim, f = (V_, p_) => -n * p_ / V_;
  for (let i = 0; i < adim; i++) { const k1 = f(V, p), k2 = f(V + dV / 2, p + dV * k1 / 2), k3 = f(V + dV / 2, p + dV * k2 / 2), k4 = f(V + dV, p + dV * k3); p += dV * (k1 + 2 * k2 + 2 * k3 + k4) / 6; V += dV; }
  return p;
}
/** Besleme–lüle dengesi: ṁ = K√(ρ(pt − pc)) = pc·At/c*  →  pc = [−b + √(b² + 4a·b·pt)]/(2a), a = (At/c*)², b = K²ρ. */
export function odaBasinci(pt, K, rho, At, cstar) { const a = (At / cstar) ** 2, b = K * K * rho; return (-b + Math.sqrt(b * b + 4 * a * b * pt)) / (2 * a); }
/** Tasarım noktasında besleme katsayısı: pt0'da pc0 sağlansın. */
export const beslemeK = (pt0, pc0, rho, At, cstar) => (pc0 * At / cstar) / Math.sqrt(rho * (pt0 - pc0));
/** Blowdown zaman tümlevi (RK4, itici kütlesi durum değişkeni). Dönen: [{t, mp, pt, pc, F, mdot}] ve toplamlar. */
export function blowdown({ Vt, dolum, p0, n, rho, K, At, cstar, cf, adim = 240 }) {
  const Vg0 = Vt * (1 - dolum), mp0 = rho * Vt * dolum;
  const durum = (mp) => { const Vg = Vt - mp / rho, pt = politropik(p0, Vg0, Vg, n), pc = odaBasinci(pt, K, rho, At, cstar); return { pt, pc, mdot: pc * At / cstar, F: cf * pc * At }; };
  const tTah = mp0 / durum(mp0 * 0.02).mdot, dt = tTah / adim;
  const iz = []; let mp = mp0, t = 0, I = 0, harcanan = 0;
  for (let i = 0; i < adim * 3 && mp > mp0 * 1e-4; i++) {
    const d = durum(mp); iz.push({ t, mp, ...d });
    const f = (m) => -durum(Math.max(m, 1e-9)).mdot;
    const k1 = f(mp), k2 = f(mp + dt * k1 / 2), k3 = f(mp + dt * k2 / 2), k4 = f(mp + dt * k3);
    let dm = dt * (k1 + 2 * k2 + 2 * k3 + k4) / 6, h = dt;
    if (mp + dm < 0) { h = mp / d.mdot; dm = -mp; }
    I += 0.5 * (d.F + durum(Math.max(mp + dm, 1e-9)).F) * h; harcanan -= dm; mp += dm; t += h;
  }
  iz.push({ t, mp: Math.max(mp, 0), ...durum(Math.max(mp, 1e-9)) });
  return { iz, mp0, Vg0, I, harcanan, sure: t, pSon: politropik(p0, Vg0, Vt, n), oran: 1 / (1 - dolum) };
}

/* ───────── darbe modu ───────── */
/** Oda dolum zaman sabiti τ = L★·c★/(R·Tc) = L★/(Γ²·c★). */
export const odaTau = (Lstar, r) => Lstar * r.cstar / ((RU / (r.M / 1000)) * r.Tc);
/** Birinci derece itki izi: vana 0…tAcik arası açık. */
export function darbeItki(t, tAcik, tau, F) {
  if (t < 0) return 0;
  if (t <= tAcik) return F * (1 - Math.exp(-t / tau));
  return F * (1 - Math.exp(-tAcik / tau)) * Math.exp(-(t - tAcik) / tau);
}
/** Kapalı biçim itki biti: yükseliş açığı = kuyruk alanı → I = F·tAcik. */
export const darbeBiti = (tAcik, F) => F * tAcik;
/** Sayısal (yamuk) itki biti, kuyruk 40τ'ya kadar. */
export function darbeBitiSayisal(tAcik, tau, F, adim = 20000) {
  const T = tAcik + 40 * tau, dt = T / adim; let I = 0;
  for (let i = 0; i < adim; i++) I += 0.5 * (darbeItki(i * dt, tAcik, tau, F) + darbeItki((i + 1) * dt, tAcik, tau, F)) * dt;
  return I;
}
/** Darbenin ağırlık merkezi gecikmesi (s): ∫t·F dt / ∫F dt = tAcik/2 + τ. */
export const darbeMerkez = (tAcik, tau) => tAcik / 2 + tau;
