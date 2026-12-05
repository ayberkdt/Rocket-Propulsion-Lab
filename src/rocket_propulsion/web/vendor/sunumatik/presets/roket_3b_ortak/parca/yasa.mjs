/* yasa.mjs — parça kütüphanesinin SAF yasaları (THREE yok, DOM yok; Node'da doğrudan sınanır) (2026-12-04).
 *
 * Parçaların ayarla(durum) girdilerini fiziksel bir nedenle üreten küçük modeller. Her sayı etiketli:
 *   'kaynak'  alıntılanmış veri       'türetim'  korunum/geometriden kapalı biçim
 *   'varsayım' model girdisi (gerçek bir donanımın verisi DEĞİL)     'gösterim' görsel anlatım için seçilmiş
 *
 *   küresel vana açık alanı  bilye döndükçe bilye deliği ile yuva deliğinin AÇISAL örtüşmesi: iki eşit dairenin
 *                            kesişim alanı (yarıçap α = asin(a/Rb), merkezler arası θ). θ = 2α'da kapanır. — türetim
 *                            (düzlem yaklaşımı; gerçek vanada karakteristik üretici eğrisidir)
 *   kelebek vana             izdüşüm açıklığı A/A0 = 1 − cos θ (θ: tam kapalıdan dönme) — türetim (disk kalınlığı yok)
 *   gaz deliği debisi        sıkışabilir izantropik delik akışı; p2/p1 ≤ kritik oranda boğulur — türetim (Sutton & Biblarz §3)
 *   regülatör                yaylı, dengeli popetli basınç düşürücü: kuvvet dengesi + delik akışı (aşağıda) — türetim + varsayım
 *   çek valf                 açma basıncı Δp_c üstünde kaldırma ∝ (Δp − Δp_c), tam açıklık 3·Δp_c'de — gösterim
 *   başlatma dizisi          GG / kademeli / genleştirici motor başlatma sırası; zamanlar GÖSTERİM, sıra genel anlatım
 *                            (birincil kaynakta bu oturumda okunmadı). TEA-TEB yeşili ignition-model.mjs'ten (kaynaklı).
 *
 * Helyum: M = 4,002602 g/mol (IUPAC standart atom ağırlığı), γ = 5/3 (tek atomlu ideal gaz) — genel sabitler, bu oturumda
 * belgeden okunmadı. Ru = 8,314462618 J/(mol·K) (CODATA 2018 tam değer). */
import { yesilPay, ignitorFlasi } from '../../craft_blocks/ignition-model.mjs';

export const RU = 8.314462618, D2R = Math.PI / 180;
export const HELYUM = Object.freeze({ M: 4.002602e-3, gamma: 5 / 3, R: RU / 4.002602e-3 });
const kel = (x, a, b) => Math.min(b, Math.max(a, x));
export const yumusak = (a, b, x) => { const t = kel((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };

/* ── vana açıklık yasaları ── */
/** İki eşit dairenin kesişim alanı / daire alanı. r yarıçap, d merkezler arası. */
export function daireOrtusme(r, d) {
  if (d >= 2 * r) return 0; if (d <= 0) return 1;
  const A = 2 * r * r * Math.acos(d / (2 * r)) - (d / 2) * Math.sqrt(4 * r * r - d * d);
  return A / (Math.PI * r * r);
}
/** Küresel vana: acik ∈ [0,1] (1 = tam açık, bilye 0°; 0 = 90° döndü). aOran = delik yarıçapı / bilye yarıçapı. */
export function kureselAlan(acik, aOran = 0.5 / 0.75) {
  const alfa = Math.asin(kel(aOran, 0, 0.999)), teta = (1 - kel(acik, 0, 1)) * Math.PI / 2;
  return daireOrtusme(alfa, teta);
}
/** Küresel vananın kapandığı dönme (rad) = 2α. */
export const kureselKapanma = (aOran = 0.5 / 0.75) => 2 * Math.asin(aOran);
/** Kelebek vana: acik ∈ [0,1] (1 = disk akışa paralel). */
export const kelebekAlan = (acik) => 1 - Math.cos(kel(acik, 0, 1) * Math.PI / 2);
/** Sıvı delik debisi ṁ = Cd A √(2ρΔp). */
export const siviDebi = (Cd, A, rho, dp) => Cd * A * Math.sqrt(2 * rho * Math.max(0, dp));

/** Sıkışabilir gaz delik debisi (kg/s). p1 giriş toplam, p2 çıkış statik (Pa). */
export function gazDebisi({ Cd = 0.8, A, p1, p2, T = 250, gamma = HELYUM.gamma, R = HELYUM.R }) {
  if (!(A > 0) || !(p1 > p2)) return 0;
  const g = gamma, kr = (2 / (g + 1)) ** (g / (g - 1)), oran = Math.max(p2 / p1, kr);
  const psi = Math.sqrt((2 * g / (g - 1)) * (oran ** (2 / g) - oran ** ((g + 1) / g)));
  return Cd * A * p1 * psi / Math.sqrt(R * T);
}
export const kritikOran = (g = HELYUM.gamma) => (2 / (g + 1)) ** (g / (g - 1));

/* ── basınç regülatörü (yaylı, dengeli popet) ──
 * Kuvvet dengesi (açma yönü +):  k_m(δ0 − x) − k_r(δr + x) − p2·A_d − (p1 − p2)·A_n = 0
 *   → p2 = [F0 − (k_m + k_r)·x − p1·A_n] / (A_d − A_n),   F0 = k_m δ0 − k_r δr
 * Popet perde alanı A = π d_s x (en çok yuva alanı). Talep debisi ṁ verilince x, ṁ(x, p2(x)) = ṁ'den ikiye bölmeyle
 * bulunur (ṁ x'le tekdüze artar). p1 düştükçe −p1·A_n terimi küçülür (çıkış YÜKSELİR: besleme etkisi), x büyür (çıkış
 * DÜŞER: yay sarkması); dengeli popette A_n küçüktür ve iki etki birbirini kısmen götürür. x en çoğa dayanınca
 * regülatör "düşer": çıkış basıncı talebi karşılayamaz. Bütün boyutlar VARSAYIM (temsilî helyum regülatörü). */
export const REGULATOR = Object.freeze({
  dYuva: 6e-3, dDiyafram: 30e-3, dengesizlik: 0.05,    // yuva çapı, diyafram etkin çapı, popet dengesiz alan kesri — varsayım
  km: 5.0e4, kr: 2.0e3,                                 // ana yay, popet dönüş yayı (N/m) — varsayım
  pAyar: 2.5e6, pTasarim: 30e6,                         // ayar basıncı tasarım giriş basıncında — varsayım
  mTalep: 0.04, T: 250, Cd: 0.8,                        // helyum talebi (kg/s), giriş sıcaklığı (K), Cd — varsayım
  bant: 0.03,                                           // düzenleme bandı ±%3 — varsayım (denetim ölçütü)
});
export function regulatorSabitleri(R = REGULATOR) {
  const As = Math.PI * R.dYuva ** 2 / 4, Ad = Math.PI * R.dDiyafram ** 2 / 4, An = R.dengesizlik * As;
  const xMax = R.dYuva / 4;                             // perde alanı = yuva alanı (π d x = π d²/4)
  const xT = regulatorAciklik(R.pTasarim, R.pAyar, R, { As, Ad, An, xMax, F0: 0 }, true);
  const F0 = R.pAyar * (Ad - An) + (R.km + R.kr) * xT + R.pTasarim * An;
  return { As, Ad, An, xMax, F0, xTasarim: xT, onYuk: F0 / R.km };
}
/* yardımcı: verilen p2 için gereken açıklık (yalnız akış denklemi) */
function regulatorAciklik(p1, p2, R, S, yalnizAkis) {
  if (!yalnizAkis) return null;
  const birim = gazDebisi({ Cd: R.Cd, A: Math.PI * R.dYuva * 1, p1, p2, T: R.T });
  return R.mTalep / birim;
}
/** Çalışma noktası: p1 (Pa) → { x, p2, debi, dustu, oranX }. */
export function regulatorDenge(p1, R = REGULATOR, S = regulatorSabitleri(R)) {
  const p2x = (x) => Math.max(0, (S.F0 - (R.km + R.kr) * x - p1 * S.An) / (S.Ad - S.An));
  const debi = (x) => gazDebisi({ Cd: R.Cd, A: Math.PI * R.dYuva * x, p1, p2: p2x(x), T: R.T });
  if (debi(S.xMax) < R.mTalep) {
    /* düştü: popet tam açık; çıkış basıncı akış denkleminden (talep ṁ'yi geçiren p2) — ikiye bölme */
    const A = Math.PI * R.dYuva * S.xMax; let a = 0, b = p1;
    for (let i = 0; i < 100; i++) { const m = 0.5 * (a + b); if (gazDebisi({ Cd: R.Cd, A, p1, p2: m, T: R.T }) > R.mTalep) a = m; else b = m; }
    const p2 = Math.min(0.5 * (a + b), p2x(S.xMax));
    return { x: S.xMax, p2, debi: gazDebisi({ Cd: R.Cd, A, p1, p2, T: R.T }), dustu: true, oranX: 1, bogulmus: p2 / p1 <= kritikOran() };
  }
  let a = 0, b = S.xMax;
  for (let i = 0; i < 100; i++) { const m = 0.5 * (a + b); if (debi(m) < R.mTalep) a = m; else b = m; }
  const x = 0.5 * (a + b), p2 = p2x(x);
  return { x, p2, debi: debi(x), dustu: false, oranX: x / S.xMax, bogulmus: p2 / p1 <= kritikOran() };
}
/** TERS: ölçülen çıkış basıncından giriş basıncını bul. p2(p1) yalnız 11–30 MPa arasında tekdüze (azalan); altında besleme etkisi ile sarkma yer değiştirir ve tepe ≈ 10 MPa civarındadır. */
export function regulatorTers(p2Hedef, R = REGULATOR, S = regulatorSabitleri(R), [lo, hi] = [11e6, 30e6]) {
  const f = (p1) => regulatorDenge(p1, R, S).p2 - p2Hedef;
  let a = lo, b = hi, fa = f(a);
  for (let i = 0; i < 100; i++) { const m = 0.5 * (a + b), fm = f(m); if (Math.sign(fm) === Math.sign(fa)) { a = m; fa = fm; } else b = m; }
  return 0.5 * (a + b);
}
/* COPV boşalması (politropik): p = p0 (m/m0)^n, m0 = p0 V/(R T). Hacim, n, p0 — varsayım. */
export const COPV = Object.freeze({ V: 0.1, p0: 30e6, n: 1.3, pSon: 5e6 });
export function copvBasinci(tGercek, C = COPV, R = REGULATOR) {
  const m0 = C.p0 * C.V / (HELYUM.R * R.T), m = Math.max(1e-6, m0 - R.mTalep * tGercek);
  return { p: C.p0 * (m / m0) ** C.n, m, m0 };
}
/** p_son'a inene kadar geçen gerçek süre (s). */
export function copvSuresi(C = COPV, R = REGULATOR) {
  const m0 = C.p0 * C.V / (HELYUM.R * R.T); return m0 * (1 - (C.pSon / C.p0) ** (1 / C.n)) / R.mTalep;
}

/* ── çek valf ── */
export const CEK_VALF = Object.freeze({ pAcma: 35e3 });   // açma basıncı (≈ 5 psi) — varsayım
export const cekValfKalkma = (dp, C = CEK_VALF) => kel((dp - C.pAcma) / (2 * C.pAcma), 0, 1);

/* ── motor başlatma dizileri ── zaman (s), bas/son: rampa; son yoksa anlık olay. GÖSTERİM zamanları. */
export const BASLATMA = Object.freeze({
  gg: [
    { anahtar: 'arindirma', ad: 'Helyum arındırması', bas: 0.0, son: 1.2 },
    { anahtar: 'mov', ad: 'Ana oksitleyici vanası açılır (LOX öncülüğü)', bas: 1.2, son: 1.8 },
    { anahtar: 'ggv', ad: 'Gaz jeneratörü vanaları açılır', bas: 2.0, son: 2.3 },
    { anahtar: 'ggAtes', ad: 'GG ateşlenir (TEA-TEB)', bas: 2.3 },
    { anahtar: 'tp', ad: 'Turbopompa hızlanır', bas: 2.4, son: 4.6 },
    { anahtar: 'mfv', ad: 'Ana yakıt vanası açılır', bas: 3.0, son: 3.5 },
    { anahtar: 'odaAtes', ad: 'Yanma odası ateşlenir (TEA-TEB)', bas: 3.4 },
    { anahtar: 'pc', ad: 'Oda basıncı yükselir', bas: 3.5, son: 5.0 },
    { anahtar: 'ana', ad: 'Ana kademe', bas: 5.0 },
  ],
  kademeli: [
    { anahtar: 'arindirma', ad: 'Azot/helyum arındırması', bas: 0.0, son: 1.2 },
    { anahtar: 'ggv', ad: 'Ön yakıcı oksitleyici vanası açılır', bas: 1.2, son: 1.7 },
    { anahtar: 'ggAtes', ad: 'Ön yakıcı ateşlenir (hipergolik başlatıcı)', bas: 1.9 },
    { anahtar: 'tp', ad: 'Turbopompa hızlanır', bas: 2.0, son: 4.4 },
    { anahtar: 'mov', ad: 'Sıcak gaz ana enjektöre akar', bas: 2.2, son: 3.0 },
    { anahtar: 'mfv', ad: 'Ana yakıt vanası açılır', bas: 2.8, son: 3.3 },
    { anahtar: 'odaAtes', ad: 'Yanma odası ateşlenir', bas: 3.2 },
    { anahtar: 'pc', ad: 'Oda basıncı yükselir', bas: 3.3, son: 4.9 },
    { anahtar: 'ana', ad: 'Ana kademe', bas: 4.9 },
  ],
  genlestirici: [
    { anahtar: 'arindirma', ad: 'Helyum arındırması ve soğutma', bas: 0.0, son: 1.4 },
    { anahtar: 'mfv', ad: 'Yakıt vanası açılır: ceket ısısı türbini döndürür', bas: 1.4, son: 2.0 },
    { anahtar: 'tp', ad: 'Turbopompa yavaşça hızlanır (önyükleme)', bas: 1.8, son: 5.0 },
    { anahtar: 'mov', ad: 'Oksitleyici vanası açılır', bas: 2.4, son: 3.0 },
    { anahtar: 'odaAtes', ad: 'Kıvılcımlı meşale ateşler', bas: 2.8 },
    { anahtar: 'pc', ad: 'Oda basıncı yükselir', bas: 3.0, son: 5.2 },
    { anahtar: 'ana', ad: 'Ana kademe', bas: 5.2 },
  ],
});
/** Dizinin t anındaki durumu (saf). cevrim: 'gg' | 'kademeli' | 'genlestirici'. */
export function baslatmaDurumu(t, cevrim = 'gg') {
  const D = BASLATMA[cevrim] ?? BASLATMA.gg, s = { t, cevrim, faz: 'Hazır', fazAnahtar: 'hazir', olaylar: [] };
  for (const o of D) {
    const k = o.son != null ? yumusak(o.bas, o.son, t) : t >= o.bas ? 1 : 0;
    s[o.anahtar] = k;
    if (t >= o.bas) { s.faz = o.ad; s.fazAnahtar = o.anahtar; }
    s.olaylar.push({ ...o, oran: k, basladi: t >= o.bas, bitti: o.son != null ? t >= o.son : t >= o.bas });
  }
  const ev = Object.fromEntries(D.map(o => [o.anahtar, o]));
  s.arindirma = ev.arindirma ? (t >= ev.arindirma.bas && t < ev.arindirma.son + 0.4 ? 1 - yumusak(ev.arindirma.son - 0.2, ev.arindirma.son + 0.4, t) : 0) : 0;
  s.igGG = ev.ggAtes ? t - ev.ggAtes.bas : -1;
  s.igOda = ev.odaAtes ? t - ev.odaAtes.bas : -1;
  s.yesilGG = cevrim === 'gg' ? yesilPay(s.igGG, 'tea-teb') : 0;
  s.yesilOda = cevrim === 'gg' ? yesilPay(s.igOda, 'tea-teb') : 0;
  s.flasOda = ignitorFlasi(s.igOda);
  s.gg = ev.ggAtes ? yumusak(0, 0.5, s.igGG) * (s.ggv ?? 1) : (s.mfv ?? 0) * 0.6;   // GG alevi (genleştiricide türbin girişi ısıl akış)
  s.devir = s.tp ?? 0;
  s.oda = s.pc ?? 0;
  s.ggv = s.ggv ?? 0; s.mov = s.mov ?? 0; s.mfv = s.mfv ?? 0;
  return s;
}
/** Dizi olay zamanları (denetim: sıra ve tekdüzelik). */
export const baslatmaZamanlari = (cevrim = 'gg') => (BASLATMA[cevrim] ?? BASLATMA.gg).map(o => [o.anahtar, o.bas, o.son ?? o.bas]);
/** Rampa (yumuşak adım) altındaki alan: ∫_a^t s(u) du — mil açısı için kapalı biçim (belirleyici). */
export function rampaIntegrali(a, b, t) {
  if (t <= a) return 0; const L = b - a;
  if (t >= b) return L / 2 + (t - b);
  const x = (t - a) / L; return L * (x ** 3 - x ** 4 / 2);
}
/** Turbopompa mil açısı (rad): ω_görsel·∫devir dt. Görsel devir gerçek devirden yavaştır (gösterim). */
export function milAcisi(t, cevrim = 'gg', omegaGorsel = 18) {
  const tp = (BASLATMA[cevrim] ?? BASLATMA.gg).find(o => o.anahtar === 'tp');
  return omegaGorsel * rampaIntegrali(tp.bas, tp.son, t);
}
