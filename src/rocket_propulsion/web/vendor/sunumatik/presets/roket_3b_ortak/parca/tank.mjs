/* tank.mjs — tank parçaları: (1) küresel Ti blowdown tankı (elastomer diyaframlı ya da PMD'li), (2) ortak perdeli sıvı-sıvı roket
 * tankı (Al-Li, izogrid duvar, halka baffle, downcomer) (2026-12-05).
 *
 * KAYNAK ve ETİKET: bütün yapılar GÖSTERİMDİR (genel tank mimarisi; belirli bir ürünün çizimi değil). Sayısal davranış
 * presets/roket_tank_3b/model.mjs'tedir ve burada AYNI formüller yeniden yazılmıştır (kütüphane sayfaya bağımlı olmasın);
 * denetim.mjs ikisini karşılaştırır.
 *   blowdown   p·Vⁿ = sabit (Sutton & Biblarz, basınç beslemeli sistemler; türetim: politropik süreç). Diyafram bir "yuvarlanarak
 *              ters dönen" zardır: ekvatordaki sabit halkaya bağlı küresel zar, tepe bölgesi y = y_f düzlemine göre aynalanır
 *              (yüzey uzunluğu korunur); gaz hacmi V_g = 2·V_cap(h), h = R − y_f (kapalı biçim, denetimde sayısal integralle sınanır).
 *   diyafram   küresel Ti kabuk + EPDM (AF-E-332 sınıfı) zar: Northrop Grumman diyaframlı tank veri sayfaları (erişim 2026-12-05) yalnız
 *              liste düzeyinde okundu → yapı gösterim. Ti-6Al-4V ve cidar değerleri genel bilgi, doğrulanmadı.
 *   sıvı tank  çap 3,7 m, LOX 75 200 kg, RP-1 32 300 kg (Wikipedia "Falcon 9 Block 5", erişim 2026-12-05); ortak perde, izogrid ve
 *              downcomer ayrıntıları gösterim. Boyları propellant kütlesi ve yoğunluklardan (cevrim.mjs) bu dosya türetir.
 * Eksen +Y (tank ekseni). Blowdown tankı: ekvator y = 0. Sıvı tank: ortak perde kenar düzlemi y = 0, LOX üstte (+Y). */
import { kurucu, donelGeo, cylGeoY, civatalar, daireKonum, kaynakGeo, somunGeo, pahliKutuGeo, konnektor, boru, emniyetTeli, kanatGeo, birlestir, yonDuzelt, AKIS_RENK, TAM, kelepce, cubuk } from './temel.mjs';
import { anRakor, doldurmaVanasi, tupGovde, flansCifti } from './borulama.mjs';

const PI = Math.PI;
const koy = (grup, o) => { grup.add(o); return o; };

/* ── değişken profilli dönel ızgara: topoloji sabit, köşeler her karede yeniden yazılır ── */
/** N profil noktası (r, y), S dilim. yaz(P) köşe konumlarını ve normalleri günceller. kapali: profil son noktası ilk noktaya biner. */
export function degisenDonel(THREE, N, S = 48, { kapali = true } = {}) {
  const pos = new Float32Array(N * (S + 1) * 3), nor = new Float32Array(pos.length), idx = [];
  for (let i = 0; i < N - 1; i++) for (let j = 0; j < S; j++) { const a = i * (S + 1) + j, b = a + S + 1; idx.push(a, b, a + 1, a + 1, b, b + 1); }
  const g = new THREE.BufferGeometry();
  g.setAttribute('position', new THREE.BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.BufferAttribute(nor, 3)); g.setIndex(idx);
  let donuk = false;
  g.userData.yaz = (P) => {
    for (let i = 0; i < N; i++) for (let j = 0; j <= S; j++) {
      const f = j / S * TAM, r = P[i][0], k = (i * (S + 1) + j) * 3;
      pos[k] = r * Math.sin(f); pos[k + 1] = P[i][1]; pos[k + 2] = r * Math.cos(f);
    }
    g.attributes.position.needsUpdate = true;
    if (kapali && !donuk) { donuk = true; if (kapaliHacim(g, true) < 0) { for (let i = 0; i < idx.length; i += 3) { const t = idx[i + 1]; idx[i + 1] = idx[i + 2]; idx[i + 2] = t; } g.setIndex(idx); } }
    g.computeVertexNormals();
    /* dikiş: ilk ve son dilimin normallerini ortala (sürekli gölge) */
    const n = g.attributes.normal;
    for (let i = 0; i < N; i++) { const a = i * (S + 1), b = a + S, x = n.getX(a) + n.getX(b), y = n.getY(a) + n.getY(b), z = n.getZ(a) + n.getZ(b), l = Math.hypot(x, y, z) || 1; n.setXYZ(a, x / l, y / l, z / l); n.setXYZ(b, x / l, y / l, z / l); }
    n.needsUpdate = true; g.computeBoundingSphere(); g.computeBoundingBox();
  };
  return g;
}
/** Kapalı ağın işaretli hacmi (m³): Σ (a · (b × c)) / 6. Ters sarım negatif verir. */
export function kapaliHacim(geo, ham = false) {
  const p = geo.attributes.position, ix = geo.index ? geo.index.array : null, n = ix ? ix.length : p.count; let v = 0;
  for (let i = 0; i < n; i += 3) {
    const a = ix ? ix[i] : i, b = ix ? ix[i + 1] : i + 1, c = ix ? ix[i + 2] : i + 2;
    const ax = p.getX(a), ay = p.getY(a), az = p.getZ(a), bx = p.getX(b), by = p.getY(b), bz = p.getZ(b), cx = p.getX(c), cy = p.getY(c), cz = p.getZ(c);
    v += ax * (by * cz - bz * cy) - ay * (bx * cz - bz * cx) + az * (bx * cy - by * cx);
  }
  void ham; return v / 6;
}
/** (r, y) grafik bölgesi → kapalı profil: alt eğri r0 → R, sonra üst eğri R → r0, son nokta ilk noktaya biner. */
export function bolgeProfili(yAlt, yUst, r0, R, Nb = 36) {
  const rr = (i) => r0 + (R - r0) * Math.sin(PI / 2 * i / Nb), P = [];
  for (let i = 0; i <= Nb; i++) P.push([rr(i), yAlt(rr(i))]);
  for (let i = Nb; i >= 0; i--) { const r = rr(i); P.push([r, Math.max(yUst(r), yAlt(r))]); }
  P.push([P[0][0], P[0][1]]);
  return P;
}

/* ── ek malzemeler (M'de olmayan yüzeyler): M başına bir kez ── */
const EKT = new WeakMap();
function tankMalz(THREE, M) {
  if (EKT.has(M)) return EKT.get(M);
  const P = (o) => new THREE.MeshPhysicalMaterial(o), S = (o) => new THREE.MeshStandardMaterial(o);
  const E = {
    /* AF-E-332 sınıfı EPDM zar: mat, koyu gri-siyah; çift yüzlü (ince yüzey) */
    diyafram: S({ color: 0x2a2c30, metalness: 0, roughness: 0.62, side: THREE.DoubleSide }),
    /* kaynak çevresi renk değişimi (ısıdan etkilenen bölge: saman-mavi) */
    kaynakIz: P({ color: 0xa88f66, metalness: 1, roughness: 0.34 }),
    mmh: P({ color: 0xa8c9da, metalness: 0, roughness: 0.1, transparent: true, opacity: 0.42, depthWrite: false }),
    gaz: P({ color: 0xcdbdf2, metalness: 0, roughness: 0.1, transparent: true, opacity: 0.2, depthWrite: false }),
    isimPlaka: P({ color: 0xb9bdc3, metalness: 1, roughness: 0.5 }),
    pmdTel: P({ color: 0x8e9299, metalness: 1, roughness: 0.55 }),
    /* sıvı oksijen ve RP-1: M.lox / M.rp1 (saydam) */
    izogrid: P({ color: 0xc4c8ce, metalness: 1, roughness: 0.5 }),
    bal: P({ color: 0xd6a94a, metalness: 0.2, roughness: 0.6 }),   // petek çekirdek (eloksallı alüminyum folyo, altın-sarı)
  };
  EKT.set(M, E); return E;
}

/* ═════════════ 1. BLOWDOWN TANKI ═════════════ */
/* Küresel kapak hacmi (taban yarıçapı = küre yarıçapı değil; yükseklik h): V = π h² (3R − h) / 3  (küre kesiti) */
const kapHacmi = (R, h) => PI * h * h * (3 * R - h) / 3;
/** Gaz hacmi → ters dönme yüksekliği h = R − y_f (ikiye bölme). V_g = 2·V_cap(h) (türetim: diyafram aynalanan tepe + gaz). */
export function foldYuksekligi(Vg, R) {
  let a = 0, b = R * 2;
  for (let i = 0; i < 80; i++) { const m = 0.5 * (a + b); if (2 * kapHacmi(R, m) < Vg) a = m; else b = m; }
  return 0.5 * (a + b);
}
const sivGoreSeviye = (Vs, R) => { let a = 0, b = 2 * R; for (let i = 0; i < 80; i++) { const m = 0.5 * (a + b); if (kapHacmi(R, m) < Vs) a = m; else b = m; } return 0.5 * (a + b); };

/**
 * BLOWDOWN TANKI: küresel Ti-6Al-4V iki yarım kabuk (ekvator kaynağı), iç elastomer diyafram ('diyafram') ya da yüzey gerilimli
 * sünger ve vane'ler ('pmd'); üstte gaz doldurma/boşaltma vanası ve basınç algılayıcı, altta sıvı çıkışı + doldurma vanası;
 * ekvatorda üç montaj kulağı ve braketler; isim plakası, kablo demeti. secenek: ri (iç yarıçap; 0,25 m), tur 'diyafram' | 'pmd', ayak (false: braket ve güverte yok), kalin (cidar,
 * görsel; 0,0048 m). ayarla({ f (boşaltılan sıvı oranı 0..1), B (blowdown oranı), t }) → { Vg, Vs, h, p0'a göre kesir… }.
 * Kesit 'yarim'.
 */
export function kurBlowdownTanki(THREE, M, secenek = {}) {
  const Ri = secenek.ri ?? 0.25, tur = secenek.tur === 'pmd' ? 'pmd' : 'diyafram', kal = secenek.kalin ?? 0.0048, Ro = Ri + kal;
  const K = kurucu(THREE, M, { ...secenek, olcek: 2 * Ro, kesitTur: 'yarim' }), g = K.kok, E = tankMalz(THREE, M);
  const Vt = 4 / 3 * PI * Ri ** 3, rU = 0.0115, rA = 0.0105, rT = 0.0095;   // üst/alt delik yarıçapı, AN tüp yarıçapı
  const sg = K.s(96);

  /* kabuk: dış ve iç küre; üstte gaz portu, altta çıkış portu deliği */
  const th0 = Math.asin(rU * 1.2 / Ro), th1 = PI - Math.asin(rA * 1.2 / Ro), MM = 44, dis = [], ic = [];
  for (let i = 0; i <= MM; i++) { const a = th0 + (th1 - th0) * i / MM; dis.push([Ro * Math.sin(a), Ro * Math.cos(a), -1]); ic.push([Ri * Math.sin(a), Ri * Math.cos(a), -1]); }
  const kab = dis.concat(ic.reverse()); kab[0][2] = 0; kab[MM][2] = 0; kab[MM + 1][2] = 0; kab[kab.length - 1][2] = 0;
  const kabuk = K.mesh(donelGeo(THREE, kab, { seg: sg }), 'titanyum', { isim: 'küresel Ti kabuk' }); g.add(kabuk);
  /* ekvator kaynağı ve ısıdan etkilenen bant */
  koy(g, K.mesh(kaynakGeo(THREE, Ro, 0.0042, { seg: K.Y ? 160 : 80, dalga: 140 }), E.kaynakIz, { golge: false, isim: 'ekvator kaynağı' }));
  g.add(K.mesh(donelGeo(THREE, (() => { const p = []; for (let i = 0; i <= 6; i++) { const a = PI / 2 - 0.1 + 0.2 * i / 6; p.push([Ro * 1.0006 * Math.sin(a), Ro * 1.0006 * Math.cos(a), -1]); } for (let i = 6; i >= 0; i--) { const a = PI / 2 - 0.1 + 0.2 * i / 6; p.push([Ro * Math.sin(a) * 0.999, Ro * Math.cos(a) * 0.999, -1]); } p[0][2] = 0; p[6][2] = 0; p[7][2] = 0; p[13][2] = 0; return p; })(), { seg: sg }), E.kaynakIz, { golge: false }));

  /* portlar: kaynaklı boss + tüp */
  const yU = Ro * Math.cos(th0), yA = Ro * Math.cos(th1);   // yA < 0 (alt port tabanı)
  const boss = (s, rp, y0) => {
    const b = new THREE.Group();
    b.add(K.mesh(donelGeo(THREE, [[rp * 0.8, -0.016], [rp * 2.3, -0.016, 0.003], [rp * 2.3, -0.004, 0.002], [rp * 1.5, 0.012, 0.004], [rp * 1.5, 0.036], [rp * 0.8, 0.036]], { seg: K.s(48) }), 'titanyum', { isim: 'port bossu' }));
    koy(b, K.mesh(kaynakGeo(THREE, rp * 2.3, 0.0028, { seg: K.Y ? 64 : 32, dalga: 40 }), E.kaynakIz, { golge: false })).position.y = -0.01;
    b.position.y = y0; b.scale.y = s; return b;
  };
  g.add(boss(1, rU * 1.2, yU), boss(-1, rA * 1.2, yA));

  /* ÜST: gaz doldurma/boşaltma vanası + basınç algılayıcı (yan çıkış) */
  const ust = new THREE.Group(); ust.position.y = yU + 0.036; g.add(ust);
  ust.add(anRakor(K, rT, { L: 8 * rT }));
  const tee = K.mesh(somunGeo(THREE, 3.6 * rT, 3.0 * rT, rT * 0.8), 'paslanmaz'); tee.position.y = 8 * rT; ust.add(tee);
  const vana = doldurmaVanasi(K, rT); vana.position.y = 11 * rT; ust.add(vana);
  /* basınç algılayıcı: tee'nin yanından (+X) çıkan kısa tüp, altıgen gövde, konnektör ve kablo */
  const alg = new THREE.Group(); alg.position.y = 9.5 * rT; alg.rotation.z = -PI / 2; ust.add(alg);
  alg.add(tupGovde(K, rT * 0.55, rT * 0.95, 1 * rT, 5 * rT));
  const ag = K.mesh(somunGeo(THREE, 2.9 * rT, 1.6 * rT, rT * 0.5), 'paslanmaz'); ag.position.y = 4.4 * rT; alg.add(ag);
  alg.add(K.mesh(donelGeo(THREE, [[0, 5.8 * rT], [1.05 * rT, 5.8 * rT, 0.1 * rT], [1.05 * rT, 9.5 * rT, 0.1 * rT], [0, 9.5 * rT]], { seg: K.s(32) }), 'siyahAnot', { isim: 'basınç algılayıcı' }));
  const kn = konnektor(K, { r: 0.28 * rT, kablo: [[0, 3.8 * 0.28 * rT, 0], [0, 6 * 0.28 * rT, 0], [-0.003, 9 * 0.28 * rT, 0.02]] }); kn.position.y = 9.5 * rT; alg.add(kn);

  /* ALT: çıkış tüpü, flanş, T parça + sıvı doldurma/boşaltma vanası */
  const alt = new THREE.Group(); alt.position.y = yA - 0.036; alt.rotation.x = PI; g.add(alt);
  alt.add(anRakor(K, rT, { L: 7 * rT }));
  const cikisY = yA - 0.036 - 7 * rT;
  const hatt = boru(K, [[0, cikisY, 0], [0, cikisY - 0.03, 0], [0.025, cikisY - 0.055, 0], [0.12, cikisY - 0.055, 0]], rT, 'paslanmaz', { kes: true }); g.add(hatt);
  const fl = flansCifti(K, { r: rT, rb: 1.55 * rT, ro: 2.0 * rT, h: 0.4 * rT, n: 6, d: 0.2 * rT }); fl.rotation.z = -PI / 2; fl.position.set(0.14, cikisY - 0.055, 0); g.add(fl);
  const dv = doldurmaVanasi(K, rT); dv.position.set(0.075, cikisY - 0.055 - 0.0, 0); dv.rotation.z = PI; dv.position.y = cikisY - 0.055 - rT; g.add(dv);

  /* montaj: üç kulak + braket + güverte plakası */
  const yDeck = -Ro - 0.2, aci = [PI / 2 + 0.0, PI / 2 + TAM / 3, PI / 2 + 2 * TAM / 3];
  koy(g, K.mesh(donelGeo(THREE, [[Ro, -0.014], [Ro + 0.006, -0.014, 0.002], [Ro + 0.006, 0.014, 0.002], [Ro, 0.014]], { seg: sg }), 'titanyum', { isim: 'ekvator bandı' }));
  const kul = [], pv = [], ayakVar = secenek.ayak !== false;   // ayak: false → braket ve güverte plakası yok (tank bir yapıya monte)
  aci.forEach((a) => {
    const c = Math.cos(a), s = Math.sin(a), grp = new THREE.Group(); grp.rotation.y = -a + PI / 2; g.add(grp);
    grp.add(K.mesh(pahliKutuGeo(0.085, 0.028, 0.05, 0.004).translate(Ro + 0.045, 0, 0), 'titanyum', { isim: 'montaj kulağı' }));
    const cv = civatalar(K, [{ p: [Ro + 0.068, 0.014, 0], n: [0, 1, 0] }], 0.0085, 'paslanmaz'); if (cv) grp.add(cv);
    /* delik halkası (pul) */
    koy(grp, K.mesh(donelGeo(THREE, [[0.0055, 0.0], [0.011, 0.0], [0.011, 0.003], [0.0055, 0.003]], { seg: K.s(24) }), 'paslanmaz')).position.set(Ro + 0.068, 0.0145, 0);
    /* montaj ayağı: her kulakta bipod — iki titanyum boru payanda, iki ucunda küresel mafsal (rod end), güvertede çatal bağlantı.
       Bipodlar tankı üç noktadan statik belirli taşır; ısıl uzama mafsallarda serbest kalır (uzay aracı tank montajında olağan düzen:
       genel bilgi; ölçüler GÖSTERİM). Eski düz levha braket ince bir şerit gibi okunuyordu. */
    const ay = new THREE.Group(); grp.add(ay);
    if (ayakVar) {
      const ust = [Ro + 0.068, -0.017, 0], yA = yDeck + 0.034, aT = 0.085;
      ay.add(K.mesh(pahliKutuGeo(0.03, 0.012, 0.032, 0.003).translate(ust[0], ust[1] + 0.001, 0), 'titanyum', { isim: 'kulak çatalı' }));
      for (const sz of [-1, 1]) {
        const alt = [Ro + 0.1, yA, sz * aT], d = [alt[0] - ust[0], alt[1] - ust[1], alt[2] - ust[2]], L = Math.hypot(...d), u = d.map(v => v / L), rM = 0.0105;
        /* boru gövde mafsal kafaları arasında: uçlarda dişli rod-end gövdesi (ince), ortada boru */
        const a1 = ust.map((v, k) => v + u[k] * rM * 1.2), b1 = alt.map((v, k) => v - u[k] * rM * 1.2);
        const a2 = ust.map((v, k) => v + u[k] * L * 0.16), b2 = alt.map((v, k) => v - u[k] * L * 0.16);
        ay.add(cubuk(K, a2, b2, 0.0078, 'titanyum', { isim: 'bipod payanda' }));
        ay.add(cubuk(K, a1, a2, 0.0046, 'paslanmaz', { isim: 'rod end' }), cubuk(K, b2, b1, 0.0046, 'paslanmaz'));
        for (const p of [a2, b2]) { const sm = K.mesh(somunGeo(THREE, 0.0135, 0.005), 'paslanmaz', { isim: 'kontra somun' }); sm.position.set(...p); sm.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), new THREE.Vector3(...u)); ay.add(sm); }
        for (const p of [ust, alt]) { const k = K.mesh(new THREE.SphereGeometry(rM, K.s(16), K.s(12)), 'paslanmaz', { isim: 'küresel mafsal' }); k.position.set(...p); ay.add(k); }
        /* güverte çatalı: taban + iki kulak, mafsal pimi */
        ay.add(K.mesh(pahliKutuGeo(0.05, 0.008, 0.036, 0.002).translate(alt[0], yDeck + 0.01, alt[2]), 'titanyum', { isim: 'güverte çatalı' }));
        for (const sx of [-1, 1]) ay.add(K.mesh(pahliKutuGeo(0.006, yA - yDeck - 0.006, 0.026, 0.0015).translate(alt[0] + sx * (rM + 0.004), (yA + yDeck + 0.014) / 2, alt[2]), 'titanyum'));
        ay.add(cubuk(K, [alt[0] - rM - 0.009, yA, alt[2]], [alt[0] + rM + 0.009, yA, alt[2]], 0.003, 'paslanmaz', { isim: 'mafsal pimi' }));
        const cv2 = civatalar(K, [{ p: [alt[0] - 0.018, yDeck + 0.014, alt[2] + 0.012], n: [0, 1, 0] }, { p: [alt[0] + 0.018, yDeck + 0.014, alt[2] - 0.012], n: [0, 1, 0] }], 0.0055, 'paslanmaz'); if (cv2) ay.add(cv2);
      }
    }
    void c; void s; kul.push(grp); pv.push(ay);
  });
  if (ayakVar) {
    g.add(K.mesh(donelGeo(THREE, [[0.05, yDeck - 0.006], [Ro + 0.17, yDeck - 0.006, 0.004], [Ro + 0.17, yDeck + 0.006, 0.004], [0.05, yDeck + 0.006]], { seg: sg }), 'aluminyum', { isim: 'güverte plakası' }));
    g.add(K.mesh(donelGeo(THREE, [[Ro + 0.15, yDeck + 0.006], [Ro + 0.17, yDeck + 0.006], [Ro + 0.17, yDeck + 0.02], [Ro + 0.15, yDeck + 0.02]], { seg: sg }), 'aluminyum'));
  }

  /* isim plakası (yazısız: gravür çerçevesi + perçinler) ve kablo demeti */
  const nrm = new THREE.Vector3(Math.sin(1.9), Math.cos(1.9) * 0.0 + 0.0, Math.cos(1.9)), plakaA = 2.5, pn = new THREE.Vector3(Math.sin(plakaA) * 0.8, 0.5, Math.cos(plakaA) * 0.8).normalize();
  void nrm;
  const plaka = new THREE.Group(); plaka.position.copy(pn).multiplyScalar(Ro + 0.0008); plaka.quaternion.setFromUnitVectors(new THREE.Vector3(0, 0, 1), pn); g.add(plaka);
  plaka.add(K.mesh(new THREE.BoxGeometry(0.09, 0.055, 0.0016), E.isimPlaka, { kes: false, golge: false, isim: 'isim plakası' }));
  plaka.add(K.mesh(new THREE.BoxGeometry(0.078, 0.043, 0.0018), 'siyahAnot', { kes: false, golge: false }));
  plaka.add(K.mesh(new THREE.BoxGeometry(0.074, 0.039, 0.002), E.isimPlaka, { kes: false, golge: false }));
  for (const [x, y] of [[-0.039, -0.023], [0.039, -0.023], [-0.039, 0.023], [0.039, 0.023]]) { const rv = K.mesh(cylGeoY(0.0015, 0.0015, 0.0022, 10).rotateX(PI / 2), 'paslanmaz', { kes: false, golge: false }); rv.position.set(x, y, 0.0006); plaka.add(rv); }
  /* kablo demeti: algılayıcıdan kabuk yüzeyi boyunca ısıtıcı/algılayıcı kutusuna; bantlarla kelepçeli */
  const yol = []; for (let i = 0; i <= 10; i++) { const u = i / 10, th = 0.28 + u * 1.25, ph = 0.2; const rr = Ro + 0.004; yol.push([rr * Math.sin(th) * Math.sin(ph), rr * Math.cos(th), rr * Math.sin(th) * Math.cos(ph)]); }
  const kablo = new THREE.CatmullRomCurve3(yol.map(p => new THREE.Vector3(...p)));
  g.add(K.mesh(new THREE.TubeGeometry(kablo, 40, 0.0028, 8, false), 'kaucuk', { kes: false, golge: false, isim: 'kablo demeti' }));
  if (K.Y) { const bant = K.ornekli(donelGeo(THREE, [[0.0026, -0.0022], [0.0034, -0.0022], [0.0034, 0.0022], [0.0026, 0.0022]], { seg: 12 }), 'siyahAnot', 4, { kes: false, golge: false }), m4 = new THREE.Matrix4(), tq = new THREE.Quaternion(), yv = new THREE.Vector3(0, 1, 0);
    for (let i = 0; i < 4; i++) { const u = 0.15 + i * 0.22, p = kablo.getPointAt(u), tg = kablo.getTangentAt(u); tq.setFromUnitVectors(yv, tg); m4.compose(p, tq, new THREE.Vector3(1, 1, 1)); bant.setMatrixAt(i, m4); }
    bant.instanceMatrix.needsUpdate = true; g.add(bant); }

  /* ── iç: diyafram ya da PMD, sıvı ve gaz hacimleri ── */
  const NB = 34, Nprof = 2 * (NB + 1) + 1, S = K.s(64), RiS = Ri * 0.998;
  const suMz = K.m(E.mmh, false), gazMz = K.m(E.gaz, false);
  for (const mz of [suMz, gazMz]) { mz.side = THREE.DoubleSide; mz.polygonOffset = true; mz.polygonOffsetFactor = -2; mz.polygonOffsetUnits = -2; }
  const sivi = new THREE.Mesh(degisenDonel(THREE, Nprof, S), suMz), gaz = new THREE.Mesh(degisenDonel(THREE, Nprof, S), gazMz);
  for (const m of [sivi, gaz]) { m.userData.akis = true; m.frustumCulled = false; K.kesKayit(m); g.add(m); }
  gaz.renderOrder = 3; sivi.renderOrder = 2;
  const kure = (r) => Math.sqrt(Math.max(0, RiS * RiS - r * r));
  let zar = null, zarGeo = null, halka = null, vane = [], sunger = null;
  if (tur === 'diyafram') {
    const NZ = 72; zarGeo = degisenDonel(THREE, NZ, S, { kapali: false });
    zar = new THREE.Mesh(zarGeo, K.m(E.diyafram, true)); zar.userData.kapaksiz = true; zar.userData.arka = null; K.kesKayit(zar); zar.castShadow = true; zar.frustumCulled = false; zar.userData.zar = true; g.add(zar);
    /* tutma halkası (ekvatorda iç kelepçe) + zar boncuğu */
    g.add(K.mesh(donelGeo(THREE, [[Ri - 0.02, -0.007], [Ri, -0.007, 0.0015], [Ri, 0.007, 0.0015], [Ri - 0.02, 0.007]], { seg: sg }), 'paslanmaz', { isim: 'diyafram tutma halkası' }));
    halka = K.mesh(new THREE.TorusGeometry(RiS - 0.011, 0.0042, 10, K.s(96)).rotateX(PI / 2), 'kaucuk', { golge: false }); g.add(halka);
  } else {
    /* PMD: dört vane (kanatlı levha), çıkışa sünger (gözenekli ekran) */
    const vgeo = (psi) => kanatGeo(THREE, (u, v) => {
      const th = 0.16 + u * 1.5, rw = RiS - 0.0015, w = 0.34 * Ri * (1 - 0.45 * u);
      const wx = rw * Math.sin(th) * Math.cos(psi), wy = -rw * Math.cos(th), wz = rw * Math.sin(th) * Math.sin(psi), L = Math.hypot(wx, wy, wz);
      const k = v * w / L; return { p: [wx - wx * k, wy - wy * k, wz - wz * k], d: [-Math.sin(psi), 0, Math.cos(psi)] };
    }, { nu: 22, nv: 4, kalin: () => 0.0032 });
    for (let i = 0; i < 4; i++) { const v = K.mesh(vgeo(i * PI / 2 + 0.4), E.pmdTel, { kes: true, isim: 'vane' }); vane.push(v); g.add(v); }
    sunger = K.mesh(donelGeo(THREE, [[0, -Ri + 0.001], [0.052, -Ri + 0.001, 0.004], [0.052, -Ri + 0.026, 0.004], [0.034, -Ri + 0.04, 0.006], [0, -Ri + 0.04]], { seg: K.s(40) }), E.pmdTel, { isim: 'yüzey gerilimli sünger' }); g.add(sunger);
    g.add(K.mesh(donelGeo(THREE, [[0.05, -Ri + 0.001], [0.058, -Ri + 0.001], [0.058, -Ri + 0.009], [0.05, -Ri + 0.009]], { seg: K.s(40) }), 'siyahAnot'));
  }

  const ref = { f: 0, B: 3.5, h: 0 };
  const ayarla = ({ f = 0, B = 3.5, t = 0 } = {}) => {
    const Vg0 = Vt / B, Vg = Vg0 + kelepce(f, 0, 1) * (Vt - Vg0), Vs = Vt - Vg;
    let ust0 = null, alt0 = null;
    if (tur === 'diyafram') {
      const h = foldYuksekligi(Vg, Ri), yf = Ri - h, rf = Math.sqrt(Math.max(0, Ri * Ri - yf * yf));
      const NZ = 72, P = []; for (let i = 0; i < NZ; i++) { const r = RiS * 0.995 * Math.sin(PI / 2 * i / (NZ - 1)); const yo = kure(r); P.push([r, r < rf ? 2 * yf - yo : yo]); }
      /* ters dönme kıvrımı (tor yuvarlama): yakın komşularla yumuşat */
      for (let pass = 0; pass < 6; pass++) { const Y = P.map(p => p[1]); for (let i = 1; i < NZ - 1; i++) if (Math.abs(P[i][0] - rf) < 0.07 * Ri) P[i][1] = 0.25 * Y[i - 1] + 0.5 * Y[i] + 0.25 * Y[i + 1]; }
      zarGeo.userData.yaz(P);
      const yd = (r) => { for (let i = 0; i < NZ - 1; i++) if (P[i + 1][0] >= r) { const a = P[i], b = P[i + 1], u = (r - a[0]) / Math.max(1e-9, b[0] - a[0]); return a[1] + u * (b[1] - a[1]); } return P[NZ - 1][1]; };
      sivi.geometry.userData.yaz(bolgeProfili((r) => -kure(r), (r) => yd(r), 0, RiS, NB));
      gaz.geometry.userData.yaz(bolgeProfili((r) => yd(r), (r) => kure(r), 0, RiS, NB));
      ref.h = h; ust0 = yf;
    } else {
      const h = sivGoreSeviye(Vs, Ri), yl = -Ri + h;
      const yUst = (r) => Math.min(kure(r), yl + 0.012 * Ri * (r / RiS) ** 4 * 8);
      sivi.geometry.userData.yaz(bolgeProfili((r) => -kure(r), yUst, 0, RiS, NB));
      gaz.geometry.userData.yaz(bolgeProfili((r) => Math.max(yUst(r), -kure(r)), (r) => kure(r), 0, RiS, NB));
      ref.h = h; alt0 = yl;
    }
    ref.f = f; ref.B = B; void t;
    return { Vt, Vg0, Vg, Vs, h: ref.h, yf: ust0, yl: alt0 };
  };
  ayarla({});
  return K.bitir({ ad: tur === 'diyafram' ? 'Blowdown tankı (diyaframlı)' : 'Blowdown tankı (PMD)', olcek: 2 * Ro,
    kaynak: 'gösterim (küresel Ti blowdown tankı: kaynaklı yarım kabuklar, AF-E-332 sınıfı elastomer diyafram ya da yüzey gerilimli PMD); p·Vⁿ = sabit (türetim)',
    baglanti: { gaz: [0, yU + 0.036 + 0.1, 0], cikis: [0.14, cikisY - 0.055, 0], kulak: [Ro + 0.068, 0, 0] }, ayarla,
    parcalar: { kabuk, zar, sivi, gaz, vane, sunger, ust, alt, plaka, vana, dv, kulaklar: kul },
    ek: { Ri, Ro, Vt, tur, kalin: kal, yU, yA } });
}

/* ═════════════ 2. SIVI-SIVI ROKET TANKI (ortak perdeli) ═════════════ */
const eli = (r, R, h) => h * Math.sqrt(Math.max(0, 1 - (r / R) ** 2));
/* model.mjs'teki LL, LF ile aynı sayılar (siviTankOlcu() çıktısı; denetim eşitliği sınar): çap 3,7 m, LOX 75 200 kg, RP-1 32 300 kg */
export const SIVI_OLCU = Object.freeze({ R: 1.85, hd: 1.11, db: 0.925, gp: 0.18, LL: 4.517667293896596, LF: 3.71978086285048, rdD: 0.115 });

/**
 * SIVI-SIVI TANK (Falcon 9 ikinci kademe sınıfı yerleşim; gösterim): LOX üstte, RP-1 altta, ortak perde (alüminyum üst ve alt deri, petek çekirdek,
 * RP-1 yüzünde köpük) aşağı dışbükey çanak. Cidar Al-Li 2195 (görselde 30 mm: gerçek ≈ mm), LOX bölmesinde ortogrid, RP-1 bölmesinde izogrid kaburga,
 * iki halka baffle'lı iki bölme, LOX downcomer (yalıtımlı, RP-1 tankından geçer), anti-vorteks hunisi, üst basınçlandırma difüzörü, kapasitif seviye
 * sensörleri. Dışta: sürtünme kaynağı (FSW) dikişleri, kızaklar, kablo tüneli, üst kubbede köpük. secenek: olcu (SIVI_OLCU). Kesit 'yarim'.
 * ayarla({ q (dolu oran 0..1) }) → { yL, yF, VL, VF }.
 */
export function kurSiviTank(THREE, M, secenek = {}) {
  const o = { ...SIVI_OLCU, ...(secenek.olcu ?? {}) }, R = o.R, hd = o.hd, db = o.db, gp = o.gp, LL = o.LL, LF = o.LF, rdD = o.rdD, t = 0.03, Ro = R + t;
  const K = kurucu(THREE, M, { ...secenek, olcek: 2 * Ro, kesitTur: 'yarim', matlik: 0.1 }), g = K.kok, E = tankMalz(THREE, M);
  const Y = K.Y, sg = K.s(128), yogun = Y ? 1 : 0.5;
  const rTop = 0.16, rBot = 0.2, rh = 0.135, rdo = 0.1, rdi = 0.088;
  const topY = (r) => LL + eli(r, R, hd), botY = (r) => -LF - eli(r, R, hd), bowl = (r, d) => -eli(r, R, d);
  const topO = (r) => LL + eli(r, Ro, hd + t), botO = (r) => -LF - eli(r, Ro, hd + t);

  /* ── 1. dış kabuk (tek parça dönel katı: üst kubbe → gövde → alt kubbe), içte R, dışta R + t ── */
  const kabP = []; const A0 = Math.asin(rTop / Ro), B0 = Math.asin(rBot / Ro), nd = 26;
  for (let i = 0; i <= nd; i++) { const a = A0 + (PI / 2 - A0) * i / nd; kabP.push([Ro * Math.sin(a), LL + (hd + t) * Math.cos(a), -1]); }       // üst kubbe (dış), kutuptan kenara
  kabP.push([Ro, -LF, 0]);
  for (let i = 0; i <= nd; i++) { const b = (1 - i / nd) * (PI / 2 - B0) + B0; kabP.push([Ro * Math.sin(b + 0 * 1) * 0 + Ro * Math.cos(PI / 2 - b), -LF - (hd + t) * Math.cos(b), -1]); }
  /* alt kubbe dış: r = Ro·sin(b), y = −LF − (hd+t)·cos(b); b: π/2 (kenar) → B0 (kutup) */
  kabP.length = nd + 2;
  for (let i = 0; i <= nd; i++) { const b = PI / 2 - (PI / 2 - B0) * i / nd; kabP.push([Ro * Math.sin(b), -LF - (hd + t) * Math.cos(b), -1]); }
  const icP = [];
  for (let i = 0; i <= nd; i++) { const a = A0 + (PI / 2 - A0) * i / nd; icP.push([R * Math.sin(a), LL + hd * Math.cos(a), -1]); }
  icP.push([R, -LF, 0]);
  for (let i = 0; i <= nd; i++) { const b = PI / 2 - (PI / 2 - B0) * i / nd; icP.push([R * Math.sin(b), -LF - hd * Math.cos(b), -1]); }
  const kabLoop = kabP.concat(icP.reverse()); kabLoop[0][2] = 0; kabLoop[kabLoop.length - 1][2] = 0; kabLoop[kabP.length - 1][2] = 0; kabLoop[kabP.length][2] = 0;
  const kabuk = K.mesh(donelGeo(THREE, kabLoop, { seg: sg }), 'aluminyum', { isim: 'Al-Li 2195 tank kabuğu' }); g.add(kabuk);

  /* ── 2. ortak perde: katmanlar y(r) = −db·w − f·gp·w, w = √(1−(r/R)²) ── */
  const katman = (f0, f1, ad, isim) => {
    const NP = 30, ust = [], alt = [];
    for (let i = 0; i <= NP; i++) { const r = rh + (R - rh) * Math.sin(PI / 2 * i / NP), w = Math.sqrt(Math.max(0, 1 - (r / R) ** 2)); ust.push([r, -db * w - f0 * gp * w, -1]); alt.push([r, -db * w - f1 * gp * w, -1]); }
    const lp = ust.concat(alt.reverse()); lp[0][2] = 0; lp[NP][2] = 0; lp[NP + 1][2] = 0; lp[lp.length - 1][2] = 0;
    return K.mesh(donelGeo(THREE, lp, { seg: sg }), ad, { isim });
  };
  const perdeUst = katman(0, 0.07, 'aluminyum', 'ortak perde üst derisi'), perdeAlt = katman(0.70, 0.77, 'aluminyum', 'ortak perde alt derisi'), perdeKopuk = katman(0.77, 1.0, 'kopuk', 'RP-1 yüzü köpük yalıtımı');
  g.add(perdeUst, perdeAlt, perdeKopuk);
  /* petek çekirdek: eşit alanlı altın-açı dizilimiyle örnekli altıgen prizmalar, çanak normaline dik (gösterim: hücre ≈ 0,15 m) */
  const NH = Math.round(380 * yogun), hex = K.ornekli(cylGeoY(0.075, 0.075, 1, 6), E.bal, NH, { isim: 'petek çekirdek' });
  { const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), yv = new THREE.Vector3(0, 1, 0), n = new THREE.Vector3(), sc = new THREE.Vector3(), pp = new THREE.Vector3(), a0 = rh + 0.1, a1 = R - 0.22;
    for (let i = 0; i < NH; i++) {
      const u = (i + 0.5) / NH, r = Math.sqrt(a0 * a0 + u * (a1 * a1 - a0 * a0)), ph = i * 2.399963, x = r / R, w = Math.sqrt(1 - x * x);
      const yTop = -db * w - 0.07 * gp * w, yBot = -db * w - 0.70 * gp * w, ym = (yTop + yBot) / 2, hv = (yTop - yBot);
      const dy = db * x / (R * Math.max(w, 1e-3)) * (1 + 0.07 * gp / db);  // dy/dr ≈ db r / (R² w)
      n.set(-dy * Math.sin(ph), 1, -dy * Math.cos(ph)).normalize(); q.setFromUnitVectors(yv, n);
      pp.set(r * Math.sin(ph), ym, r * Math.cos(ph)); sc.set(1, Math.max(0.02, hv * n.y), 1); m4.compose(pp, q, sc); hex.setMatrixAt(i, m4);
    } hex.instanceMatrix.needsUpdate = true; }
  g.add(hex);
  /* merkez yaka: downcomer geçişi, cıvatalı flanş + conta */
  g.add(K.mesh(donelGeo(THREE, [[rdo * 1.02, -db - 0.06], [rh + 0.04, -db - 0.06, 0.01], [rh + 0.04, -db + 0.05, 0.01], [rdo * 1.02, -db + 0.05]], { seg: K.s(64) }), 'aluminyum', { isim: 'perde yakası' }));
  const cvY = civatalar(K, daireKonum(rh + 0.02, 16, -db + 0.05, { yon: 1 }), 0.012, 'paslanmaz'); if (cvY) g.add(cvY);
  /* perde kenar kaynağı (kabuk–perde) */
  koy(g, K.mesh(kaynakGeo(THREE, Ro, 0.032, { seg: Y ? 256 : 128, dalga: 220 }), 'paslanmaz', { golge: false, isim: 'perde kenar kaynağı' }));

  /* ── 3. downcomer: huni + yalıtımlı boru, RP-1 tankından geçer ── */
  const dc = new THREE.Group(); g.add(dc);
  const yHuni = -db + 0.02, yAlt = -LF - hd - 0.28;
  dc.add(K.mesh(donelGeo(THREE, [[rdi, yAlt], [rdo, yAlt, 0], [rdo, -db - gp - 0.02, 0], [rdo * 1.5, -db - 0.02, 0.05], [0.3, yHuni + 0.34, 0.06], [0.3 - 0.012, yHuni + 0.34], [rdo * 1.5 - 0.012, -db - 0.02 + 0.012, 0.04], [rdi, -db - gp - 0.02]], { seg: K.s(72) }), 'paslanmaz', { isim: 'LOX downcomer + anti-vorteks hunisi' }));
  dc.add(K.mesh(donelGeo(THREE, [[rdo, yAlt + 0.25], [rdD, yAlt + 0.25, 0.01], [rdD, -db - gp - 0.03], [rdo, -db - gp - 0.03]], { seg: K.s(64) }), 'kopuk', { isim: 'downcomer köpük yalıtımı' }));
  for (let i = 0; i < 2; i++) { const a = K.mesh(new THREE.BoxGeometry(0.012, 0.3, 0.6), 'aluminyum', { isim: 'anti-vorteks levhası' }); a.position.set(0, yHuni + 0.34 + 0.1, 0); a.rotation.y = i * PI / 2; a.position.y = yHuni + 0.5; dc.add(a); }
  dc.add(K.mesh(donelGeo(THREE, [[0, yHuni + 0.8], [0.34, yHuni + 0.8, 0.02], [0.34, yHuni + 0.83, 0.02], [0, yHuni + 0.83]], { seg: K.s(48) }), 'aluminyum', { isim: 'anti-vorteks diski' }));
  for (let i = 0; i < 4; i++) { const a = i / 4 * TAM + 0.3, d = new THREE.Group(); d.position.set(Math.sin(a) * 0.3, yHuni + 0.34, Math.cos(a) * 0.3); d.add(K.mesh(cylGeoY(0.008, 0.008, 0.48, 8), 'aluminyum')); d.children[0].position.y = 0.24; dc.add(d); }
  /* örümcek bağlar (iki seviye, üçer kol): RP-1 tankında downcomer'i gövdeye bağlar */
  const bag = K.ornekli(new THREE.BoxGeometry(R - rdD - 0.1, 0.03, 0.03).translate((R - rdD - 0.1) / 2 + rdD, 0, 0), 'aluminyum', 6, { isim: 'örümcek bağ' });
  { const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Vector3(0, 1, 0); let k = 0;
    for (const yy of [-1.4, -2.6]) for (let a = 0; a < 3; a++) { q.setFromAxisAngle(e, a * TAM / 3 + 0.5 + (yy < -2 ? 0.5 : 0)); m4.makeRotationFromQuaternion(q).setPosition(0, yy, 0); bag.setMatrixAt(k++, m4); }
    bag.instanceMatrix.needsUpdate = true; g.add(bag); }
  /* alt kubbe geçişi: kutup yakası + flanş + boru */
  g.add(K.mesh(donelGeo(THREE, [[rdD, botY(rBot) - 0.12], [rBot + 0.05, botY(rBot) - 0.12, 0.01], [rBot + 0.05, botY(rBot) + 0.1, 0.01], [rdD, botY(rBot) + 0.1]], { seg: K.s(64) }), 'aluminyum', { isim: 'alt kutup yakası' }));
  const fl = flansCifti(K, { r: rdo, rb: 1.5 * rdo, ro: 1.9 * rdo, h: 0.4 * rdo, n: 12, d: 0.17 * rdo }); fl.position.y = yAlt - 0.1; g.add(fl);

  /* ── 4. halka baffle'lar (LOX: 2, RP-1: 2): halka plaka + kenar kıvrımı + kaynak ── */
  const halka = (y) => { const w = 0.3; return K.mesh(donelGeo(THREE, [[R - w, y - 0.007], [R - 0.005, y - 0.007], [R - 0.005, y + 0.007], [R - w, y + 0.007], [R - w, y + 0.04], [R - w - 0.012, y + 0.04], [R - w - 0.012, y - 0.007]], { seg: K.s(96) }), 'aluminyum', { isim: 'halka baffle' }); };
  const baffles = [1.25, 3.05, -1.0, -2.45].map(y => { const b = halka(y); g.add(b); return b; });
  /* baffle kaburgaları (üçgen takviye) örnekli */
  { const kb = K.ornekli(new THREE.BoxGeometry(0.2, 0.03, 0.006).translate(R - 0.15, 0.0, 0), 'aluminyum', 4 * 24, { golge: false }), m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Vector3(0, 1, 0);
    let k = 0; for (const y of [1.25, 3.05, -1.0, -2.45]) for (let a = 0; a < 24; a++) { q.setFromAxisAngle(e, a / 24 * TAM); m4.makeRotationFromQuaternion(q).setPosition(0, y - 0.035, 0); kb.setMatrixAt(k++, m4); }
    kb.instanceMatrix.needsUpdate = true; g.add(kb); }

  /* ── 5. iç kaburga ağı: LOX bölmesinde ORTOGRİD, RP-1 bölmesinde İZOGRİD ── */
  const Rg = R - 0.004, kalinK = 0.014, yukK = 0.035;
  { // ortogrid: eksenel kaburgalar + çevresel halkalar
    const NA = Math.round(60 * yogun), ax = K.ornekli(new THREE.BoxGeometry(kalinK, LL - 0.3, yukK).translate(-Rg + yukK / 2 + 0.004 - 0.004, (LL - 0.3) / 2 + 0.15, 0).rotateY(0), 'aluminyum', NA, { golge: false, isim: 'ortogrid eksenel kaburga' });
    const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Vector3(0, 1, 0);
    ax.geometry = new THREE.BoxGeometry(yukK, LL - 0.3, kalinK).translate(-(Rg - yukK / 2), (LL - 0.3) / 2 + 0.15, 0);
    for (let i = 0; i < NA; i++) { q.setFromAxisAngle(e, i / NA * TAM); m4.makeRotationFromQuaternion(q); ax.setMatrixAt(i, m4); }
    ax.instanceMatrix.needsUpdate = true; g.add(ax);
    const NR = Math.round(10 * (Y ? 1 : 0.6)), ring = K.ornekli(donelGeo(THREE, [[Rg - yukK, -0.007], [Rg, -0.007], [Rg, 0.007], [Rg - yukK, 0.007]], { seg: K.s(128) }), 'aluminyum', NR, { golge: false, isim: 'ortogrid çevresel kaburga' });
    for (let i = 0; i < NR; i++) { m4.makeTranslation(0, 0.4 + (LL - 0.8) * i / (NR - 1), 0); ring.setMatrixAt(i, m4); }
    ring.instanceMatrix.needsUpdate = true; g.add(ring);
  }
  { // izogrid: üç doğrultulu eşkenar üçgen ağ (eksen etrafında sarılmış)
    const a = 0.36 / (Y ? 1 : 0.6), h = a * Math.sqrt(3) / 2, nsat = Math.floor((LF - 0.45) / h), ncol = Math.round(TAM * Rg / a);
    const toplam = nsat * ncol * 3, ig = K.ornekli(new THREE.BoxGeometry(a * 0.98, yukK, kalinK), 'aluminyum', toplam, { golge: false, isim: 'izogrid kaburga' });
    const m4 = new THREE.Matrix4(), X = new THREE.Vector3(), Yv = new THREE.Vector3(), Z = new THREE.Vector3(), P = new THREE.Vector3(); let k = 0;
    const kenar = (s0, y0, ds, dy) => {
      const sm = s0 + ds / 2, ym = y0 + dy / 2, th = sm / Rg, et = new THREE.Vector3(Math.cos(th), 0, -Math.sin(th)), er = new THREE.Vector3(Math.sin(th), 0, Math.cos(th)), al = Math.atan2(dy, ds);
      X.copy(et).multiplyScalar(Math.cos(al)).addScaledVector(new THREE.Vector3(0, 1, 0), Math.sin(al)); Yv.copy(er).multiplyScalar(-1); Z.crossVectors(X, Yv);
      P.copy(er).multiplyScalar(Rg - yukK / 2).add(new THREE.Vector3(0, ym, 0)); m4.makeBasis(X, Yv, Z).setPosition(P); ig.setMatrixAt(k++, m4);
    };
    for (let j = 0; j < nsat; j++) for (let i = 0; i < ncol; i++) { const s0 = (i + (j % 2) * 0.5) * a, y0 = -0.35 - j * h; kenar(s0, y0, a, 0); kenar(s0, y0, a / 2, -h); kenar(s0, y0, -a / 2, -h); }
    ig.count = k; ig.instanceMatrix.needsUpdate = true; g.add(ig);
  }
  /* kubbe iç kaburgaları: üst kubbede meridyen kaburgalar */
  { const NM = 16, mer = K.ornekli(new THREE.BoxGeometry(0.012, 0.03, 1), 'aluminyum', NM, { golge: false });
    mer.geometry = new THREE.BoxGeometry(kalinK, yukK, 1).translate(0, 0, 0.5);
    const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Vector3(0, 1, 0);
    for (let i = 0; i < NM; i++) { q.setFromAxisAngle(e, i / NM * TAM); const p0 = new THREE.Vector3(0, 0, 0); m4.compose(p0, q, new THREE.Vector3(1, 1, 1)); mer.setMatrixAt(i, m4); }
    mer.visible = false; g.add(mer); }

  /* ── 6. basınçlandırma difüzörü + gaz hattı (üst kutup) ── */
  const dif = new THREE.Group(); dif.position.y = topY(rTop); g.add(dif);
  dif.add(K.mesh(donelGeo(THREE, [[rTop - 0.06, -0.08], [rTop + 0.09, -0.08, 0.01], [rTop + 0.09, 0.02, 0.01], [rTop - 0.06, 0.02]], { seg: K.s(64) }), 'aluminyum', { isim: 'üst kutup yakası' }));
  dif.add(K.mesh(donelGeo(THREE, [[0.0, -0.5], [0.16, -0.48, 0.03], [0.26, -0.3, 0.05], [0.26, -0.08, 0.02], [0.24, -0.08], [0.24, -0.3, 0.04], [0.15, -0.46, 0.03], [0.0, -0.48]], { seg: K.s(56) }), 'paslanmaz', { isim: 'basınçlandırma difüzörü' }));
  if (Y) { const dlk = K.ornekli(cylGeoY(0.012, 0.012, 0.02, 8), 'karanlik', 40, { golge: false }), m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), n = new THREE.Vector3(), yv = new THREE.Vector3(0, 1, 0); let k = 0;
    for (const [ang, ph0] of [[0.35, 0], [0.7, 0.2], [1.0, 0.4], [1.25, 0.6]]) { const cnt = ang < 0.5 ? 6 : ang < 0.9 ? 10 : 12; for (let i = 0; i < cnt && k < 40; i++) { const ph = ph0 + i / cnt * TAM; n.set(Math.sin(ang) * Math.sin(ph), Math.cos(ang), Math.sin(ang) * Math.cos(ph)); q.setFromUnitVectors(yv, n); m4.compose(new THREE.Vector3(n.x * 0.262, -0.48 + n.y * 0.262 * 0.9 + 0.0, n.z * 0.262).setY(-0.48 + 0.0 + n.y * 0.24), q, new THREE.Vector3(1, 1, 1)); dlk.setMatrixAt(k++, m4); } }
    dlk.count = k; dlk.instanceMatrix.needsUpdate = true; dif.add(dlk); }
  dif.add(tupGovde(K, 0.07, 0.095, 0.0, 0.5));
  { const fl2 = flansCifti(K, { r: 0.095, rb: 0.14, ro: 0.18, h: 0.04, n: 12, d: 0.016 }); fl2.position.y = 0.55; dif.add(fl2);
    dif.add(boru(K, [[0, 0.7, 0], [0, 0.9, 0], [0.12, 1.05, 0], [0.5, 1.05, 0]], 0.07, 'paslanmaz', { kes: true })); }
  /* ── 7. seviye sensörleri (kapasitif sondalar) ── */
  const sonda = (x, y0, y1, ust) => {
    const s = new THREE.Group(); s.position.x = x; g.add(s);
    s.add(K.mesh(cylGeoY(0.011, 0.011, y1 - y0, 10).translate(0, (y0 + y1) / 2, 0), 'paslanmaz', { isim: 'kapasitif seviye sondası' }));
    for (let i = 0; i < 6; i++) { const yy = y0 + (y1 - y0) * (i + 0.5) / 6; s.add(K.mesh(cylGeoY(0.02, 0.02, 0.025, 12).translate(0, yy, 0), 'siyahAnot', { golge: false })); }
    s.add(K.mesh(donelGeo(THREE, [[0, ust - 0.02], [0.08, ust - 0.02, 0.005], [0.08, ust + 0.02, 0.005], [0, ust + 0.02]], { seg: K.s(32) }), 'paslanmaz'));
    return s;
  };
  const sondaL = sonda(0.78, 0.5, topY(0.78) - 0.02, topY(0.78) - 0.02), sondaF = sonda(-0.8, botY(0.8) + 0.02, -0.7, botY(0.8) + 0.02);
  sondaF.rotation.z = 0;

  /* ── 7b. RP-1 çıkışı (eksen dışı): alt kubbenin merkezini LOX downcomer kapladığından yakıt kubbeden r0 = 0,95 m'de çıkar.
     Ağız kubbe normali boyunca (eğim α = atan(dy/dr)), kubbeye kaynaklı yaka; ucunda cıvatalı flanş (motor besleme hattına).
     İçte, çıkışın üstünde çapraz anti-vorteks levhaları ve kapak diski: boşalma sonunda girdap çekirdeğinin gaz yutmasını geciktirir.
     Yarıçap ve boyutlar GÖSTERİM (Falcon 9 ikinci kademesinin çıkış yerleşimi kaynakta okunmadı). Kesit düzlemi (z = 0) ağzı ortadan böler. */
  const rp1Cikis = new THREE.Group(); rp1Cikis.name = 'RP-1 çıkışı (eksen dışı)'; g.add(rp1Cikis);
  { const r0 = 0.95, w = Math.sqrt(1 - (r0 / Ro) ** 2), egim = (hd + t) * (r0 / (Ro * Ro)) / w, al = Math.atan(egim);
    rp1Cikis.position.set(r0, botO(r0), 0); rp1Cikis.rotation.z = al;   // yerel −Y = dış normal (sin α, −cos α)
    const ri = 0.085, ro = 0.097;
    rp1Cikis.add(tupGovde(K, ri, ro, -0.26, t + 0.03, 'aluminyum', { isim: 'RP-1 çıkış ağzı' }));
    rp1Cikis.add(K.mesh(donelGeo(THREE, [[ro, -0.035], [0.155, -0.035, 0.01], [0.155, 0.0, 0.01], [ro, 0.012]], { seg: K.s(64) }), 'aluminyum', { isim: 'çıkış yakası' }));
    koy(rp1Cikis, K.mesh(kaynakGeo(THREE, 0.157, 0.012, { seg: Y ? 96 : 48, dalga: 70 }), 'paslanmaz', { golge: false, isim: 'yaka kaynağı' })).position.y = -0.002;
    rp1Cikis.add(K.mesh(donelGeo(THREE, [[ri, -0.29], [0.175, -0.29, 0.006], [0.175, -0.26, 0.006], [ri, -0.26]], { seg: K.s(64) }), 'aluminyum', { isim: 'RP-1 çıkış flanşı' }));
    const cv = civatalar(K, daireKonum(0.142, 8, -0.29, { yon: -1, faz: Math.PI / 8 }), 0.016, 'paslanmaz', { uc: 0.8 }); if (cv) rp1Cikis.add(cv);
    for (let i = 0; i < 2; i++) { const a = K.mesh(new THREE.BoxGeometry(0.01, 0.13, 0.26), 'aluminyum', { isim: 'çıkış anti-vorteks levhası' }); a.position.y = t + 0.1; a.rotation.y = i * PI / 2 + PI / 4; rp1Cikis.add(a); }
    rp1Cikis.add(K.mesh(donelGeo(THREE, [[0, t + 0.165], [0.15, t + 0.165, 0.004], [0.15, t + 0.178, 0.004], [0, t + 0.178]], { seg: K.s(48) }), 'aluminyum', { isim: 'çıkış kapak diski' }));
  }

  /* ── 8. dış: FSW dikişleri, kızaklar, kablo tüneli, üst kubbe köpüğü, isim plakası ── */
  const fsw = (y) => { const w = K.mesh(kaynakGeo(THREE, Ro + 0.004, 0.018, { seg: Y ? 256 : 128, dalga: 6 }), 'paslanmaz', { golge: false, isim: 'sürtünme karıştırma kaynağı (FSW)' }); w.position.y = y; g.add(w);
    const cp = K.mesh(cylGeoY(0.05, 0.05, 0.012, 20).rotateX(PI / 2), 'paslanmaz', { golge: false }); cp.position.set(0, y, Ro + 0.006); g.add(cp); return w; };
  [3.15, 1.55, -1.85, -3.15].forEach(fsw);
  koy(g, K.mesh(kaynakGeo(THREE, Ro + 0.004, 0.02, { seg: Y ? 256 : 128, dalga: 200 }), 'paslanmaz', { golge: false, isim: 'kubbe–gövde kaynağı' })).position.y = LL;
  koy(g, K.mesh(kaynakGeo(THREE, Ro + 0.004, 0.02, { seg: Y ? 256 : 128, dalga: 200 }), 'paslanmaz', { golge: false })).position.y = -LF;
  /* kızaklar (4): gövdede ±45°, ±135°; iki bölmeyi de boydan boya kapsar */
  const ay = [-PI / 4 * 3, -PI / 4, PI / 4, PI / 4 * 3];
  ay.forEach((a) => {
    const rl = new THREE.Group(); rl.rotation.y = a; g.add(rl);
    rl.add(K.mesh(pahliKutuGeo(0.07, LL + LF - 1.0, 0.04, 0.006).translate(0, (LL - LF) / 2, Ro + 0.02).rotateY(0), 'siyahAnot', { isim: 'kızak' }));
    const pts = []; for (let i = 0; i < 12; i++) pts.push({ p: [0, LL - 0.6 - i * (LL + LF - 1.4) / 11, Ro + 0.042], n: [0, 0, 1] });
    const cvk = K.ornekli(cylGeoY(0.012, 0.012, 0.01, 6).rotateX(PI / 2), 'paslanmaz', pts.length, { golge: false }), m4 = new THREE.Matrix4();
    pts.forEach((p, i) => { m4.makeTranslation(...p.p); cvk.setMatrixAt(i, m4); }); cvk.instanceMatrix.needsUpdate = true; rl.add(cvk);
  });
  /* kablo tüneli (raceway): z < 0 yüzde, kapaklı, kıskaçlı */
  { const tn = new THREE.Group(); tn.rotation.y = PI + 0.25; g.add(tn);
    tn.add(K.mesh(pahliKutuGeo(0.16, LL + LF - 0.8, 0.09, 0.015).translate(0, (LL - LF) / 2 + 0.2, Ro + 0.04), 'aluminyum', { kes: false, isim: 'hat tüneli' }));
    for (const y of [LL - 0.4, 0.6, -LF + 0.4]) tn.add(K.mesh(pahliKutuGeo(0.2, 0.05, 0.1, 0.01).translate(0, y, Ro + 0.04), 'siyahAnot', { kes: false, golge: false }));
    for (const y of [LL - 0.4, LL * 0.2, -LF * 0.3, -LF + 0.4]) { const cv = civatalar(K, [-1, 1].map(s => ({ p: [s * 0.075, y, Ro + 0.087], n: [0, 0, 1] })), 0.012, 'paslanmaz', { her: true }); if (cv) tn.add(cv); } }
  /* üst kubbe köpüğü: kutuptan r = 1,55'e kadar (kırmızı-turuncu püskürtme köpük) */
  { const P = [], N2 = 22; for (let i = 0; i <= N2; i++) { const r = rTop + 0.4 + (1.62 - rTop - 0.4) * i / N2; P.push([r, topO(r) + 0.0, -1]); } for (let i = N2; i >= 0; i--) { const r = rTop + 0.4 + (1.62 - rTop - 0.4) * i / N2; P.push([r, topO(r) + 0.05, -1]); }
    P[0][2] = 0; P[N2][2] = 0; P[N2 + 1][2] = 0; P[P.length - 1][2] = 0; g.add(K.mesh(donelGeo(THREE, P, { seg: sg }), 'kopuk', { isim: 'üst kubbe köpük yalıtımı' })); }
  /* isim plakası (yazısız) */
  { const pl = new THREE.Group(); pl.position.set(Math.sin(2.0) * (Ro + 0.003), -LF * 0.35, Math.cos(2.0) * (Ro + 0.003)); pl.rotation.y = 2.0; g.add(pl);
    pl.add(K.mesh(new THREE.BoxGeometry(0.34, 0.2, 0.005), E.isimPlaka, { kes: false, golge: false, isim: 'isim plakası' })); pl.add(K.mesh(new THREE.BoxGeometry(0.3, 0.16, 0.006), 'siyahAnot', { kes: false, golge: false })); pl.add(K.mesh(new THREE.BoxGeometry(0.28, 0.14, 0.007), E.isimPlaka, { kes: false, golge: false })); }

  /* ── 9. sıvılar ve ullage (dolu oran q → seviye) ── */
  const NB = 40, Nprof = 2 * (NB + 1) + 1, S = K.s(72);
  const loxMz = K.m('lox', false), rpMz = K.m('rp1', false), gMz = K.m(E.gaz, false);
  for (const mz of [loxMz, rpMz, gMz]) { mz.side = THREE.DoubleSide; mz.polygonOffset = true; mz.polygonOffsetFactor = -2; mz.polygonOffsetUnits = -2; }   // yarım kabuk: kesit yüzünden bakınca uzak yüzü de boyansın
  const mk = (mz, ro) => { const m = new THREE.Mesh(degisenDonel(THREE, Nprof, S), mz); m.userData.akis = true; m.frustumCulled = false; m.renderOrder = ro; K.kesKayit(m); g.add(m); return m; };
  const loxS = mk(loxMz, 2), rpS = mk(rpMz, 2), loxG = mk(gMz, 3), rpG = mk(gMz, 3);
  const loxSinir = (yL) => ({ yAlt: (r) => bowl(r, db), yUst: (r) => Math.min(yL, topY(r)) });
  const rpSinir = (yF) => ({ yAlt: (r) => botY(r), yUst: (r) => Math.min(yF, bowl(r, db + gp)) });
  const hacim = (b, r0) => { const N = 200, h = (R - r0) / N; let s = b.yUst(r0) - b.yAlt(r0); s = r0 * Math.max(0, s) + R * Math.max(0, b.yUst(R) - b.yAlt(R)); for (let i = 1; i < N; i++) { const r = r0 + i * h; s += 2 * (1 + (i % 2)) * r * Math.max(0, b.yUst(r) - b.yAlt(r)); } return 2 * PI * s * h / 3; };
  /* q → y tabloları (kurulumda bir kez) */
  const tablo = (mkb, r0, yAltT, yUstT) => {
    const Vt = hacim(mkb(yUstT), r0), T = [];
    for (let k = 0; k <= 40; k++) { const q = k / 40; let a = yAltT, b = yUstT; for (let i = 0; i < 40; i++) { const m = 0.5 * (a + b); if (hacim(mkb(m), r0) < q * Vt) a = m; else b = m; } T.push(0.5 * (a + b)); }
    return { Vt, T };
  };
  const tL = tablo(loxSinir, 0, -db, LL + hd), tF = tablo(rpSinir, rdD, -LF - hd, 0);
  const yq = (tb, q) => { const x = kelepce(q, 0, 1) * 40, i = Math.min(39, Math.floor(x)); return tb.T[i] + (tb.T[i + 1] - tb.T[i]) * (x - i); };
  const ayarla = ({ q = 1 } = {}) => {
    const yL = yq(tL, q), yF = yq(tF, q), RR = R * 0.9975;
    loxS.geometry.userData.yaz(bolgeProfili(loxSinir(yL).yAlt, loxSinir(yL).yUst, 0, RR, NB));
    rpS.geometry.userData.yaz(bolgeProfili(rpSinir(yF).yAlt, rpSinir(yF).yUst, rdD, RR, NB));
    loxG.geometry.userData.yaz(bolgeProfili((r) => Math.max(loxSinir(yL).yUst(r), bowl(r, db)), topY, 0, RR, NB));
    rpG.geometry.userData.yaz(bolgeProfili((r) => Math.max(rpSinir(yF).yUst(r), botY(r)), (r) => bowl(r, db + gp), rdD, RR, NB));
    return { yL, yF, VL: q * tL.Vt, VF: q * tF.Vt };
  };
  ayarla({ q: 1 });
  return K.bitir({ ad: 'Ortak perdeli sıvı-sıvı roket tankı', olcek: 2 * Ro,
    kaynak: 'gösterim (Falcon 9 ikinci kademe sınıfı yerleşim: LOX üstte, RP-1 altta, ortak perde, Al-Li gövde); çap 3,7 m, LOX 75 200 kg, RP-1 32 300 kg: Wikipedia "Falcon 9 Block 5", erişim 2026-12-05; boylar propellant kütlesinden türetilir; izogrid / petek / baffle ayrıntıları gösterim',
    baglanti: { loxCikis: [0, yAlt - 0.1, 0], gazGiris: [0.5, topY(rTop) + 1.05, 0], rpCikis: [-0.8, botY(0.8), 0] }, ayarla,
    parcalar: { kabuk, perdeUst, perdeAlt, perdeKopuk, hex, dc, baffles, dif, sondaL, sondaF, loxS, rpS, loxG, rpG, fl, rp1Cikis },
    ek: { olcu: o, R, Ro, t, tL, tF, hacimLox: tL.Vt, hacimRp1: tF.Vt, loxSinir, rpSinir } });
}
