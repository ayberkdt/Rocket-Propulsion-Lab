/* plum-model.mjs — Egzoz plümü fiziği (SAF modül: DOM yok, THREE yok; scripts/validate-roket-yakit.mjs sınar).

   Lüle (donmuş, ideal gaz, Sutton & Biblarz 3. bölüm):
     A/A* = (1/M)·[(2/(γ+1))(1 + (γ−1)M²/2)]^((γ+1)/(2(γ−1)))      p/p₀ = (1 + (γ−1)M²/2)^(−γ/(γ−1))
   Ortam: core/astro-atmosphere.mjs (US76).
   Jet yapısı:
     tam genişlemiş Mach Mj: p₀/pa'dan izantropik; tam genişlemiş çap Dj = De·√(A(Mj)/A(Me))
     şok hücresi uzunluğu (Prandtl–Pack doğrusal girdap tabakası): Ls = (π/j₀₁)·Dj·√(Mj² − 1), j₀₁ = 2,404826 (J₀'ın ilk sıfırı)
       → π/j₀₁ = 1,3064
     Mach diski yeri (az genişlemiş, Crist, Sherman & Glass 1966): L_MD/D = √(η₀/2,4), η₀ = p₀/pa, D = sonik boğaz çapı
       (süpersonik lülede eşdeğer sonik jet varsayımıyla D = D*)
     parçacık yükü düzeltmesi (Lewis & Carlson 1964): L^p/L = (1 + 0,197·Me^1,45·Φm^0,65)^−1
       — bu iki bağıntı arXiv:2404.07329 (parçacıklı az genişlemiş jetler) denklem (5.2) ve girişinden okundu.
     aşırı genişlemiş: dudakta eğik şok pa/pe basınç oranını sağlar (normal bileşen Mn), düzenli yansıma
       mümkün değilse (θ > θ_max(M₂), ayrılma ölçütü) Mach yansıması = Mach diski; yeri geometrik x ≈ Re / tan(β − θ).
     az genişlemiş: dudakta Prandtl–Meyer genişlemesi δ₀ = ν(Mj) − ν(Me).
   Rejim eşikleri: |pe/pa − 1| < 0,1 → "ideale yakın" (sunum eşiği); pe/pa < 0,4 → Summerfield akış ayrılması riski
   (Sutton & Biblarz'daki yaklaşık ölçüt; bu çalışmada açılıp doğrulanmadı). */

import { atmosphere } from '../core/astro-atmosphere.mjs';

export const J01 = 2.404825557695773;
export const PACK = Math.PI / J01;          // 1,3064

export const alanOrani = (M, g) => (1 / M) * ((2 / (g + 1)) * (1 + 0.5 * (g - 1) * M * M)) ** ((g + 1) / (2 * (g - 1)));
export const pOran = (M, g) => (1 + 0.5 * (g - 1) * M * M) ** (-g / (g - 1));
export const tOran = (M, g) => 1 / (1 + 0.5 * (g - 1) * M * M);
/** p/p₀ → M (izantropik). */
export const machP = (pp0, g) => Math.sqrt(Math.max(0, 2 / (g - 1) * (pp0 ** (-(g - 1) / g) - 1)));
/** A/A* → süpersonik M (ikiye bölme). */
export function machAlan(eps, g) {
  let lo = 1 + 1e-9, hi = 60;
  for (let i = 0; i < 200; i++) { const m = 0.5 * (lo + hi); if (alanOrani(m, g) < eps) lo = m; else hi = m; }
  return 0.5 * (lo + hi);
}
/** Prandtl–Meyer açısı (rad). */
export const prandtlMeyer = (M, g) => { if (M <= 1) return 0; const k = Math.sqrt((g + 1) / (g - 1)); const b = Math.sqrt(M * M - 1); return k * Math.atan(b / k) - Math.atan(b); };
/** Normal şok: p₂/p₁, T₂/T₁, M₂. */
export function normalSok(M, g) {
  const M2s = M * M;
  const p = 1 + 2 * g / (g + 1) * (M2s - 1);
  const r = (g + 1) * M2s / ((g - 1) * M2s + 2);
  const M2 = Math.sqrt((1 + 0.5 * (g - 1) * M2s) / (g * M2s - 0.5 * (g - 1)));
  return { p, T: p / r, rho: r, M2 };
}
/** θ–β–M bağıntısı: tan θ = 2 cot β (M² sin²β − 1)/(M²(γ + cos 2β) + 2). */
export const tetaBeta = (M, b, g) => Math.atan(2 / Math.tan(b) * (M * M * Math.sin(b) ** 2 - 1) / (M * M * (g + Math.cos(2 * b)) + 2));
/** Bir M için en büyük sapma açısı θ_max (ayrılma sınırı) ve onu veren β. */
export function tetaMax(M, g) {
  const mu = Math.asin(1 / M); let eb = mu, et = 0;
  for (let i = 0; i <= 2000; i++) { const b = mu + (Math.PI / 2 - mu) * i / 2000; const t = tetaBeta(M, b, g); if (t > et) { et = t; eb = b; } }
  return { teta: et, beta: eb };
}
/** Eğik şok: istenen basınç oranı p₂/p₁ için β, θ, M₂ (zayıf dal). null → bu M'de imkânsız (normal şoktan güçlü). */
export function egikSok(M, pOranHedef, g) {
  const Mn2 = 1 + (pOranHedef - 1) * (g + 1) / (2 * g);
  const Mn = Math.sqrt(Mn2);
  if (Mn > M) return null;
  const b = Math.asin(Mn / M), t = tetaBeta(M, b, g);
  const ns = normalSok(Mn, g);
  return { beta: b, teta: t, M2: ns.M2 / Math.sin(b - t), T: ns.T };
}
/** Crist, Sherman & Glass (1966): Mach diski uzaklığı / sonik çap. */
export const crist = (eta0) => Math.sqrt(eta0 / 2.4);
/** Lewis & Carlson (1964): parçacıklı jette Mach diskinin göreli yeri. */
export const lewisCarlson = (Me, phi) => 1 / (1 + 0.197 * Me ** 1.45 * phi ** 0.65);
/** Prandtl–Pack şok hücresi uzunluğu. */
export const hucreUzunlugu = (Dj, Mj) => PACK * Dj * Math.sqrt(Math.max(0, Mj * Mj - 1));

/**
 * Plüm durumu. m: { pc (Pa), eps, g (γ), Tc (K), M (g/mol), phi (parçacık kütle kesri, 0 = gaz) }, h (m), Re (birim çizim yarıçapı).
 * Uzunluklar çıkış yarıçapı Re birimindedir.
 */
export function plumDurumu(m, h, { pa: paZorla = null } = {}) {
  const g = m.g, Re = 1;
  const atm = atmosphere(h), pa = paZorla ?? atm.p;
  const Me = machAlan(m.eps, g), pe = m.pc * pOran(Me, g), Te = m.Tc * tOran(Me, g);
  const oran = pe / Math.max(pa, 1e-9);
  const Rt = Re / Math.sqrt(m.eps);                     // boğaz yarıçapı
  const eta0 = m.pc / Math.max(pa, 1e-9);
  const Mj = pa > 0 ? machP(Math.min(1, pa / m.pc), g) : Infinity;
  const Rj = Number.isFinite(Mj) ? Rt * Math.sqrt(alanOrani(Mj, g)) : Infinity;
  const Ls = Number.isFinite(Mj) ? hucreUzunlugu(2 * Rj, Mj) : Infinity;
  const rejim = oran < 0.4 ? 'ayrilma' : oran < 0.9 ? 'asiri' : oran <= 1.1 ? 'ideal' : 'az';
  const d = { h, pa, pe, oran, Me, Te, Mj, Rj, Rt, Ls, eta0, rejim, rho: atm.rho, Tamb: atm.T };
  /* dudak dalgası */
  if (oran < 1) {
    const s = egikSok(Me, 1 / oran, g);
    d.sok = s;
    if (!s) { d.macDisk = { var: true, x: 0, neden: 'şok lüle içinde (ayrılma)' }; }
    else {
      const tm = tetaMax(s.M2, g);
      const mach = s.teta > tm.teta;
      const x = Re / Math.tan(Math.max(0.05, s.beta - s.teta));
      d.macDisk = { var: mach, x, r: mach ? Re * 0.45 * Math.min(1, (s.teta - tm.teta) / s.teta + 0.4) : 0, neden: mach ? 'düzenli yansıma imkânsız (θ > θmax)' : 'düzenli yansıma (elmas)' };
      d.delta0 = -s.teta;
    }
  } else {
    d.delta0 = Number.isFinite(Mj) ? prandtlMeyer(Mj, g) - prandtlMeyer(Me, g) : prandtlMeyer(60, g) - prandtlMeyer(Me, g);
    const L = crist(eta0) * 2 * Rt * lewisCarlson(Me, m.phi ?? 0);
    const varMi = oran >= 2;                             // sunum eşiği: belirgin az genişleme
    d.macDisk = { var: varMi, x: L, r: varMi ? Math.min(0.9 * Rj, 0.25 * Re * Math.sqrt(oran)) : 0, neden: varMi ? 'Crist bağıntısı' : 'zayıf: elmas dizisi' };
  }
  /* Mach diski arkası sıcaklık: normal şok, yaklaşan Mach ≈ max(Me, Mj) (genişleme sonrası) */
  const Mon = Math.min(Number.isFinite(Mj) ? Math.max(Me, Mj) : Me * 1.6, 12);
  d.Tdisk = Te * (tOran(Mon, g) / tOran(Me, g)) * normalSok(Mon, g).T;
  return d;
}

/** Ekrana çizim için güvenli sayılar (sonsuz/çok büyük jetleri sınırlar). */
export function cizimParam(d, { Lmax = 60 } = {}) {
  const Rj = Math.min(d.Rj, 9);
  const Ls = Math.min(Math.max(d.Ls, 0.8), 16);
  return { Rj, Ls, Lmax, xmd: d.macDisk?.var ? Math.min(d.macDisk.x, Lmax * 0.6) : -1, rmd: d.macDisk?.var ? Math.min(d.macDisk.r, Rj * 0.9) : 0, delta0: d.delta0 ?? 0 };
}

/** Sınır yarıçapının JS ikizi (plum-gl.mjs sinir() ile aynı biçim): 2B kesit çizimi ve doğrulama için. */
export function sinirYaricap(x, cp) {
  const k = 2 * Math.PI / cp.Ls, Ld = cp.Ld ?? 3.2 * cp.Ls;
  let r = cp.Rj + (1 - cp.Rj) * Math.cos(k * x) * Math.exp(-x / Ld);
  const ilk = 1 + Math.tan(cp.delta0) * x, w = Math.exp(-x / (0.3 * cp.Ls));
  r = r + (ilk - r) * w * 0.6;
  return Math.max(0.22, r + 0.05 * x);
}

/** Eksen profili (GPU dokusu): her x için [R(x), elmas parlaklığı, Mach diski, disk arkası]. Gölgelendiricide iç döngü
    olmasın diye CPU'da kurulur (D3D derleyicisi iç içe döngüleri açınca ilk kare onlarca saniye sürüyordu). */
export function profilKur(cp, uLen = 46, nX = 1024) {
  const out = new Float32Array(nX * 4);
  const x0 = cp.xmd > 0 ? cp.xmd : 0.5 * cp.Ls, wn = 0.06 * cp.Ls + 0.12;
  for (let i = 0; i < nX; i++) {
    const x = uLen * i / (nX - 1);
    let el = 0;
    for (let n = 0; n < 7; n++) { const xn = x0 + n * cp.Ls; el += Math.exp(-(((x - xn) / wn) ** 2)) * Math.exp(-0.45 * n); }
    const disk = cp.xmd > 0 ? Math.exp(-(((x - cp.xmd) / 0.12) ** 2)) : 0;
    const arka = cp.xmd > 0 && x >= cp.xmd ? Math.exp(-(x - cp.xmd) / (1.5 + cp.rmd * 2)) : 0;
    out[i * 4] = sinirYaricap(x, cp); out[i * 4 + 1] = Math.min(1, el); out[i * 4 + 2] = disk; out[i * 4 + 3] = arka;
  }
  return out;
}
