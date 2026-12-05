/* model.mjs — İLERİ LÜLE VE MOTOR MİMARİLERİ: saf fizik modeli (THREE yok, DOM yok; denetim.mjs Node'da sınar).
 *
 * Bütün akış bağıntıları ../roket_motor_ortak/{fizik,lule}.mjs'ten gelir; burada yalnız bu sayfanın motorlarına
 * özgü bağlama ve görüntüye gereken türetilmiş büyüklükler var. Her sayı ya kaynaklıdır (KAYNAK, erişim tarihiyle)
 * ya da yanında `gösterim` / `varsayım` yazar.
 *
 * Ortak tasarım noktası (gösterim): γ = 1,2, pc = 7 MPa — roket_motor_ortak/lule.mjs TASARIM (Rocket Propulsion Lab
 * nozzle.py örnek durumu). Doğrusal aerospike XRS-2200 kaynaklı pc ve ε ile kurulur. Ortam: ABD 1976 (ortamBasinci).
 *
 * Eksen: kontur fonksiyonları [x, r] verir, x akış yönünde; 3B'de y = −x (motor dik, plüm −Y). */
import { TASARIM, bicimGeometrisi, bicimCF, idealZarfCF, ortamBasinci, edIcSinir, aerospikeKontur, jetHucresi } from '../roket_motor_ortak/lule.mjs';
import { itkiKatsayisi, machAlandan, prandtlMeyer, machPM, machBasinctan, alanOrani, uyumluEps, SUMMERFIELD, raoKontur, konturR, basincOrani } from '../roket_motor_ortak/fizik.mjs';

export const ERISIM = '04.12.2026';
export const G = TASARIM.g;
export const PC0 = TASARIM.pc;
const D2R = Math.PI / 180;
export const NU_MAX = (g = G) => (Math.PI / 2) * (Math.sqrt((g + 1) / (g - 1)) - 1);

/* ── kaynaklar (bu oturumda okundu, erişim 04.12.2026) ── */
export const KAYNAK = Object.freeze({
  xrs: { ad: 'Wikipedia “Rocketdyne XRS-2200”', erisim: ERISIM, deger: 'deniz seviyesi 909 kN / 339 s, vakum 1184 kN / 439 s, pc 58 bar, lüle oranı 58:1, LOX/LH₂, gaz jeneratörü, boy 2,01 m' },
  aerospike: { ad: 'Wikipedia “Aerospike engine”', erisim: ERISIM, deger: 'tıkaç sanal çanın bir yanı, öbür yanı dış hava; kesik tıkaçta az gaz üflemek (taban kanaması) aynı etkiyi verir; XRS-2200 909,3 kN / 339 s (deniz), 1184,3 kN / 436,5 s (vakum); doğrusal dizilimde tek tek kısma ile yönlendirme' },
  rde: { ad: 'Wikipedia “Rotating detonation engine”', erisim: ERISIM, deger: 'NASA RDRE 25 Ocak 2023 18 kN; 20 Aralık 2023 251 s, 26 kN üstü. JAXA S-520-31 (26 Temmuz 2021, ikinci kademe): 500 N sınıfı, ortalama 518 N, Isp 290 s, gaz CH₄/O₂' },
  rl10: { ad: 'Wikipedia “RL10”', erisim: ERISIM, deger: 'RL10B-2: vakum 110,1 kN, Isp 465,5 s, alan oranı 280:1, karbon–karbon uzatılabilir lüle, boy 2,2 m (kapalı) → 4,15 m (açık), çap 2,15 m' },
  lule: { ad: 'Wikipedia “Rocket engine nozzle”', erisim: ERISIM, deger: 'ayrılma çoğunlukla pe ortamın %30–45’ine inince; çift çan / basamaklı lüle denetimli ayrılma sınıfı; E-D lülesi merkez gövdeyle saptırılan radyal dış akış' },
});

/* ── 1. bölümler (gezinti ≤ 7) ── */
export const BOLUMLER = Object.freeze([
  { id: 'halka', kisa: 'Halka aerospike' },
  { id: 'dogrusal', kisa: 'Doğrusal aerospike' },
  { id: 'ciftcan', kisa: 'Çift çan' },
  { id: 'ed', kisa: 'E-D lüle' },
  { id: 'uzayan', kisa: 'Uzayan lüle' },
  { id: 'rde', kisa: 'RDE' },
  { id: 'karsilastirma', kisa: 'Karşılaştırma' },
]);

/* ── 2. motor tanımları ── */
/** Hücre çıkışında akışın eksene göre içe açısı (gösterim varsayımı): hücreler kendi içinde Mc'ye genleşir, kalan dönüş
 *  tıkaçtadır (iç–dış genleşmeli tıkaç). Tam izantropik dudak (M = 1) ε = 25'te 86,5°, ε = 58'de 98° ister. */
export const HUCRE_ACI = Object.freeze({ halka: 35 * D2R, dogrusal: 30 * D2R });
export const KESIK = 0.25;                         // kesik tıkaç: tam boyun %25'i (lule.mjs 'kesik' ile aynı)
export const XRS = Object.freeze({ pc: 5.8e6, eps: 58, boy: 2.01 });   // KAYNAK.xrs
export const RL10 = Object.freeze({ eps: 280, cap: 2.15, boyKapali: 2.2, boyAcik: 4.15 });   // KAYNAK.rl10
export const RDE = Object.freeze({ D: 2000, n: 2, Ro: 0.075, Ri: 0.065, Lc: 0.11, eps: 8 });  // D varsayım; boyutlar lule.mjs 'rde' gösterimi

/** Hücreli tıkaç: tam kontur + hücre çıkışındaki Mach çizgisi + kesik boy. re (m), eps, dogrusal. */
export function hucreliTikac({ re = 0.5, eps = 25, g = G, dogrusal = false, hucreAci = HUCRE_ACI.halka, kesik = KESIK } = {}) {
  const sp = aerospikeKontur({ re, eps, g, dogrusal, n: 90 });
  const nuE = prandtlMeyer(sp.Me, g), Mc = machPM(Math.max(1e-6, nuE - hucreAci), g);
  const Ltam = sp.pts.at(-1).x, Lkes = Ltam * kesik;
  /* hücre çıkışı: konturun M = Mc noktası (dudaktan çıkan Mach çizgisi bu noktada tıkaca değer) */
  let i0 = sp.pts.findIndex(p => p.M >= Mc); if (i0 < 0) i0 = 0;
  const ic = sp.pts.slice(i0).filter(p => p.x <= Lkes + 1e-12).map(p => [p.x, p.r]);
  const son = sp.pts.filter(p => p.x <= Lkes + 1e-12).at(-1);
  return { sp, Me: sp.Me, nuE, Mc, epsHucre: alanOrani(Mc, g), hucre: { x: sp.pts[i0].x, r: sp.pts[i0].r }, ic, Ltam, Lkes, rTaban: son.r, re, eps, dogrusal,
    geo: { tur: 'tikac', alt: dogrusal ? 'dogrusal' : 'halka', eps, re, kesik: true, dogrusal, lambda: 1, L: Lkes, Ltam } };
}

/** Tıkaç dış serbest sınırı (dudaktan): ilk açı θ0 = ν(Ma) − ν(Me) (+ dışa). pa > pe,t: içe (tıkaca yaslanır);
 *  pa < pe,t: dışa açılır; vakumda ν_max − ν(Me). Tam boy ucunda (x = Ltam) sınır yarıçapı: süreklilik, akış halkası
 *  ε_a·A* (halka: r² = re²·ε_a/ε, doğrusal: y = ye·ε_a/ε). ε_a = uyumlu ε, 400'de kırpılır (gösterim üst sınırı). */
export function tikacSiniri(T, paOran, g = G) {
  const Ma = paOran > 0 ? machBasinctan(paOran, g) : Infinity;
  const nuA = Number.isFinite(Ma) ? prandtlMeyer(Ma, g) : NU_MAX(g);
  const aci = nuA - T.nuE;
  const epsA = paOran > 0 ? Math.min(400, alanOrani(Ma, g)) : 400;
  const k = epsA / T.eps;
  const rSon = T.dogrusal ? T.re * k : T.re * Math.sqrt(k);
  const peT = basincOrani(T.Me, g);
  const tur = !(paOran > 0) ? 'vakum' : Math.abs(paOran / peT - 1) < 0.03 ? 'tasarim' : paOran > peT ? 'dengeleme' : 'az';
  return { Ma, aci, epsA, rSon, tur };
}

/** Sınır eğrisi [x, r] örnekleri (ikinci derece Bézier: dudakta θ0 teğet, Ltam'da eksenel). Görüntü yarıçapı
 *  rUst ile kırpılır (gösterim). */
export function sinirEgrisi(T, S, n = 16, rUst = 2.4) {
  const L = T.Ltam, r0 = T.re, r2 = Math.min(rUst * T.re, S.rSon), t = Math.tan(S.aci);
  let x1 = Math.abs(t) > 1e-4 ? (r2 - r0) / t : L / 2;
  if (!(x1 > 0.04 * L)) x1 = 0.04 * L; if (x1 > 0.96 * L) x1 = 0.96 * L;
  const P1 = [x1, r2];
  const out = [];
  for (let i = 0; i < n; i++) { const s = i / (n - 1), a = (1 - s) ** 2, b = 2 * (1 - s) * s, c = s * s; out.push([b * P1[0] + c * L, a * r0 + b * P1[1] + c * r2]); }
  return out;
}

/* ── 3. irtifa ve itki katsayısı: bu motor / ideal zarf / aynı ε'lu sabit çan ── */
const raoOnbellek = new Map();
export function sabitCan(eps) { if (!raoOnbellek.has(eps)) raoOnbellek.set(eps, bicimGeometrisi('rao', { eps })); return raoOnbellek.get(eps); }

let _halka = null, _dog = null, _cc = null, _ed = null, _uz = null, _rde = null;
export const halka = () => _halka ??= hucreliTikac({ re: 0.5, eps: 25, hucreAci: HUCRE_ACI.halka });
export const dogrusal = () => _dog ??= hucreliTikac({ re: 0.42, eps: XRS.eps, dogrusal: true, hucreAci: HUCRE_ACI.dogrusal });
export const ciftcan = () => _cc ??= bicimGeometrisi('ciftcan');
export const ed = () => _ed ??= bicimGeometrisi('tikac', { alt: 'ed' });
export const rde = () => _rde ??= { ...bicimGeometrisi('rde'), ...RDE, tur: 'rde', lambda: 1 };

/** RL10B-2 sınıfı uzayan lüle: çap ve iki boy kaynaklı. rt çaptan (re = çap/2, ε = 280), etek boyu = açık − kapalı
 *  boy (1,95 m); sabit lülenin sonu x1 = L − 1,95 m'de → ε1 bu kesitten TÜRETİLİR. Etek iki eş boylu iç içe kesite
 *  bölünür (gösterim): kapalıyken A bir boy, B iki boy yukarıdadır; toplam kısalma yine 1,95 m. */
export function uzayan() {
  if (_uz) return _uz;
  const re = RL10.cap / 2, rt = re / Math.sqrt(RL10.eps);
  const r = raoKontur({ rt, eps: RL10.eps });
  const Lext = RL10.boyAcik - RL10.boyKapali, x1 = r.L - Lext, r1 = konturR(r.pts, x1), eps1 = (r1 / rt) ** 2;
  const xA = x1 + Lext / 2;
  const kes = (a, b) => { const o = r.pts.filter(p => p[0] > a && p[0] < b); return [[a, konturR(r.pts, a)], ...o, [b, konturR(r.pts, b)]]; };
  _uz = { tur: 'kapali', rt, re, L: r.L, eps: RL10.eps, eps1, x1, xA, Lext, lambda: 1, ek: r,
    sabit: kes(0, x1), etekA: kes(x1, xA), etekB: kes(xA, r.L), cfGeo: { eps: RL10.eps, eps1, lambda: (1 + Math.cos(0.5 * (r.thetaN + r.thetaE) * D2R)) / 2 } };
  return _uz;
}

/** Bölüm → itki katsayısı özeti. k: kısma (pc = k·pc0). `can`: aynı ε'lu sabit Rao çanı (uzayanda ε1: etek açılmasaydı). */
export function cfOzet(id, hKm, k = 1) {
  const pa = ortamBasinci(hKm);
  if (id === 'halka' || id === 'dogrusal') {
    const T = id === 'halka' ? halka() : dogrusal(), pc = (id === 'dogrusal' ? XRS.pc : PC0) * k;
    const s = bicimCF('tikac', T.geo, hKm, { pc });
    const can = bicimCF('rao', sabitCan(T.eps), hKm, { pc });
    return { pa, pc, CF: s.CF, ideal: idealZarfCF(hKm, { pc }), can: can.CF, canRejim: can.rejim, mod: s.mod, sinir: tikacSiniri(T, pa / pc), eps: T.eps, epsEtkin: s.epsEtkin };
  }
  if (id === 'ciftcan') {
    const geo = ciftcan(), pc = PC0 * k, s = bicimCF('ciftcan', geo, hKm, { pc }), can = bicimCF('rao', sabitCan(geo.eps), hKm, { pc });
    return { pa, pc, CF: s.CF, ideal: idealZarfCF(hKm, { pc }), can: can.CF, canRejim: can.rejim, mod: s.mod, eps: geo.eps, epsEtkin: s.epsEtkin, ayrik: !!s.ayrik, gecis: ciftcanGecis(k) };
  }
  if (id === 'ed') {
    const geo = ed(), pc = PC0 * k, s = bicimCF('tikac', geo, hKm, { pc, tabanOran: 1 }), can = bicimCF('rao', sabitCan(geo.eps), hKm, { pc });
    return { pa, pc, CF: s.CF, ideal: idealZarfCF(hKm, { pc }), can: can.CF, canRejim: can.rejim, mod: s.mod, eps: geo.eps, epsEtkin: s.epsEtkin, iz: edIcSinir(geo, pa / pc, { g: G, rt: TASARIM.rt }) };
  }
  if (id === 'uzayan') {
    const U = uzayan(), pc = PC0 * k, s = bicimCF('uzayan', U.cfGeo, hKm, { pc }), can = bicimCF('rao', { eps: U.eps1, lambda: U.cfGeo.lambda }, hKm, { pc });   // karşılaştırma: etek hiç açılmasaydı (ε1 sabit)
    return { pa, pc, CF: s.CF, ideal: idealZarfCF(hKm, { pc }), can: can.CF, canRejim: can.rejim, mod: s.mod, eps: U.eps, epsEtkin: s.epsEtkin, acik: uzayanAcik(hKm, k), hAc: uzayanAcilma(k) };
  }
  if (id === 'rde') {
    const geo = rde(), pc = PC0 * k, s = bicimCF('rde', geo, hKm, { pc }), can = bicimCF('rao', sabitCan(geo.eps), hKm, { pc });
    return { pa, pc, CF: s.CF, ideal: idealZarfCF(hKm, { pc }), can: can.CF, canRejim: can.rejim, mod: s.mod, eps: geo.eps, epsEtkin: s.epsEtkin, dalga: rdeDalga() };
  }
  return { pa, pc: PC0 * k, CF: NaN, ideal: idealZarfCF(hKm, { pc: PC0 * k }), can: NaN, mod: '' };
}

/** CF–irtifa eğrisi (grafik): [{ h, CF, ideal, can }]. */
export function cfEgrisiBolum(id, k = 1, { h0 = 0, h1 = 80, n = 81 } = {}) {
  const o = []; for (let i = 0; i < n; i++) { const h = h0 + (h1 - h0) * i / (n - 1), s = cfOzet(id, h, k); o.push({ h, CF: s.CF, ideal: s.ideal, can: s.can }); }
  return o;
}

/** İkiye bölme: f(h) işaret değiştirdiği irtifa (km). */
function kok(f, a = 0, b = 80) { let fa = f(a); if (fa * f(b) > 0) return null; for (let i = 0; i < 60; i++) { const m = 0.5 * (a + b), fm = f(m); if (fa * fm <= 0) b = m; else { a = m; fa = fm; } } return 0.5 * (a + b); }

/** Çift çan kip geçişi: tam çanın çıkış basıncı Summerfield sınırına (0,4·pa) eşitlendiği irtifa. */
export function ciftcanGecis(k = 1) {
  const geo = ciftcan(), pe = itkiKatsayisi(G, geo.eps, PC0 * k, 0).pe;
  return kok(h => pe - SUMMERFIELD * ortamBasinci(h));
}
/** Çift çan görünür ayrılma konumu: 0 → dönüm noktası, 1 → çıkış. Geçiş gerçekte ms sürer; görüntüde ±0,3 km
 *  bandına yayıldı (gösterim). */
export function ciftcanAyrilma(hKm, k = 1) {
  const h = ciftcanGecis(k); if (h == null) return 1;
  const u = Math.min(1, Math.max(0, (hKm - (h - 0.3)) / 0.6)); return u * u * (3 - 2 * u);
}

/** Uzayan lüle: CF(ε) > CF(ε1) olduğu ilk irtifa (en iyi açılma varsayımı, lule.mjs bicimCF ile aynı karar). */
export function uzayanAcilma(k = 1) {
  const U = uzayan(), pc = PC0 * k;
  return kok(h => bicimCF('uzayan', U.cfGeo, h, { pc }).mod === 'uzantı açık' ? 1 : -1);
}
/** Açılma oranı 0…1 (görüntü: açılma 2 km'lik irtifa bandına yayıldı, gösterim; gerçekte ateşleme öncesi açılır). */
export function uzayanAcik(hKm, k = 1) {
  const h = uzayanAcilma(k); if (h == null) return 1;
  const u = Math.min(1, Math.max(0, (hKm - (h - 2)) / 2)); return u * u * (3 - 2 * u);
}

/* ── 4. dönen patlama: dalga frekansı ── */
/** f = n·D / (2π·r_ort). D varsayım (2000 m/s). Görüntüde dalga ağır çekimde döner (aDonus Hz). */
export function rdeDalga({ D = RDE.D, n = RDE.n, Ro = RDE.Ro, Ri = RDE.Ri } = {}, gorsel = 0.5) {
  const rOrt = 0.5 * (Ro + Ri), f = n * D / (2 * Math.PI * rOrt);
  return { D, n, rOrt, f, periyot: 1 / f, turHz: f / n, gorselHz: gorsel, agirCekim: (f / n) / gorsel };
}
/** Ters: ölçülen frekans ve dalga sayısından dalga hızı. */
export const rdeHizi = (f, n, rOrt) => f * 2 * Math.PI * rOrt / n;

/* ── 5. doğrusal aerospike: ayrımlı kısma (gösterim) ── */
/** Sol/sağ rampa hücre sırası kısması: ortalama k, fark ±a·sin(2π t / T). Toplam itki ortalamayla korunur; yunuslama
 *  momenti M = (F_sağ − F_sol)·d (d: rampa itki merkezinin eksenden uzaklığı, geometriden). */
export function ayrimliKisma(t, { k = 1, a = 0.12, T = 6, F = 909e3, d = 0.3 } = {}) {
  const s = a * Math.sin(2 * Math.PI * t / T), sol = k * (1 - s), sag = k * (1 + s);
  const Fsol = 0.5 * F * sol, Fsag = 0.5 * F * sag;
  return { sol, sag, Fsol, Fsag, toplam: Fsol + Fsag, moment: (Fsag - Fsol) * d };
}

/* ── 6. plüm hücre boyu (görüntü için, lule.mjs jetHucresi) ── */
export function hucreBoyu(Me, paOran, re, g = G) {
  const j = jetHucresi(Me, g, paOran, re); return j ? j.Ls : 4 * re;
}

export { ondalik } from '../roket_motor_ortak/renk.mjs';
export { ortamBasinci, idealZarfCF, machAlandan, prandtlMeyer, uyumluEps, konturR, edIcSinir, basincOrani, itkiKatsayisi, SUMMERFIELD };
