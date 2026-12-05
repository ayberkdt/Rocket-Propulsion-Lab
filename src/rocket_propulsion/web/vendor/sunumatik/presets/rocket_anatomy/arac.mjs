/* ROKET ANATOMİSİ — aracın saf tanımı (three yok, DOM yok; scripts/validate-roket-anatomi.mjs sınar).
 *
 * Bütün ölçüler launch_vehicle/lv-parts.mjs kataloğundan gelir: iki kademeli kerolox araç, 3,7 m çekirdek. Burada
 * katalogun söylemediği şeyler HESAPLANIR, yazılmaz:
 *
 *   tankProfil     elipsoidal kubbeli tank konturu (kubbe yüksekliği = 0,7 R; katalogun hacim formülüyle aynı)
 *   sivi           tankın içindeki sıvının yüksekliği: itici kütlesi / yoğunluk = alt kutuptan tümlenen hacim
 *   isil           sıvı → Al-Li duvar → SOFI köpük → hava; tek boyutlu kararlı iletim, arayüz sıcaklıkları
 *   ogive          teğet ogive kaporta burnu: ρ = (R² + L²) / 2R
 *   motor          de Laval çanı (deck_themes/hesap lule profili), çıkış çapından boğaz yarıçapına
 *   motorHalkasi   8 + 1 motor dizilimi; çan ağızları birbirine ve çekirdek kenarına değmez
 *
 * Koordinat: metre, z uçuş ekseni, z = 0 motor yatak düzlemi (katalogla aynı). three tarafında y = z. */
import { PARTS, RHO_LOX, RHO_RP1, partById } from '../launch_vehicle/lv-parts.mjs';
import { lule } from '../deck_themes/hesap.mjs';

export const R_CEKIRDEK = 3.7 / 2;
const parca = id => partById(id);
const aralik = id => { const p = parca(id); return { z0: p.pos[2] - p.size[2] / 2, z1: p.pos[2] + p.size[2] / 2, R: p.size[0] / 2, p }; };

/* ── tank konturu: alt kutup → silindir → üst kutup; kubbe elips yarı eksenleri (R, k·R) ── */
export function tankGeo(id) {
  const { z0, z1, R, p } = aralik(id), k = p.detay?.domeRatio ?? 1, h = k * R;
  return { id, z0, z1, R, h, sil0: z0 + h, sil1: z1 - h, k };
}
/** kontur noktaları [r, z]; ic > 0 ise içe kaydırılmış (duvar iç yüzü) */
export function tankProfil(id, { ic = 0, n = 24 } = {}) {
  const g = tankGeo(id), R = g.R - ic, h = g.h - ic, P = [];
  for (let i = 0; i <= n; i++) { const t = -Math.PI / 2 + (Math.PI / 2) * i / n; P.push([R * Math.cos(t), g.sil0 + h * Math.sin(t)]); }
  for (let i = 0; i <= n; i++) { const t = (Math.PI / 2) * i / n; P.push([R * Math.cos(t), g.sil1 + h * Math.sin(t)]); }
  P[0][0] = 0; P[P.length - 1][0] = 0;
  return P;
}
/** tankın z'ye kadar iç hacmi (duvar iç yüzüne göre, kalınlık ihmal; katalogla aynı varsayım) */
export function hacimZ(id, z) {
  const g = tankGeo(id), R = g.R, h = g.h, kap = (a, b) => Math.PI * R * R * (b - a);
  /* elipsoit kubbe kesiti: r²(u) = R² (1 − u²/h²); alt kubbede u = sil0 − z */
  const kubbe = u => Math.PI * R * R * (u - u ** 3 / (3 * h * h));          // ∫0^u π r² du (u kutuptan değil, ekvatordan ölçülür)
  const zz = Math.max(g.z0, Math.min(g.z1, z));
  let V = 0;
  /* alt kubbe: kutuptan (u = h) ekvatora (u = 0) */
  const uAlt = Math.max(0, g.sil0 - zz);   // ekvatordan aşağı mesafe; sıvı z'ye kadarsa kubbenin [uAlt, h] kısmı dolu
  V += kubbe(h) - kubbe(Math.min(h, uAlt));
  if (zz > g.sil0) V += kap(g.sil0, Math.min(zz, g.sil1));
  if (zz > g.sil1) V += kubbe(zz - g.sil1);
  return V;
}
export const tankHacmi = id => hacimZ(id, Infinity);
/** tanktaki sıvı: katalogdaki itici kütlesi (mountsTo = tank) ve yoğunluk → seviye (ikiye bölme) */
export function sivi(tankId) {
  const dolgu = PARTS.find(q => q.mountsTo === tankId && q.sistem === 'yakit'), lox = /lox/.test(tankId);
  const rho = lox ? RHO_LOX : RHO_RP1, V = dolgu.massKg / rho, g = tankGeo(tankId), Vt = tankHacmi(tankId);
  let a = g.z0, b = g.z1;
  for (let i = 0; i < 80; i++) { const m = (a + b) / 2; if (hacimZ(tankId, m) < V) a = m; else b = m; }
  return { akiskan: lox ? 'LOX' : 'RP-1', rho, kg: dolgu.massKg, V, Vtank: Vt, seviye: (a + b) / 2, bosluk: (Vt - V) / Vt };
}

/* ── ısıl katmanlar: LOX → Al-Li duvar → SOFI → hava (kararlı, tek boyut, düzlem duvar; R = 1,85 m'de eğrilik ihmal) ──
 * Malzeme değerleri TİPİK büyüklüklerdir (bu oturumda bir veri sayfasından okunmadı): Al-Li k ≈ 90 W/m·K,
 * püskürtme köpük (SOFI) k ≈ 0,025 W/m·K, rüzgârlı rampada dış taşınım h ≈ 15 W/m²·K. */
export const ISIL = { Tsivi: 90.2, Thava: 300, duvar: { ad: 'Al-Li duvar', t: 0.005, k: 90 }, kopuk: { ad: 'SOFI köpük', t: 0.025, k: 0.025 }, h: 15 };
export function isil(I = ISIL) {
  const Rd = I.duvar.t / I.duvar.k, Rk = I.kopuk.t / I.kopuk.k, Rh = 1 / I.h, q = (I.Thava - I.Tsivi) / (Rd + Rk + Rh);
  const Tic = I.Tsivi, Tdk = Tic + q * Rd, Tdis = Tdk + q * Rk;
  return { q, Tic, Tduvar: Tdk, Tdis, Rd, Rk, Rh, payKopuk: Rk / (Rd + Rk + Rh) };
}
/** sıcaklık → renk (90 K mavi … 300 K gri … 700 K turuncu); lejantla aynı durak listesi */
export const RENK_DURAK = [[90, [0.16, 0.36, 0.95]], [180, [0.35, 0.75, 0.95]], [290, [0.86, 0.86, 0.84]], [450, [0.98, 0.62, 0.25]], [700, [0.92, 0.25, 0.18]]];
export function sicaklikRenk(T) {
  const D = RENK_DURAK; if (T <= D[0][0]) return D[0][1]; if (T >= D.at(-1)[0]) return D.at(-1)[1];
  const i = D.findIndex(d => d[0] >= T), [T0, c0] = D[i - 1], [T1, c1] = D[i], u = (T - T0) / (T1 - T0);
  return c0.map((v, j) => v + (c1[j] - v) * u);
}

/* ── kaporta: silindir gövde + teğet ogive burun ── */
export function kaportaGeo() {
  const g = aralik('baslik-govde'), b = aralik('baslik-burun');
  return { R: g.R, z0: g.z0, z1: g.z1, zUc: b.z1, L: b.z1 - b.z0 };
}
/** teğet ogive: x burun ucundan geriye, y(x) = √(ρ² − (L − x)²) + R − ρ; tabanda eğim sıfır (teğet) */
export function ogive(R, L, n = 40) {
  const rho = (R * R + L * L) / (2 * R), P = [];
  for (let i = 0; i <= n; i++) { const x = L * i / n; P.push([Math.sqrt(Math.max(0, rho * rho - (L - x) ** 2)) + R - rho, L - x]); }
  return { rho, P };   // P: [r, yükseklik tabandan]
}
export function kaportaProfil({ ic = 0, n = 40 } = {}) {
  const K = kaportaGeo(), O = ogive(K.R, K.L, n);
  /* ogive P uçtan tabana sıralı: ters çevrilir, taban (silindir tepesiyle aynı nokta) atlanır; son nokta uç, r = 0 */
  return [[K.R - ic, K.z0], [K.R - ic, K.z1], ...O.P.slice(0, -1).reverse().map(([r, y]) => [Math.max(0, r - ic), K.z1 + y])].map(([r, z], i, l) => (i === l.length - 1 ? [0, z] : [r, z]));
}

/* ── motorlar: çan profili deck_themes/hesap lule() kesitinden (boğaz yarıçapı 1 birim), çıkış çapına ölçekli ── */
export const MOTOR = {
  s1: { eps: 16, cikisCap: 0.80, uzunluk: 2.4 },     // deniz seviyesi motoru; katalog zarfı 1,35 m ama 8+1 dizilimde ağız 0,80 m'yi geçemez
  s2: { eps: 165, cikisCap: 2.45, uzunluk: 3.4 },    // vakum motoru; katalog: alan oranı 165, zarf 2,45 m
};
export function motorProfil(ad) {
  const M = MOTOR[ad], L = lule({ eps: M.eps, n: 90 }), Rt = M.cikisCap / 2 / L.Re;
  const x0 = L.pts[0].x, x1 = L.pts.at(-1).x, s = Rt;   // boğaz yarıçapı birimi → metre
  return { Rt, Re: M.cikisCap / 2, eps: M.eps, Me: L.Me, uzunlukOrani: (x1 - x0) * s, P: L.pts.map(p => [p.r * s, -(p.x - x0) * s]), Lc: L.Lc * s };
}
/** 8 + 1 dizilim: dış motorlar katalogdaki halka yarıçapında; komşu ağızlar arası kiriş ve çekirdek payı */
export function motorHalkasi() {
  const p = parca('s1-motor'), r = p.dizilim.r, n = p.qty ?? 9, dis = n - (p.dizilim.merkez ? 1 : 0), d = MOTOR.s1.cikisCap;
  const konum = [...(p.dizilim.merkez ? [[0, 0]] : []), ...Array.from({ length: dis }, (_, i) => { const a = 2 * Math.PI * i / dis; return [r * Math.cos(a), r * Math.sin(a)]; })];
  return { r, n, konum, kiris: 2 * r * Math.sin(Math.PI / dis), merkezAralik: r, cap: d, kenarPay: R_CEKIRDEK - (r + d / 2) };
}

/* ── istasyonlar (görünümlerin ve etiketlerin ortak sözlüğü) ── */
export const IST = Object.freeze({
  itki: aralik('itki-yapisi'), rp1: tankGeo('s1-rp1-tank'), araTank: aralik('ara-tank'), lox: tankGeo('s1-lox-tank'),
  araKademe: aralik('ara-kademe'), s2koni: aralik('s2-itki-konisi'), s2motor: aralik('s2-motor'), s2rp1: tankGeo('s2-rp1-tank'), s2lox: tankGeo('s2-lox-tank'),
  adaptor: aralik('yuk-adaptoru'), yuk: aralik('faydali-yuk'), kaporta: kaportaGeo(),
});
export const KATALOG = { parca, aralik };
