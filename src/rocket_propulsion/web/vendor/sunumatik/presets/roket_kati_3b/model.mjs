/* model.mjs — KATI YAKITLI MOTOR 3B: saf model (DOM ve THREE yok; node'da sınanır). 2026-12-05.
 *
 * İçerik:
 *   1 tane kesiti: dış yarıçapı 1'e normalize kesitte BAŞLANGIÇ DELİĞİNİN işaretli uzaklık alanı (analitik SDF: daire, yıldız
 *     çokgeni, kapsül ve kutu yarıklar), ızgarada örneklenir.
 *   2 yanma ilerlemesi (burnback): Piobert yasası — yüzey kendi normali doğrultusunda eşit hızla geriler. Bu, delik bölgesinin
 *     {d ≤ w} (başlangıç deliğine uzaklık ≤ w) olmasıdır: dışbükey uçlar yarıçapı w olan yaya yuvarlanır, içbükey vadiler keskin
 *     kalır. Kesit, hücre başına çokgen kırpmayla (marching squares dolgusu) kurulur; yanan çevre P(w) ve tane alanı A(w) aynı
 *     çokgenlerden gelir. Dış yüzey (gövde yalıtımı) yanmaz: alan, r ≤ 1 ile kesilir.
 *   3 yanma alanı: Ab(w) = P(w)·L_eff + (yanan uç sayısı)·A(w), L_eff = L − (yanan uç sayısı)·w.
 *   4 iç balistik: r = a·p^n (Saint-Robert / Vieille), denge p = (ρp·a·c*·Ab/At)^(1/(1−n)), F = CF·p·At,
 *     zaman t(w) = ∫dw / r(p(w)).
 *   5 ateşleme geçişi: toplu parametreli oda dolumu, alev yayılması (varsayım hızı).
 *
 * SAYI ETİKETLERİ ('kaynakli' | 'turetim' | 'varsayim' | 'gosterim'): Q tablosunda tek tek. Kaynak adreslerine erişim 2026-12-05.
 *   Space Shuttle SRB: https://en.wikipedia.org/wiki/Space_Shuttle_Solid_Rocket_Booster (D 3,71 m, boy 45,46 m, D6AC, 2 cm
 *     gövde, pc 6,252 MPa, AP %69,8 / Al %16 / PBAN %12,04); Rogers Commission Raporu c.IV https://www.nasa.gov/history/rogersrep/v1ch4.htm
 *     (O-ring 0,280 in (+0,005 −0,003), üst segmentte tang, alt segmentte clevis, NBR yalıtım + çinko kromat macun, 36 °F).
 *   Castor 30: https://en.wikipedia.org/wiki/Castor_(rocket_stage) (92 in çap, 138 in boy; 30XL lülesi ε = 56).
 *   Orion 50: https://en.wikipedia.org/wiki/Orion_(rocket_stage) (QDL-1: AP / HTPB, %19 Al).
 *   Tane geometrileri ve Ab/At, Saint-Robert, c*: Sutton & Biblarz "Rocket Propulsion Elements" katı motor bölümleri ve
 *     NASA SP-8076 — BU OTURUMDA BİRİNCİL KAYNAKTAN OKUNMADI; kavramlar genel bilgidir, sayılar aşağıda varsayım diye etiketli.
 * Sınır: iki boyutlu ofset, uçlar dışında eksenel değişimi (finocyl'in kısmi boy finleri, yıldızın uç koniği, eroziv yanma,
 * basınca bağlı a, sıcaklık duyarlılığı) modellemez. */

export const Q = Object.freeze({
  Ro:      { v: 1.0,    tur: 'gosterim', not: 'kesit dış yarıçapına normalize (gerçek ölçek motor bölümünde)' },
  rho:     { v: 1750,   tur: 'varsayim', not: 'APCP yoğunluğu, kg/m³ (tipik 1700–1800)' },
  n:       { v: 0.35,   tur: 'varsayim', not: 'basınç üssü (tipik APCP 0,3–0,5)' },
  rRef:    { v: 0.010,  tur: 'varsayim', not: 'yanma hızı 6,9 MPa\'da, m/s (10 mm/s ≈ 0,39 in/s)' },
  pRef:    { v: 6.9e6,  tur: 'varsayim', not: 'a katsayısının bağlandığı referans basınç, Pa' },
  cYildiz: { v: 1500,   tur: 'varsayim', not: 'karakteristik hız, m/s (APCP tipik 1500–1600)' },
  gama:    { v: 1.2,    tur: 'varsayim', not: 'egzoz özgül ısı oranı' },
  p0:      { v: 6.0e6,  tur: 'varsayim', not: 'tasarım oda basıncı; lüle boğazı bunu başlangıçta verecek şekilde boyutlanır (SRB nominal 6,252 MPa, kaynaklı)' },
  pa:      { v: 101325, tur: 'kaynakli', not: 'deniz seviyesi basıncı' },
});
export const aHesap = (n = Q.n.v) => Q.rRef.v / Q.pRef.v ** n;   // a, m/s/Pa^n: r(pRef) = rRef sabit kalacak şekilde
export const A_KAT = aHesap();

/* ── işaretli uzaklık alanları (delik içi < 0) ── */
const kapsul = (px, py, L, hw) => { const t = Math.max(0, Math.min(1, px / L)); return Math.hypot(px - t * L, py) - hw; };   // (0,0)→(L,0) yuvarlak uçlu yarık
const kutu = (px, py, x0, x1, hw) => { const dx = Math.max(x0 - px, px - x1), dy = Math.abs(py) - hw; return Math.hypot(Math.max(dx, 0), Math.max(dy, 0)) + Math.min(Math.max(dx, dy), 0); };
const katla = (x, y, n) => { const s = 2 * Math.PI / n, f = Math.atan2(y, x), g = ((f + s / 2) % s + s) % s - s / 2, r = Math.hypot(x, y); return [r * Math.cos(g), r * Math.sin(g)]; };
function yildizCokgeni(n, Rt, Rv) { const v = []; for (let i = 0; i < 2 * n; i++) { const a = Math.PI * i / n, r = i % 2 ? Rv : Rt; v.push([r * Math.cos(a), r * Math.sin(a)]); } return v; }
function cokgenUzaklik(v, x, y) {
  let en = Infinity, ic = false;
  for (let i = 0, j = v.length - 1; i < v.length; j = i++) {
    const [ax, ay] = v[j], [bx, by] = v[i], dx = bx - ax, dy = by - ay, t = Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)));
    en = Math.min(en, Math.hypot(x - ax - t * dx, y - ay - t * dy));
    if ((ay > y) !== (by > y) && x < ax + (y - ay) * dx / dy) ic = !ic;
  }
  return ic ? -en : en;
}

/** Tane tanımları. L: tane boyu (Ro biriminde, gösterim). uc: yanan uç sayısı. sdf(par) → (x, y) → işaretli uzaklık.
 *  beklenen: tasarım hedefi (denetim bunu ölçümle karşılaştırır). */
export const TANE = {
  bates: { ad: 'Silindirik delik (BATES)', L: 2.55, uc: 2, beklenen: 'notr', par: { r0: 0.42 },
    sdf: ({ r0 }) => (x, y) => Math.hypot(x, y) - r0 },
  yildiz: { ad: 'Yıldız', L: 3.0, uc: 0, beklenen: 'notr', par: { n: 5, Rt: 0.70, Rv: 0.45, ro: 0.04 },
    sdf: ({ n, Rt, Rv, ro }) => { const v = yildizCokgeni(n, Rt, Rv); return (x, y) => cokgenUzaklik(v, x, y) - ro; } },
  vagon: { ad: 'Vagon tekerleği', L: 3.0, uc: 0, beklenen: 'gerileyici', par: { n: 6, r0: 0.20, Lk: 0.78, hw: 0.075 },
    sdf: ({ n, r0, Lk, hw }) => (x, y) => { const [u, v] = katla(x, y, n); return Math.min(Math.hypot(x, y) - r0, kapsul(u, v, Lk, hw)); } },
  finocyl: { ad: 'Finocyl', L: 3.0, uc: 0, beklenen: 'ilerleyici', par: { n: 4, r0: 0.30, Lk: 0.55, hw: 0.05 },
    sdf: ({ n, r0, Lk, hw }) => (x, y) => { const [u, v] = katla(x, y, n); return Math.min(Math.hypot(x, y) - r0, kutu(u, v, 0, Lk, hw)); } },
  uc: { ad: 'Uç yanmalı', L: 3.0, uc: 0, beklenen: 'notr', par: {}, ucYanma: true, sdf: () => () => 1e3 },
};
export const TANE_SIRA = ['bates', 'yildiz', 'vagon', 'finocyl', 'uc'];
export const SINIF_AD = { ilerleyici: 'ilerleyici (Ab artar)', notr: 'nötr (Ab ≈ sabit)', gerileyici: 'gerileyici (Ab azalır)' };

/* ── ızgara alanı ── */
const ALAN_ONBELLEK = new Map();
/** N çift olmalı (x = 0 ve y = 0 ızgara çizgisi olsun: kesit düzlemleri düğümlerden geçer). */
export function alanKur(tur, par = {}, N = 160) {
  const T = TANE[tur], p = { ...T.par, ...par }, anahtar = tur + JSON.stringify(p) + N;
  if (ALAN_ONBELLEK.has(anahtar)) return ALAN_ONBELLEK.get(anahtar);
  const f = T.sdf(p), n1 = N + 1, d = new Float32Array(n1 * n1);
  let web = 0;
  for (let j = 0; j <= N; j++) for (let i = 0; i <= N; i++) {
    const x = -1 + 2 * i / N, y = -1 + 2 * j / N, v = f(x, y); d[j * n1 + i] = v;
    if (x * x + y * y <= 1) web = Math.max(web, v);
  }
  const F = { tur, par: p, N, d, web: T.ucYanma ? T.L : web, L: T.L, ucYanma: !!T.ucYanma, uc: T.uc };
  if (ALAN_ONBELLEK.size > 24) ALAN_ONBELLEK.delete(ALAN_ONBELLEK.keys().next().value);
  ALAN_ONBELLEK.set(anahtar, F); return F;
}

/** Hücre çokgen kırpması: tane malzemesi f = min(d − w, 1 − r [, kesit]) ≥ 0. cb.tam(x0, y0, h): bütün hücre; cb.poli(xs, ys, an, m):
 *  kırpılmış çokgen (saat yönü tersi; an[k] ≥ 0 → kenar kesişim anahtarı). kesit: 'ceyrek' → x > 0 ∧ y > 0 çeyreği kalkar. */
export function dilimKos(F, w, kesit, cb) {
  const { N, d } = F, n1 = N + 1, h = 2 / N, f = new Float64Array(n1 * n1);
  for (let j = 0; j <= N; j++) for (let i = 0; i <= N; i++) {
    const x = -1 + i * h, y = -1 + j * h;
    let v = F.ucYanma ? 1 : d[j * n1 + i] - w; v = Math.min(v, 1 - Math.hypot(x, y));
    if (kesit === 'ceyrek') v = Math.min(v, Math.max(-x, -y)); else if (kesit === 'yarim') v = Math.min(v, -y);
    f[j * n1 + i] = v;
  }
  const xs = new Float64Array(8), ys = new Float64Array(8), an = new Int32Array(8);
  for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) {
    const k0 = j * n1 + i, f0 = f[k0], f1 = f[k0 + 1], f2 = f[k0 + n1 + 1], f3 = f[k0 + n1];
    if (f0 < 0 && f1 < 0 && f2 < 0 && f3 < 0) continue;
    const x0 = -1 + i * h, y0 = -1 + j * h;
    if (f0 >= 0 && f1 >= 0 && f2 >= 0 && f3 >= 0) { cb.tam(x0, y0, h); continue; }
    const cx = [x0, x0 + h, x0 + h, x0], cy = [y0, y0, y0 + h, y0 + h], fv = [f0, f1, f2, f3];
    const anah = [k0 * 2, (k0 + 1) * 2 + 1, (k0 + n1) * 2, k0 * 2 + 1];
    let m = 0;
    for (let k = 0; k < 4; k++) {
      const a = k, b = (k + 1) & 3, fa = fv[a], fb = fv[b];
      if (fa >= 0) { xs[m] = cx[a]; ys[m] = cy[a]; an[m++] = -1; }
      if ((fa >= 0) !== (fb >= 0)) { const t = fa / (fa - fb); xs[m] = cx[a] + t * (cx[b] - cx[a]); ys[m] = cy[a] + t * (cy[b] - cy[a]); an[m++] = anah[k]; }
    }
    if (m >= 3) cb.poli(xs, ys, an, m);
  }
}

/** Kesit ölçüleri: tane alanı A (dış daire ile kesilmiş) ve yanan delik çevresi P (yalnız d = w konturu; dış çember hariç). */
export function kesitOlc(F, w) {
  let A = 0, P = 0; const h = 2 / F.N;
  dilimKos(F, w, null, {
    tam: () => { A += h * h; },
    poli: (xs, ys, an, m) => {
      let s = 0; for (let k = 0; k < m; k++) { const j = (k + 1) % m; s += xs[k] * ys[j] - xs[j] * ys[k]; } A += s / 2;
      for (let k = 0; k < m; k++) {
        const j = (k + 1) % m; if (an[k] < 0 || an[j] < 0) continue;
        const mx = (xs[k] + xs[j]) / 2, my = (ys[k] + ys[j]) / 2;
        if (Math.hypot(mx, my) < 1 - 2.2 * h) P += Math.hypot(xs[j] - xs[k], ys[j] - ys[k]);   // dış çembere yakın kesişimler yanmayan yüzey
      }
    },
  });
  return { A, P };
}

/** Yanma alanı eğrisi: w ∈ [0, web] üzerinde nokta sayısı kadar örnek. Döner: { w[], P[], A[], Ab[], Vp[], web, sinif, ... }.
 *  Boyutlar Ro biriminde (Ab: Ro², V: Ro³); gerçek ölçek için Ro² ya da Ro³ ile çarp, w için Ro ile. */
export function yanmaEgrisi(tur, par = {}, { nokta = 48, N = 160, uc = null, L: Lsec = null } = {}) {
  const F = alanKur(tur, par, N), T = TANE[tur], L = Lsec ?? T.L, ucN = uc ?? F.uc ?? 0;
  const wMax = F.ucYanma ? L : Math.min(F.web, ucN ? L / 2 : Infinity), W = [], P = [], A = [], Ab = [], Vp = [], Le = [];
  for (let k = 0; k <= nokta; k++) {
    const w = wMax * k / nokta * 0.9999;
    let a, p;
    if (F.ucYanma) { a = Math.PI; p = 0; } else ({ A: a, P: p } = kesitOlc(F, w));
    const le = F.ucYanma ? L - w : L - ucN * w;
    W.push(w); P.push(p); A.push(a); Le.push(le);
    Ab.push(F.ucYanma ? Math.PI : p * le + ucN * a); Vp.push(a * le);
  }
  const i50 = Math.round(nokta * 0.5), i70 = Math.round(nokta * 0.7), oran = Ab[i50] / Ab[0];   // ana yanma: ilk %70 (kalan: sliver ve kuyruk)
  const sinif = sinifla(Ab);
  let en = Infinity, bu = -Infinity; for (let k = 0; k <= i70; k++) { en = Math.min(en, Ab[k]); bu = Math.max(bu, Ab[k]); }
  return { tur, F, w: W, P, A, Ab, Vp, Le, web: wMax, L, oran, sinif, salinim: (bu - en) / Ab[0], ucN };
}

/** w'ye doğrusal ara değerleme. */
export function araDeger(egri, dizi, w) {
  const W = egri.w, n = W.length - 1; if (w <= W[0]) return dizi[0]; if (w >= W[n]) return dizi[n];
  const f = w / W[n] * n, i = Math.min(n - 1, Math.floor(f)); return dizi[i] + (dizi[i + 1] - dizi[i]) * (f - i);
}

/* ── iç balistik ── */
export const yanmaHizi = (p, a = A_KAT, n = Q.n.v) => a * p ** n;
export const dengeBasinci = (KnAbAt, { rho = Q.rho.v, a = A_KAT, cy = Q.cYildiz.v, n = Q.n.v } = {}) => (rho * a * cy * KnAbAt) ** (1 / (1 - n));
export const KnTasarim = (p0 = Q.p0.v, { rho = Q.rho.v, a = A_KAT, cy = Q.cYildiz.v, n = Q.n.v } = {}) => p0 ** (1 - n) / (rho * a * cy);
/** Boğaz alanı: başlangıç Ab'sinin tasarım basıncını vermesi için (R: gerçek dış yarıçap, m). */
export const bogazAlani = (egri, R, p0 = Q.p0.v) => egri.Ab[0] * R * R / KnTasarim(p0);
export const gamaGamma = (g) => Math.sqrt(g) * (2 / (g + 1)) ** ((g + 1) / (2 * (g - 1)));   // Γ(γ), c* = √(RT)/Γ
export const RT = (cy = Q.cYildiz.v, g = Q.gama.v) => (cy * gamaGamma(g)) ** 2;               // R·Tc (J/kg), c*'dan türetim
/** İtki katsayısı (ideal): izantropik, pe ile pa farkı dahil. */
export function itkiKatsayisi(g, eps, pc, pa) {
  const Me = machAlandan(eps, g), peOran = (1 + 0.5 * (g - 1) * Me * Me) ** (-g / (g - 1));
  const CFm = Math.sqrt((2 * g * g / (g - 1)) * (2 / (g + 1)) ** ((g + 1) / (g - 1)) * (1 - peOran ** ((g - 1) / g)));
  return { Me, pe: peOran * pc, CF: CFm + (peOran - pa / pc) * eps };
}
export function machAlandan(eps, g) {   // süpersonik dal, bisection (A/A*)(M) = eps
  const af = (M) => (1 / M) * ((2 / (g + 1)) * (1 + 0.5 * (g - 1) * M * M)) ** ((g + 1) / (2 * (g - 1)));
  let a = 1, b = 20; for (let i = 0; i < 80; i++) { const c = (a + b) / 2; if (af(c) < eps) a = c; else b = c; } return (a + b) / 2;
}

const P_KESIM = 0.5e6;
/** İtki–zaman: gövde yarıçapı R (m), boğaz alanı At (m²), ε. Döner dizi (t, w, p, F, r, Ab/At). */
export function itkiZaman(egri, { R, At, eps = 12, pa = Q.pa.v, adim = 240, n = Q.n.v } = {}) {
  const sat = [], g = Q.gama.v, a = aHesap(n); let t = 0, Isp = 0, topIt = 0;
  const wN = egri.web, dw = wN / adim;
  let w = 0;
  for (let k = 0; k <= adim; k++) {
    w = Math.min(wN * 0.9999, k * dw);
    const Ab = araDeger(egri, egri.Ab, w) * R * R, Kn = Ab / At, p = dengeBasinci(Kn, { a, n }), r = yanmaHizi(p, a, n);
    const cf = itkiKatsayisi(g, eps, p, pa).CF, F = cf * p * At;
    if (k > 0 && p < P_KESIM) break;   // kuyruk (sliver) kesilir: p < 0,5 MPa — ders amaçlı kesim, gerçek kuyruk uzundur
    sat.push({ t, w: w * R, wn: w, p, F, r, Kn, Ab });
    t += dw * R / r;
  }
  for (let k = 1; k < sat.length; k++) topIt += 0.5 * (sat[k].F + sat[k - 1].F) * (sat[k].t - sat[k - 1].t);
  return { sat, tYanma: t, itkiImpuls: topIt, Fort: topIt / t, pMax: Math.max(...sat.map(s => s.p)), pMin: Math.min(...sat.map(s => s.p)), FMax: Math.max(...sat.map(s => s.F)) };
}
/** Zamanda örnek (doğrusal ara değerleme). */
export function zamanda(it, t) {
  const S = it.sat; if (t <= 0) return S[0]; if (t >= S[S.length - 1].t) return S[S.length - 1];
  let lo = 0, hi = S.length - 1; while (hi - lo > 1) { const m = (lo + hi) >> 1; if (S[m].t <= t) lo = m; else hi = m; }
  const f = (t - S[lo].t) / (S[hi].t - S[lo].t), L = (k) => S[lo][k] + (S[hi][k] - S[lo][k]) * f;
  return { t, w: L('w'), wn: L('wn'), p: L('p'), F: L('F'), r: L('r'), Kn: L('Kn'), Ab: L('Ab') };
}

/* ── ateşleme geçişi (toplu parametreli) ──
 * dp/dt = (RT/V)·(ṁ_ig + ṁ_yan − ṁ_lüle) − (p/V)·dV/dt ; ṁ_yan = ρ·Ab·s(t)·r(p) ; s = tutuşan yüzey oranı = min(1, vYay·t / L_tane)
 * V = V_boş0 + yanan hacim. Lüle kapağı p ≥ pAc iken açılır (ṁ_lüle = p·At/c*). Bütün ateşleyici ve yayılma sayıları VARSAYIMDIR. */
export const ATES = Object.freeze({
  vYay: { v: 80, tur: 'varsayim', not: 'alev yayılma hızı, m/s (tane boyunca; gerçek değer geometri ve ateşleyiciye bağlı)' },
  mAt: { v: 6, tur: 'varsayim', not: 'ateşleyici debisi, kg/s' }, tAt: { v: 0.12, tur: 'varsayim', not: 'ateşleyici süresi, s' },
  pAc: { v: 0.8e6, tur: 'varsayim', not: 'lüle kapağının açılma basıncı, Pa' }, p0: { v: 0.1e6, tur: 'varsayim', not: 'ilk oda basıncı (ortam), Pa' },
});
export function atesleme(egri, { R, At, Lg, Vboş, eps = 12, tSon = 1.2, dt = 2e-4, vYay = ATES.vYay.v, mAt = ATES.mAt.v } = {}) {
  const rt = RT(), cy = Q.cYildiz.v, kay = []; let p = ATES.p0.v, V = Vboş, Vyan = 0, t = 0, acik = false;
  const Ab0 = egri.Ab[0] * R * R;
  for (let k = 0; t <= tSon; k++, t = k * dt) {
    const s = Math.min(1, vYay * t / Lg), mIg = t < ATES.tAt.v ? mAt : 0;
    if (p >= ATES.pAc.v) acik = true;   // lüle kapağı bir kez açılınca kapanmaz
    const mYan = Q.rho.v * Ab0 * s * yanmaHizi(p), mLule = acik ? p * At / cy : 0;
    const dV = Ab0 * s * yanmaHizi(p);
    const dp = (rt / V) * (mIg + mYan - mLule) - (p / V) * dV;
    if (k % 25 === 0) kay.push({ t, p, s, mYan, mLule, mIg });
    p = Math.max(ATES.p0.v, p + dp * dt); V += dV * dt; Vyan += dV * dt;
  }
  const pDenge = dengeBasinci(Ab0 / At);
  let t90 = null; for (const o of kay) if (o.p >= 0.9 * pDenge) { t90 = o.t; break; }
  return { kay, pDenge, t90, Vyan, tAc: kay.find(o => o.mLule > 0)?.t ?? null };
}

/** Eğrinin kalıp özeti: nötrlük salınımı, ilerleyici/gerileyici işareti. */
export function sinifla(Ab, tol = 0.15) { const o = Ab[Math.round((Ab.length - 1) * 0.5)] / Ab[0]; return o > 1 + tol ? 'ilerleyici' : o < 1 - tol ? 'gerileyici' : 'notr'; }

/** Bilinear örnek: d(x, y) ızgaradan. */
export function dornek(F, x, y) {
  const { N, d } = F, n1 = N + 1, fx = (x + 1) / 2 * N, fy = (y + 1) / 2 * N;
  const i = Math.max(0, Math.min(N - 1, Math.floor(fx))), j = Math.max(0, Math.min(N - 1, Math.floor(fy))), tx = fx - i, ty = fy - j;
  const a = d[j * n1 + i], b = d[j * n1 + i + 1], c = d[(j + 1) * n1 + i], e = d[(j + 1) * n1 + i + 1];
  return (a * (1 - tx) + b * tx) * (1 - ty) + (c * (1 - tx) + e * tx) * ty;
}
/** Merkezden ang doğrultusunda w konturunun yarıçapı (delik duvarı); bulunamazsa null. */
export function duvarYaricapi(F, w, ang) {
  if (F.ucYanma) return null;
  const c = Math.cos(ang), s = Math.sin(ang); let r0 = 0, f0 = dornek(F, 0, 0) - w;
  for (let k = 1; k <= 200; k++) { const r = k / 200, f = dornek(F, r * c, r * s) - w; if (f0 < 0 && f >= 0) { return r0 + (r - r0) * (-f0) / (f - f0); } r0 = r; f0 = f; }
  return null;
}
