/* temel.mjs — roket parça kütüphanesinin ortak yapı taşları (2026-12-04).
 *
 * Her parça kurucusu (kurXxx) burada tanımlanan KURUCU bağlamını (kurucu()) kullanır:
 *   K.m(ad)              malzeme: M[ad] ya da ekMalzeme()[ad]; parça başına klonlanır (kesit düzlemi, vurgu parçaya özgü)
 *   K.mesh(geo, ad, o)   gölgeli Mesh; o.kes = false → kesitte bütün kalır (mil, bilye, akış)
 *   K.bitir({...})       userData sözleşmesini kurar: ad, kaynak, olcek, baglanti, ayarla, kesit, vurgu, ucgen
 *
 * KESİT YÖNTEMİ (tek yöntem, her parçada aynı): parça-yerel düzlem(ler)le kırpma + ARKA YÜZ KAPAĞI. Kırpılan kapalı bir
 * katının içine bakan göz, kesilen bölgede katının arka yüzünü görür; arka yüz düz kesit rengiyle (dünya uzayında 45°
 * tarama) boyanınca CAD kesiti gibi dolu bir kesit yüzü okunur. Kapalı (manifold) katı şarttır: profiller kapalı döngü.
 *   'yarim'  : yerel +Z yarısı kalkar (akış ekseni X, eyleyici +Y olan vanalarda orta düzlem kesiti)
 *   'ceyrek' : yerel x > 0 ∧ z > 0 çeyreği kalkar (dönel parçalarda)
 *   duzlemler: dışarıdan verilen DÜNYA düzlemleri (motor montajında bütün parçalar tek düzlemle kesilir)
 *
 * PROFİL: [[r, y, f]] noktaları; f > 0 köşe yuvarlatma yarıçapı (m), f = 0 keskin köşe (nokta çiftlenir → düz gölge),
 * f < 0 yumuşak geçiş. Kapalı döngüde ilk nokta keskin sayılır. LatheGeometry normali komşu kesimlerin uzunlukla
 * ağırlıklı ortalamasıdır (vendored three r17x, ölçüldü): çiftlenen nokta sıfır boylu kesim üretir, köşe keskin kalır.
 *
 * Çıplak Cylinder/Lathe/Cone kurucusu yok: core/geometry-axis.mjs yardımcıları (eksen ratchet'i). */
import { cylGeoY, coneGeoY, latheGeoY, pahliKutuGeo, eksenX, eksenZ } from '../../core/geometry-axis.mjs';
import { RENK } from '../../roket_motor_ortak/renk.mjs';

export { cylGeoY, coneGeoY, latheGeoY, pahliKutuGeo, eksenX, eksenZ };
export const TAM = Math.PI * 2;
export const kelepce = (x, a, b) => Math.min(b, Math.max(a, x));
export const yumusak = (a, b, x) => { const t = kelepce((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };
export const tohumlu = (seed) => { let a = seed >>> 0; return () => { a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; };

/** Akışkan renkleri (datawiz "gece" teması, renk.mjs RENK ile aynı). Sıcak gaz HDR (> 1): bloom'da hafif ışır. */
export const AKIS_RENK = Object.freeze({ lox: RENK.oks, rp1: RENK.yak, ch4: '#a8e6c2', lh2: '#d8f0ff', helyum: RENK.he, sicakGaz: '#ff9a52', azot: '#c9d2e0', teateb: '#7dff6a' });

/* ── profil ── */
export function profil(THREE, noktalar, { kapali = true, seg = 5 } = {}) {
  let P = noktalar.map(p => [Math.max(0, p[0]), p[1], p[2] ?? 0]);
  if (kapali) {
    let A = 0; for (let i = 0; i < P.length; i++) { const a = P[i], b = P[(i + 1) % P.length]; A += a[0] * b[1] - b[0] * a[1]; }
    if (A < 0) P = [P[0], ...P.slice(1).reverse()];             // CCW (r sağa, y yukarı) → dışa bakan normal
  }
  const n = P.length, out = [];
  for (let i = 0; i < n; i++) {
    const [x, y, f] = P[i];
    if (i === 0 || (!kapali && i === n - 1)) { out.push([x, y]); continue; }
    if (f < 0) { out.push([x, y]); continue; }
    if (f === 0) { out.push([x, y], [x, y]); continue; }
    const a = P[i - 1], b = P[(i + 1) % n];
    let ux = a[0] - x, uy = a[1] - y, vx = b[0] - x, vy = b[1] - y;
    const la = Math.hypot(ux, uy), lb = Math.hypot(vx, vy); ux /= la; uy /= la; vx /= lb; vy /= lb;
    const teta = Math.acos(kelepce(ux * vx + uy * vy, -1, 1)), yarim = teta / 2;
    if (teta > Math.PI - 1e-3 || teta < 1e-3) { out.push([x, y]); continue; }
    let d = f / Math.tan(yarim); d = Math.min(d, 0.48 * Math.min(la, lb)); const fr = d * Math.tan(yarim);
    let bx = ux + vx, by = uy + vy; const bl = Math.hypot(bx, by); bx /= bl; by /= bl;
    const cx = x + bx * fr / Math.sin(yarim), cy = y + by * fr / Math.sin(yarim);
    const a1 = Math.atan2(y + uy * d - cy, x + ux * d - cx), a2 = Math.atan2(y + vy * d - cy, x + vx * d - cx);
    let da = a2 - a1; while (da > Math.PI) da -= TAM; while (da < -Math.PI) da += TAM;
    for (let k = 0; k <= seg; k++) { const t = a1 + da * k / seg; out.push([Math.max(0, cx + fr * Math.cos(t)), cy + fr * Math.sin(t)]); }
  }
  if (kapali) out.push([P[0][0], P[0][1]]);
  return out.map(([r, yy]) => new THREE.Vector2(r, yy));
}
/** Dönel katı geometrisi, eksen +Y (eksen 'x' → +X, 'z' → +Z). duz: düz gölge (altıgen somun, tırtıl). */
export function donelGeo(THREE, noktalar, { seg = 64, eksen = 'y', kapali = true, duz = false, kose = 5 } = {}) {
  let g = latheGeoY(profil(THREE, noktalar, { kapali, seg: kose }), seg);
  if (duz) { g = g.toNonIndexed(); g.computeVertexNormals(); }
  if (eksen === 'x') eksenX(g); else if (eksen === 'z') eksenZ(g);
  return g;
}

/** KISMİ dönel katı + iki uç kapağı (kapalı katı kalır: kesit kapağı yöntemi bozulmaz). Lathe açısı: x = r sin φ,
 *  z = r cos φ (φ = π/2 → +X). Yan bir deliğin geçtiği bandı yarmak için: bosluk = [merkezφ, yarı genişlik]. */
export function donelDilimGeo(THREE, noktalar, { seg = 64, bosluk = [Math.PI / 2, 0.3], eksen = 'y', kose = 5 } = {}) {
  const [fm, w] = bosluk, bas = fm + w, uz = TAM - 2 * w;
  const pr = profil(THREE, noktalar, { kose });
  const lathe = latheGeoY(pr, Math.max(8, Math.round(seg * uz / TAM)), bas, uz);
  const temiz = pr.filter((p, i) => i === 0 || p.distanceTo(pr[i - 1]) > 1e-9); if (temiz.length > 2 && temiz[0].distanceTo(temiz.at(-1)) < 1e-9) temiz.pop();
  const sekil = new THREE.Shape(temiz);
  const kapak = (phi, isaret) => {
    const g = new THREE.ShapeGeometry(sekil), p = g.attributes.position, s = Math.sin(phi), c = Math.cos(phi);
    for (let i = 0; i < p.count; i++) { const r = p.getX(i), y = p.getY(i); p.setXYZ(i, r * s, y, r * c); }
    const tx = Math.cos(phi) * isaret, tz = -Math.sin(phi) * isaret, ix = g.index.array;
    const a = new THREE.Vector3().fromBufferAttribute(p, ix[0]), b = new THREE.Vector3().fromBufferAttribute(p, ix[1]), d = new THREE.Vector3().fromBufferAttribute(p, ix[2]);
    const nrm = b.sub(a).cross(d.sub(a));
    if (nrm.x * tx + nrm.z * tz < 0) for (let i = 0; i < ix.length; i += 3) { const t = ix[i]; ix[i] = ix[i + 2]; ix[i + 2] = t; }
    g.computeVertexNormals(); return g;
  };
  const g = birlestir(THREE, [lathe, kapak(bas, -1), kapak(bas + uz, 1)]);
  if (eksen === 'x') eksenX(g); else if (eksen === 'z') eksenZ(g);
  return g;
}

/* ── ek malzemeler (M'de olmayan yüzeyler) — M başına bir kez üretilir ── */
const EK = new WeakMap();
const tuvalVar = () => typeof document !== 'undefined';
function karbonSarimDokusu(THREE, aciDer = 14) {
  if (!tuvalVar()) return null;
  const c = document.createElement('canvas'); c.width = 512; c.height = 512; const g = c.getContext('2d');
  g.fillStyle = '#161719'; g.fillRect(0, 0, 512, 512);
  /* helisel ±α bantları (lifler) — bant içinde ince lif çizgileri, kesişimde dokuma baklavası */
  const t = Math.tan(aciDer * Math.PI / 180), rnd = tohumlu(11);
  for (const s of [1, -1]) for (let k = -40; k < 40; k++) {
    const x0 = k * 26; g.strokeStyle = s > 0 ? 'rgba(70,72,78,0.55)' : 'rgba(46,48,53,0.6)'; g.lineWidth = 11;
    g.beginPath(); g.moveTo(x0, 0); g.lineTo(x0 + s * 512 * t * 8, 512); g.stroke();
    for (let j = 0; j < 4; j++) { g.strokeStyle = `rgba(${90 + rnd() * 30},${92 + rnd() * 30},${100 + rnd() * 30},0.18)`; g.lineWidth = 1; const o = -4 + j * 2.6; g.beginPath(); g.moveTo(x0 + o, 0); g.lineTo(x0 + o + s * 512 * t * 8, 512); g.stroke(); }
  }
  const d = new THREE.CanvasTexture(c); d.wrapS = d.wrapT = THREE.RepeatWrapping; d.colorSpace = THREE.SRGBColorSpace; d.anisotropy = 8;
  return d;
}
function kadranDokusu(THREE, { ust = 40, birim = 'MPa', kirmizi = 0.82 } = {}) {
  if (!tuvalVar()) return null;
  const c = document.createElement('canvas'); c.width = c.height = 256; const g = c.getContext('2d');
  g.fillStyle = '#f2f1ec'; g.beginPath(); g.arc(128, 128, 126, 0, TAM); g.fill();
  const a0 = Math.PI * 0.75, a1 = Math.PI * 2.25;
  g.strokeStyle = '#c0392b'; g.lineWidth = 9; g.beginPath(); g.arc(128, 128, 100, a0 + (a1 - a0) * kirmizi, a1); g.stroke();
  g.strokeStyle = '#1a1a1a';
  for (let i = 0; i <= 40; i++) { const a = a0 + (a1 - a0) * i / 40, L = i % 5 ? 10 : 20; g.lineWidth = i % 5 ? 2 : 4; g.beginPath(); g.moveTo(128 + Math.cos(a) * 110, 128 + Math.sin(a) * 110); g.lineTo(128 + Math.cos(a) * (110 - L), 128 + Math.sin(a) * (110 - L)); g.stroke(); }
  g.fillStyle = '#1a1a1a'; g.font = 'bold 22px sans-serif'; g.textAlign = 'center'; g.textBaseline = 'middle';
  for (let i = 0; i <= 4; i++) { const a = a0 + (a1 - a0) * i / 4; g.fillText(String(Math.round(ust * i / 4)), 128 + Math.cos(a) * 72, 128 + Math.sin(a) * 72); }
  g.font = '18px sans-serif'; g.fillText(birim, 128, 178);
  const d = new THREE.CanvasTexture(c); d.colorSpace = THREE.SRGBColorSpace; return d;
}
export function ekMalzeme(THREE, M) {
  if (EK.has(M)) return EK.get(M);
  const P = (o) => new THREE.MeshPhysicalMaterial(o), S = (o) => new THREE.MeshStandardMaterial(o);
  const karbon = karbonSarimDokusu(THREE);
  const E = {
    zeytin: P({ color: 0x5b5a3c, metalness: 0.55, roughness: 0.42 }),                    // MIL-DTL-38999 kadmiyum zeytin yeşili kabuk
    siyahAnot: P({ color: 0x1d1f23, metalness: 0.6, roughness: 0.34 }),                  // siyah eloksal (eyleyici gövdesi)
    maviAnot: P({ color: 0x2b4f86, metalness: 0.7, roughness: 0.3 }),                    // AN rakor mavi eloksalı (AN/MS rakor geleneği)
    seramik: P({ color: 0xf1efe8, metalness: 0, roughness: 0.25, clearcoat: 0.6, clearcoatRoughness: 0.15 }),
    kelF: P({ color: 0xe9e4d6, metalness: 0, roughness: 0.38, sheen: 0.3 }),            // PCTFE / PTFE yuva
    cam: P({ color: 0xffffff, metalness: 0, roughness: 0.02, transparent: true, opacity: 0.18, depthWrite: false }),
    kadran: S({ color: 0xffffff, metalness: 0, roughness: 0.6, map: kadranDokusu(THREE) }),
    sari: P({ color: 0xe8b51c, metalness: 0, roughness: 0.4, clearcoat: 0.5 }),
    kirmizi: P({ color: 0xb8342a, metalness: 0, roughness: 0.45, clearcoat: 0.4 }),
    bakirTel: P({ color: 0xc9773f, metalness: 1, roughness: 0.22 }),
    karbonSarim: P({ color: karbon ? 0xffffff : 0x1c1d20, map: karbon, metalness: 0.2, roughness: 0.42, clearcoat: 0.8, clearcoatRoughness: 0.22 }),
    yanik: P({ color: 0x3a2f2a, metalness: 0.6, roughness: 0.6 }),                     // isli yanma yüzeyi
    piroSari: P({ color: 0xd9a31e, metalness: 0.9, roughness: 0.3 }),                   // pirinç başlatıcı gövdesi
    alev: new THREE.MeshBasicMaterial({ color: 0xffb070, transparent: true, opacity: 0.9, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: true }),
    karanlik: S({ color: 0x0b0c0e, metalness: 0.2, roughness: 0.9 }),
    /* parlatılmış süperalaşım (türbin kanadı, disk): ortam yansıması güçlü; matlık eklendikten sonra pürüz ≈ 0,42 (daha parlak yüz softbox'ı bloom'a taşıyordu) */
    parlakInconel: P({ color: 0xd6cec2, metalness: 1, roughness: 0.34, envMapIntensity: 1.3 }),
    /* saten (bilyeli kumlanmış) paslanmaz: geniş dış halkalarda softbox parlama lekesi bırakmaz */
    satenPaslanmaz: P({ color: 0xbfc3c8, metalness: 1, roughness: 0.46, envMapIntensity: 0.9 }),
    /* elektroform nikel (kanal kapama): galvanik çökeltme yüzeyi mat, sıcak gri; paslanmazın ayna parlaklığı yok */
    nikel: P({ color: 0x9d9b95, metalness: 1, roughness: 0.52, envMapIntensity: 0.8 }),
    /* fırçalı inconel lüle uzantısı: M.inconel'in fırça dokusu, biraz daha açık ve yansıtıcı */
    fircaInconel: P({ color: 0xc4bcb0, metalness: 1, roughness: 0.3, roughnessMap: M.inconel?.roughnessMap ?? null, envMapIntensity: 1.6 }),
  };
  EK.set(M, E); return E;
}

/* ── kesit arka yüz malzemesi: düz renk + dünya uzayı 45° tarama ── */
/* koseRenk: renk köşe özniteliği kapakRenk'ten okunur (birleşik ağ: her alt ağın kapak rengi kendi köşelerinde, ×0,82 dahil) */
function kesitArkaMalz(THREE, renk, aralik, koseRenk = false) {
  const m = new THREE.MeshBasicMaterial({ color: koseRenk ? new THREE.Color(0xffffff) : new THREE.Color(renk).multiplyScalar(0.82), side: THREE.BackSide });
  const u = { uTarama: { value: aralik } };
  m.onBeforeCompile = (sh) => {
    sh.uniforms.uTarama = u.uTarama;
    sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vKesD;' + (koseRenk ? '\nattribute vec3 kapakRenk; varying vec3 vKapR;' : ''))
      .replace('#include <project_vertex>', '#include <project_vertex>\n vec4 kesP = vec4(transformed, 1.0);\n#ifdef USE_INSTANCING\n kesP = instanceMatrix * kesP;\n#endif\n vKesD = (modelMatrix * kesP).xyz;' + (koseRenk ? '\n vKapR = kapakRenk;' : ''));
    sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec3 vKesD; uniform float uTarama;' + (koseRenk ? '\nvarying vec3 vKapR;' : ''))
      .replace('#include <color_fragment>', '#include <color_fragment>\n' + (koseRenk ? ' diffuseColor.rgb *= vKapR;\n' : '') + ' float kesH = fract((vKesD.x + vKesD.y + vKesD.z) / uTarama); diffuseColor.rgb *= 1.0 - 0.28 * step(kesH, 0.16);');
  };
  m.customProgramCacheKey = () => koseRenk ? 'parcaKesitArkaKose' : 'parcaKesitArka';
  return m;
}

/* düşük ayrıntı malzeme aileleri: uzaktan ayırt edilmeyen tonlar tek malzeme (çizim çağrısı malzeme başına) */
const DUSUK_AILE = { aluminyum: 'paslanmaz', titanyum: 'paslanmaz', inconel: 'paslanmaz', parlakInconel: 'paslanmaz', fircaInconel: 'paslanmaz', satenPaslanmaz: 'paslanmaz', nikel: 'paslanmaz',
  kaucuk: 'siyahAnot', karanlik: 'siyahAnot', siyahBoya: 'siyahAnot', karbonSarim: 'siyahAnot', bakirTel: 'bakir', maviAnot: 'siyahAnot', zeytin: 'siyahAnot', kelF: 'beyazBoya', seramik: 'beyazBoya' };

/* ── kurucu bağlamı ── */
export function kurucu(THREE, M, sec = {}) {
  /* detay: 'yuksek' (yakın çekim), 'orta' (montaj), 'dusuk' (uzak görünüm: dilimler ¼, cıvata / iç boşluk / kesit kapağı yok,
   * iç akışlar çıkarılır, statik ağlar birleştirilir) */
  const detay = sec.detay === 'orta' ? 'orta' : sec.detay === 'dusuk' ? 'dusuk' : 'yuksek', Y = detay === 'yuksek', D = detay === 'dusuk';
  const birlestirAcik = sec.birlestir ?? D, bizim = new WeakSet();
  const kok = new THREE.Group();
  const E = ekMalzeme(THREE, M);
  const tur = sec.kesitTur ?? 'yarim', matlik = sec.matlik ?? 0.16;
  const yerel = tur === 'ceyrek' ? [new THREE.Plane(new THREE.Vector3(-1, 0, 0), 0), new THREE.Plane(new THREE.Vector3(0, 0, -1), 0)]
    : tur === 'ceyrekX' ? [new THREE.Plane(new THREE.Vector3(0, -1, 0), 0), new THREE.Plane(new THREE.Vector3(0, 0, -1), 0)]
    : tur === 'yarimX' ? [new THREE.Plane(new THREE.Vector3(-1, 0, 0), 0)] : [new THREE.Plane(new THREE.Vector3(0, 0, -1), 0)];
  const ortak = sec.duzlemler ?? null, dunya = ortak ?? yerel.map(p => p.clone());
  const kesisim = ortak ? !!sec.kesisim : (tur === 'ceyrek' || tur === 'ceyrekX');
  const onbellek = new Map(), kesMalz = new Set(), kesMesh = [], tumMalz = new Set();
  /* kesit kapağı rengi malzemeye göre (CAD geleneği: her parça ayrı tarama rengi) — yapısal metal varsayılan kiremit */
  const tarama = Math.max(0.002, (sec.olcek ?? 0.1) * 0.035), kapaklar = new Map();
  const KAPAK_RENK = { bakirTel: 0xb8703c, bakir: 0xb8703c, kaucuk: 0x2c2d31, kelF: 0xd9d1bd, aluminyum: 0x8e9aa8, titanyum: 0x9c8f86, siyahAnot: 0x5a5f69, zeytin: 0x6d6b47, karbonSarim: 0x3a3c42, seramik: 0xe8e4da, inconel: 0xc46a3c, parlakInconel: 0xc46a3c, fircaInconel: 0xc46a3c, piroSari: 0xc99a3a, maviAnot: 0x45679c, nikel: 0x9a958a };
  const kapakAl = (ad) => {
    const ana = typeof ad === 'string' && KAPAK_RENK[ad] != null ? ad : '_';
    if (!kapaklar.has(ana)) { const k = kesitArkaMalz(THREE, ana === '_' ? (M.kesit?.color?.getHex?.() ?? 0xc0563a) : KAPAK_RENK[ana], tarama); k.clippingPlanes = dunya; k.clipIntersection = kesisim; kapaklar.set(ana, k); }
    return kapaklar.get(ana);
  };
  const nm = new THREE.Matrix3();
  const duzlemGuncelle = () => { if (ortak) return; nm.getNormalMatrix(kok.matrixWorld); for (let i = 0; i < yerel.length; i++) dunya[i].copy(yerel[i]).applyMatrix4(kok.matrixWorld, nm); };
  let kesitAcik = false;

  function m(ad, kes = true) {
    if (D) { if (typeof ad === 'string') ad = DUSUK_AILE[ad] ?? ad; kes = true; }   // uzak görünüm: yakın tonlu malzemeler tek malzemede, kesilmeyen kopya yok
    const kay = typeof ad === 'string' ? (M[ad] ?? E[ad]) : ad;
    if (!kay) throw new Error(`parça malzemesi yok: ${ad}`);
    const anahtar = kay.uuid + (kes ? '|k' : '|t');
    if (!onbellek.has(anahtar)) {
      const c = kay.clone(); onbellek.set(anahtar, c); tumMalz.add(c); if (kes) kesMalz.add(c);
      /* yakın çekim matlığı: tam metal yüzey koyu stüdyoda siyaha düşer; pürüzlülük artınca softbox yansıması yayılır */
      if (c.metalness > 0.5 && c.roughness != null) c.roughness = Math.min(1, c.roughness + matlik);
    }
    return onbellek.get(anahtar);
  }
  function mesh(geo, ad, { kes = true, golge = true, isim = '' } = {}) {
    const mz = m(ad, kes), me = new THREE.Mesh(geo, mz);
    me.castShadow = golge; me.receiveShadow = true; if (isim) me.name = isim;
    if (kes) { kesMesh.push(me); me.onBeforeRender = duzlemGuncelle; me.userData.kapakMalz = kapakAl(ad); }
    bizim.add(me);
    return me;
  }
  function ornekli(geo, ad, sayi, { kes = true, golge = true } = {}) {
    const mz = m(ad, kes), me = new THREE.InstancedMesh(geo, mz, sayi);
    me.castShadow = golge; me.receiveShadow = true;
    if (kes) { kesMesh.push(me); me.onBeforeRender = duzlemGuncelle; me.userData.kapakMalz = kapakAl(ad); }
    bizim.add(me);
    return me;
  }
  /** BOŞLUK (görüntü düzeyinde çıkarma): normalleri içe çevrilmiş kapalı katı. Yalnız kesitte görünür; kesik katının
   *  içinde kesit kapağının ÖNÜNDE kalan uzak yarısı kanal/oda yüzeyi gibi okunur. Boşluklar birbirine bitişik kurulur
   *  (örtüşen iki boşluğun ortak bölgesinde öteki boşluğun duvarı görünürdü). */
  const bosluklar = [], icAkislar = new Set();
  /* birleştirmede kesit kapalıyken kırpılan iç akışlar (örnekli akış çizgileri, damlacıklar) çizilmez: gövde içinde görünmezler */
  const akisKatman = () => { for (const me of icAkislar) me.layers.mask = kesitAcik ? 1 : 0; };
  function bosluk(geo, ad = 'paslanmaz') {
    if (D) return new THREE.Object3D();   // düşük ayrıntı: iç boşluk yok (boş düğüm: çağıranın g.add'i bozulmaz)
    const g = geo.index ? geo.toNonIndexed() : geo.clone(), p = g.attributes.position, n = g.attributes.normal;
    for (let i = 0; i < p.count; i += 3) for (const at of [p, n, g.attributes.uv].filter(Boolean)) { for (let k = 0; k < at.itemSize; k++) { const a = at.getComponent(i, k); at.setComponent(i, k, at.getComponent(i + 2, k)); at.setComponent(i + 2, k, a); } }
    for (let i = 0; i < n.count; i++) n.setXYZ(i, -n.getX(i), -n.getY(i), -n.getZ(i));
    const me = mesh(g, ad, { golge: false }); me.userData.kapaksiz = true; me.visible = kesitAcik; bosluklar.push(me);
    return me;
  }
  /** Kapaksız kırpılan nesne (akış çizgisi, damlacık): malzemesi kesitle birlikte kırpılır, kapak üretilmez. */
  function kesKayit(me) { if (me.isInstancedMesh && me.userData.akis) icAkislar.add(me); const mz = me.material; kesMalz.add(mz); mz.clippingPlanes = kesitAcik ? dunya : null; mz.clipIntersection = kesisim; me.onBeforeRender = duzlemGuncelle; return me; }
  /** Ayrıntı düzeyine göre dilim sayısı. */
  const s = (n) => (Y ? n : D ? Math.max(6, Math.round(n / 4)) : Math.max(8, Math.round(n / 2)));
  function kesit(acik) {
    kesitAcik = !!acik;
    for (const b of bosluklar) b.visible = kesitAcik;
    for (const mz of kesMalz) { mz.clippingPlanes = kesitAcik ? dunya : null; mz.clipIntersection = kesisim; mz.clipShadows = true; }
    for (const me of kesMesh) {
      if (kesitAcik && !D && !me.userData.arka && !me.userData.kapaksiz) {
        let s;
        const arka = me.userData.kapakMalz ?? kapakAl('_');
        if (me.isInstancedMesh) { s = new THREE.InstancedMesh(me.geometry, arka, me.count); s.instanceMatrix = me.instanceMatrix; }
        else s = new THREE.Mesh(me.geometry, arka);
        s.castShadow = false; s.receiveShadow = false; s.userData.kesitKapagi = true; s.onBeforeRender = duzlemGuncelle;
        me.add(s); me.userData.arka = s;
      }
      if (me.userData.arka) me.userData.arka.visible = kesitAcik;
    }
    if (birlestirAcik && !D) akisKatman();
    for (const f of altKesitler) f(kesitAcik);
  }
  const altKesitler = [];
  const vurguRenk = new THREE.Color(0x5ebafc);
  function vurgu(k = 0) {
    for (const mz of tumMalz) {
      if (!mz.emissive) continue;
      if (!mz.userData.e0) mz.userData.e0 = mz.emissive.clone();
      mz.emissive.copy(mz.userData.e0).lerp(vurguRenk, kelepce(k, 0, 1) * 0.32);
    }
    for (const f of altVurgular) f(k);
  }
  const altVurgular = [];
  /** Alt parça (başka bir kurXxx grubu) ekle: kesit ve vurgu ona da iletilir. */
  function alt(parca) { kok.add(parca); altKesitler.push(a => parca.userData.kesit?.(a)); altVurgular.push(k => parca.userData.vurgu?.(k)); return parca; }
  function bitir({ ad, kaynak, olcek, baglanti = {}, ayarla = () => {}, parcalar = {}, ek = {} }) {
    kok.name = ad;
    Object.assign(kok.userData, { ad, kaynak, olcek, baglanti, ayarla, kesit, vurgu, detay, parcalar, ...ek });
    if (birlestirAcik) { statikBirlestir(ayarla, parcalar); if (!D) akisKatman(); }
    if (D) for (const o of dugumler(kok)) if (o !== kok && o.userData.akis && o.parent) o.parent.remove(o);   // uzak görünüm: iç akışlar yok
    kok.userData.ucgen = ucgenSay(kok);
    kok.userData.cizim = cizimSay(kok);
    return kok;
  }
  /* sınır: alt parça kökü (kendi kurucusu var; kendi bitir'inde birleşir) */
  const sinir = (o) => o !== kok && !!o.userData?.kesit && !!o.userData?.ayarla;
  function dugumler(k) { const a = []; (function gez(o) { a.push(o); if (sinir(o)) return; for (const c of o.children) gez(c); })(k); return a; }
  /** STATİK BİRLEŞTİRME: ayarla() ile hareket etmeyen ağları çapa (hareketli grup ya da kök) × malzeme başına tek ağda
   *  toplar. Hareketlilik ayarla()'yı parametre adlarından türetilen değerlerle sınayarak bulunur; sınamadan sonra
   *  durum geri yüklenir. Hareketli düğümler, akışlar, örnekli ağlar, saydam / özel gölgelendiricili malzemeler,
   *  parcalar'da adı geçen nesneler ve bu kurucunun üretmediği ağlar olduğu gibi kalır. */
  /* MALZEME AİLESİ: yalnız renk, pürüz ve metaliklikte ayrışan malzemeler (aynı tür, doku, kaplama, kesit durumu ...)
   * birleştirmede TEK malzemeyi paylaşır; renk 'color', pürüz × metaliklik 'parcaRM' köşe özniteliğiyle taşınır.
   * Gölgelendirici aynı olduğundan görünüm değişmez; çizim çağrısı malzeme yerine aile başına olur. */
  const varsayilanOBC = THREE.Material.prototype.onBeforeCompile;
  const AILE_DOKU = ['map', 'roughnessMap', 'metalnessMap', 'normalMap', 'bumpMap', 'aoMap', 'alphaMap', 'envMap', 'emissiveMap', 'lightMap', 'clearcoatMap', 'clearcoatNormalMap', 'clearcoatRoughnessMap', 'sheenColorMap', 'sheenRoughnessMap', 'transmissionMap', 'thicknessMap', 'specularIntensityMap', 'specularColorMap', 'iridescenceMap', 'iridescenceThicknessMap', 'anisotropyMap'];
  const AILE_DEGER = ['side', 'flatShading', 'envMapIntensity', 'clearcoat', 'clearcoatRoughness', 'sheen', 'sheenRoughness', 'transmission', 'thickness', 'ior', 'reflectivity', 'specularIntensity', 'iridescence', 'anisotropy', 'emissiveIntensity', 'normalMapType', 'bumpScale', 'aoMapIntensity', 'lightMapIntensity', 'alphaTest', 'depthTest', 'depthWrite', 'colorWrite', 'polygonOffset', 'polygonOffsetFactor', 'polygonOffsetUnits', 'wireframe', 'fog', 'toneMapped', 'dithering', 'blending', 'opacity', 'shadowSide'];
  function aileImza(mz) {
    if (Array.isArray(mz) || !mz.isMeshStandardMaterial || mz.transparent || mz.vertexColors || mz.displacementMap || mz.onBeforeCompile !== varsayilanOBC) return null;
    /* düşük ayrıntı (uzak görünüm): tür, pürüz dokusu ve kaplama farkı gözetilmez; yalnız renk dokusu, ışıma, yüz ve kesit durumu ayırır */
    if (D) return ['D', kesMalz.has(mz) ? 'k' : 't', mz.map?.uuid ?? '', mz.emissive?.getHex?.() ?? '', mz.side].join('|');
    const p = [mz.type, kesMalz.has(mz) ? 'k' : 't'];
    for (const a of AILE_DOKU) p.push(mz[a]?.uuid ?? '');
    for (const a of AILE_DEGER) p.push(mz[a] ?? '');
    for (const a of ['emissive', 'sheenColor', 'specularColor', 'attenuationColor']) p.push(mz[a]?.getHex?.() ?? '');
    for (const a of ['normalScale', 'clearcoatNormalScale']) p.push(mz[a] ? mz[a].x + ',' + mz[a].y : '');
    return p.join('|');
  }
  const aileMalzemeleri = new Map();
  function aileMalz(mz, imza) {
    if (!aileMalzemeleri.has(imza)) {
      const c = mz.clone(); c.vertexColors = true; c.color.set(0xffffff); c.roughness = 1; c.metalness = 1;
      c.clippingPlanes = mz.clippingPlanes; c.clipIntersection = mz.clipIntersection;
      c.onBeforeCompile = (sh) => {
        sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nattribute vec2 parcaRM; varying vec2 vParcaRM;')
          .replace('#include <begin_vertex>', '#include <begin_vertex>\n vParcaRM = parcaRM;');
        sh.fragmentShader = sh.fragmentShader.replace('#include <common>', '#include <common>\nvarying vec2 vParcaRM;')
          .replace('#include <roughnessmap_fragment>', '#include <roughnessmap_fragment>\n roughnessFactor *= vParcaRM.x;')
          .replace('#include <metalnessmap_fragment>', '#include <metalnessmap_fragment>\n metalnessFactor *= vParcaRM.y;');
      };
      c.customProgramCacheKey = () => 'parcaAile';
      aileMalzemeleri.set(imza, c); tumMalz.add(c); if (kesMalz.has(mz)) kesMalz.add(c);
    }
    return aileMalzemeleri.get(imza);
  }
  let kapakKose = null;   // birleşik ağların kesit kapağı: köşe renkli, tek malzeme
  const kapakKoseAl = () => { if (!kapakKose) { kapakKose = kesitArkaMalz(THREE, 0xffffff, tarama, true); kapakKose.clippingPlanes = dunya; kapakKose.clipIntersection = kesisim; } return kapakKose; };
  function statikBirlestir(ayarla, parcalar) {
    const liste = dugumler(kok), hareketli = hareketliBul(THREE, kok, liste, ayarla);
    const ref = new Set(); for (const v of Object.values(parcalar ?? {})) for (const x of (Array.isArray(v) ? v : [v])) if (x?.isObject3D) ref.add(x);
    const bosSet = new Set(bosluklar), kesSet = new Set(kesMesh), varsayilanOBR = THREE.Object3D.prototype.onBeforeRender;
    kok.updateMatrixWorld(true);
    /* katı bağ: göreli dünya matrisi ve etkin görünürlüğü bütün sınamalarda sabit olan hareketli düğümler aynı çapayı paylaşır
     * (ör. küresel vanada bilye, mil, pinyon ve gösterge aynı eksende aynı açıyla döner) */
    const iz = hareketli.iz, temsil = new Map(), r = new THREE.Matrix4(), ia = new THREE.Matrix4();
    const tekil = (o) => iz.get(o).some(k => Math.abs(k.m.determinant()) < 1e-15);
    const ayni = (A, B) => { const a = iz.get(A), b = iz.get(B); let r0 = null; for (let i = 0; i < a.length; i++) { if (a[i].v !== b[i].v) return false; ia.copy(a[i].m).invert(); r.multiplyMatrices(ia, b[i].m); if (!r0) { r0 = r.clone(); continue; } for (let k = 0; k < 16; k++) if (Math.abs(r.elements[k] - r0.elements[k]) > 1e-7 + 1e-6 * Math.abs(r0.elements[k])) return false; } return true; };
    const siniflar = [];
    for (const o of liste) { if (!hareketli.has(o) || o.isMesh || o.isLight || tekil(o)) continue; const c = siniflar.find(x => ayni(x, o)); if (c) temsil.set(o, c); else { siniflar.push(o); temsil.set(o, o); } }
    for (const o of liste) { if (!hareketli.has(o) || !o.isMesh || tekil(o)) continue; const c = siniflar.find(x => ayni(x, o)); if (c) temsil.set(o, c); }
    const gruplar = new Map();
    for (const o of liste) {
      if (!o.isMesh || !bizim.has(o) || (hareketli.has(o) && !temsil.has(o)) || ref.has(o) || o.userData.akis || o.userData.kesitKapagi) continue;
      if (o.isInstancedMesh && (o.instanceColor || o.count * o.geometry.attributes.position.count > 200000)) continue;   // örnekli: yalnız sabit matrisli, renksiz ve makul boyutluysa açılır
      const mz = o.material, geo = o.geometry;
      if (Array.isArray(mz) || mz.isShaderMaterial || mz.transparent || mz.vertexColors || o.children.length || geo.userData.boyAyarla || o.morphTargetInfluences) continue;
      if ((Number.isFinite(geo.drawRange.count) && geo.drawRange.count < (geo.index ? geo.index.count : geo.attributes.position.count))) continue;
      if (o.onBeforeRender !== duzlemGuncelle && o.onBeforeRender !== varsayilanOBR) continue;
      const bos = bosSet.has(o); if (!bos && !o.visible) continue;
      let capa = o.parent, gizli = false;
      if (hareketli.has(o)) capa = temsil.get(o);   // hareketli ağ: sınıfının çapasında (hareketi sınıfla aynı)
      else { while (capa !== kok && !hareketli.has(capa) && !sinir(capa)) { if (!capa.visible) gizli = true; capa = capa.parent; } if (gizli || sinir(capa)) continue; if (capa !== kok) { if (!temsil.has(capa)) continue; capa = temsil.get(capa); } }
      /* kapak rengi anahtara girmez (köşe özniteliğinde taşınır); düşük ayrıntıda kapak yok: kapaksızlık ve kesit üyeliği de girmez */
      const imza = aileImza(mz);
      const anahtar = [capa.uuid, imza ?? mz.uuid, !D && o.userData.kapaksiz ? 1 : 0, bos ? 1 : 0, !D && kesSet.has(o) ? 1 : 0, o.castShadow ? 1 : 0, o.receiveShadow ? 1 : 0, o.renderOrder, o.frustumCulled ? 1 : 0].join('|');
      if (!gruplar.has(anahtar)) gruplar.set(anahtar, { capa, imza, meshler: [] });
      gruplar.get(anahtar).meshler.push(o);
    }
    const ters = new THREE.Matrix4();
    for (const { capa, imza, meshler } of gruplar.values()) {
      if (meshler.length < 2 && !meshler[0].isInstancedMesh) continue;
      ters.copy(capa.matrixWorld).invert();
      const o0 = meshler[0], parca = [], aileli = !!imza && meshler.some(me => me.material !== o0.material);
      const kapakli = !D && !o0.userData.kapaksiz && kesSet.has(o0) && !bosSet.has(o0);
      for (const me of meshler) {
        const mw = new THREE.Matrix4().multiplyMatrices(ters, me.matrixWorld), mz = me.material, sabit = {};
        if (aileli) { sabit.color = [mz.color.r, mz.color.g, mz.color.b]; sabit.parcaRM = [mz.roughness, mz.metalness]; }
        if (kapakli) { const c = (me.userData.kapakMalz ?? kapakAl('_')).color; sabit.kapakRenk = [c.r, c.g, c.b]; }
        if (!me.isInstancedMesh) { parca.push({ geo: me.geometry, m4: mw, sabit }); continue; }
        const mi = new THREE.Matrix4(); for (let i = 0; i < me.count; i++) { me.getMatrixAt(i, mi); parca.push({ geo: me.geometry, m4: mw.clone().multiply(mi), sabit }); }
      }
      const geo = geoBirlestir(THREE, parca);
      const b = new THREE.Mesh(geo, aileli ? aileMalz(o0.material, imza) : o0.material);
      b.name = `birleşik ×${meshler.length}`; b.castShadow = o0.castShadow; b.receiveShadow = o0.receiveShadow; b.renderOrder = o0.renderOrder; b.frustumCulled = o0.frustumCulled;
      b.userData.birlesik = meshler.length; if (o0.userData.kapaksiz) b.userData.kapaksiz = true;
      if (kapakli) b.userData.kapakMalz = kapakKoseAl();
      if (meshler.some(me => me.onBeforeRender === duzlemGuncelle)) b.onBeforeRender = duzlemGuncelle;
      capa.add(b); bizim.add(b);
      const kes = meshler.some(me => kesSet.has(me)), bos = bosSet.has(o0);
      for (const me of meshler) { me.parent.remove(me); kesSet.delete(me); if (bos) bosSet.delete(me); }
      if (kes) kesSet.add(b);
      if (bos) { bosSet.add(b); b.visible = kesitAcik; }
    }
    kesMesh.length = 0; kesMesh.push(...kesSet); bosluklar.length = 0; bosluklar.push(...bosSet);
  }
  return { THREE, M, E, Y, D, detay, kok, m, mesh, ornekli, bosluk, kesKayit, s, kesit, vurgu, alt, bitir, duzlemler: dunya, get kesitAcik() { return kesitAcik; } };
}

/* ── statik birleştirme yardımcıları (three BufferGeometryUtils vendor'da yok; aynı işi yapan küçük sürüm) ── */
/** Geometrileri tek indeksli BufferGeometry'de toplar: her girdi { geo, m4 } — m4 uygulanır (normal matrisiyle normal),
 *  ayna (det < 0) matrislerde üçgen sırası çevrilir. Taşınan: position, normal (yoksa hesaplanır), uv (yoksa 0).
 *  İsteğe bağlı sabit: { ad: [bileşenler] } — girdinin bütün köşelerine aynı değerli öznitelik (ör. color: [r, g, b]);
 *  bir girdide olmayan sabit öznitelik o girdinin köşelerinde 1 olur. */
export function geoBirlestir(THREE, liste) {
  let nv = 0, ni = 0; const uvVar = liste.some(({ geo }) => geo.attributes.uv);
  const sabitAd = new Map(); for (const { sabit } of liste) for (const [ad, d] of Object.entries(sabit ?? {})) sabitAd.set(ad, d.length);
  for (const { geo } of liste) { const c = geo.attributes.position.count; nv += c; ni += geo.index ? geo.index.count : c; }
  const pos = new Float32Array(nv * 3), nor = new Float32Array(nv * 3), uv = uvVar ? new Float32Array(nv * 2) : null;
  const ek = [...sabitAd].map(([ad, n]) => ({ ad, n, d: new Float32Array(nv * n).fill(1) }));
  const idx = nv > 65535 ? new Uint32Array(ni) : new Uint16Array(ni), v = new THREE.Vector3(), nm = new THREE.Matrix3();
  let ov = 0, oi = 0;
  for (const { geo, m4, sabit } of liste) {
    if (!geo.attributes.normal) geo.computeVertexNormals();
    const p = geo.attributes.position, n = geo.attributes.normal, u = geo.attributes.uv, ix = geo.index, c = p.count;
    nm.getNormalMatrix(m4);
    for (let i = 0; i < c; i++) {
      v.fromBufferAttribute(p, i).applyMatrix4(m4); pos[(ov + i) * 3] = v.x; pos[(ov + i) * 3 + 1] = v.y; pos[(ov + i) * 3 + 2] = v.z;
      v.fromBufferAttribute(n, i).applyMatrix3(nm).normalize(); nor[(ov + i) * 3] = v.x; nor[(ov + i) * 3 + 1] = v.y; nor[(ov + i) * 3 + 2] = v.z;
      if (uv && u) { uv[(ov + i) * 2] = u.getX(i); uv[(ov + i) * 2 + 1] = u.getY(i); }
    }
    for (const e of ek) { const d = sabit?.[e.ad]; if (d) for (let i = 0; i < c; i++) e.d.set(d, (ov + i) * e.n); }
    const ayna = m4.determinant() < 0, t = ix ? ix.count : c;
    for (let k = 0; k + 2 < t; k += 3) {
      const a = ix ? ix.getX(k) : k, b = ix ? ix.getX(k + 1) : k + 1, d = ix ? ix.getX(k + 2) : k + 2;
      idx[oi++] = ov + a; idx[oi++] = ov + (ayna ? d : b); idx[oi++] = ov + (ayna ? b : d);
    }
    ov += c;
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.BufferAttribute(nor, 3));
  if (uv) g.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
  for (const e of ek) g.setAttribute(e.ad, new THREE.BufferAttribute(e.d, e.n));
  g.setIndex(new THREE.BufferAttribute(oi === ni ? idx : idx.slice(0, oi), 1)); g.computeBoundingSphere(); g.computeBoundingBox();
  return g;
}

/** Çizim çağrısı sayısı (görünür Mesh / InstancedMesh / Points / Line; gölge geçişleri hariç). Kesit kapakları kesit
 *  açıksa sayılır (kapaklar ilk kesit(true)'da kurulur). */
export function cizimSay(o) {
  let n = 0;
  o.traverseVisible?.((c) => { if ((c.isMesh || c.isPoints || c.isLine || c.isSprite) && (c.layers.mask & 1) && !(c.isInstancedMesh && c.count === 0)) n++; });
  return n;
}

/* ayarla() parametre adları: ({ a = 1, b: takma = 2, ek = {} } = {}) → ['a', 'b', 'ek'] (üst düzey anahtarlar) */
function ayarlaAnahtarlari(f) {
  const s = String(f), i0 = s.indexOf('('), j0 = i0 < 0 ? -1 : s.indexOf('{', i0);
  if (j0 < 0 || s.slice(i0 + 1, j0).trim() !== '') return [];
  let d = 0, j = j0, parca = '', ad = [];
  for (; j < s.length; j++) {
    const ch = s[j];
    if (ch === '{' || ch === '(' || ch === '[') { d++; if (d === 1) continue; }
    if (ch === '}' || ch === ')' || ch === ']') { d--; if (d === 0) { ad.push(parca); break; } }
    if (d === 1 && ch === ',') { ad.push(parca); parca = ''; continue; }
    parca += ch;
  }
  return ad.map(x => (x.trim().match(/^[A-Za-z_$][\w$]*/) ?? [null])[0]).filter(Boolean);
}

/** ayarla()'yı sınayarak hareket eden düğümleri bulur (konum / dönüş / ölçek / görünürlük / geometri değişen), sonra bütün
 *  alt ağacın durumunu (dönüşüm, görünürlük, malzeme sayıları ve renkleri, uniform'lar, örnek matrisleri, ışık şiddeti,
 *  yay geometrileri) geri yükler. Sınama değerleri: t için başlatma dizisini tarayan zamanlar, ötekiler için 0..1, negatif
 *  ve büyük ölçekli değerler (basınç, kalkma). */
export function hareketliBul(THREE, kok, liste, ayarla) {
  const hareketli = new Set();
  if (typeof ayarla !== 'function') return hareketli;
  const tum = []; kok.traverse(o => tum.push(o));
  /* anlık görüntü */
  const kopya = (v) => (v && typeof v === 'object' && typeof v.clone === 'function' && typeof v.copy === 'function' ? v.clone() : v);
  const malzSet = new Set(); for (const o of tum) for (const mz of [o.material].flat()) if (mz) malzSet.add(mz);
  const malzDurum = [...malzSet].map(mz => {
    const d = {}; for (const [k, v] of Object.entries(mz)) if (k !== 'version' && k !== 'id' && (typeof v === 'number' || typeof v === 'boolean' || v?.isColor || v?.isVector2 || v?.isVector3 || v?.isVector4)) d[k] = kopya(v);
    const u = {}; if (mz.uniforms) for (const [k, un] of Object.entries(mz.uniforms)) if (un && 'value' in un && (typeof un.value === 'number' || un.value?.isColor || un.value?.isVector3 || un.value?.isVector2)) u[k] = kopya(un.value);
    return { mz, d, u };
  });
  const objDurum = tum.map(o => ({ o, p: o.position.clone(), q: o.quaternion.clone(), s: o.scale.clone(), v: o.visible, g: o.geometry, m: o.material,
    im: o.isInstancedMesh ? o.instanceMatrix.array.slice() : null, n: o.isInstancedMesh ? o.count : null, ic: o.instanceColor ? o.instanceColor.array.slice() : null,
    li: o.isLight ? { i: o.intensity, c: o.color?.clone() } : null,
    yay: o.geometry?.userData?.boyAyarla ? [o.geometry.attributes.position.array.slice(), o.geometry.attributes.normal.array.slice()] : null }));
  const imza = (o) => [o.position.x, o.position.y, o.position.z, o.quaternion.x, o.quaternion.y, o.quaternion.z, o.quaternion.w, o.scale.x, o.scale.y, o.scale.z, o.visible ? 1 : 0, o.geometry?.id ?? -1, o.geometry?.attributes?.position?.version ?? -1, o.instanceMatrix?.version ?? -1, o.count ?? -1];
  const ilk = liste.map(imza);
  const anahtar = ayarlaAnahtarlari(ayarla), zaman = [0, 0.35, 1.1, 2.6, 4.2, 6.5, 9, 12], deger = [0, 0.25, 0.6, 1, -0.4, 3, 0.002, 2e6];
  const sinavlar = [];
  for (const t of zaman) sinavlar.push({ t });
  for (const k of anahtar) if (k !== 't') for (const v of deger) sinavlar.push({ t: 2.6, [k]: v });
  sinavlar.push(Object.fromEntries(anahtar.map(k => [k, 0.5])));
  /* iz: her sınamada düğümün köke göre dünya matrisi ve etkin görünürlüğü (katı bağlı hareketli grupları eşlemek için) */
  const iz = new Map(liste.map(o => [o, []])), ki = new THREE.Matrix4();
  const izYaz = () => { kok.updateMatrixWorld(true); ki.copy(kok.matrixWorld).invert(); for (const o of liste) { let v = true; for (let p = o; p && p !== kok; p = p.parent) if (!p.visible) { v = false; break; } iz.get(o).push({ m: new THREE.Matrix4().multiplyMatrices(ki, o.matrixWorld), v }); } };
  izYaz();
  for (const a of sinavlar) {
    try { ayarla(a); } catch { /* geçersiz sınama değeri: yok say */ }
    liste.forEach((o, i) => { if (hareketli.has(o)) return; const s = imza(o), s0 = ilk[i]; for (let k = 0; k < s.length; k++) { const x = s[k], y = s0[k]; if (!(x === y || Math.abs(x - y) <= 1e-9 * Math.max(1, Math.abs(y)))) { hareketli.add(o); break; } } });
    izYaz();
  }
  hareketli.iz = iz;
  /* geri yükle */
  for (const d of objDurum) {
    const o = d.o; o.position.copy(d.p); o.quaternion.copy(d.q); o.scale.copy(d.s); o.visible = d.v;
    if (d.g && o.geometry !== d.g) o.geometry = d.g; if (d.m && o.material !== d.m) o.material = d.m;
    if (d.im) { o.instanceMatrix.array.set(d.im); o.instanceMatrix.needsUpdate = true; o.count = d.n; }
    if (d.ic) { o.instanceColor.array.set(d.ic); o.instanceColor.needsUpdate = true; }
    if (d.li) { o.intensity = d.li.i; if (d.li.c) o.color.copy(d.li.c); }
    if (d.yay) { const g = o.geometry; g.attributes.position.array.set(d.yay[0]); g.attributes.normal.array.set(d.yay[1]); g.attributes.position.needsUpdate = g.attributes.normal.needsUpdate = true; }
  }
  for (const { mz, d, u } of malzDurum) {
    for (const [k, v] of Object.entries(d)) { if (v?.copy && mz[k]?.copy) mz[k].copy(v); else mz[k] = v; }
    for (const [k, v] of Object.entries(u)) { const un = mz.uniforms[k]; if (v?.copy && un.value?.copy) un.value.copy(v); else un.value = v; }
  }
  kok.updateMatrixWorld(true);
  return hareketli;
}

/** Görünür üçgen sayısı (InstancedMesh × örnek; kesit kapakları ve görünmezler hariç). */
export function ucgenSay(o) {
  let n = 0;
  o.traverseVisible?.((c) => {
    if (!c.isMesh || c.userData.kesitKapagi) return;
    const g = c.geometry, t = g.index ? g.index.count / 3 : g.attributes.position.count / 3;
    n += t * (c.isInstancedMesh ? c.count : 1);
  });
  return Math.round(n);
}

/* ── geometri birleştirme (indekssiz; konum, normal, uv) ── */
export function birlestir(THREE, geos) {
  const parca = geos.map(g => (g.index ? g.toNonIndexed() : g));
  const top = parca.reduce((a, g) => a + g.attributes.position.count, 0);
  const pos = new Float32Array(top * 3), nor = new Float32Array(top * 3), uv = new Float32Array(top * 2);
  let o = 0;
  for (const g of parca) {
    if (!g.attributes.normal) g.computeVertexNormals();
    const c = g.attributes.position.count;
    pos.set(g.attributes.position.array, o * 3); nor.set(g.attributes.normal.array, o * 3);
    if (g.attributes.uv) uv.set(g.attributes.uv.array, o * 2);
    o += c;
  }
  const b = new THREE.BufferGeometry();
  b.setAttribute('position', new THREE.BufferAttribute(pos, 3)); b.setAttribute('normal', new THREE.BufferAttribute(nor, 3)); b.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
  return b;
}

/* ── bağlantı elemanları ── */
/** Cıvata başı + pul (eksen +Y, oturma yüzü y = 0). tur: 'oniki' (havacılık 12 köşe başı) | 'altigen'. */
export function civataGeo(THREE, d, { tur = 'oniki', pul = true, uc = 0.5 } = {}) {
  const k = 0.62 * d, s = 1.5 * d, e = s / (2 * Math.cos(Math.PI / (tur === 'oniki' ? 12 : 6)));
  const pH = pul ? 0.16 * d : 0, pR = 1.05 * d;
  const bas = donelGeo(THREE, [[0, pH], [e, pH], [e, pH + k * 0.82, 0], [e * 0.86, pH + k], [0, pH + k]], { seg: tur === 'oniki' ? 12 : 6, duz: true });
  const parcalar = [bas];
  if (pul) parcalar.push(donelGeo(THREE, [[0.55 * d, 0], [pR, 0], [pR, pH * 0.7, 0], [pR * 0.94, pH], [0.55 * d, pH]], { seg: 20 }));
  if (uc > 0) parcalar.push(donelGeo(THREE, [[0, -0.02 * d], [0.42 * d, -0.02 * d], [0.42 * d, -uc * d + 0.08 * d, 0], [0.34 * d, -uc * d], [0, -uc * d]], { seg: 10 }));
  return birlestir(THREE, parcalar);
}
/** Altıgen somun (eksen +Y), iki yüzü pahlı. */
export function somunGeo(THREE, s, h, delik = 0) {
  const e = s / (2 * Math.cos(Math.PI / 6));
  return donelGeo(THREE, [[delik, 0], [e * 0.88, 0], [e, h * 0.16, 0], [e, h * 0.84, 0], [e * 0.88, h], [delik, h]], { seg: 6, duz: true });
}
/** Daire üstünde konumlar: eksen 'y' | 'x', yarıçap r, n adet, eksen boyunca konum a, faz (rad). n: yüzey normali (baş yönü). */
export function daireKonum(r, n, a = 0, { eksen = 'y', faz = 0, yon = 1 } = {}) {
  const out = [];
  for (let i = 0; i < n; i++) {
    const f = faz + i / n * TAM, c = Math.cos(f) * r, s = Math.sin(f) * r;
    out.push(eksen === 'x' ? { p: [a, s, c], n: [yon, 0, 0] } : eksen === 'z' ? { p: [c, s, a], n: [0, 0, yon] } : { p: [s, a, c], n: [0, yon, 0] });
  }
  return out;
}
/** Konum listesine cıvata dizisi (InstancedMesh). Ayrıntı 'orta' ise null döner (montajda cıvata çizilmez). */
export function civatalar(K, konumlar, d, ad = 'paslanmaz', secenek = {}) {
  if (K.D || (!K.Y && !secenek.her)) return null;   // düşük ayrıntıda hiç cıvata yok
  const { THREE } = K, geo = civataGeo(THREE, d, secenek), me = K.ornekli(geo, ad, konumlar.length);
  const q = new THREE.Quaternion(), m4 = new THREE.Matrix4(), Yv = new THREE.Vector3(0, 1, 0), sc = new THREE.Vector3(1, 1, 1);
  konumlar.forEach((k, i) => { q.setFromUnitVectors(Yv, new THREE.Vector3(...k.n).normalize()); m4.compose(new THREE.Vector3(...k.p), q, sc); me.setMatrixAt(i, m4); });
  me.instanceMatrix.needsUpdate = true; me.computeBoundingSphere();
  return me;
}

/** Kaynak dikişi: Y ekseni çevresinde r yarıçaplı halka, dalgalı (ayrıntı 'yuksek'te sık dalga). */
export function kaynakGeo(THREE, r, kalin, { seg = 96, dalga = 60 } = {}) {
  const g = new THREE.TorusGeometry(r, kalin, 8, seg); g.rotateX(Math.PI / 2);
  const p = g.attributes.position, v = new THREE.Vector3();
  for (let i = 0; i < p.count; i++) {
    v.fromBufferAttribute(p, i); const f = Math.atan2(v.z, v.x), rr = Math.hypot(v.x, v.z);
    const cx = Math.cos(f) * r, cz = Math.sin(f) * r, w = 1 + 0.16 * Math.pow(0.5 + 0.5 * Math.sin(f * dalga), 3);
    p.setXYZ(i, cx + (v.x - cx) * w, v.y * w * 0.75, cz + (v.z - cz) * w); void rr;
  }
  g.computeVertexNormals(); return g;
}
/** O-halka (Y ekseni çevresinde). */
export const oHalkaGeo = (THREE, r, t) => { const g = new THREE.TorusGeometry(r, t, 10, 56); g.rotateX(Math.PI / 2); return g; };

/* ── helisel yay: köşeleri yerinde güncellenebilir (sıkışma) ── */
export function yayGeo(THREE, { R, tel, tur = 7, boy, radyal = 8, turBasina = 20, olu = 0.85 } = {}) {
  const N = Math.round(tur * turBasina), pos = new Float32Array((N + 1) * (radyal + 1) * 3), nor = new Float32Array(pos.length), idx = [];
  for (let i = 0; i < N; i++) for (let j = 0; j < radyal; j++) { const a = i * (radyal + 1) + j, b = a + radyal + 1; idx.push(a, b, a + 1, a + 1, b, b + 1); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.BufferAttribute(nor, 3)); g.setIndex(idx);
  /* uç turları kapalı (ölü tur): eğim tel çapı; aradaki etkin turlar kalan boyu paylaşır */
  g.userData.boyAyarla = (L) => {
    const etkin = tur - 2 * olu, h0 = tel * 1.02, hEt = Math.max(tel * 1.05, (L - 2 * olu * h0 - tel) / etkin);
    for (let i = 0; i <= N; i++) {
      const u = i / N * tur, th = u * TAM;
      const y = tel / 2 + (u < olu ? u * h0 : u > tur - olu ? olu * h0 + etkin * hEt + (u - tur + olu) * h0 : olu * h0 + (u - olu) * hEt);
      const cx = Math.cos(th) * R, cz = Math.sin(th) * R;
      for (let j = 0; j <= radyal; j++) {
        const f = j / radyal * TAM, nx = Math.cos(f) * Math.cos(th), ny = Math.sin(f), nz = Math.cos(f) * Math.sin(th), k = (i * (radyal + 1) + j) * 3;
        pos[k] = cx + nx * tel / 2; pos[k + 1] = y + ny * tel / 2; pos[k + 2] = cz + nz * tel / 2; nor[k] = nx; nor[k + 1] = ny; nor[k + 2] = nz;
      }
    }
    g.attributes.position.needsUpdate = true; g.attributes.normal.needsUpdate = true; g.computeBoundingSphere();
  };
  g.userData.boyAyarla(boy);
  return g;
}

/* ── akış çizgisi: eğri boyunca akan, akışkan renginde örnekli çizgicikler ── */
export function akisCizgisi(K, noktalar, { n = 60, renk = AKIS_RENK.lox, kalin = 0.004, uzun = 0.03, parlak = 1, kes = true } = {}) {
  const { THREE } = K;
  const egri = typeof noktalar.getPointAt === "function" ? noktalar : new THREE.CatmullRomCurve3(noktalar.map(p => new THREE.Vector3(...p)), false, 'catmullrom', 0.1);
  const L = egri.getLength(), LUT = 256, P = [], T = [];
  for (let i = 0; i <= LUT; i++) { P.push(egri.getPointAt(i / LUT)); T.push(egri.getTangentAt(i / LUT)); }
  const geo = new THREE.SphereGeometry(1, 8, 6); geo.scale(kalin, uzun / 2, kalin);
  const c = new THREE.Color(renk).multiplyScalar(parlak);
  const mz = new THREE.MeshBasicMaterial({ color: c, toneMapped: true });
  const me = new THREE.InstancedMesh(geo, mz, n); me.frustumCulled = false; me.castShadow = false; me.receiveShadow = false;
  const q = new THREE.Quaternion(), m4 = new THREE.Matrix4(), Yv = new THREE.Vector3(0, 1, 0), s = new THREE.Vector3(), p = new THREE.Vector3();
  me.userData.ayarla = ({ t = 0, hiz = 0.3, yogun = 1, uzama = 1 } = {}) => {
    for (let i = 0; i < n; i++) {
      const on = i / n < yogun && hiz > 1e-6;
      let u = ((i * 0.6180339887) % 1 + hiz * t / L) % 1; if (u < 0) u += 1;
      const f = u * LUT, a = Math.floor(f), b = Math.min(LUT, a + 1), w = f - a;
      p.copy(P[a]).lerp(P[b], w); q.setFromUnitVectors(Yv, T[a]);
      const k = on ? 1 : 0; s.set(k, k * uzama, k);
      m4.compose(p, q, s); me.setMatrixAt(i, m4);
    }
    me.instanceMatrix.needsUpdate = true;
  };
  me.userData.egri = egri; me.userData.uzunluk = L; me.userData.akis = true; if (kes && K.kesKayit) K.kesKayit(me);
  me.userData.ayarla({ t: 0, hiz: 0 });
  return me;
}

/* ── elektrik konnektörü (MIL-DTL-38999 sınıfı görünüm): kare flanş, kabuk, tırtıllı bağlama somunu, arka kabuk, kablo ── */
export function konnektor(K, { r = 0.012, kablo = null } = {}) {
  const { THREE } = K, g = new THREE.Group();
  const f = K.mesh(pahliKutuGeo(r * 2.7, r * 0.28, r * 2.7, r * 0.12), 'zeytin'); f.position.y = r * 0.14; g.add(f);
  g.add(K.mesh(donelGeo(THREE, [[0, 0.28 * r], [r * 0.95, 0.28 * r], [r * 0.95, 1.1 * r, 0], [0, 1.1 * r]], { seg: 32 }), 'zeytin'));
  /* bağlama somunu: 30 köşeli düz gölgeli tırtıl */
  g.add(K.mesh(donelGeo(THREE, [[r * 0.9, 1.0 * r], [r * 1.18, 1.0 * r], [r * 1.24, 1.12 * r, 0], [r * 1.24, 1.9 * r, 0], [r * 1.18, 2.0 * r], [r * 0.9, 2.0 * r]], { seg: K.Y ? 30 : 12, duz: true }), 'zeytin'));
  g.add(K.mesh(donelGeo(THREE, [[0, 1.9 * r], [r * 0.95, 1.9 * r], [r * 0.95, 2.4 * r, 0.1 * r], [r * 0.62, 3.3 * r, 0.2 * r], [r * 0.5, 3.9 * r], [0, 3.9 * r]], { seg: 24 }), 'siyahAnot'));
  if (K.Y) {
    const vida = K.ornekli(cylGeoY(r * 0.13, r * 0.13, r * 0.08, 8), 'paslanmaz', 4), m4 = new THREE.Matrix4();
    [[1, 1], [1, -1], [-1, 1], [-1, -1]].forEach(([a, b], i) => { m4.makeTranslation(a * r * 1.05, r * 0.32, b * r * 1.05); vida.setMatrixAt(i, m4); });
    g.add(vida);
  }
  const yol = kablo ?? [[0, 3.8 * r, 0], [0, 5.5 * r, 0], [r * 2, 7 * r, 0], [r * 5, 7.5 * r, 0]];
  const egri = new THREE.CatmullRomCurve3(yol.map(p => new THREE.Vector3(...p)));
  g.add(K.mesh(new THREE.TubeGeometry(egri, 32, r * 0.42, 10, false), 'kaucuk', { kes: false }));
  return g;
}

/* yan rakor: gövde yüzünden dışarı (X ekseni), altıgen + dişli uç + B-somunu; s = ±1 yön */
export function yanRakor(K, D, s, y, uzun = 1.0) {
  const { THREE } = K, g = new THREE.Group(), a = 0.28 * D;
  const p = [[a, 0], [0.5 * D, 0, 0], [0.5 * D, 0.32 * D, 0], [0.44 * D, 0.36 * D]];
  for (let i = 0; i < (K.Y ? 9 : 0); i++) p.push([0.4 * D + (i % 2 ? 0.035 * D : 0), 0.4 * D + i * 0.035 * D, -1]);
  p.push([0.4 * D, uzun * D, 0], [a, uzun * D]);
  g.add(K.mesh(donelGeo(THREE, p, { seg: K.s(40) }), 'paslanmaz'));
  const hex = K.mesh(somunGeo(THREE, 0.95 * D, 0.26 * D, a), 'paslanmaz'); hex.position.y = 0.04 * D; g.add(hex);
  const b = K.mesh(somunGeo(THREE, 0.9 * D, 0.3 * D, 0.42 * D), 'maviAnot'); b.position.y = (uzun - 0.3) * D; g.add(b);
  g.rotation.z = -s * Math.PI / 2; g.position.y = y;   // +Y → ±X
  return g;
}

/** Emniyet teli: iki ince telin bükümü (iki cıvata başı arası). a, b: uç noktaları. */
export function emniyetTeli(K, a, b, { r = 0.0006, sarim = 9, sehim = 0.15 } = {}) {
  const { THREE } = K, A = new THREE.Vector3(...a), B = new THREE.Vector3(...b), d = B.clone().sub(A), L = d.length();
  const yan = new THREE.Vector3(0, 1, 0).cross(d).normalize(); if (yan.lengthSq() < 0.5) yan.set(1, 0, 0);
  const ust = d.clone().cross(yan).normalize();
  const g = new THREE.Group();
  for (const faz of [0, Math.PI]) {
    const pts = [];
    for (let i = 0; i <= 64; i++) {
      const u = i / 64, th = faz + u * sarim * TAM, sag = Math.sin(Math.PI * u) * L * sehim * 0.2;
      pts.push(A.clone().addScaledVector(d, u).addScaledVector(yan, Math.cos(th) * r * 1.1).addScaledVector(ust, Math.sin(th) * r * 1.1 - sag));
    }
    g.add(K.mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 96, r, 5, false), 'paslanmaz', { golge: false }));
  }
  return g;
}

/** Boru (hat) bir nokta listesi boyunca; uçlarda kaynak dikişi isteğe bağlı. */
/* çift yüzlü malzeme kopyası: aynı taban malzemeden BİR kopya (boru başına kopya, birleştirmeyi ve çizim çağrısını bölüyordu) */
const CIFT_YUZ = new WeakMap();
function ciftYuz(mz) { if (!CIFT_YUZ.has(mz)) { const c = mz.clone(); c.side = mz.side === 0 ? 2 : mz.side; CIFT_YUZ.set(mz, c); } return CIFT_YUZ.get(mz); }
export function boru(K, noktalar, r, ad = 'paslanmaz', { kes = true, gerilim = 0.06, radyal = 20 } = {}) {
  const { THREE } = K;
  const egri = new THREE.CatmullRomCurve3(noktalar.map(p => new THREE.Vector3(...p)), false, 'catmullrom', gerilim);
  const n = Math.max(24, Math.round(egri.getLength() / r * 1.2));
  const me = K.mesh(new THREE.TubeGeometry(egri, n, r, K.Y ? radyal : 12, false), ad, { kes });
  /* tek yüzeyli tüp: kesitte iç yüzü metal olarak görünsün (kapak taraması yok), içteki akış okunur */
  if (kes) { if (!K.D) me.material = ciftYuz(me.material); me.userData.kapaksiz = true; K.kesKayit(me); }   // düşük ayrıntı: iç yüz gerekmez
  me.userData.egri = egri; return me;
}
/** İki noktayı birleştiren düz silindir (eksen a→b). */
export function cubuk(K, a, b, r, ad = 'paslanmaz', o = {}) {
  const { THREE } = K, A = new THREE.Vector3(...a), B = new THREE.Vector3(...b), d = B.clone().sub(A);
  const me = K.mesh(cylGeoY(r, r, d.length(), o.seg ?? 16), ad, o);
  me.position.copy(A).addScaledVector(d, 0.5); me.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), d.normalize());
  return me;
}

/** Düz dişli (ExtrudeGeometry), eksen +Y, kalınlık h. */
export function disliGeo(THREE, { r, dis = 16, h, delik = 0 }) {
  const s = new THREE.Shape(), m = r * 0.12, N = dis * 4;
  for (let i = 0; i <= N; i++) {
    const a = i / N * TAM, faz = (i % 4), rr = faz === 0 || faz === 3 ? r - m : r + m * 0.6;
    const x = Math.cos(a) * rr, y = Math.sin(a) * rr; if (i === 0) s.moveTo(x, y); else s.lineTo(x, y);
  }
  if (delik > 0) { const h2 = new THREE.Path(); h2.absarc(0, 0, delik, 0, TAM, true); s.holes.push(h2); }
  const g = new THREE.ExtrudeGeometry(s, { depth: h, bevelEnabled: true, bevelThickness: h * 0.08, bevelSize: m * 0.25, bevelSegments: 1, curveSegments: 4 });
  g.rotateX(-Math.PI / 2); g.translate(0, -h / 2, 0); g.computeVertexNormals();
  return g;
}

/** Basınç göstergesi (Bourdon): kasa, kadran, cam, ibre. Yön +Z (kadran +Z'ye bakar). ayarla(oran 0..1). */
export function gosterge(K, { r = 0.03, ust = null, birim = 'MPa', kirmizi = 0.82 } = {}) {
  const { THREE } = K, g = new THREE.Group();
  const kasa = K.mesh(donelGeo(THREE, [[0, -0.5 * r], [r, -0.5 * r], [r * 1.05, -0.4 * r, 0], [r * 1.05, 0.12 * r, 0.03 * r], [r * 0.9, 0.16 * r], [r * 0.9, 0.05 * r], [0, 0.05 * r]], { seg: 40, eksen: 'z' }), 'paslanmaz', { kes: false });
  g.add(kasa);
  const kadranM = ust ? new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 0.6, map: kadranDokusu(THREE, { ust, birim, kirmizi }) }) : K.m('kadran', false);
  const kadran = new THREE.Mesh(new THREE.CircleGeometry(r * 0.9, 48), kadranM); kadran.position.z = 0.06 * r; g.add(kadran);
  const ibre = new THREE.Group(); ibre.position.z = 0.08 * r;
  const ib = K.mesh(pahliKutuGeo(r * 0.05, r * 0.78, r * 0.02, r * 0.01), 'kirmizi', { kes: false, golge: false }); ib.position.y = r * 0.3; ibre.add(ib);
  ibre.add(K.mesh(cylGeoY(r * 0.08, r * 0.08, r * 0.03, 16).rotateX(Math.PI / 2), 'siyahAnot', { kes: false }));
  g.add(ibre);
  const cam = new THREE.Mesh(new THREE.CircleGeometry(r * 0.92, 48), K.m('cam', false)); cam.position.z = 0.14 * r; g.add(cam);
  /* kadran: sıfır sol altta (3B açı 225°), tam ölçek sağ altta, saat yönünde 270° (doku: tuval açısı 135° → 405°, y aşağı) */
  g.userData.ayarla = (oran) => { ibre.rotation.z = 0.75 * Math.PI - kelepce(oran, 0, 1) * 1.5 * Math.PI; };
  g.userData.ayarla(0);
  return g;
}

/* ── serbest katılar: işaretli hacimle yön düzeltme, değişken kesitli süpürme, kalınlaştırılmış kanat ── */
/** İndeksli geometrinin işaretli hacmi < 0 ise sarımı çevirir (normaller dışa). Normalleri yeniden hesaplar. */
export function yonDuzelt(geo) {
  const p = geo.attributes.position, ix = geo.index.array; let v = 0;
  for (let i = 0; i < ix.length; i += 3) {
    const a = ix[i], b = ix[i + 1], c = ix[i + 2];
    const ax = p.getX(a), ay = p.getY(a), az = p.getZ(a), bx = p.getX(b), by = p.getY(b), bz = p.getZ(b), cx = p.getX(c), cy = p.getY(c), cz = p.getZ(c);
    v += ax * (by * cz - bz * cy) - ay * (bx * cz - bz * cx) + az * (bx * cy - by * cx);
  }
  if (v < 0) for (let i = 0; i < ix.length; i += 3) { const t = ix[i + 1]; ix[i + 1] = ix[i + 2]; ix[i + 2] = t; }
  geo.computeVertexNormals();
  return geo;
}
/** Değişken yarıçaplı boru katısı (uçlar kapalı). merkezler: Vector3[], yaricap: number[], yukari: kesit düzleminin
 *  sabit 'yukarı' vektörü (yol bu vektöre dik olmalı). Kesit (yukari, T×yukari) düzleminde daire. */
export function supurGeo(THREE, merkezler, yaricap, { radyal = 24, yukari = [0, 1, 0], kapak = true } = {}) {
  const n = merkezler.length, U = new THREE.Vector3(...yukari).normalize(), pos = [], idx = [], T = new THREE.Vector3(), B = new THREE.Vector3();
  for (let i = 0; i < n; i++) {
    T.subVectors(merkezler[Math.min(n - 1, i + 1)], merkezler[Math.max(0, i - 1)]).normalize();
    B.crossVectors(T, U).normalize(); const N = new THREE.Vector3().crossVectors(B, T);
    for (let j = 0; j < radyal; j++) { const a = j / radyal * TAM, c = merkezler[i]; pos.push(c.x + (N.x * Math.cos(a) + B.x * Math.sin(a)) * yaricap[i], c.y + (N.y * Math.cos(a) + B.y * Math.sin(a)) * yaricap[i], c.z + (N.z * Math.cos(a) + B.z * Math.sin(a)) * yaricap[i]); }
  }
  for (let i = 0; i < n - 1; i++) for (let j = 0; j < radyal; j++) { const a = i * radyal + j, b = i * radyal + (j + 1) % radyal, c = a + radyal, d = b + radyal; idx.push(a, b, d, a, d, c); }
  if (kapak) for (const [i, s] of [[0, 1], [n - 1, -1]]) {
    const m = pos.length / 3; pos.push(merkezler[i].x, merkezler[i].y, merkezler[i].z);
    for (let j = 0; j < radyal; j++) { const a = i * radyal + j, b = i * radyal + (j + 1) % radyal; if (s > 0) idx.push(m, b, a); else idx.push(m, a, b); }
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setIndex(idx);
  return yonDuzelt(g);
}
/** Kalınlaştırılmış yüzey (kanat): orta(u, v) → { p: [x,y,z], d: [dx,dy,dz] } (d: kalınlık yönü, birim), kalin(u, v).
 *  u: akış boyu (hücum → firar), v: açıklık (göbek → uç). Dört kenar kapatılır; çıktı kapalı katı. */
export function kanatGeo(THREE, orta, { nu = 16, nv = 6, kalin = () => 0.002 } = {}) {
  const pos = [], idx = [], W = nu + 1, H = nv + 1, S = W * H;
  for (const s of [1, -1]) for (let j = 0; j <= nv; j++) for (let i = 0; i <= nu; i++) {
    const u = i / nu, v = j / nv, o = orta(u, v), k = kalin(u, v) / 2 * s;
    pos.push(o.p[0] + o.d[0] * k, o.p[1] + o.d[1] * k, o.p[2] + o.d[2] * k);
  }
  const q = (a, b, c, d) => idx.push(a, b, c, a, c, d);
  for (let j = 0; j < nv; j++) for (let i = 0; i < nu; i++) { const a = j * W + i; q(a, a + 1, a + W + 1, a + W); q(S + a, S + a + W, S + a + W + 1, S + a + 1); }
  for (let i = 0; i < nu; i++) { q(i, S + i, S + i + 1, i + 1); const t = nv * W + i; q(t, t + 1, S + t + 1, S + t); }
  for (let j = 0; j < nv; j++) { const a = j * W; q(a, a + W, S + a + W, S + a); const b = j * W + nu; q(b, S + b, S + b + W, b + W); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setIndex(idx);
  return yonDuzelt(g);
}

/* ══ borulama gerçekçiliği (2026-12-05): AN 37° rakor, kaynaklı ek, flanşlı bağlantı, kelepçe, braket, kablo demeti ══
 * Hepsi ÖLÇÜLÜ boru yarıçapı r'ye oranlıdır (GÖSTERİM: AN 818 / AN 819 B-somunlu 37° alev rakoru genel yapısı; ölçü tablosu
 * değil). Yerel eksen +Y; yerleştirme için yonlendir(grup, konum, yön) kullanılır. EKLEME: mevcut imzalar değişmedi. */
const _Yv = (THREE) => new THREE.Vector3(0, 1, 0);
/** Grubu p konumuna koyar, yerel +Y'yi yön vektörüne çevirir. */
export function yonlendir(THREE, grup, p, yon) {
  grup.position.set(...p);
  const d = new THREE.Vector3(...yon).normalize();
  grup.quaternion.setFromUnitVectors(_Yv(THREE), d);
  return grup;
}
/** Eğri üzerinde u (0..1) noktası ve teğeti: { p: [x,y,z], t: [x,y,z] }. */
export function egriNokta(THREE, egri, u) { const p = egri.getPointAt(u), t = egri.getTangentAt(u); return { p: p.toArray(), t: t.toArray() }; }

/** AN 37° alev rakoru (B-somunlu): erkek ağız gövdesi (altıgen + dişli boyun), 37° alevlenmiş boru ucu, manşon, mavi B-somunu,
 *  emniyet teli deliği. Yerel +Y: y = 0 erkek gövde oturma yüzü; boru +Y'de r yarıçapla devam eder (uzun · r'ye kadar). */
export function anRakor(K, r, { uzun = 9, somun = 'maviAnot' } = {}) {
  const { THREE } = K, g = new THREE.Group(), ic = r * 0.82, sg = K.s(24);
  /* erkek gövde: altıgen + dişli boyun + 37° konik yuva (iç) */
  const hex = K.mesh(somunGeo(THREE, 2.9 * r, 1.2 * r, ic), 'paslanmaz', { isim: 'AN erkek gövde' }); g.add(hex);
  const dis = []; const n = K.Y ? 7 : 1;
  for (let i = 0; i < n; i++) dis.push([1.3 * r + (i % 2 ? 0.07 * r : 0), (1.35 + i * 0.22) * r, -1]);
  g.add(K.mesh(donelGeo(THREE, [[ic, 1.2 * r], [1.27 * r, 1.2 * r, 0], ...dis, [1.3 * r, 3.0 * r, 0], [1.04 * r, 3.0 * r, 0], [ic, 2.9 * r]], { seg: sg }), 'paslanmaz'));
  /* boru: alevlenmiş uç (37°) erkek gövdenin konisine oturur, sonra düz */
  g.add(K.mesh(donelGeo(THREE, [[ic, 2.2 * r], [1.2 * r, 2.2 * r, 0], [1.05 * r, 3.4 * r, 0], [r, 3.7 * r, 0], [r, uzun * r, 0], [ic, uzun * r], [ic, 3.7 * r, 0]], { seg: sg }), 'paslanmaz', { isim: 'boru ucu' }));
  g.add(K.mesh(donelGeo(THREE, [[1.02 * r, 3.0 * r], [1.5 * r, 3.0 * r, 0.1 * r], [1.5 * r, 4.2 * r, 0.1 * r], [1.02 * r, 4.2 * r]], { seg: sg }), 'paslanmaz', { isim: 'manşon' }));
  /* B-somunu: altıgen, içi erkek dişe geçer; dış yüzünde emniyet teli delikleri */
  const bs = K.mesh(somunGeo(THREE, 3.2 * r, 3.2 * r, 1.12 * r), somun, { isim: 'B-somunu' }); bs.position.y = 1.2 * r; g.add(bs);
  g.add(K.mesh(donelGeo(THREE, [[1.02 * r, 4.4 * r], [1.9 * r, 4.4 * r, 0.1 * r], [1.9 * r, 4.7 * r, 0.1 * r], [1.02 * r, 4.7 * r]], { seg: sg }), somun, { isim: 'B-somunu yakası' }));
  g.userData.uc = uzun * r;
  return g;
}
/** Kaynaklı boru eki: dalgalı küt kaynak dikişi + ısıdan renk alan bant. Merkez p, boru yönü yon, boru yarıçapı r. */
export function kaynakliEk(K, p, yon, r) {
  const { THREE } = K, g = new THREE.Group();
  g.add(K.mesh(kaynakGeo(THREE, r * 1.02, r * 0.17, { seg: K.s(48), dalga: 36 }), 'paslanmaz', { isim: 'kaynak dikişi' }));
  g.add(K.mesh(donelGeo(THREE, [[r * 0.98, -r * 1.1], [r * 1.025, -r * 1.1, 0], [r * 1.025, r * 1.1, 0], [r * 0.98, r * 1.1]], { seg: K.s(32) }), 'inconel', { isim: 'ısı bandı' }));
  return yonlendir(THREE, g, p, yon);
}
/** Flanşlı bağlantı: iki flanş + conta (metal C-halka) + saplama/somun dizisi. Eksen +Y, merkez y = 0. r: boru yarıçapı. */
export function flansliBaglanti(K, r, { n = 6, kalin = 0.9 } = {}) {
  const { THREE } = K, g = new THREE.Group(), R = r * 2.9, t = r * kalin, rb = R * 0.78;
  for (const s of [-1, 1]) {
    g.add(K.mesh(donelGeo(THREE, [[r * 0.86, s * 0.1 * r], [R, s * 0.1 * r, 0.04 * r], [R, s * (0.1 * r + t), 0.04 * r], [r * 1.35, s * (0.1 * r + t), 0.1 * r], [r * 1.12, s * (0.1 * r + 2.4 * r), 0.3 * r], [r * 1.0, s * (0.1 * r + 3.6 * r)], [r * 0.86, s * (0.1 * r + 3.6 * r)]], { seg: K.s(40) }), 'paslanmaz', { isim: 'flanş' }));
  }
  g.add(K.mesh(donelGeo(THREE, [[r * 1.05, -0.1 * r], [r * 1.5, -0.1 * r, 0], [r * 1.5, 0.1 * r, 0], [r * 1.05, 0.1 * r]], { seg: K.s(40) }), 'inconel', { isim: 'conta' }));
  if (K.Y) {
    const kons = daireKonum(rb, n, 0, { faz: Math.PI / n });
    const sap = K.ornekli(cylGeoY(0.16 * r, 0.16 * r, 2 * t + 0.9 * r, 10), 'paslanmaz', n), som = K.ornekli(somunGeo(THREE, 0.5 * r, 0.34 * r), 'paslanmaz', 2 * n), m4 = new THREE.Matrix4();
    kons.forEach((k, i) => { m4.makeTranslation(k.p[0], 0, k.p[2]); sap.setMatrixAt(i, m4); m4.makeTranslation(k.p[0], 0.1 * r + t, k.p[2]); som.setMatrixAt(2 * i, m4); m4.makeTranslation(k.p[0], -0.1 * r - t - 0.34 * r, k.p[2]); som.setMatrixAt(2 * i + 1, m4); });
    g.add(sap, som);
  }
  g.userData.uc = 0.1 * r + 3.6 * r;
  return g;
}
/** Yastıklı boru kelepçesi (P-kelepçe): kauçuk yastık + metal kayış + kulak + cıvata. Eksen = boru yönü. */
export function boruKelepcesi(K, p, yon, r, { genis = 1.3 } = {}) {
  const { THREE } = K, g = new THREE.Group(), w = r * genis, sg = K.s(28);
  g.add(K.mesh(donelGeo(THREE, [[r * 0.995, -w / 2], [r * 1.3, -w / 2, 0.03 * r], [r * 1.3, w / 2, 0.03 * r], [r * 0.995, w / 2]], { seg: sg }), 'kaucuk', { isim: 'yastık' }));
  g.add(K.mesh(donelGeo(THREE, [[r * 1.3, -w / 2 - 0.1 * r], [r * 1.5, -w / 2 - 0.1 * r, 0.05 * r], [r * 1.5, w / 2 + 0.1 * r, 0.05 * r], [r * 1.3, w / 2 + 0.1 * r]], { seg: sg }), 'satenPaslanmaz', { isim: 'kayış' }));
  const ku = K.mesh(pahliKutuGeo(0.9 * r, w + 0.2 * r, 0.5 * r, 0.06 * r), 'satenPaslanmaz', { isim: 'kulak' }); ku.position.set(r * 1.7, 0, 0); g.add(ku);
  if (K.Y) { const cv = K.mesh(civataGeo(THREE, 0.32 * r, { tur: 'altigen', uc: 1.2 }), 'paslanmaz'); cv.rotation.z = -Math.PI / 2; cv.position.set(r * 2.2, 0, 0); g.add(cv); }
  return yonlendir(THREE, g, p, yon);
}
/** Destek braketi: tabana (a) vidalı plaka + dikme + kelepçe tutucusu (b) — a: taban noktası, b: boru noktası. */
export function destekBraketi(K, a, b, { kalin = 0.004, genis = 0.012 } = {}) {
  const { THREE } = K, g = new THREE.Group(), A = new THREE.Vector3(...a), B = new THREE.Vector3(...b), d = B.clone().sub(A), L = d.length();
  const dir = d.clone().normalize();
  const pl = K.mesh(pahliKutuGeo(genis * 1.6, kalin, genis * 1.6, kalin * 0.3), 'aluminyum', { isim: 'braket tabanı' }); pl.position.copy(A); pl.quaternion.setFromUnitVectors(_Yv(THREE), dir); g.add(pl);
  const dk = K.mesh(pahliKutuGeo(genis * 0.5, L, kalin * 1.4, kalin * 0.3), 'aluminyum', { isim: 'braket dikmesi' }); dk.position.copy(A).addScaledVector(d, 0.5); dk.quaternion.setFromUnitVectors(_Yv(THREE), dir); g.add(dk);
  if (K.Y) { const cv = civatalar(K, [{ p: [0, 0, 0], n: [0, 1, 0] }], genis * 0.22); if (cv) { const t = new THREE.Group(); t.add(cv); t.position.copy(A).addScaledVector(dir, kalin * 0.5); t.quaternion.copy(pl.quaternion); t.position.add(new THREE.Vector3(genis * 0.5, 0, 0).applyQuaternion(pl.quaternion)); g.add(t); } }
  return g;
}
/** Emniyet teli dizisi: [[a, b], ...] çiftleri tek geometride (çizim çağrısı 1). */
export function emniyetTeliDizisi(K, ciftler, { r = 0.0006, sarim = 9, sehim = 0.15 } = {}) {
  const { THREE } = K, geos = [];
  for (const [a, b] of ciftler) {
    const A = new THREE.Vector3(...a), B = new THREE.Vector3(...b), d = B.clone().sub(A), L = d.length();
    const yan = new THREE.Vector3(0, 1, 0).cross(d).normalize(); if (yan.lengthSq() < 0.5) yan.set(1, 0, 0);
    const ust = d.clone().cross(yan).normalize();
    for (const faz of [0, Math.PI]) {
      const pts = [];
      for (let i = 0; i <= 24; i++) { const u = i / 24, th = faz + u * sarim * TAM, sag = Math.sin(Math.PI * u) * L * sehim * 0.2; pts.push(A.clone().addScaledVector(d, u).addScaledVector(yan, Math.cos(th) * r * 1.1).addScaledVector(ust, Math.sin(th) * r * 1.1 - sag)); }
      geos.push(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 48, r, 4, false));
    }
  }
  if (!geos.length) return new THREE.Group();
  return K.mesh(birlestir(THREE, geos), 'paslanmaz', { golge: false, isim: 'emniyet telleri' });
}
/** Kablo demeti: noktalar boyunca N ince kablo (kaucuk kılıf) + örgülü kılıf bandı + kablo bağları. Tek ağ + örnekli bağlar. */
export function kabloDemeti(K, noktalar, { r = 0.002, n = 3, baglar = 5, ad = 'kaucuk' } = {}) {
  const { THREE } = K, g = new THREE.Group();
  const egri = new THREE.CatmullRomCurve3(noktalar.map(p => new THREE.Vector3(...p)), false, 'catmullrom', 0.25), L = egri.getLength();
  const seg = Math.max(16, Math.round(L / r / 3)), geos = [];
  const T = new THREE.Vector3(), N = new THREE.Vector3(), B = new THREE.Vector3(), up = new THREE.Vector3(0, 1, 0);
  for (let k = 0; k < n; k++) {
    const faz = k / n * TAM, pts = [];
    for (let i = 0; i <= seg; i++) {
      const u = i / seg, p = egri.getPointAt(u); T.copy(egri.getTangentAt(u));
      N.crossVectors(T, up); if (N.lengthSq() < 1e-6) N.set(1, 0, 0); N.normalize(); B.crossVectors(T, N);
      const th = faz + u * L / r * 0.12;
      pts.push(p.clone().addScaledVector(N, Math.cos(th) * r * 0.62 * (n > 1 ? 1 : 0)).addScaledVector(B, Math.sin(th) * r * 0.62 * (n > 1 ? 1 : 0)));
    }
    geos.push(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), seg, r * 0.58, K.Y ? 8 : 5, false));
  }
  const demet = K.mesh(birlestir(THREE, geos), ad, { isim: 'kablo demeti' }); demet.userData.kapaksiz = true; g.add(demet);
  if (K.Y && baglar > 0) {
    const bag = K.ornekli(donelGeo(THREE, [[r * 1.2, -r * 0.35], [r * 1.65, -r * 0.35], [r * 1.65, r * 0.35], [r * 1.2, r * 0.35]], { seg: 10 }), 'siyahAnot', baglar), q = new THREE.Quaternion(), m4 = new THREE.Matrix4(), s1 = new THREE.Vector3(1, 1, 1);
    for (let i = 0; i < baglar; i++) { const u = (i + 0.5) / baglar; q.setFromUnitVectors(_Yv(THREE), egri.getTangentAt(u)); m4.compose(egri.getPointAt(u), q, s1); bag.setMatrixAt(i, m4); }
    bag.instanceMatrix.needsUpdate = true; bag.computeBoundingSphere(); g.add(bag);
  }
  g.userData.egri = egri;
  return g;
}
/** Bir hat eğrisi boyunca donanım: aralıklı kelepçe, uçlarda isteğe bağlı kaynaklı ek halkası ve AN rakor. Döner: Group. */
export function hatDonatimi(K, egri, r, { kelepceAralik = 0.12, ilk = 0.15, kaynak = [], rakor = false } = {}) {
  const { THREE } = K, g = new THREE.Group(), L = egri.getLength();
  for (let s = ilk * L; s < L * 0.92; s += Math.max(kelepceAralik * L / 1, r * 8)) { const u = s / L, q = egriNokta(THREE, egri, u); g.add(boruKelepcesi(K, q.p, q.t, r)); if (kelepceAralik >= 1) break; }
  for (const u of kaynak) { const q = egriNokta(THREE, egri, u); g.add(kaynakliEk(K, q.p, q.t, r)); }
  if (rakor) for (const [u, s] of [[0.04, 1], [0.96, -1]]) { const q = egriNokta(THREE, egri, u), a = anRakor(K, r * 0.9, { uzun: 4 }); yonlendir(THREE, a, q.p, q.t.map(v => v * s)); g.add(a); }
  return g;
}
