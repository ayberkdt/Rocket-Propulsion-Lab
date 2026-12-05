/* enj-model.mjs — ENJEKTÖR ELEMANI FİZİĞİ, saf modül (THREE yok, DOM yok). Sayfa ve denetim.mjs BURADAN hesaplar.
 *
 * Bağıntılar (türetilebilenler korunumdan; kaynaktan alınanlar etiketli)
 *   delik debisi          ṁ = Cd·A·√(2ρΔp),  ortalama jet hızı v = Cd·√(2Δp/ρ)   (fizik.mjs delikHizi; Cd varsayım)
 *   çarpışan jetler       bileşke açı: momentum vektör toplamı (fizik.mjs carpismaAcisi)
 *   Rupe ölçütü           karşıt ikilide en düzgün karışım (ρ v² d)_oks = (ρ v² d)_yak — Rupe (JPL, 1953);
 *                         Elverum ve Morey (JPL Memo 30-5) bunu "momentum oranı = çap oranı" diye yazar. Bu oturumda
 *                         YALNIZ arama özeti görüldü (NTRS 20150018528), belgenin kendisi OKUNMADI → arayüzde "okunmadı".
 *   pintle                toplam momentum oranı TMR = (ṁv)_radyal / (ṁv)_eksenel; koni yarım açısı θ = atan(TMR)
 *                         — momentum vektör toplamı (sürtünmesiz, ideal). Karşılaştırma eğrisi cos θ = 1/(1 + TMR)
 *                         (Cheng ve ark.'a atfedilen biçim; arama özetinden, DOĞRULANMADI) yalnız grafikte, etiketli.
 *   girdap (viskoz olmayan klasik çözüm, en büyük debi ilkesi)
 *                         μ(φ; K) = 1/√(K²/(1−φ) + 1/φ²);  dμ/dφ = 0 → K = (1−φ)√2 / (φ√φ),  μ = φ√(φ/(2−φ))
 *                         K = R_giriş·r_n / (n·r_giriş²) (geometrik karakteristik), φ = 1 − (r_hava/r_n)² (doluluk)
 *                         koni yarım açısı cos α = μ/φ = √(φ/(2−φ)) (eksenel hız / toplam hız; ortalama açı).
 *                         Biçim ders kitabı (Abramovich; Lefebvre "Atomization and Sprays") — kaynak bu oturumda
 *                         OKUNMADI; bağıntılar denetim.mjs'te sayısal en büyük debi aramasıyla kendi içinde sınanır.
 *   boyutsuz sayılar      We = ρ v² d/σ, Re = ρ v d/μ, Oh = μ/√(ρ σ d) = √We/Re
 *   kırılma rejimi        gaz Weber sayısı We_g = ρ_g v² d/σ eşikleri 0,4 · 13 · 40,3 (Rayleigh · birinci rüzgâr ·
 *                         ikinci rüzgâr · atomizasyon) — Lin ve Reitz (1998) derlemesindeki sınırlar; OKUNMADI.
 *   sertlik               s = Δp/pc; debi duyarlılığı d ln ṁ / d ln pc = −1/(2s) (ṁ ∝ √Δp'den türev)
 *   kısma                 sabit delik: Δp ∝ ṁ², pc ∝ ṁ → s(τ) = s0·τ ; hareketli manşonlu pintle (alan ∝ ṁ): s(τ) = s0/τ
 *
 * Sıvı özellikleri: NIST Chemistry WebBook doymuş sıvı (SatP sorgusu, 2026-11-14'te okundu): O2 90 K, CH4 110 K,
 *   para-H2 20 K. RP-1: yoğunluk 810 kg/m³ (cevrim.mjs, Wikipedia "RP-1"); viskozite ve yüzey gerilimi DERS KİTABI
 *   YAKLAŞIK DEĞERİ, KAYNAKTAN OKUNMADI. Damlacık çapı korelasyonu KULLANILMADI (kaynağı okunmuş bir korelasyon yok). */
import { delikHizi, carpismaAcisi } from '../roket_motor_ortak/fizik.mjs';
import { MOTORLAR } from '../roket_motor_ortak/cevrim.mjs';

export const D2R = Math.PI / 180, RU = 8.314462618;
export const SIVI = Object.freeze({
  LOX: { ad: 'sıvı oksijen', rho: 1142.10, mu: 195.643e-6, sigma: 0.0131927, T: 90, kaynak: 'NIST' },
  LCH4: { ad: 'sıvı metan', rho: 424.777, mu: 120.903e-6, sigma: 0.0132466, T: 110, kaynak: 'NIST', M: 16.043e-3 },
  LH2: { ad: 'sıvı hidrojen', rho: 71.1353, mu: 13.8043e-6, sigma: 0.00197352, T: 20, kaynak: 'NIST', M: 2.016e-3 },
  'RP-1': { ad: 'RP-1', rho: 810, mu: 1.6e-3, sigma: 0.025, T: 293, kaynak: 'yaklasik' },
});
/* İtki çiftleri. Karışım oranı kaynaklı motor verisinden (cevrim.mjs MOTORLAR, Wikipedia). */
export const CIFTLER = Object.freeze({
  'LOX-LCH4': { ad: 'LOX / CH₄', oks: 'LOX', yak: 'LCH4', MR: MOTORLAR.raptor2.MR, ornek: 'Raptor 2' },
  'LOX-RP1': { ad: 'LOX / RP-1', oks: 'LOX', yak: 'RP-1', MR: MOTORLAR.rd180.MR, ornek: 'RD-180' },
  'LOX-LH2': { ad: 'LOX / LH₂', oks: 'LOX', yak: 'LH2', MR: MOTORLAR.rs25.MR, ornek: 'RS-25' },
});
/* Model varsayımları (arayüzde "varsayım"): oda durumu alt_sistemler sayfasındaki temsilî motorla aynı. */
export const VARSAYIM = Object.freeze({
  pc: 5e6, Tc: 3500, cYildiz: 1700, gamma: 1.22,   // [RPL] tests/test_regenerative_contract.py örnek durumu
  rt: 0.12,                                         // temsilî motor boğaz yarıçapı (eleman sayısı için)
  Cd: 0.8,                                          // delik boşaltma katsayısı
  TyakGaz: 250,                                     // koaksiyel elemanlarda gaz yakıt sıcaklığı (ceket çıkışı), K
  nPintle: 16, blokaj: 0.5,                         // pintle radyal delik sayısı ve çevresel blokaj oranı
  nGirdap: 4,                                       // girdap odasının teğet giriş sayısı
  sertlikEsik: 0.15,                                // chug'a karşı alt sınır Δp/pc — yaygın tasarım kuralı, OKUNMADI
});
export const WE_ESIK = [0.4, 13, 40.3];
export const REJIMLER = ['Rayleigh (damla dizisi)', 'birinci rüzgâr etkili', 'ikinci rüzgâr etkili', 'atomizasyon'];

/* ── temel bağıntılar ── */
export const delikDebisi = (Cd, A, rho, dp) => Cd * A * Math.sqrt(2 * rho * dp);
export const alan = d => Math.PI * d * d / 4;
export const weber = (rho, v, d, sigma) => rho * v * v * d / sigma;
export const reynolds = (rho, v, d, mu) => rho * v * d / mu;
export const ohnesorge = (rho, d, sigma, mu) => mu / Math.sqrt(rho * sigma * d);
export const rejim = WeG => WE_ESIK.findIndex(e => WeG < e) === -1 ? 3 : WE_ESIK.findIndex(e => WeG < e);
/** Oda gazının özgül gaz sabiti c* tanımından ve yoğunluğu (ideal gaz). */
export function odaGazi(V = VARSAYIM) {
  const g = V.gamma, G = Math.sqrt((2 / (g + 1)) ** ((g + 1) / (g - 1)));
  const R = (V.cYildiz * g * G) ** 2 / (g * V.Tc);
  return { R, rho: V.pc / (R * V.Tc), mdot: V.pc * Math.PI * V.rt ** 2 / V.cYildiz };
}
/** Çarpışan jetler: iki akımın bileşke açısı (rad, + : birinci jetin geldiği tarafa DOĞRU DEĞİL, ondan öteye). */
export const bileske = carpismaAcisi;
/** N jetin momentum vektör toplamı: jetler = [{ m, v, aci }] (açı eksenden, işaretli). Dönüş: { aci, px, py }. */
export function momentumToplami(jetler) {
  let px = 0, py = 0; for (const j of jetler) { px += j.m * j.v * Math.sin(j.aci); py += j.m * j.v * Math.cos(j.aci); }
  return { px, py, aci: Math.atan2(px, py), buyukluk: Math.hypot(px, py) };
}
/** Rupe sayısı (karşıt ikili): (ρ v² d)_oks / (ρ v² d)_yak; 1 → en düzgün karışım. */
export const rupe = (rO, vO, dO, rF, vF, dF) => (rO * vO * vO * dO) / (rF * vF * vF * dF);
/* pintle */
export const pintleAcisi = TMR => Math.atan(TMR);
export const pintleAcisiCheng = TMR => Math.acos(1 / (1 + TMR));     // doğrulanmamış karşılaştırma biçimi
/* girdap */
export const girdapMu = (phi, K) => 1 / Math.sqrt(K * K / (1 - phi) + 1 / (phi * phi));
export const girdapK = phi => (1 - phi) * Math.SQRT2 / (phi * Math.sqrt(phi));
export const girdapMuKapali = phi => phi * Math.sqrt(phi / (2 - phi));
export const girdapAci = phi => Math.acos(Math.sqrt(phi / (2 - phi)));
/** K → φ (K(φ) tekdüze azalır: ikiye bölme). */
export function girdapPhi(K) {
  let a = 1e-9, b = 1 - 1e-12;
  for (let i = 0; i < 200; i++) { const m = 0.5 * (a + b); if (girdapK(m) > K) a = m; else b = m; }
  return 0.5 * (a + b);
}
/* sertlik */
export const debiDuyarliligi = s => 1 / (2 * s);
export const sertlikSabitDelik = (s0, tau) => s0 * tau;
export const sertlikPintle = (s0, tau) => s0 / tau;

export const TIPLER = Object.freeze({
  ikiz: 'Benzer ikili', karsit: 'Karşıt ikili', uclu: 'Üçlü', pintle: 'Pintle', kayma: 'Koaksiyel kayma', girdap: 'Koaksiyel girdap', dus: 'Duş başlığı',
});

/** Eleman hesabı. g: { tip, cift, s (Δp/pc), d (m; oksitleyici deliği / post / girdap lülesi çapı), yariAci (rad),
 *  mom (momentum oranı; girdapta K) } */
export function hesapla(g, V = VARSAYIM) {
  const C = CIFTLER[g.cift], O = SIVI[C.oks], F = SIVI[C.yak], gaz = odaGazi(V);
  const dp = g.s * V.pc, Cd = V.Cd, th = g.yariAci;
  const vO = delikHizi(Cd, dp, O.rho), AO = alan(g.d), mO1 = delikDebisi(Cd, AO, O.rho, dp);
  const boyutsuz = (S, v, d) => { const We = weber(S.rho, v, d, S.sigma), Re = reynolds(S.rho, v, d, S.mu), Oh = ohnesorge(S.rho, d, S.sigma, S.mu), WeG = weber(gaz.rho, v, d, S.sigma); return { We, Re, Oh, WeG, rejim: rejim(WeG) }; };
  const out = { tip: g.tip, C, O, F, gaz, dp, Cd, s: g.s, vO, dO: g.d, duyarlilik: debiDuyarliligi(g.s), sertlikPayi: g.s / V.sertlikEsik, jetler: [], uyari: [] };
  const sivivF = delikHizi(Cd, dp, F.rho);
  const bitir = (mO, mF, ek) => {
    const mEl = mO + mF, hedefO = gaz.mdot * C.MR / (1 + C.MR), n = Math.max(1, Math.round(hedefO / mO));
    return Object.assign(out, { mO, mF, mEl, MRel: mO / mF, n, mToplam: n * mEl, mMotor: gaz.mdot, bO: boyutsuz(O, out.vO, out.dO), ...ek });
  };
  if (g.tip === 'ikiz') {
    /* iki oksitleyici jeti + komşu iki yakıt jeti; yakıt deliği eleman karışım oranını tutacak çapta */
    const dF = g.d * Math.sqrt((O.rho / F.rho) ** 0.5 / C.MR), mF1 = delikDebisi(Cd, alan(dF), F.rho, dp);
    const top = momentumToplami([{ m: mO1, v: vO, aci: th }, { m: mO1, v: vO, aci: -th }]);
    return bitir(2 * mO1, 2 * mF1, { vF: sivivF, dF, delta: top.aci, eksenelMomentum: top.py, momKaybi: 1 - Math.cos(th), bF: boyutsuz(F, sivivF, dF) });
  }
  if (g.tip === 'karsit') {
    /* eşit Δp ve Cd'de (ṁv) ∝ A → momentum oranı = (dO/dF)² */
    const dF = g.d / Math.sqrt(g.mom), mF1 = delikDebisi(Cd, alan(dF), F.rho, dp);
    const delta = bileske(mO1, vO, th, mF1, sivivF, th);
    return bitir(mO1, mF1, { vF: sivivF, dF, delta, momOrani: (mO1 * vO) / (mF1 * sivivF), rupe: rupe(O.rho, vO, g.d, F.rho, sivivF, dF), bF: boyutsuz(F, sivivF, dF) });
  }
  if (g.tip === 'uclu') {
    /* oksitleyici – yakıt – oksitleyici: iki yan jet ±θ, ortadaki eksenel */
    const dF = g.d * Math.sqrt(2 / g.mom), mF1 = delikDebisi(Cd, alan(dF), F.rho, dp);
    const top = momentumToplami([{ m: mO1, v: vO, aci: th }, { m: mO1, v: vO, aci: -th }, { m: mF1, v: sivivF, aci: 0 }]);
    return bitir(2 * mO1, mF1, { vF: sivivF, dF, delta: top.aci, momOrani: (2 * mO1 * vO) / (mF1 * sivivF), bF: boyutsuz(F, sivivF, dF) });
  }
  if (g.tip === 'pintle') {
    /* radyal: pintle ucundaki n delikten oksitleyici; eksenel: pintle çevresindeki halka yarıktan yakıt */
    const n = V.nPintle, Ar = n * AO, mO = delikDebisi(Cd, Ar, O.rho, dp), Dp = n * g.d / (V.blokaj * Math.PI);
    const Aa = Ar / g.mom, aralik = Aa / (Math.PI * Dp), mF = delikDebisi(Cd, Aa, F.rho, dp);
    const TMR = (mO * vO) / (mF * sivivF);
    return bitir(mO, mF, { vF: sivivF, dF: aralik, Dp, aralik, TMR, koni: pintleAcisi(TMR), koniCheng: pintleAcisiCheng(TMR), bF: boyutsuz(F, sivivF, aralik) });
  }
  if (g.tip === 'kayma' || g.tip === 'girdap') {
    /* yakıt gazsa (H2, CH4): ceket çıkışında ideal gaz, enjeksiyon basıncında; RP-1 sıvı kalır */
    const gazYakit = !!F.M, rhoF = gazYakit ? (V.pc + dp) / (RU / F.M * V.TyakGaz) : F.rho, vF = delikHizi(Cd, dp, rhoF);
    out.gazYakit = gazYakit; out.rhoF = rhoF;
    if (g.tip === 'kayma') {
      /* momentum akısı oranı J = (ρv²)_yak / (ρv²)_oks; oksitleyici postunun basınç düşüşü Δp/J alınır */
      const dpO = dp / g.mom, vOk = delikHizi(Cd, dpO, O.rho), mO = delikDebisi(Cd, AO, O.rho, dpO), mF = mO / C.MR;
      const Af = mF / (rhoF * vF), duvar = 0.15 * g.d, rIc = g.d / 2 + duvar, rDis = Math.sqrt(rIc * rIc + Af / Math.PI);
      const J = (rhoF * vF * vF) / (O.rho * vOk * vOk), WeBagil = weber(gazYakit ? rhoF : gaz.rho, vF - vOk, g.d, O.sigma);
      out.vO = vOk; out.dpO = dpO;
      return bitir(mO, mF, { vF, dF: rDis - rIc, J, hizOrani: vF / vOk, WeBagil, rejimBagil: rejim(WeBagil), halka: { rIc, rDis }, bF: null });
    }
    const K = g.mom, phi = girdapPhi(K), mu = girdapMuKapali(phi), rn = g.d / 2, mO = mu * Math.PI * rn * rn * Math.sqrt(2 * O.rho * dp), mF = mO / C.MR;
    const Vtop = Math.sqrt(2 * dp / O.rho), vEks = mu / phi * Vtop, alfa = girdapAci(phi), rHava = rn * Math.sqrt(1 - phi), film = rn - rHava;
    const Af = mF / (rhoF * vF), duvar = 0.15 * g.d, rIc = rn + duvar, rDis = Math.sqrt(rIc * rIc + Af / Math.PI);
    /* teğet giriş: K = R·r_n/(n·r_g²), R = 2,5 r_n − r_g alınır (oda yarıçapı 2,5 r_n: varsayım) → r_g ikinci derece kökü */
    const nG = V.nGirdap, rOda = 2.5 * rn, rG = (-rn + Math.sqrt(rn * rn + 4 * K * nG * rOda * rn)) / (2 * K * nG);
    out.vO = Vtop; out.dO = film;
    const r = bitir(mO, mF, { vF, dF: rDis - rIc, K, phi, mu, alfa, rHava, film, vEks, vTeget: Math.sqrt(Math.max(0, Vtop * Vtop - vEks * vEks)), rn, rG, rOda, Kgeo: (rOda - rG) * rn / (nG * rG * rG), halka: { rIc, rDis }, bF: null });
    return r;
  }
  /* duş başlığı: paralel eksenel jetler, çarpışma yok */
  const dF = g.d * Math.sqrt((O.rho / F.rho) ** 0.5 / C.MR), mF1 = delikDebisi(Cd, alan(dF), F.rho, dp);
  return bitir(mO1, mF1, { vF: sivivF, dF, delta: 0, bF: boyutsuz(F, sivivF, dF) });
}
