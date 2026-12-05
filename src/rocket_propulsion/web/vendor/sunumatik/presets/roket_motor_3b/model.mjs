/* model.mjs — roket_motor_3b SAF modeli (THREE yok, DOM yok; denetim.mjs Node'da aynı dosyayı sınar). 2026-12-05.
 * Sayfadaki her canlı sayı buradan gelir. Her veri { v, tur, k, not } taşır (roket_arac_3b/arac-veri.mjs kalıbı):
 *   'kaynak'      k kaynağından okundu (erişim ERISIM)        'türetilmiş'  kaynaklı sayılardan hesaplandı (not: nasıl)
 *   'varsayım'    kaynakta yok, model girdisi                 'gösterim'    görsel oran / yerleşim
 * Kaynaklar KAYNAKLAR tablosunda; hepsi 2026-12-05'te okundu. Okunan kaynaklarda bulunmayan değer uydurulmadı.
 *   itki katsayısı, Rao konturu      ../roket_motor_ortak/fizik.mjs (Sutton; Seitzman)
 *   çevrim güç dengesi               ../roket_motor_ortak/cevrim.mjs (RPL cycles.py genellemesi) + ggCoz (aynı GG bağıntısı, Merlin verisiyle)
 *   soğutma (Bartz, kanal, film …)   ./sogutma-model.mjs (eski roket_motor_sogutma modelinin birebir kopyası)
 * Sınırlar: tek γ = 1,2 (kerolox ve metalox için ortak varsayım); itki katsayısı ideal (verim kaybı yok). */
import { itkiKatsayisi, G0, turbinIsi, pompaIsi } from '../roket_motor_ortak/fizik.mjs';
import { cevrimCoz, CEVRIMLER, MOTORLAR, YOGUNLUK } from '../roket_motor_ortak/cevrim.mjs';
import * as SG from './sogutma-model.mjs';
import { ondalik } from '../roket_motor_ortak/renk.mjs';
/** binlik ayırıcı dar boşluk (sayfadaki "2 256 kN" yazımıyla aynı), ondalık işareti sayfa diline göre */
const binlik = (v) => String(Math.round(v)).replace(/\B(?=(\d{3})+(?!\d))/g, ' ');

export { SG, CEVRIMLER, MOTORLAR };
export const ERISIM = '2026-12-05';
export const PA_DENIZ = 101325;
export const GAMA = 1.2;   // varsayım: kerolox ve metalox çekirdek gazı için ortak özgül ısı oranı

export const KAYNAKLAR = Object.freeze({
  W_MERLIN: { ad: 'Wikipedia, "Merlin (rocket engine family)"', url: 'https://en.wikipedia.org/wiki/Merlin_(rocket_engine_family)' },
  W_RAPTOR: { ad: 'Wikipedia, "SpaceX Raptor"', url: 'https://en.wikipedia.org/wiki/SpaceX_Raptor' },
  EA_RAPTOR: { ad: 'Everyday Astronaut, "Raptor 1 vs Raptor 2: What did SpaceX change?" (14.07.2022)', url: 'https://everydayastronaut.com/spacex-raptor-engine-comparison/' },
  TT_300: { ad: 'Tech Times, "SpaceX Raptor 2 engine operates at 300 bar main chamber pressure" (03.01.2022, Musk paylaşımı)', url: 'https://www.techtimes.com/articles/269999/20220103/spacex-raptor-2-engine-operates-300-bar-main-pressure-chamber.htm' },
  W_RS25: { ad: 'Wikipedia, "RS-25"', url: 'https://en.wikipedia.org/wiki/RS-25' },
  CEVRIM: { ad: 'sunumatik roket_motor_ortak/cevrim.mjs (motor verisi Wikipedia, erişim 2026-11-13)', url: '../roket_motor_ortak/cevrim.mjs' },
});
const K = (v, k, not = '') => Object.freeze({ v, tur: 'kaynak', k, not });
const T = (v, not) => Object.freeze({ v, tur: 'türetilmiş', not });
const V = (v, not) => Object.freeze({ v, tur: 'varsayım', not });
const G = (v, not) => Object.freeze({ v, tur: 'gösterim', not });

/* ── itki: ideal CF ile F = CF·pc·At ── */
export const itki = ({ eps, pc, rt, pa = PA_DENIZ, g = GAMA }) => itkiKatsayisi(g, eps, pc, pa).CF * pc * Math.PI * rt * rt;
/** Çıkış yarıçapı re sabitken deniz seviyesi itkisini veren alan oranı (ikiye bölme; F(ε) ε'da azalır). */
export function epsCoz({ F, pc, re, pa = PA_DENIZ, g = GAMA }) {
  const f = (e) => itki({ eps: e, pc, rt: re / Math.sqrt(e), pa, g }) - F;
  let a = 2, b = 300;
  for (let i = 0; i < 200; i++) { const m = 0.5 * (a + b); if (f(m) > 0) a = m; else b = m; }
  return 0.5 * (a + b);
}

/* ── MERLIN 1D ──
 * Deniz seviyesi çıkış çapı 0,92 m ve MVac çapı 3,3 m, ε 165 kaynaklı. Boğaz yarıçapı MVac çifti (De, ε) üstünden türetilir:
 * iki motor aynı itki odasını paylaşır (varsayım). Bu boğazla deniz seviyesi ε = (0,46/rt)² ≈ 12,9 çıkar; kaynaktaki
 * "16" 2011 hedefidir ve 0,92 m çapla birlikte 9,7 MPa'da 845 kN'u veremez (denetim.mjs bu çelişkiyi ölçer). */
const rtM = 3.3 / 2 / Math.sqrt(165);
export const MERLIN = Object.freeze({
  ad: 'Merlin 1D', cevrim: 'Gaz jeneratörlü açık çevrim', itkiCifti: 'LOX / RP-1',
  Fdeniz: K(845e3, 'W_MERLIN', '845 kN'), Fvak: K(981e3, 'W_MERLIN', '981 kN'), pc: K(9.7e6, 'W_MERLIN', '9,7 MPa'),
  IspDeniz: K(282, 'W_MERLIN', '282 s'), IspVak: K(311, 'W_MERLIN', 'bilgi kutusu 311 s'), kutle: K(470, 'W_MERLIN', '470 kg'), TW: K(184, 'W_MERLIN', '184'),
  De: K(0.92, 'W_MERLIN', 'deniz seviyesi lülesi 0,92 m'), rt: T(rtM, 'MVac De = 3,3 m ve ε = 165\'ten: rt = (De/2)/√ε'),
  eps: T((0.46 / rtM) ** 2, 'ε = (0,46 / rt)²'), eps2011: K(16, 'W_MERLIN', '2011 hedefi 16 (1C: 14,5)'),
  ec: V(3, 'daralma oranı Ac/At, okunan kaynaklarda yok'), MR: V(2.36, 'O/F; kaynak "boru boyutlandırmasıyla ayarlanır" der, değer vermez'),
  boy1C: K(2.92, 'W_MERLIN', 'Merlin 1C boyu 2,92 m (1D boyu kaynakta yok)'),
  gimbalDer: K(5, 'EA_RAPTOR', 'Merlin ±5° (Raptor ile karşılaştırma)'), kisma: K(0.40, 'W_MERLIN', '2013 sonrası ≈ %40'),
  sogutma: K('rejeneratif (RP-1)', 'W_MERLIN', '1C: oda ve lüle kerosenle rejeneratif soğutulur, 45 kg/s, 10 MW'),
  enjektor: K('pintle', 'W_MERLIN', 'Apollo LM iniş motoru ailesinden pintle'), turbopompa: K('tek mil, çift çark', 'W_MERLIN', 'single-shaft, dual-impeller'),
});
export const MVAC = Object.freeze({
  ad: 'Merlin 1D Vacuum', De: K(3.3, 'W_MERLIN', '3,3 m'), eps: K(165, 'W_MERLIN', '165:1'), Isp: K(348, 'W_MERLIN', '348 s'), F: K(981e3, 'W_MERLIN', '981 kN (2020)'),
  uzanti: K('niyobyum alaşımı, ışınımla soğutulur', 'W_MERLIN', 'Merlin Vacuum (1C) için yazılı; 1D\'de aynı yapı varsayılır'),
  epsReg: V(12.9, 'rejeneratif bölüm deniz seviyesi lülesinin sonuna kadar: uzantı ε ≈ 12,9\'da başlar (gösterim)'),
});

/* ── RAPTOR 2 ──
 * Çıkış çapı okunan kaynaklarda yok: 1,3 m motor zarfı içinde 1,26 m varsayıldı. ε, 30 MPa'da 2 256 kN veren değer olarak
 * çözülür (türetilmiş). Kaynaktaki ε = 34,34 ailenin 2019 değeridir; EA "Raptor 2'de boğaz büyütüldü, alan oranı düştü" der. */
const reR = 0.63, epsR = epsCoz({ F: 2256e3, pc: 30e6, re: reR });
export const RAPTOR = Object.freeze({
  ad: 'Raptor 2', cevrim: 'Tam akışlı kademeli yanma (FFSC)', itkiCifti: 'LOX / CH₄',
  Fdeniz: K(2256e3, 'W_RAPTOR', '230 tf (2 256 kN)'), Fvak: K(2530e3, 'W_RAPTOR', '258 tf (vakum)'), pc: K(30e6, 'TT_300', '300 bar (Musk, 2022; EA aynı)'),
  IspDeniz: K(347, 'W_RAPTOR', 'sürüm tablosu "Specific impulse (s)" sütunu: deniz / vakum belirtilmemiş; EA deniz seviyesi 327 s (çelişki)'), kutle: K(1630, 'W_RAPTOR', '1 630 kg'), TW: K(141.1, 'W_RAPTOR', '141,1'),
  D: K(1.3, 'W_RAPTOR', 'çap 1,3 m (aile)'), L: K(3.1, 'W_RAPTOR', 'boy 3,1 m (aile)'), MR: K(3.6, 'W_RAPTOR', '3,6:1'),
  eps2019: K(34.34, 'W_RAPTOR', '34,34 (2019 booster)'), re: V(reR, 'çıkış yarıçapı: 1,26 m çap, 1,3 m zarf içinde'),
  eps: T(epsR, '30 MPa ve re = 0,63 m ile 2 256 kN veren ε (ideal CF, γ = 1,2)'), rt: T(reR / Math.sqrt(epsR), 'rt = re/√ε'),
  ec: V(3, 'daralma oranı, kaynak yok'), gimbalDer: K(15, 'EA_RAPTOR', '±15°'),
  ateslem: K('kıvılcım', 'W_RAPTOR', 'TEA-TEB yerine kıvılcımlı ateşleme'), r1Fark: K('flanşlar kaynağa çevrildi, vanalar plakalarda birleşti, sensörler azaldı', 'EA_RAPTOR', 'Raptor 1 → 2'),
  malzeme: K('SX500, bakır, alüminyum ve çelik alaşımları', 'EA_RAPTOR', ''),
});

/* ── RS-25 (karşılaştırma) ── */
export const RS25 = Object.freeze({
  ad: 'RS-25', cevrim: 'Kademeli yanma (yakıtça zengin)', itkiCifti: 'LOX / LH₂',
  Fdeniz: K(1860e3, 'W_RS25', '1 860 kN'), Fvak: K(2279e3, 'W_RS25', '2 279 kN'), pc: K(20.64e6, 'W_RS25', '20,64 MPa'),
  IspDeniz: K(366, 'W_RS25', '366 s'), IspVak: K(452.3, 'W_RS25', '452,3 s'), kutle: K(3177, 'W_RS25', '3 177 kg (metin ≈ 3,5 t)'), TW: K(73.1, 'W_RS25', '73,1 (vakum itkisiyle)'),
  L: K(4.3, 'W_RS25', '4,3 m'), D: K(2.4, 'W_RS25', '2,4 m'), Dt: K(0.26, 'W_RS25', 'boğaz 10,3 in'), De: K(2.30, 'W_RS25', 'çıkış 90,7 in'),
  eps: T((2.30 / 0.26) ** 2, '(De/Dt)²; bilgi kutusu 78, lüle bölümü ≈ 69'), kanal: K(390, 'W_RS25', 'astarda yaklaşık 390 kanal (NARloy-Z)'),
  gimbalDer: K(12.5, 'EA_RAPTOR', '±12,5°'),
});
export const MOTOR_TABLO = [MERLIN, RAPTOR, RS25];

/* Türetilmiş tutarlılık sayıları (denetim ve panel): */
export function tutarlilik() {
  const m = MERLIN, r = RAPTOR;
  const Fm = itki({ eps: m.eps.v, pc: m.pc.v, rt: m.rt.v });                     // 9,7 MPa, türetilmiş geometri
  const Fm16 = itki({ eps: 16, pc: m.pc.v, rt: 0.46 / 4 });                       // kaynaktaki ε = 16 ile
  const pcIma = m.pc.v * m.Fdeniz.v / Fm;                                          // 845 kN için gereken oda basıncı (ideal CF)
  const Fr = itki({ eps: r.eps.v, pc: r.pc.v, rt: r.rt.v });
  const Fr34 = itki({ eps: r.eps2019.v, pc: r.pc.v, rt: r.re.v / Math.sqrt(r.eps2019.v) });
  return { Fm, Fm16, pcIma, Fr, Fr34, twM: m.Fdeniz.v / (m.kutle.v * G0), twR: r.Fdeniz.v / (r.kutle.v * G0), twRS: RS25.Fvak.v / (RS25.kutle.v * G0) };
}

/* ── ÇEVRİMLER ──
 * cevrimCoz'un GG dalı örnek motoru F-1'e bağlar. ggCoz aynı bağıntıyı (pompa özgül işi s = Δp/(ρηp), türbin işi
 * w = ηt cp T0 (1 − PR^(−(γ−1)/γ)), g = P0/(w − s_gg), türbin gazı atılır) verilen motorla çözer; denetim F-1 ile
 * cevrimCoz('gg') sonucuna eşitliğini sınar. */
export const MERLIN_GG = Object.freeze({ ad: 'Merlin 1D', cevrim: 'gg', oks: 'LOX', yak: 'RP-1', pc: 9.7e6, Fvak: 981e3, IspVak: 311, MR: 2.36,
  kaynak: 'Wikipedia "Merlin (rocket engine family)"', not: 'O/F 2,36 varsayım; F ve Isp vakum değerleri (cevrimCoz ile aynı kural).' });
export function ggCoz(M, ust = {}) {
  const v = { ...CEVRIMLER.gg.v, ...ust }, pc = M.pc, MR = M.MR;
  const F = M.Fvak, Isp = M.IspVak, m = F / (Isp * G0), mO = m * MR / (1 + MR), mF = m / (1 + MR);
  const rO = YOGUNLUK[M.oks], rF = YOGUNLUK[M.yak], pInj = pc * (1 + v.fInj);
  const s = { anahtar: 'gg', ad: CEVRIMLER.gg.ad, aile: 'gg', motor: M, v, pc, MR, F, Isp, m, mO, mF, rO, rF, pompalar: [], turbinler: [], uyari: [], uygulanabilir: true,
    etiket: { pc: 'kaynak', MR: 'varsayim', F: 'kaynak', Isp: 'kaynak' } };
  const pdO = pInj + v.fHat * pc, pdF = pInj + (v.fSog + v.fHat) * pc;
  const sO = pompaIsi({ dp: pdO - v.pIn, rho: rO, etaP: v.etaP }), sF = pompaIsi({ dp: pdF - v.pIn, rho: rF, etaP: v.etaP });
  const P0 = mO * sO + mF * sF, sGG = (v.MRgg * sO + sF) / (1 + v.MRgg);
  const w = turbinIsi({ etaT: v.etaT, cp: v.cp, T0: v.T0, gamma: v.gamma, PR: v.PR });
  if (w <= sGG) { s.uygulanabilir = false; s.uyari.push('Türbin özgül işi pompa özgül işinden küçük: GG akışı sonsuza gider.'); }
  const g = P0 / (w - sGG), gO = g * v.MRgg / (1 + v.MRgg), gF = g / (1 + v.MRgg);
  const pompa = (ad, akis, pGir, pCik, rho) => { const dp = Math.max(0, pCik - pGir), P = akis * pompaIsi({ dp, rho, etaP: v.etaP }); s.pompalar.push({ ad, akis, pGir, pCik, dp, P }); return P; };
  pompa('Oksitleyici pompası', mO + gO, v.pIn, pdO, rO); pompa('Yakıt pompası', mF + gF, v.pIn, pdF, rF);
  s.turbinler.push({ ad: 'GG türbini', akis: g, w, P: g * w, PR: v.PR, T0: v.T0, pGir: pdF / (1 + v.fInj), pCik: pdF / (1 + v.fInj) / v.PR, atilir: true });
  s.ggKesri = g / (m + g);
  s.merdiven = { oks: [['Pompa girişi', v.pIn], ['Pompa çıkışı', pdO], ['Enjektör manifoldu', pInj], ['Oda', pc]].map(([ad, p]) => ({ ad, p })),
    yak: [['Pompa girişi', v.pIn], ['Pompa çıkışı', pdF], ['Ceket girişi', pInj + v.fSog * pc], ['Enjektör manifoldu', pInj], ['Oda', pc]].map(([ad, p]) => ({ ad, p })) };
  s.Ppompa = s.pompalar.reduce((a, p) => a + p.P, 0); s.Pturbin = s.turbinler.reduce((a, t) => a + t.P, 0);
  s.artik = (s.Pturbin - s.Ppompa) / Math.max(1, s.Ppompa); s.toplamDebi = m + g;
  s.pompaCikisMax = Math.max(...[...s.merdiven.oks, ...s.merdiven.yak].map(d => d.p));
  return s;
}
/** Raptor 2 FFSC: cevrimCoz('tam-akis') oda basıncı 30 MPa (kaynaklı) ile. */
export const raptorCevrim = (ust = {}) => cevrimCoz('tam-akis', { pcVars: RAPTOR.pc.v, ...ust });
export const merlinCevrim = (ust = {}) => ggCoz(MERLIN_GG, ust);

/* Bölüm 4 seçimi: beş aile, aile içinde tür (eski roket_motor_cevrimler gezintisiyle aynı kapsam). */
export const AILELER = Object.freeze([
  { anahtar: 'basinc', ad: 'Basınç beslemeli', turler: [{ id: 'basinc', ad: 'Basınç beslemeli', ornek: 'aestus' }] },
  { anahtar: 'elektrik', ad: 'Elektrikli pompa', turler: [{ id: 'elektrik', ad: 'Elektrikli pompa', ornek: 'rutherford' }] },
  { anahtar: 'gg', ad: 'Gaz jeneratörü', turler: [{ id: 'gg', ad: 'Merlin 1D', ornek: 'merlin' }, { id: 'gg', ad: 'F-1', ornek: 'f1' }] },
  { anahtar: 'genlestirici', ad: 'Genleştirici', turler: [{ id: 'genlestirici', ad: 'Kapalı', ornek: 'vinci' }, { id: 'bosaltma', ad: 'Boşaltmalı', ornek: 'le5b' }] },
  { anahtar: 'kademeli', ad: 'Kademeli yanma', turler: [{ id: 'kademeli-yakit', ad: 'Yakıtça zengin', ornek: 'rs25' }, { id: 'kademeli-oks', ad: 'Oksijence zengin', ornek: 'rd180' }, { id: 'tam-akis', ad: 'Tam akışlı', ornek: 'raptor2' }] },
]);
/** URL anahtarı (eski sayfanın ?cevrim= değerleri) → [aile indisi, tür indisi]. ornek: 'merlin' | 'f1' (yalnız gg). */
export function cevrimBul(anahtar, ornek = null) {
  for (let a = 0; a < AILELER.length; a++) {
    const t = AILELER[a].turler.findIndex(x => x.id === anahtar && (ornek == null || x.ornek === ornek));
    if (t >= 0) return [a, t];
  }
  return null;
}
/* kaydırıcı: çevrime göre tek değişken (eski sayfanın KAYDIR tablosu; 0–100 → değer) */
export const KAYDIR = Object.freeze({
  basinc: { ad: 'Enjektör Δp / pc', alt: 0.05, ust: 0.40, anahtar: 'fInj', bicim: 'yuzde' },
  elektrik: { ad: 'Yanma süresi', alt: 30, ust: 400, anahtar: 'tYanma', bicim: 's' },
  gg: { ad: 'Türbin giriş sıcaklığı', alt: 700, ust: 1300, anahtar: 'T0', bicim: 'K' },
  genlestirici: { ad: 'Ceket çıkış sıcaklığı', alt: 120, ust: 400, anahtar: 'T0', bicim: 'K' },
  bosaltma: { ad: 'Ceket çıkış sıcaklığı', alt: 120, ust: 400, anahtar: 'T0', bicim: 'K' },
  'kademeli-yakit': { ad: 'Türbin giriş sıcaklığı', alt: 650, ust: 1300, anahtar: 'T0', bicim: 'K' },
  'kademeli-oks': { ad: 'Türbin giriş sıcaklığı', alt: 600, ust: 1000, anahtar: 'T0', bicim: 'K' },
  'tam-akis': { ad: 'Ön yakıcı sıcaklık çarpanı', alt: 0.75, ust: 1.25, anahtar: 'kTam', bicim: 'x' },
});
export function kaydirVarsayilan(id) { const K2 = KAYDIR[id]; return K2.anahtar === 'kTam' ? 1 : CEVRIMLER[id].v[K2.anahtar]; }
/** Çevrimi çöz: id (CEVRIMLER anahtarı), ornek, kaydırıcı değeri (null → varsayılan). */
export function cevrimHesap(id, ornek = null, deger = null) {
  const K2 = KAYDIR[id], d = deger ?? kaydirVarsayilan(id);
  let ust;
  if (K2.anahtar === 'kTam') { const c = CEVRIMLER['tam-akis'].v; ust = { yakitTurbin: { ...c.yakitTurbin, T0: c.yakitTurbin.T0 * d }, oksTurbin: { ...c.oksTurbin, T0: c.oksTurbin.T0 * d } }; }
  else ust = { [K2.anahtar]: d };
  if (id === 'gg' && ornek === 'merlin') return ggCoz(MERLIN_GG, ust);
  if (id === 'tam-akis') return cevrimCoz('tam-akis', { pcVars: RAPTOR.pc.v, ...ust });
  return cevrimCoz(id, ust);
}

/* ── SOĞUTMA (bölüm 3) ── eski sayfanın altı odağı; kaydırıcı sınırları ve varsayılanları aynı (sogutma.mjs KD). */
export const YONTEMLER = Object.freeze(['rejeneratif', 'film', 'ablatif', 'isinim', 'transpirasyon', 'emici']);
export const YONTEM_AD = Object.freeze({ rejeneratif: 'Rejeneratif', film: 'Film', ablatif: 'Ablatif', isinim: 'Işınım', transpirasyon: 'Transpirasyon', emici: 'Isı emici' });
export const IST = SG.istasyonlar();
const XMM = IST.ist.map(s => s.x * 1e3);
export const X_ENJ = Math.ceil(XMM[0] / 5) * 5, X_CEKET = Math.floor(XMM[IST.iCeket] / 5) * 5;
/* [ad, en az, en çok, adım, varsayılan, birim, basamak] */
export const SOG_KD = Object.freeze({
  pc: ['Oda basıncı pc', 1, 30, 0.5, 5, 'MPa', 1], Tc: ['Yanma sıcaklığı Tc', 2800, 3700, 50, 3500, 'K', 0],
  N: ['Kanal sayısı N', 120, 400, 10, 240, '', 0], w: ['Kanal genişliği w', 0.8, 3, 0.1, 1.8, 'mm', 1], h: ['Kanal yüksekliği h', 1, 10, 0.5, 6, 'mm', 1], t: ['Astar kalınlığı t', 0.5, 3, 0.1, 1, 'mm', 1],
  x: ['Kesit konumu x', X_ENJ, X_CEKET, 5, 0, 'mm', 0], film: ['Film kesri (yakıtın)', 0, 30, 1, 10, '%', 0],
  pcu: ['Oda basıncı pc', 0.3, 5, 0.1, 1, 'MPa', 1], Qy: ['Etkin ablasyon ısısı Q*', 5, 30, 1, 12, 'MJ/kg', 0], rho: ['Astar yoğunluğu ρ', 1000, 2000, 50, 1450, 'kg/m³', 0], tb: ['Yanma süresi', 5, 120, 5, 30, 's', 0], Ty: ['Yüzey sıcaklığı', 1500, 2800, 50, 2000, 'K', 0],
  eps: ['Yayıcılık ε', 0.1, 0.95, 0.05, 0.8, '', 2], sinir: ['Etek malzeme sınırı', 1200, 2000, 50, 1600, 'K', 0], ea: ['Kesit alan oranı A/A*', 1, 40, 1, 20, '', 0],
  Th: ['Hedef duvar sıcaklığı', 600, 1400, 50, 900, 'K', 0],
});
export const SOG_SEC = Object.freeze({ mlz: ['Astar malzemesi', Object.fromEntries(Object.entries(SG.MALZEME).map(([k, m]) => [k, m.ad])), 'grcop'],
  sog: ['Soğutucu', Object.fromEntries(Object.entries(SG.SOGUTUCU).map(([k, m]) => [k, m.ad])), 'ch4'], bag: ['Soğutucu bağıntısı', { gn: 'Gnielinski', db: 'Dittus–Boelter' }, 'gn'] });
/* yöntem → [ana kaydırıcılar, ana seçimler, "daha fazla" kaydırıcıları, "daha fazla" seçimleri] (eski DUZEN) */
export const SOG_DUZEN = Object.freeze({
  rejeneratif: [['pc', 'N', 'w', 'h', 't'], ['mlz', 'sog'], ['Tc', 'x'], ['bag']], film: [['film', 'pc', 'x'], ['sog'], ['Tc'], []], ablatif: [['pcu', 'Qy', 'rho', 'tb', 'Ty'], [], ['Tc'], []],
  isinim: [['eps', 'pcu', 'sinir', 'ea'], [], ['Tc'], []], transpirasyon: [['Th', 'pc', 'x'], ['sog'], ['Tc'], []], emici: [['pc', 'x'], ['mlz'], ['Tc'], []],
});
export const sogVarsayilan = () => ({ ...Object.fromEntries(Object.entries(SOG_KD).map(([k, d]) => [k, d[4]])), ...Object.fromEntries(Object.entries(SOG_SEC).map(([k, d]) => [k, d[2]])) });
export const iYakin = (xmm, son = IST.iCeket) => { let b = 0; for (let i = 0; i <= son; i++) if (Math.abs(XMM[i] - xmm) < Math.abs(XMM[b] - xmm)) b = i; return b; };
const iAlan = (ea) => { let b = IST.iBogaz; for (let i = IST.iBogaz; i < IST.ist.length; i++) if (Math.abs(IST.ist[i].alanO - ea) < Math.abs(IST.ist[b].alanO - ea)) b = i; return b; };
const xs = (liste, f) => liste.map(s => [s.x, f(s)]);

/**
 * Seçili yöntemin bütün sonucu. d: kaydırıcı/seçim durumu (sogVarsayilan biçimi). Döner:
 *   { yontem, paneller: [{ yAd, birim, seriler: [{ ad, renkAd, pts: [[x, y]] }], yatay: [{ y, ad }] }], kesitX (m),
 *     duvar: [{ x, T }] (gaz yüzü sıcaklığı, 3B renk), kesit: { katmanlar }, sayilar: [[ad, değer, tür?]], tepe: { x, q } , uyari }
 */
export function sogutmaHesap(yontem, d) {
  const K0 = IST;
  if (yontem === 'rejeneratif' || yontem === 'film') {
    const film = yontem === 'film';
    const ort = { pc: d.pc * 1e6, Tc: d.Tc, N: d.N, w: d.w / 1e3, h: d.h / 1e3, t: d.t / 1e3, malzeme: d.mlz, sogutucu: d.sog, baginti: d.bag === 'db' ? 'dittus' : 'gnielinski', K: K0 };
    const Y = SG.yuruyus({ ...ort, filmKesir: film ? d.film / 100 : 0 }), Y0 = film ? SG.yuruyus({ ...ort, filmKesir: 0 }) : null;
    const i = iYakin(d.x), s = Y.ceket[i], c = Y.ceket, m = Y.malzeme;
    const paneller = film ? [
      { yAd: 'Isı akısı q', birim: 'MW/m²', seriler: [{ ad: 'filmsiz', renkAd: 'soluk', kesik: true, pts: xs(Y0.ceket, v => v.q / 1e6) }, { ad: 'filmli', renkAd: 'sicak', pts: xs(c, v => v.q / 1e6) }] },
      { yAd: 'Gaz yüzü sıcaklığı Twg', birim: 'K', seriler: [{ ad: 'filmsiz', renkAd: 'soluk', kesik: true, pts: xs(Y0.ceket, v => v.Twg) }, { ad: 'filmli', renkAd: 'sicak', pts: xs(c, v => v.Twg) }], yatay: [{ y: m.sinir, ad: 'sınır' }] },
    ] : [
      { yAd: 'Isı akısı q', birim: 'MW/m²', seriler: [{ ad: 'q', renkAd: 'sicak', pts: xs(c, v => v.q / 1e6) }] },
      { yAd: 'Sıcaklık', birim: 'K', seriler: [{ ad: 'Twg gaz', renkAd: 'sicak', pts: xs(c, v => v.Twg) }, { ad: 'Twc kanal', renkAd: 'yak', pts: xs(c, v => v.Twc) }, { ad: 'Tb soğutucu', renkAd: 'oks', pts: xs(c, v => v.Tb) }], yatay: [{ y: m.sinir, ad: 'sınır' }] },
    ];
    const sayilar = film ? [
      ['Film debisi', `${Y.mFilm.toFixed(2)} kg/s`], ['Boğazda film etkinliği η', Y.ceket[K0.iBogaz].eta.toFixed(2)], ['Tepe ısı akısı (filmsiz → filmli)', `${(Y0.qTepe / 1e6).toFixed(1)} → ${(Y.qTepe / 1e6).toFixed(1)} MW/m²`],
      ['Tepe Twg (filmsiz → filmli)', `${Math.round(Y0.TwgTepe)} → ${Math.round(Y.TwgTepe)} K`], ['Isp bedeli üst sınırı', `${(Y.mFilm / Y.mDot * 100).toFixed(2)}%`],
    ] : [
      ['Tepe ısı akısı', `${(Y.qTepe / 1e6).toFixed(1)} MW/m²`], ['Tepe gaz yüzü sıcaklığı Twg', `${Math.round(Y.TwgTepe)} K`], [`Malzeme sınırı (${m.ad})`, `${Math.round(m.sinir)} K`, 'kaynak'],
      ['Soğutucu çıkış sıcaklığı', `${Math.round(Y.Tcikis)} K`], ['Basınç düşüşü Δp', `${(Y.dp / 1e6).toFixed(2)} MPa`], ['Kanat verimi (kesitte)', s.etaK.toFixed(2)], ['Toplam ısı yükü', `${(Y.Q / 1e6).toFixed(1)} MW`],
    ];
    return { yontem, Y, Y0, s, i, kesitX: s.x, paneller, duvar: c.map(v => ({ x: v.x, T: v.Twg, q: v.q })), sayilar, tepe: { x: c[Y.iQ].x, q: Y.qTepe, i: Y.iQ }, uyari: Y.sinirAsildi ? `Twg ${m.ad} sınırını aşıyor` : '',
      kesit: { Taw: s.Taw, TawE: s.TawE, Twg: s.Twg, Twc: s.Twc, Tb: s.Tb, eta: s.eta ?? 0, t: d.t, w: d.w, h: d.h, W: s.W * 1e3, N: d.N } };
  }
  if (yontem === 'ablatif') {
    const A = SG.ablatif({ pc: d.pcu * 1e6, Tc: d.Tc, Ty: d.Ty, rho: d.rho, Qy: d.Qy * 1e6, tYanma: d.tb, K: K0 });
    const b = A.ist[K0.iBogaz];
    return { yontem, A, kesitX: 0, paneller: [
      { yAd: 'Isı akısı q', birim: 'MW/m²', seriler: [{ ad: 'q', renkAd: 'sicak', pts: xs(A.ist, v => v.q / 1e6) }] },
      { yAd: 'Yanma sonu gerileme', birim: 'mm', seriler: [{ ad: 'gerileme', renkAd: 'yak', pts: xs(A.ist, v => v.gerileme * 1e3) }] }],
    duvar: A.ist.map(v => ({ x: v.x, T: d.Ty, q: v.q, gerileme: v.gerileme })), tepe: { x: A.ist[A.iTepe].x, q: A.ist[A.iTepe].q, i: A.iTepe },
    sayilar: [['Boğazda gerileme', `${(A.bogazGerileme * 1e3).toFixed(1)} mm`], ['Boğaz alanı artışı', `${(A.bogazAlanArtisi * 100).toFixed(1)}%`], ['Astar kütle kaybı', `${A.kutle.toFixed(1)} kg`], ['Tepe ısı akısı', `${(b.q / 1e6).toFixed(1)} MW/m²`]],
    kesit: { Ty: d.Ty, gerileme: b.gerileme }, uyari: '' };
  }
  if (yontem === 'isinim') {
    const R = SG.isinimProfili({ pc: d.pcu * 1e6, Tc: d.Tc, eps: d.eps, sinir: d.sinir, K: K0 }), j = iAlan(d.ea), sj = R.ist[j];
    return { yontem, R, kesitX: sj.x, paneller: [
      { yAd: 'Işınan akı εσT⁴', birim: 'MW/m²', seriler: [{ ad: 'q', renkAd: 'sicak', pts: xs(R.ist, v => v.q / 1e6) }] },
      { yAd: 'Denge sıcaklığı', birim: 'K', seriler: [{ ad: 'T duvar', renkAd: 'sicak', pts: xs(R.ist, v => v.T) }], yatay: [{ y: d.sinir, ad: 'sınır' }] }],
    duvar: R.ist.map(v => ({ x: v.x, T: v.T, q: v.q })), tepe: { x: R.ist[K0.iBogaz].x, q: R.ist[K0.iBogaz].q, i: K0.iBogaz },
    sayilar: [['Boğazda denge sıcaklığı', `${Math.round(R.Tbogaz)} K`], ['Seçili kesitte T', `${Math.round(sj.T)} K`], ['Sınırın altına inilen A/A*', Number.isFinite(R.epsIlk) ? R.epsIlk.toFixed(1) : 'yok'], ['Çıkışta T', `${Math.round(R.Tcikis)} K`]],
    kesit: { T: sj.T }, uyari: sj.T > d.sinir ? 'Seçili kesit etek sınırının üstünde' : '' };
  }
  if (yontem === 'transpirasyon') {
    const P = SG.transpirasyonProfili({ pc: d.pc * 1e6, Tc: d.Tc, Thedef: d.Th, sogutucu: d.sog, K: K0 }), i = Math.min(iYakin(d.x), P.ist.length - 1), s = P.ist[i];
    return { yontem, P, kesitX: s.x, paneller: [
      { yAd: 'Üfleme kütle akısı G', birim: 'kg/m²s', seriler: [{ ad: 'G', renkAd: 'oks', pts: xs(P.ist, v => v.G) }] },
      { yAd: 'Isı aktarım azalması h/h*', birim: '', seriler: [{ ad: 'h/h*', renkAd: 'sicak', pts: xs(P.ist, v => v.hOran) }] }],
    duvar: P.ist.map(v => ({ x: v.x, T: d.Th, q: v.G })), tepe: { x: P.ist[P.iTepe].x, q: P.ist[P.iTepe].G, i: P.iTepe },
    sayilar: [['Toplam üfleme debisi', `${P.mTrans.toFixed(2)} kg/s`], ['Yakıtın kesri', `${(P.kesir * 100).toFixed(1)}%`], ['Kesitte G', `${s.G.toFixed(1)} kg/m²s`], ['Kesitte h/h*', s.hOran.toFixed(2)]],
    kesit: { Th: d.Th, G: s.G }, uyari: '' };
  }
  const E = SG.emiciProfili({ pc: d.pc * 1e6, Tc: d.Tc, malzeme: d.mlz, K: K0 }), i = Math.min(iYakin(d.x), E.ist.length - 1), s = E.ist[i];
  return { yontem: 'emici', E, kesitX: s.x, paneller: [
    { yAd: 'Sınıra ulaşma süresi', birim: 's', seriler: [{ ad: 'süre', renkAd: 'oks', pts: xs(E.ist, v => v.sure) }] },
    { yAd: 'Isıl nüfuz derinliği √(αt)', birim: 'mm', seriler: [{ ad: 'derinlik', renkAd: 'yak', pts: xs(E.ist, v => v.nufuz * 1e3) }] }],
  duvar: E.ist.map(v => ({ x: v.x, T: E.malzeme.sinir, q: v.hg })), tepe: { x: E.ist[E.iEnKisa].x, q: E.ist[E.iEnKisa].sure, i: E.iEnKisa },
  sayilar: [['En kısa süre (boğaz)', `${E.sureBogaz.toFixed(2)} s`], ['Kesitte süre', `${s.sure.toFixed(2)} s`], [`Malzeme (${E.malzeme.ad})`, `sınır ${Math.round(E.malzeme.sinir)} K`, 'kaynak'], ['Isıl yayınım α', `${(E.alfa * 1e6).toFixed(1)} mm²/s`]],
  kesit: { sure: s.sure }, uyari: '' };
}

/* ── tutarlılık yardımcıları (denetim) ── */
/** Dizide tepe indisi verilen indis aralığında mı (boğaz ± pay)? */
export const tepeIndisi = (a) => a.reduce((b, v, i) => (v > a[b] ? i : b), 0);
/** Tepeye kadar tekdüze artan, tepeden sonra tekdüze azalan mı? (toleranslı: göreli 1e-9) */
export function tekTepeli(a) {
  const k = tepeIndisi(a);
  for (let i = 1; i <= k; i++) if (a[i] < a[i - 1] * (1 - 1e-9)) return false;
  for (let i = k + 1; i < a.length; i++) if (a[i] > a[i - 1] * (1 + 1e-9)) return false;
  return true;
}

/* ── karşılaştırma tablosu (bölüm 5) ── */
export function karsilastirmaSatirlari() {
  const t = tutarlilik();
  return [
    { ad: 'Çevrim', d: [MERLIN.cevrim, RAPTOR.cevrim, RS25.cevrim] },
    { ad: 'İtki çifti', d: [MERLIN.itkiCifti, RAPTOR.itkiCifti, RS25.itkiCifti] },
    { ad: 'İtki, deniz (kN)', d: [MERLIN.Fdeniz, RAPTOR.Fdeniz, RS25.Fdeniz], f: v => binlik(v / 1e3) },
    { ad: 'İtki, vakum (kN)', d: [MERLIN.Fvak, RAPTOR.Fvak, RS25.Fvak], f: v => binlik(v / 1e3) },
    { ad: 'Isp, deniz (s)', d: [MERLIN.IspDeniz, RAPTOR.IspDeniz, RS25.IspDeniz], f: v => String(v) },
    { ad: 'Oda basıncı (MPa)', d: [MERLIN.pc, RAPTOR.pc, RS25.pc], f: v => ondalik(v / 1e6, 1) },
    { ad: 'İtki / ağırlık', d: [MERLIN.TW, RAPTOR.TW, RS25.TW], f: v => v.toFixed(0) },
    { ad: 'Kuru kütle (kg)', d: [MERLIN.kutle, RAPTOR.kutle, RS25.kutle], f: v => binlik(v) },
    { ad: 'Alan oranı ε', d: [MERLIN.eps, RAPTOR.eps, RS25.eps], f: v => ondalik(v, 1) },
    { ad: 'Gimbal (±°)', d: [MERLIN.gimbalDer, RAPTOR.gimbalDer, RS25.gimbalDer], f: v => ondalik(v, Number.isInteger(v) ? 0 : 1) },
  ].map(s => ({ ...s, t }));
}
export { G, V, T, K };
