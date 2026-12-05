/* malzeme.mjs — roket 3B sahnelerinin PBR malzemeleri ve kesitli dönel katı üreteci (2026-12-04).
 *
 * Malzemeler gerçek parçaların yüzeyinden seçildi (renk/pürüz değerleri görsel; fiziksel sabit değildir):
 *   inconel     Ni–Cr süperalaşım: lüle uzantısı, türbin manifoldu, sıcak gaz hatları (ısıl renk kayması alabilir)
 *   bakir       bakır alaşımı (GRCop / NARloy-Z) yanma odası iç gömleği: soğutma kanalları buraya açılır
 *   niyobyum    C-103 niyobyum radyatif lüle uzantısı: silisit kaplamalı mat koyu gri, sıcakta akkor
 *   karbon      karbon-karbon / karbon-fenolik: ablatif ya da radyatif uzantı, koyu, pürüzlü
 *   paslanmaz   300 serisi çelik: hatlar, flanşlar, vana gövdeleri
 *   aluminyum   2219 / Al-Li tank ve yapı: çıplak işlenmiş (izogrid) ya da astarlı
 *   titanyum    Ti-6Al-4V: COPV astarı, gimbal, bağlantı elemanı
 *   beyazBoya   dış yüzey boyası (tank dış yüzü), hafif vernik
 *   siyahBoya   ısıl kontrol boyası / ara kademe
 *   kopuk       püskürtme köpük yalıtımı (SOFI): turuncu, çok mat
 *   altinFolyo  MLI / ısıl kalkan altın kaplı kapton: kırışık normal, yüksek metallik
 *   kaucuk      conta, O-halka, esnek hat kılıfı
 *   kesit       kesit yüzü: kesilen her cidarın açığa çıkan yüzü (CAD geleneği: tek sıcak renk, tarama çizgili)
 *
 * three çağırandan verilir (tek kopya kuralı). Dokular CanvasTexture ile belirleyici (tohumlu) üretilir. */

const tohumlu = (seed) => { let a = seed >>> 0; return () => { a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; };

/** Fırçalanmış metal pürüz haritası: tek yönlü ince çizgiler (yatay = çevresel yön, dönel parçada u ekseni). */
export function fircaDokusu(THREE, { en = 512, boy = 512, tohum = 3, taban = 0.5, genlik = 0.22, tekrar = [4, 1] } = {}) {
  const c = document.createElement('canvas'); c.width = en; c.height = boy;
  const g = c.getContext('2d'), r = tohumlu(tohum);
  const v = Math.round(taban * 255); g.fillStyle = `rgb(${v},${v},${v})`; g.fillRect(0, 0, en, boy);
  for (let i = 0; i < boy * 3; i++) {
    const y = r() * boy, k = Math.round((taban + (r() - 0.5) * genlik * 2) * 255), a = 0.05 + r() * 0.18;
    g.fillStyle = `rgba(${k},${k},${k},${a})`; g.fillRect(0, y, en, 0.6 + r() * 1.4);
  }
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(...tekrar); t.anisotropy = 8;
  return t;
}

/** Kırışık folyo normal haritası (MLI): rastgele yönlü düzlemsel yüzeycikler. */
export function folyoNormal(THREE, { en = 256, tohum = 9 } = {}) {
  const c = document.createElement('canvas'); c.width = c.height = en;
  const g = c.getContext('2d'), r = tohumlu(tohum);
  g.fillStyle = 'rgb(128,128,255)'; g.fillRect(0, 0, en, en);
  for (let i = 0; i < 420; i++) {
    const x = r() * en, y = r() * en, s = 6 + r() * 26, nx = Math.round(128 + (r() - 0.5) * 150), ny = Math.round(128 + (r() - 0.5) * 150);
    g.fillStyle = `rgb(${nx},${ny},235)`; g.beginPath();
    g.moveTo(x, y); g.lineTo(x + s * (r() - 0.2), y + s * (r() - 0.5)); g.lineTo(x + s * (r() - 0.5), y + s * (r() + 0.2)); g.closePath(); g.fill();
  }
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(3, 3);
  return t;
}

/** Kesit yüzü tarama dokusu: 45° ince çizgi, CAD kesiti gibi. */
function taramaDokusu(THREE) {
  const c = document.createElement('canvas'); c.width = c.height = 64;
  const g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, 64, 64);
  g.strokeStyle = 'rgba(0,0,0,0.22)'; g.lineWidth = 3;
  for (let k = -64; k < 128; k += 16) { g.beginPath(); g.moveTo(k, 64); g.lineTo(k + 64, 0); g.stroke(); }
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

/**
 * Malzeme seti. Her çağrı yeni örnekler döndürür (sahne başına bir kez çağır; clippingPlanes vb. paylaşılmasın diye).
 * secenek.kesitRenk: kesit yüzünün rengi (varsayılan sıcak kiremit).
 */
export function malzemeler(THREE, { kesitRenk = 0xc0563a } = {}) {
  const firca = fircaDokusu(THREE, { tohum: 3 }), fircaInce = fircaDokusu(THREE, { tohum: 5, taban: 0.42, genlik: 0.12, tekrar: [8, 1] });
  const P = (o) => new THREE.MeshPhysicalMaterial({ side: THREE.FrontSide, ...o });
  const S = (o) => new THREE.MeshStandardMaterial({ side: THREE.FrontSide, ...o });
  const tarama = taramaDokusu(THREE); tarama.repeat.set(6, 6);
  return {
    inconel: P({ color: 0xb9b2a8, metalness: 1, roughness: 0.38, roughnessMap: firca }),
    bakir: P({ color: 0xd08a5c, metalness: 1, roughness: 0.3, roughnessMap: fircaInce }),
    niyobyum: P({ color: 0x5c6068, metalness: 0.75, roughness: 0.55 }),
    karbon: S({ color: 0x1e1f22, metalness: 0.15, roughness: 0.78 }),
    paslanmaz: P({ color: 0xc9ccd1, metalness: 1, roughness: 0.26, roughnessMap: fircaInce }),
    aluminyum: P({ color: 0xc4c8ce, metalness: 1, roughness: 0.42, roughnessMap: firca }),
    titanyum: P({ color: 0x9a9690, metalness: 1, roughness: 0.4 }),
    beyazBoya: P({ color: 0xe9e9e6, metalness: 0, roughness: 0.5, clearcoat: 0.35, clearcoatRoughness: 0.35 }),
    siyahBoya: P({ color: 0x17181b, metalness: 0, roughness: 0.55, clearcoat: 0.2, clearcoatRoughness: 0.5 }),
    kopuk: S({ color: 0xc8682a, metalness: 0, roughness: 0.92 }),
    altinFolyo: P({ color: 0xe2b04a, metalness: 1, roughness: 0.22, normalMap: folyoNormal(THREE), normalScale: new THREE.Vector2(0.7, 0.7) }),
    kaucuk: S({ color: 0x141416, metalness: 0, roughness: 0.85 }),
    kesit: S({ color: kesitRenk, metalness: 0.1, roughness: 0.6, map: tarama, side: THREE.DoubleSide }),
    /* sıvılar ve gazlar: yarı saydam, derinlik yazmaz (içerideki akış görünsün) */
    lox: P({ color: 0x7fc3ff, metalness: 0, roughness: 0.08, transmission: 0.0, transparent: true, opacity: 0.55, depthWrite: false }),
    rp1: P({ color: 0xe8c66a, metalness: 0, roughness: 0.1, transparent: true, opacity: 0.55, depthWrite: false }),
    lh2: P({ color: 0xd8f0ff, metalness: 0, roughness: 0.05, transparent: true, opacity: 0.35, depthWrite: false }),
    ch4: P({ color: 0xa8e6c2, metalness: 0, roughness: 0.08, transparent: true, opacity: 0.5, depthWrite: false }),
    helyum: P({ color: 0xc9b8f0, metalness: 0, roughness: 0.1, transparent: true, opacity: 0.35, depthWrite: false }),
  };
}

/**
 * Isıl renk kayması (temper renkleri + akkor): malzemeye dünya-Y'ye bağlı sıcaklık profili ekler.
 * profil: [[y, T_K], ...] artan y. Akkor ışıma blackbody yaklaşık rengiyle emisive eklenir (T > 800 K görünür).
 * Döner: uniforms (uZaman vb. yok; profil sabit) — material.onBeforeCompile ile yamalar.
 */
export function isilRenk(THREE, malz, profil, { guc = 1, yerel = false } = {}) {   // yerel: profil y'si nesne koordinatında (ölçeklenen/taşınan motorlarda kaymaz)
  const N = 8, ys = new Float32Array(N), ts = new Float32Array(N);
  for (let i = 0; i < N; i++) { const p = profil[Math.min(i, profil.length - 1)]; ys[i] = p[0]; ts[i] = p[1]; }
  const u = { uIsY: { value: ys }, uIsT: { value: ts }, uIsN: { value: Math.min(N, profil.length) }, uIsGuc: { value: guc } };
  malz.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, u);
    sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nvarying vec3 vIsDunya;')
      .replace('#include <worldpos_vertex>', '#include <worldpos_vertex>\nvIsDunya = ' + (yerel ? 'transformed;' : '(modelMatrix * vec4(transformed, 1.0)).xyz;'));
    sh.fragmentShader = sh.fragmentShader.replace('#include <common>', `#include <common>
      varying vec3 vIsDunya; uniform float uIsY[${N}]; uniform float uIsT[${N}]; uniform int uIsN; uniform float uIsGuc;
      float isT(float y){ float T = uIsT[0]; for (int i = 1; i < ${N}; i++){ if (i >= uIsN) break; if (y >= uIsY[i-1]) T = mix(uIsT[i-1], uIsT[i], clamp((y - uIsY[i-1]) / max(1e-5, uIsY[i] - uIsY[i-1]), 0.0, 1.0)); } return T; }
      vec3 karaCisim(float T){ float t = clamp((T - 800.0) / 2200.0, 0.0, 1.0); return mix(vec3(1.0, 0.12, 0.02), mix(vec3(1.0, 0.45, 0.1), vec3(1.0, 0.86, 0.62), smoothstep(0.4, 1.0, t)), smoothstep(0.0, 0.5, t)); }
      vec3 temper(float T){ float t = clamp((T - 450.0) / 350.0, 0.0, 1.0); return mix(vec3(1.0), mix(vec3(1.0, 0.86, 0.55), vec3(0.55, 0.45, 0.85), smoothstep(0.35, 1.0, t)), smoothstep(0.0, 0.35, t) * 0.6); }`)
      .replace('#include <color_fragment>', '#include <color_fragment>\n float isTd = isT(vIsDunya.y); diffuseColor.rgb *= temper(isTd);')
      .replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\n totalEmissiveRadiance += karaCisim(isTd) * pow(clamp((isTd - 800.0) / 2200.0, 0.0, 1.0), 2.2) * 6.0 * uIsGuc;');
  };
  malz.customProgramCacheKey = () => 'isilRenk' + N + (yerel ? 'y' : 'd');
  malz.needsUpdate = true;
  return u;
}

/**
 * KALIN CİDARLI DÖNEL KATI, KESİTLİ. Eksen +Y; profil noktaları [y, r] (y artan ya da azalan, sıra korunur).
 * ic: iç yüzey profili [[y, r]], kalinlik: sayı (m, normal yönde) ya da dis: [[y, r]] (aynı uzunlukta).
 * aci: açılan dilim (radyan). 2π → tam katı; < 2π → φ ∈ [bas, bas + aci] kalır ve iki kesit yüzü (kesit malzemesi) kapanır.
 * Döner: THREE.Group { dis, ic, kesitler[], uclar[] } — her biri ayrı Mesh, gölge açık.
 * Kesit yüzü: profilin iç ve dış eğrisi arasındaki şerit (ShapeGeometry değil: profil kendini kesebilir; üçgen şerit).
 */
export function kalinDuvarDonel(THREE, { ic, kalinlik = 0.01, dis = null, aci = Math.PI * 2, bas = 0, seg = 96, malz, kesitMalz, icMalz = null, ucKapat = true }) {
  const n = ic.length;
  const disP = dis ?? normaldenOtele(ic, kalinlik);
  const tam = aci >= Math.PI * 2 - 1e-6;
  const grup = new THREE.Group();
  const dSeg = Math.max(8, Math.round(seg * aci / (Math.PI * 2)));
  const lathe = (pts) => new THREE.LatheGeometry(pts.map(([y, r]) => new THREE.Vector2(Math.max(1e-5, r), y)), dSeg, bas, aci);
  /* LatheGeometry normalleri profil yönüne göre içe/dışa döner: dış yüzün normali dışa baksın diye profil yönünü sınarız */
  const disGeo = lathe(disP), icGeo = lathe(ic);
  const dMesh = new THREE.Mesh(disGeo, malz); const iMesh = new THREE.Mesh(icGeo, icMalz ?? malz);
  yonDuzelt(disGeo, disP, +1); yonDuzelt(icGeo, ic, -1);
  for (const m of [dMesh, iMesh]) { m.castShadow = true; m.receiveShadow = true; grup.add(m); }
  grup.userData.dis = dMesh; grup.userData.ic = iMesh; grup.userData.kesitler = []; grup.userData.uclar = [];
  const serit = (A, B, phi, mz) => {   // A, B: [y, r] dizileri; φ düzleminde şerit
    const p = [], idx = [], c = Math.cos(phi), s = Math.sin(phi);
    for (let i = 0; i < A.length; i++) { p.push(A[i][1] * s, A[i][0], A[i][1] * c, B[i][1] * s, B[i][0], B[i][1] * c); }
    for (let i = 0; i < A.length - 1; i++) { const a = 2 * i; idx.push(a, a + 1, a + 2, a + 1, a + 3, a + 2); }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setIndex(idx);
    /* tarama dokusu için düzlem içi uv: (r, y) */
    const uv = []; for (let i = 0; i < A.length; i++) uv.push(A[i][1] * 4, A[i][0] * 4, B[i][1] * 4, B[i][0] * 4);
    g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.computeVertexNormals();
    const m = new THREE.Mesh(g, mz); m.castShadow = true; m.receiveShadow = true; return m;
  };
  if (!tam && kesitMalz) {
    for (const phi of [bas, bas + aci]) { const k = serit(ic, disP, phi, kesitMalz); grup.add(k); grup.userData.kesitler.push(k); }
  }
  if (ucKapat) {   // iki uçta iç–dış arası halka (dilim)
    for (const i of [0, n - 1]) {
      const g = new THREE.RingGeometry(Math.min(ic[i][1], disP[i][1]), Math.max(ic[i][1], disP[i][1]), dSeg, 1, bas + Math.PI / 2, aci);
      /* RingGeometry XY düzleminde ve θ'yı +X'ten ölçer; Lathe φ'yi +Z'den x = r sin φ ile ölçer → X ekseninde −90° çevir, Y'ye taşı */
      const m = new THREE.Mesh(g, kesitMalz ?? malz);
      m.rotation.x = i === 0 ? Math.PI / 2 : -Math.PI / 2; m.rotation.z = 0;
      m.position.y = (ic[i][0] + disP[i][0]) / 2; m.castShadow = true;
      ringHizala(m, bas, aci, i === 0);
      grup.add(m); grup.userData.uclar.push(m);
    }
  }
  return grup;
}

/* Halka dilimini Lathe açı tanımına getir: Lathe noktası (r sin φ, y, r cos φ). Ring noktası (r cos θ, r sin θ, 0).
   rotation.x = +90° ile (x, y, 0) → (x, 0, y)… yerine geometriyi doğrudan yeniden yazarız: en güvenlisi. */
function ringHizala(m, bas, aci, alt) {
  const g = m.geometry, p = g.attributes.position;
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i), y = p.getY(i), r = Math.hypot(x, y), th = Math.atan2(y, x) - Math.PI / 2;   // θ − 90° = φ
    p.setXYZ(i, r * Math.sin(th), 0, r * Math.cos(th));
  }
  p.needsUpdate = true; m.rotation.set(0, 0, 0);
  const nrm = g.attributes.normal; for (let i = 0; i < nrm.count; i++) nrm.setXYZ(i, 0, alt ? -1 : 1, 0); nrm.needsUpdate = true;
  /* alt uçta yüz aşağı baksın: üçgen sarımını ters çevir */
  if (alt && g.index) { const a = g.index.array; for (let i = 0; i < a.length; i += 3) { const t = a[i]; a[i] = a[i + 2]; a[i + 2] = t; } g.index.needsUpdate = true; }
}

/* Lathe yüzünün normalleri istenen tarafa (dış +1 / iç −1, eksenden uzağa göre) baksın. Ters ise üçgen sarımı ve normal çevrilir. */
function yonDuzelt(geo, pts, isaret) {
  const p = geo.attributes.position, nrm = geo.attributes.normal;
  /* ortadaki bir köşede normal · radyal yön */
  const i = Math.floor(p.count / 2), x = p.getX(i), z = p.getZ(i), rr = Math.hypot(x, z) || 1;
  const d = (nrm.getX(i) * x + nrm.getZ(i) * z) / rr;
  if (Math.sign(d || 1) === isaret) return;
  const a = geo.index.array; for (let k = 0; k < a.length; k += 3) { const t = a[k]; a[k] = a[k + 2]; a[k + 2] = t; }
  geo.index.needsUpdate = true;
  for (let k = 0; k < nrm.count; k++) nrm.setXYZ(k, -nrm.getX(k), -nrm.getY(k), -nrm.getZ(k));
  nrm.needsUpdate = true;
}

/** Profil eğrisini (y, r düzleminde) dışa doğru normal yönünde t kadar ötele. */
export function normaldenOtele(pts, t) {
  return pts.map((p, i) => {
    const a = pts[Math.max(0, i - 1)], b = pts[Math.min(pts.length - 1, i + 1)];
    let dy = b[0] - a[0], dr = b[1] - a[1]; const L = Math.hypot(dy, dr) || 1; dy /= L; dr /= L;
    /* teğet (dy, dr); dışa normal (−dr, dy) ya da (dr, −dy): r bileşeni pozitif olan seçilir */
    let ny = -dr, nr = dy; if (nr < 0) { ny = -ny; nr = -nr; }
    return [p[0] + ny * t, p[1] + nr * t];
  });
}

/** Boru (hat) bir eğri boyunca: noktalar [[x,y,z]], yarıçap r. Dirsekler CatmullRom ile yumuşar (gerilim 0,1 → keskin köşe yok). */
export function hat(THREE, noktalar, r, malz, { seg = 0, radyal = 16, gerilim = 0.08 } = {}) {
  const egri = new THREE.CatmullRomCurve3(noktalar.map(p => new THREE.Vector3(...p)), false, 'catmullrom', gerilim);
  const n = seg || Math.max(24, Math.round(egri.getLength() / r * 1.5));
  const m = new THREE.Mesh(new THREE.TubeGeometry(egri, n, r, radyal, false), malz); m.castShadow = true; m.receiveShadow = true;
  m.userData.egri = egri; return m;
}

/** Cıvatalı flanş halkası: iç r0, dış r1, kalınlık h, n cıvata. Eksen +Y. */
export function flans(THREE, { r0, r1, h, n = 12, malz, civataMalz = null }) {
  const g = new THREE.Group();
  const halka = new THREE.Mesh(new THREE.CylinderGeometry(r1, r1, h, 64, 1, true), malz); g.add(halka);
  const ust = new THREE.Mesh(new THREE.RingGeometry(r0, r1, 64), malz); ust.rotation.x = -Math.PI / 2; ust.position.y = h / 2; g.add(ust);
  const alt = ust.clone(); alt.rotation.x = Math.PI / 2; alt.position.y = -h / 2; g.add(alt);
  const rc = (r0 + r1) / 2, cr = Math.min((r1 - r0) * 0.18, h * 0.8);
  const bas = new THREE.CylinderGeometry(cr * 1.6, cr * 1.6, h * 0.5, 6);
  for (let i = 0; i < n; i++) {
    const f = (i / n) * Math.PI * 2, b = new THREE.Mesh(bas, civataMalz ?? malz);
    b.position.set(rc * Math.sin(f), h * 0.75, rc * Math.cos(f)); g.add(b);
  }
  g.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
  return g;
}
