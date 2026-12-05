/* tane-model.mjs — Katı yakıt tanesinin yüzey gerilemesi (burnback) ve iç balistiği. SAF modül (DOM yok):
   tane-isci.mjs (Web Worker) ve scripts/validate-roket-yakit.mjs içe aktarır.

   Geometri: kesit [-1, 1]² ızgarasında; gövde yarıçapı R = 0,96 (birimsiz, gerçek boyut MOTOR.R ile ölçeklenir).
   Maske: 1 = kanal (gaz), 0 = yakıt, 2 = gövde dışı.
   Gerileme: her yüzey öğesi kendi normali boyunca eşit hızla ilerler (Piobert ilkesi) → yanan yüzey, kanaldan
   uzaklık alanının d = w eş-düzey eğrisidir (Huygens / eikonal |∇d| = 1). Uzaklık alanı Felzenszwalb–Huttenlocher
   kesin Öklid uzaklık dönüşümüyle (EDT, O(N)) hesaplanır — hızlı yürüme (fast marching) yönteminin çözdüğü eikonal
   denklemin kesin çözümüdür. Çevre: d alanında yürüyen kareler (marching squares) eğri uzunluğu, gövde içinde.

   İç balistik (Sutton & Biblarz, katı motor bölümü):
     Saint-Robert (Vieille) yasası  r = a·pc^n
     kütle dengesi                   ρp·r·Ab = pc·At/c*   →   pc = (ρp·a·c*·Ab/At)^(1/(1−n))
     itki                            F = CF·pc·At
   Duyarlılık: dpc/pc = (1/(1 − n))·dAb/Ab — n → 1 kararsız. */

export const R_GOVDE = 0.96;

/* ───────── geometri ───────── */
function poligonIcinde(x, y, P) {
  let ic = false;
  for (let i = 0, j = P.length - 1; i < P.length; j = i++) {
    const [xi, yi] = P[i], [xj, yj] = P[j];
    if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) ic = !ic;
  }
  return ic;
}
export const TANELER = Object.freeze({
  tup: { ad: 'Boru (iç kanal)', kisa: 'boru', r0: 0.32 },
  bates: { ad: 'BATES (4 bölüm)', kisa: 'BATES', r0: 0.32, bolum: 4, Lb: 1.6 },          // Lb: bölüm boyu / R_govde
  yildiz: { ad: 'Yıldız (6 kollu)', kisa: 'yıldız', kol: 6, ri: 0.3, rp: 0.62, uc: 0.06 },
  tekerlek: { ad: 'Tekerlek (8 kollu)', kisa: 'tekerlek', kol: 8, r0: 0.24, rk: 0.7, gen: 0.07 },
  finocyl: { ad: 'Finocyl', kisa: 'finocyl', kol: 6, r0: 0.3, rk: 0.78, gen: 0.07, Lkanat: 0.35 },     // Lkanat: kanatlı bölüm / toplam boy
  cyuva: { ad: 'C-yuva', kisa: 'C-yuva', r0: 0.22, yg: 0.09, yr: 0.8 },
  uc: { ad: 'Uçtan yanan', kisa: 'uçtan yanan' },
});
/** Kanal testi üreticisi: geometri verisi bir kez kurulur (yıldız çokgeni, kol yönleri), dönen (x, y) → boole. */
export function kanalFn(tur, p = TANELER[tur]) {
  switch (tur) {
    case 'tup': case 'bates': return (x, y) => x * x + y * y < p.r0 * p.r0;
    case 'yildiz': {
      const P = [];
      for (let k = 0; k < 2 * p.kol; k++) { const a = k * Math.PI / p.kol; const rr = k % 2 ? p.ri : p.rp; P.push([rr * Math.cos(a), rr * Math.sin(a)]); }
      const uclar = []; for (let k = 0; k < p.kol; k++) { const a = 2 * k * Math.PI / p.kol; uclar.push([(p.rp - p.uc) * Math.cos(a), (p.rp - p.uc) * Math.sin(a)]); }
      return (x, y) => { if (x * x + y * y > p.rp * p.rp) return false; if (poligonIcinde(x, y, P)) return true; return uclar.some(([ux, uy]) => Math.hypot(x - ux, y - uy) < p.uc); };
    }
    case 'tekerlek': case 'finocyl': {
      const yon = []; for (let k = 0; k < p.kol; k++) { const a = 2 * k * Math.PI / p.kol + (tur === 'finocyl' ? Math.PI / p.kol : 0); yon.push([Math.cos(a), Math.sin(a)]); }
      return (x, y) => {
        if (x * x + y * y < p.r0 * p.r0) return true;
        for (const [c, s] of yon) { const u = x * c + y * s, v = -x * s + y * c; if (u > 0 && u < p.rk && Math.abs(v) < p.gen / 2) return true; if (Math.hypot(u - p.rk, v) < p.gen / 2) return true; }
        return false;
      };
    }
    case 'cyuva': return (x, y) => x * x + y * y < p.r0 * p.r0 || (x > 0 && x < p.yr && Math.abs(y) < p.yg / 2) || Math.hypot(x - p.yr, y) < p.yg / 2;
    case 'uc': return () => false;
    default: throw new Error(`bilinmeyen tane: ${tur}`);
  }
}
export const kanalMi = (tur, x, y) => kanalFn(tur)(x, y);
/** N × N maske; geometri `tur` (finocyl için kanatlı kesit). */
export function maske(tur, N, kanal = kanalFn(tur)) {
  const m = new Uint8Array(N * N);
  for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) {
    const x = -1 + (i + 0.5) * 2 / N, y = -1 + (j + 0.5) * 2 / N;
    m[j * N + i] = Math.hypot(x, y) >= R_GOVDE ? 2 : kanal(x, y) ? 1 : 0;
  }
  return m;
}

/* ───────── kesin Öklid uzaklık dönüşümü (Felzenszwalb & Huttenlocher 2012) ───────── */
const INF = 1e20;
function edt1(f, n, d, v, z) {
  let k = 0; v[0] = 0; z[0] = -INF; z[1] = INF;
  for (let q = 1; q < n; q++) {
    let s = ((f[q] + q * q) - (f[v[k]] + v[k] * v[k])) / (2 * q - 2 * v[k]);
    while (s <= z[k]) { k--; s = ((f[q] + q * q) - (f[v[k]] + v[k] * v[k])) / (2 * q - 2 * v[k]); }
    k++; v[k] = q; z[k] = s; z[k + 1] = INF;
  }
  k = 0;
  for (let q = 0; q < n; q++) { while (z[k + 1] < q) k++; d[q] = (q - v[k]) * (q - v[k]) + f[v[k]]; }
}
function edt2(g, N) {
  const f = new Float64Array(N), d = new Float64Array(N), v = new Int32Array(N), z = new Float64Array(N + 1);
  for (let i = 0; i < N; i++) { for (let j = 0; j < N; j++) f[j] = g[j * N + i]; edt1(f, N, d, v, z); for (let j = 0; j < N; j++) g[j * N + i] = d[j]; }
  for (let j = 0; j < N; j++) { for (let i = 0; i < N; i++) f[i] = g[j * N + i]; edt1(f, N, d, v, z); for (let i = 0; i < N; i++) g[j * N + i] = d[i]; }
  return g;
}
/** İşaretli uzaklık (piksel): yakıtta kanaldan uzaklık − ½, kanalda −(yakıta uzaklık − ½). Sıfır düzeyi hücre merkezleri
    arasından geçer; köşegen komşularda pah oluşur. İlk sınırın merdiven etkisi gerileme() içinde düzeltilir. */
export function uzaklik(m, N) {
  const go = new Float64Array(N * N), gi = new Float64Array(N * N);
  for (let i = 0; i < N * N; i++) { go[i] = m[i] === 1 ? 0 : INF; gi[i] = m[i] === 1 ? INF : 0; }
  edt2(go, N); edt2(gi, N);
  const out = new Float32Array(N * N);
  for (let i = 0; i < N * N; i++) out[i] = m[i] === 1 ? -(Math.sqrt(gi[i]) - 0.5) : Math.sqrt(go[i]) - 0.5;
  return out;
}

/* ───────── yürüyen kareler: d = w eğrisinin gövde içindeki uzunluğu ───────── */
export function cevre(dd, m, N, w) {
  let L = 0;
  const h = 2 / N;
  for (let j = 0; j < N - 1; j++) for (let i = 0; i < N - 1; i++) {
    const a = dd[j * N + i], b = dd[j * N + i + 1], c = dd[(j + 1) * N + i + 1], e = dd[(j + 1) * N + i];
    const k = (a > w ? 1 : 0) | (b > w ? 2 : 0) | (c > w ? 4 : 0) | (e > w ? 8 : 0);
    if (k === 0 || k === 15) continue;
    const xm = -1 + (i + 1) * h, ym = -1 + (j + 1) * h;
    if (Math.hypot(xm, ym) > R_GOVDE - 0.5 * h) continue;          // gövde duvarına değen ön sayılmaz (sönen bölüm)
    const t = (p, q) => (w - p) / (q - p);
    const P = [];
    if ((k & 1) !== ((k >> 1) & 1)) P.push([t(a, b), 0]);
    if (((k >> 1) & 1) !== ((k >> 2) & 1)) P.push([1, t(b, c)]);
    if (((k >> 2) & 1) !== ((k >> 3) & 1)) P.push([1 - t(c, e), 1]);
    if (((k >> 3) & 1) !== (k & 1)) P.push([0, 1 - t(e, a)]);
    if (P.length === 2) L += Math.hypot(P[0][0] - P[1][0], P[0][1] - P[1][1]);
    else if (P.length === 4) L += Math.hypot(P[0][0] - P[1][0], P[0][1] - P[1][1]) + Math.hypot(P[2][0] - P[3][0], P[2][1] - P[3][1]);
  }
  return L * h;                         // birimsiz uzunluk ([-1, 1] karesinde)
}
/** Kanal alanı (yanmış kesit) d ≤ w, gövde içinde (birimsiz alan). */
export function kanalAlani(dd, m, N, w) {
  let n = 0; for (let i = 0; i < N * N; i++) if (m[i] !== 2 && dd[i] <= w) n++;   // hücre sayımı (kanal alanı)
  return n * (2 / N) ** 2;
}

/**
 * Bir tane için gerileme eğrileri. Dönen: { web: [w], P: [çevre], A: [kanal alanı], wmax } (birimsiz, R_govde tabanlı değil,
 * [-1, 1] kare ölçeği). nWeb noktada, w = 0 … wmax.
 */
export function gerileme(tur, N = 384, nWeb = 120) {
  if (tur === 'uc') return { web: [0, 1], P: [0, 0], A: [0, 0], wmax: 1, uc: true };
  const m = maske(tur, N), d = uzaklik(m, N);
  let wmx = 0; for (let i = 0; i < N * N; i++) if (m[i] === 0 && d[i] > wmx) wmx = d[i];
  const web = [], P = [], A = [];
  for (let k = 0; k <= nWeb; k++) { const w = wmx * k / nWeb; web.push(w * 2 / N); P.push(cevre(d, m, N, w)); A.push(kanalAlani(d, m, N, w)); }
  /* İlk kanal sınırı hücre merdivenidir: boru sınavında çevre w = 0'da +%5, 1 px'te ≈ +%2 sapar, 3 px'ten sonra ≤ %1.
     Sınırdan 3 px'ten yakın düzeyler 3 ve 6 px düzeylerinden doğrusal dışdeğerle yazılır (validate-roket-yakit C2). */
  merdivenDuzelt(web, P, N);
  const out = { web, P, A, wmax: wmx * 2 / N, N, d, m };
  if (tur === 'finocyl') {                                 // silindirik bölüm: boru kanalı (r0 aynı)
    const mt = maske('tup', N, (x, y) => Math.hypot(x, y) < TANELER.finocyl.r0), dt = uzaklik(mt, N);
    out.Pt = web.map((w) => cevre(dt, mt, N, w * N / 2));
    merdivenDuzelt(web, out.Pt, N);
  }
  out.wDuvar = duvarWeb(d, m, N);
  return out;
}

function merdivenDuzelt(web, P, N) {
  const px = (w) => w * N / 2, k1 = web.findIndex((w) => px(w) >= 3), k2 = web.findIndex((w) => px(w) >= 6);
  if (k1 < 1 || k2 <= k1) return;
  const egim = (P[k2] - P[k1]) / (web[k2] - web[k1]);
  for (let i = 0; i < k1; i++) P[i] = P[k1] + egim * (web[i] - web[k1]);
}

/* ───────── analitik karşılaştırma ───────── */
/** Boru: P(w) = 2π(r0 + w), r0 + w < R. */
export const boruCevre = (r0, w) => (r0 + w < R_GOVDE ? 2 * Math.PI * (r0 + w) : 0);
/** BATES: N bölüm, her biri L boyunda, dış yüzey kaplı, iki uç yüzü ve iç kanal yanar. */
export function batesAlan(r0, L, Nb, w, R = R_GOVDE) {
  const r = r0 + w, Lw = L - 2 * w;
  if (r >= R || Lw <= 0) return 0;
  return Nb * (2 * Math.PI * r * Lw + 2 * Math.PI * (R * R - r * r));
}

/* ───────── iç balistik ───────── */
export const MOTOR = Object.freeze({
  R: 0.1,               // m, gövde iç yarıçapı (R_GOVDE ↔ 0,1 m)
  L: 1.0,               // m, tane boyu (kanal tanelerinde)
  rho: 1813,            // kg/m³ — Kibbey (NTRS 20240015535) Tablo 1, %18 Al APCP kuramsal yığın yoğunluk
  cstar: 1550,          // m/s — örnek değer (APCP için tipik; doğrulanmadı)
  CF: 1.6,              // örnek itki katsayısı
  rRef: 0.007,          // m/s, pRef'te yanma hızı — örnek
  pRef: 6.9e6,          // Pa
  n: 0.35,              // basınç üssü — örnek (APCP için tipik aralık 0,3–0,5; doğrulanmadı)
  pHedef: 6.0e6,        // Pa: At, ortalama yanma alanında bu basıncı verecek biçimde seçilir
});
/** a (SI): r = a·p^n → a = rRef/pRef^n. */
export const aKatsayi = (m = MOTOR) => m.rRef / m.pRef ** m.n;
/** Denge oda basıncı. */
export const denge = (Ab, At, m = MOTOR) => (m.rho * aKatsayi(m) * m.cstar * Ab / At) ** (1 / (1 - m.n));
/**
 * Yanma alanı eğrisi (m²) → zaman, basınç, itki. Ab(w): dizi; web (m). At, ortalama Ab'de pHedef verecek biçimde.
 * Dönen: { t, pc, F, At, Itop, ort } — yamuk tümlevi, dt = dw / r(pc).
 */
export function balistik(web, Ab, m = MOTOR) {
  const ort = Ab.reduce((s, v, i) => (i ? s + 0.5 * (v + Ab[i - 1]) * (web[i] - web[i - 1]) : s), 0) / (web[web.length - 1] - web[0]);
  const At = m.rho * aKatsayi(m) * m.cstar * ort / m.pHedef ** (1 - m.n);
  const pc = Ab.map((A) => (A > 0 ? denge(A, At, m) : 0));
  const t = [0]; let I = 0, mp = 0;
  for (let i = 1; i < web.length; i++) {
    const r1 = aKatsayi(m) * Math.max(pc[i - 1], 1e3) ** m.n, r2 = aKatsayi(m) * Math.max(pc[i], 1e3) ** m.n;
    const dt = (web[i] - web[i - 1]) * 0.5 * (1 / r1 + 1 / r2);
    t.push(t[i - 1] + dt);
    I += 0.5 * m.CF * At * (pc[i] + pc[i - 1]) * dt;
    mp += 0.5 * At / m.cstar * (pc[i] + pc[i - 1]) * dt;
  }
  return { t, pc, F: pc.map((p) => m.CF * p * At), At, Itop: I, mAkis: mp, ort };
}
/** Eğri sınıfı, ana yanma evresinde (son: cephenin gövdeye ilk değdiği web indisi; verilmezse ilk %90).
    Nötr: Ab ortalamanın ±%15 bandında (sap = (max − min)/ort < 0,30 — sunum ölçütü). Aksi: uçların farkına göre. */
export function sinif(Ab, son = null) {
  const n = Ab.length, k = Math.max(3, Math.min(n, son ?? Math.floor(n * 0.9)));
  const a = Ab.slice(0, k), ort = a.reduce((s, v) => s + v, 0) / a.length;
  const egim = (a[a.length - 1] - a[0]) / ort;
  const sap = (Math.max(...a) - Math.min(...a)) / ort;
  if (sap < 0.3) return { ad: 'nötr', egim, sap };
  return { ad: egim > 0 ? 'artan (progresif)' : 'azalan (regresif)', egim, sap };
}
/** Cephenin gövde duvarına ilk değdiği web (birimsiz): duvara komşu yakıt hücrelerinde en küçük uzaklık. */
export function duvarWeb(d, m, N) {
  let mn = Infinity;
  for (let j = 1; j < N - 1; j++) for (let i = 1; i < N - 1; i++) {
    const k = j * N + i; if (m[k] !== 0) continue;
    if (m[k - 1] === 2 || m[k + 1] === 2 || m[k - N] === 2 || m[k + N] === 2) mn = Math.min(mn, d[k]);
  }
  return mn * 2 / N;
}
