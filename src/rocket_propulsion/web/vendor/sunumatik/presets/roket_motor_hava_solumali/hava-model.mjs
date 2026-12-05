/* hava-model.mjs — HAVA SOLUMALI BİRLEŞİK ÇEVRİM, saf fizik (DOM yok, THREE yok; Node'da denetim.mjs sınar).
 *
 * Sayfa YALNIZ ŞEMATİKTİR: aşağıdaki her bağıntı ideal çevrim çözümlemesidir (kayıpsız, tek boyutlu). Gerçek bir
 * motorun başarım kestirimi DEĞİLDİR; her varsayım VARSAYIM nesnesinde adıyla durur ve sayfada etiketlenir.
 *
 * Model
 *   Atmosfer        ABD Standart Atmosferi 1976 (../core/astro-atmosphere.mjs).
 *   Durma durumu    ideal: T0 = T(1 + (γ−1)/2·M²), p0 = p(T0/T)^(γ/(γ−1)), γ = 1,4.
 *                   titreşim uyarımlı ("gerçek" cp): h(T) = R[7/2·T + Σ yᵢ θᵢ/(e^(θᵢ/T) − 1)] (harmonik osilatör;
 *                   N₂ ve O₂), h0 = h(T) + V²/2 → T0; p0/p = exp((s°(T0) − s°(T))/R),
 *                   s°/R = 7/2·ln T + Σ yᵢ[(θᵢ/T)/(e^(θᵢ/T) − 1) − ln(1 − e^(−θᵢ/T))]. Ayrışma yok (≲ 2000 K için iyi).
 *   Hava girişi     şoklar: Rankine–Hugoniot (normal), θ–β–M (eğik, zayıf çözüm); toplam basınç geri kazanımı
 *                   ya şok dizisinden hesaplanır ya da MIL-E-5008B ölçün eğrisinden alınır.
 *   Ön soğutucu     q = h(T0) − h(T2)  [J/kg hava]; kompresör işi w = cp·T2·(π^((γ−1)/γ) − 1)/ηk.
 *                   Ön soğutma ısısından alınabilecek EN ÇOK iş (tersinir, log-ortalama sıcaklıklarla):
 *                   w_ters = q·(1 − T_L/T_H), T_H = (T0 − T2)/ln(T0/T2), T_L = (T_H2ç − T_H2g)/ln(T_H2ç/T_H2g).
 *                   Soğutmanın istediği H₂: f_soğ = (q − min(w, w_ters))/(cp_H2·(T_H2ç − T_H2g))  (alt sınır).
 *   Çevrim Isp      ideal Brayton, enerji biçimi: V_ç² = V0² + 2·η_ıs·f·h_PR, η_ıs = 1 − 1/ψ, ψ = T3/T0 (yanma odası
 *                   girişi statik sıcaklık oranı): turbojet ψ = τr·τc, ramjet ψ = τr, scramjet ψ = min(T3max/T0, τr/1,2).
 *                   F/ṁ_hava = V_ç − V0 (yakıt kütlesi ihmal), Isp = (F/ṁ_hava)/(f·g0).
 *                   Ön soğutmalı çekirdek (roket odasına hava): enerji korunumu
 *                   (cp + f·cp_H2)·T_oda = cp·T0 + min(f, f_st)·h_PR, pc'den pa'ya izantropik genleşme,
 *                   F/ṁ_hava = (1 + f)·V_ç − V0.
 *   Roket           F = F_vak − pa·Ae ⇒ Isp(h) = Isp_vak − (Isp_vak − Isp_deniz)·pa/p_deniz (RS-25, kaynaklı uçlar).
 *
 * Kaynaklar: README.md. Sabitlerin hangisinin kaynaklı, hangisinin ders kitabı değeri olduğu SABIT/VARSAYIM/KAYNAK'ta. */
import { atmosphere, R_AIR, GAMMA_AIR, G0 } from '../core/astro-atmosphere.mjs';
import { MOTORLAR } from '../roket_motor_ortak/cevrim.mjs';

export { G0 };
const G = GAMMA_AIR, R = R_AIR, CP = G * R / (G - 1);

/* ── sabitler ── */
const M_H2 = 2.01588e-3, M_O2 = 31.9988e-3, M_HAVA = 28.9644e-3, X_O2 = 0.20946;   // kg/mol; kuru havada O₂ mol kesri
export const SABIT = Object.freeze({
  g: G, R, cp: CP,
  /* H₂ alt ısıl değeri: H₂O(g) oluşum entalpisi 241,826 kJ/mol ÷ H₂ mol kütlesi — ders kitabı sabitleri
     (bu oturumda kaynaktan okunmadı; türetme burada). */
  hPR: 241.826e3 / M_H2,
  /* stokiyometrik yakıt/hava: 2H₂ + O₂ → 2H₂O; havadaki O₂ kütle kesri X_O2·M_O2/M_hava */
  fSt: (X_O2 * M_O2 / M_HAVA) / (M_O2 / (2 * M_H2)),
  R_H2: 8.314462618 / M_H2,
  /* titreşim karakteristik sıcaklıkları (K) ve mol kesirleri — ders kitabı değerleri (Anderson; okunmadı) */
  titresim: Object.freeze([{ ad: 'N2', y: 0.79, teta: 3390 }, { ad: 'O2', y: 0.21, teta: 2270 }]),
});

/** Sayfada "varsayım" etiketiyle gösterilen model girdileri. */
export const VARSAYIM = Object.freeze({
  cpH2: 14300,          // J/kgK — H₂ gazı ortam sıcaklığı değeri, sabit alındı (para-H₂ gerçek cp'si sıcaklıkla çok değişir)
  TH2giris: 20,         // K — sıvı hidrojen
  TH2cikisMax: 700,     // K — ısı değiştirici çıkışında H₂ üst sıcaklığı
  etaK: 0.85,           // hava kompresörü izantropik verimi
  turbojetPi: 20, turbojetTt4: 1800,   // turbojet sıkıştırma oranı ve türbin giriş sıcaklığı (K)
  ramjetTt4: 2400,      // K — ramjet yanma odası çıkışı durma sıcaklığı sınırı
  scramT3max: 1560,     // K — scramjet yanma odası girişi statik sıcaklık sınırı
  scramM3min: 1.0,      // yanma odasında akış sesüstü kalmalı (τr/ψ ≥ (γ+1)/2 = 1,2)
  rampaAcilari: Object.freeze([10, 12]),   // derece — iki eğik şoklu dış sıkıştırma (düzlemsel kama yaklaşımı)
});

/** Bu oturumda (14.11.2026) okunan kaynak değerleri. Wikipedia "SABRE (rocket engine)" — özetleyici araçla okundu. */
export const KAYNAK = Object.freeze({
  sabre: Object.freeze({
    gecisMach: 5.14, gecisIrtifaKm: 28.5,       // "inlet cone shuts off at Mach 5.14, at 28.5 km"
    gecisMachMetin: 5.5,                        // aynı sayfada ayrı cümle: hava solumalı kip Mach 5,5'te bırakılır
    girisSicaklikC: 1000, girisMach: 5.5,       // "around 1,000 °C at Mach 5.5"
    onSogutucuCikisC: -150, onSogutucuSure: 0.01,   // "to −150 °C in 0.01 s"
    kompresorAtm: 140,                          // "compressed air at 140 atmospheres"
    IspVak: 460, IspHava: 3600, IspHavaMetin: 3500,   // bilgi kutusu 460 s (vakum) / 3600 s (deniz); metin "about 3500 seconds"
    Fvak: 2940e3, Fdeniz: 1960e3, itkiAgirlik: 14,
    durum: 'ArGe aşamasında iptal; Reaction Engines 2024\'te iflas etti',
  }),
  rs25: Object.freeze({ IspVak: MOTORLAR.rs25.IspVak, IspDeniz: MOTORLAR.rs25.IspDeniz, pc: MOTORLAR.rs25.pc, eps: MOTORLAR.rs25.eps }),
});
export const ATM = 101325;

/* ── hava: titreşim uyarımlı entalpi, cp, entropi fonksiyonu ── */
export function havaEntalpi(T) { let s = 3.5 * T; for (const t of SABIT.titresim) s += t.y * t.teta / Math.expm1(t.teta / T); return R * s; }
export function havaCp(T) { let s = 3.5; for (const t of SABIT.titresim) { const x = t.teta / T, e = Math.exp(x); s += t.y * x * x * e / ((e - 1) * (e - 1)); } return R * s; }
/** s°(T)/R (sabit basınçta ∫cp dT/T, toplama sabiti hariç). */
export function havaEntropiR(T) { let s = 3.5 * Math.log(T); for (const t of SABIT.titresim) { const x = t.teta / T; s += t.y * (x / Math.expm1(x) - Math.log(-Math.expm1(-x))); } return s; }
/** h → T (ikiye bölme; h T ile kesin artar). */
export function sicaklikEntalpiden(h) { let a = 10, b = 30000; for (let i = 0; i < 90; i++) { const m = 0.5 * (a + b); if (havaEntalpi(m) > h) b = m; else a = m; } return 0.5 * (a + b); }

/* ── uçuş koşulu ve durma durumu ── */
export function durma(M, hKm) {
  if (!(M >= 0) || !Number.isFinite(M)) throw new RangeError(`Mach ≥ 0 olmalı: ${M}`);
  const at = atmosphere(hKm * 1000), V = M * at.a, tau = 1 + 0.5 * (G - 1) * M * M;
  const T0g = sicaklikEntalpiden(havaEntalpi(at.T) + 0.5 * V * V);
  return {
    M, hKm, T: at.T, p: at.p, rho: at.rho, a: at.a, V, tau,
    T0: at.T * tau, p0: at.p * tau ** (G / (G - 1)),                       // ideal (γ = 1,4)
    T0g, p0g: at.p * Math.exp(havaEntropiR(T0g) - havaEntropiR(at.T)),      // titreşim uyarımlı
    q: 0.5 * G * at.p * M * M,                                             // dinamik basınç
  };
}

/* ── şoklar ── */
/** Normal şok: { M2, pOran (p2/p1), TOran, p0Oran (p02/p01) }. M1 ≤ 1 ise şok yok (hepsi 1). */
export function normalSok(M1, g = G) {
  if (!(M1 > 1)) return { M2: M1, pOran: 1, TOran: 1, rhoOran: 1, p0Oran: 1 };
  const m2 = M1 * M1, pOran = 1 + 2 * g / (g + 1) * (m2 - 1), rhoOran = (g + 1) * m2 / ((g - 1) * m2 + 2);
  const M2 = Math.sqrt((1 + 0.5 * (g - 1) * m2) / (g * m2 - 0.5 * (g - 1)));
  const p0Oran = rhoOran ** (g / (g - 1)) * (1 / pOran) ** (1 / (g - 1));
  return { M2, pOran, TOran: pOran / rhoOran, rhoOran, p0Oran };
}
const tetaBeta = (M, b, g) => Math.atan(2 / Math.tan(b) * (M * M * Math.sin(b) ** 2 - 1) / (M * M * (g + Math.cos(2 * b)) + 2));
/** Eğik şok (zayıf çözüm): dönme açısı θ (radyan) → { beta, M2, pOran, p0Oran }; ayrık şok (θ > θmax) ise null. */
export function egikSok(M1, teta, g = G) {
  if (!(M1 > 1)) return null;
  if (teta <= 0) return { beta: Math.asin(1 / M1), M2: M1, pOran: 1, TOran: 1, rhoOran: 1, p0Oran: 1 };
  /* θ(β) tek tepeli: önce tepeyi (θmax) altın oranla bul, sonra [μ, β_tepe] aralığında ikiye böl */
  let a = Math.asin(1 / M1), b = Math.PI / 2; const fi = (Math.sqrt(5) - 1) / 2;
  for (let i = 0; i < 80; i++) { const c = b - fi * (b - a), d = a + fi * (b - a); if (tetaBeta(M1, c, g) < tetaBeta(M1, d, g)) a = c; else b = d; }
  const bTepe = 0.5 * (a + b); if (teta > tetaBeta(M1, bTepe, g)) return null;
  let lo = Math.asin(1 / M1), hi = bTepe;
  for (let i = 0; i < 80; i++) { const m = 0.5 * (lo + hi); if (tetaBeta(M1, m, g) < teta) lo = m; else hi = m; }
  const beta = 0.5 * (lo + hi), n = normalSok(M1 * Math.sin(beta), g);
  return { beta, M2: n.M2 / Math.sin(beta - teta), pOran: n.pOran, TOran: n.TOran, rhoOran: n.rhoOran, p0Oran: n.p0Oran };
}
/** Dış sıkıştırmalı giriş: sırayla eğik şoklar (derece), sonunda normal şok. Ayrık şokta o rampadan itibaren normal şok.
 *  Dönüş: { adimlar: [{ tur, M1, M2, beta?, p0Oran }], geri (toplam p02/p01), Mcikis }. */
export function sokSistemi(M0, acilarDeg = VARSAYIM.rampaAcilari, g = G) {
  const adimlar = []; let M = M0, geri = 1;
  for (const aDeg of acilarDeg) {
    if (!(M > 1)) break;
    const s = egikSok(M, aDeg * Math.PI / 180, g); if (!s || s.M2 <= 1) break;
    adimlar.push({ tur: 'egik', aci: aDeg, M1: M, M2: s.M2, beta: s.beta, p0Oran: s.p0Oran }); geri *= s.p0Oran; M = s.M2;
  }
  if (M > 1) { const n = normalSok(M, g); adimlar.push({ tur: 'normal', M1: M, M2: n.M2, p0Oran: n.p0Oran }); geri *= n.p0Oran; M = n.M2; }
  return { adimlar, geri, Mcikis: M };
}
/** MIL-E-5008B ölçün giriş geri kazanımı (ders kitabı bağıntısı; bu oturumda kaynaktan okunmadı — M = 5'te iki dalın
 *  birleşmesi denetimde sınanır). */
export function milGeriKazanim(M) { return M <= 1 ? 1 : M < 5 ? 1 - 0.075 * (M - 1) ** 1.35 : 800 / (M ** 4 + 935); }

/* ── ön soğutucu ve helyum döngüsü enerji dengesi (1 kg hava başına) ── */
export function onSogutucu(M, hKm, { T2 = KAYNAK.sabre.onSogutucuCikisC + 273.15, pc = KAYNAK.sabre.kompresorAtm * ATM, etaK = VARSAYIM.etaK, geri = null, cpH2 = VARSAYIM.cpH2, TH2g = VARSAYIM.TH2giris, TH2cMax = VARSAYIM.TH2cikisMax } = {}) {
  const d = durma(M, hKm), T0 = d.T0g, soguk = T0 > T2 + 1e-9;
  const q = soguk ? havaEntalpi(T0) - havaEntalpi(T2) : 0;                 // J/kg hava
  const etaR = geri ?? milGeriKazanim(M), p02 = d.p0g * etaR, pi = Math.max(1, pc / p02);
  const Tk = soguk ? T2 : T0;                                               // kompresör girişi
  const w = CP * Tk * (pi ** ((G - 1) / G) - 1) / etaK, T3 = Tk + w / CP;
  const TH2c = Math.max(TH2g + 5, Math.min(TH2cMax, T0 - 20));
  const TH = soguk ? (T0 - T2) / Math.log(T0 / T2) : T0, TL = (TH2c - TH2g) / Math.log(TH2c / TH2g);
  const wTers = soguk ? q * Math.max(0, 1 - TL / TH) : 0;
  const dhH2 = cpH2 * (TH2c - TH2g);
  const fSog = Math.max(0, q - Math.min(w, wTers)) / dhH2;
  return { ...d, T2: Tk, q, etaR, p02, pi, w, T3, pc, TH2c, TH, TL, wTers, onYakiciGerekli: w > wTers + 1e-9, eksikIs: Math.max(0, w - wTers), dhH2, fSog, fiSog: fSog / SABIT.fSt };
}

/* ── ideal çevrimler: özgül itki ve Isp (1 kg hava başına) ── */
const braytonSon = (d, psi, f) => {
  const etaIs = 1 - 1 / psi, Vc = Math.sqrt(d.V * d.V + 2 * etaIs * f * SABIT.hPR), ozgul = Vc - d.V;
  return { psi, etaIs, f, fi: f / SABIT.fSt, Vc, ozgul, Isp: f > 0 ? ozgul / (f * G0) : 0 };
};
/** İdeal turbojet (Tt4 sınırlı). Sıkıştırma sonu Tt4'ü aşarsa çalışmaz (null). İstasyonlar: 0, 2, 3, 4, 5, 9. */
export function turbojet(M, hKm, { pik = VARSAYIM.turbojetPi, Tt4 = VARSAYIM.turbojetTt4 } = {}) {
  const d = durma(M, hKm), tr = d.tau, tc = pik ** ((G - 1) / G), tl = Tt4 / d.T;
  if (!(tl > tr * tc)) return null;
  let f = CP * d.T * (tl - tr * tc) / SABIT.hPR; if (f > SABIT.fSt) return null;
  const s = braytonSon(d, tr * tc, f), Tt2 = d.T0, Tt3 = Tt2 * tc, Tt5 = Tt4 - (Tt3 - Tt2);
  const pt2 = d.p0, pt3 = pt2 * pik, pt5 = pt3 * (Tt5 / Tt4) ** (G / (G - 1));
  return { ...s, d, tr, tc, tl, ist: { T0: d.T, p0: d.p, Tt2, pt2, Tt3, pt3, Tt4, pt4: pt3, Tt5, pt5, T9: Tt5 * (d.p / pt5) ** ((G - 1) / G) } };
}
/** İdeal ramjet (Tt4 sınırlı, f ≤ f_st). τλ ≤ τr ise ısı eklenemez (null). */
export function ramjet(M, hKm, { Tt4 = VARSAYIM.ramjetTt4 } = {}) {
  const d = durma(M, hKm), tr = d.tau; let tl = Tt4 / d.T;
  if (!(tl > tr) || !(M > 0)) return null;
  let f = CP * d.T * (tl - tr) / SABIT.hPR; if (f > SABIT.fSt) { f = SABIT.fSt; tl = tr + f * SABIT.hPR / (CP * d.T); }
  const s = braytonSon(d, tr, f);
  return { ...s, d, tr, tl, ist: { T0: d.T, p0: d.p, Tt2: d.T0, pt2: d.p0, Tt4: d.T * tl, pt4: d.p0, T9: d.T * tl / tr } };
}
/** İdeal scramjet: yanma odası girişi statik sıcaklığı T3 = ψ·T0, ψ = min(T3max/T0, τr/((γ+1)/2·…)) ve M3 ≥ M3min. */
export function scramjet(M, hKm, { T3max = VARSAYIM.scramT3max, fi = 1, M3min = VARSAYIM.scramM3min } = {}) {
  const d = durma(M, hKm), tr = d.tau, psiSes = tr / (1 + 0.5 * (G - 1) * M3min * M3min);
  const psi = Math.min(T3max / d.T, psiSes);
  if (!(psi > 1)) return null;
  const M3 = Math.sqrt(2 / (G - 1) * (tr / psi - 1)), s = braytonSon(d, psi, fi * SABIT.fSt);
  return { ...s, d, tr, M3, T3: psi * d.T, sinir: psi < psiSes - 1e-12 ? 'T3max' : 'M3min' };
}
/** Ön soğutmalı çekirdek (SABRE benzeri), hava solumalı kip. f = max(fi·f_st, f_soğ): çekirdek en az fi eşdeğerlik
 *  oranında çalışır; soğutma daha çok H₂ isterse fazlası da odadan geçer (yanmadan genleşir). */
export function onSogutmali(M, hKm, { fi = 1, ...o } = {}) {
  const s = onSogutucu(M, hKm, o), f = Math.max(fi * SABIT.fSt, s.fSog), fYanan = Math.min(f, SABIT.fSt);
  const cpT = CP + f * VARSAYIM.cpH2, Toda = (CP * s.T0 + fYanan * SABIT.hPR) / cpT;      // 1 kg hava + f kg H₂
  const cpK = cpT / (1 + f), Rk = (R + f * SABIT.R_H2) / (1 + f), gk = cpK / (cpK - Rk);
  const Vc = Math.sqrt(2 * cpK * Toda * (1 - Math.min(1, s.p / s.pc) ** ((gk - 1) / gk)));
  const ozgul = (1 + f) * Vc - s.V;
  return { ...s, f, fi: f / SABIT.fSt, fYanan, Toda, cpK, Rk, gk, Vc, ozgul, Isp: ozgul / (f * G0), sogutmaBelirler: s.fSog > fi * SABIT.fSt };
}
/** Roket (LOX/LH₂): itki denkleminden Isp(h); uçlar RS-25'in kaynaklı vakum ve deniz seviyesi değerleri. */
export function roket(hKm, { IspVak = KAYNAK.rs25.IspVak, IspDeniz = KAYNAK.rs25.IspDeniz } = {}) {
  const pa = atmosphere(hKm * 1000).p;
  return { Isp: IspVak - (IspVak - IspDeniz) * pa / ATM, pa, IspVak, IspDeniz };
}

/* ── uçuş koridoru ve kip geçişi ── */
/** Sabit dinamik basınç koridoru: ½γ·p(h)·M² = q ⇒ h(M) (km). q verilmezse SABRE'nin yayımlanmış geçiş noktasından
 *  (Mach 5,14; 28,5 km) geçen değer kullanılır. Düşük Mach'ta h = 0'a kenetlenir. */
export const KORIDOR_Q = durma(KAYNAK.sabre.gecisMach, KAYNAK.sabre.gecisIrtifaKm).q;
export function koridorIrtifa(M, q = KORIDOR_Q) {
  if (!(M > 0)) return 0;
  const pGerek = 2 * q / (G * M * M); if (pGerek >= ATM) return 0;
  let a = 0, b = 86; for (let i = 0; i < 60; i++) { const m = 0.5 * (a + b); if (atmosphere(m * 1000).p > pGerek) a = m; else b = m; }
  return 0.5 * (a + b);
}
/** Koridor boyunca, ön soğutmalı hava kipinin Isp'sinin roket Isp'sine indiği Mach (ideal model; yoksa null). */
export function gecisMachIdeal({ q = KORIDOR_Q, fi = 1, Mmax = 14 } = {}) {
  const fark = M => { const h = koridorIrtifa(M, q); return onSogutmali(M, h, { fi }).Isp - roket(h).Isp; };
  if (!(fark(1) > 0) || fark(Mmax) > 0) return null;
  let a = 1, b = Mmax; for (let i = 0; i < 60; i++) { const m = 0.5 * (a + b); if (fark(m) > 0) a = m; else b = m; }
  return 0.5 * (a + b);
}
/** Durma sıcaklığının (titreşim uyarımlı) T0max'a ulaştığı Mach, verilen irtifada. */
export function isilSinirMach(hKm, T0max) {
  if (durma(0, hKm).T0g >= T0max) return 0;
  let a = 0, b = 30; for (let i = 0; i < 60; i++) { const m = 0.5 * (a + b); if (durma(m, hKm).T0g < T0max) a = m; else b = m; }
  return 0.5 * (a + b);
}

/** Motor aileleri (gezinti sırası) ve Mach–Isp haritası için koridor boyunca eğriler. */
export const AILELER = Object.freeze({
  onsogutmali: { ad: 'Ön soğutmalı birleşik', kisa: 'ön soğutmalı' },
  turbojet: { ad: 'Turbojet', kisa: 'turbojet' },
  ramjet: { ad: 'Ramjet', kisa: 'ramjet' },
  scramjet: { ad: 'Scramjet', kisa: 'scramjet' },
  roket: { ad: 'Roket', kisa: 'roket' },
});
export function aileIsp(aile, M, hKm, o = {}) {
  if (aile === 'roket') return roket(hKm).Isp;
  if (aile === 'onsogutmali') return M <= KAYNAK.sabre.gecisMach ? onSogutmali(M, hKm, o).Isp : null;
  if (aile === 'scramjet') { if (M < 4) return null; const s = scramjet(M, hKm, o); return s ? s.Isp : null; }
  const s = aile === 'turbojet' ? turbojet(M, hKm, o) : ramjet(M, hKm, o);
  return s && s.Isp > 0 ? s.Isp : null;
}
export function ispHaritasi({ M0 = 0, M1 = 12, n = 241, q = KORIDOR_Q, fi = 1 } = {}) {
  const out = {}; for (const a of Object.keys(AILELER)) out[a] = [];
  for (let i = 0; i < n; i++) {
    const M = M0 + (M1 - M0) * i / (n - 1), h = koridorIrtifa(M, q);
    for (const a of Object.keys(AILELER)) out[a].push({ M, h, Isp: aileIsp(a, M, h, a === 'onsogutmali' ? { fi } : {}) });
  }
  return out;
}
