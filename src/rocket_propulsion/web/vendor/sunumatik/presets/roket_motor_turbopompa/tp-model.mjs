/* tp-model.mjs — TURBOPOMPA FİZİĞİ, saf modül (THREE yok, DOM yok). Sayfa da denetim.mjs de BURADAN hesaplar.
 *
 * Bağıntılar
 *   basma yüksekliği        H = Δp / (ρ g)
 *   Euler türbomakine       g H_th = u2·cu2 − u1·cu1            (girişte ön dönme yok: cu1 = 0)
 *   çıkış hız üçgeni        cm2 = Q / (2π r2 b2),  cu2 = σ·u2 − cm2 / tan β2   (σ: kayma katsayısı)
 *   kayma katsayısı         σ = 1 − √(sin β2) / Z^0,7           — Wiesner (1967) biçimi; BU OTURUMDA KAYNAKTAN
 *                           OKUNMADI (ders kitabı biçimi), bu yüzden arayüzde "varsayım" etiketlidir.
 *   özgül hız               ωs = ω √Q / (g H)^0,75 (boyutsuz, SI) ;  Ns(ABD) = N[dev/dk] √Q[gpm] / H[ft]^0,75
 *   emme özgül hızı         Nss(ABD) = N √Q[gpm] / NPSH[ft]^0,75   → NPSH_gerekli = (N √Q / Nss)^(4/3)
 *                           (tanımlar: NASA SP-8109 Denk. 1 ve 8; [RPL] propulsion/turbopump.py ile aynı birimler)
 *   NPSH_mevcut             (p_giriş − p_buhar)/(ρ g) + v²/(2g)   (p_giriş statik; toplam basınç − buhar basıncı)
 *   Thoma sayısı            σ_Th = NPSH / H (kademe başına)
 *   pompa gücü              P = ṁ Δp / (ρ η)                      (fizik.mjs pompaIsi ile AYNI bağıntı)
 *   benzerlik yasaları      Q ∝ N, H ∝ N², P ∝ N³  (verim yalnız Q/N'ye bağlı alındığı için burada tam sağlanır)
 *   impuls türbini          c0 = √(2 cp T0 (1 − PR^(−(γ−1)/γ))), c1 = φn c0, w = u (1 + kb)(c1 cos α1 − u)
 *                           η = w / (c0²/2) → türbin özgül işi fizik.mjs turbinIsi({ etaT: η, … }) ile aynı sayı
 *   eksenel itki            çark yüzlerinde zorlanmış girdap: p(r) = p2 − ρ (kω)² (r2² − r²)/2,  k = 0,5 (varsayım)
 *
 * Akışkan özellikleri: doymuş sıvı satırları NIST Chemistry WebBook (SRD 69) — [RPL] D:\Rocket Propulsion Lab
 *   tests/reference_data/nist_real_fluids.json (erişim 2026-10-25), bu oturumda o dosyadan okundu. Ara sıcaklıkta
 *   buhar basıncı ln p – 1/T doğrusal, yoğunluk T'de doğrusal ara değerle bulunur (denetim: O2 90 K, NIST 0,0993503
 *   MPa — WebBook SatP sorgusu, 2026-11-14'te okundu). RP-1: NIST'te yok; yoğunluk 810 kg/m³ (cevrim.mjs, Wikipedia
 *   "RP-1"), buhar basıncı 2 kPa DERS KİTABI YAKLAŞIK DEĞERİ, KAYNAKTAN OKUNMADI.
 * Gerçek motor kapısı: RS-25 HPFTP/HPOTP devir, güç, giriş/çıkış basıncı — cevrim.mjs (Wikipedia "RS-25"). */
import { G0, turbinIsi, pompaIsi } from '../roket_motor_ortak/fizik.mjs';
import { MOTORLAR, CEVRIMLER } from '../roket_motor_ortak/cevrim.mjs';

export { G0 };
export const GPM = 6.309020e-5, FT = 0.3048;                  // NIST SP 811 B.9 ([RPL] turbopump.py ile aynı sabitler)
export const D2R = Math.PI / 180;
/** ωs (boyutsuz) → Ns (ABD: dev/dk, gpm, ft). Çarpan ≈ 2733. */
export const NS_CARPAN = (60 / (2 * Math.PI)) * G0 ** 0.75 * FT ** 0.75 / Math.sqrt(GPM);
export const SP8109_NS_ARALIGI = [450, 2100];                  // uçmuş santrifüj pompalar, SP-8109 s. 7 ([RPL] sabiti)
export const SP8109_NSS_ARALIGI = [15000, 40000];              // SP-8109 s. 11: "15 000 – 40 000 üstü" ([RPL] belge notu)

/* ── akışkanlar: doymuş sıvı [T (K), p_doyma (MPa), ρ (kg/m³)] ── */
export const AKISKAN = Object.freeze({
  LOX: { ad: 'Sıvı oksijen', kisa: 'LOX', T0: 90, doy: [[60, 0.000725824658824, 1282.00064923], [80, 0.0301234682897, 1190.46203465], [100, 0.25400464131, 1090.88782075], [120, 1.02227864168, 973.854596767], [140, 2.7877800145, 813.236213753], [150, 4.21860545509, 675.482113182]], Tsinir: [60, 120], kaynak: 'NIST' },
  LH2: { ad: 'Sıvı hidrojen (para)', kisa: 'LH₂', T0: 20, doy: [[14, 0.00788397969927, 76.8186655201], [18, 0.048148097009, 73.2519026862], [22, 0.163495982243, 68.742807372], [26, 0.403837335989, 62.8266595184], [30, 0.823185835378, 53.9764612329], [32, 1.12026847172, 45.900993866]], Tsinir: [14, 26], kaynak: 'NIST' },
  LCH4: { ad: 'Sıvı metan', kisa: 'CH₄', T0: 110, doy: [[95, 0.0198149535979, 445.706134426], [120, 0.191430079592, 409.902339778], [140, 0.641181431388, 376.865047116], [160, 1.59207801688, 336.314951405], [180, 3.28518070211, 276.228503779], [188, 4.24477149003, 228.931785299]], Tsinir: [95, 140], kaynak: 'NIST' },
  'RP-1': { ad: 'RP-1 (kerosen)', kisa: 'RP-1', T0: 293, doy: null, rho: 810, pv: 2e3, Tsinir: [293, 293], kaynak: 'yaklasik' },
});
function araDeger(A, T) {
  const d = A.doy, t = Math.min(d.at(-1)[0], Math.max(d[0][0], T));
  let i = 0; while (i < d.length - 2 && d[i + 1][0] < t) i++;
  return { a: d[i], b: d[i + 1], t };
}
/** Doyma (buhar) basıncı, Pa. ln p, 1/T'de doğrusal (Clausius–Clapeyron biçimli ara değer). */
export function buharBasinci(ad, T) {
  const A = AKISKAN[ad]; if (!A.doy) return A.pv;
  const { a, b, t } = araDeger(A, T), u = (1 / a[0] - 1 / t) / (1 / a[0] - 1 / b[0]);
  return 1e6 * Math.exp(Math.log(a[1]) + u * (Math.log(b[1]) - Math.log(a[1])));
}
/** Doymuş sıvı yoğunluğu, kg/m³ (T'de doğrusal ara değer; basınçla sıkışma yok sayılır). */
export function siviYogunlugu(ad, T) {
  const A = AKISKAN[ad]; if (!A.doy) return A.rho;
  const { a, b, t } = araDeger(A, T); return a[2] + (b[2] - a[2]) * (t - a[0]) / (b[0] - a[0]);
}

/* ── model varsayımları (hepsi arayüzde "varsayım" etiketli; gerçek motor verisi DEĞİL) ── */
export const VARSAYIM = Object.freeze({
  beta2: 30,          // çark çıkış kanat açısı, teğetten (°)
  Z: 12,              // çıkıştaki kanat sayısı (6 tam + 6 ara kanat)
  phi2: 0.10,         // tasarım akış katsayısı cm2/u2
  etaH: 0.85,         // hidrolik verim (en iyi verim noktası)
  egriK: 0.6,         // verim eğrisi: η(q) = η0 (1 − k (q − 1)²), q = (Q/N)/(Q/N)tasarım — TEMSİLÎ eğri biçimi
  kSok: 0.08,         // tasarım dışı çarpma kaybı: Δ(gH) = kSok u2² (q − 1)² — TEMSİLÎ katsayı (H–Q eğrisinin bükülmesi)
  phiGiris: 0.10,     // indüktör giriş akış katsayısı cm1/u_uç
  gobek: 0.35,        // indüktör göbek/uç yarıçap oranı
  Nss: 30000,         // indüktörün emme özgül hızı yeteneği (ABD birimi) — SP-8109 aralığı 15 000–40 000+ içinde seçildi
  alfa1: 20,          // türbin nozul çıkış açısı, teğetten (°)
  phiN: 0.95,         // nozul hız katsayısı
  kb: 0.90,           // rotor kanadı hız katsayısı (w2/w1)
  nuTasarim: 0.40,    // tasarım hız oranı u/c1
  uTurbinSinir: 500,  // türbin ortalama çevre hızı sınırı, m/s (malzeme varsayımı)
  kGirdap: 0.5,       // çark yan boşluklarında akışkanın dönme oranı
  tauMil: 300e6,      // mil için izin verilen burulma gerilmesi, Pa
  rhoMetal: 4430,     // çark alaşımı yoğunluğu (titanyum alaşımı sınıfı), kg/m³ — ders kitabı değeri, okunmadı
  sigmaMetal: 900e6,  // izin verilen çevresel gerilme, Pa — varsayım
  dnSinir: 2.0e6,     // rulman DN sınırı (mm·dev/dk) — varsayım
});

/* ── tasarım noktaları ── kaynak: 'kaynak' (RS-25, cevrim.mjs) | 'varsayim' (temsilî) ── */
const R = MOTORLAR.rs25, mRS = R.Fvak / (R.IspVak * G0);
export const TASARIM = Object.freeze({
  LH2: { akiskan: 'LH2', ad: 'RS-25 yüksek basınç yakıt turbopompası', etiket: 'kaynak', N: R.ek.hpftp.devir, mdot: mRS / (1 + R.MR), pGir: R.ek.hpftp.giris, pCik: R.ek.hpftp.cikis, Pkaynak: R.ek.hpftp.guc, kademe: 3, paralel: 1, turbin: 'kademeli-yakit',
    not: 'Devir, güç ve basınçlar Wikipedia "RS-25"; debi F/(Isp·g0)/(1+O/F) tahmini; üç kademe model varsayımı.' },
  LOX: { akiskan: 'LOX', ad: 'RS-25 yüksek basınç oksitleyici turbopompası', etiket: 'kaynak', N: R.ek.hpotp.devir, mdot: mRS * R.MR / (1 + R.MR), pGir: R.ek.hpotp.giris, pCik: R.ek.hpotp.cikis, Pkaynak: R.ek.hpotp.guc, kademe: 1, paralel: 2, turbin: 'kademeli-yakit',
    not: 'Devir, güç ve basınçlar Wikipedia "RS-25"; debi F/(Isp·g0)·O/F/(1+O/F) tahmini. Akış iki paralel çarka bölünmüş sayıldı (model varsayımı: tek girişte Ns, SP-8109 uçuş aralığını aşıyor).' },
  LCH4: { akiskan: 'LCH4', ad: 'Temsilî metan pompası', etiket: 'varsayim', N: 36000, mdot: 100, pGir: 0.4e6, pCik: 30e6, Pkaynak: null, kademe: 1, paralel: 1, turbin: 'tam-akis', not: 'Bütün tasarım noktası varsayımdır; gerçek bir motorun verisi değildir.' },
  'RP-1': { akiskan: 'RP-1', ad: 'Temsilî kerosen pompası', etiket: 'varsayim', N: 30000, mdot: 100, pGir: 0.3e6, pCik: 20e6, Pkaynak: null, kademe: 1, paralel: 1, turbin: 'gg', not: 'Bütün tasarım noktası varsayımdır; gerçek bir motorun verisi değildir.' },
});

/** Wiesner biçimli kayma katsayısı. */
export const kayma = (beta2Deg, Z) => 1 - Math.sqrt(Math.sin(beta2Deg * D2R)) / Z ** 0.7;
export const ozgulHizSI = (omega, Q, H) => omega * Math.sqrt(Q) / (G0 * H) ** 0.75;
export const ozgulHizABD = (Nrpm, Q, H) => Nrpm * Math.sqrt(Q / GPM) / (H / FT) ** 0.75;
export const emmeOzgulHizi = (Nrpm, Q, npsh) => Nrpm * Math.sqrt(Q / GPM) / (npsh / FT) ** 0.75;
/** Gerekli NPSH (m): Nss yeteneğinden. */
export const npshGerekli = (Nrpm, Q, Nss) => FT * (Nrpm * Math.sqrt(Q / GPM) / Nss) ** (4 / 3);
/** Mevcut NPSH (m): statik giriş basıncı + dinamik yükseklik − buhar basıncı yüksekliği. */
export const npshMevcut = (pGiris, pBuhar, rho, v) => (pGiris - pBuhar) / (rho * G0) + v * v / (2 * G0);
export const verimCarpani = (q, k = VARSAYIM.egriK) => Math.max(0.05, 1 - k * (q - 1) ** 2);

/** Tasarım noktasından geometriyi boyutlandır (çark, indüktör, mil, türbin ortalama yarıçapı). */
export function boyutlandir(ad, V = VARSAYIM) {
  const T = TASARIM[ad], A = AKISKAN[T.akiskan], rho = siviYogunlugu(T.akiskan, A.T0);
  const om = T.N * 2 * Math.PI / 60, Q = T.mdot / rho, Qc = Q / T.paralel;      // Qc: bir çarktan geçen debi
  const Hk = (T.pCik - T.pGir) / (rho * G0) / T.kademe;
  const sig = kayma(V.beta2, V.Z), psi = sig - V.phi2 / Math.tan(V.beta2 * D2R);  // cu2/u2
  const u2 = Math.sqrt(G0 * Hk / (V.etaH * psi)), r2 = u2 / om, b2 = Qc / (2 * Math.PI * r2 * V.phi2 * u2);
  const rUc = (Qc / (Math.PI * (1 - V.gobek ** 2) * V.phiGiris * om)) ** (1 / 3), rGobek = V.gobek * rUc;
  /* genel verim: kaynak güç varsa ondan İMA EDİLEN, yoksa varsayım 0,75 */
  const eta0 = T.Pkaynak ? T.mdot * (T.pCik - T.pGir) / (rho * T.Pkaynak) : 0.75;
  const Pd = T.mdot * pompaIsi({ dp: T.pCik - T.pGir, rho, etaP: eta0 });
  const dMil = (16 * (Pd / om) / (Math.PI * V.tauMil)) ** (1 / 3);
  /* türbin: gaz varsayımları cevrim.mjs'ten; ortalama yarıçap tasarım hız oranından, çevre hızı sınırıyla kırpılır */
  const cv = CEVRIMLER[T.turbin].v, gz = cv.yakitTurbin ?? cv, gaz = { T0: gz.T0, cp: gz.cp, gamma: gz.gamma, PR: cv.PR ?? 1.5, kaynak: CEVRIMLER[T.turbin].ad };
  const c0 = Math.sqrt(2 * gaz.cp * gaz.T0 * (1 - gaz.PR ** (-(gaz.gamma - 1) / gaz.gamma)));
  const uT = Math.min(V.uTurbinSinir, V.nuTasarim * V.phiN * c0), rT = uT / om;
  return { ad, T, A, V, rhoT: rho, omT: om, QT: Q, HkT: Hk, sig, u2T: u2, r2, b2, rUc, rGobek, eta0, dMil, gaz, c0, rT, etaIma: !!T.Pkaynak };
}

/** Çalışma noktası. giris: { N (dev/dk), mdot (kg/s), pGir (Pa, statik), Tgir (K) } */
export function hesapla(geo, giris, ek = {}) {
  const { T, V } = geo, kaymaKat = ek.kayma ?? geo.sig;
  const rho = siviYogunlugu(T.akiskan, giris.Tgir), pv = buharBasinci(T.akiskan, giris.Tgir);
  const om = giris.N * 2 * Math.PI / 60, Q = giris.mdot / rho, Qc = Q / T.paralel;
  /* çark çıkışı hız üçgeni */
  const u2 = om * geo.r2, cm2 = Qc / (2 * Math.PI * geo.r2 * geo.b2), cu2 = kaymaKat * u2 - cm2 / Math.tan(V.beta2 * D2R);
  const cu2Sonsuz = u2 - cm2 / Math.tan(V.beta2 * D2R);
  const c2 = Math.hypot(cu2, cm2), wu2 = u2 - cu2, w2 = Math.hypot(wu2, cm2), alfa2 = Math.atan2(cm2, cu2) / D2R, beta2akis = Math.atan2(cm2, wu2) / D2R;
  /* giriş (indüktör ucu): ön dönme yok */
  const alanGiris = Math.PI * (geo.rUc ** 2 - geo.rGobek ** 2), cm1 = Qc / alanGiris, uUc = om * geo.rUc, w1 = Math.hypot(uUc, cm1), beta1 = Math.atan2(cm1, uUc) / D2R;
  /* yük, güç */
  const q = (Q / om) / (geo.QT / geo.omT), carp = verimCarpani(q, V.egriK);
  const eulerIs = u2 * cu2;                                   // J/kg, kademe başına (cu1 = 0)
  const sokKaybi = V.kSok * u2 * u2 * (q - 1) ** 2;             // tasarım dışı giriş çarpma kaybı, J/kg (TEMSİLÎ katsayı)
  const hidIs = Math.max(0, V.etaH * eulerIs - sokKaybi);       // sıvıya geçen yararlı özgül iş, kademe başına
  const Hk = hidIs / G0, H = T.kademe * Hk, dp = rho * G0 * H, pCik = giris.pGir + dp;
  const eta = geo.eta0 * carp, P = giris.mdot * pompaIsi({ dp, rho, etaP: eta }), Phid = rho * G0 * H * Q;
  /* özgül hızlar (kademe başına yük, çark başına debi) */
  const omS = Hk > 0 ? ozgulHizSI(om, Qc, Hk) : NaN, Ns = Hk > 0 ? ozgulHizABD(giris.N, Qc, Hk) : NaN;
  /* emme */
  const npshA = npshMevcut(giris.pGir, pv, rho, cm1), npshR = npshGerekli(giris.N, Qc, V.Nss);
  const pay = npshA / npshR, thoma = npshA / Hk, thomaKritik = npshR / Hk, NssCalisma = npshA > 0 ? emmeOzgulHizi(giris.N, Qc, npshA) : Infinity;
  const kaynar = giris.pGir <= pv;
  /* malzeme: ince dönen halka çevresel gerilmesi σ = ρ_m u² (üst sınır niteliğinde birinci mertebe) */
  const sigmaHalka = V.rhoMetal * u2 * u2, uSinir = Math.sqrt(V.sigmaMetal / V.rhoMetal);
  const HkSinir = V.etaH * (geo.sig - V.phi2 / Math.tan(V.beta2 * D2R)) * uSinir ** 2 / G0, kademeGerek = Math.ceil(H / HkSinir - 1e-9);
  /* türbin (impuls kademesi) */
  const g = geo.gaz, c0 = geo.c0, c1 = V.phiN * c0, uT = om * geo.rT, a1 = V.alfa1 * D2R;
  const cu1t = c1 * Math.cos(a1), ca1 = c1 * Math.sin(a1), wu1t = cu1t - uT, w1t = Math.hypot(wu1t, ca1), w2t = V.kb * w1t;
  const cu2t = uT - V.kb * wu1t, ca2 = V.kb * ca1, c2t = Math.hypot(cu2t, ca2), beta1t = Math.atan2(ca1, wu1t) / D2R;
  const wT = uT * (cu1t - cu2t), etaT = wT / (0.5 * c0 * c0), nu = uT / c1;
  const wTfizik = turbinIsi({ etaT, cp: g.cp, T0: g.T0, gamma: g.gamma, PR: g.PR });
  const mTurbin = wT > 0 ? P / wT : Infinity, nuEniyi = Math.cos(a1) / 2;
  /* eksenel itki (bir çark; birinci mertebe) */
  const p2s = giris.pGir + rho * (hidIs - 0.5 * c2 * c2 + 0.5 * cm1 * cm1);
  const rs = geo.dMil / 2, re = geo.rUc * 1.05;
  const yuzKuvveti = ra => Math.PI * (geo.r2 ** 2 - ra ** 2) * (p2s - rho * (V.kGirdap * om) ** 2 * (geo.r2 ** 2 - ra ** 2) / 4);
  const Farka = yuzKuvveti(rs), Fon = yuzKuvveti(Math.min(re, geo.r2 * 0.98)), Fgoz = giris.pGir * Math.PI * (Math.min(re, geo.r2 * 0.98) ** 2 - rs ** 2), Fmom = (giris.mdot / T.paralel / 1) * cm1;
  const Feksen = Farka - Fon - Fgoz - Fmom;                    // + : girişe (emme tarafına) doğru
  const rPiston = 0.8 * geo.r2, Apiston = Math.PI * (rPiston ** 2 - rs ** 2), dpPiston = Feksen / Apiston;
  const DN = geo.dMil * 1000 * giris.N, tork = P / om;
  return {
    rho, pv, om, Q, Qc, q, u2, cm2, cu2, cu2Sonsuz, c2, wu2, w2, alfa2, beta2akis, cm1, uUc, w1, beta1, kaymaKat,
    eulerIs, hidIs, sokKaybi, etaHid: eulerIs > 0 ? hidIs / eulerIs : 0, carp, Hk, H, dp, pCik, eta, P, Phid, omS, Ns, npshA, npshR, pay, thoma, thomaKritik, NssCalisma, kaynar,
    sigmaHalka, uSinir, HkSinir, kademeGerek,
    turbin: { c0, c1, uT, nu, nuEniyi, cu1: cu1t, ca1, wu1: wu1t, w1: w1t, w2: w2t, cu2: cu2t, ca2, c2: c2t, beta1: beta1t, w: wT, eta: etaT, wFizik: wTfizik, mdot: mTurbin, P: mTurbin * wT, gaz: g },
    eksen: { p2s, rs, re, Farka, Fon, Fgoz, Fmom, F: Feksen, rPiston, Apiston, dpPiston, oran: dpPiston / Math.max(1, dp / T.kademe), yuzKuvveti },
    DN, tork,
  };
}

/** H–Q ve verim eğrisi (sabit devirde). Dönüş: [{ Q, H, eta, P }] */
export function egri(geo, giris, n = 48, ek = {}) {
  const out = [], Qd = geo.QT * (giris.N * 2 * Math.PI / 60) / geo.omT, rho = siviYogunlugu(geo.T.akiskan, giris.Tgir);
  for (let i = 0; i <= n; i++) { const Q = Qd * (0.2 + 1.3 * i / n), s = hesapla(geo, { ...giris, mdot: Q * rho }, ek); out.push({ Q, H: s.H, eta: s.eta, P: s.P }); }
  return out;
}
/** Kavitasyonun başladığı devir (pay = 1), sabit hacimsel debi/devir oranında (benzer çalışma noktası). */
export function kavitasyonDevri(geo, giris) {
  const f = N => hesapla(geo, { ...giris, N, mdot: giris.mdot * N / giris.N }).pay - 1;
  let a = 100, b = giris.N * 6; if (f(a) < 0) return a; if (f(b) > 0) return Infinity;
  for (let i = 0; i < 80; i++) { const m = 0.5 * (a + b); if (f(m) > 0) a = m; else b = m; }
  return 0.5 * (a + b);
}
