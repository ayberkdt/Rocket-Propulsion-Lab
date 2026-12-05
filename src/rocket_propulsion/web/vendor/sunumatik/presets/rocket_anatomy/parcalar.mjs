/* ROKET ANATOMİSİ — three parça kurucuları. Ölçüler arac.mjs'ten (metre); three'de y = araç z ekseni.
 *
 * Kesit: dönel gövdeler latheY (core/geometry-axis, +Y ekseni) ile 360° − KESIT açısında çizilir; açılan dilim kameraya bakar (+Z, φ = 0).
 * Her katmanın iki kesit yüzü meridyen düzleminde ayrıca üçgenlenir ve köşe renkleri SICAKLIKTAN gelir (arac.isil):
 * kesitte görülen renk bir süs değil, o noktadaki hesaplanmış sıcaklıktır. Katman kalınlıkları görünürlük için
 * büyütülür (GORSEL_KALINLIK); gerçek değerler etikette yazar. */
import * as A from './arac.mjs';
import { latheY, latheGeoY, cylGeoY, pahliKutuGeo } from '../core/geometry-axis.mjs';
import * as D from './dokular.mjs';

export const KESIT = Math.PI * 0.62;            // açılan dilim (≈ 112°)
export const GORSEL_KALINLIK = { duvar: 0.035, kopuk: 0.07, kabuk: 0.05 };

export function kurucu(THREE) {
  const V2 = (r, z) => new THREE.Vector2(Math.max(0, r), z);
  const tohum = s => () => { s = (s * 16807) % 2147483647; return s / 2147483647; };
  const c255 = h => [(h >> 16) & 255, (h >> 8) & 255, h & 255], karis = (a, b, t) => a.map((x, i) => x + (b[i] - x) * Math.max(0, Math.min(1, t)));

  /* ── dokular (dokular.mjs): yükseklikten normal + renk + pürüzlülük; hepsi dikişsiz ── */
  const Y = D.YUKSEKLIK, gur = D.izgaraOrnek(D.yukseklik(D.fbm(8, 4, 77), 128, 128), 128), Hmli = D.yukseklik(Y.mli({ n: 4 }), 256, 256);   // gürültü bir kez; MLI yüksekliği altın ve gümüşte ortak
  const T = {
    boya: D.dokuKur(THREE, { f: Y.boya({ nv: 2, perçin: 72 }), w: 512, h: 512, guc: 6, purus: (h, u, v) => 0.3 + 0.12 * gur(u, v) }),
    izogrid: D.dokuKur(THREE, { f: Y.izogrid({ nu: 6, nv: 3 }), w: 512, h: 512, guc: 9, purus: h => 0.55 - 0.25 * h }),
    kopuk: D.dokuKur(THREE, { f: Y.kopuk(), w: 256, h: 256, guc: 3, renk: (h, u, v) => karis(c255(0xa9561f), c255(0xd88a45), 0.25 + 0.75 * h + 0.25 * (gur(u, v) - 0.5)), purus: () => 0.92 }),
    karbon: D.dokuKur(THREE, { f: Y.dimi({ n: 16 }), w: 256, h: 256, guc: 4, renk: h => karis([18, 19, 22], [58, 61, 68], (h - 0.35) * 1.6), purus: h => 0.42 - 0.12 * h }),
    mli: D.dokuKur(THREE, { H: Hmli, w: 256, h: 256, guc: 3.5, tekrar: [0.7, 0.7], renk: (h, u, v) => karis(c255(0xb07a22), c255(0xf3cd6c), 0.35 + 0.65 * h + 0.3 * (gur(u, v) - 0.5)), purus: h => 0.18 + 0.2 * (1 - h) }),
    mliGumus: D.dokuKur(THREE, { H: Hmli, w: 256, h: 256, guc: 3, tekrar: [0.8, 0.8], renk: h => karis([150, 154, 160], [235, 238, 242], 0.4 + 0.6 * h), purus: h => 0.15 + 0.2 * (1 - h) }),
    hucre: D.dokuKur(THREE, { f: Y.hucre({ n: 4 }), w: 512, h: 512, guc: 3, tekrar: [1.6, 1.6],
      renk: (h, u, v) => { const fu = (u * 4) % 1, fv = (v * 4) % 1, bara = Math.abs(fv - 0.33) < 0.006 || Math.abs(fv - 0.67) < 0.006, parmak = Math.abs((fu * 40) % 1 - 0.5) < 0.04;
        return h < 0.5 ? [196, 200, 206] : bara ? [205, 210, 218] : parmak ? [44, 70, 128] : karis([12, 26, 66], [26, 48, 104], gur(u * 3, v * 3)); },
      purus: h => (h < 0.5 ? 0.4 : 0.12) }),
    kapitone: D.dokuKur(THREE, { f: Y.kapitone(), w: 256, h: 256, guc: 3, renk: (h, u, v) => karis([150, 154, 160], [214, 216, 220], 0.4 + 0.6 * h + 0.2 * (gur(u, v) - 0.5)), purus: () => 0.95 }),
    sarim: D.dokuKur(THREE, { f: Y.sarim(), w: 512, h: 256, guc: 3, tekrar: [3, 2], renk: h => karis([20, 21, 24], [62, 64, 70], h), purus: h => 0.35 - 0.1 * h }),
    boru: D.dokuKur(THREE, { f: Y.boru({ n: 64 }), w: 512, h: 32, guc: 4, purus: h => 0.58 - 0.16 * h }),
    osr: D.dokuKur(THREE, { f: Y.osr({ n: 8 }), w: 512, h: 512, guc: 4, tekrar: [1.5, 1.5], renk: (h, u, v) => { const t = gur(Math.floor(u * 8) / 8 + 0.03, Math.floor(v * 8) / 8 + 0.03); return h < 0.5 ? [70, 72, 76] : karis([200, 206, 214], [236, 240, 246], t); }, purus: h => (h < 0.5 ? 0.6 : 0.04) }),
    gurultu: D.dokuKur(THREE, { f: Y.gurultu({ n: 16 }), w: 256, h: 256, guc: 1.5, purus: h => 0.3 + 0.25 * h }),
  };

  /* ── malzemeler: karo = { u, v } metre başına döşeme (torna yay uzunluğu UV'si) ya da { n, v } çevre boyunca n × 32 boru ── */
  /* MeshStandard; yalnız araç boyası Physical (clearcoat): beyaz boyayı ortamı yansıtan cila katmanı beyaz gösterir, tek program ailesi */
  const std = o => new THREE.MeshStandardMaterial(o), fiz = ({ clearcoat, clearcoatRoughness, ...o }) => std(o);
  const kar = (m, karo) => { m.userData.karo = karo; return m; };
  const N2 = (k = 1) => new THREE.Vector2(k, k);
  const M = {
    boya: kar(new THREE.MeshPhysicalMaterial({ color: 0xf3f1ec, roughness: 1, roughnessMap: T.boya.purus, normalMap: T.boya.normal, normalScale: N2(0.55), clearcoat: 0.45, clearcoatRoughness: 0.22 }), { u: 2.4, v: 4.6 }),
    boyaIc: kar(std({ color: 0xb9bec6, roughness: 1, roughnessMap: T.izogrid.purus, metalness: 0.75, normalMap: T.izogrid.normal, normalScale: N2(1.1), side: THREE.BackSide }), { u: 1.1, v: 0.95 }),
    kopuk: kar(std({ color: 0xffffff, map: T.kopuk.renk, roughness: 0.92, normalMap: T.kopuk.normal, normalScale: N2(1.4) }), { u: 0.9, v: 0.9 }),
    alu: kar(std({ color: 0xc9ced5, roughness: 1, roughnessMap: T.gurultu.purus, metalness: 0.92, normalMap: T.gurultu.normal, normalScale: N2(0.15) }), { u: 1.5, v: 1.5 }),
    aluIc: kar(std({ color: 0xaab1ba, roughness: 1, roughnessMap: T.izogrid.purus, metalness: 0.88, normalMap: T.izogrid.normal, normalScale: N2(1.6), side: THREE.BackSide }), { u: 0.9, v: 0.78 }),
    aluKoyu: std({ color: 0x80878f, roughness: 0.42, metalness: 0.88 }),
    titan: std({ color: 0xa3a8af, roughness: 0.32, metalness: 0.92 }),
    celik: std({ color: 0x6d7279, roughness: 0.38, metalness: 0.9 }),
    karbon: kar(fiz({ color: 0xffffff, map: T.karbon.renk, roughness: 1, roughnessMap: T.karbon.purus, metalness: 0.1, normalMap: T.karbon.normal, normalScale: N2(0.6), clearcoat: 0.8, clearcoatRoughness: 0.12 }), { u: 0.16, v: 0.16 }),
    bakir: std({ color: 0xc98550, roughness: 0.3, metalness: 0.9, emissive: 0x2a1205, emissiveIntensity: 0.4 }),
    bakirIc: std({ color: 0xe39a5c, roughness: 0.3, metalness: 0.85, emissive: 0x5a2a0c, emissiveIntensity: 0.6, side: THREE.BackSide }),
    cidar: std({ color: 0x2c3036, roughness: 0.42, metalness: 0.75, side: THREE.DoubleSide }),
    /* rejeneratif çan dışı: boru duvarı, köşe rengiyle ısıl ton (boğazda bronz, ağızda koyu mavi-gri) */
    can: kar(std({ color: 0xffffff, vertexColors: true, roughness: 1, roughnessMap: T.boru.purus, metalness: 0.72, normalMap: T.boru.normal, normalScale: N2(0.7) }), { n: 2, v: 6 }),
    boruIc: kar(std({ color: 0xb07b4e, roughness: 1, roughnessMap: T.boru.purus, metalness: 0.9, normalMap: T.boru.normal, normalScale: N2(0.9), side: THREE.BackSide }), { n: 2, v: 6 }),
    osr: fiz({ color: 0xffffff, map: T.osr.renk, roughness: 1, roughnessMap: T.osr.purus, metalness: 0.15, normalMap: T.osr.normal, normalScale: N2(0.6), clearcoat: 1, clearcoatRoughness: 0.03 }),   // ikinci yüzey aynası: kuvars camın altında gümüş — beyaz ve cam parlak
    petek: std({ color: 0x8d9299, roughness: 0.55, metalness: 0.6 }),
    beyazBoya: fiz({ color: 0xf4f2ed, roughness: 0.35, clearcoat: 0.5, clearcoatRoughness: 0.2, side: THREE.DoubleSide }),
    niyobyum: std({ vertexColors: true, roughness: 0.3, metalness: 0.92, side: THREE.DoubleSide, normalMap: T.gurultu.normal, normalScale: N2(0.12) }),
    lox: fiz({ color: 0x3b6df0, roughness: 0.08, transparent: true, opacity: 0.88, emissive: 0x0b2160, emissiveIntensity: 0.55, clearcoat: 1 }),
    rp1: fiz({ color: 0xd1a14a, roughness: 0.1, transparent: true, opacity: 0.86, emissive: 0x3a2508, emissiveIntensity: 0.4, clearcoat: 1 }),
    bosluk: fiz({ color: 0x9fb8e8, roughness: 0.2, transparent: true, opacity: 0.12, depthWrite: false }),
    altin: std({ color: 0xffffff, map: T.mli.renk, roughness: 1, roughnessMap: T.mli.purus, metalness: 1, normalMap: T.mli.normal, normalScale: N2(1.3) }),
    gumus: std({ color: 0xffffff, map: T.mliGumus.renk, roughness: 1, roughnessMap: T.mliGumus.purus, metalness: 1, normalMap: T.mliGumus.normal, normalScale: N2(1.1) }),
    hucre: fiz({ color: 0xffffff, map: T.hucre.renk, roughness: 1, roughnessMap: T.hucre.purus, metalness: 0.35, normalMap: T.hucre.normal, normalScale: N2(0.8), clearcoat: 1, clearcoatRoughness: 0.05 }),
    beyazPanel: std({ color: 0xeceae4, roughness: 0.5 }),
    battaniye: kar(std({ color: 0xffffff, map: T.kapitone.renk, roughness: 0.95, normalMap: T.kapitone.normal, normalScale: N2(1.5), side: THREE.BackSide }), { u: 2.6, v: 1.9 }),
    copv: fiz({ color: 0xffffff, map: T.sarim.renk, roughness: 1, roughnessMap: T.sarim.purus, metalness: 0.15, normalMap: T.sarim.normal, normalScale: N2(0.8), clearcoat: 0.9, clearcoatRoughness: 0.15 }),
    kesit: std({ vertexColors: true, roughness: 0.75, side: THREE.DoubleSide }),
    rp1Kesit: std({ color: 0xc8933c, roughness: 0.3, metalness: 0.05, emissive: 0x2e1c05, emissiveIntensity: 0.5, side: THREE.DoubleSide }),
    kesitSabit: std({ color: 0xb9b2a4, roughness: 0.8, side: THREE.DoubleSide }),
    kirmizi: std({ color: 0xc8322b, roughness: 0.5 }),
    siyah: std({ color: 0x15171a, roughness: 0.5, metalness: 0.3 }),
    kabloYolu: kar(fiz({ color: 0xe6e3dc, roughness: 1, roughnessMap: T.boya.purus, normalMap: T.boya.normal, normalScale: N2(0.4), clearcoat: 0.3 }), { u: 0.6, v: 1.2 }),
    kalkan: kar(std({ color: 0x5a4a3e, map: T.kopuk.renk, roughness: 0.9, normalMap: T.kopuk.normal, normalScale: N2(1) }), { u: 0.5, v: 0.5 }),
  };

  /* ── geometri yardımcıları ── */
  const fiAc = kesit => (kesit ? [KESIT / 2, 2 * Math.PI - KESIT] : [0, 2 * Math.PI]);
  /** latheY, profil [[r, z]] (z → y); profil sırası yardımcıda düzeltilir */
  const torna = (P, mat, { kesit = false, seg = 120 } = {}) => { const [a, b] = fiAc(kesit); const m = latheY(P.map(([r, z]) => V2(r, z)), seg, mat, a, b); yayUV(m.geometry, seg, b, mat.userData.karo); m.castShadow = m.receiveShadow = true; return m; };
  /** lathe UV'si yay uzunluğundan: v = s / karo.v (metre), u = açı · Rmaks / karo.u — doku yüzeyde gerilmez; karo.n verilirse çevrede n × 32 boru */
  function yayUV(geo, seg, phiL, karo) {
    if (!karo) return;
    const pos = geo.attributes.position, uv = geo.attributes.uv, n = pos.count / (seg + 1), s = [0];
    let rMax = 0;
    for (let j = 0; j < n; j++) { const r = Math.hypot(pos.getX(j), pos.getZ(j)); rMax = Math.max(rMax, r); if (j) s.push(s[j - 1] + Math.hypot(r - Math.hypot(pos.getX(j - 1), pos.getZ(j - 1)), pos.getY(j) - pos.getY(j - 1))); }
    const nu = karo.n ? karo.n * phiL / (2 * Math.PI) : Math.max(1, Math.round(phiL * rMax / karo.u));
    for (let i = 0; i <= seg; i++) for (let j = 0; j < n; j++) uv.setXY(i * n + j, i / seg * nu, s[j] / karo.v);
    uv.needsUpdate = true;
  }
  /** meridyen düzleminde kesit yüzü: dış profil + ters iç profil; köşe sıcaklığı T(r, z, dis) */
  function kesitYuzu(dis, ic, fi, sicaklik, mat = M.kesit) {
    const kont = [...dis, ...[...ic].reverse()].map(([r, z]) => V2(r, z));
    const ucgen = THREE.ShapeUtils.triangulateShape(kont, []);
    const pos = [], renk = [], s = Math.sin(fi), c = Math.cos(fi), nd = dis.length;
    kont.forEach((p, i) => { pos.push(p.x * s, p.y, p.x * c); const T = sicaklik ? sicaklik(i < nd ? 'dis' : 'ic', p.x, p.y) : 290; renk.push(...A.sicaklikRenk(T)); });
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(renk, 3)); g.setIndex(ucgen.flat()); g.computeVertexNormals();
    return new THREE.Mesh(g, mat);
  }
  /** kalınlıklı dönel kabuk: dış yüz, iç yüz, kesitte iki yüz */
  function kabuk(dis, ic, disMat, icMat, { kesit = false, sicaklik = null, kesitMat = M.kesit, seg = 120 } = {}) {
    const g = new THREE.Group();
    g.add(torna(dis, disMat, { kesit, seg }), torna(ic, icMat, { kesit, seg }));
    if (kesit) { const [a, b] = fiAc(true); g.add(kesitYuzu(dis, ic, a, sicaklik, kesitMat), kesitYuzu(dis, ic, a + b, sicaklik, kesitMat)); }
    return g;
  }
  const kaydir = (P, d) => P.map(([r, z]) => [r - d, z]);
  const silindir = (r0, r1, h, mat, seg = 32) => { const m = new THREE.Mesh(cylGeoY(r1, r0, h, seg), mat); m.castShadow = m.receiveShadow = true; return m; };
  const kutu = (w, h, d, mat, pah = Math.min(0.012, Math.min(w, h, d) * 0.25)) => { const m = new THREE.Mesh(Array.isArray(mat) ? new THREE.BoxGeometry(w, h, d) : pahliKutuGeo(w, h, d, pah), mat); m.castShadow = m.receiveShadow = true; return m; };
  const boru = (noktalar, r, mat, seg = 64) => { const m = new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(noktalar.map(p => new THREE.Vector3(...p))), seg, r, 12), mat); m.castShadow = true; return m; };
  const halka = (R, r, mat, y = 0, seg = 96) => { const m = new THREE.Mesh(new THREE.TorusGeometry(R, r, 10, seg), mat); m.rotation.x = Math.PI / 2; m.position.y = y; m.castShadow = true; return m; };
  const at = (o, x, y, z) => { o.position.set(x, y, z); return o; };
  /** cıvata halkası: R yarıçapında, y yüksekliğinde n altıgen baş (InstancedMesh); [fi0, fi0 + dfi] açı aralığında (kesitte boşluğu atlar) */
  const _bas = cylGeoY(1, 1, 1, 6);
  function civataHalkasi(R, y, n, { r = 0.011, h = 0.009, kesit = false, mat = M.titan, yon = 'radyal' } = {}) {   // yon: radyal (gövde flanşı) | yukari | asagi (kapak flanşı)
    const [a, b] = fiAc(kesit), im = new THREE.InstancedMesh(_bas, mat, n), q = new THREE.Quaternion(), Y = new THREE.Vector3(0, 1, 0), m4 = new THREE.Matrix4();
    for (let i = 0; i < n; i++) { const f = a + b * (i + 0.5) / n, d = new THREE.Vector3(Math.sin(f), 0, Math.cos(f)), e = yon === 'radyal' ? d : new THREE.Vector3(0, yon === 'yukari' ? 1 : -1, 0); q.setFromUnitVectors(Y, e); m4.compose(d.clone().multiplyScalar(yon === 'radyal' ? R + h / 2 : R).setY(y + (yon === 'radyal' ? 0 : e.y * h / 2)), q, new THREE.Vector3(r, h, r)); im.setMatrixAt(i, m4); }
    return im;   // cıvatalar gölge atmaz: ayrı instancing derinlik programı ilk kareye saniye ekliyordu, gölgede seçilmezler
  }
  /** düz çizgi boyunca cıvata dizisi (kaporta rayı gibi): p0 → p1, normal yönünde dışa bakar */
  function civataDizisi(p0, p1, n, normal, { r = 0.01, h = 0.008, mat = M.titan } = {}) {
    const im = new THREE.InstancedMesh(_bas, mat, n), q = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), new THREE.Vector3(...normal).normalize()), m4 = new THREE.Matrix4(), A0 = new THREE.Vector3(...p0), A1 = new THREE.Vector3(...p1);
    for (let i = 0; i < n; i++) { m4.compose(A0.clone().lerp(A1, (i + 0.5) / n), q, new THREE.Vector3(r, h, r)); im.setMatrixAt(i, m4); }
    return im;   // cıvatalar gölge atmaz: ayrı instancing derinlik programı ilk kareye saniye ekliyordu, gölgede seçilmezler
  }
  /** gövde işareti: R yarıçaplı yüzeyin 4 mm dışında kavisli şerit; yazı eksen boyunca (aşağıdan yukarı okunur).
   *  fi: şeridin ortasının açısı (lathe φ: x = r sin φ, z = r cos φ), genislik metre (yay boyu), [z0, z1] eksen aralığı */
  function isaret(R, z0, z1, fi, genislik, yazi, { renk = '#2b2e33', agirlik = 700, iz = 0.14 } = {}) {
    const L = z1 - z0, dfi = genislik / R, c = document.createElement('canvas'), olc = 128;   // 128 px / metre
    c.width = Math.max(16, Math.round(genislik * olc)); c.height = Math.round(L * olc);
    const g = c.getContext('2d'); g.translate(c.width / 2, c.height / 2); g.rotate(-Math.PI / 2);
    g.fillStyle = renk; g.textAlign = 'center'; g.textBaseline = 'middle'; g.font = `${agirlik} ${Math.round(c.width * 0.78)}px "Space Grotesk Deck", system-ui, sans-serif`;
    if ('letterSpacing' in g) g.letterSpacing = `${Math.round(c.width * iz)}px`;
    g.fillText(yazi, 0, 0);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
    const m = new THREE.Mesh(cylGeoY(R + 0.004, R + 0.004, L, 48, true, fi - dfi / 2, dfi), new THREE.MeshStandardMaterial({ map: t, transparent: true, roughness: 0.4, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2 }));
    m.position.y = (z0 + z1) / 2; m.renderOrder = 2; return m;
  }
  /** ısıl ton: köşe rengi y'ye göre duraklar arasında (u = 0 üst, 1 alt); çan boğazı bronz-altın, ağız koyu mavi-gri */
  const ISIL_TON = [[0, [0.55, 0.38, 0.22]], [0.16, [0.42, 0.3, 0.24]], [0.36, [0.17, 0.175, 0.19]], [0.86, [0.14, 0.15, 0.17]], [1, [0.22, 0.24, 0.3]]];
  function isiTonu(m, duraklar = ISIL_TON) {
    const pos = m.geometry.attributes.position, renk = []; let y0 = Infinity, y1 = -Infinity;
    for (let i = 0; i < pos.count; i++) { y0 = Math.min(y0, pos.getY(i)); y1 = Math.max(y1, pos.getY(i)); }
    for (let i = 0; i < pos.count; i++) { const u = (y1 - pos.getY(i)) / (y1 - y0 || 1), k = duraklar.findIndex(d => d[0] >= u), [u0, c0] = duraklar[Math.max(0, k - 1)], [u1, c1] = duraklar[Math.max(0, k)], t = u1 > u0 ? (u - u0) / (u1 - u0) : 0; renk.push(...c0.map((c, q) => c + (c1[q] - c) * t)); }
    m.geometry.setAttribute('color', new THREE.Float32BufferAttribute(renk, 3)); return m;
  }

  /* ══ TANK: Al-Li duvar + SOFI + sıvı + boşluk gazı; kesit yüzleri ısıl çözümden ══ */
  function tank(id, { kesit = true, kopuk = true, sivi = true, ayrinti = true, kalinlik = null } = {}) {
    const g = new THREE.Group(), I = A.isil(), K = { ...GORSEL_KALINLIK, ...(kalinlik ?? {}) }, lox = /lox/.test(id), s = A.sivi(id), G = A.tankGeo(id);
    const Tic = lox ? I.Tic : 288, Tduvar = lox ? I.Tduvar : 288, Tdis = lox ? I.Tdis : 290;
    const duvarDis = A.tankProfil(id), duvarIc = A.tankProfil(id, { ic: K.duvar });
    const T = (k, Ti, To) => (yuz => (yuz === 'dis' ? To : Ti));
    const duvar = kabuk(duvarDis, duvarIc, kopuk ? M.alu : M.boya, M.aluIc, { kesit, sicaklik: T('duvar', Tic, Tduvar) }); g.add(duvar); g.userData.duvar = duvar;
    if (kopuk && lox) {
      const kd = A.tankProfil(id, { ic: -K.kopuk });
      const kp = kabuk(kd, duvarDis, M.kopuk, M.kopuk, { kesit, sicaklik: T('kopuk', Tduvar, Tdis) }); g.add(kp); g.userData.kopuk = kp;
    }
    if (sivi) {
      const ic = A.tankProfil(id, { ic: K.duvar + 0.004 }), alt = ic.filter(([, z]) => z <= s.seviye);
      const ust = ic.find(([, z]) => z > s.seviye), son = alt.at(-1), u = (s.seviye - son[1]) / (ust[1] - son[1]), rS = son[0] + (ust[0] - son[0]) * u;
      const P = [...alt, [rS, s.seviye], [0, s.seviye]], mat = lox ? M.lox : M.rp1;
      const sv = torna(P, mat, { kesit }); g.add(sv); g.userData.siviMesh = sv;
      if (kesit) { const [a, b] = fiAc(true); for (const fi of [a, a + b]) g.add(kesitYuzu(P, [], fi, () => Tic, lox ? M.kesit : M.rp1Kesit)); }   // RP-1 ≈ 288 K beyaza düşer; sıvı kendi renginde
      /* boşluk gazı (ullage): sıvı yüzeyinin üstü, çok saydam */
      const usttek = ic.filter(([, z]) => z > s.seviye);
      g.add(torna([[0, s.seviye], [rS, s.seviye], ...usttek], M.bosluk, { kesit }));
      g.userData.seviye = s.seviye; g.userData.sivi = s;
    }
    if (ayrinti) {
      /* çevresel kaynak bantları (silindir–kubbe birleşimleri) */
      for (const z of [G.sil0, G.sil1]) g.add(halka(G.R + (kopuk && lox ? K.kopuk : 0) + 0.004, 0.012, M.aluKoyu, z));
      /* kutup bağlantıları: üstte basınçlandırma flanşı + boru ağzı, altta çıkış flanşı; flanşlar cıvatalı */
      const dis = kopuk && lox ? K.kopuk : 0, Rf = Math.min(0.32, G.R * 0.17);
      g.add(at(silindir(Rf, Rf, 0.06, M.alu, 48), 0, G.z1 + dis + 0.02, 0), civataHalkasi(Rf - 0.035, G.z1 + dis + 0.05, 16, { r: 0.012, h: 0.012, yon: 'yukari' }));
      const agiz = silindir(0.07, 0.07, 0.22, M.titan, 24); agiz.position.set(0, G.z1 + dis + 0.16, 0); g.add(agiz, at(silindir(0.1, 0.1, 0.03, M.titan, 24), 0, G.z1 + dis + 0.27, 0));
      g.add(at(silindir(Rf * 1.15, Rf * 1.15, 0.06, M.alu, 48), 0, G.z0 - dis - 0.02, 0), civataHalkasi(Rf * 1.15 - 0.035, G.z0 - dis - 0.05, 20, { r: 0.012, h: 0.012, yon: 'asagi' }));
    }
    g.userData.geo = G;
    return g;
  }
  /* LOX tankı iç donanımı: çalkalanma perdeleri, girdap önleyici, helyum COPV'leri, tahliye/emniyet vanası */
  function loxIc(id, { kesit = true } = {}) {
    const g = new THREE.Group(), G = A.tankGeo(id), r0 = G.R - 0.26, r1 = G.R - GORSEL_KALINLIK.duvar - 0.01;
    for (let z = G.sil0 + 2.4; z < G.sil1 - 1; z += 3.2) { const [a, b] = fiAc(kesit); const m = new THREE.Mesh(new THREE.RingGeometry(r0, r1, 96, 1, a, b), M.aluKoyu); m.rotation.x = -Math.PI / 2; m.position.y = z; m.material.side = THREE.DoubleSide; g.add(m); }
    const avb = new THREE.Group(); for (let i = 0; i < 4; i++) { const p = kutu(0.7, 0.32, 0.02, M.aluKoyu); p.rotation.y = i * Math.PI / 4; avb.add(p); } avb.position.y = G.z0 + 0.32; g.add(avb);
    return g;
  }
  function copv(R = 0.5) {
    const g = new THREE.Group(), s = new THREE.Mesh(new THREE.SphereGeometry(R, 48, 32), M.copv); s.castShadow = true; g.add(s);
    for (const y of [-0.55, 0, 0.55]) g.add(halka(R * Math.sqrt(1 - y * y), 0.012, M.aluKoyu, y * R));
    g.add(at(silindir(0.07, 0.07, 0.18, M.titan, 16), 0, R + 0.06, 0), at(silindir(0.07, 0.07, 0.18, M.titan, 16), 0, -R - 0.06, 0));
    return g;
  }
  function vana(z) {
    const g = new THREE.Group(); g.add(at(silindir(0.16, 0.16, 0.3, M.titan, 24), 0, z + 0.15, 0), at(silindir(0.22, 0.22, 0.06, M.aluKoyu, 24), 0, z + 0.03, 0));
    g.add(boru([[0, z + 0.25, 0], [0.1, z + 0.5, 0], [0.5, z + 0.62, 0], [0.9, z + 0.6, 0]], 0.05, M.titan, 32));
    return g;
  }

  /* ══ MOTORLAR ══ */
  /** S1 deniz seviyesi motoru: rejeneratif soğutmalı çan (iç yüzde boru dokusu), oda, enjektör, turbopompa, gaz üreteci,
   *  egzoz kanalı, iki kardan eyleyicisi. Kök orijini = yatak düzlemi (çanın üstü), çan −y yönünde. parcali: alt grupları ayrı döndür */
  function motorS1({ parcali = false } = {}) {
    const P = A.motorProfil('s1'), g = new THREE.Group(), alt = {};
    const dis = P.P.map(([r, y]) => [r + 0.012, y]), ic = P.P;
    const can = new THREE.Group(); can.add(isiTonu(torna(dis, M.can, { seg: 160 })), torna(ic, M.boruIc, { seg: 160 })); can.add(halka(P.Re + 0.012, 0.014, M.aluKoyu, P.P.at(-1)[1]));
    for (let k = 1; k <= 3; k++) { const i = Math.round(P.P.length * (0.45 + 0.17 * k)), [r, y] = P.P[Math.min(i, P.P.length - 1)]; can.add(halka(r + 0.018, 0.012, M.celik, y)); }
    /* yakıt giriş manifoldu: çanın alt dörtte birinde kalın torus; boğaz üstünde ikinci (dönüş) manifoldu; ikisini bağlayan dört besleme borusu */
    { const im = P.P[Math.round(P.P.length * 0.8)], ib = P.P[Math.round(P.P.length * 0.47)];
      can.add(halka(im[0] + 0.035, 0.03, M.celik, im[1], 96), halka(ib[0] + 0.03, 0.022, M.celik, ib[1], 64));
      for (let i = 0; i < 4; i++) { const f = i * Math.PI / 2 + Math.PI / 4; can.add(boru([[Math.sin(f) * (im[0] + 0.06), im[1], Math.cos(f) * (im[0] + 0.06)], [Math.sin(f) * ((im[0] + ib[0]) / 2 + 0.09), (im[1] + ib[1]) / 2, Math.cos(f) * ((im[0] + ib[0]) / 2 + 0.09)], [Math.sin(f) * (ib[0] + 0.05), ib[1], Math.cos(f) * (ib[0] + 0.05)]], 0.014, M.celik, 24)); } }
    const yb = P.P[0][1], bogazI = P.P.reduce((m, p, i, l) => (p[0] < l[m][0] ? i : m), 0);
    /* yanma odası: dış ceket + bakır astar; tek motor görünümünde (parcali) çeyrek kesitle astar görünür */
    const odaP = P.P.slice(0, bogazI + 1), oda = new THREE.Group(); oda.add(kabuk(odaP.map(([r, y]) => [r + 0.03, y]), odaP, M.bakir, M.bakirIc, { kesit: parcali, kesitMat: M.kesitSabit }));
    /* enjektör: flanş (cıvatalı), LOX kubbesi, kubbe üstünde kardan bloğu (çapraz mafsal) ve iki ana valf gövdesi */
    const enj = new THREE.Group(); enj.add(at(silindir(P.P[0][0] + 0.05, P.P[0][0] + 0.05, 0.05, M.celik, 64), 0, yb + 0.025, 0), at(silindir(P.P[0][0] + 0.02, P.P[0][0] * 0.9, 0.1, M.titan, 48), 0, yb + 0.1, 0), at(new THREE.Mesh(new THREE.SphereGeometry(P.P[0][0] * 0.85, 48, 20, 0, Math.PI * 2, 0, Math.PI / 2), M.titan), 0, yb + 0.15, 0));
    enj.add(civataHalkasi(P.P[0][0] + 0.035, yb + 0.05, 24, { r: 0.009, h: 0.01 }));
    { const kb = new THREE.Group(); kb.add(kutu(0.16, 0.12, 0.16, M.celik)); const mil = silindir(0.03, 0.03, 0.26, M.titan, 16); mil.rotation.z = Math.PI / 2; const mil2 = silindir(0.03, 0.03, 0.26, M.titan, 16); mil2.rotation.x = Math.PI / 2; kb.add(mil, mil2); kb.position.set(0, yb + P.P[0][0] * 0.85 + 0.2, 0); enj.add(kb); }
    for (const [x, z] of [[0.17, 0.12], [-0.15, 0.14]]) { const v = new THREE.Group(); v.add(silindir(0.045, 0.045, 0.12, M.titan, 24), at(kutu(0.07, 0.06, 0.09, M.aluKoyu), 0, 0.09, 0)); v.position.set(x, yb + 0.2, z); enj.add(v); }
    /* turbopompa yan tarafta: türbin + iki pompa salyangozu */
    /* turbopompa: ortak mil gövdesi; üstte LOX pompası salyangozu, ortada RP-1 pompası salyangozu (tanjant çıkış ağızlı), altta türbin ve egzoz flanşı */
    const tp = new THREE.Group(); tp.add(silindir(0.1, 0.1, 0.46, M.aluKoyu, 40));
    for (const [y, R, r, mat] of [[0.15, 0.13, 0.055, M.titan], [-0.06, 0.12, 0.05, M.titan]]) { tp.add(at(halka(R, r, mat, 0, 64), 0, y, 0)); const agiz = silindir(r * 0.8, r * 0.8, 0.16, mat, 20); agiz.rotation.z = Math.PI / 2; agiz.position.set(R + 0.06, y, R * 0.6); tp.add(agiz); }
    tp.add(at(silindir(0.07, 0.07, 0.07, M.celik, 24), 0, 0.3, 0), at(silindir(0.05, 0.05, 0.08, M.titan, 24), 0, 0.37, 0));      // LOX girişi
    tp.add(at(silindir(0.13, 0.11, 0.1, M.celik, 40), 0, -0.22, 0), at(silindir(0.08, 0.06, 0.12, M.bakir, 24), 0, -0.32, 0)); tp.add(civataHalkasi(0.13, -0.18, 16, { r: 0.008, h: 0.008 }));;
    tp.position.set(0.32, yb + 0.05, 0.05); tp.rotation.z = -0.25;
    const gu = new THREE.Group(); gu.add(silindir(0.05, 0.05, 0.22, M.bakir, 20)); gu.position.set(0.2, yb - 0.08, -0.22);
    const egz = new THREE.Group(); egz.add(boru([[0.36, yb - 0.18, 0.05], [0.42, yb - 0.5, 0.1], [0.38, yb - 0.95, 0.12], [0.34, yb - 1.1, 0.1]], 0.045, M.celik, 40), at(halka(0.052, 0.012, M.titan, 0, 24), 0.36, yb - 0.2, 0.05), at(new THREE.Mesh(cylGeoY(0.045, 0.07, 0.12, 24, true), M.cidar), 0.335, yb - 1.17, 0.1));
    const kardan = new THREE.Group(); for (const a of [0, Math.PI / 2]) { const e = new THREE.Group(); e.add(silindir(0.035, 0.035, 0.38, M.celik, 20), at(silindir(0.02, 0.02, 0.22, M.titan, 12), 0, -0.26, 0), at(kutu(0.07, 0.1, 0.06, M.aluKoyu), 0.045, 0.08, 0), at(halka(0.028, 0.009, M.titan, 0, 20), 0, 0.21, 0), at(halka(0.022, 0.008, M.titan, 0, 20), 0, -0.38, 0), at(silindir(0.04, 0.04, 0.02, M.titan, 20), 0, -0.17, 0)); e.position.set(0.2 * Math.cos(a), yb + 0.02, 0.2 * Math.sin(a)); e.rotation.z = Math.cos(a) * -0.5; e.rotation.x = Math.sin(a) * 0.5; kardan.add(e); }
    const besleme = new THREE.Group(); besleme.add(boru([[0.32, yb + 0.25, 0.05], [0.22, yb + 0.32, 0.02], [0.05, yb + 0.22, 0]], 0.04, M.titan, 24), boru([[0.3, yb + 0.25, -0.05], [0.1, yb + 0.36, -0.2], [-0.05, yb + 0.2, -0.1]], 0.035, M.titan, 24));
    Object.assign(alt, { can, oda, enj, tp, gu, egz, kardan, besleme });
    for (const v of Object.values(alt)) g.add(v);
    g.userData = { alt, profil: P };
    return parcali ? alt : g;
  }
  /** S2 vakum motoru: rejeneratif bölüm (bakır/koyu) + radyasyonla soğuyan niyobyum uzatma (ısıl renk köşe renkli) */
  function motorS2() {
    const P = A.motorProfil('s2'), g = new THREE.Group(), ayrim = Math.round(P.P.length * 0.36);
    const reg = P.P.slice(0, ayrim + 1), uz = P.P.slice(ayrim);
    g.add(isiTonu(torna(reg.map(([r, y]) => [r + 0.02, y]), M.can, { seg: 160 })), torna(reg, M.boruIc, { seg: 160 }));
    const geo = latheGeoY(uz.map(([r, y]) => V2(r, y)), 128), renk = [], pos = geo.attributes.position;
    const y0 = uz[0][1], y1 = uz.at(-1)[1];
    for (let i = 0; i < pos.count; i++) { const u = (pos.getY(i) - y0) / (y1 - y0); const c = [[0.42, 0.3, 0.38], [0.2, 0.2, 0.24], [0.16, 0.165, 0.18], [0.24, 0.245, 0.26]]; /* silisit kaplamalı C-103: üstte ısıl mor-bronz, gövde koyu kömür, ağızda gri */ const k = Math.min(2.999, u * 3), j = Math.floor(k), f = k - j; renk.push(...c[j].map((v, q) => v + (c[j + 1][q] - v) * f)); }
    geo.setAttribute('color', new THREE.Float32BufferAttribute(renk, 3)); const ext = new THREE.Mesh(geo, M.niyobyum); ext.castShadow = true; g.add(ext);
    g.add(halka(uz[0][0] + 0.03, 0.025, M.titan, uz[0][1]), halka(P.Re, 0.02, M.titan, y1));
    /* uzatma sertleştirme bantları (çevresel), flanş cıvataları */
    for (const t of [0.3, 0.55, 0.78]) { const i = Math.round((uz.length - 1) * t), [r, y] = uz[i]; g.add(halka(r + 0.012, 0.014, M.celik, y, 128)); }
    g.add(civataHalkasi(uz[0][0] + 0.05, uz[0][1], 40, { r: 0.01, h: 0.01 }));
    const yb = P.P[0][1]; g.add(at(silindir(P.P[0][0] + 0.03, P.P[0][0], 0.14, M.titan, 48), 0, yb + 0.07, 0));
    const tp = new THREE.Group(); tp.add(silindir(0.1, 0.1, 0.36, M.aluKoyu, 32), at(halka(0.13, 0.045, M.titan, 0), 0, 0.1, 0)); tp.position.set(0.3, yb + 0.05, 0); g.add(tp);
    g.userData = { profil: P, uzatmaBaslangic: uz[0][1] };
    return g;
  }

  /* ══ KAPORTA YARISI: teğet ogive + silindir, iç akustik battaniye, ayrılma rayı, kesit yüzü kompozit ══ */
  function kaportaYarisi(taraf = 1) {
    const g = new THREE.Group(), dis = A.kaportaProfil(), ic = A.kaportaProfil({ ic: GORSEL_KALINLIK.kabuk }), bat = A.kaportaProfil({ ic: GORSEL_KALINLIK.kabuk + 0.05 });
    const a = taraf > 0 ? 0 : Math.PI, b = Math.PI, ln = (P, mat) => { const m = latheY(P.map(([r, z]) => V2(r, z)), 96, mat, a, b); yayUV(m.geometry, 96, b, mat.userData.karo); m.castShadow = m.receiveShadow = true; return m; };
    g.add(ln(dis, M.boya), ln(ic, M.boyaIc), ln(bat.slice(0, -6), M.battaniye));
    for (const fi of [a, a + b]) g.add(kesitYuzu(dis, ic, fi, null, M.kesitSabit));
    /* ayrılma rayı: bölme düzleminde ince profil */
    const K = A.kaportaGeo();
    for (const sx of [-1, 1]) { const ray = kutu(0.03, K.z1 - K.z0, 0.07, M.aluKoyu); ray.position.set(0, (K.z0 + K.z1) / 2, sx * (K.R - 0.02)); ray.position.x = 0; g.add(ray); }
    g.add(halka(K.R + 0.008, 0.014, M.aluKoyu, K.z0 + 0.04));
    /* taban çerçevesi cıvataları ve iki ayrılma rayı boyunca (yarı φ = a ve a + π düzleminde) pnömatik itici cıvataları */
    { const im = new THREE.InstancedMesh(_bas, M.titan, 40), q = new THREE.Quaternion(), m4 = new THREE.Matrix4(); for (let i = 0; i < 40; i++) { const f = a + b * (i + 0.5) / 40, d = new THREE.Vector3(Math.sin(f), 0, Math.cos(f)); q.setFromUnitVectors(new THREE.Vector3(0, 1, 0), d); m4.compose(d.clone().multiplyScalar(K.R + 0.012).setY(K.z0 + 0.04), q, new THREE.Vector3(0.012, 0.01, 0.012)); im.setMatrixAt(i, m4); } g.add(im); }
    for (const fi of [a, a + b]) { const d = [Math.sin(fi + (fi === a ? 0.012 : -0.012)), 0, Math.cos(fi + (fi === a ? 0.012 : -0.012))]; g.add(civataDizisi([d[0] * (K.R + 0.01), K.z0 + 0.15, d[2] * (K.R + 0.01)], [d[0] * (K.R + 0.01), K.z1 - 0.1, d[2] * (K.R + 0.01)], 30, d)); }
    return g;
  }

  /* ══ FAYDALI YÜK: haberleşme uydusu (gövde MLI, katlı güneş kanatları, anten, iticiler, yıldız izleyiciler) ══ */
  function uydu() {
    const Y = A.IST.yuk, g = new THREE.Group(), z0 = Y.z0 + 0.25, H = 2.6, w = 1.7, yc = z0 + H / 2;
    /* gövde: pahlı panel kutusu; doğu/batı yüzleri altın MLI (kırışık, bant dikişli), kuzey/güney yüzleri OSR ayna radyatör,
       üst ve alt güverte beyaz; dikey kenarlarda koyu köşe profili */
    const govde = new THREE.Group();
    govde.add(at(kutu(w, H, w, M.altin, 0.02), 0, yc, 0));
    for (const sz of [-1, 1]) { const r = kutu(w * 0.86, H * 0.86, 0.02, M.osr, 0.006); r.position.set(0, yc, sz * (w / 2 + 0.008)); govde.add(r); }
    for (const sy of [-1, 1]) govde.add(at(kutu(w + 0.03, 0.04, w + 0.03, M.beyazPanel, 0.012), 0, yc + sy * (H / 2 + 0.02), 0));
    for (const [sx, sz] of [[1, 1], [1, -1], [-1, 1], [-1, -1]]) govde.add(at(kutu(0.05, H, 0.05, M.aluKoyu, 0.01), sx * w / 2, yc, sz * w / 2));
    for (const sx of [-1, 1]) for (const k of [-0.33, 0, 0.33]) govde.add(at(kutu(0.004, H * 0.96, 0.02, M.siyah, 0.001), sx * (w / 2 + 0.002), yc, k * w));   // MLI bant dikişleri
    /* üst güverte: anten kulesi, iki boynuz anten, güneş algılayıcı */
    govde.add(at(silindir(0.14, 0.18, 0.22, M.beyazPanel, 32), 0.15, z0 + H + 0.15, 0.1));
    for (const [x, z] of [[-0.5, 0.45], [-0.5, -0.45]]) { const h = new THREE.Mesh(cylGeoY(0.09, 0.035, 0.22, 24, true), M.gumus); h.position.set(x, z0 + H + 0.15, z); h.material.side = THREE.DoubleSide; govde.add(h); }
    govde.add(at(kutu(0.12, 0.06, 0.12, M.siyah), 0.6, z0 + H + 0.07, -0.55));

    const ara = new THREE.Group(); ara.add(at(silindir(0.47, 0.47, 0.25, M.alu, 64), 0, z0 - 0.125, 0), halka(0.47, 0.03, M.titan, z0 - 0.2), civataHalkasi(0.47, z0 - 0.02, 36, { r: 0.008, h: 0.008 }));

    /* güneş kanadı (katlı): 4 panel; her panel petek alt tabaka + hücre yüzü + alüminyum çerçeve, paneller arası menteşeler, gövdeye boyunduruk */
    const kanat = sx => {
      const k = new THREE.Group(), ph = H * 0.88, pw = w * 0.9, t = 0.03;
      for (let i = 0; i < 4; i++) {
        const x = sx * (w / 2 + 0.16 + i * 0.07), mats = Array(6).fill(M.petek); mats[0] = mats[1] = M.hucre;
        k.add(at(kutu(t, ph, pw, mats), x, yc, 0));
        for (const sy of [-1, 1]) k.add(at(kutu(t + 0.008, 0.025, pw + 0.02, M.aluKoyu, 0.005), x, yc + sy * (ph / 2 + 0.012), 0));
        for (const sz of [-1, 1]) k.add(at(kutu(t + 0.008, ph + 0.04, 0.025, M.aluKoyu, 0.005), x, yc, sz * (pw / 2 + 0.012)));
        if (i) for (const sy of [-0.3, 0.3]) k.add(at(kutu(0.07, 0.08, 0.05, M.titan, 0.008), x - sx * 0.035, yc + sy * ph, pw / 2 + 0.03));
      }
      for (const sy of [-0.28, 0.28]) { const b = boru([[sx * (w / 2 + 0.01), yc + sy * H * 0.6, 0], [sx * (w / 2 + 0.16), yc + sy * H * 0.3, 0]], 0.018, M.titan, 8); k.add(b); }
      return k;
    };
    /* yüksek kazançlı anten: parabol (beyaz boyalı, arkasında 8 radyal kaburga), kenar halkası, odakta besleme boynuzu ve üç dikme */
    const anten = new THREE.Group(); {
      const f = 0.42, Rd = 0.62, P = Array.from({ length: 28 }, (_, i) => { const r = Rd * i / 27; return [r, r * r / (4 * f)]; });
      const c = latheY(P.map(([r, z]) => V2(r, z)), 96, M.beyazBoya); c.castShadow = true; anten.add(c);
      anten.add(halka(Rd, 0.012, M.beyazPanel, Rd * Rd / (4 * f), 96));
      for (let i = 0; i < 8; i++) { const a2 = i * Math.PI / 4, kb = kutu(0.012, 0.05, Rd * 0.9, M.aluKoyu, 0.004); kb.position.set(Math.sin(a2) * Rd * 0.45, 0.02 + Rd * Rd * 0.2 / (4 * f) - 0.03, Math.cos(a2) * Rd * 0.45); kb.rotation.y = a2; kb.rotation.order = 'YXZ'; kb.rotation.x = -0.25; anten.add(kb); }
      for (let i = 0; i < 3; i++) { const a2 = i * 2 * Math.PI / 3, r0 = Rd * 0.92; anten.add(boru([[Math.sin(a2) * r0, r0 * r0 / (4 * f), Math.cos(a2) * r0], [0, f - 0.04, 0]], 0.008, M.titan, 6)); }
      const horn = new THREE.Mesh(cylGeoY(0.05, 0.022, 0.1, 20, true), M.gumus); horn.material.side = THREE.DoubleSide; horn.position.y = f - 0.02; horn.rotation.x = Math.PI; anten.add(horn);
      anten.add(at(silindir(0.025, 0.025, 0.3, M.titan, 12), 0, -0.15, 0), at(kutu(0.12, 0.08, 0.12, M.aluKoyu), 0, -0.32, 0));
      anten.position.set(0.15, z0 + H + 0.55, 0.1); anten.rotation.z = -0.35;
    }
    /* itici modülleri: alt köşelerde 4 küme (her biri 3 meme), merkezde apoje motoru çanı */
    const itici = new THREE.Group();
    for (const [x, z] of [[0.68, 0.68], [-0.68, 0.68], [0.68, -0.68], [-0.68, -0.68]]) {
      const m = new THREE.Group(); m.add(kutu(0.16, 0.08, 0.16, M.aluKoyu, 0.01));
      for (const [dx, dz] of [[0.05, 0], [-0.03, 0.04], [-0.03, -0.04]]) { const n = new THREE.Mesh(cylGeoY(0.012, 0.03, 0.07, 16, true), M.titan); n.material.side = THREE.DoubleSide; n.position.set(dx, -0.07, dz); m.add(n); }
      m.position.set(x, z0 - 0.05, z); itici.add(m);
    }
    { const bP = Array.from({ length: 16 }, (_, i) => { const t = i / 15; return [0.03 + 0.11 * Math.pow(t, 0.7), -0.32 * t]; }); const can = latheY(bP.map(([r, y]) => V2(r, y)), 48, std({ color: 0x9a9fa6, roughness: 0.3, metalness: 0.95, side: THREE.DoubleSide })); can.position.y = z0 - 0.26; itici.add(can, at(silindir(0.06, 0.06, 0.08, M.celik, 24), 0, z0 - 0.22, 0)); }
    /* yıldız izleyiciler: gövde kutusu + güneş perdesi (iç yüzü siyah açık silindir) */
    const yildiz = new THREE.Group();
    for (const sgn of [-1, 1]) { const st = new THREE.Group(); st.add(kutu(0.14, 0.12, 0.14, M.aluKoyu, 0.01)); const perde = new THREE.Mesh(cylGeoY(0.1, 0.06, 0.2, 32, true), std({ color: 0x0c0d0f, roughness: 0.9, side: THREE.DoubleSide })); perde.position.y = 0.16; st.add(perde, at(halka(0.1, 0.006, M.aluKoyu, 0, 32), 0, 0.26, 0)); st.position.set(sgn * 0.45, z0 + H + 0.1, -0.55); st.rotation.x = -0.4; st.rotation.order = 'XYZ'; yildiz.add(st); }
    return { govde, ara, kanatSol: kanat(-1), kanatSag: kanat(1), anten, itici, yildiz, g };
  }
  /** yük adaptörü: 3,0 m → 0,94 m kesik koni, flanşlar, Marman kelepçe bandı, ayırma yayları */
  function adaptor() {
    const Ad = A.IST.adaptor, g = new THREE.Group(), r1 = 1.5, r2 = 0.47, P = [[r1, Ad.z0], [r2, Ad.z1]];
    g.add(torna(P, M.karbon), torna(kaydir(P, 0.04), std({ color: 0x2a2d32, roughness: 0.6, side: THREE.BackSide })));
    g.add(halka(r1, 0.03, M.alu, Ad.z0 + 0.02), halka(r2 + 0.01, 0.025, M.alu, Ad.z1 - 0.02), civataHalkasi(r1 + 0.02, Ad.z0 + 0.02, 96), civataHalkasi(r2 + 0.03, Ad.z1 - 0.02, 32, { r: 0.008, h: 0.008 }));
    const kelepce = new THREE.Group(); kelepce.add(halka(r2 + 0.04, 0.035, M.titan, Ad.z1 + 0.02)); for (let i = 0; i < 8; i++) { const a = i * Math.PI / 4, b = kutu(0.06, 0.07, 0.1, M.aluKoyu); b.position.set((r2 + 0.06) * Math.cos(a), Ad.z1 + 0.02, (r2 + 0.06) * Math.sin(a)); b.rotation.y = -a; kelepce.add(b); }
    const yay = new THREE.Group(); for (let i = 0; i < 4; i++) { const a = i * Math.PI / 2 + Math.PI / 4, s = silindir(0.03, 0.03, 0.14, M.kirmizi, 12); s.position.set((r2 - 0.08) * Math.cos(a), Ad.z1 + 0.07, (r2 - 0.08) * Math.sin(a)); yay.add(s); }
    return { govde: g, kelepce, yay };
  }

  /* ══ YAPI: ara tank, ara kademe, itki yapısı + ısı kalkanı, iniş ayakları, ızgara kanatlar, kablo yolu, besleme hattı ══ */
  function silindirKabuk(z0, z1, mat, icMat, { kesit = false, cerceve = 0, kiriş = 0 } = {}) {
    const R = A.R_CEKIRDEK, g = new THREE.Group(), dis = [[R, z0], [R, z1]], ic = [[R - 0.03, z0], [R - 0.03, z1]];
    g.add(kabuk(dis, ic, mat, icMat, { kesit, kesitMat: M.kesitSabit }));
    for (let i = 1; i <= cerceve; i++) g.add(halka(R - 0.05, 0.022, M.aluKoyu, z0 + (z1 - z0) * i / (cerceve + 1)));
    const [a, b] = fiAc(kesit);
    for (let i = 0; i < kiriş; i++) { const f = a + b * (i + 0.5) / kiriş, k = kutu(0.04, z1 - z0 - 0.04, 0.05, M.aluKoyu); k.position.set((R - 0.06) * Math.sin(f), (z0 + z1) / 2, (R - 0.06) * Math.cos(f)); k.rotation.y = f; g.add(k); }
    g.add(halka(R + 0.006, 0.018, M.aluKoyu, z0 + 0.02), halka(R + 0.006, 0.018, M.aluKoyu, z1 - 0.02));
    g.add(civataHalkasi(R + 0.022, z0 + 0.02, 72, { kesit }), civataHalkasi(R + 0.022, z1 - 0.02, 72, { kesit }));
    return g;
  }
  function itkiYapisi() {
    const I = A.IST.itki, g = new THREE.Group(), H = A.motorHalkasi(), R = A.R_CEKIRDEK;
    g.add(silindirKabuk(I.z0 + 0.25, I.z1, M.alu, M.aluIc, { kesit: true, cerceve: 1 }));
    /* sekizgen ağ: merkezden 8 motor yatağına kutu kirişler + çevre çerçevesi */
    const ag = new THREE.Group();
    for (const [x, z] of H.konum.slice(1)) { const L = Math.hypot(x, z), k = kutu(0.12, 0.42, L, M.aluKoyu); k.position.set(x / 2, I.z0 + 0.6, z / 2); k.rotation.y = Math.atan2(x, z); ag.add(k); }
    for (let i = 0; i < 8; i++) { const a0 = 2 * Math.PI * i / 8, a1 = 2 * Math.PI * (i + 1) / 8, x0 = H.r * Math.cos(a0), z0 = H.r * Math.sin(a0), x1 = H.r * Math.cos(a1), z1 = H.r * Math.sin(a1), L = Math.hypot(x1 - x0, z1 - z0), k = kutu(0.1, 0.36, L, M.aluKoyu); k.position.set((x0 + x1) / 2, I.z0 + 0.6, (z0 + z1) / 2); k.rotation.y = Math.atan2(x1 - x0, z1 - z0); ag.add(k); }
    for (const [x, z] of H.konum) ag.add(at(silindir(0.2, 0.2, 0.2, M.titan, 24), x, I.z0 + 0.55, z));
    g.add(ag);
    /* ısı kalkanı: 9 motor deliği açılmış disk */
    const sh = new THREE.Shape(); sh.absarc(0, 0, R, 0, Math.PI * 2, false); for (const [x, z] of H.konum) { const d = new THREE.Path(); d.absarc(x, z, A.MOTOR.s1.cikisCap / 2 * 0.62, 0, Math.PI * 2, true); sh.holes.push(d); }
    const kalkan = new THREE.Mesh(new THREE.ExtrudeGeometry(sh, { depth: 0.06, bevelEnabled: false, curveSegments: 48 }), M.kalkan); kalkan.rotation.x = Math.PI / 2; kalkan.position.y = I.z0 + 0.3; kalkan.castShadow = kalkan.receiveShadow = true;
    return { yapi: g, kalkan };
  }
  function inisAyagi(a) {
    const L = A.KATALOG.aralik('inis-ayagi'), g = new THREE.Group(), r = 1.95, h = L.z1 - L.z0, sh = new THREE.Shape();
    sh.moveTo(-0.17, 0); sh.lineTo(0.17, 0); sh.lineTo(0.09, h); sh.lineTo(-0.09, h); sh.closePath();
    const m = new THREE.Mesh(new THREE.ExtrudeGeometry(sh, { depth: 0.16, bevelEnabled: true, bevelSize: 0.02, bevelThickness: 0.02 }), M.karbon); m.position.set(0, 0, -0.08); m.castShadow = true; g.add(m);
    g.add(at(silindir(0.05, 0.05, h * 0.6, M.titan, 16), 0, h * 0.42, -0.14), at(silindir(0.28, 0.32, 0.08, M.siyah, 24), 0, 0.04, 0.08));
    g.position.set(r * Math.cos(a), L.z0, r * Math.sin(a)); g.rotation.y = -a + Math.PI / 2;
    return g;
  }
  /** ızgara kanat: dikdörtgen çerçeve içinde ±45° elmas kafes; her çizgi dikdörtgene analitik kırpılır (taşma yok) */
  function izgaraKanat(a) {
    const Z = A.KATALOG.aralik('izgara-kanat'), g = new THREE.Group(), w = 1.3, h = 1.5, d = 0.16, adim = 0.19;
    g.add(at(kutu(w + 0.05, 0.05, d, M.titan), 0, h / 2, 0), at(kutu(w + 0.05, 0.05, d, M.titan), 0, -h / 2, 0), at(kutu(0.05, h, d, M.titan), w / 2, 0, 0), at(kutu(0.05, h, d, M.titan), -w / 2, 0, 0));
    for (const e of [1, -1]) for (let c = -(w + h) / 2; c <= (w + h) / 2; c += adim) {
      /* y = e·x + c doğrusunun [−w/2, w/2] × [−h/2, h/2] içindeki parçası */
      const x0 = Math.max(-w / 2, e > 0 ? -h / 2 - c : c - h / 2), x1 = Math.min(w / 2, e > 0 ? h / 2 - c : c + h / 2);
      if (x1 - x0 < 0.02) continue;
      const L = (x1 - x0) * Math.SQRT2, k = kutu(0.016, L, d * 0.85, M.titan); k.position.set((x0 + x1) / 2, e * (x0 + x1) / 2 + c, 0); k.rotation.z = -e * Math.PI / 4; g.add(k);
    }
    const tutucu = at(kutu(0.18, 0.4, 0.3, M.aluKoyu), 0, 0, 0.22);
    const kok = new THREE.Group(); kok.add(g, tutucu); g.position.z = 0.42 + d / 2;
    kok.position.set((A.R_CEKIRDEK + 0.02) * Math.cos(a), Z.p.pos[2], (A.R_CEKIRDEK + 0.02) * Math.sin(a)); kok.rotation.y = Math.PI / 2 - a;
    return kok;
  }
  function kabloYolu(z0, z1, a = Math.PI / 2) { const m = silindir(0.13, 0.13, z1 - z0, M.kabloYolu, 16); m.scale.set(1, 1, 0.6); m.position.set((A.R_CEKIRDEK + 0.06) * Math.cos(a), (z0 + z1) / 2, (A.R_CEKIRDEK + 0.06) * Math.sin(a)); return m; }
  /** LOX besleme hattı (downcomer): LOX tankı alt kutbundan RP-1 tankının içinden itki yapısına; kesitte LOX rengi */
  function beslemeHatti({ kesit = true, alt = null } = {}) {
    const lox = A.tankGeo('s1-lox-tank'), itki = { z1: (alt ?? A.IST.itki.z1 - 0.4) + 0.4 }, r = 0.15, g = new THREE.Group();
    const dis = [[r, itki.z1 - 0.4], [r, lox.z0 + 0.02]], ic = [[r - 0.012, itki.z1 - 0.4], [r - 0.012, lox.z0 + 0.02]];
    g.add(kabuk(dis, ic, M.alu, M.aluIc, { kesit, sicaklik: yuz => (yuz === 'dis' ? 95 : A.ISIL.Tsivi) }));
    if (kesit) { const sv = [[0, itki.z1 - 0.4], [r - 0.014, itki.z1 - 0.4], [r - 0.014, lox.z0], [0, lox.z0]]; const [a, b] = fiAc(true); g.add(torna(sv, M.lox, { kesit: true })); for (const fi of [a, a + b]) g.add(kesitYuzu(sv, [], fi, () => A.ISIL.Tsivi)); }
    if (alt == null) g.add(halka(r + 0.02, 0.02, M.titan, A.IST.rp1.z0 + 0.1), halka(r + 0.02, 0.02, M.titan, A.IST.rp1.z1 - 0.1));
    return g;
  }
  /** S2 ileri etek: üst kubbenin çevresinde silindir halka; içinde aviyonik, batarya; dışında 4 RCS paketi */
  function ileriEtek({ kesit = true } = {}) {
    const G = A.tankGeo('s2-lox-tank'), g = new THREE.Group();
    g.add(silindirKabuk(G.sil1, G.z1, M.boya, M.boyaIc, { kesit, cerceve: 1, kiriş: 10 }));
    const av = kutu(1.1, 0.4, 0.5, std({ color: 0x3a3f46, roughness: 0.5, metalness: 0.6 })); av.position.set(-0.9, G.sil1 + 0.45, -0.95); av.rotation.y = 0.7;
    const bat = kutu(0.6, 0.4, 0.45, std({ color: 0x4a4a3a, roughness: 0.6 })); bat.position.set(0.95, G.sil1 + 0.45, -0.9); bat.rotation.y = -0.75;
    const rcs = new THREE.Group(); for (let i = 0; i < 4; i++) { const a = i * Math.PI / 2 + Math.PI / 4, p = new THREE.Group(); p.add(kutu(0.36, 0.3, 0.2, M.beyazPanel)); for (const d of [-1, 1]) p.add(at(silindir(0.025, 0.05, 0.1, M.titan, 12), d * 0.12, 0, 0.13)); p.children.slice(1).forEach(n => { n.rotation.x = Math.PI / 2; }); p.position.set((A.R_CEKIRDEK + 0.1) * Math.cos(a), G.sil1 + 0.6, (A.R_CEKIRDEK + 0.1) * Math.sin(a)); p.rotation.y = -a + Math.PI / 2; rcs.add(p); }
    return { etek: g, aviyonik: av, batarya: bat, rcs };
  }
  function itkiKonisi() { const C = A.IST.s2koni, g = new THREE.Group(), P = [[1.3, C.z0], [1.85, C.z1]]; g.add(torna(P, M.aluKoyu), torna(kaydir(P, 0.03), M.aluIc)); for (let i = 0; i < 8; i++) { const a = i * Math.PI / 4, k = kutu(0.05, Math.hypot(0.55, C.z1 - C.z0), 0.06, M.titan); k.position.set(1.57 * Math.cos(a), (C.z0 + C.z1) / 2, 1.57 * Math.sin(a)); k.rotation.z = Math.cos(a) * -0.38; k.rotation.x = Math.sin(a) * 0.38; g.add(k); } return g; }
  function araKademe({ kesit = false } = {}) {
    const K = A.IST.araKademe, g = silindirKabuk(K.z0, K.z1, M.karbon, std({ color: 0x24272c, roughness: 0.7, side: THREE.BackSide }), { kesit, cerceve: 3 });
    for (let i = 0; i < 4; i++) { const a = i * Math.PI / 2 + Math.PI / 4, p = silindir(0.06, 0.06, 0.3, M.titan, 16); p.position.set((A.R_CEKIRDEK - 0.15) * Math.cos(a), K.z1 - 0.2, (A.R_CEKIRDEK - 0.15) * Math.sin(a)); g.add(p); }
    return g;
  }

  /* ══ DUVAR NUMUNESİ: kesitten çıkarılmış dilim (sıvı · Al-Li · SOFI); her katman ayrı grup, kesit yüzleri ısıl çözümden ══
     katman: { r0, r1, T0, T1, mat }  — radyal [r0, r1], sıcaklık r0'da T0, r1'de T1 (doğrusal; ince katmanda iletim çözümü doğrusaldır) */
  function dilim({ r0, r1, T0, T1, mat }, z0, z1, fi0, dfi) {
    const g = new THREE.Group(), T = r => T0 + (T1 - T0) * (r - r0) / (r1 - r0), sic = (_, r) => T(r);
    const yuz = (r, m) => { const x = new THREE.Mesh(cylGeoY(r, r, z1 - z0, 48, true, fi0, dfi), m); x.position.y = (z0 + z1) / 2; x.castShadow = x.receiveShadow = true; return x; };
    g.add(yuz(r1, mat), yuz(r0, std({ color: new THREE.Color(...A.sicaklikRenk(T0)), roughness: 0.75, side: THREE.DoubleSide })));
    const dis = [[r1, z0], [r1, z1]], ic = [[r0, z0], [r0, z1]];
    g.add(kesitYuzu(dis, ic, fi0, sic), kesitYuzu(dis, ic, fi0 + dfi, sic));
    for (const z of [z0, z1]) {                                          // üst/alt yüz: radyal sıcaklık degradesi
      const geo = latheGeoY([V2(r0, z), V2(r1, z)], 48, fi0, dfi), pos = geo.attributes.position, renk = [];
      for (let i = 0; i < pos.count; i++) renk.push(...A.sicaklikRenk(T(Math.hypot(pos.getX(i), pos.getZ(i)))));
      geo.setAttribute('color', new THREE.Float32BufferAttribute(renk, 3)); geo.computeVertexNormals();
      g.add(new THREE.Mesh(geo, M.kesit));
    }
    return g;
  }
  function duvarNumunesi({ z0, z1, fi0 = -0.3, dfi = 0.6 } = {}) {
    const I = A.isil(), R = A.R_CEKIRDEK, K = { sivi: 0.55, duvar: 0.1, kopuk: 0.3 };   // görsel kalınlık; gerçek 5 mm / 25 mm etikette
    const sivi = dilim({ r0: R - K.duvar - K.sivi, r1: R - K.duvar, T0: I.Tic, T1: I.Tic, mat: M.lox }, z0, z1, fi0, dfi);
    const duvar = dilim({ r0: R - K.duvar, r1: R, T0: I.Tic, T1: I.Tduvar, mat: M.alu }, z0, z1, fi0, dfi);
    const kopuk = dilim({ r0: R, r1: R + K.kopuk, T0: I.Tduvar, T1: I.Tdis, mat: M.kopuk }, z0, z1, fi0, dfi);
    return { sivi, duvar, kopuk, K };
  }

  return { M, T, civataHalkasi, isaret, torna, kabuk, kesitYuzu, tank, duvarNumunesi, loxIc, copv, vana, motorS1, motorS2, kaportaYarisi, uydu, adaptor, silindirKabuk, itkiYapisi, inisAyagi, izgaraKanat, kabloYolu, beslemeHatti, ileriEtek, itkiKonisi, araKademe, at, kutu, silindir, boru, halka };
}
