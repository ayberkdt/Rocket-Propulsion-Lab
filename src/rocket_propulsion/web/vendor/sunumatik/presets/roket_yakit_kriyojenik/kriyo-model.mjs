/* kriyo-model.mjs — Kriyojenik itkilerin depolanması: doyma, ısı sızıntısı, kaynama kaybı, kendi kendine basınçlanma,
   sıfır kaynama ve ön soğutma. SAF modül (DOM yok): sayfa (kriyo-sahneler.mjs) ve denetim (denetim.mjs) AYNI
   işlevleri kullanır.

   Veri: veri/nist-doyma.json — NIST WebBook SRD 69 doyma satırları (Rocket Propulsion Lab başvuru dosyasından
   kopyalandı) + normal kaynama noktası, kritik nokta, üçlü nokta ve Antoine katsayıları (NIST, 2026-11-14'te okundu).
   Bu modül sayı UYDURMAZ: akışkan özelliği gereken her yerde tablo ara değeri kullanılır.

   Doyma eğrisi      ln p, 1/T'ye göre tekdüze kübik (PCHIP) ara değer; düğümler: tablo satırları + normal kaynama
                     noktası + kritik nokta. (İki düğüm arasında Clausius–Clapeyron'un ln p = a − b/T biçimine
                     indirgenir.) Antoine eğrisi ayrı, kaynaklı bir karşılaştırmadır.
   Clapeyron         dp/dT = h_fg / (T·(1/ρ_b − 1/ρ_s))                          (kesin; tutarlılık sınavı)
   Köpük             q = k·(T_s − T_c)/t                                          (tek boyutlu iletim, W/m²)
   MLI (ışınım)      q = σ(T_s⁴ − T_c⁴) / ((N + 1)(2/ε − 1))                      (N eş yayıcılıklı kalkan; N = 0 → iki plaka)
                     türetim: N + 1 aralığın her biri R = 2/ε − 1 direncinde, T⁴ aralıklarda doğrusal düşer.
   Kaynama           ṁ = Q̇/h_fg;  günlük kayıp = ṁ·86 400/(ρ_s·V)
   Kare–küp          küre: A/V = 3/R → sabit q'da günlük kayıp ∝ 1/R
   Kilitli tank      homojen (ısıl dengede, doymuş) model: m ve V sabit, dU/dt = Q̇,
                     U(T) = m[(1 − x)u_s + x·u_b],  V/m = (1 − x)/ρ_s + x/ρ_b  →  dT/dt = Q̇/(dU/dT),  p = p_doyma(T).
                     Doğrusal yaklaşıklık: dp/dt ≈ (dp/dT)·Q̇/(m_s·c_p,s). Gerçek tank tabakalaştığı için bu model
                     basınç artışını ALTTAN sınırlar (yüzey sıcaklığı yığın sıcaklığından yüksektir).
   Sıfır kaynama     Carnot: W/Q̇ = (T_s − T_c)/T_c;  gerçek soğutucu W = Q̇·(T_s − T_c)/T_c / η_C  (η_C: Carnot kesri)
   Ön soğutma        üst sınır (yalnız gizli ısı): m = m_d·c_d·(T_i − T_doyma)/h_fg */

export const SIGMA = 5.670374419e-8;      // W/m²K⁴ (CODATA 2018, kesin)
export const GUN = 86400;

/* ───────── tekdüze kübik ara değer (Fritsch–Carlson PCHIP) ───────── */
export function pchip(xs, ys) {
  const n = xs.length, h = [], d = [], m = new Array(n).fill(0);
  for (let i = 0; i < n - 1; i++) { h.push(xs[i + 1] - xs[i]); d.push((ys[i + 1] - ys[i]) / h[i]); }
  if (n === 2) { m[0] = m[1] = d[0]; } else {
    for (let i = 1; i < n - 1; i++) {
      if (d[i - 1] * d[i] <= 0) m[i] = 0;
      else { const w1 = 2 * h[i] + h[i - 1], w2 = h[i] + 2 * h[i - 1]; m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i]); }
    }
    const uc = (h0, h1, d0, d1) => { let v = ((2 * h0 + h1) * d0 - h0 * d1) / (h0 + h1); if (Math.sign(v) !== Math.sign(d0)) v = 0; else if (Math.sign(d0) !== Math.sign(d1) && Math.abs(v) > 3 * Math.abs(d0)) v = 3 * d0; return v; };
    m[0] = uc(h[0], h[1], d[0], d[1]); m[n - 1] = uc(h[n - 2], h[n - 3], d[n - 2], d[n - 3]);
  }
  const bul = (x) => { let i = 0; while (i < n - 2 && x > xs[i + 1]) i++; return i; };
  const f = (x) => { const X = Math.min(xs[n - 1], Math.max(xs[0], x)), i = bul(X), t = (X - xs[i]) / h[i], t2 = t * t, t3 = t2 * t;
    return (2 * t3 - 3 * t2 + 1) * ys[i] + (t3 - 2 * t2 + t) * h[i] * m[i] + (-2 * t3 + 3 * t2) * ys[i + 1] + (t3 - t2) * h[i] * m[i + 1]; };
  f.turev = (x) => { const X = Math.min(xs[n - 1], Math.max(xs[0], x)), i = bul(X), t = (X - xs[i]) / h[i], t2 = t * t;
    return ((6 * t2 - 6 * t) * ys[i] + (3 * t2 - 4 * t + 1) * h[i] * m[i] + (-6 * t2 + 6 * t) * ys[i + 1] + (3 * t2 - 2 * t) * h[i] * m[i + 1]) / h[i]; };
  return f;
}

/* ───────── akışkan modeli ───────── */
/** veri: nist-doyma.json. secenek.nbpsiz: normal kaynama noktası düğümünü ATLA (denetimde "birini dışarıda bırak" sınavı). */
export function modelKur(veri, { nbpsiz = false } = {}) {
  const out = {};
  for (const [id, a] of Object.entries(veri.akiskanlar)) {
    const sat = [...a.doyma].sort((p, q) => p.T_K - q.T_K);
    const dugum = sat.map((r) => ({ T: r.T_K, p: r.p_MPa * 1e6, rhoS: r.rho_s, rhoB: r.rho_b, hfg: (r.h_b - r.h_s) * 1e3, cpS: r.cp_s * 1e3 }));
    if (!nbpsiz) dugum.push({ T: a.nbp.T_K, p: a.nbp.p_MPa * 1e6, rhoS: a.nbp.rho_s, rhoB: a.nbp.rho_b, hfg: (a.nbp.h_b - a.nbp.h_s) * 1e3, cpS: a.nbp.cp_s * 1e3 });
    dugum.sort((p, q) => p.T - q.T);
    const Tk = a.kritik.T_K, pk = a.kritik.p_MPa * 1e6, Tmin = dugum[0].T;
    /* x = −1/T artan sırada */
    const X = [...dugum.map((r) => -1 / r.T), -1 / Tk];
    const lnp = pchip(X, [...dugum.map((r) => Math.log(r.p)), Math.log(pk)]);
    const Ts = [...dugum.map((r) => r.T), Tk];
    const rhoS = pchip(Ts, [...dugum.map((r) => r.rhoS), a.kritik.rho]);
    const lnRhoB = pchip(Ts, [...dugum.map((r) => Math.log(r.rhoB)), Math.log(a.kritik.rho)]);
    const hfg = pchip(Ts, [...dugum.map((r) => r.hfg), 0]);
    const cpS = pchip(dugum.map((r) => r.T), dugum.map((r) => r.cpS));
    const uS = pchip(sat.map((r) => r.T_K), sat.map((r) => r.u_s * 1e3)), uB = pchip(sat.map((r) => r.T_K), sat.map((r) => r.u_b * 1e3));
    const pDoyma = (T) => Math.exp(lnp(-1 / T));
    const dpdT = (T) => pDoyma(T) * lnp.turev(-1 / T) / (T * T);
    const TDoyma = (p) => { let lo = Tmin, hi = Tk; for (let i = 0; i < 80; i++) { const m = (lo + hi) / 2; if (pDoyma(m) < p) lo = m; else hi = m; } return (lo + hi) / 2; };
    const A = a.antoine;
    out[id] = {
      id, ad: a.ad, formul: a.formul, M: a.M_g_mol, Tmin, Tk, pk, nbp: a.nbp, kritik: a.kritik, uclu: a.uclu, antoineKatsayi: A, satirlar: sat,
      uTmin: sat[0].T_K, uTmax: sat[sat.length - 1].T_K,
      pDoyma, dpdT, TDoyma,
      rhoS, rhoB: (T) => Math.exp(lnRhoB(T)), hfg, cpS, uS, uB,
      /** Antoine (kaynaklı karşılaştırma eğrisi): log10(p/bar) = A − B/(T + C). */
      antoine: (T) => 1e5 * 10 ** (A.A - A.B / (T + A.C)),
      /** Clapeyron eğimi, tablo özelliklerinden (kesin bağıntı). */
      clapeyron: (T) => hfg(T) / (T * (1 / Math.exp(lnRhoB(T)) - 1 / rhoS(T))),
    };
  }
  return out;
}

/* ───────── ısı sızıntısı ───────── */
/** Köpük (tek boyutlu iletim) ısı akısı, W/m². k: W/m·K, t: m. */
export const kopukAkisi = (k, t, Ts, Tc) => k * (Ts - Tc) / t;
/** İki paralel gri plaka arası ışınım, W/m². */
export const ikiPlaka = (e1, e2, Ts, Tc) => SIGMA * (Ts ** 4 - Tc ** 4) / (1 / e1 + 1 / e2 - 1);
/** N eş yayıcılıklı (ε) kalkanlı ışınım yalıtımı, W/m² (kapalı biçim). */
export const mliAkisi = (N, eps, Ts, Tc) => SIGMA * (Ts ** 4 - Tc ** 4) / ((N + 1) * (2 / eps - 1));
/** Aynı problemin BAĞIMSIZ sayısal çözümü: kalkan sıcaklıkları bilinmeyen, her kalkanda net akı sıfır
    (Gauss–Seidel, T⁴ uzayında). Dönen { q, T: [kalkan sıcaklıkları] }. */
export function mliSayisal(N, eps, Ts, Tc, tur = 4000) {
  const E = new Array(N + 2).fill(0).map((_, i) => Tc ** 4 + (Ts ** 4 - Tc ** 4) * (i / (N + 1)) ** 2);   // kasten yanlış (karesel) ilk tahmin
  E[0] = Tc ** 4; E[N + 1] = Ts ** 4;
  for (let k = 0; k < tur; k++) for (let i = 1; i <= N; i++) E[i] = 0.5 * (E[i - 1] + E[i + 1]);
  const R = 2 / eps - 1;
  return { q: SIGMA * (E[1] - E[0]) / R, T: E.slice(1, N + 1).map((e) => e ** 0.25) };
}

/* ───────── geometri ───────── */
export const kure = (R) => ({ A: 4 * Math.PI * R * R, V: 4 / 3 * Math.PI * R ** 3 });
export const kureYaricapi = (V) => (3 * V / (4 * Math.PI)) ** (1 / 3);
/** Yarım küre başlıklı silindir (kapsül): hacim V, yarıçap R → gövde boyu ve yüzey alanı. V < küre hacmi ise küreye iner. */
export function kapsul(V, R) {
  const Vk = 4 / 3 * Math.PI * R ** 3;
  if (V <= Vk) { const r = kureYaricapi(V); return { R: r, L: 0, A: 4 * Math.PI * r * r, V }; }
  const L = (V - Vk) / (Math.PI * R * R);
  return { R, L, A: 2 * Math.PI * R * L + 4 * Math.PI * R * R, V };
}

/* ───────── kaynama kaybı ───────── */
/** Q (W), hfg (J/kg), rho (kg/m³), V (m³) → debi ve günlük kayıp. */
export function kaynama(Q, hfg, rho, V) {
  const mdot = Q / hfg;
  return { mdot, gunlukKg: mdot * GUN, gunlukYuzde: 100 * mdot * GUN / (rho * V) };
}
/** Küresel tankta günlük kayıp (%): q (W/m²) sabitken 3·q·86 400/(R·ρ·h_fg)·100. */
export const kureGunlukYuzde = (q, R, rho, hfg) => 100 * 3 * q * GUN / (R * rho * hfg);

/* ───────── kilitli tank: homojen kendi kendine basınçlanma ───────── */
/** Başlangıç durumu: hacim V, sıvı doluluk oranı (hacimce), basınç p0 (doymuş). */
export function kilitliTank(F, { V, doluluk, p0 }) {
  const T0 = F.TDoyma(p0), mS = F.rhoS(T0) * V * doluluk, mB = F.rhoB(T0) * V * (1 - doluluk), m = mS + mB;
  const x = (T) => { const vs = 1 / F.rhoS(T), vb = 1 / F.rhoB(T); return (V / m - vs) / (vb - vs); };
  const U = (T) => { const q = x(T); return m * ((1 - q) * F.uS(T) + q * F.uB(T)); };
  return { T0, mS, mB, m, V, x, U };
}
/** dU/dt = Q tümlevi (RK4, T'ye göre). Dönen { t, T, p, U0, Uson, tank }. T tablo aralığının dışına çıkarsa durur. */
export function basinclanma(F, { V, doluluk, p0, Q, tSon, adim = 400, pSon = Infinity }) {
  const tank = kilitliTank(F, { V, doluluk, p0 });
  const dUdT = (T) => (tank.U(T + 0.01) - tank.U(T - 0.01)) / 0.02;
  const f = (T) => Q / dUdT(T);
  const t = [0], Ts = [tank.T0], p = [F.pDoyma(tank.T0)];
  let T = tank.T0; const h = tSon / adim;
  for (let i = 0; i < adim; i++) {
    const k1 = f(T), k2 = f(T + h * k1 / 2), k3 = f(T + h * k2 / 2), k4 = f(T + h * k3);
    const Tn = T + h * (k1 + 2 * k2 + 2 * k3 + k4) / 6;
    if (!(Tn < F.uTmax - 0.05) || !(tank.x(Tn) >= 0)) break;
    T = Tn; t.push((i + 1) * h); Ts.push(T); p.push(F.pDoyma(T));
    if (p[p.length - 1] >= pSon) break;
  }
  return { t, T: Ts, p, U0: tank.U(tank.T0), Uson: tank.U(T), tank };
}
/** Doğrusal yaklaşıklık (enerji yalnız sıvının duyulur ısısına gider): dp/dt ≈ (dp/dT)·Q/(m_s·c_p,s), Pa/s. */
export const basincHiziYaklasik = (F, T, mS, Q) => F.dpdT(T) * Q / (mS * F.cpS(T));

/* ───────── sıfır kaynama (kriyosoğutucu) ───────── */
export const carnotBedeli = (Tc, Ts) => (Ts - Tc) / Tc;                       // W elektrik / W soğutma, ideal
export const sogutucuGucu = (Q, Tc, Ts, carnotKesri) => Q * carnotBedeli(Tc, Ts) / carnotKesri;

/* ───────── ön soğutma (chill-down) ve tamamlama ───────── */
/** Duvarı T_i'den T_doyma'ya indirmek için buharlaşan sıvı — ÜST sınır (soğuk buharın duyulur ısısı kullanılmaz). */
export const onSogutmaKutlesi = (mDuvar, cDuvar, Ti, Td, hfg) => mDuvar * cDuvar * (Ti - Td) / hfg;

/* ───────── tank hacimleri (aynı toplam yakıt kütlesi) ───────── */
export function tankHacimleri(mToplam, of, rhoO, rhoF) {
  const mO = mToplam * of / (1 + of), mF = mToplam / (1 + of);
  return { mO, mF, VO: mO / rhoO, VF: mF / rhoF };
}
