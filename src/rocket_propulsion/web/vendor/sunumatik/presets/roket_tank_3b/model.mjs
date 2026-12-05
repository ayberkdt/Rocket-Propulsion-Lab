/* model.mjs — TANKLAR VE BESLEME SİSTEMLERİ 3B: saf fizik ve boyut modeli (THREE yok, DOM yok; node'da sınanır) (2026-12-05).
 *
 * Her sayı etiketlidir:  'kaynak'   bu oturumda (2026-12-05) okunan veri (erişim tarihi ile)
 *                        'türetim'  kaynaklı sayılardan ya da geometriden kapalı biçim / sayısal integral
 *                        'varsayım' kaynakta bulunamayan, makul kabul edilen model girdisi
 *                        'gösterim' görsel oran; gerçek donanımın ölçülü çizimi DEĞİL
 *                        'genel'    genel mühendislik bilgisi; bu oturumda belgeden okunmadı (DOĞRULANMADI)
 *
 * KAYNAKLAR (erişim 2026-12-05):
 *   W_R4D     https://en.wikipedia.org/wiki/R-4D            R-4D: 490 N (vakum), Isp 312 s, p_c 693 kPa, NTO/MMH, hipergolik, basınçla beslemeli; ilk oda Mo alaşımı +
 *                                                          MoSi₂ kaplama, sonra niyobyum alaşımı, R-4D-14'ten itibaren iridyum astarlı renyum. Sayfa 300 mm uzunluk ve 150 mm
 *                                                          çap yazıyor; bu, ε = 164 ve 490 N ile TUTMUYOR (aşağıda rcsGeometri: türetilen çıkış çapı ≈ 0,28 m) → çelişki
 *                                                          raporlandı, modelde türetilen değer kullanıldı.
 *   W_DRACO   https://en.wikipedia.org/wiki/SpaceX_Draco    Draco: 400 N (vakum), Isp 300 s, NTO/MMH, hipergolik; Dragon'da 16 adet.
 *   W_F9B5    https://en.wikipedia.org/wiki/Falcon_9_Block_5 ikinci kademe: çap 3,7 m, LOX 75 200 kg, RP-1 32 300 kg, boş kütle 4 000 kg,
 *                                                          "alüminyum-lityum gövde, alüminyum kubbeler", LOX tankı monokok, yakıt tankı gövde-kiriş,
 *                                                          ısıtılmış helyum + COPV basınçlandırma. Ortak perde SAYFADA YAZMIYOR → gösterim.
 *   NG_PSI    https://www.northropgrumman.com/what-we-do/space/mission-enabling-products/diaphragm-tanks-data-sheets-sorted-by-part-number
 *                                                          (yalnız liste sayfası; ayrı tank veri sayfası okunmadı): hacim, işletme basıncı, program.
 *                                                          Küresel Ti + AF-E-332 elastomer yapısı AF-E-332'nin hidrazine dayanımı (arama özeti) dışında bu oturumda
 *                                                          üretici belgesinden DOĞRULANMADI → gösterim.
 *   Sutton & Biblarz, Rocket Propulsion Elements, basınç beslemeli sistemler: blowdown p·Vⁿ = sabit (n = 1 izotermal, n = γ adyabatik).
 *                                                          Kitap bu oturumda açılmadı; bağıntı ideal gaz hâl denklemi ve politropik süreçten TÜRETİLİR (denetimde sınanır).
 *   YOGUNLUK  presets/roket_motor_ortak/cevrim.mjs         LOX 1190,6; RP-1 810; MMH 875; NTO 1442,46 kg/m³ (depodaki kayıt, 2026-11-13).
 *   AN        AN 37° alev bağlantısı: askeri/havacılık (Wikipedia "Flare fitting", erişim 2026-12-05). "dash sayısı = tüp dış çapı / 1⁄16 in" kuralı genel bilgi, DOĞRULANMADI. */
import { G0, itkiKatsayisi } from '../roket_motor_ortak/fizik.mjs';
import { YOGUNLUK } from '../roket_motor_ortak/cevrim.mjs';
import { HELYUM, RU, REGULATOR } from '../roket_3b_ortak/parca/yasa.mjs';

export { YOGUNLUK, G0 };
export const ERISIM = '2026-12-05';
const PI = Math.PI;
export const kel = (x, a, b) => Math.min(b, Math.max(a, x));
export const yumusak = (a, b, x) => { const t = kel((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
/** Bölüm saati t (s) → [0,1) döngü evresi. */
export const evre = (t, sure) => ((t % sure) + sure) % sure / sure;

/* ═══ 1. BLOWDOWN TANKI (küresel, diyaframlı ya da PMD'li) ═══ */
export const BLOW = Object.freeze({
  Ri:   { v: 0.25, tur: 'varsayım', not: 'iç yarıçap 250 mm (500 mm çaplı küre, ≈ 65 L) — üretici veri sayfası okunmadı' },
  p0:   { v: 2.4e6, tur: 'varsayım', not: 'başlangıç (azami işletme) gaz basıncı 2,4 MPa' },
  B:    { v: 3.5, tur: 'varsayım', not: 'blowdown oranı = son gaz hacmi / ilk gaz hacmi' },
  n:    { v: 1.2, tur: 'varsayım', not: 'politropik üs (1 izotermal … γ adyabatik)' },
  gamaN2: { v: 1.4, tur: 'genel', not: 'N₂ için γ (genel bilgi, doğrulanmadı)' },
  sigmaTi: { v: 880e6, tur: 'genel', not: 'Ti-6Al-4V tavlı akma ≈ 880 MPa (genel bilgi, doğrulanmadı)' },
  rhoTi: { v: 4430, tur: 'genel', not: 'Ti-6Al-4V yoğunluk (genel bilgi, doğrulanmadı)' },
  SF:   { v: 1.5, tur: 'varsayım', not: 'patlama emniyet çarpanı' },
  tMin: { v: 0.0008, tur: 'varsayım', not: 'asgari imalat cidarı 0,8 mm' },
  gorKalin: { v: 6, tur: 'gösterim', not: 'cidar görselde 6× kalın çizilir (yoksa kesitte görünmez)' },
  rho:  { v: YOGUNLUK.MMH, tur: 'kaynak', not: 'MMH 875 kg/m³ (cevrim.mjs)' },
});
export const kureHacmi = (R) => 4 / 3 * PI * R ** 3;
/** Küresel kapak hacmi: yükseklik h, küre yarıçapı R → V = π h² (3R − h) / 3 (türetim). */
export const kapHacmi = (R, h) => PI * h * h * (3 * R - h) / 3;
/** Diyafram "yuvarlanarak ters döner": ekvator halkasına bağlı küresel zar, tepe bölgesi y_f düzlemine göre aynalanır (yüzey uzunluğu
 *  korunur). Gaz (zarın üstü) hacmi V_g = 2·V_cap(h), h = R − y_f; h = 0 → V_g = 0 (zar gaz kubbesine yaslı), h = R → V_g = V_küre
 *  (zar çıkış kubbesine yaslı; ayna düzlemi ekvatora iner, y_f = 0). Kapalı biçim: V_g = (2π/3)(R − y_f)²(2R + y_f) (türetim; tank.mjs yüzeyi aynı kurar). */
export const gazHacmiFold = (h, R) => 2 * kapHacmi(R, h);
/** Ters: gaz hacmi → h (ikiye bölme). */
export function foldGazdan(Vg, R) {
  let a = 0, b = 2 * R;
  for (let i = 0; i < 80; i++) { const m = 0.5 * (a + b); if (gazHacmiFold(m, R) < Vg) a = m; else b = m; }
  return 0.5 * (a + b);
}
/** Blowdown durumu. f: boşaltılan sıvı oranı 0..1; n politropik üs. Döner hacimler (m³), basınç (Pa). p·Vⁿ = sabit (türetim). */
export function blowdown({ R = BLOW.Ri.v, p0 = BLOW.p0.v, B = BLOW.B.v, n = BLOW.n.v, f = 0 } = {}) {
  const Vt = kureHacmi(R), Vg0 = Vt / B, Vg = Vg0 + kel(f, 0, 1) * (Vt - Vg0);
  return { Vt, Vg0, Vg, Vs0: Vt - Vg0, Vs: Vt - Vg, p: p0 * (Vg0 / Vg) ** n, pSon: p0 * B ** -n, h: foldGazdan(Vg, R), mSivi: BLOW.rho.v * (Vt - Vg) };
}
/** Blowdown oranı ↔ basınç oranı: p0/pf = Bⁿ (türetim). */
export const blowdownOrani = (p0, pf, n) => (p0 / pf) ** (1 / n);
/** PMD'li (diyaframsız) tank: sıvı yerçekimsiz ortamda vane'lerle çıkışa toplanır; sıvı hacmi → dipten yükseklik h (küresel parça, türetim). */
export function sviSeviyeHacimden(Vs, R) {
  let a = 0, b = 2 * R;
  for (let i = 0; i < 80; i++) { const m = 0.5 * (a + b); if (kapHacmi(R, m) < Vs) a = m; else b = m; }
  return 0.5 * (a + b);
}
/** Cidar: halka gerilmesi σ = p R / (2 t) ⇒ t = SF p R / (2 σ_akma) (ince cidar; türetim), asgari imalat kalınlığı ile. */
export function kureCidari({ p = BLOW.p0.v, R = BLOW.Ri.v, sigma = BLOW.sigmaTi.v, SF = BLOW.SF.v, tMin = BLOW.tMin.v } = {}) {
  const tGerek = SF * p * R / (2 * sigma);
  return { tGerek, t: Math.max(tGerek, tMin) };
}
/** Kabuk kütlesi (kalın küre, tam): ρ·4/3π(Ro³ − Ri³). */
export const kureKabukKutlesi = (Ri, t, rho = BLOW.rhoTi.v) => rho * kureHacmi(Ri + t) - rho * kureHacmi(Ri);
/** Blowdown tankı için bütün sayılar. */
export function blowdownSayilari({ f = 0, B = BLOW.B.v, n = BLOW.n.v } = {}) {
  const R = BLOW.Ri.v, d = blowdown({ f, B, n }), c = kureCidari({ R }), iso = blowdown({ f, B, n: 1 }), ad = blowdown({ f, B, n: BLOW.gamaN2.v });
  return { ...d, ...c, pIso: iso.p, pAd: ad.p, mKabuk: kureKabukKutlesi(R, c.t), mSivi0: BLOW.rho.v * d.Vs0 };
}

/* ═══ 2. SIVI-SIVI ROKET TANKI (ortak perdeli; Falcon 9 ikinci kademe sınıfı) ═══ */
export const SIVI = Object.freeze({
  D:    { v: 3.7, tur: 'kaynak', not: 'W_F9B5: çap 3,7 m' },
  mLox: { v: 75200, tur: 'kaynak', not: 'W_F9B5: LOX 75 200 kg' },
  mRp1: { v: 32300, tur: 'kaynak', not: 'W_F9B5: RP-1 32 300 kg' },
  mKuru: { v: 4000, tur: 'kaynak', not: 'W_F9B5: boş kütle 4 000 kg (motor ve yapı dahil)' },
  rhoLox: { v: YOGUNLUK.LOX, tur: 'kaynak', not: 'cevrim.mjs: 1190,6 kg/m³ (80 K)' },
  rhoRp1: { v: YOGUNLUK['RP-1'], tur: 'kaynak', not: 'cevrim.mjs: 810 kg/m³' },
  hd:   { v: 0.6, tur: 'gösterim', not: 'üst ve alt kubbe derinliği / yarıçap (elipsoid yarı eksen oranı)' },
  db:   { v: 0.5, tur: 'gösterim', not: 'ortak perdenin LOX tarafına sarkma derinliği / yarıçap (aşağı dışbükey çanak)' },
  gp:   { v: 0.18, tur: 'gösterim', not: 'ortak perde toplam kalınlığı (m): üst deri, petek çekirdek, alt deri, RP-1 tarafı köpük; kenarda √(1−(r/R)²) ile sıfıra iner' },
  rd:   { v: 0.09, tur: 'varsayım', not: 'LOX downcomer iç yarıçapı (≈ 0,18 m)' },
  rdDis: { v: 0.115, tur: 'varsayım', not: 'downcomer dış (yalıtım) yarıçapı' },
  pLox: { v: 0.30e6, tur: 'varsayım', not: 'LOX ullage basıncı (mutlak), ≈ 3 bar' },
  pRp1: { v: 0.34e6, tur: 'varsayım', not: 'RP-1 ullage basıncı (mutlak)' },
  Tullage: { v: 150, tur: 'varsayım', not: 'ısıtılmış helyum ullage sıcaklığı (K); "heated helium" W_F9B5, değer yok' },
  sigma2195: { v: 500e6, tur: 'genel', not: 'Al-Li 2195 akma ≈ 500 MPa (genel bilgi, doğrulanmadı)' },
  rhoAl: { v: 2700, tur: 'genel', not: 'Al-Li ≈ 2 700 kg/m³ (genel bilgi, doğrulanmadı)' },
  SF:   { v: 1.4, tur: 'varsayım', not: 'gövde emniyet çarpanı' },
  kalinGor: { v: 0.03, tur: 'gösterim', not: 'cidar görselde 30 mm (gerçek ≈ mm mertebesi); izogrid kaburga yüksekliği de gösterim' },
});
/** Ortak perdeli iki tankın boyları. LOX üstte; çanak yarıçap R, LOX'a SARKMAZ: aşağı doğru (RP-1 tarafına) db·R sarkar.
 *  V_LOX = π R² L_L + 2/3 π R² (hd + db) ; RP-1 hacmi sayısal (kabuk integrali): üst sınır = perdenin RP-1 yüzü (derinlik db + gp), r < rdD downcomer hariç (türetim). */
export function siviTankOlcu({ R = SIVI.D.v / 2, hd = SIVI.hd.v, db = SIVI.db.v, gp = SIVI.gp.v, mL = SIVI.mLox.v, mF = SIVI.mRp1.v, rhoL = SIVI.rhoLox.v, rhoF = SIVI.rhoRp1.v, rdD = SIVI.rdDis.v } = {}) {
  const A = PI * R * R, VL = mL / rhoL, VF = mF / rhoF;
  const LL = (VL - 2 / 3 * A * R * (hd + db)) / A;
  /* RP-1: downcomer r < rdD'yi kapladığından bölge r ∈ [rdD, R]; sayısal çözüm LF için (aşağıda bolgeHacmi ile) */
  const o = { R, hd: hd * R, db: db * R, db2: db * R + gp, gp, LL, rdD, VL, VF };
  let a = 0.1, b = 30;
  for (let i = 0; i < 80; i++) { const m = 0.5 * (a + b); o.LF = m; if (bolgeHacmi(rpBolge(o, 0), o.rdD, R) < VF) a = m; else b = m; }
  o.LF = 0.5 * (a + b);
  o.Ltop = o.hd + o.LL + o.LF + o.hd;
  return o;
}
/* r ∈ [0, R] üzerinde grafik olan bölgeler: { yAlt(r), yUst(r), wall: r = R yüksekliği aralığı } */
const elips = (r, R, h) => h * Math.sqrt(Math.max(0, 1 - (r / R) ** 2));
export const loxBolge = (o, yL) => ({ yAlt: (r) => -elips(r, o.R, o.db), yUst: (r) => Math.min(yL, o.LL + elips(r, o.R, o.hd)) });
export const rpBolge = (o, yF) => ({ yAlt: (r) => -o.LF - elips(r, o.R, o.hd), yUst: (r) => Math.min(yF, -elips(r, o.R, o.db2)) });
/** Bölge hacmi (kabuk integrali, Simpson): V = 2π ∫ r (yUst − yAlt) dr, r ∈ [r0, R]. */
export function bolgeHacmi(b, r0, R, N = 600) {
  const f = (r) => r * Math.max(0, b.yUst(r) - b.yAlt(r)), h = (R - r0) / N;
  let s = f(r0) + f(R);
  for (let i = 1; i < N; i++) s += f(r0 + i * h) * (i % 2 ? 4 : 2);
  return 2 * PI * s * h / 3;
}
/** Tank dolu oranı q (0..1) → sıvı yüzeyi y. LOX: yL, RP-1: yF. İkiye bölme; hacim y'de tekdüze. */
export function seviyeBul(o, tank, q) {
  const dolu = tank === 'lox' ? o.LL + o.hd : 0, dip = tank === 'lox' ? -o.db : -o.LF - o.hd, r0 = tank === 'lox' ? 0 : o.rdD;
  const mk = tank === 'lox' ? (y) => loxBolge(o, y) : (y) => rpBolge(o, y);
  const Vtam = bolgeHacmi(mk(dolu), r0, o.R);
  let a = dip, b = dolu;
  for (let i = 0; i < 60; i++) { const m = 0.5 * (a + b); if (bolgeHacmi(mk(m), r0, o.R, 300) < q * Vtam) a = m; else b = m; }
  return { y: 0.5 * (a + b), Vtam, bolge: mk(0.5 * (a + b)) };
}
/** Boşalma programı: LOX ve RP-1 oranlı iner (O/F kütle oranı sabit: 75200/32300 = 2,328); ullage büyür, helyum tüketilir (ideal gaz, ısıtılmış ullage). */
export function siviSayilari(o, q) {
  const L = seviyeBul(o, 'lox', q), F = seviyeBul(o, 'rp1', q);
  const Vloxsvi = q * L.Vtam, Vrpsvi = q * F.Vtam;
  const Vullaj = (L.Vtam - Vloxsvi) + (F.Vtam - Vrpsvi) - 0;   // yalnız sıvıyla dolmayan hacim (iç yapı payı yok)
  const Rhe = HELYUM.R, T = SIVI.Tullage.v;
  const mHe = (SIVI.pLox.v * (L.Vtam - Vloxsvi) + SIVI.pRp1.v * (F.Vtam - Vrpsvi)) / (Rhe * T);
  return { yL: L.y, yF: F.y, VL: Vloxsvi, VF: Vrpsvi, mLox: Vloxsvi * SIVI.rhoLox.v, mRp1: Vrpsvi * SIVI.rhoRp1.v, ullajL: L.Vtam - Vloxsvi, ullajF: F.Vtam - Vrpsvi, Vullaj, mHe, VtamL: L.Vtam, VtamF: F.Vtam };
}
/** Gövde halka gerilmesi: t = SF p R / σ (silindirde σ = p R / t; türetim). Gerçek ince cidar; görselde abartılır. */
export const govdeCidari = (p, R, sigma = SIVI.sigma2195.v, SF = SIVI.SF.v) => SF * (p - 101325) * R / sigma;
/** Gövde + kubbe yapı kütlesi (yaklaşık: alan × t × ρ, izogrid payı yok) — "kuru kütle" üst sınırını sınamak için. */
export function yapiKutlesi(o, t) {
  /* yarım basık küre kubbe alanı: Knud Thomsen yaklaşımı (p = 1,6075; türetim, ±%1,061) */
  const p = 1.6075, yarimKubbe = (h) => 2 * PI * (((o.R ** (2 * p)) + 2 * (o.R * h) ** p) / 3) ** (1 / p);
  const alan = 2 * PI * o.R * (o.LL + o.LF) + 2 * yarimKubbe(o.hd) + 2 * yarimKubbe(o.db) + 0 * yarimKubbe(o.db2);
  return alan * t * SIVI.rhoAl.v;
}

/* ═══ 3. BORULAMA (LOX besleme hattı) ═══ */
export const HAT = Object.freeze({
  D:     { v: 0.20, tur: 'varsayım', not: 'ana LOX hattı iç çapı 200 mm' },
  Dchill: { v: 0.025, tur: 'varsayım', not: 'chilldown (soğutma) hattı iç çapı 25 mm' },
  mDot:  { v: 201, tur: 'varsayım', not: 'LOX debisi kg/s: 981 kN ve Isp 348 s (MVac, genel bilgi, doğrulanmadı) → toplam 287 kg/s, O/F 2,36' },
  vSinir: { v: 8, tur: 'varsayım', not: 'LOX hat hızı üst sınırı 8 m/s (kavitasyon, su darbesi payı)' },
  rho:   { v: YOGUNLUK.LOX, tur: 'kaynak', not: 'cevrim.mjs' },
  mu:    { v: 1.9e-4, tur: 'genel', not: 'LOX dinamik viskozite ≈ 190 µPa·s (genel bilgi, doğrulanmadı)' },
  eps:   { v: 4.5e-5, tur: 'genel', not: 'çekme çelik boru pürüzlülüğü (genel bilgi)' },
  alfa:  { v: 16e-6, tur: 'genel', not: '304 paslanmaz ısıl genleşme 1/K (genel bilgi, doğrulanmadı)' },
  T0:    { v: 293, tur: 'varsayım', not: 'ortam sıcaklığı K' },
  Tsat:  { v: 90, tur: 'genel', not: 'LOX 1 atm kaynama ≈ 90 K (genel bilgi, doğrulanmadı)' },
  rhoDuvar: { v: 8000, tur: 'genel', not: 'paslanmaz yoğunluğu (genel)' },
  cDuvar: { v: 500, tur: 'genel', not: 'paslanmaz özgül ısı J/kg·K (genel; 90–293 K arası ortalaması için kaba)' },
  hKaynama: { v: 150, tur: 'varsayım', not: 'chilldown ısı taşınım katsayısı W/m²K (film kaynaması)' },
  tDuvar: { v: 0.003, tur: 'varsayım', not: 'hat cidarı 3 mm' },
  kayanStrok: { v: 0.05, tur: 'varsayım', not: 'kayan eklem stroku 50 mm' },
  boyHat: { v: 2.4, tur: 'gösterim', not: 'tank flanşından motor girişine ölçekli hat boyu, m (kayan eklem + körük arası)' },
  zamanOlcek: { v: 12, tur: 'gösterim', not: 'chilldown animasyonu gerçek süreden hızlı (τ ≈ 80 s → 6,7 s)' },
});
/** Süreklilik: v = ṁ / (ρ A) (türetim). */
export const hatHizi = (mDot, D, rho = HAT.rho.v) => mDot / (rho * PI * D * D / 4);
/** Swamee–Jain sürtünme katsayısı (türetim/ampirik; 5·10³ < Re < 10⁸, 10⁻⁶ < ε/D < 10⁻²). */
export const surtunme = (Re, epsD) => 0.25 / Math.log10(epsD / 3.7 + 5.74 / Re ** 0.9) ** 2;
/** Colebrook kalıntısı: f için 1/√f + 2 log10(ε/3,7D + 2,51/(Re √f)) → 0 olmalı. */
export const colebrookArtik = (f, Re, epsD) => 1 / Math.sqrt(f) + 2 * Math.log10(epsD / 3.7 + 2.51 / (Re * Math.sqrt(f)));
/** Darcy–Weisbach: Δp = f (L/D) ρ v² / 2. */
export function hatSayilari({ mDot = HAT.mDot.v, D = HAT.D.v, L = HAT.boyHat.v } = {}) {
  const rho = HAT.rho.v, v = hatHizi(mDot, D, rho), Re = rho * v * D / HAT.mu.v, f = surtunme(Re, HAT.eps.v / D);
  return { v, Re, f, dp: f * (L / D) * rho * v * v / 2, dpDinamik: rho * v * v / 2 };
}
/** Isıl büzülme ΔL = α L ΔT (türetim); kayan eklem stroku bunu karşılamalı. */
export const isilBuzulme = (L, T0 = HAT.T0.v, T = HAT.Tsat.v, alfa = HAT.alfa.v) => alfa * L * (T0 - T);
/** Chilldown: ince cidar, sabit h: T(t) = T_sat + (T0 − T_sat) exp(−t/τ), τ = ρ c t_w / h (türetim, toplu kütle). */
export const chillTau = (tw = HAT.tDuvar.v, h = HAT.hKaynama.v) => HAT.rhoDuvar.v * HAT.cDuvar.v * tw / h;
export const chillSicaklik = (t, tau = chillTau()) => HAT.Tsat.v + (HAT.T0.v - HAT.Tsat.v) * Math.exp(-t / tau);
/** Flanş: n cıvata, cıvata çemberi yarıçapı rb, cıvata çapı d: adım = 2π rb / n; kural 2,5 d ≤ adım ≤ 6 d (genel bilgi, doğrulanmadı). */
export const civataAdimi = (rb, n) => 2 * PI * rb / n;
/** AN dash boyu → tüp dış çapı (m): dash/16 inç (genel bilgi, doğrulanmadı). */
export const anTupCapi = (dash) => dash / 16 * 0.0254;
/** Hat boyu toplamı: parça uzunlukları dizisi → kümülatif konumlar. */
export function hatKonumlari(parcalar) { let x = 0; return parcalar.map((L) => { const a = x; x += L; return { x0: a, x1: x, L }; }); }

/* ═══ 4. RCS İTİCİSİ (hipergolik NTO/MMH) ═══ */
export const RCS = Object.freeze({
  r4d164: { ad: 'R-4D (ε = 164)', F: { v: 490, tur: 'kaynak', not: 'W_R4D' }, Isp: { v: 312, tur: 'kaynak', not: 'W_R4D' }, pc: { v: 693e3, tur: 'kaynak', not: 'W_R4D' }, eps: { v: 164, tur: 'varsayım', not: 'görev tanımından (ε = 164 / 300); sayfada yok' }, kaplama: 'silisit' },
  r4d300: { ad: 'R-4D (ε = 300)', F: { v: 490, tur: 'kaynak', not: 'W_R4D' }, Isp: { v: 312, tur: 'kaynak', not: 'W_R4D (ε = 300 için Isp farklı olur; aynı tutuldu → varsayım)' }, pc: { v: 693e3, tur: 'kaynak', not: 'W_R4D' }, eps: { v: 300, tur: 'varsayım', not: 'görev tanımı' }, kaplama: 'silisit' },
  draco:  { ad: 'Draco', F: { v: 400, tur: 'kaynak', not: 'W_DRACO' }, Isp: { v: 300, tur: 'kaynak', not: 'W_DRACO' }, pc: { v: 693e3, tur: 'varsayım', not: 'sayfada yok; R-4D ile aynı alındı' }, eps: { v: 40, tur: 'varsayım', not: 'sayfada yok' }, kaplama: 'silisit' },
  gamma: { v: 1.2, tur: 'varsayım', not: 'yanma ürünü γ' },
  OF: { v: 1.65, tur: 'varsayım', not: 'NTO/MMH karışım oranı (genel: 1,6–2,0)' },
  dpEnj: { v: 0.25, tur: 'varsayım', not: 'enjektör Δp / p_c' },
  Cd: { v: 0.7, tur: 'varsayım', not: 'orifis boşalım katsayısı' },
  nEleman: { v: 6, tur: 'gösterim', not: 'enjektör yüzünde çarpışmalı çift (unlike doublet) sayısı' },
  alfaKonik: { v: 15, tur: 'varsayım', not: 'konik lüle yarı açısı: yalnız Lkon (karşılaştırma) için; ağdaki lüle Rao çanıdır (boy kesri 0,8, varsayım)' },
  ec: { v: 4, tur: 'varsayım', not: 'daralma oranı (oda kesiti / boğaz kesiti)' },
  tauYukselme: { v: 0.020, tur: 'varsayım', not: 'p_c yükselme zaman sabiti (s), gerçek' },
  tauDusme: { v: 0.030, tur: 'varsayım', not: 'p_c düşme zaman sabiti (s), gerçek' },
  tAcik: { v: 0.080, tur: 'varsayım', not: 'darbe süresi (s), gerçek' },
  yavaslat: { v: 8, tur: 'gösterim', not: 'animasyon gerçek darbeden 8× yavaştır' },
});
/** Boğaz ve çıkış geometrisi: A* = F / (C_F p_c) (türetim). C_F: izantropik, vakum (pa = 0). */
export function rcsGeometri(tur) {
  const T = RCS[tur], g = RCS.gamma.v, F = T.F.v, pc = T.pc.v, eps = T.eps.v;
  const k = itkiKatsayisi(g, eps, pc, 0), At = F / (k.CF * pc), rt = Math.sqrt(At / PI), re = rt * Math.sqrt(eps);
  const mDot = F / (T.Isp.v * G0), cYildizTur = pc * At / mDot, ispIdeal = k.CF * cYildizTur / G0;
  const OF = RCS.OF.v, mOks = mDot * OF / (1 + OF), mYak = mDot / (1 + OF);
  /* enjektör: ṁ_i = Cd N A_i √(2 ρ Δp) */
  const dp = RCS.dpEnj.v * pc, N = RCS.nEleman.v;
  const orifis = (m, rho) => Math.sqrt(4 * m / (RCS.Cd.v * N * Math.sqrt(2 * rho * dp)) / PI);
  const dOks = orifis(mOks, YOGUNLUK.NTO), dYak = orifis(mYak, YOGUNLUK.MMH);
  const rc = rt * Math.sqrt(RCS.ec.v);
  const Lkon = (re - rt) / Math.tan(RCS.alfaKonik.v * PI / 180);
  return { ...T, CF: k.CF, Me: k.Me, peOran: k.peOran, At, rt, re, de: 2 * re, dt: 2 * rt, rc, mDot, mOks, mYak, cYildiz: cYildizTur, ispIdeal, dp, dOks, dYak, Lkon, N };
}
/** Valf komutu ton süresince açık; p_c birinci mertebe yükselir, kapanınca düşer (türetim, gerçek zaman). */
export function rcsBasinc(t, ton = RCS.tAcik.v, tauA = RCS.tauYukselme.v, tauD = RCS.tauDusme.v) {
  if (t <= 0) return 0;
  if (t <= ton) return 1 - Math.exp(-t / tauA);
  return (1 - Math.exp(-ton / tauA)) * Math.exp(-(t - ton) / tauD);
}
/** Kesin itki darbesi (integral): I = F [ton − τ_a(1−e^{−ton/τ_a}) + τ_d (1−e^{−ton/τ_a})] (p_c ∝ F varsayımı). */
export function rcsDarbeKapali(F, ton = RCS.tAcik.v, tauA = RCS.tauYukselme.v, tauD = RCS.tauDusme.v) {
  const x = 1 - Math.exp(-ton / tauA);
  return F * (ton - tauA * x + tauD * x);
}
/** Sayısal (yamuk) darbe integrali: denetimde kapalı biçimle karşılaştırılır. */
export function rcsDarbeSayisal(F, ton, tauA, tauD, n = 40000) {
  const T = ton + 12 * tauD, h = T / n; let s = 0;
  for (let i = 0; i <= n; i++) { const w = i === 0 || i === n ? 0.5 : 1; s += w * rcsBasinc(i * h, ton, tauA, tauD); }
  return F * s * h;
}
/** Animasyon: 6 s döngüde iki darbe (yavaşlatılmış). Döner valf (0..1, solenoid), pc (0..1), alev, parlama, ısı. */
export const RCS_SURE = 6;
export function rcsDizi(t, yavas = RCS.yavaslat.v) {
  const u = evre(t, RCS_SURE) * RCS_SURE, bas = [0.9, 3.4], ton = RCS.tAcik.v * yavas;
  let valf = 0, pc = 0, son = 1e9;
  for (const b of bas) {
    const s = u - b;
    if (s >= 0) son = Math.min(son, s);
    if (s > -0.04 && s < ton) valf = Math.max(valf, yumusak(-0.04, 0.02, s) * (s < ton - 0.04 ? 1 : 1 - yumusak(ton - 0.04, ton, s)));
    if (s >= 0) pc = Math.max(pc, rcsBasinc(s / yavas, RCS.tAcik.v, RCS.tauYukselme.v, RCS.tauDusme.v));
  }
  const flas = bas.reduce((a, b) => { const s = u - b; return s >= 0 && s < 0.12 ? Math.max(a, 1 - s / 0.12) : a; }, 0);
  /* lüle ısınır (radyasyonla soğur): birinci mertebe */
  let isi = 0;
  for (const b of bas) { const s = u - b - ton; if (s >= 0) isi = Math.max(isi, 0.55 * Math.exp(-s / 1.6)); else if (u >= b) isi = Math.max(isi, 0.55 * (u - b) / ton); }
  return { u, valf, pc, flas, isi, aktif: pc > 0.02 };
}

/* ═══ 5. SİSTEM (COPV → regülatör → çek valf → tanklar → RCS) ═══ */
export const SIS = Object.freeze({
  Vcopv: { v: 0.075, tur: 'türetim', not: 'kurCOPV varsayılan geometrisinden ≈ 0,075 m³ (iç hacim ≈ 0,08 m³ eksi cidar)' },
  p0: { v: 31e6, tur: 'varsayım', not: 'COPV dolum basıncı (Pa)' },
  nCopv: { v: 1.3, tur: 'varsayım', not: 'COPV boşalma politropik üssü (yasa.mjs ile aynı)' },
  T: { v: 293, tur: 'varsayım', not: 'COPV başlangıç sıcaklığı' },
  pReg: { v: REGULATOR.pAyar, tur: 'varsayım', not: 'regülatör çıkış (ayar) basıncı: yasa.mjs REGULATOR.pAyar = 2,5 MPa' },
  Rtank: { v: 0.25, tur: 'varsayım', not: 'yakıt ve oksitleyici tankı iç yarıçapı (m)' },
  qMax: { v: 0.55, tur: 'gösterim', not: 'animasyonda sıvının boşalan oranı (döngü sonu)' },
  B: { v: 4, tur: 'varsayım', not: 'ilk ullage = hacim/4' },
});
/** u ∈ [0,1] döngü evresi → boşalan oran. */
export const sistemQ = (u) => SIS.qMax.v * yumusak(0.05, 0.95, u);
export function sistemDurumu(q) {
  const R = SIS.Rtank.v, Vt = kureHacmi(R), Vg0 = Vt / SIS.B.v, Vg = Vg0 + q * (Vt - Vg0);
  const Rhe = HELYUM.R, m0 = SIS.p0.v * SIS.Vcopv.v / (Rhe * SIS.T.v);
  const mTank0 = 2 * SIS.pReg.v * Vg0 / (Rhe * SIS.T.v), mTank = 2 * SIS.pReg.v * Vg / (Rhe * SIS.T.v);
  const mCopv = m0 - (mTank - mTank0);
  const pCopv = SIS.p0.v * (mCopv / m0) ** SIS.nCopv.v;
  const pReg = Math.min(SIS.pReg.v, pCopv * 0.9);
  return { q, Vt, Vg0, Vg, m0, mTank0, mTank, mCopv, pCopv, pReg, mHeKullan: mTank - mTank0, mYak: YOGUNLUK.MMH * q * (Vt - Vg0), mOks: YOGUNLUK.NTO * q * (Vt - Vg0) };
}
export { HELYUM, RU };
