/* parcalar.mjs — ileri motor sahnelerinin donanım ayrıntıları (three çağırandan; tek kopya kuralı).
 *
 * Gerçek donanımın okunmasını sağlayan küçük parçalar, hepsi örneklenmiş (InstancedMesh) ya da tek ağ:
 *   civataHalkasi   altıgen cıvata başı + pul, flanş üstünde daire boyunca (kesit diliminde olanlar atlanır)
 *   flansCifti      iki flanş + conta + cıvata dairesi (bağlantı noktası okunur)
 *   kaynak          kaynak dikişi: pürüzlü ince simit
 *   bant            takviye bandı (dikdörtgen kesitli halka)
 *   korukluHat      körüklü esnek hat (yarıçap boyunca dalgalı)
 *   orguluHat       örgülü (paslanmaz örgü kılıflı) esnek hat + uç rakorları
 *   dikme           itki yapısı dikmesi: boru + iki uçta çatal (clevis) ve pim
 *   tupDokusu       soğutma tüpü normal haritası (RS-25 lülesi gibi yan yana tüp duvarı)
 *   donel           tek yüzlü dönel yüzey (kesit sözleşmesine uyar)
 *   isilMalz        malzemeyi kopyalayıp ısıl renk kayması + akkor ekler
 *   sicakIsik       adı konmuş nokta ışık (sıcak gaz ışıması): kesitte iç yüzey karanlık kalmasın
 *
 * KESİT sözleşmesi: kesit açıkken φ ∈ (0, π/2) dilimi (x > 0, z > 0; kameraya bakan çeyrek) çıkarılır.
 * φ = atan2(x, z) (LatheGeometry kuralı: x = r sin φ, z = r cos φ). */
import { isilRenk, hat } from '../roket_3b_ortak/malzeme.mjs';

export const KESIT = Object.freeze({ bas: Math.PI / 2, aci: Math.PI * 1.5 });
export const kesikMi = (phi, kesit) => { if (!kesit) return false; const p = ((phi % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI); return p > 0.02 && p < Math.PI / 2 - 0.02; };
export const tohumlu = (seed) => { let a = seed >>> 0; return () => { a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; };

const golgeli = (o) => { o.traverse?.(m => { if (m.isMesh) { m.castShadow = true; m.receiveShadow = true; } }); return o; };

/** Normal haritası tuvali → doku. f(u, v) → [nx, ny] (−1…1). */
function normalDoku(THREE, en, boy, f, tekrar = [1, 1]) {
  const c = document.createElement('canvas'); c.width = en; c.height = boy;
  const g = c.getContext('2d'), im = g.createImageData(en, boy);
  for (let y = 0; y < boy; y++) for (let x = 0; x < en; x++) {
    const [nx, ny] = f(x / en, y / boy), nz = Math.sqrt(Math.max(0, 1 - nx * nx - ny * ny)), i = (y * en + x) * 4;
    im.data[i] = Math.round((nx * 0.5 + 0.5) * 255); im.data[i + 1] = Math.round((ny * 0.5 + 0.5) * 255); im.data[i + 2] = Math.round((nz * 0.5 + 0.5) * 255); im.data[i + 3] = 255;
  }
  g.putImageData(im, 0, 0);
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(...tekrar); t.anisotropy = 8;
  return t;
}

const dokular = new WeakMap();
/** Doku önbelleği (THREE başına bir kez üretilir). */
function onbellek(THREE) {
  if (dokular.has(THREE)) return dokular.get(THREE);
  const r = tohumlu(11);
  const gurultu = Array.from({ length: 64 * 64 }, () => r());
  const D = {
    /* tüp duvarı: u boyunca tek tüp (yarım silindir), v boyunca sabit + hafif lehim çizgisi */
    tup: normalDoku(THREE, 64, 8, (u) => { const x = (u - 0.5) * 2; const k = Math.max(-0.98, Math.min(0.98, x * 0.95)); return [k * 0.9, 0]; }),
    /* örgü: ±45° şeritler */
    orgu: normalDoku(THREE, 64, 64, (u, v) => { const a = Math.sin((u + v) * Math.PI * 8), b = Math.sin((u - v) * Math.PI * 8); const ust = ((Math.floor((u + v) * 8) + Math.floor((u - v + 1) * 8)) & 1) ? a : b; return [ust * 0.45, -ust * 0.45]; }),
    /* kaynak dikişi: pullu tırtıklar */
    kaynak: normalDoku(THREE, 64, 16, (u, v) => { const k = Math.sin(u * Math.PI * 2 * 6 + Math.sin(v * 6.28) * 0.6); const n = gurultu[(Math.floor(v * 63) * 64 + Math.floor(u * 63)) | 0] - 0.5; return [k * 0.55 + n * 0.2, (v - 0.5) * 0.9]; }),
    /* vida dişi (bilyalı vida mili) */
    dis: normalDoku(THREE, 8, 64, (u, v) => [0, Math.sin(v * Math.PI * 2) * 0.8]),
    /* döküm / işlenmiş yüzey pürüzü */
    pur: normalDoku(THREE, 64, 64, (u, v) => { const n = gurultu[(Math.floor(v * 63) * 64 + Math.floor(u * 63)) | 0] - 0.5, m = gurultu[(Math.floor(u * 63) * 64 + Math.floor(v * 63)) | 0] - 0.5; return [n * 0.25, m * 0.25]; }, [4, 4]),
    /* karbon–karbon dokuma (2×2 dimi): 4×4 hücrede atkı ve çözgü demetleri sırayla üstte; demet kesiti yuvarlak + lif pürüzü */
    dokuma: normalDoku(THREE, 64, 64, (u, v) => {
      const N = 4, iu = Math.floor(u * N), iv = Math.floor(v * N), fu = u * N - iu, fv = v * N - iv;
      const atkiUstte = ((iu + iv) & 3) < 2;                 // dimi: çapraz kayan desen
      const n = gurultu[(Math.floor(v * 63) * 64 + Math.floor(u * 63)) | 0] - 0.5;
      return atkiUstte ? [n * 0.12, Math.sin((fv - 0.5) * Math.PI) * 0.55] : [Math.sin((fu - 0.5) * Math.PI) * 0.55, n * 0.12];
    }),
  };
  dokular.set(THREE, D); return D;
}
export const doku = (THREE, ad) => onbellek(THREE)[ad];

/** Soğutma tüplü malzeme: taban malzemenin kopyası + tüp normal haritası (n tüp tam turda, aci dilimde). */
export function tupluMalz(THREE, taban, { n = 120, aci = Math.PI * 2, boyTekrar = 1, guc = 0.9 } = {}) {
  /* moiré: ekranda tüp başına ~3 pikselden azı kalınca normal dokusu örnekleme frekansıyla vuruşur. Tüp sayısı 72'ye
   * sınırlanır (gösterim; gerçek lülelerde daha çok tüp var), mipmap üçdoğrusal, anizotropi 8, normal genliği düşük. */
  const m = taban.clone(); const t = doku(THREE, 'tup').clone(); t.needsUpdate = true;
  t.generateMipmaps = true; t.minFilter = THREE.LinearMipmapLinearFilter; t.magFilter = THREE.LinearFilter; t.anisotropy = 8;
  const nT = Math.min(n, 72);
  t.repeat.set(Math.max(1, Math.round(nT * aci / (Math.PI * 2))), boyTekrar); m.normalMap = t; const gg = Math.min(guc, 0.55); m.normalScale = new THREE.Vector2(gg, gg);
  return m;
}

/** Isıl malzeme: kopya + isilRenk. profil [[y, T]] artan y, NESNE koordinatında (yerel: true; motor geometrileri motor
 *  yerel koordinatında kurulur, böylece karşılaştırmada ölçeklenen/taşınan motorlarda profil kaymaz). Döner { malz, u }. */
export function isilMalz(THREE, taban, profil, { guc = 1, yerel = true } = {}) {
  const m = taban.clone(); const u = isilRenk(THREE, m, profil, { guc, yerel }); return { malz: m, u };
}

/** Adı konmuş sıcak gaz ışığı. */
export function sicakIsik(THREE, { renk = 0xff9a4a, guc = 3, mesafe = 3, kaynak = 'sıcak gaz ışıması' } = {}) {
  const l = new THREE.PointLight(renk, guc, mesafe, 2); l.userData.source = kaynak; l.castShadow = false; return l;
}

/** Tek yüzlü dönel yüzey: prof [[y, r]]. kesit açıkken KESIT dilimi. LatheGeometry normali (dy, −dr): aşağıdan yukarı
 *  sıralı profil dışa bakar. duzelt: orta köşenin normali belirgin radyalse ve içe bakıyorsa sarım çevrilir (ice: içe). */
export function donel(THREE, prof, malz, { kesit = false, seg = 96, duzelt = true, ice = false } = {}) {
  const a = kesit ? KESIT.aci : Math.PI * 2, b = kesit ? KESIT.bas : 0;
  const g = new THREE.LatheGeometry(prof.map(([y, r]) => new THREE.Vector2(Math.max(1e-5, r), y)), Math.max(8, Math.round(seg * a / (2 * Math.PI))), b, a);
  if (duzelt) {
    const p = g.attributes.position, n = g.attributes.normal, np = prof.length, seg2 = Math.round(p.count / np / 2);
    let top = 0;
    for (let j = 0; j < np; j++) { const i = seg2 * np + j, x = p.getX(i), z = p.getZ(i), rr = Math.hypot(x, z) || 1; top += (n.getX(i) * x + n.getZ(i) * z) / rr; }
    const ort = top / np;
    if (Math.abs(ort) > 0.25 && (ort > 0) === ice) {
      const ix = g.index.array; for (let k = 0; k < ix.length; k += 3) { const t = ix[k]; ix[k] = ix[k + 2]; ix[k + 2] = t; } g.index.needsUpdate = true;
      for (let k = 0; k < n.count; k++) n.setXYZ(k, -n.getX(k), -n.getY(k), -n.getZ(k)); n.needsUpdate = true;
    }
  }
  const m = new THREE.Mesh(g, malz); m.castShadow = true; m.receiveShadow = true;
  return m;
}

/** Daire boyunca örneklenmiş parçalar: geo, malz, n, r, y; yerlestir(i, phi, matris) özelleştirir. Kesit dilimi atlanır. */
export function daireDizisi(THREE, geo, malz, { n, r, y = 0, kesit = false, faz = 0, yonlu = true, yerlestir = null } = {}) {
  const mats = [], m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Euler();
  for (let i = 0; i < n; i++) {
    const phi = faz + (i / n) * Math.PI * 2; if (kesikMi(phi, kesit)) continue;
    if (yerlestir) { const mm = new THREE.Matrix4(); yerlestir(i, phi, mm); mats.push(mm); continue; }
    e.set(0, yonlu ? phi : 0, 0); q.setFromEuler(e);
    m4.compose(new THREE.Vector3(r * Math.sin(phi), y, r * Math.cos(phi)), q, new THREE.Vector3(1, 1, 1)); mats.push(m4.clone());
  }
  const im = new THREE.InstancedMesh(geo, malz, Math.max(1, mats.length));
  mats.forEach((mm, i) => im.setMatrixAt(i, mm)); im.count = mats.length; im.instanceMatrix.needsUpdate = true;
  im.castShadow = true; im.receiveShadow = true; return im;
}

/** Cıvata dairesi: altıgen baş + pul, +Y'ye bakar (ters: −Y). boyut: cıvata çapı (m). */
export function civataHalkasi(THREE, { r, y, n = 24, boyut = 0.012, malz, kesit = false, ters = false, faz = 0 }) {
  const g = new THREE.Group(), s = ters ? -1 : 1;
  const bas = new THREE.CylinderGeometry(boyut * 0.92, boyut * 0.92, boyut * 0.65, 6); bas.translate(0, s * (boyut * 0.18 + boyut * 0.32), 0);
  const pul = new THREE.CylinderGeometry(boyut * 1.15, boyut * 1.15, boyut * 0.18, 16); pul.translate(0, s * boyut * 0.09, 0);
  const uc = new THREE.CylinderGeometry(boyut * 0.42, boyut * 0.42, boyut * 0.5, 10); uc.translate(0, s * (boyut * 0.18 + boyut * 0.9), 0);
  for (const geo of [bas, pul, uc]) g.add(daireDizisi(THREE, geo, malz, { n, r, y, kesit, faz: faz + Math.PI / n * 0.5 }));
  return g;
}

/** Flanş çifti: iki halka (kalınlık h), aralarında koyu conta, üst flanşta cıvata dairesi. Eksen +Y, merkez y. */
export function flansCifti(THREE, { r0, r1, y, h = 0.02, n = 24, malz, civataMalz, contaMalz, kesit = false }) {
  const g = new THREE.Group();
  const halka = (ya, yb, ra, rb, mz) => {
    const prof = [[ya, ra], [ya, rb - 0.002], [ya + 0.002, rb], [yb - 0.002, rb], [yb, rb - 0.002], [yb, ra]];
    g.add(donel(THREE, prof.map(([yy, rr]) => [yy, rr]), mz, { kesit }));
  };
  halka(y - h - 0.002, y - 0.002, r0, r1, malz);
  halka(y + 0.002, y + h + 0.002, r0, r1, malz);
  if (contaMalz) g.add(donel(THREE, [[y - 0.002, r1 - 0.004], [y + 0.002, r1 - 0.004]], contaMalz, { kesit }));
  const rc = r0 + (r1 - r0) * 0.62, b = Math.min((r1 - r0) * 0.22, h * 0.9);
  g.add(civataHalkasi(THREE, { r: rc, y: y + h + 0.002, n, boyut: b, malz: civataMalz ?? malz, kesit }));
  g.add(civataHalkasi(THREE, { r: rc, y: y - h - 0.002, n, boyut: b * 0.9, malz: civataMalz ?? malz, kesit, ters: true }));
  return golgeli(g);
}

/** Simit geometrisi lathe açı kuralında: ekseni +Y, yarıçap R, boru r; kesitte φ ∈ [π/2, 2π] yayı.
 *  TorusGeometry (XY düzleminde θ) köşeleri (ρ, θ, z) → (ρ sin(b + θ), z, ρ cos(b + θ)): döngüsel eksen değişimi +
 *  Y çevresinde dönme, el yönü korunur (üçgen sarımı bozulmaz). */
export function simitGeo(THREE, R, r, { kesit = false, rs = 14, ts = 160 } = {}) {
  const a = kesit ? KESIT.aci : Math.PI * 2, b = kesit ? KESIT.bas : 0;
  const g = new THREE.TorusGeometry(R, r, rs, ts, a), p = g.attributes.position;
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i), y = p.getY(i), z = p.getZ(i), rho = Math.hypot(x, y);
    let th = Math.atan2(y, x); if (th < -1e-9) th += Math.PI * 2;
    p.setXYZ(i, rho * Math.sin(b + th), z, rho * Math.cos(b + th));
  }
  g.computeVertexNormals(); return g;
}

/** Kaynak dikişi: r yarıçaplı, y'de, kalın (m). */
export function kaynak(THREE, { r, y, kalin = 0.004, malz, kesit = false }) {
  const m = malz.clone(); m.normalMap = doku(THREE, 'kaynak').clone(); m.normalMap.needsUpdate = true; m.normalMap.repeat.set(Math.max(4, Math.round(r * 260)), 1); m.roughness = 0.55;
  const t = new THREE.Mesh(simitGeo(THREE, r, kalin, { kesit, rs: 8 }), m); t.position.y = y; t.castShadow = true; return t;
}

/** Takviye bandı: dikdörtgen kesitli halka (yükseklik h, kalınlık t), dış yüzeyde r'de. */
export function bant(THREE, { r, y, h = 0.03, t = 0.008, malz, kesit = false }) {
  return donel(THREE, [[y - h / 2, r], [y - h / 2, r + t], [y + h / 2, r + t], [y + h / 2, r]], malz, { kesit, seg: 128 });
}

/** Körüklü hat: noktalar boyunca boru, yarıçap dalgalı (adım ≈ 1,1·r). */
export function korukluHat(THREE, noktalar, r, malz, { genlik = 0.14 } = {}) {
  const m = hat(THREE, noktalar, r, malz, { radyal: 14 });
  const egri = m.userData.egri, L = egri.getLength(), g = m.geometry, p = g.attributes.position, uv = g.attributes.uv;
  const tmp = new THREE.Vector3(), mer = new THREE.Vector3();
  for (let i = 0; i < p.count; i++) {
    const u = uv.getX(i); egri.getPointAt(Math.min(1, Math.max(0, u)), mer);
    tmp.set(p.getX(i), p.getY(i), p.getZ(i)).sub(mer);
    const k = 1 + genlik * Math.sin(u * L / (r * 1.1) * Math.PI * 2);
    tmp.multiplyScalar(k).add(mer); p.setXYZ(i, tmp.x, tmp.y, tmp.z);
  }
  g.computeVertexNormals();
  return m;
}

/** Örgülü hat + iki uçta altıgen rakor. */
export function orguluHat(THREE, noktalar, r, malz, rakorMalz) {
  const om = malz.clone(); om.normalMap = doku(THREE, 'orgu').clone(); om.normalMap.needsUpdate = true; om.roughness = 0.42; om.metalness = 1;
  const g = new THREE.Group(), m = hat(THREE, noktalar, r, om, { radyal: 14 });
  const L = m.userData.egri.getLength(); om.normalMap.repeat.set(2, Math.max(2, Math.round(L / (r * 3))));
  g.add(m);
  const egri = m.userData.egri;
  for (const u of [0, 1]) {
    const p = egri.getPointAt(u), t = egri.getTangentAt(u);
    const rk = new THREE.Mesh(new THREE.CylinderGeometry(r * 1.55, r * 1.55, r * 3, 6), rakorMalz);
    rk.position.copy(p).addScaledVector(t, u === 0 ? r * 1.2 : -r * 1.2); rk.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), t); g.add(rk);
  }
  return golgeli(g);
}

/** Dikme a → b (dünya/yerel), boru r; uçlarda çatal + pim. */
export function dikme(THREE, a, b, r, malz, ucMalz) {
  const A = new THREE.Vector3(...a), B = new THREE.Vector3(...b), d = B.clone().sub(A), L = d.length(), q = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), d.clone().normalize());
  const g = new THREE.Group();
  const boru = new THREE.Mesh(new THREE.CylinderGeometry(r, r, L - r * 6, 16), malz); boru.position.copy(A).addScaledVector(d, 0.5); boru.quaternion.copy(q); g.add(boru);
  for (const [P, s] of [[A, 1], [B, -1]]) {
    const kol = new THREE.Mesh(new THREE.CylinderGeometry(r * 1.25, r * 1.1, r * 3, 16), ucMalz); kol.position.copy(P).addScaledVector(d, s * (r * 4.5) / L); kol.quaternion.copy(q); g.add(kol);
    const catal = new THREE.Mesh(new THREE.BoxGeometry(r * 2.6, r * 2.2, r * 1.4), ucMalz); catal.position.copy(P).addScaledVector(d, s * (r * 1.6) / L); catal.quaternion.copy(q); g.add(catal);
    const pim = new THREE.Mesh(new THREE.CylinderGeometry(r * 0.55, r * 0.55, r * 3.2, 12), ucMalz); pim.position.copy(P); pim.quaternion.copy(q); pim.rotateZ(Math.PI / 2); g.add(pim);
  }
  return golgeli(g);
}

/** Simit manifold: yarıçap R, boru r, y'de; n besleme ağzı (kısa boru, agizYon yönünde). Kesit dilimi boşaltılır. */
export function manifold(THREE, { R, r, y, malz, kesit = false, n = 0, agizBoy = 0.05, agizR = null, agizYon = -1 }) {
  const g = new THREE.Group();
  const t = new THREE.Mesh(simitGeo(THREE, R, r, { kesit, rs: 18 }), malz); t.position.y = y; g.add(t);
  if (n) g.add(daireDizisi(THREE, (() => { const c = new THREE.CylinderGeometry(agizR ?? r * 0.5, agizR ?? r * 0.5, agizBoy, 10); c.translate(0, agizYon * agizBoy / 2, 0); return c; })(), malz, { n, r: R, y, kesit }));
  return golgeli(g);
}

/** Kısa düz boru (iki nokta arası silindir). */
export function boru(THREE, a, b, r, malz, seg = 14) {
  const A = new THREE.Vector3(...a), B = new THREE.Vector3(...b), d = B.clone().sub(A);
  const m = new THREE.Mesh(new THREE.CylinderGeometry(r, r, d.length(), seg), malz);
  m.position.copy(A).addScaledVector(d, 0.5); m.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), d.normalize());
  m.castShadow = true; m.receiveShadow = true; return m;
}

/** Profil boyunca dışa ötelenmiş [y, r] (malzeme.mjs normaldenOtele'nin [y, r] karşılığı). */
export function otele(prof, t) {
  return prof.map((p, i) => {
    const a = prof[Math.max(0, i - 1)], b = prof[Math.min(prof.length - 1, i + 1)];
    let dy = b[0] - a[0], dr = b[1] - a[1]; const L = Math.hypot(dy, dr) || 1; dy /= L; dr /= L;
    let ny = -dr, nr = dy; if (nr < 0) { ny = -ny; nr = -nr; }
    return [p[0] + ny * t, p[1] + nr * t];
  });
}
/** Kontur [x, r] → profil [y, r] (y = −x). */
export const yProf = (pts, dy = 0) => pts.map(([x, r]) => [-x + dy, r]);
