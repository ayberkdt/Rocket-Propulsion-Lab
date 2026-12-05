/* nt-model.mjs — Nükleer termal roket (katı çekirdek): enerji dengesi, ideal lüle, eksenel profil, görev karşılaştırması.
   SAF modül (DOM yok): sayfa (nt-sahneler.mjs) ve denetim.mjs aynı fonksiyonları kullanır.

   Model:
     enerji dengesi   P = ṁ·(h(Tc) − h_giriş)            h: NASA Glenn polinomları (sıcaklığa bağlı cp), ../roket_yakit_tek_yakit/nasa9-veri.mjs
                      H₂ girişi: sıvı hidrojen 20,27 K, h = −9 012 J/mol (NASA CEA thermo.inp reaktan kaydı)
     lüle             donmuş bileşim, ideal gaz, γ = cp/(cp − R) Tc'de; c★ ve C_F roket_motor_ortak/fizik.mjs (cYildiz, itkiKatsayisi)
                      Isp = C_F·c★/g₀ (vakum), F = ṁ·g₀·Isp
     eksenel güç      q'(z) ∝ cos(π·z/Le), z ∈ [−L/2, L/2], Le = L + 2δ (uzatılmış boy)
                      gaza geçen pay  f(z) = [sin(πz/Le) + s₀]/(2·s₀),  s₀ = sin(πL/(2Le))
                      yakıt yüzeyi    T_y(z) = T_gaz(z) + ΔT_film·cos(πz/Le)  (ΔT_film temsilî)
                      sabit cp sınırında tepe yeri  tan(π·z_m/Le) = ΔT_gaz/(2·s₀·ΔT_film)
     görev            Δv = g₀·Isp·ln(m₀/m_son)  (Tsiolkovsky)
   Modellenmeyenler: nötronik (kritiklik, tambur reaktivite değeri), H₂ → 2H ayrışması (Tc ≳ 2 500 K ve düşük basınçta
   Isp'yi artırır), kayan denge, lüle/duvar kayıpları, pompa işi, çekirdek basınç düşüşü. */

import { TUR, RU, SIVI_H } from '../roket_yakit_tek_yakit/nasa9-veri.mjs';
import { cp, h } from '../roket_yakit_tek_yakit/tek-model.mjs';
import { cYildiz, itkiKatsayisi } from '../roket_motor_ortak/fizik.mjs';

export const G0 = 9.80665;

/** İtici gazlar. mol: 1 mol besleme başına çıkış gazı molleri; hGiris: J/mol besleme; Mb: besleme mol kütlesi (g/mol). */
export const GAZLAR = Object.freeze({
  H2: { ad: 'H₂', mol: { H2: 1 }, Mb: TUR.H2.M, hGiris: SIVI_H.H2.h, giris: `sıvı ${String(SIVI_H.H2.T).replace('.', ',')} K (CEA reaktan kaydı)`, not: 'ayrışma (H₂ → 2H) ihmal' },
  NH3: { ad: 'NH₃', mol: { N2: 0.5, H2: 1.5 }, Mb: TUR.NH3.M, hGiris: null, giris: '298 K gaz (sıvı entalpisi bu çalışmada okunmadı; buharlaşma ısısı dahil değil)', not: 'tam ayrışmış varsayım: NH₃ → ½N₂ + 1½H₂' },
  CH4: { ad: 'CH₄', mol: { CH4: 1 }, Mb: TUR.CH4.M, hGiris: SIVI_H.CH4.h, giris: `sıvı ${String(SIVI_H.CH4.T).replace('.', ',')} K (CEA reaktan kaydı)`, not: 'moleküler, donmuş varsayım (gerçekte piroliz ve karbon birikimi)' },
  H2O: { ad: 'H₂O', mol: { H2O: 1 }, Mb: TUR.H2O.M, hGiris: -285830, giris: 'sıvı 298 K (ΔHf −285,83 kJ/mol, NIST — atlas kaydı)', not: 'moleküler, donmuş varsayım' },
});
const girisH = (g) => (g.hGiris === null ? h('NH3', 298.15) : g.hGiris);
const nTop = (mol) => Object.values(mol).reduce((a, b) => a + b, 0);
export const cikisM = (g) => g.Mb / nTop(g.mol);                                                      // çıkış gazı ortalama mol kütlesi (g/mol)
export const cikisH = (g, T) => Object.entries(g.mol).reduce((a, [k, n]) => a + n * h(k, T), 0);      // J / mol besleme
export const cikisCp = (g, T) => Object.entries(g.mol).reduce((a, [k, n]) => a + n * cp(k, T), 0) / nTop(g.mol);   // J/(mol·K) çıkış gazı

/** Besleme kg'ı başına entalpi artışı (J/kg): giriş durumundan Tc'ye. */
export const dhKutle = (gaz, Tc) => (cikisH(GAZLAR[gaz], Tc) - girisH(GAZLAR[gaz])) / (GAZLAR[gaz].Mb / 1000);
/** Sayısal denetim için: ∫cp dT (yamuk) + T0'daki entalpi farkı. */
export function dhSayisal(gaz, T0, T1, adim = 4000) {
  const g = GAZLAR[gaz], n = nTop(g.mol), dT = (T1 - T0) / adim; let s = 0;
  for (let i = 0; i < adim; i++) s += 0.5 * (cikisCp(g, T0 + i * dT) + cikisCp(g, T0 + (i + 1) * dT)) * dT;
  return s * n / (g.Mb / 1000);
}
/** Sabit cp yaklaşımı (denetimin kapalı biçim sınırı): Δh = cp·ΔT. */
export const dhSabitCp = (cpKutle, T0, T1) => cpKutle * (T1 - T0);

/** Motor noktası: P (W), Tc (K), pc (Pa), eps, gaz → debi, c★, C_F, Isp, itki. */
export function motor({ P, Tc, pc, eps, gaz = 'H2' }) {
  const g = GAZLAR[gaz], M = cikisM(g), cpm = cikisCp(g, Tc), gamma = cpm / (cpm - RU), R = RU / (M / 1000);
  const dh = dhKutle(gaz, Tc), mdot = P / dh;
  const cstar = cYildiz(gamma, R, Tc), k = itkiKatsayisi(gamma, eps, pc, 0), isp = k.CF * cstar / G0;
  const At = mdot * cstar / pc;
  return { gaz, M, gamma, R, dh, mdot, cstar, CF: k.CF, Me: k.Me, pe: k.pe, isp, F: mdot * G0 * isp, At, dt: 2 * Math.sqrt(At / Math.PI), de: 2 * Math.sqrt(At * eps / Math.PI), jet: 0.5 * mdot * (G0 * isp) ** 2 };
}
/** Yalnız Isp (güçten bağımsız). */
export const ispHesap = (Tc, eps, gaz = 'H2') => motor({ P: 1, Tc, pc: 1e6, eps, gaz }).isp;

/* ───────── eksenel profil ───────── */
/** Birim uzunluk başına güç şekli (tepe 1): cos(πz/Le), z = (u − ½)·L. */
export const gucSekli = (u, LeL) => Math.cos(Math.PI * (u - 0.5) / LeL);
/** u ∈ [0,1]'e kadar gaza geçen güç payı (kapalı biçim). LeL = Le/L ≥ 1. */
export function gucPayi(u, LeL) { const s0 = Math.sin(Math.PI / (2 * LeL)); return (Math.sin(Math.PI * (u - 0.5) / LeL) + s0) / (2 * s0); }
/** Aynı pay sayısal (yamuk). */
export function gucPayiSayisal(u, LeL, adim = 2000) {
  const f = (v) => gucSekli(v, LeL); let a = 0, top = 0;
  for (let i = 0; i < adim; i++) { const v0 = i / adim, v1 = (i + 1) / adim, d = 0.5 * (f(v0) + f(v1)) / adim; top += d; if (v1 <= u + 1e-12) a += d; }
  return a / top;
}
/** Ortalama / tepe güç oranı (çekirdek boyunca): (2·LeL/π)·sin(π/(2·LeL)). */
export const ortTepe = (LeL) => (2 * LeL / Math.PI) * Math.sin(Math.PI / (2 * LeL));
/** Entalpiden sıcaklık (ikiye bölme): cikisH(T) = hedef. */
export function sicaklikEntalpiden(gaz, hHedef, lo = 200, hi = 6000) {
  const g = GAZLAR[gaz];
  for (let i = 0; i < 80; i++) { const T = 0.5 * (lo + hi); if (cikisH(g, T) > hHedef) hi = T; else lo = T; }
  return 0.5 * (lo + hi);
}
/** Çekirdek boyunca gaz ve yakıt yüzeyi sıcaklığı. Tgir: çekirdek giriş (K), Tc: çıkış; dTfilm: tepe film farkı (K, temsilî). */
export function eksenelProfil({ Tgir, Tc, LeL, dTfilm, gaz = 'H2', n = 80 }) {
  const g = GAZLAR[gaz], h0 = cikisH(g, Tgir), h1 = cikisH(g, Tc), out = [];
  for (let i = 0; i <= n; i++) {
    const u = i / n, f = gucPayi(u, LeL), Tg = sicaklikEntalpiden(gaz, h0 + f * (h1 - h0)), q = gucSekli(u, LeL);
    out.push({ u, f, q, Tg, Ty: Tg + dTfilm * q, TgSabit: Tgir + f * (Tc - Tgir) });
  }
  return out;
}
/** Sabit cp sınırında yakıt yüzeyi sıcaklığının tepe yeri u_m (kapalı biçim). */
export function tepeYeriKapali({ Tgir, Tc, LeL, dTfilm }) {
  const s0 = Math.sin(Math.PI / (2 * LeL)), th = Math.atan((Tc - Tgir) / (2 * s0 * dTfilm));
  return Math.min(1, 0.5 + th * LeL / Math.PI);
}
/** Aynı tepe yeri sayısal (ince tarama, sabit cp). */
export function tepeYeriSayisal({ Tgir, Tc, LeL, dTfilm }, adim = 200000) {
  let en = -Infinity, um = 0;
  for (let i = 0; i <= adim; i++) { const u = i / adim, T = Tgir + gucPayi(u, LeL) * (Tc - Tgir) + dTfilm * gucSekli(u, LeL); if (T > en) { en = T; um = u; } }
  return um;
}

/* ───────── kontrol tamburu (NİTELİKSEL) ───────── */
/** Tambur açısı θ (derece; 0 = bor karbür yüzü çekirdeğe dönük, 180 = dışa dönük) → 0…1 arası niteliksel "yansıtma payı".
 *  Gerçek reaktivite eğrisi nötronik hesabı ister; burada yalnız yön ve tekdüzelik gösterilir. */
export const tamburPayi = (derece) => 0.5 * (1 - Math.cos(derece * Math.PI / 180));

/* ───────── görev ───────── */
export const tsiolkovsky = (isp, oran) => G0 * isp * Math.log(oran);
export const kutleOrani = (isp, dv) => Math.exp(dv / (G0 * isp));
/** Aynı Δv için itici kütle kesri m_p/m₀ = 1 − 1/R. */
export const iticiKesri = (isp, dv) => 1 - 1 / kutleOrani(isp, dv);

/* ───────── kaynaklı program noktaları ─────────
   Wikipedia "NERVA" (bilgi kutusu ve metin) ve "Project Rover" sayfaları, 2026-11-14'te bu çalışmada okundu.
   Not: NERVA sayfasında XE Prime debisi metinde 35,8 kg/s, tabloda 32,8 kg/s; NRX A6 gücü metinde 1 125 MW, tabloda 1 199 MW. */
export const PROGRAM = Object.freeze([
  { id: 'xe', ad: 'NERVA XE Prime', yil: '1968–1969', P: 1137e6, Tc: 2272, pc: 3861e3, mdot: 32.8, mdotMetin: 35.8, F: 246663, isp: 841, kutle: 18144, kaynak: 'Wikipedia "NERVA" bilgi kutusu ve metni', url: 'https://en.wikipedia.org/wiki/NERVA' },
  { id: 'ph2a', ad: 'Phoebus 2A', yil: '1968', P: 4082e6, Tc: 2256, pc: null, mdot: 118.8, F: null, isp: null, kaynak: 'Wikipedia "Project Rover"', url: 'https://en.wikipedia.org/wiki/Project_Rover' },
  { id: 'pewee', ad: 'Pewee', yil: '1968', P: 503e6, Tc: 2750, pc: null, mdot: null, F: null, isp: 901, kaynak: 'Wikipedia "Project Rover" (oda 2 750 K, vakum Isp 901 s)', url: 'https://en.wikipedia.org/wiki/Project_Rover' },
  { id: 'kiwi', ad: 'Kiwi B4E', yil: '1964', P: 937e6, Tc: null, pc: 3450e3, mdot: null, F: 245000, isp: 834, kaynak: 'Wikipedia "Project Rover" bilgi kutusu', url: 'https://en.wikipedia.org/wiki/Project_Rover' },
]);
/** Kaynaklı itki/ağırlık oranları (Wikipedia "Nuclear thermal rocket": NTR ≈ 7:1, kimyasal ≈ 70:1 — 2026-11-14'te okundu). */
export const ITKI_AGIRLIK = Object.freeze({ ntr: 7, kimyasal: 70 });
