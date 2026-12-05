/* vana.mjs — akış denetim vanaları: kriyojenik küresel vana (RS-25 MOV / MFV sınıfı yapı), kelebek vana, çek valf (2026-12-05).
 *
 * Yerel çerçeve (bütün vanalarda): akış ekseni X (giriş −X, çıkış +X), mil/eyleyici +Y, izleyici +Z.
 * Kesit 'yarim': +Z yarısı kalkar → orta düzlem (XY) kesiti; bilye, yuvalar, mil ve eyleyici pistonları görünür.
 * Boyutlar anma çapı D = cap (m) cinsinden oranlardır — GÖSTERİM oranları (iki parçalı dövme gövdeli, uzatılmış bonnet'li,
 * yaylı PCTFE yuvalı, muylulu (trunnion) kriyojenik küresel vana yapısının genel görünümü; belirli bir üreticinin çizimi
 * değildir). Tanıdık yapı kaynağı: RS-25 ana yakıt / oksitleyici vanası ailesi (genel anlatım; ölçü alınmadı).
 * Açıklık yasaları yasa.mjs'te (kureselAlan, kelebekAlan, cekValfKalkma). */
import { kurucu, donelGeo, pahliKutuGeo, cylGeoY, civatalar, daireKonum, somunGeo, konnektor, akisCizgisi, disliGeo, oHalkaGeo, boru, AKIS_RENK, kelepce, TAM, emniyetTeliDizisi, yayGeo, birlestir, anRakor, kaynakliEk, kabloDemeti, yonlendir, eksenX } from './temel.mjs';
import { kureselAlan, kelebekAlan, cekValfKalkma, CEK_VALF } from './yasa.mjs';

/* iç akış çizgileri (delik içinde, X boyunca; kesit düzleminin hemen arkasında: kesitte bütün görünür) */
function delikAkisi(K, D, L, renk, n = K.Y ? 5 : 3) {
  const g = new K.THREE.Group(), cizgiler = [];
  for (let i = 0; i < n; i++) {
    const y = (i - (n - 1) / 2) / ((n - 1) / 2) * D * 0.3, z = -0.12 * D - (i % 2) * 0.12 * D;
    const c = akisCizgisi(K, [[-L, y, z], [-L * 0.3, y * 0.92, z], [0, y * 0.8, z], [L * 0.3, y * 0.92, z], [L, y, z]], { n: K.Y ? 34 : 18, renk, kalin: D * 0.014, uzun: D * 0.16 });
    g.add(c); cizgiler.push(c);
  }
  g.userData.ayarla = (o) => cizgiler.forEach(c => c.userData.ayarla(o));
  return g;
}
/* profil ölçekleyici: [r, y, f] D birimli → metre (f < 0 yumuşak geçiş işareti korunur) */
const olcekle = (D) => (pts) => pts.map(([r, y, f]) => [r * D, y * D, f == null ? 0 : (f < 0 ? f : f * D)]);
/* X eksenli sıkıştırılmış saplama + somun dizisi (örnekli): konumlar [{p:[x,y,z]}], uzunluk L, saplama çapı d; somunlar iki uçta */
function saplamalar(K, konumlar, { L, d, x0, x1, somun = true }) {
  const { THREE } = K, n = konumlar.length;
  const sap = K.ornekli(cylGeoY(d / 2, d / 2, L, 10).rotateZ(Math.PI / 2), 'paslanmaz', n), m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), s1 = new THREE.Vector3(1, 1, 1);
  const g = new THREE.Group(); g.add(sap);
  konumlar.forEach((k, i) => { m4.makeTranslation((x0 + x1) / 2, k.y, k.z); sap.setMatrixAt(i, m4); });
  sap.instanceMatrix.needsUpdate = true; sap.computeBoundingSphere();
  if (somun) {
    const h = d * 0.8, so = K.ornekli(somunGeo(THREE, d * 1.5, h, d * 0.2), 'paslanmaz', 2 * n);
    konumlar.forEach((k, i) => {
      q.setFromAxisAngle(new THREE.Vector3(0, 0, 1), -Math.PI / 2); m4.compose(new THREE.Vector3(x1 - h * 0.5, k.y, k.z), q, s1); so.setMatrixAt(2 * i, m4);
      q.setFromAxisAngle(new THREE.Vector3(0, 0, 1), Math.PI / 2); m4.compose(new THREE.Vector3(x0 + h * 0.5, k.y, k.z), q, s1); so.setMatrixAt(2 * i + 1, m4);
    });
    so.instanceMatrix.needsUpdate = true; so.computeBoundingSphere(); g.add(so);
  }
  return g;
}

/* ── pnömatik kremayer-pinyon eyleyici (ISO 5211 tablalı): uç kapak cıvataları, hava portları, strok sınırlayıcılar,
 *    konum vericisi (limit anahtar kutusu), etiket plakası, NAMUR pilot solenoid ── */
function pnomatikEyleyici(K, D) {
  const { THREE } = K, g = new THREE.Group(), L = 2.5 * D, H = 0.8 * D, rb = 0.3 * D;
  /* gövde: kare profil, silindir delik (çekme alüminyum) — X boyunca ekstrüzyon */
  const s = new THREE.Shape(); const h = H / 2, p = 0.05 * D;
  s.moveTo(-h + p, -h); s.lineTo(h - p, -h); s.lineTo(h, -h + p); s.lineTo(h, h - p); s.lineTo(h - p, h); s.lineTo(-h + p, h); s.lineTo(-h, h - p); s.lineTo(-h, -h + p); s.closePath();
  const del = new THREE.Path(); del.absarc(0, 0, rb, 0, TAM, true); s.holes.push(del);
  const gv = new THREE.ExtrudeGeometry(s, { depth: L, bevelEnabled: false, curveSegments: 24 }); gv.rotateY(Math.PI / 2); gv.translate(-L / 2, 0, 0); gv.computeVertexNormals();
  const govde = K.mesh(gv, 'aluminyum'); g.add(govde);
  for (const sx of [-1, 1]) {
    const kap = K.mesh(pahliKutuGeo(0.12 * D, H * 1.02, H * 1.02, 0.03 * D), 'siyahAnot'); kap.position.x = sx * (L / 2 + 0.06 * D); g.add(kap);
    const vid = civatalar(K, [[1, 1], [1, -1], [-1, 1], [-1, -1]].map(([a, b]) => ({ p: [sx * (L / 2 + 0.12 * D), a * 0.31 * D, b * 0.31 * D], n: [sx, 0, 0] })), 0.07 * D, 'paslanmaz', { tur: 'altigen', uc: 0 });
    if (vid) g.add(vid);
    if (K.Y) {
      /* strok sınırlayıcı vida + kontra somun (açık / kapalı konum ayarı) */
      const st = K.mesh(cylGeoY(0.05 * D, 0.05 * D, 0.34 * D, 14).rotateZ(Math.PI / 2), 'paslanmaz', { isim: 'strok sınırlayıcı' }); st.position.set(sx * (L / 2 + 0.12 * D + 0.17 * D), -0.18 * D, 0); g.add(st);
      const ks = K.mesh(somunGeo(THREE, 0.15 * D, 0.06 * D, 0.04 * D).rotateZ(-sx * Math.PI / 2), 'paslanmaz'); ks.position.set(sx * (L / 2 + 0.12 * D + (sx > 0 ? 0 : 0)), -0.18 * D, 0); g.add(ks);
      /* hava portu: dişli boyun + mavi AN rakor */
      const rk = anRakor(K, 0.04 * D, { uzun: 5 }); yonlendir(THREE, rk, [sx * (L / 2 + 0.12 * D), 0.22 * D, 0.1 * D], [sx, 0, 0]); g.add(rk);
    }
  }
  /* iç: pistonlar (O-halka ve kılavuz bantlı) + kremayerler + pinyon */
  const piston = (sx) => {
    const pg = new THREE.Group();
    const disk = K.mesh(donelGeo(THREE, [[0, -0.09 * D], [rb * 0.985, -0.09 * D], [rb * 0.985, -0.03 * D, 0], [rb * 0.9, -0.03 * D, 0], [rb * 0.9, 0.03 * D, 0], [rb * 0.985, 0.03 * D, 0], [rb * 0.985, 0.09 * D], [0, 0.09 * D]], { seg: 40, eksen: 'x' }), 'aluminyum', { kes: false });
    pg.add(disk);
    const oh = K.mesh(oHalkaGeo(THREE, rb * 0.93, 0.028 * D).rotateZ(Math.PI / 2), 'kaucuk', { kes: false }); pg.add(oh);
    const kr = K.mesh(pahliKutuGeo(0.75 * D, 0.1 * D, 0.1 * D, 0.01 * D), 'aluminyum', { kes: false }); kr.position.set(-sx * 0.42 * D, 0, -sx * 0.12 * D); pg.add(kr);
    return pg;
  };
  const pA = piston(-1), pB = piston(1); g.add(pA, pB);
  const pinyon = K.mesh(disliGeo(THREE, { r: 0.11 * D, dis: 14, h: 0.18 * D }), 'paslanmaz', { kes: false }); g.add(pinyon);
  /* konum göstergesi (sarı kubbe + siyah ok) + üstünde konum vericisi kutusu (2 limit anahtarı) */
  const gos = new THREE.Group(); gos.position.y = H / 2;
  gos.add(K.mesh(donelGeo(THREE, [[0, 0], [0.2 * D, 0], [0.2 * D, 0.05 * D, 0], [0.12 * D, 0.14 * D, 0.06 * D], [0, 0.15 * D]], { seg: 32 }), 'sari', { kes: false }));
  const ok = K.mesh(pahliKutuGeo(0.34 * D, 0.03 * D, 0.06 * D, 0.01 * D), 'siyahAnot', { kes: false }); ok.position.y = 0.13 * D; gos.add(ok);
  g.add(gos);
  if (K.Y) {
    const kutu = K.mesh(pahliKutuGeo(0.46 * D, 0.2 * D, 0.38 * D, 0.04 * D), 'siyahAnot', { isim: 'konum vericisi' }); kutu.position.set(-0.62 * D, H / 2 + 0.1 * D, 0); g.add(kutu);
    const kon = konnektor(K, { r: 0.05 * D, kablo: [[0, 0.2 * D, 0], [0, 0.34 * D, 0], [-0.1 * D, 0.46 * D, 0], [-0.4 * D, 0.5 * D, 0]] }); kon.position.set(-0.62 * D, H / 2 + 0.2 * D, 0); g.add(kon);
    const pl = K.mesh(pahliKutuGeo(0.004 * D, 0.2 * D, 0.5 * D, 0.001 * D), 'satenPaslanmaz', { isim: 'etiket plakası' }); pl.position.set(L / 2 + 0.13 * D + 0.02 * D, 0.1 * D, 0); g.add(pl);
  }
  /* pilot solenoid (NAMUR) ön yüzde + konnektör + hava hattı */
  const pil = new THREE.Group(); pil.position.set(0.55 * D, 0, H / 2);
  const blk = K.mesh(pahliKutuGeo(0.5 * D, 0.42 * D, 0.24 * D, 0.03 * D), 'aluminyum'); blk.position.z = 0.12 * D; pil.add(blk);
  const bob = K.mesh(cylGeoY(0.14 * D, 0.14 * D, 0.36 * D, 24).rotateX(Math.PI / 2), 'siyahAnot'); bob.position.set(0, 0, 0.42 * D); pil.add(bob);
  const kon = konnektor(K, { r: 0.07 * D, kablo: [[0, 0.27 * D, 0], [0, 0.4 * D, 0], [0.15 * D, 0.55 * D, 0], [0.6 * D, 0.62 * D, 0]] }); kon.position.set(0, 0.06 * D, 0.42 * D); pil.add(kon);
  g.add(pil);
  g.add(boru(K, [[0.85 * D, 0.1 * D, H / 2 + 0.12 * D], [1.2 * D, 0.1 * D, H / 2 + 0.2 * D], [1.6 * D, -0.2 * D, H / 2 + 0.25 * D], [2.1 * D, -0.6 * D, H / 2 + 0.2 * D]], 0.03 * D, 'paslanmaz'));
  g.userData.ayarla = (aci) => {
    pinyon.rotation.y = aci; gos.rotation.y = aci;
    const x = 0.11 * D * aci;                       // kremayer yolu = pinyon yarıçapı × açı (dişli kinematiği)
    pA.position.x = -0.62 * D - x; pB.position.x = 0.62 * D + x;
  };
  g.userData.boy = H;
  return g;
}
/* ── elektromekanik eyleyici: fırçasız motor (soğutma kanatlı) + redüktör + çözücü (resolver) + LVDT konum algılayıcı + konnektör ── */
function elektrikEyleyici(K, D) {
  const { THREE } = K, g = new THREE.Group(), H = 0.7 * D;
  const kutu = K.mesh(pahliKutuGeo(1.1 * D, H, 0.9 * D, 0.06 * D), 'siyahAnot', { isim: 'dişli kutusu' }); g.add(kutu);
  const mot = K.mesh(donelGeo(THREE, [[0, 0], [0.3 * D, 0], ...Array.from({ length: 9 }, (_, i) => [[0.3 * D, 0.1 * D + i * 0.13 * D, -1], [0.34 * D, 0.15 * D + i * 0.13 * D, -1]]).flat(), [0.3 * D, 1.35 * D], [0.22 * D, 1.45 * D, 0.03 * D], [0, 1.45 * D]], { seg: 40, eksen: 'x' }), 'aluminyum', { isim: 'motor' });
  mot.position.set(0.5 * D, 0, 0); g.add(mot);
  const kon = konnektor(K, { r: 0.08 * D }); kon.position.set(1.4 * D, 0.3 * D, 0); g.add(kon);
  const gos = new THREE.Group(); gos.position.y = H / 2;
  gos.add(K.mesh(donelGeo(THREE, [[0, 0], [0.18 * D, 0], [0.18 * D, 0.04 * D, 0], [0.1 * D, 0.12 * D, 0.05 * D], [0, 0.13 * D]], { seg: 32 }), 'sari', { kes: false }));
  const ok = K.mesh(pahliKutuGeo(0.3 * D, 0.03 * D, 0.05 * D, 0.01 * D), 'siyahAnot', { kes: false }); ok.position.y = 0.11 * D; gos.add(ok);
  g.add(gos);
  const disli = K.mesh(disliGeo(THREE, { r: 0.3 * D, dis: 36, h: 0.12 * D }), 'paslanmaz', { kes: false }); g.add(disli);
  const pin = K.mesh(disliGeo(THREE, { r: 0.09 * D, dis: 11, h: 0.12 * D }), 'paslanmaz', { kes: false }); pin.position.x = 0.4 * D; g.add(pin);
  if (K.Y) {
    /* LVDT: gövde silindiri (bobin kasası) + çekirdek çubuğu + konnektör; çözücü kapağı kutunun yan yüzünde */
    const lv = K.mesh(donelGeo(THREE, [[0, 0], [0.12 * D, 0, 0.01 * D], [0.12 * D, 0.7 * D, 0.01 * D], [0, 0.7 * D]], { seg: 24, eksen: 'x' }), 'aluminyum', { isim: 'LVDT gövdesi' }); lv.position.set(-0.9 * D, -0.22 * D, 0); g.add(lv);
    const kr = K.mesh(cylGeoY(0.03 * D, 0.03 * D, 0.8 * D, 12).rotateZ(Math.PI / 2), 'paslanmaz', { kes: false, isim: 'LVDT çekirdeği' }); kr.position.set(-0.55 * D, -0.22 * D, 0); g.add(kr);
    const kn = konnektor(K, { r: 0.05 * D, kablo: [[0, 0.2 * D, 0], [0, 0.3 * D, 0], [-0.1 * D, 0.4 * D, 0], [-0.4 * D, 0.45 * D, 0]] }); kn.position.set(-0.7 * D, -0.22 * D + 0.12 * D, 0); g.add(kn);
    g.add(K.mesh(donelGeo(THREE, [[0, 0], [0.28 * D, 0], [0.28 * D, 0.14 * D, 0.02 * D], [0, 0.14 * D]], { seg: 32 }), 'siyahAnot', { isim: 'çözücü kapağı' }).translateY(-H / 2 - 0.0));
  }
  g.userData.ayarla = (aci) => { disli.rotation.y = aci; gos.rotation.y = aci; pin.rotation.y = -aci * 0.3 / 0.09; };
  g.userData.boy = H;
  return g;
}

/**
 * KRİYOJENİK KÜRESEL VANA (ana yakıt / oksitleyici vana sınıfı). secenek: cap (anma çapı D, m), eyleyici 'pnomatik' |
 * 'elektromekanik', akiskan ('lox'…), detay.
 * Yapı (kesitte okunur): iki parçalı dövme gövde (ana gövde + kuyruk gövdesi) orta flanşta 8 saplamalı cıvata dairesi ve emniyet
 * telleri; giriş: conta oluklu raised-face flanş + karşı flanş + metal C-halka conta; çıkış: küt kaynaklı boru boynu;
 * muylulu (trunnion) küre: yuvarlak delik, sert kaplamalı yüzey, alt muylu yatağı; Belleville yaylı PCTFE yuvalar;
 * uzatılmış (kriyojenik) bonnet: ince cidarlı boyun, radyasyon perdeleri, soğutma kanatçıkları; mil salmastrası (V-halka yığını,
 * fener halkası, yay, baskı somunu); ISO tablalı eyleyici adaptörü; enstrümantasyon portları (AN rakor).
 * ayarla({ acik 0..1, t, akis }) — acik: 1 tam açık (bilye deliği akışla hizalı). akis: false ise akış çizgisi gizli.
 */
export function kurKureselVana(THREE, M, secenek = {}) {
  const D = secenek.cap ?? 0.1, K = kurucu(THREE, M, { ...secenek, olcek: D, kesitTur: secenek.kesitTur ?? 'yarim' });
  const g = K.kok, a = D / 2, Rb = 0.75 * D, h = Math.sqrt(Rb * Rb - a * a), pr = olcekle(D);
  const S = K.s, Y = K.Y;
  /* ── ana gövde (giriş tarafı): raised-face flanş, conta oluğu, hub, orta gövde, orta flanş; iç: yuva cebi + küre boşluğu ── */
  const kure = []; for (let i = 0; i <= 10; i++) { const x = 0.30 - i * 0.072; kure.push([Math.sqrt(0.78 * 0.78 - x * x), x, -1]); }
  const govA = pr([[0.50, -1.20, 0], [0.58, -1.20, 0], [0.58, -1.16, 0], [0.66, -1.16, 0], [0.66, -1.20, 0], [0.86, -1.20, 0], [0.86, -1.17, 0], [1.15, -1.17, 0.02], [1.15, -0.99, 0.02],
    [0.80, -0.92, 0.05], [0.88, -0.70, 0.12], [1.0, -0.56, 0.08], [1.0, 0.28, 0], [1.28, 0.28, 0.02], [1.28, 0.46, 0.02], [0.72, 0.46, 0], [0.72, 0.30, 0], ...kure, [0.70, -0.46, 0], [0.70, -0.84, 0], [0.50, -0.84, 0]]);
  g.add(K.mesh(donelGeo(THREE, govA, { seg: S(96), eksen: 'x', kose: 4 }), 'paslanmaz', { isim: 'gövde' }));
  /* ── kuyruk gövdesi (çıkış tarafı): orta flanş, boyun, küt kaynaklı boru boynu (weld prep) ── */
  const govB = pr([[0.72, 0.46, 0], [1.28, 0.46, 0.02], [1.28, 0.64, 0.02], [1.0, 0.64, 0.08], [1.0, 0.86, 0], [0.62, 1.20, 0.15], [0.58, 1.20, 0], [0.58, 1.58, 0], [0.53, 1.62, 0], [0.50, 1.62, 0], [0.50, 0.84, 0], [0.70, 0.84, 0], [0.70, 0.46, 0]]);
  g.add(K.mesh(donelGeo(THREE, govB, { seg: S(96), eksen: 'x', kose: 4 }), 'paslanmaz', { isim: 'kuyruk gövdesi' }));
  /* karşı borular: giriş = karşı flanş + boru; çıkış = küt kaynakla eklenmiş boru (kaynak halkası ve ısı bandı) */
  g.add(K.mesh(donelGeo(THREE, pr([[0.50, -1.86, 0], [0.58, -1.86, 0], [0.58, -1.50, 0], [0.80, -1.44, 0.1], [1.15, -1.38, 0.02], [1.15, -1.20, 0.02], [0.86, -1.20, 0], [0.66, -1.20, 0], [0.50, -1.20, 0]]), { seg: S(96), eksen: 'x', kose: 3 }), 'paslanmaz', { isim: 'karşı flanş' }));
  g.add(K.mesh(donelGeo(THREE, pr([[0.50, 1.62, 0], [0.53, 1.62, 0], [0.58, 1.66, 0], [0.58, 2.20, 0], [0.50, 2.20, 0]]), { seg: S(72), eksen: 'x' }), 'paslanmaz', { isim: 'karşı boru' }));
  const kay = kaynakliEk(K, [1.635 * D, 0, 0], [1, 0, 0], 0.58 * D); g.add(kay);
  /* metal C-halka conta (inconel) oluğa oturur */
  g.add(K.mesh(donelGeo(THREE, pr([[0.585, -1.21], [0.655, -1.21], [0.655, -1.165], [0.585, -1.165]]), { seg: S(64), eksen: 'x' }), 'inconel', { isim: 'conta' }));
  /* ── bağlantı elemanları: orta flanş (8 saplama, bonnet/muylu bosluğundan kaçınılır), giriş flanşı (8 saplama) ── */
  if (Y) {
    const dairesel = (r, n, faz) => daireKonum(r, n, 0, { eksen: 'x', faz }).map(k => ({ y: k.p[1], z: k.p[2] }));
    const orta = dairesel(1.12 * D, 12, Math.PI / 12).filter(k => Math.abs(k.y) < 0.8 * D);
    g.add(saplamalar(K, orta, { L: 0.58 * D, d: 0.11 * D, x0: 0.21 * D, x1: 0.71 * D }));
    g.add(saplamalar(K, dairesel(0.99 * D, 8, Math.PI / 8), { L: 0.56 * D, d: 0.11 * D, x0: -1.45 * D, x1: -0.95 * D }));
    /* emniyet telleri: orta flanş somunları arasında ikişer (delikli baş) */
    const teller = []; for (let i = 0; i + 1 < orta.length; i += 2) teller.push([[0.72 * D, orta[i].y, orta[i].z], [0.72 * D, orta[i + 1].y, orta[i + 1].z]]);
    g.add(emniyetTeliDizisi(K, teller, { r: 0.0045 * D, sarim: 7 }));
  }
  /* ── yuvalar: Belleville yaylı PCTFE yuva (iki taraf) ── */
  const yuva = (s) => {
    const nose = []; for (let i = 0; i <= 6; i++) { const r = 0.62 - i * 0.02; nose.push([r, -Math.sqrt(0.752 * 0.752 - r * r) - 0.002, -1]); }
    return pr([[0.50, -0.72], [0.69, -0.72], [0.69, -0.52, 0], [0.64, -0.41, 0], ...nose]).map(([r, y, f]) => [r, s * y, f]);
  };
  for (const s of [-1, 1]) {
    g.add(K.mesh(donelGeo(THREE, yuva(s), { seg: S(72), eksen: 'x', kose: 3 }), 'kelF', { isim: 'yuva' }));
    /* Belleville yay yığını (üç konik rondela) yuva ile cep tabanı arasında */
    const rond = []; for (let i = 0; i < (Y ? 3 : 1); i++) { const y0 = -0.84 + i * 0.040; rond.push(donelGeo(THREE, pr([[0.52, y0], [0.68, y0 + 0.028], [0.68, y0 + 0.040], [0.52, y0 + 0.012]]).map(([r, y, f]) => [r, s * y, f]), { seg: S(64), eksen: 'x' })); }
    g.add(K.mesh(birlestir(THREE, rond), 'siyahAnot', { isim: 'Belleville yay' }));
  }
  /* ── bilye (muylulu küre) + muylu + mil ── */
  const bilye = new THREE.Group(); g.add(bilye);
  const bp = [[a, -h]]; for (let i = 1; i < 24; i++) { const f = -Math.asin(h / Rb) + (2 * Math.asin(h / Rb)) * i / 24; bp.push([Rb * Math.cos(f), Rb * Math.sin(f), -1]); } bp.push([a, h, 0]);
  bilye.add(K.mesh(donelGeo(THREE, bp, { seg: S(72), eksen: 'x' }), 'satenPaslanmaz', { isim: 'bilye' }));
  /* alt muylu (trunnion) + yatak burcu + kapak plakası */
  bilye.add(K.mesh(donelGeo(THREE, pr([[0, -0.70], [0.20, -0.70], [0.20, -1.08, 0.01], [0.14, -1.14], [0, -1.14]]), { seg: S(40) }), 'satenPaslanmaz', { isim: 'muylu' }));
  g.add(K.bosluk(cylGeoY(0.27 * D, 0.27 * D, 0.24 * D, S(32)).translate(0, -0.89 * D, 0)));
  g.add(K.mesh(donelGeo(THREE, pr([[0.205, -1.0], [0.26, -1.0, 0], [0.26, -0.80, 0], [0.205, -0.80]]), { seg: S(40) }), 'kelF', { isim: 'muylu burcu' }));
  g.add(K.mesh(donelGeo(THREE, pr([[0.0, -1.18], [0.62, -1.18, 0.02], [0.62, -1.02, 0.02], [0.30, -0.99, 0.05], [0.0, -0.99]]), { seg: S(48) }), 'paslanmaz', { isim: 'alt kapak' }));
  const alt = civatalar(K, daireKonum(0.5 * D, 6, -1.02 * D, { yon: -1, faz: Math.PI / 6 }), 0.07 * D); if (alt) g.add(alt);
  const mil = new THREE.Group(); g.add(mil);
  const milYuk = 3.08;
  mil.add(K.mesh(donelGeo(THREE, pr([[0, 0.62], [0.12, 0.62], [0.12, milYuk - 0.08, 0.01], [0.10, milYuk], [0, milYuk]]), { seg: S(32) }), 'satenPaslanmaz', { isim: 'mil' }));
  const dil = K.mesh(pahliKutuGeo(0.1 * D, 0.14 * D, 0.24 * D, 0.01 * D), 'satenPaslanmaz', { isim: 'mil dili' }); dil.position.y = 0.66 * D; mil.add(dil);
  /* mil üst ucundaki kama ve eyleyici kavraması (kare sürücü) */
  const kama = K.mesh(pahliKutuGeo(0.07 * D, 0.5 * D, 0.07 * D, 0.01 * D), 'satenPaslanmaz', { isim: 'kama' }); kama.position.set(0.12 * D, 2.95 * D, 0); mil.add(kama);
  /* ── boyun (gövdeden dövme), mil deliği boşluğu ── */
  g.add(K.mesh(donelGeo(THREE, pr([[0.18, 0.80], [0.48, 0.80, 0], [0.48, 1.02, 0.05], [0.56, 1.02, 0.02], [0.56, 1.14, 0.02], [0.18, 1.14]]), { seg: S(64) }), 'paslanmaz', { isim: 'boyun' }));
  g.add(K.bosluk(cylGeoY(0.18 * D, 0.18 * D, 0.38 * D, S(32)).translate(0, 0.97 * D, 0)));
  /* ── uzatılmış bonnet: ince cidarlı boyun + kanatçık + alt flanş; üstte salmastra gövdesi ── */
  const bon = [[0.27, 1.14], [0.56, 1.14, 0.02], [0.56, 1.26, 0.02], [0.31, 1.30, 0.06]];
  const kn = Y ? 5 : 2; for (let i = 0; i < kn; i++) { const y = 1.42 + i * 0.12; bon.push([0.31, y, 0], [0.43, y, 0.01], [0.43, y + 0.035, 0.01], [0.31, y + 0.035, 0]); }
  bon.push([0.31, 2.15, 0], [0.27, 2.15, 0]);
  g.add(K.mesh(donelGeo(THREE, pr(bon), { seg: S(72) }), 'paslanmaz', { isim: 'uzatılmış bonnet' }));
  /* radyasyon perdeleri (mil üzerinde sabit ince diskler): sıcak uçtan soğuk uca ısı sızıntısını keser */
  if (!K.D) for (const y of [1.38, 1.62, 1.86]) g.add(K.mesh(donelGeo(THREE, pr([[0.13, y], [0.26, y], [0.26, y + 0.014], [0.13, y + 0.014]]), { seg: S(40) }), 'inconel', { isim: 'radyasyon perdesi' }));
  if (Y) { const bc = civatalar(K, daireKonum(0.45 * D, 8, 1.26 * D, { faz: Math.PI / 8 }), 0.07 * D); if (bc) g.add(bc); }
  /* salmastra (stuffing box) gövdesi + V-halka yığını + fener halkası + Belleville + baskı somunu */
  g.add(K.mesh(donelGeo(THREE, pr([[0.20, 2.15], [0.52, 2.15, 0.02], [0.52, 2.28, 0.02], [0.40, 2.32, 0.05], [0.40, 2.62, 0.0], [0.20, 2.62]]), { seg: S(64) }), 'paslanmaz', { isim: 'salmastra gövdesi' }));
  const vh = []; for (let i = 0; i < 6; i++) { const y0 = 2.20 + i * 0.052; vh.push(donelGeo(THREE, pr([[0.125, y0], [0.195, y0], [0.195, y0 + 0.024], [0.16, y0 + 0.05], [0.125, y0 + 0.026]]), { seg: S(40) })); }
  g.add(K.mesh(birlestir(THREE, Y ? vh : vh.slice(0, 2)), 'kelF', { isim: 'V-halka salmastra yığını' }));
  g.add(K.mesh(donelGeo(THREE, pr([[0.125, 2.52], [0.195, 2.52], [0.195, 2.58], [0.125, 2.58]]), { seg: S(40) }), 'bakir', { isim: 'fener halkası' }));
  const sal = K.mesh(somunGeo(THREE, 0.62 * D, 0.2 * D, 0.2 * D), 'paslanmaz', { isim: 'baskı somunu' }); sal.position.y = 2.62 * D; g.add(sal);
  if (Y) {
    g.add(emniyetTeliDizisi(K, [[[0.25 * D, 2.72 * D, 0.28 * D], [0.34 * D, 2.40 * D, 0.40 * D]]], { r: 0.0045 * D, sarim: 6 }));
    for (let i = 0; i < 2; i++) { const o = K.mesh(oHalkaGeo(THREE, 0.16 * D, 0.018 * D), 'kaucuk'); o.position.y = (2.26 + i * 0.13) * D; g.add(o); }
  }
  /* ── adaptör: ISO 5211 köprü + tabla ── */
  const yTabla = 3.10;
  g.add(K.mesh(donelGeo(THREE, pr([[0.30, 2.62 + 0.20], [0.42, 2.82], [0.42, yTabla - 0.12, 0.02], [0.50, yTabla - 0.12, 0.02], [0.50, yTabla - 0.0, 0.02], [0.26, yTabla], [0.26, 2.82]]), { seg: S(64) }), 'siyahAnot', { isim: 'eyleyici köprüsü' }));
  const ayak = K.mesh(pahliKutuGeo(0.9 * D, 0.16 * D, 0.9 * D, 0.03 * D), 'siyahAnot', { isim: 'eyleyici tablası' }); ayak.position.y = yTabla * D + 0.08 * D; g.add(ayak);
  const tc = civatalar(K, daireKonum(0.55 * D, 4, (yTabla + 0.16) * D, { faz: Math.PI / 4 }), 0.07 * D); if (tc) g.add(tc);
  /* ── enstrümantasyon portları: küre boşluğu basınç tahliyesi (üst), drenaj (alt); AN rakor ── */
  const port = (x, s) => {
    const pg = new THREE.Group(); pg.position.x = x * D; if (s < 0) pg.rotation.x = Math.PI;
    pg.add(K.mesh(donelGeo(THREE, pr([[0.06, 0.78], [0.17, 0.78, 0], [0.17, 1.12, 0.03], [0.06, 1.12]]), { seg: S(32) }), 'paslanmaz', { isim: 'port bosu' }));
    pg.add(K.bosluk(cylGeoY(0.06 * D, 0.06 * D, 0.38 * D, S(20)).translate(0, 0.95 * D, 0)));
    if (Y) { const rk = anRakor(K, 0.045 * D, { uzun: 5 }); rk.position.y = 1.12 * D; pg.add(rk); }
    g.add(pg);
  };
  port(-0.80, 1); port(0.98, -1);
  /* ── eyleyici ── */
  const ey = secenek.eyleyici === 'elektromekanik' ? elektrikEyleyici(K, D) : pnomatikEyleyici(K, D);
  const eyY = (yTabla + 0.16) * D + ey.userData.boy / 2; ey.position.y = eyY; g.add(ey);
  /* ── akış ── */
  const akis = delikAkisi(K, D, 1.7 * D, AKIS_RENK[secenek.akiskan ?? 'lox']); g.add(akis);
  const durum = { acik: 1 };
  const ayarla = ({ acik = durum.acik, t = 0, akis: ak = true } = {}) => {
    durum.acik = kelepce(acik, 0, 1);
    const aci = (1 - durum.acik) * Math.PI / 2;
    bilye.rotation.y = aci; mil.rotation.y = aci; ey.userData.ayarla(aci);
    const A = kureselAlan(durum.acik);
    akis.visible = ak; akis.userData.ayarla({ t, hiz: 0.9 * D * 10 * A, yogun: A > 0.002 ? 1 : 0 });
    return { alanOrani: A, aciDer: aci * 180 / Math.PI };
  };
  ayarla({ acik: secenek.acik ?? 1 });
  return K.bitir({
    ad: 'Kriyojenik küresel vana', kaynak: 'gösterim (iki parçalı dövme gövdeli, muylulu, yaylı PCTFE yuvalı, uzatılmış bonnet\'li kriyojenik küresel vana; RS-25 MOV/MFV sınıfı genel yapı, ölçü alınmadı; açıklık: geometrik örtüşme, yasa.mjs)', olcek: D,
    baglanti: { giris: [-1.86 * D, 0, 0], cikis: [2.20 * D, 0, 0], eyleyici: [0, eyY + ey.userData.boy / 2, 0] },
    ayarla, parcalar: { bilye, mil, eyleyici: ey, akis },
  });
}


/**
 * KELEBEK VANA (wafer, iki eksantrik disk görünümü). secenek: cap, akiskan, detay. ayarla({ acik 0..1, t }).
 */
export function kurKelebekVana(THREE, M, secenek = {}) {
  const D = secenek.cap ?? 0.15, K = kurucu(THREE, M, { ...secenek, olcek: D, kesitTur: 'yarim' }), g = K.kok, a = D / 2;
  /* gövde halkası + üst boyun + alt muylu */
  g.add(K.mesh(donelGeo(THREE, [[a, -0.3 * D], [0.86 * D, -0.3 * D, 0.03 * D], [0.86 * D, 0.3 * D, 0.03 * D], [a, 0.3 * D], [a, 0.18 * D, 0], [a * 0.97, 0.15 * D, 0], [a * 0.97, -0.15 * D, 0], [a, -0.18 * D, 0]], { seg: 96, eksen: 'x' }), 'paslanmaz'));
  g.add(K.mesh(donelGeo(THREE, [[a * 0.97, -0.15 * D], [a * 1.02, -0.15 * D], [a * 1.02, 0.15 * D], [a * 0.97, 0.15 * D]], { seg: 96, eksen: 'x' }), 'kelF'));
  for (const s of [-1, 1]) {
    g.add(K.mesh(donelGeo(THREE, [[0.08 * D, 0.82 * D], [0.2 * D, 0.82 * D], [0.2 * D, 1.18 * D, 0.02 * D], [0.36 * D, 1.18 * D, 0.01 * D], [0.36 * D, 1.25 * D, 0.01 * D], [0.08 * D, 1.25 * D]].map(([r, y, f]) => [r, s * y, f ?? 0]), { seg: 40 }), 'paslanmaz'));
  }
  /* bağlantı flanşları (boru kısa parçaları) ve uzun saplamalar */
  for (const s of [-1, 1]) {
    const f = K.mesh(donelGeo(THREE, [[a, 0.3 * D], [1.2 * D, 0.3 * D, 0.01 * D], [1.2 * D, 0.44 * D, 0.01 * D], [0.62 * D, 0.46 * D, 0.03 * D], [0.56 * D, 0.62 * D, 0.06 * D], [0.56 * D, 1.0 * D], [a, 1.0 * D]].map(([r, y, f]) => [r, s * y, f ?? 0]), { seg: 96, eksen: 'x' }), 'paslanmaz');
    g.add(f);
  }
  if (K.Y) {
    const n = 8, r = 1.03 * D, ks = [];
    for (let i = 0; i < n; i++) { const f = (i + 0.5) / n * TAM; ks.push([Math.sin(f) * r, Math.cos(f) * r]); }
    const sap = K.ornekli(cylGeoY(0.04 * D, 0.04 * D, 1.1 * D, 10).rotateZ(Math.PI / 2), 'paslanmaz', n), m4 = new THREE.Matrix4();
    ks.forEach(([y, z], i) => { m4.makeTranslation(0, y, z); sap.setMatrixAt(i, m4); }); g.add(sap);
    const sg = somunGeo(THREE, 0.12 * D, 0.08 * D).rotateZ(-Math.PI / 2), som = K.ornekli(sg, 'paslanmaz', 2 * n);
    ks.forEach(([y, z], i) => { for (const s of [0, 1]) { m4.makeTranslation(s ? 0.44 * D : -0.52 * D, y, z); som.setMatrixAt(2 * i + s, m4); } }); g.add(som);
  }
  /* disk: mercek kesitli, göbek bosları; mil Y boyunca */
  const disk = new THREE.Group(); g.add(disk);
  const dp = [[0, -0.07 * D], [0.2 * D, -0.06 * D, -1], [0.4 * D, -0.035 * D, -1], [0.492 * D, -0.012 * D, 0.006 * D], [0.492 * D, 0.012 * D, 0.006 * D], [0.4 * D, 0.035 * D, -1], [0.2 * D, 0.06 * D, -1], [0, 0.07 * D]];
  /* çift eksantrik: disk merkezi mil ekseninden 0,035 D akış yönünde kaçık; yuva dönerken sürtünmeden ayrılır (gösterim) */
  const lens = K.mesh(donelGeo(THREE, dp, { seg: 64, eksen: 'x' }), 'paslanmaz', { isim: 'disk' }); lens.position.x = 0.035 * D; disk.add(lens);
  /* disk kenarında laminat sızdırmazlık halkası; mil-disk bağlantısında konik pimler */
  const lam = K.mesh(donelGeo(THREE, [[0.47 * D, -0.016 * D], [0.5 * D, -0.016 * D, 0], [0.5 * D, 0.016 * D, 0], [0.47 * D, 0.016 * D]], { seg: K.s(64), eksen: 'x' }), 'inconel', { isim: 'laminat conta' }); lam.position.x = 0.035 * D; disk.add(lam);
  if (K.Y) for (const sg of [-1, 1]) { const pn = K.mesh(cylGeoY(0.022 * D, 0.012 * D, 0.2 * D, 10).rotateX(Math.PI / 2), 'siyahAnot', { isim: 'konik pim' }); pn.position.set(0.0, sg * 0.3 * D, 0); disk.add(pn); }
  disk.add(K.mesh(donelGeo(THREE, [[0, -0.5 * D], [0.07 * D, -0.5 * D], [0.07 * D, 0.5 * D], [0, 0.5 * D]], { seg: 24 }), 'paslanmaz'));
  disk.add(K.mesh(cylGeoY(0.045 * D, 0.045 * D, 2.3 * D, 20), 'paslanmaz', { kes: false }));
  /* yuva tutucu halka (iki yüzde), salmastra flanşı ve iki saplama */
  for (const sg of [-1, 1]) g.add(K.mesh(donelGeo(THREE, [[0.5 * D, sg * 0.3 * D], [0.62 * D, sg * 0.3 * D, 0], [0.62 * D, sg * 0.34 * D, 0], [0.5 * D, sg * 0.34 * D]], { seg: K.s(64), eksen: 'x' }), 'inconel', { isim: 'yuva tutucu halka' }));
  g.add(K.mesh(pahliKutuGeo(0.7 * D, 0.1 * D, 0.34 * D, 0.02 * D).translate(0, 1.2 * D, 0), 'paslanmaz', { isim: 'salmastra flanşı' }));
  if (K.Y) { const gs = civatalar(K, [{ p: [0.26 * D, 1.25 * D, 0], n: [0, 1, 0] }, { p: [-0.26 * D, 1.25 * D, 0], n: [0, 1, 0] }], 0.06 * D); if (gs) g.add(gs); }
  /* eyleyici: kompakt elektrikli kutu */
  const ey = elektrikEyleyici(K, D * 0.7); ey.position.y = 1.25 * D + 0.25 * D + ey.userData.boy / 2; g.add(ey);
  const ayak = K.mesh(pahliKutuGeo(0.6 * D, 0.25 * D, 0.6 * D, 0.03 * D), 'siyahAnot'); ayak.position.y = 1.25 * D + 0.125 * D; g.add(ayak);
  const akis = delikAkisi(K, D, 0.98 * D, AKIS_RENK[secenek.akiskan ?? 'rp1']); g.add(akis);
  const ayarla = ({ acik = 1, t = 0, akis: ak = true } = {}) => {
    const k = kelepce(acik, 0, 1), aci = (1 - k) * Math.PI / 2;   // 0: disk akışa paralel (açık)
    ey.userData.ayarla(aci);
    /* disk normali: kapalıyken +X (akışa dik), açıkken Z (akışa paralel) */
    disk.rotation.y = aci - Math.PI / 2;
    const A = kelebekAlan(k); akis.visible = ak; akis.userData.ayarla({ t, hiz: 7 * D * A, yogun: A > 0.01 ? 1 : 0 });
    return { alanOrani: A, aciDer: aci * 180 / Math.PI };
  };
  ayarla({ acik: secenek.acik ?? 1 });
  return K.bitir({ ad: 'Kelebek vana', kaynak: 'gösterim (wafer gövde; açıklık A/A0 = 1 − cos θ, yasa.mjs)', olcek: D,
    baglanti: { giris: [-1.0 * D, 0, 0], cikis: [1.0 * D, 0, 0] }, ayarla, parcalar: { disk, eyleyici: ey, akis } });
}

/**
 * ÇEK VALF (yaylı popet, hat içi). secenek: cap, akiskan. ayarla({ dp (Pa) | kalkma 0..1, t }).
 * Kalkma yasası: cekValfKalkma(Δp) — açma basıncı CEK_VALF.pAcma (varsayım).
 */
export function kurCekValf(THREE, M, secenek = {}) {
  const D = secenek.cap ?? 0.05, K = kurucu(THREE, M, { ...secenek, olcek: D, kesitTur: 'yarim' }), g = K.kok, a = D / 2, L = 1.6 * D;
  /* iki parçalı gövde: giriş gövdesi (yuva) + çıkış gövdesi (yay kafesi), ortada vidalı birleşim ve altıgen */
  g.add(K.mesh(donelGeo(THREE, [[a * 0.8, -L], [0.62 * D, -L, 0.01 * D], [0.62 * D, -L + 0.5 * D, 0], [0.7 * D, -L + 0.5 * D, 0], [0.7 * D, -0.05 * D, 0], [0.64 * D, 0, 0], [0.44 * D, 0, 0], [0.44 * D, -0.12 * D, 0], [0.3 * D, -0.2 * D, 0], [0.3 * D, -0.3 * D, 0], [a * 0.8, -0.5 * D, 0.05 * D]], { seg: 64, eksen: 'x' }), 'paslanmaz'));
  g.add(K.mesh(somunGeo(THREE, 1.5 * D, 0.5 * D, 0.62 * D).rotateZ(-Math.PI / 2).translate(-L + 0.5 * D + 0.5 * D * 0, 0, 0), 'paslanmaz'));
  g.add(K.mesh(donelGeo(THREE, [[0.44 * D, 0], [0.7 * D, 0, 0], [0.7 * D, 0.7 * D, 0.03 * D], [0.62 * D, 0.8 * D, 0], [0.62 * D, L, 0.01 * D], [a * 0.8, L], [a * 0.8, 1.1 * D, 0], [0.5 * D, 0.95 * D, 0.05 * D], [0.5 * D, 0.12 * D, 0]], { seg: 64, eksen: 'x' }), 'paslanmaz'));
  /* AN rakor uçları: dişli görünüm (sıra halkalar) */
  if (K.Y) for (const s of [-1, 1]) {
    const p = []; for (let i = 0; i <= 10; i++) { const y = s * (L - 0.02 * D - i * 0.03 * D); p.push([0.6 * D + (i % 2 ? 0.025 * D : 0), y, -1]); }
    g.add(K.mesh(donelGeo(THREE, [[a * 0.8, s * L], ...p, [a * 0.8, s * (L - 0.32 * D)]], { seg: 48, eksen: 'x' }), 'maviAnot'));
  }
  /* popet + yumuşak sızdırmazlık + yay */
  const popet = new THREE.Group(); g.add(popet);
  popet.add(K.mesh(donelGeo(THREE, [[0, -0.14 * D], [0.26 * D, -0.04 * D, 0.01 * D], [0.4 * D, 0.03 * D, 0.01 * D], [0.4 * D, 0.1 * D, 0], [0.12 * D, 0.12 * D, 0], [0.12 * D, 0.55 * D], [0, 0.55 * D]], { seg: 48, eksen: 'x' }), 'paslanmaz', { kes: false }));
  const conta = K.mesh(oHalkaGeo(THREE, 0.33 * D, 0.025 * D).rotateZ(Math.PI / 2), 'kaucuk', { kes: false }); conta.position.x = 0.0; popet.add(conta);
  const yay = K.mesh(yayGeoX(THREE, 0.26 * D, 0.04 * D, 0.7 * D), 'paslanmaz', { kes: false }); g.add(yay);
  /* yuva eklentisi (PCTFE halka), yay kılavuz çubuğu ve üç kollu örümcek (spider) yay yatağı */
  g.add(K.mesh(donelGeo(THREE, [[0.30 * D, -0.22 * D], [0.42 * D, -0.22 * D, 0.01 * D], [0.42 * D, -0.04 * D, 0.01 * D], [0.30 * D, -0.04 * D]], { seg: K.s(48), eksen: 'x' }), 'kelF', { isim: 'yuva eklentisi' }));
  g.add(K.mesh(cylGeoY(0.05 * D, 0.05 * D, 0.62 * D, 14).rotateZ(Math.PI / 2).translate(0.98 * D, 0, 0), 'paslanmaz', { isim: 'yay kılavuzu' }));
  g.add(K.mesh(donelGeo(THREE, [[0.12 * D, 1.22 * D], [0.5 * D, 1.22 * D, 0], [0.5 * D, 1.32 * D, 0], [0.12 * D, 1.32 * D]], { seg: K.s(40), eksen: 'x' }), 'paslanmaz', { isim: 'örümcek halkası' }));
  if (K.Y) for (let i = 0; i < 3; i++) { const gr = new THREE.Group(); gr.position.x = 1.27 * D; gr.rotation.x = i / 3 * TAM; const k = K.mesh(pahliKutuGeo(0.1 * D, 0.28 * D, 0.1 * D, 0.01 * D), 'paslanmaz'); k.position.y = 0.3 * D; gr.add(k); g.add(gr); }
  const akis = new THREE.Group(); g.add(akis);
  const cizgiler = [];
  for (const s of [-1, 1]) {
    /* akış yolu iç hacimde kalır: yuva deliğinden (PCTFE yuva iç yarıçapı 0,30 D) geçer, popet konisi boyunca açılır, popet ağzının
       (0,40 D) dışından çıkış gövdesi cidarının (0,50 D) içinden dolanır, yay (dış 0,30 D) ile cidar arasından rakora iner. Giriş ucu rakorun 0,32 D önünde (yukarı akış borusundan gelen akış; bölüm etiketinin −1,9 D çapası çizgide kalır),
       çıkış ucu rakor ağzında */
    const c = akisCizgisi(K, [[-L - 0.32 * D, s * 0.04 * D, 0], [-L, s * 0.06 * D, 0], [-0.55 * D, s * 0.12 * D, 0], [-0.13 * D, s * 0.2 * D, 0], [0.1 * D, s * 0.36 * D, 0], [0.3 * D, s * 0.45 * D, 0], [0.9 * D, s * 0.39 * D, 0], [L, s * 0.1 * D, 0]], { n: 28, renk: AKIS_RENK[secenek.akiskan ?? 'helyum'], kalin: 0.035 * D, uzun: 0.3 * D });
    akis.add(c); cizgiler.push(c);
  }
  const ayarla = ({ dp = null, kalkma = null, t = 0, akis: ak = true } = {}) => {
    const k = kalkma ?? (dp != null ? cekValfKalkma(dp) : 1), x = 0.2 * D * k;
    popet.position.x = x;
    const Ly = 0.75 * D - x; yay.geometry.userData.boyAyarla(Ly); yay.position.x = 0.55 * D + x;
    akis.visible = ak; cizgiler.forEach(c => c.userData.ayarla({ t, hiz: 8 * D * k, yogun: k > 0.01 ? 1 : 0 }));
    return { kalkma: k };
  };
  ayarla({ kalkma: 1 });
  return K.bitir({ ad: 'Çek valf', kaynak: `gösterim (yaylı popet; açma basıncı ${CEK_VALF.pAcma / 1e3} kPa varsayım)`, olcek: D,
    baglanti: { giris: [-L, 0, 0], cikis: [L, 0, 0] }, ayarla, parcalar: { popet, yay, akis } });
}

/* X ekseni boyunca yay (yayGeo Y eksenli; -90° Z dönmesiyle +Y → +X). boyAyarla korunur. */
function yayGeoX(THREE, R, tel, boy) {
  const g = yayGeo(THREE, { R, tel, tur: 6, boy, radyal: 8, turBasina: 18 });
  const ayar = g.userData.boyAyarla;
  g.userData.boyAyarla = (L) => { ayar(L); const p = g.attributes.position, n = g.attributes.normal; for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i); p.setXY(i, y, -x); const nx = n.getX(i), ny = n.getY(i); n.setXY(i, ny, -nx); } p.needsUpdate = n.needsUpdate = true; g.computeBoundingSphere(); };
  g.userData.boyAyarla(boy);
  return g;
}
