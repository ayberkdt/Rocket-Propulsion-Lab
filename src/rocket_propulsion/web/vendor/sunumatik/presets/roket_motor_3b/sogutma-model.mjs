/* sogutma-model.mjs — (2026-12-05: roket_motor_sogutma/sogutma-model.mjs'in birebir kopyası; eski 2D sayfa emekliye
 * ayrılırken model bu sayfanın rejeneratif bölümüne taşındı. Değişiklik yok; denetim.mjs aynı sınavları buradan koşar.)
 * İTKİ ODASI SOĞUTMA YÖNTEMLERİ, saf modül (THREE yok, DOM yok; denetim.mjs Node'da sınar).
 * Gaz tarafı (Bartz, geri kazanım sıcaklığı) ../roket_motor_ortak/fizik.mjs'ten ÇAĞRILIR, burada yeniden yazılmaz.
 *
 * Kaynaklar. [RPL] = D:\Rocket Propulsion Lab (kullanıcının Python kütüphanesi); aşağıdaki bağıntı ve sabitler bu
 * oturumda (14.11.2026) RPL kaynak dosyalarından okundu, birincil yayınlar AÇILMADI — atıflar RPL'nin kaydıdır:
 *   gaz tarafı       Bartz + σ düzeltmesi, Taw = Tc(1 + Pr^(1/3)(C − 1))/C — NASA SP-125 s. 100–101 [fizik.mjs; RPL
 *                    heat_transfer/regen_chamber.py bartz_coefficient]
 *   soğutucu tarafı  Gnielinski Nu = (f/8)(Re − 1000)Pr / [1 + 12,7 √(f/8)(Pr^(2/3) − 1)] — Lienhard & Lienhard, A Heat
 *                    Transfer Textbook 6. bs., Denk. 7.41 [RPL heat_transfer/convection.py gnielinski_nusselt];
 *                    karşılaştırma: Dittus–Boelter Nu = 0,0243 Re^0,8 Pr^0,4 (Lienhard Denk. 7.39b, ısıtma) [RPL
 *                    convection.py power_law_nusselt]
 *   sürtünme         Chen açık Colebrook biçimi — Wadel, NASA/TM-1998-206313, Denk. 12 [RPL convection.py
 *                    chen_friction_factor]; basınç düşüşü Darcy–Weisbach dp = f (L/Dh) ρ v²/2
 *   kanat (land)     düz kanat, adyabatik uç: η = tanh(mh)/(mh), m = √(hc P / k A) → √(2 hc / (k·land)) — Lienhard
 *                    Denk. 4.53 [RPL heat_transfer/conduction.py straight_fin]; istasyon dengesi
 *                    q_g(Twg) = (Twg − Tb) / (t/k + W / (hc (w + 2 η h))), W = 2π(r + t)/N [RPL regen_chamber.py Notes]
 *   film             Hatch–Papell (NASA TN D-130) Denk. 12: ln η = −[h L x/(ẇ cp)_c − 0,04] (S Vg/αc)^0,125 f(Vg/Vc);
 *                    grup ≤ 0,04 → η = 1; Taw,film = Taw − η (Taw − Tc) [RPL convection.py hatch_papell_effectiveness,
 *                    film_cooled_wall_temperature]. Burada h L x çarpımı değişken h ve çevre için ∫ h 2πr ds ile
 *                    genellenir (bu modülün seçimi) ve bağıntı veri aralığının DIŞINDA uygulanır → temsilî.
 *   transpirasyon    film kuramı h/h* = φ/(e^φ − 1), φ = G cp,c / h* — Mickley ve ark., NACA TN 3208 [RPL
 *                    heat_transfer/transpiration.py]; duvar enerji dengesiyle φ = ln(1 + B), B = (Taw − Tw)/(Tw − Tc)
 *   ışınım           gri yüzey, ε σ T⁴ = h_g(T)(Taw − T); σ = 5,670374419·10⁻⁸ W/m²K⁴ (CODATA; RPL radiation.py sabiti)
 *   ısı emici        yarı sonsuz katı + taşınım sınır koşulu, kapalı biçim (erfc) — ders kitabı çözümü (Lienhard 5.
 *                    bölüm biçimi; bu oturumda kaynaktan okunmadı, denetim.mjs sonlu farkla sınar)
 *   ablatif          q = ρ ṡ Q* (etkin ablasyon ısısı tanımı); Q*, ρ ve yüzey sıcaklığı TEMSİLÎ girdilerdir.
 *   ısıl gerilme     σ = E α q t / (2 (1 − ν) k) (iki yüzü tutulmuş plaka, doğrusal sıcaklık); E, α, ν VARSAYIM. */
import { yakinsakKontur, raoKontur, bartz, machAlandan } from '../roket_motor_ortak/fizik.mjs';

export const SB = 5.670374419e-8;
export const RT = 0.12, EPS = 40, EPS_CEKET = 10;      // boğaz yarıçapı, lüle alan oranı, rejeneratif ceketin bittiği alan oranı (varsayım)

/* Gaz durumu: RPL tests/test_regenerative_contract.py örneği (pc 5 MPa, Tc 3500 K, c* 1700 m/s, cp 3000 J/kgK,
 * μ 7e-5 Pa·s, Pr 0,7, γ 1,22). Kaydırıcıda pc ve Tc değişir; c* ∝ √Tc ile ölçeklenir (aynı γ ve mol kütlesi
 * varsayımı), öteki özellikler sabit tutulur — gerçek bir itki çiftinin denge bileşimi DEĞİLDİR. */
export function gazDurumu(pc = 5e6, Tc = 3500) {
  return { pc, Tc, cYildiz: 1700 * Math.sqrt(Tc / 3500), cp: 3000, mu: 7e-5, Pr: 0.7, gamma: 1.22, Rc: RT };
}

/* Duvar malzemeleri. k, sınır, yoğunluk: RPL thermodynamics/materials.py kataloğundan (oradaki birincil kaynak
 * adıyla). E, α, ν, cp: VARSAYIM (oda sıcaklığı mertebesi; bu oturumda kaynaktan okunmadı). */
export const MALZEME = Object.freeze({
  grcop: { ad: 'GRCop-84', k: 305, sinir: 973, sinirTur: 'kullanım sınırı (100 MPa akma ölçütü)', kaynak: 'NASA/TM-2005-213566; NASA/CR-2000-210055', rho: 8900, rhoVarsayim: true, cp: 385, E: 115e9, alfa: 17e-6, nu: 0.34 },
  ofhc: { ad: 'Oksijensiz bakır', k: 391, sinir: 1356, sinirTur: 'erime noktası (dayanım sınırı değil)', kaynak: 'Aurubis C10200 veri sayfası', rho: 8900, cp: 385, E: 115e9, alfa: 17e-6, nu: 0.34 },
  in718: { ad: 'Inconel 718', k: 79 * 0.1442279, sinir: (1300 - 32) / 1.8 + 273.15, sinirTur: 'belirtilen kullanım aralığının üstü', kaynak: 'Special Metals SMC-045', rho: 0.297 * 27679.90, cp: 435, E: 200e9, alfa: 13e-6, nu: 0.29 },
  ss304: { ad: '304 paslanmaz', k: 16.2, sinir: 899 + 273.15, sinirTur: 'sürekli kullanım (oksitlenme)', kaynak: 'AK Steel 304/304L bülteni', rho: 8030, cp: 500, E: 193e9, alfa: 17.3e-6, nu: 0.29 },
});
/* Soğutucular: tek sıkıştırılmış sıvı durum noktası (NIST WebBook; RPL materials.py COOLANTS). Özellikler kanal
 * boyunca SABİT tutulur. RP-1: ρ, ν, k NISTIR 6646 (üç ayrı koşul); cp kaynakta yok → VARSAYIM 2000 J/kgK.
 * MR (O/F): varsayım; yalnız yakıt (soğutucu) debisini belirler. */
export const SOGUTUCU = Object.freeze({
  ch4: { ad: 'Metan', sembol: 'CH₄', rho: 424.16, cp: 3466.0, mu: 1.1994e-4, k: 0.18563, Tgiris: 111, MR: 3.6, kaynak: 'NIST, 111 K, 1 MPa' },
  h2: { ad: 'Hidrojen', sembol: 'H₂', rho: 72.292, cp: 9186.8, mu: 1.4779e-5, k: 0.10243, Tgiris: 20, MR: 6.0, kaynak: 'NIST (para-H₂), 20 K, 1 MPa' },
  rp1: { ad: 'RP-1', sembol: 'RP-1', rho: 799.01, cp: 2000, cpVarsayim: true, mu: 1.867e-6 * 799.01, k: 0.11122, Tgiris: 298, MR: 2.6, kaynak: 'NISTIR 6646 (ρ, ν, k); cp varsayım' },
});
export const PURUZ = 5e-6;          // kanal yüzey pürüzlülüğü (m) — varsayım
export const PE_SLOT = 1e5;         // film slotu Péclet sayısı S·Vg/αc — varsayım (Hatch–Papell K = Pe^0,125, hız oranı 1)

/* ── kontur ve istasyonlar ── */
export function istasyonlar(n = 1) {
  const yak = yakinsakKontur({ rt: RT, ec: 3, Lc: 0.3, n: 40 * n }), rao = raoKontur({ rt: RT, eps: EPS, n: 80 * n });
  const pts = [...yak.pts, ...rao.pts.filter(p => p[0] > 1e-9)];
  const g = 1.22;
  const ist = pts.map(([x, r]) => { const alanO = (r / RT) ** 2; return { x, r, alanO, M: alanO <= 1 + 1e-9 ? 1 : machAlandan(alanO, g, x < 0 ? 'alt' : 'ust') }; });
  let s = 0; ist.forEach((p, i) => { if (i) s += Math.hypot(p.x - ist[i - 1].x, p.r - ist[i - 1].r); p.s = s; });
  const iBogaz = ist.reduce((b, p, i) => Math.abs(p.x) < Math.abs(ist[b].x) ? i : b, 0);
  let iCeket = ist.length - 1; for (let i = iBogaz; i < ist.length; i++) if (ist[i].alanO >= EPS_CEKET) { iCeket = i; break; }
  return { ist, iBogaz, iCeket, xEnj: yak.xEnjektor, L: rao.L, re: rao.re, rc: yak.rc };
}
export const gazTarafi = (gaz, st, Tw) => bartz(gaz, { rt: RT, alanO: st.alanO, M: st.M, Tw });

/* ── soğutucu tarafı bağıntıları ── */
export function chen(Re, bagilPuruz) {
  const ic = bagilPuruz ** 1.1098 / 2.8257 + 5.8506 / Re ** 0.8981, dis = bagilPuruz / 3.7065 - 5.0452 / Re * Math.log10(ic);
  return (-2 * Math.log10(dis)) ** -2;
}
export const gnielinski = (Re, Pr, f) => (f / 8) * (Re - 1000) * Pr / (1 + 12.7 * Math.sqrt(f / 8) * (Pr ** (2 / 3) - 1));
export const dittusBoelter = (Re, Pr) => 0.0243 * Re ** 0.8 * Pr ** 0.4;
/** Düz kanat verimi (adyabatik uç). */
export function kanatVerimi(hc, k, land, h) { const mh = Math.sqrt(2 * hc / (k * land)) * h; return mh < 1e-6 ? 1 - mh * mh / 3 : Math.tanh(mh) / mh; }
/** Kanal akışı: N kanal, w × h dikdörtgen, toplam debi mDot. */
export function kanalAkisi(sog, { N, w, h }, mDot, baginti = 'gnielinski') {
  const A = w * h, G = mDot / (N * A), Dh = 2 * w * h / (w + h), Re = G * Dh / sog.mu, Pr = sog.cp * sog.mu / sog.k, f = chen(Re, PURUZ / Dh);
  const Nu = baginti === 'dittus' ? dittusBoelter(Re, Pr) : gnielinski(Re, Pr, f);
  return { A, G, Dh, Re, Pr, f, Nu, hc: Nu * sog.k / Dh, v: G / sog.rho, NuDB: dittusBoelter(Re, Pr), NuGn: gnielinski(Re, Pr, f) };
}

/** Tek istasyonda gaz–duvar–soğutucu dengesi. TawFn(Taw) film düzeltmesi (yoksa kimlik). hc = 0 → kanal yok
 *  (adyabatik duvar: q = 0, Twg = Taw). Dönüş: üç arayüz akısı ayrı ayrı hesaplanır (denetim eşitliğe bakar). */
export function istasyonCoz(gaz, st, { t, k, N, w, h, hc, Tb, eta = 0, Tfilm = 0 }) {
  const W = 2 * Math.PI * (st.r + t) / N, land = W - w;
  const tawE = Taw => Taw - eta * (Taw - Tfilm);
  if (!(hc > 0)) { const g = gazTarafi(gaz, st, tawE(gazTarafi(gaz, st, 800).Taw)); return { W, land, hg: g.h, Taw: g.Taw, TawE: tawE(g.Taw), q: 0, Twg: tawE(g.Taw), Twc: tawE(g.Taw), etaK: 1, Rg: 1 / g.h, Rw: t / k, Rc: Infinity, qGaz: 0, qDuvar: 0, qSog: 0, Tuc: tawE(g.Taw) }; }
  const etaK = kanatVerimi(hc, k, Math.max(land, 1e-6), h), Rw = t / k, Rc = W / (hc * (w + 2 * etaK * h));
  const artik = Tw => { const g = gazTarafi(gaz, st, Tw); return g.h * (tawE(g.Taw) - Tw) - (Tw - Tb) / (Rw + Rc); };
  let a = Tb, b = tawE(gazTarafi(gaz, st, Tb).Taw);
  for (let i = 0; i < 200 && b - a > 1e-12 * b; i++) { const m = 0.5 * (a + b); if (artik(m) > 0) a = m; else b = m; }
  const Twg = 0.5 * (a + b), g = gazTarafi(gaz, st, Twg), TawE = tawE(g.Taw), qGaz = g.h * (TawE - Twg);
  const q = (TawE - Tb) / (1 / g.h + Rw + Rc), Twc = Twg - q * Rw, mh = Math.sqrt(2 * hc / (k * Math.max(land, 1e-6))) * h;
  return { W, land, hg: g.h, Taw: g.Taw, TawE, q, Twg, Twc, etaK, Rg: 1 / g.h, Rw, Rc, qGaz, qDuvar: (Twg - Twc) / Rw, qSog: (Twc - Tb) / Rc, Tuc: Tb + (Twc - Tb) / Math.cosh(mh), mh };
}

/** Film etkinliği η(x): Hatch–Papell biçimi, enjektör yüzünden itibaren ∫ h 2πr ds / (ẇ cp) grubuyla. */
export function filmEtkinligi(gaz, K, mFilm, cpFilm, Tw = 800) {
  if (!(mFilm > 0)) return K.ist.map(() => 0);
  const carpan = PE_SLOT ** 0.125; let grup = 0;
  return K.ist.map((st, i) => {
    if (i) { const o = K.ist[i - 1]; grup += 0.5 * (gazTarafi(gaz, st, Tw).h * st.r + gazTarafi(gaz, o, Tw).h * o.r) * 2 * Math.PI * (st.s - o.s) / (mFilm * cpFilm); }
    return grup <= 0.04 ? 1 : Math.exp(-(grup - 0.04) * carpan);
  });
}

/** Rejeneratif ceket yürüyüşü (karşı akış: soğutucu ε = EPS_CEKET istasyonundan enjektöre). Girdi SI. */
export function yuruyus({ pc = 5e6, Tc = 3500, N = 240, w = 1.8e-3, h = 6e-3, t = 1e-3, malzeme = 'grcop', sogutucu = 'ch4', filmKesir = 0, pGirisOran = 1.6, baginti = 'gnielinski', kanalYok = false, K = istasyonlar() } = {}) {
  const gaz = gazDurumu(pc, Tc), m = MALZEME[malzeme], sog = SOGUTUCU[sogutucu];
  const mDot = pc * Math.PI * RT * RT / gaz.cYildiz, mYakit = mDot / (1 + sog.MR), mFilm = filmKesir * mYakit;
  const akis = kanalAkisi(sog, { N, w, h }, mYakit, baginti), eta = filmEtkinligi(gaz, K, mFilm, sog.cp);
  const ist = K.ist.map(st => ({ ...st }));
  let Tb = sog.Tgiris, p = pGirisOran * pc, Q = 0, alan = 0;
  for (let i = K.iCeket; i >= 0; i--) {
    const c = istasyonCoz(gaz, ist[i], { t, k: m.k, N, w, h, hc: kanalYok ? 0 : akis.hc, Tb, eta: eta[i], Tfilm: sog.Tgiris });
    Object.assign(ist[i], c, { Tb, p, eta: eta[i], sigma: isilGerilme(m, c.q, t) });
    if (i > 0) {
      const ds = ist[i].s - ist[i - 1].s, dA = Math.PI * (ist[i].r + ist[i - 1].r) * ds, dQ = c.q * dA;
      Q += dQ; alan += dA; Tb += dQ / (mYakit * sog.cp); p -= akis.f * (ds / akis.Dh) * sog.rho * akis.v ** 2 / 2;
    }
  }
  const ceket = ist.slice(0, K.iCeket + 1), enB = (f) => ceket.reduce((b, s, i) => f(s) > f(ceket[b]) ? i : b, 0);
  const iQ = enB(s => s.q), iT = enB(s => s.Twg);
  return { gaz, malzeme: m, sog, mDot, mYakit, mFilm, akis, ist, ceket, K, Q, alan, Tcikis: Tb, pGiris: pGirisOran * pc, pCikis: p, dp: pGirisOran * pc - p,
    iQ, iT, qTepe: ceket[iQ].q, TwgTepe: ceket[iT].Twg, sinirAsildi: ceket[iT].Twg > m.sinir, sigmaTepe: ceket[iQ].sigma, landEnAz: Math.min(...ceket.map(s => s.land)) };
}
/** Isıl gerilme ölçütü σ = E α q t / (2 (1 − ν) k). */
export const isilGerilme = (m, q, t) => m.E * m.alfa * q * t / (2 * (1 - m.nu) * m.k);

/** Işınım dengesi: ε σ (T⁴ − Tçevre⁴) = h_g(T)(Taw − T). İkiye bölme; artık bağıl olarak döner. */
export function isinimDengesi(gaz, st, eps, Tcevre = 0) {
  const f = T => { const g = gazTarafi(gaz, st, T); return eps * SB * (T ** 4 - Tcevre ** 4) - g.h * (g.Taw - T); };
  let a = Math.max(1, Tcevre), b = gazTarafi(gaz, st, 300).Taw;
  for (let i = 0; i < 300; i++) { const m = 0.5 * (a + b); if (f(m) > 0) b = m; else a = m; if (b - a < 1e-13 * b) break; }
  const T = 0.5 * (a + b), g = gazTarafi(gaz, st, T), isinan = eps * SB * (T ** 4 - Tcevre ** 4);
  return { T, q: isinan, hg: g.h, Taw: g.Taw, artik: Math.abs(isinan - g.h * (g.Taw - T)) / isinan };
}
/** Bütün kontur boyunca ışınım denge sıcaklığı ve sınırın altına inilen ilk alan oranı (boğazdan sonra). */
export function isinimProfili({ pc = 5e6, Tc = 3500, eps = 0.8, sinir = 1600, K = istasyonlar() } = {}) {
  const gaz = gazDurumu(pc, Tc), ist = K.ist.map(st => ({ ...st, ...isinimDengesi(gaz, st, eps) }));
  let iIlk = -1; for (let i = ist.length - 1; i >= K.iBogaz; i--) { if (ist[i].T < sinir) iIlk = i; else break; }
  return { gaz, ist, iIlk, epsIlk: iIlk >= 0 ? ist[iIlk].alanO : NaN, Tcikis: ist.at(-1).T, Tbogaz: ist[K.iBogaz].T };
}

/** Ablatif astar: q = h_g(Ty)(Taw − Ty), ṡ = q / (ρ Q*), yanma süresi sonunda gerileme; kütle dengesi ayrı toplanır. */
export function ablatif({ pc = 5e6, Tc = 3500, Ty = 2000, rho = 1450, Qy = 12e6, tYanma = 60, K = istasyonlar() } = {}) {
  const gaz = gazDurumu(pc, Tc);
  const ist = K.ist.map(st => { const g = gazTarafi(gaz, st, Ty), q = g.h * (g.Taw - Ty), sHiz = q / (rho * Qy); return { ...st, hg: g.h, Taw: g.Taw, q, sHiz, gerileme: sHiz * tYanma }; });
  let mHiz = 0, Qtop = 0;
  for (let i = 1; i < ist.length; i++) { const a = ist[i], b = ist[i - 1], dA = Math.PI * (a.r + b.r) * (a.s - b.s); mHiz += rho * 0.5 * (a.sHiz + b.sHiz) * dA; Qtop += 0.5 * (a.q + b.q) * dA; }
  const b = ist[K.iBogaz];
  return { gaz, ist, mHiz, Qtop, kutle: mHiz * tYanma, bogazGerileme: b.gerileme, bogazAlanArtisi: (1 + b.gerileme / RT) ** 2 - 1, iTepe: ist.reduce((m, s, i) => s.q > ist[m].q ? i : m, 0) };
}

/** Transpirasyon: hedef duvar sıcaklığı için gereken üfleme kütle akısı G (kg/m²s). φ = ln(1 + B). */
export function transpirasyonAkisi(gaz, st, Thedef, cpc, Tsog) {
  const g = gazTarafi(gaz, st, Thedef), B = (g.Taw - Thedef) / (Thedef - Tsog), phi = Math.log1p(B);
  return { G: g.h * phi / cpc, phi, B, hOran: phi / Math.expm1(phi), hYildiz: g.h, Taw: g.Taw };
}
/** Tersi: verilen G için duvar sıcaklığı (ikiye bölme) — denetim kapalı biçimle karşılaştırır. */
export function transpirasyonDuvari(gaz, st, G, cpc, Tsog) {
  const f = Tw => { const g = gazTarafi(gaz, st, Tw), phi = G * cpc / g.h; return (phi < 1e-9 ? 1 - phi / 2 : phi / Math.expm1(phi)) * g.h * (g.Taw - Tw) - G * cpc * (Tw - Tsog); };
  let a = Tsog + 1e-6, b = gazTarafi(gaz, st, 800).Taw;
  for (let i = 0; i < 200; i++) { const m = 0.5 * (a + b); if (f(m) > 0) a = m; else b = m; }
  return 0.5 * (a + b);
}
export function transpirasyonProfili({ pc = 5e6, Tc = 3500, Thedef = 900, sogutucu = 'h2', K = istasyonlar() } = {}) {
  const gaz = gazDurumu(pc, Tc), sog = SOGUTUCU[sogutucu], mDot = pc * Math.PI * RT * RT / gaz.cYildiz, mYakit = mDot / (1 + sog.MR);
  const ist = K.ist.slice(0, K.iCeket + 1).map(st => ({ ...st, ...transpirasyonAkisi(gaz, st, Thedef, sog.cp, sog.Tgiris) }));
  let m = 0; for (let i = 1; i < ist.length; i++) { const a = ist[i], b = ist[i - 1]; m += 0.5 * (a.G + b.G) * Math.PI * (a.r + b.r) * (a.s - b.s); }
  return { gaz, sog, ist, mTrans: m, mYakit, kesir: m / mYakit, iTepe: ist.reduce((b, s, i) => s.G > ist[b].G ? i : b, 0) };
}

/* ── ısı emici (yarı sonsuz katı, taşınım sınır koşulu) ── */
function erfSeri(x) { let t = x, top = x; for (let n = 1; n < 200; n++) { t *= -x * x / n; const e = t / (2 * n + 1); top += e; if (Math.abs(e) < 1e-17 * Math.abs(top)) break; } return 2 / Math.sqrt(Math.PI) * top; }
/** Ölçekli tamamlayıcı hata fonksiyonu erfcx(x) = e^(x²) erfc(x), x ≥ 0. */
export function erfcx(x) {
  if (x < 2) return Math.exp(x * x) * (1 - erfSeri(x));
  let c = 0; for (let n = 400; n >= 1; n--) c = (n / 2) / (x + c);
  return 1 / Math.sqrt(Math.PI) / (x + c);
}
export const erfc = x => x >= 0 ? Math.exp(-x * x) * erfcx(x) : 2 - Math.exp(-x * x) * erfcx(-x);
/** θ(y, t) = (T − Ti)/(Taw − Ti) = erfc(y/2√(αt)) − exp(hy/k + h²αt/k²) erfc(y/2√(αt) + h√(αt)/k). */
export function emiciTeta(y, t, { h, k, alfa }) {
  if (!(t > 0)) return 0;
  const a = y / (2 * Math.sqrt(alfa * t)), b = a + h * Math.sqrt(alfa * t) / k;
  return erfc(a) - Math.exp(-a * a) * erfcx(b);
}
/** Yüzeyin sınır sıcaklığına ulaşma süresi (s). */
export function emiciSure({ h, k, alfa, Ti, Taw, Tsinir }) {
  const hedef = (Tsinir - Ti) / (Taw - Ti); if (hedef >= 1) return Infinity;
  let a = 0, b = 1; while (emiciTeta(0, b, { h, k, alfa }) < hedef && b < 1e7) b *= 2;
  for (let i = 0; i < 200; i++) { const m = 0.5 * (a + b); if (emiciTeta(0, m, { h, k, alfa }) < hedef) a = m; else b = m; }
  return 0.5 * (a + b);
}
export function emiciProfili({ pc = 5e6, Tc = 3500, malzeme = 'ofhc', Ti = 300, K = istasyonlar() } = {}) {
  const gaz = gazDurumu(pc, Tc), m = MALZEME[malzeme], alfa = m.k / (m.rho * m.cp), Tort = 0.5 * (Ti + m.sinir);
  const ist = K.ist.slice(0, K.iCeket + 1).map(st => { const g = gazTarafi(gaz, st, Tort), sure = emiciSure({ h: g.h, k: m.k, alfa, Ti, Taw: g.Taw, Tsinir: m.sinir }); return { ...st, hg: g.h, Taw: g.Taw, sure, nufuz: Math.sqrt(alfa * sure) }; });
  const iEnKisa = ist.reduce((b, s, i) => s.sure < ist[b].sure ? i : b, 0);
  return { gaz, malzeme: m, alfa, Ti, ist, iEnKisa, sureBogaz: ist[iEnKisa].sure };
}
