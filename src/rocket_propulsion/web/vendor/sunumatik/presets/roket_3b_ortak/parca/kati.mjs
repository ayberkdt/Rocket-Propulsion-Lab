/* kati.mjs — KATI YAKITLI MOTOR parça kütüphanesi (2026-12-05).
 * Fabrikalar (sözleşme: kurXxx(THREE, M, secenek) → THREE.Group; userData { ad, kaynak, olcek, baglanti, ayarla, kesit, ucgen, cizim }):
 *   kurKatiTane      tek tane segmenti: kesit geometrisi (BATES, yıldız, vagon tekerleği, finocyl, uç yanmalı) gerçek 3B, yanma ilerlemesi
 *                    (Piobert ofseti) ile yeniden kurulur; yanan yüzey turuncu ve isli, yanmamış APCP gri-pembe pürüzlü
 *   kurKatiMotor     tam motor: kompozit ya da çelik gövde, EPDM yalıtım, astar, tane, ön kubbe + S&A + ateşleyici (pyrogen / piroteknik),
 *                    arka kubbe, esnek yataklı (flex seal) gimbal'lı lüle (C-C boğaz, karbon-fenolik çıkış konisi), TVC eyleyicileri
 *   kurSahaEklemi    segmentli güçlendirici saha eklemi: tang-clevis, O-ring, pimler, yalıtım, macun; segment istifi
 * Tane kesit modeli ve sayılar: ../../roket_kati_3b/model.mjs (Piobert ofseti, iç balistik; sayı etiketleri orada ve sayfa README'sinde).
 * Kaynak/etiket: Shuttle SRB ölçüleri (D 3,71 m, 0,5 in gövde, O-ring 0,280 in, NBR yalıtım + çinko kromat macun, tang üst / clevis alt):
 *   Wikipedia SRB + Rogers Commission c.IV (erişim 2026-12-05). Castor 30 çapı 92 in: Wikipedia Castor. Bütün iç yapı, kalınlık, oluk ve lüle
 *   katmanı ölçüleri GÖSTERİMDİR (belirli bir motorun çizimi değildir); ayrı etiketlenenler dışında. Aralıklar çizimde abartılıdır.
 * Eksen +Y; ön kubbe üstte, lüle aşağıda; akış −Y. Kesit 'ceyrek' (x>0 ∧ z>0 kalkar). */
import { kurucu, donelGeo, donelDilimGeo, cylGeoY, civatalar, daireKonum, kaynakGeo, oHalkaGeo, konnektor, boru, AKIS_RENK, TAM, kelepce, pahliKutuGeo } from './temel.mjs';
import { kurEyleyici } from './yapi.mjs';
import { alev } from './yanma.mjs';
import { yakinsakKontur, raoKontur } from '../../roket_motor_ortak/fizik.mjs';
import { TANE, alanKur, dilimKos, yanmaEgrisi, bogazAlani } from '../../roket_kati_3b/model.mjs';

/* ── tane malzemesi: APCP gri-pembe pürüzlü kauçuksu, yanan yüzey isli + turuncu akkor (kod içi dokular: yok, üç boyutlu gürültü) ── */
const GURULTU = `
float h31(vec3 p){ p = fract(p * .3183099 + .1); p *= 17.; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
float vn(vec3 x){ vec3 i = floor(x), f = fract(x); f = f * f * (3. - 2. * f);
  return mix(mix(mix(h31(i), h31(i + vec3(1,0,0)), f.x), mix(h31(i + vec3(0,1,0)), h31(i + vec3(1,1,0)), f.x), f.y),
             mix(mix(h31(i + vec3(0,0,1)), h31(i + vec3(1,0,1)), f.x), mix(h31(i + vec3(0,1,1)), h31(i + vec3(1,1,1)), f.x), f.y), f.z); }
float fbm(vec3 p){ return .5 * vn(p) + .25 * vn(p * 2.1) + .125 * vn(p * 4.3) + .0625 * vn(p * 8.9); }`;
export function taneMalzemesi(THREE, { tarama = 0.06 } = {}) {
  const mz = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.86, metalness: 0 });
  const u = { uYanma: { value: 0 }, uZaman: { value: 0 }, uOn: { value: -1e4 }, uTarama: { value: tarama }, uKesit: { value: new THREE.Color(0xc9a79b) }, uBump: { value: 0.0035 }, uSonuk: { value: 1 } };
  mz.userData.u = u;
  mz.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, u);
    sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nattribute float tur; varying float vTur; varying vec3 vOP; varying vec3 vWP;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\n vTur = tur; vOP = position; vWP = (modelMatrix * vec4(position, 1.0)).xyz;');
    sh.fragmentShader = sh.fragmentShader.replace('#include <common>', `#include <common>
varying float vTur; varying vec3 vOP; varying vec3 vWP; uniform float uYanma, uZaman, uOn, uTarama, uBump, uSonuk; uniform vec3 uKesit;
${GURULTU}
float gYan, gKes;`)
      .replace('#include <color_fragment>', `#include <color_fragment>
  gKes = step(1.5, vTur); float yanan = step(0.5, vTur) * step(vTur, 1.5);
  float on = step(uOn, vOP.y); gYan = yanan * on * uYanma;
  float nz = fbm(vOP * 34.0), nz2 = vn(vOP * 150.0);
  vec3 apcp = vec3(0.56, 0.49, 0.50) * (0.74 + 0.55 * nz) * (0.9 + 0.2 * nz2);
  vec3 isli = vec3(0.055, 0.036, 0.028) * (0.5 + 1.0 * nz);
  vec3 kesC = uKesit * (1.0 - 0.28 * step(fract((vWP.x + vWP.y + vWP.z) / uTarama), 0.16));
  diffuseColor.rgb = mix(mix(apcp, isli, gYan), kesC, gKes) * uSonuk;`)
      .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\n roughnessFactor = mix(mix(0.9, 0.5, gYan), 0.7, gKes);')
      .replace('#include <emissivemap_fragment>', `#include <emissivemap_fragment>
  { float pat = 0.45 + 0.95 * fbm(vOP * 50.0 + vec3(0.0, uZaman * 0.7, 0.0)); float fl = 0.8 + 0.4 * vn(vOP * 22.0 + uZaman * 3.0);
    float kenar = exp(-pow((vOP.y - uOn) / 0.06, 2.0)) * step(-1e3, uOn) * step(0.5, vTur) * step(vTur, 1.5) * uYanma;
    totalEmissiveRadiance += gYan * vec3(1.0, 0.34, 0.07) * 1.7 * pat * fl + kenar * vec3(1.0, 0.8, 0.5) * 2.2; totalEmissiveRadiance *= uSonuk; }`)
      .replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
  { float hb = fbm(vOP * 62.0) * (1.0 - gKes); vec3 sx = dFdx(-vViewPosition), sy = dFdy(-vViewPosition);
    vec3 R1 = cross(sy, normal), R2 = cross(normal, sx); float det = dot(sx, R1); vec3 gr = sign(det) * (dFdx(hb) * R1 + dFdy(hb) * R2);
    normal = normalize(abs(det) * normal - uBump * gr * 1.0); }`);
  };
  mz.customProgramCacheKey = () => 'katiTane';
  return mz;
}

/* ── tane geometrisi: dilimKos çokgenlerinden kapalı katı (kesit çeyreği kaldırılmış); köşe özniteliği tur: 0 bağlı yüzey (dış),
 *    1 yanan yüzey, 2 kesit yüzü. Birim: Ro = 1, eksen Y, kesit (x, z). ── */
export function taneGeo(THREE, F, w, { L = F.L, uc = F.uc, kesit = 'ceyrek' } = {}) {
  const ucY = F.ucYanma, yAlt = ucY || uc >= 1 ? w : 0, yUst = ucY ? L : uc >= 2 ? L - w : L, turAlt = ucY || uc >= 1 ? 1 : 0, turUst = !ucY && uc >= 2 ? 1 : 0;
  const tri = [], h = 2 / F.N, seg = [];
  dilimKos(F, w, kesit, {
    tam: (x0, y0, hh) => { tri.push(x0, y0, x0 + hh, y0, x0 + hh, y0 + hh, x0, y0, x0 + hh, y0 + hh, x0, y0 + hh); },
    poli: (xs, ys, an, m) => {
      for (let k = 1; k + 1 < m; k++) tri.push(xs[0], ys[0], xs[k], ys[k], xs[k + 1], ys[k + 1]);
      for (let k = 0; k < m; k++) { const j = (k + 1) % m; if (an[k] >= 0 && an[j] >= 0) seg.push(xs[k], ys[k], xs[j], ys[j], an[k], an[j]); }
    },
  });
  const nT = tri.length / 6, nW = seg.length / 6;
  const pos = [], nor = [], tur = [], idx = [];
  const cap = (y, ny, t, ters) => {
    const b = pos.length / 3;
    for (let i = 0; i < nT * 3; i++) { pos.push(tri[i * 2], y, tri[i * 2 + 1]); nor.push(0, ny, 0); tur.push(t); }
    for (let i = 0; i < nT; i++) { const a = b + i * 3; if (ters) idx.push(a, a + 2, a + 1); else idx.push(a, a + 1, a + 2); }
  };
  if (yUst > yAlt + 1e-6) { cap(yAlt, -1, turAlt, false); cap(yUst, 1, turUst, true); }
  const vid = new Map(), accN = [];
  const koseAl = (x, z, an, tag, nx, nz) => {
    const key = tag * 1e10 + an; let i = vid.get(key);
    if (i === undefined) { i = pos.length / 3; vid.set(key, i); pos.push(x, yAlt, z, x, yUst, z); nor.push(0, 0, 0, 0, 0, 0); tur.push(tag, tag); accN[i] = [0, 0]; }
    accN[i][0] += nx; accN[i][1] += nz; return i;
  };
  const eps = 1e-9;
  for (let s = 0; s < nW; s++) {
    const ax = seg[s * 6], az = seg[s * 6 + 1], bx = seg[s * 6 + 2], bz = seg[s * 6 + 3], ka = seg[s * 6 + 4], kb = seg[s * 6 + 5];
    const dx = bx - ax, dz = bz - az, len = Math.hypot(dx, dz); if (len < 1e-12 || yUst <= yAlt + 1e-6) continue;
    const nx = dz / len, nz = -dx / len;
    const eksende = kesit && ((Math.abs(ax) < eps && Math.abs(bx) < eps) || (Math.abs(az) < eps && Math.abs(bz) < eps));
    const tag = eksende ? 2 : Math.hypot((ax + bx) / 2, (az + bz) / 2) > 1 - 1.5 * h ? 0 : 1;
    const a0 = koseAl(ax, az, ka, tag, nx * len, nz * len), b0 = koseAl(bx, bz, kb, tag, nx * len, nz * len);
    idx.push(a0, b0 + 1, b0, a0, a0 + 1, b0 + 1);
  }
  for (const [i, a] of accN.entries()) { if (!a) continue; const l = Math.hypot(a[0], a[1]) || 1; for (const o of [0, 1]) { nor[(i + o) * 3] = a[0] / l; nor[(i + o) * 3 + 2] = a[1] / l; } }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3)); g.setAttribute('tur', new THREE.Float32BufferAttribute(tur, 1));
  g.setIndex(idx); g.computeBoundingSphere(); g.computeBoundingBox();
  return g;
}


/** Yanma ilerlemesi konturları (burnback çizgileri): her w için delik duvarının kesiti, y = 0 düzleminde LineSegments (birim Ro = 1).
 *  renkFn(k, n) → THREE.Color; kesit true ise çeyrek kalkmış alanın konturu. */
export function yanmaCizgileri(THREE, F, seviyeler, { kesit = true } = {}) {
  const pos = [], h = 2 / F.N, eps = 1e-9;
  for (const w of seviyeler) dilimKos(F, w, kesit ? 'ceyrek' : null, {
    tam: () => {},
    poli: (xs, ys, an, m) => {
      for (let k = 0; k < m; k++) {
        const j = (k + 1) % m; if (an[k] < 0 || an[j] < 0) continue;
        const ax = xs[k], az = ys[k], bx = xs[j], bz = ys[j];
        if (kesit && ((Math.abs(ax) < eps && Math.abs(bx) < eps) || (Math.abs(az) < eps && Math.abs(bz) < eps))) continue;
        if (Math.hypot((ax + bx) / 2, (az + bz) / 2) > 1 - 1.5 * h) continue;
        pos.push(ax, 0, az, bx, 0, bz);
      }
    },
  });
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
  return new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: 0xf6f2e8, transparent: true, opacity: 0.95, depthTest: true, toneMapped: false }));
}

/** Tane düğümü (taneGeo önbellekli): { grup, ayarla({ f (0..1 web oranı), yanma, zaman, on }), kesit(b), tur, F } — birim Ro = 1. */
function taneDugumu(THREE, tur, par, { N = 112, uc = null, L = null, kesit = true, tarama = 0.06 } = {}) {
  let F = alanKur(tur, par, N), ucN = uc ?? F.uc, Lg = L ?? F.L, kes = kesit ? 'ceyrek' : null;
  const mz = taneMalzemesi(THREE, { tarama }), grup = new THREE.Group(), mesh = new THREE.Mesh(new THREE.BufferGeometry(), mz);
  mesh.castShadow = mesh.receiveShadow = true; grup.add(mesh);
  const on = new Map(); let sonAnahtar = '';
  const ayarla = ({ f = 0, yanma = 0, zaman = 0, onY = null } = {}) => {
    const wMax = (ucN >= 2 ? Math.min(F.web, Lg / 2) : F.web) * 0.985, q = Math.round(kelepce(f, 0, 1) * 40), w = q / 40 * wMax;
    const an = `${q}|${kes}|${ucN}|${Lg}|${tur}|${JSON.stringify(par)}|${N}`;
    if (an !== sonAnahtar) {
      if (!on.has(an)) { if (on.size > 48) { const k0 = on.keys().next().value; on.get(k0).dispose(); on.delete(k0); } on.set(an, taneGeo(THREE, F, w, { L: Lg, uc: ucN, kesit: kes })); }
      mesh.geometry = on.get(an); sonAnahtar = an;
    }
    mz.userData.u.uYanma.value = yanma; mz.userData.u.uZaman.value = zaman; mz.userData.u.uOn.value = onY ?? -1e4;
    return { w, wMax };
  };
  return {
    grup, mesh, ayarla, F, mz,
    kur(yeni = {}) { if (yeni.par) { par = yeni.par; F = alanKur(tur, par, N); } if (yeni.tur) { tur = yeni.tur; F = alanKur(tur, par, N); Lg = TANE[tur].L; ucN = TANE[tur].uc; } if (yeni.L) Lg = yeni.L; if (yeni.uc !== undefined) ucN = yeni.uc; sonAnahtar = ''; },
    kesit(b) { kes = b ? 'ceyrek' : null; sonAnahtar = ''; },
    get uc() { return ucN; }, get L() { return Lg; }, get F() { return F; },
    dispose() { for (const g of on.values()) g.dispose(); on.clear(); },
  };
}

/** TEK TANE SEGMENTİ. secenek: tur ('bates' | 'yildiz' | 'vagon' | 'finocyl' | 'uc'), par (tane parametreleri), R (dış yarıçap, m; 0,5), uc
 *  (yanan uç sayısı; varsayılan tanıma göre), kilif (gövde kılıfı; true), detay. ayarla({ f, yanma, zaman, onY }). */
export function kurKatiTane(THREE, M, secenek = {}) {
  const tur = TANE[secenek.tur] ? secenek.tur : 'bates', R = secenek.R ?? 0.5, T = TANE[tur];
  const K = kurucu(THREE, M, { ...secenek, olcek: 2 * R, kesitTur: 'ceyrek' }), g = K.kok;
  const N = K.D ? 64 : K.Y ? 128 : 96;
  const d = taneDugumu(THREE, tur, secenek.par ?? {}, { N, uc: secenek.uc ?? null, tarama: Math.max(0.002, 2 * R * 0.035) / R });
  d.grup.scale.setScalar(R); g.add(d.grup);
  const Lg = d.L * R;
  /* gövde kılıfı: kompozit tüp (iç yarıçap = tane dış yarıçapı), astar ve yalıtım ince kat; çeyrek kesitte iç yapı okunur */
  const tI = 0.035 * R, tC = 0.05 * R;
  if (secenek.kilif !== false) {
    g.add(K.mesh(donelGeo(THREE, [[R, 0], [R + tI, 0], [R + tI, Lg], [R, Lg]], { seg: K.s(96) }), 'kaucuk', { isim: 'EPDM yalıtım' }));
    g.add(K.mesh(donelGeo(THREE, [[R + tI, 0], [R + tI + tC, 0], [R + tI + tC, Lg], [R + tI, Lg]], { seg: K.s(96) }), 'karbonSarim', { isim: 'kompozit gövde' }));
  }
  const ayarla = (durum = {}) => d.ayarla(durum);
  const kesit = (b) => { d.kesit(b); };
  d.ayarla({});
  const ort = K.bitir({ ad: `Tane segmenti: ${T.ad}`, kaynak: 'tane kesiti analitik uzaklık alanı + Piobert ofseti (model.mjs); yüzey dokusu ve renkler gösterim. Erişim 2026-12-05.', olcek: 2 * R,
    baglanti: { eksenUst: [0, Lg, 0], eksenAlt: [0, 0, 0] }, ayarla, parcalar: { tane: d.mesh, grup: d.grup, dugum: d }, ek: { tur, R, Lg, tane: d } });
  const k0 = ort.userData.kesit; ort.userData.kesit = (b) => { k0(b); kesit(b); };
  kesit(true); K.kesit(true);
  return ort;
}

/* ek malzemeler: E (ekMalzeme sözlüğü) içine bir kez eklenir */
function katiMalzeme(THREE, E) {
  const P = (o) => new THREE.MeshPhysicalMaterial(o), S = (o) => new THREE.MeshStandardMaterial(o);
  E.celikGovde ??= P({ color: 0x8b929c, metalness: 1, roughness: 0.42, clearcoat: 0.1 });
  E.karbonFenolik ??= S({ color: 0x2d241f, metalness: 0.15, roughness: 0.62 });
  E.karbonKarbon ??= S({ color: 0x15161a, metalness: 0.35, roughness: 0.36 });
  E.macun ??= S({ color: 0x8e9a6a, metalness: 0, roughness: 0.8 });
  E.yakitGrisi ??= S({ color: 0x8f7d80, metalness: 0, roughness: 0.88 });
  E.beyazBoyaSrb ??= P({ color: 0xe6e4de, metalness: 0, roughness: 0.55, clearcoat: 0.2 });
  return E;
}

/* ───────────────────────── yardımcı: elips kubbe ve katmanlı gövde profili ───────────────────────── */
const kubbeNok = (a, b, yc, isaret, rAc, n) => { const t1 = Math.acos(Math.min(1, rAc / a)), o = []; for (let i = 0; i <= n; i++) { const t = t1 * i / n; o.push([a * Math.cos(t), yc + isaret * b * Math.sin(t)]); } return o; };
/* kabuk: yüzey (arka kubbe kutuptan silindire, silindir, ön kubbe silindirden kutba) — a yarıçap, offset d içe */
function govdeEgri(P, d, n) {
  const a = P.Rc - d, bf = P.bf - d * 0.85, ba = P.ba - d * 0.85;
  const arka = kubbeNok(a, ba, 0, -1, P.rA, n).reverse(), on = kubbeNok(a, bf, P.Lc, 1, P.rF, n);
  return arka.concat(on);
}
/* iki eğri arasında kapalı profil ([r, y, f]): köşeler keskin, gövde yumuşak */
function katmanProfil(dis, ic) {
  const p = dis.map(([r, y]) => [r, y, -1]).concat(ic.slice().reverse().map(([r, y]) => [r, y, -1]));
  p[0][2] = 0; p[dis.length - 1][2] = 0; p[dis.length][2] = 0; p[p.length - 1][2] = 0; return p;
}
/* kontur (x, r) üzerinde dış normal ofseti: d(x) fonksiyonu */
function konturOtele(pts, d) {
  return pts.map((p, i) => { const a = pts[Math.max(0, i - 1)], b = pts[Math.min(pts.length - 1, i + 1)]; let dx = b[0] - a[0], dr = b[1] - a[1]; const L = Math.hypot(dx, dr) || 1; dx /= L; dr /= L; const k = d(p[0]); return [p[0] - dr * k, p[1] + dx * k]; });
}
function konturKes(pts, x0, x1) {
  const f = (x) => { for (let i = 1; i < pts.length; i++) { if (pts[i][0] >= x) { const a = pts[i - 1], b = pts[i], t = (x - a[0]) / ((b[0] - a[0]) || 1); return [x, a[1] + (b[1] - a[1]) * t]; } } return pts.at(-1); };
  return [f(x0), ...pts.filter(p => p[0] > x0 && p[0] < x1), f(x1)];
}

/** TAM KATI MOTOR (Castor 30 sınıfı çap; boy ve iç yapı gösterim). secenek: govde ('kompozit' | 'celik'), atesleyici ('pyrogen' | 'piroteknik'),
 *  tane (tane türü), detay. ayarla({ f, yanma, zaman, onY, pitch, yaw, ig }) — f: yanma ilerlemesi (web oranı), ig: ateşleyici alevi 0..1. */
export function kurKatiMotor(THREE, M, secenek = {}) {
  const tur = TANE[secenek.tane] ? secenek.tane : 'yildiz', celik = secenek.govde === 'celik', pir = secenek.atesleyici === 'piroteknik';
  const Rc = 1.17, tc = celik ? 0.016 : 0.026, tI = 0.03, tL = 0.008;   // Rc: 92 in çapın yarısı (kaynaklı); kalınlıklar gösterim
  const Rg = Rc - tc - tI - tL;
  const egri = yanmaEgrisi(tur, {}, { nokta: 24, N: 128 }), Lg = TANE[tur].L * Rg, Lc = Lg + 0.1;
  const P = { Rc, bf: 0.62, ba: 0.56, rF: 0.25, rA: 0.42, Lc };
  const K = kurucu(THREE, M, { ...secenek, olcek: 2 * Rc, kesitTur: 'ceyrek' }), g = K.kok, E = K.E, S = K.s, Y = K.Y;
  const nE = Y ? 40 : 24, seg = S(112);
  /* ── gövde ve katmanlar ── */
  const govdeMz = celik ? 'celikGovde' : 'karbonSarim'; katiMalzeme(THREE, E);
  const govdeMesh = K.mesh(donelGeo(THREE, katmanProfil(govdeEgri(P, 0, nE), govdeEgri(P, tc, nE)), { seg }), govdeMz, { isim: celik ? 'çelik gövde (D6AC sınıfı)' : 'kompozit gövde (karbon / epoksi)' });
  g.add(govdeMesh);
  if (!celik && govdeMesh.material.map) { govdeMesh.material.map = govdeMesh.material.map.clone(); govdeMesh.material.map.repeat.set(5, 3); govdeMesh.material.map.needsUpdate = true; }
  const yalitim = K.mesh(donelGeo(THREE, katmanProfil(govdeEgri(P, tc, nE), govdeEgri(P, tc + tI, nE)), { seg }), 'kaucuk', { isim: 'EPDM yalıtım' }); g.add(yalitim);
  const astar = K.mesh(donelGeo(THREE, katmanProfil(govdeEgri(P, tc + tI, nE), govdeEgri(P, tc + tI + tL, nE)), { seg }), 'kelF', { isim: 'astar (liner)' }); g.add(astar);
  if (celik) for (const y of [0, Lc]) g.add(K.mesh(kaynakGeo(THREE, Rc + 0.002, 0.012, { seg: S(160), dalga: 80 }).translate(0, y, 0), 'paslanmaz', { isim: 'çevresel kaynak' }));
  /* ── tane ── */
  const yG0 = 0.05, tane = taneDugumu(THREE, tur, {}, { N: Y ? 128 : 96, uc: 0, tarama: 0.045 / Rg });
  tane.grup.scale.setScalar(Rg); tane.grup.position.y = yG0; g.add(tane.grup);
  /* ── ön kapak: kutup flanşı, S&A, ateşleyici ── */
  const yF = P.Lc + P.bf * Math.sin(Math.acos(P.rF / (Rc - tc))), flans = K.mesh(donelGeo(THREE, [[0.12, yF - 0.07], [0.46, yF - 0.07, 0.01], [0.46, yF + 0.03, 0.01], [0.12, yF + 0.03]], { seg: S(64) }), 'paslanmaz', { isim: 'ön kutup flanşı' }); g.add(flans);
  const cvF = civatalar(K, daireKonum(0.40, Y ? 16 : 0, yF + 0.03, { yon: 1 }), 0.026); if (cvF) g.add(cvF);
  const sa = new THREE.Group(); g.add(sa);   // güvenli-ateşle cihazı (S&A)
  sa.add(K.mesh(donelGeo(THREE, [[0.0, yF + 0.03], [0.16, yF + 0.03, 0.01], [0.16, yF + 0.2, 0.01], [0.0, yF + 0.2]], { seg: S(48) }), 'zeytin', { isim: 'S&A gövdesi', kes: true }));
  sa.add(K.mesh(pahliKutuGeo(0.2, 0.1, 0.32, 0.015).translate(0.0, yF + 0.25, 0), 'siyahAnot', { isim: 'S&A mekanizma kutusu' }));
  const kol = K.mesh(pahliKutuGeo(0.03, 0.03, 0.22, 0.005).translate(0.0, yF + 0.32, 0.17), 'kirmizi', { isim: 'ARM / SAFE kolu', kes: false }); sa.add(kol);
  const kn = konnektor(K, { r: 0.022 }); kn.position.set(-0.1, yF + 0.2, 0); kn.rotation.z = Math.PI / 2; kn.rotation.y = 0; sa.add(kn);
  /* ateşleyici: pyrogen = küçük roket motoru (tane + lüle plakası), piroteknik = delikli sepet içinde BKNO3 peletleri */
  const ateslik = new THREE.Group(); g.add(ateslik);
  const yAt0 = yF - 0.1, yAt1 = P.Lc - 0.75 * Rg * 0 - 0.55;
  const tubeR = pir ? 0.1 : 0.085;
  ateslik.add(K.mesh(donelGeo(THREE, [[tubeR * 0.55, yAt1], [tubeR, yAt1, 0.006], [tubeR, yAt0, 0.006], [tubeR * 0.55, yAt0]], { seg: S(48) }), pir ? 'titanyum' : 'paslanmaz', { isim: pir ? 'piroteknik sepet' : 'pyrogen gövdesi' }));
  ateslik.add(K.mesh(donelGeo(THREE, [[tubeR * 0.55, yAt1 + 0.03], [tubeR * 0.9, yAt1 + 0.03], [tubeR * 0.9, yAt1 + (pir ? 0.5 : 0.36)], [tubeR * 0.55, yAt1 + (pir ? 0.5 : 0.36)]], { seg: S(36) }), pir ? 'altinFolyo' : 'kopuk', { isim: pir ? 'BKNO3 peletleri' : 'pyrogen tanesi' }));
  if (Y && pir) { const delik = K.ornekli(cylGeoY(0.012, 0.012, 0.03, 10).rotateZ(Math.PI / 2), 'karanlik', 36), m4 = new THREE.Matrix4(); let q = 0; for (let i = 0; i < 12; i++) for (let k = 0; k < 3; k++) { const a = i / 12 * TAM + k * 0.3; m4.makeRotationY(a).setPosition(Math.sin(a) * tubeR, yAt1 + 0.12 + k * 0.1, Math.cos(a) * tubeR); m4.multiply(new THREE.Matrix4().makeRotationY(0)); delik.setMatrixAt(q++, m4); } ateslik.add(delik); }
  const pyN = K.mesh(donelGeo(THREE, [[0.02, yAt1 - 0.035], [tubeR, yAt1 - 0.035], [tubeR, yAt1], [0.02, yAt1]], { seg: S(36) }), 'siyahAnot', { isim: 'ateşleyici lüle plakası' }); if (!pir) ateslik.add(pyN);
  const jet = alev(K, { L: 1.4, rMax: 0.14, katman: 3, sekil: (u) => (u < 0.1 ? 0.4 + 6 * u : 1) * (1 - 0.55 * u) }); jet.position.y = yAt1 - 0.04; g.add(jet);
  /* ── arka kubbe: kutup flanşı ── */
  const yA = -P.ba * Math.sin(Math.acos(P.rA / (Rc - tc)));
  g.add(K.mesh(donelGeo(THREE, [[0.34, yA - 0.07], [0.74, yA - 0.07, 0.012], [0.74, yA + 0.05, 0.012], [0.34, yA + 0.05]], { seg: S(96) }), 'paslanmaz', { isim: 'arka kutup flanşı' }));
  const cvA = civatalar(K, daireKonum(0.62, Y ? 24 : 0, yA - 0.07, { yon: -1 }), 0.028); if (cvA) g.add(cvA);
  /* ── ETEKLER (skirt): araca bağlantı için silindir gövdenin kubbe teğet çizgilerinden ileri ve geri uzanan kabuk. Kompozit
     gövdede etek sargıyla birlikte sarılır ve teğet çizgisinde Y-EKLEMİ oluşur: kubbe ile etek arasındaki kama boşluğu kesme
     katı (lastik / dolgu) ile doldurulur; çelik gövdede etek ayrı dövme halka olarak kaynaklıdır (genel SRM yapısı). Uçlarda
     alüminyum bağlantı halkası ve eksenel cıvatalar. Boylar GÖSTERİM: ön etek ön kubbe tepesinin 8 cm ötesine, arka etek arka
     kubbe altının 12 cm ötesine (TVC kök kulakları eteğin içinde kalır). */
  { const yS = P.Lc + P.bf + 0.08, yAs = -P.ba - 0.12, ri = Rc - tc, tE = tc * 0.9;
    const etek = (y0, y1, isim) => g.add(K.mesh(donelGeo(THREE, [[ri, y0], [Rc, y0, 0.004], [Rc, y1, 0.004], [ri, y1]], { seg }), govdeMz, { isim }));
    etek(P.Lc, yS, celik ? 'ön etek (dövme halka)' : 'ön etek (gövdeyle sarılı)'); etek(yAs, 0, celik ? 'arka etek (dövme halka)' : 'arka etek (gövdeyle sarılı)');
    /* Y-ekleminde kama dolgu: etek iç yüzü ile kubbe dış yüzü arasında, teğet çizgisinden 0,22 m boyunca incelen kama */
    const kama = (yy, yon, b) => { const p = [[ri, yy]]; for (let i = 1; i <= 8; i++) { const u = i / 8, y = yy + yon * 0.22 * u, k = Math.max(0, 1 - ((y - yy) / b) ** 2), rD = ri * Math.sqrt(k); p.push([Math.max(rD, ri - 0.06), y]); } p.push([ri, yy + yon * 0.22]); return p; };
    g.add(K.mesh(donelGeo(THREE, kama(P.Lc, 1, P.bf - tc * 0.85), { seg }), 'kaucuk', { isim: 'Y-eklemi kesme katı' }));
    g.add(K.mesh(donelGeo(THREE, kama(0, -1, P.ba - tc * 0.85), { seg }), 'kaucuk', { isim: 'Y-eklemi kesme katı' }));
    for (const [yy, yon, isim] of [[yS, 1, 'ön bağlantı halkası'], [yAs, -1, 'arka bağlantı halkası']]) {
      g.add(K.mesh(donelGeo(THREE, [[ri - 0.07, yy - yon * 0.07], [Rc + 0.005, yy - yon * 0.07, 0.004], [Rc + 0.005, yy + yon * 0.01, 0.004], [ri - 0.07, yy + yon * 0.01]], { seg }), 'aluminyum', { isim }));
      const cv = civatalar(K, daireKonum(ri - 0.035, Y ? 36 : 0, yy + yon * 0.01, { yon }), 0.018); if (cv) g.add(cv);
    }
    void tE; }
  /* ── LÜLE: kontur (x boğazdan, r) ── */
  const At = bogazAlani(egri, Rg), rt = Math.sqrt(At / Math.PI), eps = 12;
  const yak = yakinsakKontur({ rt, ec: 2.6, Lc: 0.001, n: 18 }), rao = raoKontur({ rt, eps, n: Y ? 40 : 24 });
  const kontur = yak.pts.concat(rao.pts.slice(1)), x0 = kontur[0][0], xL = rao.L;
  const yGir = yA + 0.02, yT = yGir + x0;   // x0 < 0: giriş düzlemi yGir'de
  const yP = yT + 0.72 * Rg * 0 + 0.58;       // dönme merkezi: boğazın biraz önünde
  const lule = new THREE.Group(); lule.position.set(0, yP, 0); g.add(lule);
  const ic = new THREE.Group(); ic.position.y = -yP; lule.add(ic);   // içerik: dünya y koordinatlarıyla, merkez yP
  const prof = (pts) => pts.map(([x, r]) => [Math.max(1e-4, r), yT - x]);
  const bant = (xa, xb, dIc, dDis, ad, malz, isim) => {
    const icKes = konturKes(kontur, xa, xb), a = konturOtele(icKes, dIc), b = konturOtele(icKes, dDis);
    ic.add(K.mesh(donelGeo(THREE, katmanProfil(prof(a), prof(b)), { seg: S(96) }), malz, { isim })); void ad;
  };
  const tG = (x) => (x < -0.9 * rt ? 0.05 : x < 1.6 * rt ? 0.085 : 0.07 - 0.04 * Math.min(1, (x - 1.6 * rt) / (xL - 1.6 * rt)));
  bant(x0, -0.9 * rt, () => 0, () => 0.05, 'giris', 'karbonFenolik', 'giriş halkası (karbon-fenolik)');
  bant(-0.9 * rt, 1.6 * rt, () => 0, () => 0.085, 'bogaz', 'karbonKarbon', 'boğaz kovanı (karbon-karbon)');
  bant(1.6 * rt, xL, () => 0, (x) => tG(x), 'cikis', 'karbonFenolik', 'ablatif çıkış konisi (karbon-fenolik)');
  bant(x0, xL, (x) => tG(x), (x) => tG(x) + 0.014, 'kabuk', celik ? 'celikGovde' : 'karbonSarim', 'lüle yapısal kabuğu');
  const rCikis = rao.re + tG(xL) + 0.014, yCik = yT - xL;
  ic.add(K.mesh(donelGeo(THREE, [[rCikis - 0.02, yCik + 0.012], [rCikis + 0.03, yCik + 0.012, 0.005], [rCikis + 0.03, yCik - 0.03, 0.005], [rCikis - 0.02, yCik - 0.03]], { seg: S(96) }), 'paslanmaz', { isim: 'çıkış halkası' }));
  /* esnek yatak: yP merkezli küresel katmanlar (elastomer / çelik pul) */
  const rho0 = 0.58, th1 = 0.36, th2 = 0.62, flex = new THREE.Group(); g.add(flex);
  const zon = (rho, t) => { const o = [], p = []; for (let i = 0; i <= 6; i++) { const a = th1 + (th2 - th1) * i / 6; o.push([(rho + t) * Math.sin(a), yP + (rho + t) * Math.cos(a)]); p.push([rho * Math.sin(a), yP + rho * Math.cos(a)]); } return katmanProfil(o, p); };
  const nKat = 6; let rho = rho0;
  for (let i = 0; i < nKat; i++) { flex.add(K.mesh(donelGeo(THREE, zon(rho, 0.014), { seg: S(96) }), 'kaucuk', { isim: 'elastomer katmanı' })); rho += 0.014; flex.add(K.mesh(donelGeo(THREE, zon(rho, 0.0065), { seg: S(96) }), 'paslanmaz', { isim: 'çelik pul' })); rho += 0.0065; }
  const rhoD = rho, rHus = (a) => rhoD * Math.sin(a);
  /* sabit yatak yuvası + ön halka (arka kutup flanşına cıvatalı) */
  const yUst = yP + rhoD * Math.cos(th2), yUstN = yP + rho0 * Math.cos(th1);
  g.add(K.mesh(donelGeo(THREE, [[rHus(th2) - 0.01, yUst - 0.02], [rHus(th2) + 0.07, yUst - 0.02, 0.01], [0.62, yA - 0.07, 0.015], [0.34, yA - 0.07, 0.01], [rHus(th1) * 0.9, yUstN + 0.04]], { seg: S(96) }), 'celikGovde', { isim: 'sabit yatak yuvası' }));
  /* lüle giriş burnu (esnek yatağın iç ucuna oturan halka) */
  /* TVC eyleyicileri: sabit pim (arka kutup flanşı çevresi) – hareketli kulak (çıkış konisi) */
  const ucYerel = { x: new THREE.Vector3(0.68, yCik + 0.5, 0), z: new THREE.Vector3(0, yCik + 0.5, 0.68) };
  const kokNok = { x: new THREE.Vector3(1.05, yA + 0.05, 0), z: new THREE.Vector3(0, yA + 0.05, 1.05) };
  const kulak = (v) => { const k = K.mesh(pahliKutuGeo(0.08, 0.1, 0.08, 0.012), 'titanyum', { isim: 'TVC kulağı' }); k.position.copy(v); return k; };
  for (const e of ['x', 'z']) { g.add(K.mesh(pahliKutuGeo(0.1, 0.12, 0.1, 0.012).translate(kokNok[e].x, kokNok[e].y, kokNok[e].z), 'titanyum', { isim: 'TVC kök kulağı' })); const k = kulak(ucYerel[e]); k.position.y -= yP; lule.add(k); }
  const uc = (e) => { const v = ucYerel[e].clone(); v.y -= yP; lule.localToWorld(v); return g.worldToLocal(v); };
  lule.quaternion.identity(); g.updateMatrixWorld(true);
  const YARIM = 0.05, L0 = { x: kokNok.x.distanceTo(uc('x')) - YARIM, z: kokNok.z.distanceTo(uc('z')) - YARIM };
  const eyl = ['x', 'z'].map(e => { const a = kurEyleyici(THREE, M, { boy: L0[e], cap: 0.2, tur: 'hidrolik', detay: secenek.detay === 'yuksek' ? 'orta' : (secenek.detay ?? 'orta') }); a.userData.kesit?.(true); g.add(a); return a; });
  const q1 = new THREE.Quaternion(), q2 = new THREE.Quaternion(), ex = new THREE.Vector3(1, 0, 0), ez = new THREE.Vector3(0, 0, 1);
  let son = { pitch: 0, yaw: 0, ux: 0, uz: 0 };
  const lulePoz = (pitch, yaw) => { q1.setFromAxisAngle(ex, pitch); q2.setFromAxisAngle(ez, yaw); lule.quaternion.copy(q2).multiply(q1); g.updateMatrixWorld(true); };
  const ayarla = ({ f = 0, yanma = 0, zaman = 0, onY = null, pitch = 0, yaw = 0, ig = 0 } = {}) => {
    const r = tane.ayarla({ f, yanma, zaman, onY });
    lulePoz(pitch, yaw);
    const ux = eyl[0].userData.yerlestir(kokNok.x, uc('x')), uz = eyl[1].userData.yerlestir(kokNok.z, uc('z'));
    jet.visible = ig > 0.01; if (jet.visible) jet.userData.ayarla({ yanma: ig, renk: '#ff8a3a', cekirdek: '#fff1d8', titre: 1, t: zaman });
    son = { pitch, yaw, ux, uz, ...r }; return son;
  };
  const kesit = (b) => { tane.kesit(b); for (const a of eyl) a.userData.kesit?.(b); };
  ayarla({}); lulePoz(0, 0);
  const ort = K.bitir({ ad: `Katı yakıtlı motor (${celik ? 'çelik' : 'kompozit'} gövde, ${pir ? 'piroteknik' : 'pyrogen'} ateşleyici)`, kaynak: 'Castor 30 sınıfı çap (92 in, Wikipedia Castor, erişim 2026-12-05); boy, katman kalınlıkları ve iç yapı GÖSTERİM; tane ve boğaz alanı model.mjs; lüle konturu fizik.mjs Rao (ε = 12 varsayım)', olcek: 2 * Rc,
    baglanti: { on: [0, yF + 0.5, 0], cikis: [0, yCik - yP, 0] }, ayarla,
    parcalar: { lule, ic, tane, jet, sa, ateslik, flex, govde: govdeMesh, yalitim, astar, eyl, cikisY: yCik - yP }, ek: { Rg, Lg, At, rt, eps, egri, yP, yCik, yF, yA, Rc, yT, re: rao.re, tc, tI, tL, yAt0, yAt1, kokNok, ucYerel } });
  const k0 = ort.userData.kesit; ort.userData.kesit = (b) => { k0(b); kesit(b); };
  ort.userData.durum = () => son;
  ort.userData.kesit(true);
  return ort;
}

/* ───────────────────────── SAHA EKLEMİ ───────────────────────── */
/* ölçüler (m): Rogers c.IV: gövde 0,5 in = 12,7 mm, O-ring 0,280 in = 7,11 mm, ortalama aralık 0,004 in; hepsi dışında GÖSTERİM */
export const EKLEM = Object.freeze({
  Rd: { v: 1.855, tur: 'kaynakli', not: 'SRB çapı 3,71 m (Wikipedia SRB)' }, t: { v: 0.0127, tur: 'kaynakli', not: 'gövde zarı 0,5 in (Rogers c.IV)' },
  oring: { v: 0.00711, tur: 'kaynakli', not: 'O-ring kesit çapı 0,280 in (Rogers c.IV)' }, aralik: { v: 0.000102, tur: 'kaynakli', not: 'ortalama tang-clevis aralığı 0,004 in (Rogers c.IV)' },
  acilma: { v: 0.000737, tur: 'kaynakli', not: 'ateşlemede ana O-ring yerinde aralık açılması ≈ 0,029 in (Rogers c.IV, arka eklemler)' },
  blok: { v: 0.108, tur: 'gosterim', not: 'eklem bloğu radyal kalınlığı' }, oluk: { v: 0.0061, tur: 'varsayim', not: 'O-ring oluk derinliği' },
  cizimAralik: { v: 0.001, tur: 'gosterim', not: 'çizimde tang–clevis aralığı (gerçek 0,10 mm; okunsun diye ×10 abartı)' },
});
export function kurSahaEklemi(THREE, M, secenek = {}) {
  const tur = secenek.tur ?? 'eklem', yeni = !!secenek.yeniTasarim;
  const E0 = EKLEM, Rd = E0.Rd.v, t = E0.t.v, gp = E0.cizimAralik.v;
  const K = kurucu(THREE, M, { ...secenek, olcek: tur === 'oring' ? 0.12 : tur === 'istif' ? 3.8 : 1.4, kesitTur: 'ceyrek' }), g = K.kok, S = K.s, Y = K.Y;
  const rDo = Rd + t / 2, rDi = Rd - t / 2, rO = rDo + 0.04, rOi = rO - 0.026, rI = rDi - 0.055, rSi = rI + 0.030;
  const rt0 = rSi + gp, rt1 = rOi - gp, yT = 0.108, yB = 0.008, ySl = 0.0, kk = tur !== 'istif' ? 0.14 : 0.30, kt = tur !== 'istif' ? 0.2 : 0.5;   // kk, kt: blok ve konik uzunlukları
  const seg = S(tur === 'istif' ? 160 : 192);
  /* eklem ve O-ring görünümlerinde yalnız eklemin çevresindeki dilim: ≈ 0,3 rad yay (kesit düzleminden z < 0 yönüne), ±0,3 m boy; istifte tam halka */
  const ARC0 = Math.PI / 2 - 0.05, ARC1 = Math.PI / 2 + 0.30, dilim = tur !== 'istif';
  const dg = (pts, o = {}) => dilim ? donelDilimGeo(THREE, pts, { ...o, bosluk: [(ARC0 + ARC1) / 2 + Math.PI, Math.PI - (ARC1 - ARC0) / 2] }) : donelGeo(THREE, pts, o);
  katiMalzeme(THREE, K.E);
  const Lseg = tur === 'istif' ? 2.2 : 0.34;
  /* üst segment (tang altta), alt segment (clevis üstte): profillerin y'si eklem düzlemine göre */
  const ustP = (L) => [[rt0, yB, 0], [rt1, yB, 0], [rt1, yT + 0.002, 0], [rO, yT + 0.002, 0], [rO, yT + 0.002 + kk * 0.5, 0], [rDo, yT + kt, -1], [rDo, L, 0], [rDi, L, 0], [rDi, yT + kt, -1], [rI, yT + 0.002 + kk * 0.5, 0], [rI, yT + 0.002, 0], [rt0, yT + 0.002, 0]];
  /* alt segment: O-ring olukları clevis iç bacağının dış yüzünde (rSi): Rogers 'tang O-ring sealing surface' ifadesinden çıkarım — gösterim */
  const od = E0.oluk.v, ow = 0.0098, yo = yeni ? [0.034, 0.062, 0.090] : [0.050, 0.085];
  const oluk = []; for (const y of yo) oluk.push([rSi, y - ow / 2, 0], [rSi - od, y - ow / 2, 0], [rSi - od, y + ow / 2, 0], [rSi, y + ow / 2, 0]);
  const altP = (L) => [[rDo, -L, 0], [rDo, -kt, -1], [rO, -kk * 0.5, 0], [rO, yT, 0], [rOi, yT, 0], [rOi, ySl, 0], [rSi, ySl, 0], ...oluk, [rSi, yT, 0], [rI, yT, 0], [rI, -kk * 0.5, 0], [rDi, -kt, -1], [rDi, -L, 0]];
  const ustMz = tur === 'istif' ? 'beyazBoyaSrb' : 'celikGovde';
  const segmentler = [];
  const parcalar = { halkalar: [], pinler: null };
  const ustMesh = K.mesh(dg(ustP(Lseg), { seg }), ustMz, { isim: 'üst segment (tang)' }); g.add(ustMesh); segmentler.push(ustMesh);
  const altMesh = K.mesh(dg(altP(Lseg), { seg }), ustMz, { isim: 'alt segment (clevis)' }); g.add(altMesh);
  /* O-ringler (torus): yuvalarda, tang yüzüne değer */
  const rc = rSi - od + ow * 0 + 0.0036 - 0.0006 * 0 + 0.0006 - 0.0006;   // halka merkezi: oluk tabanından O-ring yarıçapı kadar
  const rOr = E0.oring.v / 2, rMerkez = rSi - od + rOr;
  void rc;
  const halkaMz = K.m('kaucuk');
  for (const y of yo) { const hlk = K.mesh((dilim ? new THREE.TorusGeometry(rMerkez, rOr, 10, 20, ARC1 - ARC0).rotateX(Math.PI / 2).rotateY(ARC1 - Math.PI / 2) : oHalkaGeo(THREE, rMerkez, rOr)).translate(0, y, 0), 'kaucuk', { isim: 'O-ring (Viton)', kes: true }); g.add(hlk); parcalar.halkalar.push(hlk); }
  void halkaMz;
  /* yalıtım (NBR) ve macun: iç yüzde, ekleme düzleminde 25 mm macun boşluğu */
  const tIn = 0.03, yBosluk = 0.0125;
  if (tur !== 'oring') {
    g.add(K.mesh(dg([[rI - tIn, yT + yBosluk + 0.002], [rI, yT + yBosluk + 0.002], [rI, Lseg * 0.9], [rI - tIn, Lseg * 0.9]], { seg }), 'kaucuk', { isim: 'NBR yalıtım (üst)' }));
    g.add(K.mesh(dg([[rI - tIn, -Lseg * 0.9], [rI, -Lseg * 0.9], [rI, yT - yBosluk], [rI - tIn, yT - yBosluk]], { seg }), 'kaucuk', { isim: 'NBR yalıtım (alt)' }));
    g.add(K.mesh(dg([[rI - tIn, yT - yBosluk], [rSi + 0.002, yT - yBosluk], [rSi + 0.002, yT + yBosluk + 0.002], [rI - tIn, yT + yBosluk + 0.002]], { seg: S(96) }), 'macun', { isim: 'çinko kromat macun' }));
    /* yakıt tanesi uçları (gri-pembe) */
    const yaktMz = 'yakitGrisi';
    g.add(K.mesh(dg([[rI - tIn - 0.5, yT + 0.1], [rI - tIn - 0.002, yT + 0.1], [rI - tIn - 0.002, Lseg * 0.9], [rI - tIn - 0.5, Lseg * 0.9]], { seg: S(96) }), yaktMz, { isim: 'yakıt tanesi (üst segment)' }));
    g.add(K.mesh(dg([[rI - tIn - 0.5, -Lseg * 0.9], [rI - tIn - 0.002, -Lseg * 0.9], [rI - tIn - 0.002, yT - 0.1], [rI - tIn - 0.5, yT - 0.1]], { seg: S(96) }), yaktMz, { isim: 'yakıt tanesi (alt segment)' }));
  }
  /* pimler ve tutma bandı: dış bacak ve tang'dan radyal geçen pimler (sayı ve boyut gösterim) */
  if (tur === 'eklem' || tur === 'oring') {
    const nPim = Y ? (tur === 'oring' ? 60 : 96) : 48, pim = K.ornekli(cylGeoY(0.0095, 0.0095, rO - rI + 0.012, 14).rotateZ(Math.PI / 2), 'titanyum', nPim), m4 = new THREE.Matrix4(), yPim = 0.058;
    for (let i = 0; i < nPim; i++) { let a = i / nPim * TAM; if (a > Math.PI) a -= TAM; const disarida = dilim && (a < ARC0 - Math.PI / 2 || a > ARC1 - Math.PI / 2); if (disarida) { pim.setMatrixAt(i, new THREE.Matrix4().makeScale(0, 0, 0)); continue; } m4.makeRotationY(a - Math.PI / 2 * 0); const R4 = new THREE.Matrix4().makeRotationY(a); m4.copy(R4).multiply(new THREE.Matrix4().makeTranslation((rI + rO) / 2 + 0.005, yPim, 0)); pim.setMatrixAt(i, m4); }
    pim.instanceMatrix.needsUpdate = true; g.add(pim); parcalar.pinler = pim;
    g.add(K.mesh(dg([[rO, 0.014], [rO + 0.0035, 0.014, 0.0012], [rO + 0.0035, 0.102, 0.0012], [rO, 0.102]], { seg }), 'paslanmaz', { isim: 'pim tutma bandı' }));
  }
  if (tur === 'istif') {
    /* segment istifi: üç saha eklemi ve dört segment (boylar gösterim): alt ve üst segmentlerin ardına iki segment daha */
    for (const dy of [Lseg + 0.02, -Lseg - 0.02]) { const m = K.mesh(dg([[rDo, 0], [rDo, Lseg], [rDi, Lseg], [rDi, 0]], { seg }), ustMz, { isim: 'ek segment' }); m.position.y = dy > 0 ? dy : dy - Lseg; g.add(m); }
  }
  /* ısıtıcı ve yeni tasarım üçüncü O-ring: yeniTasarim → yo'daki üçüncü halka */
  const cizimYeni = () => { parcalar.halkalar.forEach((h, i) => { h.visible = yeni ? true : i < 2; }); };
  void cizimYeni;
  let gap = 0;
  const ayarla = ({ p = 0 } = {}) => {   // p: 0..1 basınç (ateşleme anı = 1): üst segment radyal açılır (ölçeklenir) — gerçek açılma 0,029 in
    gap = kelepce(p, 0, 1); const s = 1 + gap * E0.acilma.v / rDo; ustMesh.scale.set(s, 1, s);
    return { aralik: (E0.aralik.v + gap * E0.acilma.v) * 1000, acilma: gap * E0.acilma.v * 1000 };
  };
  ayarla({ p: 0 });
  const kes0 = K.kesit;
  void kes0;
  const ort = K.bitir({ ad: 'Segmentli güçlendirici saha eklemi (tang-clevis)', kaynak: 'Shuttle SRB: çap, gövde zarı, O-ring çapı, aralık ve açılma Rogers c.IV + Wikipedia SRB (erişim 2026-12-05); blok kalınlığı, oluk, pim ve macun boyutları GÖSTERİM; tang üst segmentte, clevis alt segmentte (Rogers)', olcek: Rd * 2,
    baglanti: { eklem: [Rd, 0, 0] }, ayarla, parcalar: { ust: ustMesh, alt: altMesh, ...parcalar }, ek: { rO, rI, rSi, rt0, rt1, yT, yo, rMerkez, rOr } });
  ort.userData.kesit(true);
  return ort;
}
