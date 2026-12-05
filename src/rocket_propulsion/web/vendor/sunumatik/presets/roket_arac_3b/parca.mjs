/* parca.mjs — GERÇEK ROKETLER 3B: araçların ortak parça yardımcıları (2026-12-04).
 *
 *   boyaDokusu      tuval boyası: taban renk + yuvarlanma deseni blokları + panel/kaynak çizgileri + yaşlanma (kir, kurum izi)
 *                   + isteğe bağlı kırağı (kriyojenik tank). renk ve pürüz haritası birlikte üretilir (tohumlu, belirleyici).
 *   kabuk           açık silindir / kesik koni (isteğe bağlı oluklu: S-IC ara tankı, etekler). UV: u çevre, v boy.
 *   kubbe           elipsoit tank kubbesi (lathe).
 *   ornekci         küçük tekrar eden parçalar (cıvata, perçin, kiriş) → tek InstancedMesh.
 *   cubukKafes      iki nokta arası çubuklar → tek InstancedMesh (Soyuz kafes ara kademesi, LES kulesi, rampa kulesi).
 *   yerelIsil       ısıl renk + akkor, NESNE uzayı y'ye bağlı (malzeme.mjs isilRenk dünya-y kullanır; hareket eden motorda kayar).
 *   etiketDuzeni    liderli etiket yerleşimi (başlık bloğundan kaçar, örtüşmez) — rocket_anatomy/etiket.mjs itme() ile.
 * three çağırandan verilir. */
import { itme } from '../rocket_anatomy/etiket.mjs';

export const tohumlu = (seed) => { let a = seed >>> 0; return () => { a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; };

/**
 * Boya dokusu. Koordinatlar: u ∈ [0,1] çevre (u = 0 → +Z, 0,25 → +X), v ∈ [0,1] boy (0 alt, 1 üst).
 * bloklar: [{ u0, u1, v0, v1, renk }]   (u1 < u0 → sarmalı)   cizgiler: { yatay: [v…], dikey: n, renk, kalin }
 * kir: 0..1 (aşağıdan kurum izi + leke)   buz: 0..1 kırağı   pur: taban pürüz (0..1)   perçin: { satirlar: [v…], n } nokta sırası
 * Döner { map, rough } (CanvasTexture; renk sRGB).
 */
export function boyaDokusu(THREE, { en = 1024, boy = 1024, taban = '#e8e8e4', bloklar = [], cizgiler = {}, kir = 0.25, buz = 0, pur = 0.5, percin = null, tohum = 1, yazilar = [], kurum = 0 } = {}) {
  const c = document.createElement('canvas'), r = document.createElement('canvas'), hc = document.createElement('canvas');
  c.width = r.width = hc.width = en; c.height = r.height = hc.height = boy;
  const g = c.getContext('2d'), q = r.getContext('2d'), z = hc.getContext('2d'), R = tohumlu(tohum);
  z.fillStyle = 'rgb(128,128,128)'; z.fillRect(0, 0, en, boy);   // yükseklik: 128 düz, koyu = oluk/dikiş, açık = perçin başı
  const Y = (v) => (1 - v) * boy, X = (u) => u * en;
  g.fillStyle = taban; g.fillRect(0, 0, en, boy);
  const p = Math.round(pur * 255); q.fillStyle = `rgb(${p},${p},${p})`; q.fillRect(0, 0, en, boy);
  for (const b of bloklar) {
    /* boya kalınlığı (yükseklikte küçük basamak) ve pürüz çeşitliliği: koyu (mat siyah) boya beyazdan daha pürüzlü */
    const hx = /^#([0-9a-f]{6})$/i.exec(b.renk ?? ''), lum = hx ? parseInt(hx[1].slice(0, 2), 16) * 0.3 + parseInt(hx[1].slice(2, 4), 16) * 0.59 + parseInt(hx[1].slice(4, 6), 16) * 0.11 : 200;
    const bp = b.pur ?? (lum < 90 ? Math.min(1, pur + 0.22) : null);
    const parca = (a0, a1) => {
      g.fillStyle = b.renk; g.fillRect(X(a0), Y(b.v1), X(a1) - X(a0), Y(b.v0) - Y(b.v1));
      z.fillStyle = 'rgb(136,136,136)'; z.fillRect(X(a0), Y(b.v1), X(a1) - X(a0), Y(b.v0) - Y(b.v1));
      if (bp != null) { const k = Math.round(bp * 255); q.fillStyle = `rgb(${k},${k},${k})`; q.fillRect(X(a0), Y(b.v1), X(a1) - X(a0), Y(b.v0) - Y(b.v1)); }
    };
    if (b.u1 >= b.u0) parca(b.u0, b.u1); else { parca(b.u0, 1); parca(0, b.u1); }
  }
  /* boya dalgalanması: geniş, düşük kontrastlı lekeler (renk ±3 %, pürüz ±8 %) */
  for (let i = 0; i < 160; i++) {
    const x = R() * en, y = R() * boy, s = 20 + R() * 120, k = R() < 0.5 ? 0 : 255;
    g.fillStyle = `rgba(${k},${k},${k},${0.012 + R() * 0.02})`; g.beginPath(); g.ellipse(x, y, s, s * (0.4 + R()), 0, 0, 7); g.fill();
    q.fillStyle = `rgba(${k},${k},${k},${0.03 + R() * 0.05})`; q.beginPath(); q.ellipse(x, y, s, s * 0.6, 0, 0, 7); q.fill();
  }
  /* panel ve kaynak çizgileri */
  const cr = cizgiler.renk ?? 'rgba(0,0,0,0.22)', kl = cizgiler.kalin ?? 2;
  g.fillStyle = cr;
  z.fillStyle = 'rgb(60,60,60)';
  for (const v of cizgiler.yatay ?? []) { g.fillRect(0, Y(v) - kl / 2, en, kl); q.fillStyle = 'rgba(255,255,255,0.35)'; q.fillRect(0, Y(v) - kl, en, kl * 2); g.fillStyle = cr; z.fillRect(0, Y(v) - kl, en, kl * 2); z.fillStyle = 'rgb(150,150,150)'; z.fillRect(0, Y(v) - kl * 3, en, kl * 2); z.fillStyle = 'rgb(60,60,60)'; }
  const nd = cizgiler.dikey ?? 0;
  for (let i = 0; i < nd; i++) { const x = (i + 0.5) / nd * en; g.fillRect(x - kl / 2, 0, kl * 0.8, boy); z.fillStyle = 'rgb(78,78,78)'; z.fillRect(x - kl * 0.75, 0, kl * 1.5, boy); }
  if (cizgiler.ince) { g.fillStyle = 'rgba(0,0,0,0.07)'; z.fillStyle = 'rgb(112,112,112)'; for (let i = 0; i < cizgiler.ince; i++) { g.fillRect((i / cizgiler.ince) * en, 0, 1, boy); z.fillRect((i / cizgiler.ince) * en, 0, 2, boy); } }
  /* perçin sıraları: küçük açık-koyu nokta çiftleri */
  if (percin) for (const v of percin.satirlar) for (let i = 0; i < percin.n; i++) {
    const x = (i + 0.5) / percin.n * en, y = Y(v);
    g.fillStyle = 'rgba(0,0,0,0.28)'; g.fillRect(x, y + 1, 2, 2); g.fillStyle = 'rgba(255,255,255,0.25)'; g.fillRect(x - 1, y - 1, 2, 2);
    z.fillStyle = 'rgb(235,235,235)'; z.beginPath(); z.arc(x, y, 1.8, 0, 7); z.fill();
  }
  for (const yz of yazilar) {
    g.save(); g.translate(X(yz.u), Y(yz.v)); if (yz.don) g.rotate(-Math.PI / 2);
    g.fillStyle = yz.renk ?? '#16181b'; g.font = `700 ${yz.boy ?? 64}px "Space Grotesk Deck", sans-serif`; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(yz.metin, 0, 0); g.restore();
  }
  /* yaşlanma: aşağıdan yukarı sönen kurum ve akıntı izleri (motor isinin ve yağmurun bıraktığı) */
  if (kir > 0) {
    for (let i = 0; i < 520 * kir; i++) {
      const x = R() * en, h = boy * (0.05 + R() * 0.5) * (0.4 + kir), w = 1 + R() * 5, y0 = R() < 0.6 ? boy - h : R() * boy;
      const d = g.createLinearGradient(0, y0, 0, y0 + h); const a = 0.02 + R() * 0.06 * kir;
      d.addColorStop(0, 'rgba(40,34,28,0)'); d.addColorStop(1, `rgba(40,34,28,${a})`); g.fillStyle = d; g.fillRect(x, y0, w, h);
      q.fillStyle = `rgba(255,255,255,${a * 1.6})`; q.fillRect(x, y0, w, h);
    }
  }
  if (kurum > 0) {   // yeniden kullanılan 1. kademe: alt yarıda yoğun kurum, dikey akıntılı
    for (let i = 0; i < 900 * kurum; i++) {
      const x = R() * en, h = boy * (0.1 + R() * 0.7), w = 2 + R() * 14, y0 = boy - h * (0.6 + R() * 0.4);
      const d = g.createLinearGradient(0, y0, 0, boy); d.addColorStop(0, 'rgba(22,19,16,0)'); d.addColorStop(1, `rgba(22,19,16,${0.05 + R() * 0.12 * kurum})`);
      g.fillStyle = d; g.fillRect(x, y0, w, boy - y0);
    }
  }
  /* kırağı: soğuk tankta beyaz, pürüzlü, yamalı tabaka (yukarıdan aşağı ince damarlı) */
  if (buz > 0) {
    for (let i = 0; i < 2600 * buz; i++) {
      const x = R() * en, y = R() * boy, s = 2 + R() * 16, a = (0.15 + R() * 0.45) * buz;
      g.fillStyle = `rgba(236,242,248,${a})`; g.beginPath(); g.ellipse(x, y, s * (1 + R()), s * 0.6, 0, 0, 7); g.fill();
      q.fillStyle = `rgba(255,255,255,${a})`; q.fillRect(x - s, y - s * 0.5, s * 2, s);
      /* kırağı yükseklik haritasına çizilmez: keskin kenarlı elipsler Sobel normalinde halka kenar verip krater gibi okunuyordu (Falcon T+3). Kırağı renk + pürüz. */
    }
    for (let i = 0; i < 140 * buz; i++) { const x = R() * en; g.fillStyle = `rgba(250,252,255,${0.12 * buz})`; g.fillRect(x, 0, 1 + R() * 3, boy); }
  }
  const map = new THREE.CanvasTexture(c), rough = new THREE.CanvasTexture(r);
  map.colorSpace = THREE.SRGBColorSpace; map.anisotropy = 8; rough.anisotropy = 4;
  const normal = normalHaritasi(THREE, z, en, boy);
  return { map, rough, normal };
}

/** Yükseklik tuvalinden teğet uzayı normal haritası (Sobel; u sarmalı, v kenarda kısılır). Dikiş oluk, perçin tümsek okunur. */
export function normalHaritasi(THREE, z, en, boy, guc = 2.2) {
  /* hızlı Sobel: yükseklik Float32 dizide, satır işaretçileri ve önceden hesaplı x komşuları (yatay sarmal, dikey kenar kıstırılır) */
  if (en > 512 || boy > 512) {   // yarı çözünürlük: açılış süresi (26 doku × 1024² Sobel ≈ 6 s idi); dikiş ve perçin okunurluğu korunur
    const k = Math.max(en, boy) / 512, c2 = document.createElement('canvas'); c2.width = Math.round(en / k); c2.height = Math.round(boy / k);
    const z2 = c2.getContext('2d', { willReadFrequently: true }); z2.drawImage(z.canvas, 0, 0, c2.width, c2.height);
    return normalHaritasi(THREE, z2, c2.width, c2.height, guc);
  }
  const d = z.getImageData(0, 0, en, boy).data, n = en * boy, h = new Float32Array(n), o = new Uint8Array(n * 4);
  for (let i = 0; i < n; i++) h[i] = d[i * 4] / 255;
  const xs = new Int32Array(en), xa = new Int32Array(en);
  for (let x = 0; x < en; x++) { xs[x] = (x + en - 1) % en; xa[x] = (x + 1) % en; }
  for (let y = 0; y < boy; y++) {
    const ru = (y > 0 ? y - 1 : 0) * en, r0 = y * en, rd = (y < boy - 1 ? y + 1 : y) * en, ob = (boy - 1 - y) * en * 4;
    for (let x = 0; x < en; x++) {
      const l = xs[x], r = xa[x];
      const dx = (h[ru + r] + 2 * h[r0 + r] + h[rd + r]) - (h[ru + l] + 2 * h[r0 + l] + h[rd + l]);
      const dy = (h[rd + l] + 2 * h[rd + x] + h[rd + r]) - (h[ru + l] + 2 * h[ru + x] + h[ru + r]);
      const nx = -dx * guc, ny = dy * guc, k = 127.5 / Math.sqrt(nx * nx + ny * ny + 1), i = ob + x * 4;
      o[i] = nx * k + 127.5; o[i + 1] = ny * k + 127.5; o[i + 2] = k + 127.5; o[i + 3] = 255;
    }
  }
  const t = new THREE.DataTexture(o, en, boy, THREE.RGBAFormat); t.wrapS = THREE.RepeatWrapping; t.generateMipmaps = true; t.minFilter = THREE.LinearMipmapLinearFilter; t.magFilter = THREE.LinearFilter; t.anisotropy = 4; t.needsUpdate = true;
  return t;
}

/** Boyalı PBR malzeme: taban malzemeden kopyalanır, map/roughnessMap boyadan gelir. */
export function boyaliMalz(THREE, taban, boya, ek = {}) {
  const m = taban.clone(); m.map = boya.map; m.roughnessMap = boya.rough; m.color.set(0xffffff);
  if (boya.normal) { m.normalMap = boya.normal; m.normalScale = new THREE.Vector2(0.9, 0.9); }
  Object.assign(m, ek); m.needsUpdate = true; return m;
}

/** Açık silindir / kesik koni: y0 → y1, alt yarıçap r0, üst r1. oluk: { n, derin } çevresel oluk (dışa |sin| tümseği). */
export function kabuk(THREE, { r0, r1 = r0, y0, y1, malz, seg = 96, hseg = 1, oluk = null, acik = true, bas = 0, aci = Math.PI * 2 }) {
  const n = oluk ? Math.max(seg, oluk.n * 6) : seg;
  const geo = new THREE.CylinderGeometry(r1, r0, y1 - y0, n, oluk ? Math.max(hseg, 2) : hseg, acik, bas, aci);
  geo.translate(0, (y0 + y1) / 2, 0);
  if (oluk) {
    const p = geo.attributes.position;
    for (let i = 0; i < p.count; i++) {
      const x = p.getX(i), z = p.getZ(i), rr = Math.hypot(x, z); if (rr < 1e-6) continue;
      const f = Math.atan2(x, z), k = 1 + (oluk.derin / rr) * Math.abs(Math.sin(f * oluk.n / 2));
      p.setX(i, x * k); p.setZ(i, z * k);
    }
    geo.computeVertexNormals();
  }
  const m = new THREE.Mesh(geo, malz); m.castShadow = true; m.receiveShadow = true; return m;
}

/** Elipsoit kubbe: taban yarıçapı r, yükseklik h, taban y'de; yukari = +1 (tepe yukarı) / −1. */
export function kubbe(THREE, { r, h, y = 0, yukari = 1, malz, seg = 64, bas = 0, aci = Math.PI * 2 }) {
  const pts = []; for (let i = 0; i <= 16; i++) { const a = (i / 16) * Math.PI / 2; pts.push(new THREE.Vector2(Math.max(1e-4, r * Math.cos(a)), y + yukari * h * Math.sin(a))); }
  if (yukari < 0) pts.reverse();
  const m = new THREE.Mesh(new THREE.LatheGeometry(pts, seg, bas, aci), malz); m.castShadow = true; m.receiveShadow = true; return m;
}

/** Lathe profilinden katı yüzey ([y, r] noktaları, alttan üste). */
export function donel(THREE, profil, malz, seg = 64, bas = 0, aci = Math.PI * 2) {
  const m = new THREE.Mesh(new THREE.LatheGeometry(profil.map(([y, r]) => new THREE.Vector2(Math.max(1e-4, r), y)), seg, bas, aci), malz);
  m.castShadow = true; m.receiveShadow = true; return m;
}

/** Örnekçi: aynı geometri + malzemeden çok kopya → tek InstancedMesh. ekle(konum, yönQuat?, ölçek?) */
export function ornekci(THREE, geo, malz) {
  const L = []; const m4 = new THREE.Matrix4(), q0 = new THREE.Quaternion(), s1 = new THREE.Vector3(1, 1, 1), v = new THREE.Vector3();
  return {
    ekle(p, q = q0, s = s1) { L.push(m4.clone().compose(v.set(...p), q, s.isVector3 ? s : new THREE.Vector3(...s))); },
    /** r yarıçaplı halkada n adet, eksen dışa bakar (cıvata başı / perçin) */
    halka(r, y, n, faz = 0, s = s1) {
      const yuk = new THREE.Vector3(0, 1, 0);
      for (let i = 0; i < n; i++) { const f = faz + i / n * Math.PI * 2, d = new THREE.Vector3(Math.sin(f), 0, Math.cos(f)); this.ekle([r * d.x, y, r * d.z], new THREE.Quaternion().setFromUnitVectors(yuk, d), s); }
    },
    /** dikey kiriş: r yarıçapında n adet, y0–y1 (kutu geometri birim boylu varsayılır) */
    kiris(r, y0, y1, n, en, derin, faz = 0) {
      for (let i = 0; i < n; i++) { const f = faz + i / n * Math.PI * 2; this.ekle([r * Math.sin(f), (y0 + y1) / 2, r * Math.cos(f)], new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), f), [en, y1 - y0, derin]); }
    },
    get sayi() { return L.length; },
    kur() {
      const im = new THREE.InstancedMesh(geo, malz, Math.max(1, L.length)); L.forEach((m, i) => im.setMatrixAt(i, m));
      im.count = L.length; im.castShadow = true; im.receiveShadow = true; im.instanceMatrix.needsUpdate = true; im.computeBoundingSphere(); return im;
    },
  };
}

/** İki nokta arası çubuklar: ciftler [[[x,y,z],[x,y,z]], …], yarıçap r → InstancedMesh (birim silindir). */
export function cubukKafes(THREE, ciftler, r, malz, radyal = 8) {
  const geo = new THREE.CylinderGeometry(1, 1, 1, radyal, 1, true);
  const im = new THREE.InstancedMesh(geo, malz, ciftler.length);
  const a = new THREE.Vector3(), b = new THREE.Vector3(), d = new THREE.Vector3(), q = new THREE.Quaternion(), m = new THREE.Matrix4(), y = new THREE.Vector3(0, 1, 0);
  ciftler.forEach(([p0, p1], i) => {
    a.set(...p0); b.set(...p1); d.subVectors(b, a); const L = d.length(); q.setFromUnitVectors(y, d.normalize());
    m.compose(a.clone().add(b).multiplyScalar(0.5), q, new THREE.Vector3(r, L, r)); im.setMatrixAt(i, m);
  });
  im.castShadow = true; im.receiveShadow = true; im.instanceMatrix.needsUpdate = true; im.computeBoundingSphere();
  return im;
}

/** Halka arası kafes (Soyuz ara kademesi): alt halka r0@y0, üst r1@y1, n düğüm, çapraz (X) örgü + iki halka. */
export function halkaKafes(r0, y0, r1, y1, n, faz = 0) {
  const P = (r, y, i) => { const f = faz + i / n * Math.PI * 2; return [r * Math.sin(f), y, r * Math.cos(f)]; };
  const c = [];
  for (let i = 0; i < n; i++) {
    c.push([P(r0, y0, i), P(r1, y1, i + 0.5)], [P(r0, y0, i + 1), P(r1, y1, i + 0.5)]);
    c.push([P(r0, y0, i), P(r0, y0, i + 1)], [P(r1, y1, i - 0.5), P(r1, y1, i + 0.5)]);
  }
  return c;
}

/**
 * NESNE UZAYI ısıl renk: profil [[yYerel, T_K], …] artan y. Akkor ışıma T > 800 K. uniforms.uIsGuc çalışırken değiştirilir
 * (ör. MVac uzantısı ateşlemeden sonra ısınır). malzeme.mjs isilRenk ile aynı renk yasası (temper + kara cisim yaklaşık rengi).
 */
export function yerelIsil(THREE, malz, profil, { guc = 1, renkKayma = 1 } = {}) {
  const N = 8, ys = new Float32Array(N), ts = new Float32Array(N);
  for (let i = 0; i < N; i++) { const p = profil[Math.min(i, profil.length - 1)]; ys[i] = p[0]; ts[i] = p[1]; }
  const u = { uIsY: { value: ys }, uIsT: { value: ts }, uIsN: { value: Math.min(N, profil.length) }, uIsGuc: { value: guc }, uIsKay: { value: renkKayma } };
  malz.onBeforeCompile = (sh) => {
    Object.assign(sh.uniforms, u);
    sh.vertexShader = sh.vertexShader.replace('#include <common>', '#include <common>\nvarying float vIsYerel;')
      .replace('#include <begin_vertex>', '#include <begin_vertex>\nvIsYerel = position.y;');
    sh.fragmentShader = sh.fragmentShader.replace('#include <common>', `#include <common>
      varying float vIsYerel; uniform float uIsY[${N}]; uniform float uIsT[${N}]; uniform int uIsN; uniform float uIsGuc, uIsKay;
      float isT(float y){ float T = uIsT[0]; for (int i = 1; i < ${N}; i++){ if (i >= uIsN) break; if (y >= uIsY[i-1]) T = mix(uIsT[i-1], uIsT[i], clamp((y - uIsY[i-1]) / max(1e-5, uIsY[i] - uIsY[i-1]), 0.0, 1.0)); } return T; }
      vec3 karaCisim(float T){ float t = clamp((T - 800.0) / 2200.0, 0.0, 1.0); return mix(vec3(1.0, 0.12, 0.02), mix(vec3(1.0, 0.45, 0.1), vec3(1.0, 0.86, 0.62), smoothstep(0.4, 1.0, t)), smoothstep(0.0, 0.5, t)); }
      vec3 temper(float T){ float t = clamp((T - 450.0) / 350.0, 0.0, 1.0); return mix(vec3(1.0), mix(vec3(1.0, 0.82, 0.5), vec3(0.5, 0.42, 0.85), smoothstep(0.35, 1.0, t)), smoothstep(0.0, 0.35, t) * 0.65); }`)
      .replace('#include <color_fragment>', '#include <color_fragment>\n float isTd = isT(vIsYerel); diffuseColor.rgb *= mix(vec3(1.0), temper(isTd), uIsKay);')
      .replace('#include <emissivemap_fragment>', '#include <emissivemap_fragment>\n totalEmissiveRadiance += karaCisim(isTd) * pow(clamp((isTd - 800.0) / 2200.0, 0.0, 1.0), 2.0) * 7.0 * uIsGuc;');
  };
  malz.customProgramCacheKey = () => 'yerelIsil' + N;
  malz.needsUpdate = true;
  return u;
}

/** Boru duvarlı lüle normal haritası: dikey sırtlar (u yönünde tekrar). n: dokudaki boru sayısı. */
export function boruNormal(THREE, { n = 32, en = 512, boy = 8 } = {}) {
  const c = document.createElement('canvas'); c.width = en; c.height = boy;
  const g = c.getContext('2d'), w = en / n;
  for (let x = 0; x < en; x++) {
    const f = ((x % w) / w) * 2 - 1, nx = Math.round(128 + 110 * f), nz = Math.round(255 * Math.sqrt(Math.max(0, 1 - f * f * 0.8)));
    g.fillStyle = `rgb(${nx},128,${nz})`; g.fillRect(x, 0, 1, boy);
  }
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; return t;
}

/** Halka bantlı lüle dokusu (Soyuz RD-107 odalarının kaynak halkaları): yatay koyu bantlar. */
export function halkaDokusu(THREE, { n = 9, taban = '#5a4a3c', bant = '#2b231c' } = {}) {
  const c = document.createElement('canvas'); c.width = 8; c.height = 256;
  const g = c.getContext('2d'); g.fillStyle = taban; g.fillRect(0, 0, 8, 256); g.fillStyle = bant;
  for (let i = 0; i < n; i++) g.fillRect(0, (i + 0.5) / n * 256 - 2, 8, 4);
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.wrapS = t.wrapT = THREE.RepeatWrapping; return t;
}

/**
 * Liderli etiket düzeni. capalar [{ id, x, y, w, h }] (ekran px), alan { W, H, solUst (başlık bloğunun alt kenarı), pay }.
 * Çapanın ekran x'i W/2'den küçükse sol sütun (başlık bloğunun ALTINDAN başlar), değilse sağ sütun. Sütun içinde örtüşmesiz (itme).
 * Döner [{ id, x, y, cizgi: [[x,y],[x,y],[x,y]] }].
 */
export function etiketDuzeni(capalar, { W, H, solUst = 160, pay = 24, bosluk = 14, sagUst = 24, merkezX = W / 2 }) {
  const out = [];
  for (const sol of [true, false]) {
    const L = capalar.filter(c => (c.taraf ? c.taraf === 'sol' : c.x < merkezX) === sol).sort((a, b) => a.y - b.y);
    if (!L.length) continue;
    const ust = sol ? solUst : sagUst, alt = H - pay;
    const y = itme(L.map(c => c.y - c.h / 2), L.map(c => c.h + bosluk), ust, alt);
    L.forEach((c, i) => {
      const x = sol ? pay : W - pay - c.w, kx = sol ? x + c.w + 6 : x - 6, ky = y[i] + c.h / 2;
      out.push({ id: c.id, x, y: y[i], cizgi: [[c.x, c.y], [kx + (sol ? 18 : -18), ky], [kx, ky]] });
    });
  }
  return out;
}
/** İki dikdörtgen örtüşüyor mu (px; pay kadar boşluk istenir). */
export const ortusur = (a, b, pay = 0) => a.x < b.x + b.w + pay && b.x < a.x + a.w + pay && a.y < b.y + b.h + pay && b.y < a.y + a.h + pay;

/* ───────── kesit (çeyrek açık) tank yardımcıları ───────── */
/** Tank iç profili [y, r]: alt elipsoit kubbe tepesinden (y0 − hAlt) üst kubbe tepesine (y1 + hUst). hAlt < 0 → içbükey (ortak perde). */
export function tankProfil(r, y0, y1, hAlt, hUst, n = 12) {
  const P = [];
  for (let i = 0; i <= n; i++) { const a = (i / n) * Math.PI / 2; P.push([y0 - hAlt * Math.cos(a), Math.max(1e-3, r * Math.sin(a))]); }
  for (let i = 0; i <= n; i++) { const a = (i / n) * Math.PI / 2; P.push([y1 + hUst * Math.sin(a), Math.max(1e-3, r * Math.cos(a))]); }
  return P;
}
/** Profil üzerinde y düzeyindeki yarıçap (profil y'ye göre tekdüze varsayılır). */
export function profilR(P, y) {
  for (let i = 1; i < P.length; i++) { const [ya, ra] = P[i - 1], [yb, rb] = P[i]; if ((y >= ya && y <= yb) || (y <= ya && y >= yb)) return ra + (rb - ra) * (y - ya) / ((yb - ya) || 1); }
  return 0;
}
/**
 * Sıvı hacmi (kesitli): profilin altından y düzeyine kadar katı; bas/aci dilimi + iki kesit yüzü + üst yüzey. seviye(y) yeniden kurar.
 */
/** Kesit sıvıları: net, kendinden hafif ışıyan renkler (karanlık kesitte okunur). LOX buz mavisi, RP-1 kehribar, LH₂ soluk. */
export function siviMalzemeleri(THREE) {
  const S = (renk, isi, op = 1) => new THREE.MeshPhysicalMaterial({ color: renk, emissive: isi, emissiveIntensity: 0.55, roughness: 0.12, metalness: 0, clearcoat: 1, clearcoatRoughness: 0.05, transparent: op < 1, opacity: op, side: THREE.DoubleSide });
  return { lox: S(0x8fd4ff, 0x2a78b8), rp1: S(0xe8a33a, 0x7a4208), lh2: S(0xe4f1fb, 0x5c7488, 0.82) };
}

export function sivi(THREE, P, malz, { bas = Math.PI / 2, aci = Math.PI * 1.5, seg = 48 } = {}) {
  const g = new THREE.Group(); let son = null, ustRef = null;
  const kur = (yL) => {
    for (const c of [...g.children]) { c.geometry.dispose(); g.remove(c); }
    const alt = P.filter(p => p[0] <= yL), rL = profilR(P, yL);
    if (alt.length < 2 || yL <= P[0][0] + 1e-3) return;
    const pts = [...alt, [yL, rL]];
    g.add(new THREE.Mesh(new THREE.LatheGeometry(pts.map(([y, r]) => new THREE.Vector2(Math.max(1e-3, r), y)), seg, bas, aci), malz));
    const ust = new THREE.Mesh(new THREE.CircleGeometry(rL, seg, bas - Math.PI / 2, aci), malz); ust.rotation.x = -Math.PI / 2; ust.position.y = yL; ustRef = ust;
    /* CircleGeometry θ +X'ten ölçer; X ekseninde −90° dönünce (cos θ, sin θ) → (cos θ, 0, −sin θ) = Lathe (sin φ, 0, cos φ) ⇔ θ = φ − 90° */
    g.add(ust);
    const sh = new THREE.Shape(); sh.moveTo(0, pts[0][0]); for (const [y, r] of pts) sh.lineTo(r, y); sh.lineTo(0, yL); sh.closePath();
    const sg = new THREE.ShapeGeometry(sh);
    for (const f of [bas, bas + aci]) { const m = new THREE.Mesh(sg, malz); m.rotation.y = f - Math.PI / 2; g.add(m); }
  };
  return { grup: g, seviye(yL) { if (son !== null && Math.abs(yL - son) < 0.02) return; son = yL; ustRef = null; kur(yL); },
    /** yavaş çalkalanma: serbest yüzey küçük açılarla salınır (gösterim; genlik rad) */
    calkala(t, genlik = 0.025) { if (!ustRef) return; ustRef.rotation.x = -Math.PI / 2 + genlik * Math.sin(t * 1.7); ustRef.rotation.y = genlik * 0.7 * Math.cos(t * 1.25); } };
}
