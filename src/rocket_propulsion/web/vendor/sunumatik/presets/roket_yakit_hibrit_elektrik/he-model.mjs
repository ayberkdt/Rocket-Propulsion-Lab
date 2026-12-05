/* he-model.mjs — Hibrit motor gerilemesi ve elektrikli itki bağıntıları. SAF modül (scripts/validate-roket-yakit.mjs sınar).

   Hibrit (Sutton & Biblarz, hibrit roket bölümü; Humble ve ark., Space Propulsion Analysis and Design):
     yakıt yüzeyi gerilemesi  ṙ = a·G_ox^n,  G_ox = ṁ_ox / (π r²)   (oksitleyici kütle akı yoğunluğu)
     sabit ṁ_ox'ta kapalı biçim: r(t) = [r₀^(2n+1) + (2n+1)·a·(ṁ_ox/π)^n·t]^(1/(2n+1))
     yakıt debisi ṁ_f = ρ_f·2πrL·ṙ ∝ r^(1−2n)  → n < ½: O/F zamanla düşer, n > ½: artar, n = ½: sabit.
   Izgaralı iyon itici (Goebel & Katz, Fundamentals of Electric Propulsion, 2008, 5. bölüm — bu çalışmada açılmadı):
     Child–Langmuir uzay yükü sınırı  J = (4ε₀/9)·√(2q/M)·V^(3/2)/d²
     iyon hızı v = √(2qV/M),  itki yoğunluğu T/A = J·(M/q)·v = (8/9)·ε₀·(V/d)²  — iyon kütlesinden bağımsız
   Hall itici: elektronlar E × B ile açısal yönde sürüklenir, v_d = E/B; Larmor yarıçapı r_L = m·v⊥/(q·B).
     Elektron mıknatıslı (r_Le ≪ kanal), iyon değil (r_Li ≫ kanal) → iyon eksenel elektrik alanla hızlanır.
   Güç dengesi: jet gücü ½ṁv² = η·P  →  P = T·g₀·Isp/(2η)  (low_thrust_transfer ile aynı bağıntı). */

export const G0 = 9.80665;
export const E0 = 8.8541878128e-12;          // F/m
export const QE = 1.602176634e-19;           // C
export const ME = 9.1093837015e-31;          // kg
export const AMU = 1.66053906660e-27;        // kg
export const M_XE = 131.293 * AMU;           // ksenon atom kütlesi

/* ───────── hibrit ───────── */
export const HIBRIT = Object.freeze({
  a: 4.0e-5,      // m/s · (kg/m²s)^−n — örnek (HTPB için tipik büyüklük; doğrulanmadı)
  n: 0.62,        // örnek
  rho: 930,       // kg/m³ HTPB (el kitabı değeri; doğrulanmadı)
  L: 0.8,         // m, kanal boyu
  r0: 0.025,      // m, ilk kanal yarıçapı
  R: 0.075,       // m, yakıt dış yarıçapı
  mox: 1.2,       // kg/s, sabit N₂O debisi
});
export const hibritR = (t, p = HIBRIT) => (p.r0 ** (2 * p.n + 1) + (2 * p.n + 1) * p.a * (p.mox / Math.PI) ** p.n * t) ** (1 / (2 * p.n + 1));
export const hibritRdot = (r, p = HIBRIT) => p.a * (p.mox / (Math.PI * r * r)) ** p.n;
export const hibritMf = (r, p = HIBRIT) => p.rho * 2 * Math.PI * r * p.L * hibritRdot(r, p);
export const hibritOF = (r, p = HIBRIT) => p.mox / hibritMf(r, p);
/** Yanma süresi: r = R olana dek. */
export const hibritSure = (p = HIBRIT) => (p.R ** (2 * p.n + 1) - p.r0 ** (2 * p.n + 1)) / ((2 * p.n + 1) * p.a * (p.mox / Math.PI) ** p.n);
/** Sayısal tümlev (RK4) — kapalı biçimin bağımsız denetimi. */
export function hibritRK4(tSon, adim = 2000, p = HIBRIT) {
  let r = p.r0; const h = tSon / adim;
  for (let i = 0; i < adim; i++) { const k1 = hibritRdot(r, p), k2 = hibritRdot(r + h * k1 / 2, p), k3 = hibritRdot(r + h * k2 / 2, p), k4 = hibritRdot(r + h * k3, p); r += h * (k1 + 2 * k2 + 2 * k3 + k4) / 6; }
  return r;
}

/* ───────── ızgaralı iyon ───────── */
export const childLangmuir = (V, d, M = M_XE, q = QE) => (4 * E0 / 9) * Math.sqrt(2 * q / M) * V ** 1.5 / (d * d);
export const iyonHiz = (V, M = M_XE, q = QE) => Math.sqrt(2 * q * V / M);
export const itkiYogunlugu = (V, d) => (8 / 9) * E0 * (V / d) ** 2;
/** Doğrudan çarpımla (J·M/q·v) — itkiYogunlugu ile aynı olmalı (kütleden bağımsızlık sınavı). */
export const itkiYogunluguCarpim = (V, d, M = M_XE, q = QE) => childLangmuir(V, d, M, q) * (M / q) * iyonHiz(V, M, q);

/* ───────── Hall ───────── */
export const exbHiz = (E, B) => E / B;
export const larmor = (m, v, B, q = QE) => m * v / (q * B);
export const HALL = Object.freeze({ V: 300, L: 0.01, B: 0.02, kanal: 0.015 });   // örnek: 300 V, 1 cm hızlandırma, 200 G, 15 mm kanal

/* ───────── güç ───────── */
export const guc = (T, isp, eta) => T * G0 * isp / (2 * eta);
export const verim = (T, isp, P) => T * G0 * isp / (2 * P);
export const itkiGucten = (P, isp, eta) => 2 * eta * P / (G0 * isp);
