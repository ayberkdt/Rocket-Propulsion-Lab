/* lule.mjs — LÜLE BİÇİMLERİ: geometri kurucuları + yükseklikle başarım (saf modül; THREE yok).
 *
 * Ortak tasarım noktası (gösterim): γ = 1,2, pc = 7 MPa, rt = 0,1 m — Rocket Propulsion Lab nozzle.py
 * örnek durumunun değerleri (tests ve validate-roket-motor.mjs aynı sayılarla karşılaştırır).
 * Ortam basıncı: ABD Standart Atmosferi 1976 (../core/astro-atmosphere.mjs).
 *
 * Tıkaç (aerospike) konturu: dudaktan çıkan her Mach çizgisi boyunca süreklilik. Dudak yarıçapı re, Mach çizgisinin
 * eksenle açısı α = ν(Me) − ν(M) + μ(M); konik şerit alanı π(re² − r²)/sin α, akış bu yüzeyi V·sin μ ile keser:
 *   π(re² − r²)·sin μ / sin α = A*·(A/A*)(M)   ⇒   r²/re² = 1 − (A/A*)(M)·sin α / (ε·sin μ),   x = (re − r)/tan α
 * Bu, Angelino'nun (AIAA J. 2(10), 1964) yaklaşık tıkaç yönteminin biçimidir; burada süreklilikten yeniden türetildi.
 * M = Me'de α = μe ve r = 0 (tam boy uç eksende biter). Doğrusal (düzlemsel) tıkaçta aynı bağıntı yükseklikle:
 *   y/ye = 1 − (A/A*)·sin α/(ε·sin μ). */
import { atmosphere } from '../core/astro-atmosphere.mjs';
import { alanOrani, basincOrani, machAlandan, machBasinctan, prandtlMeyer, machAcisi, itkiKatsayisi, ayrilmaliCF, uyumluEps,
  SUMMERFIELD, raoKontur, konikKontur, mocKontur, yakinsakKontur, iraksamaKatsayisi } from './fizik.mjs';

export const TASARIM = Object.freeze({ g: 1.2, pc: 7e6, rt: 0.1 });
/** Tıkaç ailesinin alt türleri (gezinti maddesi sayısı artmasın diye E-D burada): ?bicim=tikac&alt=… */
export const TIKAC_TURLERI = Object.freeze({ halka: 'Halka aerospike', dogrusal: 'Doğrusal aerospike', kesik: 'Kesik tıkaç', ed: 'Genişleme–sapma (E-D)' });
export const ortamBasinci = hKm => atmosphere(hKm * 1000).p;

/* ── eğik şok: verilen basınç oranında (p2/p1 > 1) dönme açısı θ (radyan). Normal şokun üstünde null. ── */
export function egikSokDonme(M1, g, pOran) {
  const Mn2 = ((pOran - 1) * (g + 1) / (2 * g)) + 1;           // M1² sin² β
  if (Mn2 > M1 * M1) return null;                                // normal şoktan güçlü: Mach diski
  const b = Math.asin(Math.sqrt(Mn2) / M1);
  return Math.atan(2 / Math.tan(b) * (M1 * M1 * Math.sin(b) ** 2 - 1) / (M1 * M1 * (g + Math.cos(2 * b)) + 2));
}
/** Jet sınırının çıkıştaki ilk açısı (radyan, + dışa): az genleşmişte Prandtl–Meyer genleşmesi, aşırı genleşmişte
 *  eğik şokla içe dönüş (jet sınırı pa basıncında). Akış çıkıştan eksenel varsayılır (ideal/çan) ya da θcikis ile. */
export function jetSinirAcisi(Me, g, peOran, paOran, thetaCikis = 0) {
  if (paOran <= 0) return { aci: Math.PI / 2 - machAcisi(Me), tur: 'vakum' };
  const r = peOran / paOran;
  if (Math.abs(r - 1) < 1e-3) return { aci: thetaCikis, tur: 'uyumlu' };
  if (r > 1) {     // az genleşmiş: pe → pa izantropik genleşme
    const Mj = Math.sqrt((2 / (g - 1)) * ((1 / paOran) ** ((g - 1) / g) - 1));
    return { aci: thetaCikis + prandtlMeyer(Mj, g) - prandtlMeyer(Me, g), tur: 'az' };
  }
  const t = egikSokDonme(Me, g, 1 / r);
  return t == null ? { aci: thetaCikis - 0.6, tur: 'mach-diski' } : { aci: thetaCikis - t, tur: 'asiri' };
}

/* ── tıkaç konturları ── */
export function aerospikeKontur({ re, eps, g = TASARIM.g, n = 60, dogrusal = false }) {
  const Me = machAlandan(eps, g, 'ust'), nuE = prandtlMeyer(Me, g), pts = [];
  for (let i = 0; i <= n; i++) {
    const M = 1 + (Me - 1) * (i / n) ** 1.6;
    const nu = prandtlMeyer(M, g), mu = M <= 1 ? Math.PI / 2 : machAcisi(M), a = nuE - nu + mu;
    const oran = Math.max(0, 1 - alanOrani(M, g) * Math.sin(a) / (eps * Math.sin(mu)));
    const r = dogrusal ? re * oran : re * Math.sqrt(oran);
    pts.push({ x: (re - r) / Math.tan(a), r, M, aci: a });
  }
  return { pts, Me, bogazAci: nuE, bogazBosluk: re - pts[0].r };
}

/* ── genişleme–sapma (E-D) lülesi: "içi dışına çevrilmiş" tıkaç ──
 * Boğaz, merkez gövdenin (tabla) kenarı ile dış duvarın dudağı arasındaki halkadır; akış boğazdan DIŞA doğru ν(Me)
 * açısıyla çıkar, tabla kenarındaki merkezli Prandtl–Meyer yelpazesiyle eksenele döner. Yelpazenin her Mach çizgisi
 * tabla kenarından (x = 0, r = ri) dış duvara uzanır; eksenle açısı α = ν(Me) − ν(M) + μ(M). Aerospike ile aynı
 * süreklilik, bu kez dışa doğru:
 *   π(r² − ri²)·sin μ / sin α = A*·(A/A*)(M)   ⇒   r² = ri² + rt²·(A/A*)(M)·sin α / sin μ,   x = (r − ri)/tan α
 * M = 1'de α = ν(Me) + 90° (boğaz çizgisi akıma dik, x < 0: dudak tabladan yukarıdadır); M = Me'de α = μe ve
 * re² = ri² + ε·rt² (akış halkası ε·A*, ortada ri yarıçaplı iz/taban). Tasarım basıncında iç sınır r = ri silindiridir
 * (akış eksenel, tek düze); pa > pe,tasarım iken iç serbest sınır dışa açılır (AÇIK İZ: akış halkası daralır, pe = pa),
 * pa < pe,tasarım iken içe kapanır (KAPALI İZ: taban basıncı ortamdan bağımsız, lüle sabit ε gibi davranır). */
export function edKontur({ rt, eps, g = TASARIM.g, riOran = 1.8, n = 80 }) {
  const Me = machAlandan(eps, g, 'ust'), nuE = prandtlMeyer(Me, g), ri = riOran * rt, pts = [];
  for (let i = 0; i <= n; i++) {
    const M = 1 + (Me - 1) * (i / n) ** 1.6;
    const nu = M <= 1 ? 0 : prandtlMeyer(M, g), mu = M <= 1 ? Math.PI / 2 : machAcisi(M), a = nuE - nu + mu;
    const r = Math.sqrt(ri * ri + rt * rt * alanOrani(M, g) * Math.sin(a) / Math.sin(mu));
    pts.push({ x: (r - ri) * Math.cos(a) / Math.sin(a), r, M, aci: a });
  }
  return { pts, Me, ri, re: Math.sqrt(ri * ri + eps * rt * rt), bogazAci: nuE, epsTaban: riOran * riOran };
}
/** E-D iç serbest sınırının tabla kenarındaki ilk açısı (radyan, + dışa) ve çıkış düzlemindeki yarıçapı (tek boyutlu
 *  süreklilik: akış halkası ε_etkin·A*). Kapalı izde sınır eksene xKapanma'da ulaşır (yalnız ilk açıdan, doğrusal). */
export function edIcSinir(geo, paOran, { g = TASARIM.g, rt = TASARIM.rt } = {}) {
  const Me = geo.ek.Me, peO = basincOrani(Me, g), ri = geo.ek.ri;
  if (paOran > peO) {                                   // açık iz: yelpaze Ma'da (p = pa) biter
    const Ma = machBasinctan(paOran, g), epsE = alanOrani(Ma, g);
    return { tur: 'acik', aci: prandtlMeyer(Me, g) - prandtlMeyer(Ma, g), Ma, epsEtkin: epsE, rCikis: Math.sqrt(Math.max(ri * ri, geo.re * geo.re - epsE * rt * rt)), xKapanma: null };
  }
  const Ma = paOran > 0 ? machBasinctan(paOran, g) : Infinity, numax = (Math.PI / 2) * (Math.sqrt((g + 1) / (g - 1)) - 1);
  const aci = prandtlMeyer(Me, g) - (Number.isFinite(Ma) ? prandtlMeyer(Ma, g) : numax);                     // ≤ 0: içe
  const xK = aci < -1e-6 ? ri / Math.tan(-aci) : Infinity;
  return { tur: 'kapali', aci, Ma, epsEtkin: geo.eps, rCikis: xK < geo.L ? 0 : ri * (1 - geo.L / xK), xKapanma: xK };
}

/* ── jet şok hücresi (çan lülelerde çıkış sonrası gösterim; roket_yakit_plum/plum-model.mjs ile aynı bağıntı) ──
 * Tam genişlemiş jet: Mj = M(pa/pc) (izantropik), çap Dj = De·√((A/A*)(Mj)/(A/A*)(Me)); doğrusal girdap tabakası
 * kuramı (Prandtl–Pack): hücre boyu Ls = (π/j01)·Dj·√(Mj² − 1), j01 = 2,404826 (J0'ın ilk sıfırı) → π/j01 = 1,3064. */
export const PACK = Math.PI / 2.404825557695773;
export function jetHucresi(Me, g, paOran, re) {
  if (!(paOran > 0) || !(paOran < 1)) return null;
  const Mj = machBasinctan(paOran, g); if (!(Mj > 1)) return null;
  const Dj = 2 * re * Math.sqrt(alanOrani(Mj, g) / alanOrani(Me, g));
  return { Mj, Dj, Ls: PACK * Dj * Math.sqrt(Mj * Mj - 1) };
}

/* ── biçim kataloğu: her biri { kontur [[x, r]], yakinsak, … } ── */
export const BICIMLER = Object.freeze({
  konik: { ad: 'Konik lüle 15°', eps: 25 },
  rao: { ad: 'Rao çanı (%80)', eps: 25 },
  ideal: { ad: 'İdeal (MOC)', eps: 25 },
  ciftcan: { ad: 'Çift çan', eps1: 15, eps: 45 },
  uzayan: { ad: 'Uzatılabilir', eps1: 25, eps: 90 },
  tikac: { ad: 'Tıkaç ve aerospike', eps: 25 },
  rde: { ad: 'Dönen patlama (RDE)', eps: 8 },
});

/** Bir biçimin geometrisi (m). Ekstra parçalar `ic` (tıkaç gövdesi) ve `uzanti` (uzatılabilir etek) alanlarında. */
export function bicimGeometrisi(ad, { rt = TASARIM.rt, g = TASARIM.g, eps = null, alt = 'halka' } = {}) {
  const B = BICIMLER[ad]; const E = eps ?? B.eps;
  const yak = yakinsakKontur({ rt });
  if (ad === 'konik') { const k = konikKontur({ rt, eps: E }); return { tur: 'kapali', yakinsak: yak, kontur: k.pts, eps: E, L: k.L, re: k.re, lambda: iraksamaKatsayisi(15), cikisAci: 15, ek: k }; }
  if (ad === 'rao') { const r = raoKontur({ rt, eps: E }); return { tur: 'kapali', yakinsak: yak, kontur: r.pts, eps: E, L: r.L, re: r.re, lambda: iraksamaKatsayisi(0.5 * (r.thetaN + r.thetaE)), cikisAci: r.thetaE, ek: r }; }
  if (ad === 'ideal') { const m = mocKontur({ rt, eps: E, g, N: 24 }); return { tur: 'kapali', yakinsak: yak, kontur: m.pts, eps: E, L: m.L, re: m.re, lambda: 1, cikisAci: 0, ek: m }; }
  if (ad === 'ciftcan') {
    const r1 = raoKontur({ rt, eps: B.eps1 }), re2 = rt * Math.sqrt(E);
    /* uzantı: dönüm noktasında açı θe1 + 10° (duvar açısı sıçraması), çıkışta 6°; ikinci derece Bézier */
    const [xI, rI] = r1.pts.at(-1), tK = (r1.thetaE + 10) * Math.PI / 180, tE = 6 * Math.PI / 180;
    const Lext = (re2 - rI) / Math.tan(0.5 * (tK + tE));
    const m1 = Math.tan(tK), m2 = Math.tan(tE), xE = xI + Lext;
    const xQ = (re2 - rI + m1 * xI - m2 * xE) / (m1 - m2), rQ = rI + m1 * (xQ - xI);
    const ext = []; for (let i = 1; i <= 40; i++) { const s = i / 40; ext.push([(1 - s) ** 2 * xI + 2 * (1 - s) * s * xQ + s * s * xE, (1 - s) ** 2 * rI + 2 * (1 - s) * s * rQ + s * s * re2]); }
    return { tur: 'kapali', yakinsak: yak, kontur: [...r1.pts, ...ext], eps: E, eps1: B.eps1, L: xE, re: re2, xDonum: xI, lambda: iraksamaKatsayisi(0.5 * (r1.thetaN + 6)), cikisAci: 6, ek: { r1, xQ, rQ, tK } };
  }
  if (ad === 'uzayan') {
    const r = raoKontur({ rt, eps: E }), re1 = rt * Math.sqrt(B.eps1);
    const i1 = r.pts.findIndex(p => p[1] >= re1);
    return { tur: 'kapali', yakinsak: yak, kontur: r.pts.slice(0, i1 + 1), uzanti: r.pts.slice(i1), eps: E, eps1: B.eps1, L: r.L, L1: r.pts[i1][0], re: r.re, lambda: iraksamaKatsayisi(0.5 * (r.thetaN + r.thetaE)), cikisAci: r.thetaE, ek: r };
  }
  if (ad === 'tikac' && alt === 'ed') {
    const ed = edKontur({ rt, eps: E, g });
    /* merkez gövde (tabla): enjektörden inen sap (0,45 rt), kenara (x = 0, r = ri) içbükey açılır; taban düz (gösterim) */
    const xB = ed.pts[0].x, Lc = 2.6 * rt, sap = 0.45 * rt, tabla = [[xB - Lc, sap], [xB - 0.9 * rt, sap]];
    for (let i = 1; i <= 16; i++) { const u = i / 16; tabla.push([xB - 0.9 * rt + (0.9 * rt - xB) * u, sap + (ed.ri - sap) * u ** 2.2]); }
    return { tur: 'ed', alt, kontur: ed.pts.map(p => [p.x, p.r]), ic: [], tabla, eps: E, re: ed.re, ri: ed.ri, rc: ed.pts[0].r, xBogaz: xB, xEnjektor: xB - Lc, L: ed.pts.at(-1).x, bogazAci: ed.bogazAci, epsTaban: ed.epsTaban, lambda: 1, cikisAci: 0, ek: ed };
  }
  if (ad === 'tikac') {
    const re = rt * Math.sqrt(E) * 1.0, dog = alt === 'dogrusal';
    const sp = aerospikeKontur({ re, eps: E, g, dogrusal: dog });
    const kes = alt === 'kesik' ? 0.25 : 1;                        // kesik tıkaç: tam boyun %25'i
    const Ltam = sp.pts.at(-1).x, Lkes = sp.pts[0].x + (Ltam - sp.pts[0].x) * kes;
    const ic = sp.pts.filter(p => p.x <= Lkes + 1e-12).map(p => [p.x, p.r]);
    return { tur: 'tikac', alt, kontur: [], ic, eps: E, re, L: Lkes, Ltam, kesik: alt === 'kesik', dogrusal: dog, bogazAci: sp.bogazAci, lambda: 1, cikisAci: 0, ek: sp };
  }
  if (ad === 'rde') {
    const Ro = 0.075, Ri = 0.065, Lc = 0.11;                       // halka kanal (gösterim boyutu, m)
    return { tur: 'rde', Ro, Ri, Lc, eps: E, kontur: [], ek: {} };
  }
  throw new Error(`bilinmeyen biçim: ${ad}`);
}

/* ── yükseklikle itki katsayısı ── */
/** İdeal zarf: her yükseklikte uyumlu genleşme (pe = pa) — ulaşılabilecek üst sınır (vakumda sonsuz ε gerekir; burada
 *  ε ≤ epsUst ile kırpılır). */
export function idealZarfCF(hKm, { g = TASARIM.g, pc = TASARIM.pc, epsUst = 400 } = {}) {
  const pa = ortamBasinci(hKm), e = Math.min(epsUst, pa > 0 ? uyumluEps(g, pc, pa) : epsUst);
  return itkiKatsayisi(g, Math.max(1.0001, e), pc, pa).CF;
}
/** Biçim ve yükseklik → { CF, rejim, pe, pa, ayrik, epsEtkin, … }. λ (ıraksama) itki katsayısının momentum terimine uygulanır. */
export function bicimCF(ad, geo, hKm, { g = TASARIM.g, pc = TASARIM.pc, tabanOran = null } = {}) {
  const pa = ortamBasinci(hKm), lam = geo.lambda ?? 1;
  const sabit = (eps, ayrilma = true) => {
    const r = ayrilma ? ayrilmaliCF(g, eps, pc, pa) : { ...itkiKatsayisi(g, eps, pc, pa), ayrik: false, epsAyrilma: eps };
    const tam = itkiKatsayisi(g, eps, pc, pa);
    return { ...r, CF: r.CF - (1 - lam) * r.CFmomentum, pe: tam.pe, peOran: tam.peOran, Me: tam.Me };
  };
  let s, epsEtkin = geo.eps, mod = '';
  if (ad === 'ciftcan') {
    const tam = itkiKatsayisi(g, geo.eps, pc, pa);
    if (tam.pe > SUMMERFIELD * pa) { s = sabit(geo.eps); mod = 'tam çan (yüksek irtifa)'; }
    else { s = sabit(geo.eps1); epsEtkin = geo.eps1; mod = 'dönümde ayrılma (alçak)'; s.ayrik = true; s.epsAyrilma = geo.eps1; }
  } else if (ad === 'uzayan') {
    const a = sabit(geo.eps1), b = sabit(geo.eps);
    if (b.CF > a.CF) { s = b; mod = 'uzantı açık'; } else { s = a; epsEtkin = geo.eps1; mod = 'uzantı kapalı'; }
  } else if (ad === 'tikac' || ad === 'rde') {
    /* ideal dengeleme: tasarım basıncının üstündeki ortamda serbest jet sınırı pe = pa'ya ayarlanır (kayıpsız sınır);
       altında sabit ε gibi davranır. Kesik tıkaçta taban basıncı katkısı yok sayılır (alt sınır). */
    const peD = basincOrani(machAlandan(geo.eps, g, 'ust'), g) * pc;
    if (pa > peD) { epsEtkin = uyumluEps(g, pc, pa); s = { ...itkiKatsayisi(g, epsEtkin, pc, pa), ayrik: false }; mod = 'dengeleme (pe = pa)'; }
    else { s = { ...itkiKatsayisi(g, geo.eps, pc, pa), ayrik: false }; mod = 'sabit ε (tasarım üstü)'; }
    if (geo.kesik) s = { ...s, CF: s.CF * 0.985 }; // kesik tıkaç: momentum kaybı payı %1,5 (gösterim varsayımı)
    if (geo.tur === 'ed') {
      /* E-D: açık izde (pa > pe,tasarım) çıkış düzleminde iz bölgesi (ε + ε_taban − ε_etkin)·A* kadardır; iz basıncı
         pb = tabanOran·pa ise (emme/aspirasyon: tabanOran < 1) kontrol hacminden ΔCF = −(1 − pb/pa)·(pa/pc)·(iz alanı/A*).
         tabanOran = 1 ideal dengelemedir (aerospike ile aynı zarf). Kapalı izde taban itkisi sayılmaz (alt sınır). */
      const tO = tabanOran ?? 1, acik = pa > peD, izAlan = acik ? geo.eps + geo.epsTaban - epsEtkin : 0;
      s = { ...s, CF: s.CF - (1 - tO) * (pa / pc) * izAlan, izAlan, emmeKaybi: (1 - tO) * (pa / pc) * izAlan };
      mod = acik ? 'açık iz (pe = pa)' : 'kapalı iz (sabit ε)';
    }
    s.pe = Math.max(pa, peD); s.peOran = s.pe / pc;
  } else s = sabit(geo.eps);
  const peTam = (ad === 'tikac' || ad === 'rde') ? s.pe : itkiKatsayisi(g, epsEtkin, pc, pa).pe;
  const oran = pa > 0 ? peTam / pa : Infinity;
  const rejim = s.ayrik ? 'ayrılmış akış' : !(pa > 0) ? 'vakum' : Math.abs(oran - 1) < 0.03 ? 'uyumlu genleşme' : oran > 1 ? 'az genleşmiş' : 'aşırı genleşmiş';
  return { ...s, pa, epsEtkin, rejim, mod, peTam, oran };
}
/** Yükseklik taraması (çizim + doğrulayıcı için). */
export function cfEgrisi(ad, geo, { h0 = 0, h1 = 80, n = 161, ...o } = {}) {
  const out = [];
  for (let i = 0; i < n; i++) { const h = h0 + (h1 - h0) * i / (n - 1); out.push({ h, ...bicimCF(ad, geo, h, o) }); }
  return out;
}
