/* cevrim.mjs — MOTOR GÜÇ ÇEVRİMLERİ: kaynaklı motor verisi + ön boyutlandırma güç dengesi (saf modül).
 *
 * MODEL ([RPL] propulsion/cycles.py ve docs/CYCLE_COMPONENT_REVIEW.md'nin iki itkili genellemesi):
 *   pompa gücü   P_i = ṁ_i Δp_i / (ρ_i ηp)                    (her itki için ayrı yoğunluk ve basınç artışı)
 *   türbin işi   w = ηt cp T0 (1 − PR^(−(γ−1)/γ))
 *   gaz jeneratörü (ortak pompa): pompalar oda + GG akışını basar → g = P0 / (w − s_gg), türbin gazı ATILIR
 *   kademeli yanma: ön yakıcı akışı türbinden geçip odaya DÖNER → türbin basınç oranı PR güç dengesinden çözülür;
 *                   pompa çıkış basıncı PR ile büyür (merdivenin tepesi)
 *   genleştirici: soğutma ceketinde ısınan yakıt türbini sürer (kapalı: odaya döner; boşaltmalı: bir kesri atılır)
 *   elektrikli pompa: türbin yok; P_elek = P_mil / (η_motor η_evirici), batarya enerjisi = P_elek · t_yanma
 *   basınç beslemeli: pompa yok; tank basıncı merdivenin tepesidir.
 * Her sayı üç etiketten birini taşır: 'kaynak' (motor verisi, alıntılanmış), 'varsayim' (model girdisi, gerçek motor
 * verisi DEĞİL), 'hesap' (bu modülün çıktısı). Arayüz etiketi gösterir.
 *
 * Yoğunluklar: LOX 1190,6 kg/m³ (80 K, 0,1 MPa), para-H2 72,29 kg/m³ (20 K, 1 MPa), CH4 431,95 kg/m³ (105 K, 0,1 MPa)
 *   — NIST WebBook satırları, [RPL] tests/reference_data/nist_real_fluids.json; RP-1 810 kg/m³ (Wikipedia "RP-1":
 *   0,81 g/mL); MMH 875 kg/m³ (20 °C) ve N2O4 1442,46 kg/m³ (21 °C) — Wikipedia bilgi kutuları (erişim 2026-11-13). */
import { G0, turbinIsi, pompaIsi } from './fizik.mjs';

export const YOGUNLUK = Object.freeze({ LOX: 1190.6, LH2: 72.29, LCH4: 431.95, 'RP-1': 810, MMH: 875, NTO: 1442.46 });

/* Motor verisi — hepsi Wikipedia makalelerinden, 2026-11-13'te okundu (makale adı `kaynak` alanında). Makale
 * içinde çelişen değerler `not` alanında söylenir. Yayımlanmamış/bulunamamış alan null'dır, uydurulmaz. */
export const MOTORLAR = Object.freeze({
  aestus: { ad: 'Aestus', cevrim: 'basinc', oks: 'NTO', yak: 'MMH', pc: 1.1e6, Fvak: 29.6e3, Fdeniz: null, IspVak: 324, IspDeniz: null, eps: 84, MR: 1.9, kutle: 111,
    kaynak: 'Wikipedia "Aestus"', not: 'Ariane 5 EPS üst kademesi; tank basıncı makalede yok.' },
  rutherford: { ad: 'Rutherford', cevrim: 'elektrik', oks: 'LOX', yak: 'RP-1', pc: null, Fvak: 25.8e3, Fdeniz: 24.9e3, IspVak: 343, IspDeniz: 311, eps: null, MR: null, kutle: 35,
    ek: { motorGucu: 37e3, devir: 40000 }, kaynak: 'Wikipedia "Rutherford (rocket engine)"', not: 'Oda basıncı makalede yok; motor gücü "iki küçük motor 37 kW üretir" diye geçer. Electron birinci kademe bataryası dokuz motora 1 MW üstü verir.' },
  merlin1d: { ad: 'Merlin 1D', cevrim: 'gg', oks: 'LOX', yak: 'RP-1', pc: 9.7e6, Fvak: 981e3, Fdeniz: 845e3, IspVak: 311, IspDeniz: 282, eps: null, MR: null, kutle: 470,
    kaynak: 'Wikipedia "SpaceX Merlin"', not: 'Bilgi kutusu vakum Isp 311 s, metin 348 s (MVac) verir; 36 000 dev/dk ve 10 000 hp turbopompa değeri 1A–1C içindir.' },
  f1: { ad: 'F-1', cevrim: 'gg', oks: 'LOX', yak: 'RP-1', pc: 7.0e6, Fvak: 7770e3, Fdeniz: 6770e3, IspVak: 304, IspDeniz: 263, eps: 16, MR: 2.27, kutle: 8400,
    ek: { turbinGucu: 41e6, devir: 5500, turbinGirisC: 820 }, kaynak: 'Wikipedia "Rocketdyne F-1"', not: 'Türbin egzozu lüle uzantısına film soğutma olarak verilir; turbopompa girişi gazı 820 °C.' },
  vinci: { ad: 'Vinci', cevrim: 'genlestirici', oks: 'LOX', yak: 'LH2', pc: 6.0e6, Fvak: 180e3, Fdeniz: null, IspVak: 457.2, IspDeniz: null, eps: 240, MR: 6.1, kutle: 550,
    kaynak: 'Wikipedia "Vinci (rocket engine)"', not: 'Kapalı genleştirici; açılır lüle uzantısı makalede ayrıntılı değil.' },
  rl10b2: { ad: 'RL10B-2', cevrim: 'genlestirici', oks: 'LOX', yak: 'LH2', pc: null, Fvak: 110.1e3, Fdeniz: null, IspVak: 465.5, IspDeniz: null, eps: 280, MR: 5.88, kutle: 301,
    kaynak: 'Wikipedia "RL10"', not: 'Oda basıncı makalede yok; bilgi kutusu 24 800 lbf, tablo 24 750 lbf yazar.' },
  le5b: { ad: 'LE-5B', cevrim: 'bosaltma', oks: 'LOX', yak: 'LH2', pc: null, Fvak: null, Fdeniz: null, IspVak: 447, IspDeniz: null, eps: null, MR: null, kutle: 285,
    kaynak: 'Wikipedia "LE-5"', not: 'Boşaltmalı genleştirici: yakıt yalnız yanma odası çevresinde dolaşır; itki ve basınç sütunları makalede değişkenlere net eşlenmiyor.' },
  rs25: { ad: 'RS-25', cevrim: 'kademeli-yakit', oks: 'LOX', yak: 'LH2', pc: 20.64e6, Fvak: 2279e3, Fdeniz: 1860e3, IspVak: 452.3, IspDeniz: 366, eps: 78, MR: 6.03, kutle: 3177,
    ek: { hpftp: { devir: 35360, guc: 53.05e6, cikis: 45e6, giris: 1.9e6 }, hpotp: { devir: 28120, guc: 17.34e6, cikis: 30e6, giris: 2.9e6 }, onYakiciPompasi: 51e6 },
    kaynak: 'Wikipedia "RS-25"', not: 'Bilgi kutusu ε = 78, metin "yaklaşık 69"; kütle 3177 kg (bilgi kutusu) / ≈3,5 t (metin). Türbin giriş sıcaklığı makalede yok.' },
  rd180: { ad: 'RD-180', cevrim: 'kademeli-oks', oks: 'LOX', yak: 'RP-1', pc: 26.7e6, Fvak: 4150e3, Fdeniz: 3830e3, IspVak: 338, IspDeniz: 311, eps: 36.87, MR: 2.72, kutle: 5480,
    kaynak: 'Wikipedia "RD-180"', not: 'İki yanma odası, tek turbopompa; kısma %47–100.' },
  raptor2: { ad: 'Raptor 2', cevrim: 'tam-akis', oks: 'LOX', yak: 'LCH4', pc: null, Fvak: null, Fdeniz: 2256e3, IspVak: null, IspDeniz: 347, eps: 34.34, MR: 3.6, kutle: 1630,
    kaynak: 'Wikipedia "SpaceX Raptor"', not: 'Oda basıncı Raptor 2/3 için makalede yok (ilk sürüm hedefi 250 bar). ε = 34,34 bilgi kutusunda aile değeri.' },
});

/* Çevrim tanımları. `ornek` motor; `v` model varsayımları (hepsi 'varsayim' etiketli, gerçek motor verisi değil):
 *   pIn pompa girişi (0,3 MPa: elektrikli pompa makalesindeki genel 0,2–0,3 MPa aralığının üstü), etaP pompa verimi,
 *   fInj enjektör Δp / pc (0,2 — RPL cycles.py örnek değeri), fSog soğutma ceketi Δp / pc, fHat hat+vana Δp / pc,
 *   türbin gazı T0/cp/γ, GG ve boşaltmalı genleştiricide sabit PR. pc'si yayımlanmamış örneklerde pcVars. */
const ORTAK = { pIn: 0.3e6, etaP: 0.70, fInj: 0.20, fSog: 0.15, fHat: 0.05 };
export const CEVRIMLER = Object.freeze({
  basinc: { aile: 'basinc', ad: 'Basınç beslemeli', ornek: 'aestus', v: { ...ORTAK, pIn: null } },
  elektrik: { aile: 'elektrik', ad: 'Elektrikli pompa', ornek: 'rutherford', v: { ...ORTAK, pcVars: 3.0e6, MRvars: 2.4, etaMotor: 0.95, etaEvirici: 0.95, ozgulEnerji: 200 * 3600, tYanma: 150 } },
  gg: { aile: 'gg', ad: 'Gaz jeneratörü', ornek: 'f1', v: { ...ORTAK, etaT: 0.60, T0: 1093, cp: 2000, gamma: 1.25, PR: 20, MRgg: 0.35 } },
  genlestirici: { aile: 'genlestirici', ad: 'Genleştirici (kapalı)', ornek: 'vinci', v: { ...ORTAK, etaT: 0.75, T0: 250, cp: 14300, gamma: 1.40 } },
  bosaltma: { aile: 'genlestirici', ad: 'Genleştirici (boşaltmalı)', ornek: 'le5b', v: { ...ORTAK, etaT: 0.60, T0: 250, cp: 14300, gamma: 1.40, PR: 15, pcVars: 3.6e6, FvakVars: 137.2e3, MRvars: 5.0 } },
  'kademeli-yakit': { aile: 'kademeli', ad: 'Kademeli yanma (yakıtça zengin)', ornek: 'rs25', v: { ...ORTAK, etaP: 0.75, etaT: 0.75, T0: 1000, cp: 7500, gamma: 1.38, MRonYakici: 0.9 } },
  'kademeli-oks': { aile: 'kademeli', ad: 'Kademeli yanma (oksijence zengin)', ornek: 'rd180', v: { ...ORTAK, etaP: 0.75, etaT: 0.80, T0: 800, cp: 1200, gamma: 1.30, MRonYakici: 55 } },
  'tam-akis': { aile: 'kademeli', ad: 'Tam akışlı kademeli yanma', ornek: 'raptor2', v: { ...ORTAK, etaP: 0.75, etaT: 0.75, pcVars: 25e6,
    yakitTurbin: { T0: 900, cp: 3600, gamma: 1.30, MRonYakici: 0.25 }, oksTurbin: { T0: 750, cp: 1150, gamma: 1.30, MRonYakici: 50 } } },
});
export const AILELER = Object.freeze([
  { anahtar: 'basinc', ad: 'Basınç beslemeli', cevrimler: ['basinc'] },
  { anahtar: 'elektrik', ad: 'Elektrikli pompa', cevrimler: ['elektrik'] },
  { anahtar: 'gg', ad: 'Gaz jeneratörü', cevrimler: ['gg'] },
  { anahtar: 'genlestirici', ad: 'Genleştirici', cevrimler: ['genlestirici', 'bosaltma'] },
  { anahtar: 'kademeli', ad: 'Kademeli yanma', cevrimler: ['kademeli-yakit', 'kademeli-oks', 'tam-akis'] },
]);

/* İLK kök: türbin işi PR ile doyar, pompa işi (çıkış basıncı ∝ PR) doğrusal büyür → f = Pt − Pp önce artar sonra
   azalır. Logaritmik taramayla ilk işaret değişimi bulunur, sonra ikiye bölünür. Değişim yoksa NaN: çevrim bu
   varsayımlarla kapanmaz (fiziksel sonuç, sayısal hata değil). */
function kok(f, lo, hi, n = 600) {
  let xa = lo, fa = f(lo);
  for (let i = 1; i <= n; i++) {
    const xb = lo * (hi / lo) ** (i / n), fb = f(xb);
    if (fa < 0 && fb >= 0) {
      let a = xa, b = xb;
      for (let k = 0; k < 200; k++) { const m = 0.5 * (a + b); if (f(m) < 0) a = m; else b = m; if (b - a < 1e-13 * b) break; }
      return 0.5 * (a + b);
    }
    xa = xb; fa = fb;
  }
  return NaN;
}

/** Çevrimi çöz. Dönüş: girdiler (etiketli), akışlar, pompa ve türbin listeleri, iki itki hattının basınç merdiveni
 *  ve güç dengesi artığı. Fiziksel olarak kapanmayan durumda `uygulanabilir: false` ve neden. */
export function cevrimCoz(anahtar, ust = {}) {
  const C = CEVRIMLER[anahtar]; if (!C) throw new Error(`bilinmeyen çevrim: ${anahtar}`);
  const M = MOTORLAR[C.ornek], v = { ...C.v, ...ust };
  const pc = M.pc ?? v.pcVars, MR = M.MR ?? v.MRvars;
  const F = M.Fvak ?? v.FvakVars ?? M.Fdeniz, Isp = M.Fvak ? M.IspVak : (v.FvakVars ? M.IspVak : M.IspDeniz);
  const etiket = { pc: M.pc ? 'kaynak' : 'varsayim', MR: M.MR ? 'kaynak' : 'varsayim', F: (M.Fvak || M.Fdeniz) && !v.FvakVars ? 'kaynak' : 'varsayim', Isp: 'kaynak' };
  const m = F / (Isp * G0), mO = m * MR / (1 + MR), mF = m / (1 + MR);
  const rO = YOGUNLUK[M.oks], rF = YOGUNLUK[M.yak];
  const pInj = pc * (1 + v.fInj);
  const sonuc = { anahtar, ad: C.ad, aile: C.aile, motor: M, v, pc, MR, F, Isp, etiket, m, mO, mF, rO, rF, pompalar: [], turbinler: [], uyari: [], uygulanabilir: true };
  const pompa = (ad, akis, pGir, pCik, rho, eta = v.etaP) => { const dp = Math.max(0, pCik - pGir); const P = akis * pompaIsi({ dp, rho, etaP: eta }); sonuc.pompalar.push({ ad, akis, pGir, pCik, dp, P }); return P; };
  let merO, merF;

  if (anahtar === 'basinc') {
    const pTO = pInj + v.fHat * pc, pTF = pInj + (v.fSog + v.fHat) * pc;
    merO = [['Tank', pTO], ['Enjektör manifoldu', pInj], ['Oda', pc]];
    merF = [['Tank', pTF], ['Ceket girişi', pInj + v.fSog * pc], ['Enjektör manifoldu', pInj], ['Oda', pc]];
    sonuc.tankBasinci = { oks: pTO, yak: pTF };
  } else if (anahtar === 'elektrik') {
    const pdO = pInj + v.fHat * pc, pdF = pInj + (v.fSog + v.fHat) * pc;
    const P = pompa('Oksitleyici pompası', mO, v.pIn, pdO, rO) + pompa('Yakıt pompası', mF, v.pIn, pdF, rF);
    const Pel = P / (v.etaMotor * v.etaEvirici), E = Pel * v.tYanma;
    sonuc.elektrik = { Pmil: P, Pelek: Pel, enerji: E, bataryaKutlesi: E / v.ozgulEnerji };
    merO = [['Pompa girişi', v.pIn], ['Pompa çıkışı', pdO], ['Enjektör manifoldu', pInj], ['Oda', pc]];
    merF = [['Pompa girişi', v.pIn], ['Pompa çıkışı', pdF], ['Ceket girişi', pInj + v.fSog * pc], ['Enjektör manifoldu', pInj], ['Oda', pc]];
  } else if (anahtar === 'gg') {
    const pdO = pInj + v.fHat * pc, pdF = pInj + (v.fSog + v.fHat) * pc;
    const sO = pompaIsi({ dp: pdO - v.pIn, rho: rO, etaP: v.etaP }), sF = pompaIsi({ dp: pdF - v.pIn, rho: rF, etaP: v.etaP });
    const P0 = mO * sO + mF * sF, sGG = (v.MRgg * sO + sF) / (1 + v.MRgg);
    const w = turbinIsi({ etaT: v.etaT, cp: v.cp, T0: v.T0, gamma: v.gamma, PR: v.PR });
    if (w <= sGG) { sonuc.uygulanabilir = false; sonuc.uyari.push('Türbin özgül işi pompa özgül işinden küçük: GG akışı sonsuza gider.'); }
    const g = P0 / (w - sGG), gO = g * v.MRgg / (1 + v.MRgg), gF = g / (1 + v.MRgg);
    const P = pompa('Oksitleyici pompası', mO + gO, v.pIn, pdO, rO) + pompa('Yakıt pompası', mF + gF, v.pIn, pdF, rF);
    sonuc.turbinler.push({ ad: 'GG türbini', akis: g, w, P: g * w, PR: v.PR, T0: v.T0, pGir: pdF / (1 + v.fInj), pCik: pdF / (1 + v.fInj) / v.PR, atilir: true });
    sonuc.ggKesri = g / (m + g);
    merO = [['Pompa girişi', v.pIn], ['Pompa çıkışı', pdO], ['Enjektör manifoldu', pInj], ['Oda', pc]];
    merF = [['Pompa girişi', v.pIn], ['Pompa çıkışı', pdF], ['Ceket girişi', pInj + v.fSog * pc], ['Enjektör manifoldu', pInj], ['Oda', pc]];
  } else if (anahtar === 'genlestirici') {
    /* kapalı: bütün yakıt pompa → ceket → türbin → enjektör. PR bilinmez; pompa çıkışı PR'ye bağlı. */
    const pdO = pInj + v.fHat * pc;
    const w = PR => turbinIsi({ etaT: v.etaT, cp: v.cp, T0: v.T0, gamma: v.gamma, PR });
    const pdF = PR => pInj * PR + (v.fSog + v.fHat) * pc;
    const Pgerek = PR => mO * pompaIsi({ dp: pdO - v.pIn, rho: rO, etaP: v.etaP }) + mF * pompaIsi({ dp: pdF(PR) - v.pIn, rho: rF, etaP: v.etaP });
    const PR = kok(PR => mF * w(PR) - Pgerek(PR), 1.0001, 50);
    if (!Number.isFinite(PR)) { sonuc.uygulanabilir = false; sonuc.uyari.push('Ceket ısısı türbini döndürmeye yetmiyor (genleştirici tavanı): PR ≤ 50 içinde denge yok.'); }
    const P = pompa('Oksitleyici pompası', mO, v.pIn, pdO, rO) + pompa('Yakıt pompası', mF, v.pIn, pdF(PR), rF);
    sonuc.turbinler.push({ ad: 'Genleştirici türbini', akis: mF, w: w(PR), P: mF * w(PR), PR, T0: v.T0, pGir: pInj * PR, pCik: pInj, atilir: false });
    merO = [['Pompa girişi', v.pIn], ['Pompa çıkışı', pdO], ['Enjektör manifoldu', pInj], ['Oda', pc]];
    merF = [['Pompa girişi', v.pIn], ['Pompa çıkışı', pdF(PR)], ['Türbin girişi', pInj * PR], ['Enjektör manifoldu', pInj], ['Oda', pc]];
    sonuc.Pdeger = P;
  } else if (anahtar === 'bosaltma') {
    const pdO = pInj + v.fHat * pc, pdF = pInj + (v.fSog + v.fHat) * pc;
    const sO = pompaIsi({ dp: pdO - v.pIn, rho: rO, etaP: v.etaP }), sF = pompaIsi({ dp: pdF - v.pIn, rho: rF, etaP: v.etaP });
    const w = turbinIsi({ etaT: v.etaT, cp: v.cp, T0: v.T0, gamma: v.gamma, PR: v.PR });
    const P0 = mO * sO + mF * sF;
    const g = P0 / (w - sF);                           // boşaltılan yakıt da pompadan geçer
    if (w <= sF) { sonuc.uygulanabilir = false; sonuc.uyari.push('Türbin işi pompa işinden küçük.'); }
    const P = pompa('Oksitleyici pompası', mO, v.pIn, pdO, rO) + pompa('Yakıt pompası', mF + g, v.pIn, pdF, rF);
    sonuc.turbinler.push({ ad: 'Boşaltma türbini', akis: g, w, P: g * w, PR: v.PR, T0: v.T0, pGir: pInj + 0 * pc, pCik: pInj / v.PR, atilir: true });
    sonuc.ggKesri = g / (m + g);
    merO = [['Pompa girişi', v.pIn], ['Pompa çıkışı', pdO], ['Enjektör manifoldu', pInj], ['Oda', pc]];
    merF = [['Pompa girişi', v.pIn], ['Pompa çıkışı', pdF], ['Ceket girişi', pInj + v.fSog * pc], ['Enjektör manifoldu', pInj], ['Oda', pc]];
    sonuc.Pdeger = P;
  } else if (anahtar === 'kademeli-yakit' || anahtar === 'kademeli-oks') {
    const yakitca = anahtar === 'kademeli-yakit';
    /* ön yakıcı: zengin taraf bütün akışını, öteki taraf mOn = MRonYakici oranında küçük bir kesrini verir */
    const mZengin = yakitca ? mF : mO;
    const mDiger = yakitca ? mF * v.MRonYakici : mO / v.MRonYakici;
    const g = mZengin + mDiger;
    const w = PR => turbinIsi({ etaT: v.etaT, cp: v.cp, T0: v.T0, gamma: v.gamma, PR });
    const pOn = PR => pInj * PR;                                   // ön yakıcı basıncı = türbin girişi
    const pOnInj = PR => pOn(PR) * (1 + v.fInj);                   // ön yakıcı enjektör manifoldu
    /* zengin hat: pompa → (yakıtsa ceket) → ön yakıcı ; öteki hat: ana pompa → odaya, küçük kesir ön yakıcıya (ek basınç) */
    const pdZ = PR => pOnInj(PR) + ((yakitca ? v.fSog : 0) + v.fHat) * pc;
    const pdD = pInj + ((yakitca ? 0 : v.fSog) + v.fHat) * pc;
    const rZ = yakitca ? rF : rO, rD = yakitca ? rO : rF;
    const Pgerek = PR => mZengin * pompaIsi({ dp: pdZ(PR) - v.pIn, rho: rZ, etaP: v.etaP })
      + (yakitca ? mO : mF) * pompaIsi({ dp: pdD - v.pIn, rho: rD, etaP: v.etaP })
      + mDiger * pompaIsi({ dp: Math.max(0, pOnInj(PR) + v.fHat * pc - pdD), rho: rD, etaP: v.etaP });
    const PR = kok(PR => g * w(PR) - Pgerek(PR), 1.0001, 20);
    if (!Number.isFinite(PR)) { sonuc.uygulanabilir = false; sonuc.uyari.push('PR ≤ 20 içinde güç dengesi kapanmıyor.'); }
    const zAd = yakitca ? 'Yakıt pompası' : 'Oksitleyici pompası', dAd = yakitca ? 'Oksitleyici pompası' : 'Yakıt pompası';
    let P = pompa(zAd, mZengin, v.pIn, pdZ(PR), rZ) + pompa(dAd, yakitca ? mO : mF, v.pIn, pdD, rD);
    P += pompa('Ön yakıcı ek pompası', mDiger, pdD, pOnInj(PR) + v.fHat * pc, rD);
    sonuc.turbinler.push({ ad: yakitca ? 'Yakıtça zengin türbin' : 'Oksijence zengin türbin', akis: g, w: w(PR), P: g * w(PR), PR, T0: v.T0, pGir: pOn(PR), pCik: pInj, atilir: false });
    const zMer = [['Pompa girişi', v.pIn], ['Pompa çıkışı', pdZ(PR)], ['Ön yakıcı', pOn(PR)], ['Sıcak gaz enjektörü', pInj], ['Oda', pc]];
    const dMer = [['Pompa girişi', v.pIn], ['Pompa çıkışı', pdD], ['Enjektör manifoldu', pInj], ['Oda', pc]];
    merF = yakitca ? zMer : dMer; merO = yakitca ? dMer : zMer;
    sonuc.onYakiciMR = v.MRonYakici; sonuc.Pdeger = P;
  } else if (anahtar === 'tam-akis') {
    /* iki ön yakıcı, iki türbin: her türbin kendi tarafının pompasını sürer; ikisi de bütün akışını alır */
    const yT = v.yakitTurbin, oT = v.oksTurbin;
    const gF = mF + mF * yT.MRonYakici, gO = mO + mO / oT.MRonYakici;   // ön yakıcı akışları (küçük kesirler karşı taraftan)
    const wF = PR => turbinIsi({ etaT: v.etaT, cp: yT.cp, T0: yT.T0, gamma: yT.gamma, PR });
    const wO = PR => turbinIsi({ etaT: v.etaT, cp: oT.cp, T0: oT.T0, gamma: oT.gamma, PR });
    const pOn = PR => pInj * PR, pOnInj = PR => pOn(PR) * (1 + v.fInj);
    /* yakıt pompası: bütün yakıt → ceket → yakıtça zengin ön yakıcı; küçük kesir oksijence zengin ön yakıcıya */
    const PRbul = (wT, akis, kendiAkis, rKendi, sogutma) => kok(PR => akis * wT(PR) - kendiAkis * pompaIsi({ dp: pOnInj(PR) + (sogutma + v.fHat) * pc - v.pIn, rho: rKendi, etaP: v.etaP }), 1.0001, 20);
    const PRf = PRbul(wF, gF, mF, rF, v.fSog), PRo = PRbul(wO, gO, mO, rO, 0);
    if (!Number.isFinite(PRf) || !Number.isFinite(PRo)) { sonuc.uygulanabilir = false; sonuc.uyari.push('Ön yakıcı türbinlerinden biri PR ≤ 20 içinde kapanmıyor.'); }
    const pdF = pOnInj(PRf) + (v.fSog + v.fHat) * pc, pdO = pOnInj(PRo) + v.fHat * pc;
    pompa('Yakıt pompası', mF, v.pIn, pdF, rF); pompa('Oksitleyici pompası', mO, v.pIn, pdO, rO);
    sonuc.turbinler.push({ kisa: 'Yakıt türbini', ad: 'Yakıt türbini (yakıtça zengin)', akis: gF, w: wF(PRf), P: gF * wF(PRf), PR: PRf, T0: yT.T0, pGir: pOn(PRf), pCik: pInj, atilir: false, surdugu: 'Yakıt pompası' });
    sonuc.turbinler.push({ kisa: 'Oksitleyici türbini', ad: 'Oksitleyici türbini (oksijence zengin)', akis: gO, w: wO(PRo), P: gO * wO(PRo), PR: PRo, T0: oT.T0, pGir: pOn(PRo), pCik: pInj, atilir: false, surdugu: 'Oksitleyici pompası' });
    merF = [['Pompa girişi', v.pIn], ['Pompa çıkışı', pdF], ['Ön yakıcı (YZ)', pOn(PRf)], ['Sıcak gaz enjektörü', pInj], ['Oda', pc]];
    merO = [['Pompa girişi', v.pIn], ['Pompa çıkışı', pdO], ['Ön yakıcı (OZ)', pOn(PRo)], ['Sıcak gaz enjektörü', pInj], ['Oda', pc]];
  }
  sonuc.merdiven = { oks: merO.map(([ad, p]) => ({ ad, p })), yak: merF.map(([ad, p]) => ({ ad, p })) };
  sonuc.Ppompa = sonuc.pompalar.reduce((a, p) => a + p.P, 0);
  sonuc.Pturbin = sonuc.turbinler.reduce((a, t) => a + t.P, 0);
  /* tam akışta denge her türbin–pompa çifti için ayrı; toplam artık iki çiftin artıklarının toplamıdır */
  sonuc.artik = sonuc.turbinler.length ? (sonuc.Pturbin - sonuc.Ppompa) / Math.max(1, sonuc.Ppompa) : 0;
  sonuc.toplamDebi = m + (sonuc.ggKesri ? sonuc.turbinler[0].akis : 0);
  sonuc.pompaCikisMax = Math.max(...[...sonuc.merdiven.oks, ...sonuc.merdiven.yak].map(d => d.p));
  return sonuc;
}

/** RS-25 yayımlanmış pompa basınçlarından ima edilen pompa verimi: η = ṁ Δp / (ρ P_türbin). Model değil, tutarlılık
 *  denetimi: yayımlanmış türbin gücü + yayımlanmış basınçlar + itki/Isp'den akış → η ∈ (0, 1) olmalı. */
export function rs25ImaVerim() {
  const M = MOTORLAR.rs25, m = M.Fvak / (M.IspVak * G0), mF = m / (1 + M.MR), mO = m * M.MR / (1 + M.MR);
  const hf = M.ek.hpftp, ho = M.ek.hpotp;
  const Phf = mF * (hf.cikis - hf.giris) / YOGUNLUK.LH2, Pho = mO * (ho.cikis - ho.giris) / YOGUNLUK.LOX;
  return { mF, mO, hidrolikYakit: Phf, hidrolikOks: Pho, etaYakit: Phf / hf.guc, etaOks: Pho / ho.guc };
}
