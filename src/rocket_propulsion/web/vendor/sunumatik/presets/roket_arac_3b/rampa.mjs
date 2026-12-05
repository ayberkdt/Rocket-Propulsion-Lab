/* rampa.mjs — GERÇEK ROKETLER 3B: fırlatma rampası ayrıntıları (2026-12-05).
 *
 * rampaKur (ortam.mjs) beton tabla + alev çukurunu kurar; burada üstüne gerçek tasarım ayrıntıları eklenir (kafes kule, salıncak kollar, korkuluk, deluge...).
 *   saturn  LC-39A mobil fırlatıcı (ML) + fırlatma göbek kulesi (LUT): 49 × 41 m × 7,6 m platform, 380 ft (≈ 116 m) kule, 9 salıncak kol
 *           (8 servis + 1 erişim), 4 tutma kolu, 3 kuyruk servis direği (TSM 1-2, 3-2, 3-4; apollomaniacs), alev saptırıcı kama.  Kaynak: NASA SP-4204 ek B; apollomaniacs.com (erişim 2026-12-05).
 *   falcon  taşıyıcı-dikici (TE) kafesi, tutma kelepçeleri, sabit servis kulesi (FSS) + iki kol, ses bastırma (deluge) halka borusu ve su kulesi, alev saptırıcı.
 *   soyuz   Baykonur Site 1: lale kolları soyuz.mjs'te; burada iki servis kulesi (salıncak kol), kablo direkleri (eğik kafes + sarkan kablolar), yıldırım direkleri,
 *           platform bloğu yüz ayrıntıları (kapı, panjur, kablo tavası, merdiven) ve zeminde süren alev kanalı (gösterim).
 * Kafes kirişleri InstancedMesh'tir (kafes.mjs): her pad ≈ 30 çizim çağrısı. Boyutlar, kaynakta yazılmayan her yerde GÖSTERİMDİR (kol yükseklikleri, kesitler,
 * ekipman kutuları, boru çapları). Yazı ve logo yoktur. Tabla boyutları ortam.mjs rampaKur'da (s, d, yuk) kalır. */
import { kuleCiftleri, kirisCiftleri, kafesKur, levhalar, korkulukCiftleri, merdivenKafes, kablo } from './kafes.mjs';
import { tohumlu } from './parca.mjs';
import { cubukKafes } from './parca.mjs';

export const RAMPA_KAYNAK = Object.freeze({
  SP4204: { ad: 'NASA SP-4204, Ek B: mobil fırlatıcı (platform 49 × 41 × 7,6 m, 4 tutma kolu, 9 salıncak kol)', url: 'https://webarchive.library.unt.edu/eot2008/20090109112807/http://history.nasa.gov/SP-4204/appendixb.pdf' },
  APMN: { ad: 'apollomaniacs.com, Mobile Launcher & Launch Umbilical Tower (380 ft; 8 servis + 1 erişim kolu)', url: 'https://apollomaniacs.com/apollo/mobile_launcher_en.htm' },
  W_MLP: { ad: 'Wikipedia, "Mobile launcher platform"', url: 'https://en.wikipedia.org/wiki/Mobile_launcher_platform' },
});

let _M = null;
function malzemeler(THREE) {
  if (_M) return _M;
  const S = (o) => new THREE.MeshStandardMaterial(o);
  return (_M = {
    kirmizi: S({ color: 0xa9391f, roughness: 0.62, metalness: 0.3 }), beyaz: S({ color: 0xe6e4dc, roughness: 0.52, metalness: 0.15 }),
    galv: S({ color: 0xa4a9ac, roughness: 0.42, metalness: 0.8 }), plaka: S({ color: 0x5c6063, roughness: 0.72, metalness: 0.5 }),
    sari: S({ color: 0xd8b020, roughness: 0.55, metalness: 0.2 }), mavi: S({ color: 0x3f6c9a, roughness: 0.4, metalness: 0.55 }),
    kablo: S({ color: 0x141517, roughness: 0.8, metalness: 0.1 }), koyu: S({ color: 0x25282b, roughness: 0.7, metalness: 0.55 }),
    kuru: S({ color: 0x2a2724, roughness: 0.95, metalness: 0.1 }),
  });
}
const gol = (o) => { o.traverse(x => { if (x.isMesh) { x.castShadow = true; x.receiveShadow = true; } }); return o; };

/** Salıncak kol: pivot grubu (yerel -x'e uzanır), kafes kirişi + uç kutusu + sarkan kablolar. */
function salincakKol(THREE, K, { L, w = 2, h = 2.4, oda = false, kolM = K.beyaz, kafesM = K.beyaz, kablolar = 2, yon = 1 }) {
  const p = new THREE.Group(); p.name = 'salıncak kol'; p.userData.isaret = yon;
  const c = kirisCiftleri([0, 0, 0], [-L * yon, 0, 0], { w, h, adim: 2.0 });
  p.add(kafesKur(THREE, 'kol kafesi', [{ ciftler: c.akor, r: 0.13, malz: kafesM, ad: 'akor' }, { ciftler: c.kiris, r: 0.06, malz: kafesM, ad: 'çapraz' }]));
  const taban = new THREE.Mesh(new THREE.BoxGeometry(L, 0.1, w * 0.92), K.plaka); taban.position.set(-L / 2 * yon, -h / 2 + 0.05, 0); p.add(taban);   // yürüme yolu
  if (oda) { const uc = new THREE.Mesh(new THREE.BoxGeometry(3.2, 2.8, w * 1.1), K.beyaz); uc.position.set((-L - 1.2) * yon, 0.2, 0); p.add(uc); }   // erişim kolu: beyaz oda
  else {
    /* göbek taşıyıcı: araca bakan bağlantı plakası (fiş soketleriyle), arkasında çerçeve, üstte araca doğru eğik koruyucu başlık
       (kol geri salınırken fişleri ve hortum uçlarını alev / buzdan korur). Ölçüler GÖSTERİM. */
    const plaka = new THREE.Mesh(new THREE.BoxGeometry(0.28, 1.5, w * 0.95), K.koyu); plaka.position.set((-L - 0.2) * yon, -0.05, 0); p.add(plaka);
    const cer = new THREE.Mesh(new THREE.BoxGeometry(0.7, 1.1, w * 0.7), K.plaka); cer.position.set((-L + 0.3) * yon, -0.1, 0); p.add(cer);
    const bas = new THREE.Mesh(new THREE.BoxGeometry(1.25, 0.1, w * 1.05), K.beyaz); bas.position.set((-L + 0.05) * yon, 0.92, 0); bas.rotation.z = 0.32 * yon; p.add(bas);
    const fis = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.11, 0.11, 0.3, 12), K.galv, 3), m4 = new THREE.Matrix4(), q = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), Math.PI / 2), bir = new THREE.Vector3(1, 1, 1);
    for (let i = 0; i < 3; i++) { m4.compose(new THREE.Vector3((-L - 0.42) * yon, 0.25 - i * 0.32, (i - 1) * w * 0.25), q, bir); fis.setMatrixAt(i, m4); }
    fis.computeBoundingSphere(); p.add(fis);
  }
  for (let i = 0; i < kablolar; i++) { const z = (i - (kablolar - 1) / 2) * 0.6; p.add(kablo(THREE, [-L * 0.35 * yon, h / 2 + 0.1, z], [(-L - 0.2) * yon, 0.2, z * 0.5], { sark: 0.9, r: 0.07, malz: K.kablo })); }
  return gol(p);
}

/** Deck ekipman kutuları: tohumlu yerleşim, merkezden r0 dışında, yasak dairelerden ([x, z, r]) uzak. */
function ekipmanKutulari(THREE, K, { s, r0, tohum, adet, yasak = [] }) {
  const R = tohumlu(tohum), liste = [];
  for (let deneme = 0; deneme < adet * 30 && liste.length < adet; deneme++) {
    const w = 1.6 + R() * 3.4, d = 1.4 + R() * 2.8, h = 0.9 + R() * 2.2, x = (R() - 0.5) * (s - 5), z = (R() - 0.5) * (s - 5);
    if (Math.hypot(x, z) < r0 + Math.max(w, d) || yasak.some(([ax, az, ar]) => Math.hypot(x - ax, z - az) < ar)) continue;
    liste.push({ merkez: [x, h / 2, z], boyut: [w, h, d], don: Math.floor(R() * 4) * Math.PI / 2 });
  }
  return liste;
}

/** Alev saptırıcı: çukur ekseni z; tepe çizgisi x boyunca, iki yana eğim (inşa: ExtrudeGeometry üçgen kesit). */
function alevSaptirici(THREE, K, { d, yuk, en }) {
  const sh = new THREE.Shape(); const h = d * 0.5, b = d * 0.6; sh.moveTo(-b, 0); sh.lineTo(0, h); sh.lineTo(b, 0); sh.closePath();
  const g = new THREE.ExtrudeGeometry(sh, { depth: en, bevelEnabled: false }); g.translate(0, 0, -en / 2);
  const m = new THREE.Mesh(g, K.kuru); m.rotation.y = Math.PI / 2; m.position.y = -yuk + 0.4; m.name = 'alev saptırıcı (kama)'; m.castShadow = m.receiveShadow = true;
  const sirt = new THREE.Mesh(new THREE.BoxGeometry(en, 0.35, 0.8), K.koyu); sirt.position.set(0, -yuk + 0.4 + h, 0); return [m, sirt];
}

function eskiyiGizle(r) {
  r.kule.visible = false;
  for (const o of r.grup.children) if (o.isMesh && o.geometry?.type === 'ConeGeometry') o.visible = false;
  for (const o of r.grup.children) if (o.isMesh && o.geometry?.type === 'CylinderGeometry' && o.geometry.parameters.radialSegments === 4) o.visible = false;
  for (const k of r.kollar) k.visible = false;
}
const cizgiKafes = (THREE, ad, c, rA, rK, mA, mK) => kafesKur(THREE, ad, [{ ciftler: c.akor, r: rA, malz: mA, ad: 'akor' }, { ciftler: c.kiris, r: rK, malz: mK, ad: 'çapraz' }]);

/* ───────────────────────── Saturn V · LC-39A ML + LUT ───────────────────────── */
export const SATURN_KOL_Y = Object.freeze([12, 24, 36, 48, 60, 72, 84, 92, 99]);   // gösterim: 9 kol (8 servis + 1 erişim; sayı SP-4204/apollomaniacs)
function saturnRampa(THREE, M, r, { s, d, yuk, kuleX, kuleBoy, kuleEn, direk: tutma }) {
  const K = malzemeler(THREE); eskiyiGizle(r);
  const lut = new THREE.Group(); lut.name = 'LUT (fırlatma göbek kulesi)'; lut.position.set(kuleX, 0, 0);
  const c = kuleCiftleri({ en: kuleEn, derin: kuleEn, boy: kuleBoy, kat: 4, icCapraz: 2 });
  lut.add(cizgiKafes(THREE, 'LUT kafesi', c, 0.36, 0.15, K.kirmizi, K.kirmizi));
  const kat = [];
  for (let i = 1; i * 8 <= kuleBoy; i++) { const y = i * 8, e = kuleEn / 2 - 0.7; for (const sg of [-1, 1]) { kat.push({ merkez: [sg * e, y, 0], boyut: [1.6, 0.12, kuleEn - 1.4] }, { merkez: [0, y, sg * e], boyut: [kuleEn - 3.2, 0.12, 1.6] }); } }
  lut.add(levhalar(THREE, kat, K.plaka));   // kat saçları
  const kor = korkulukCiftleri([[-kuleEn / 2, -kuleEn / 2], [kuleEn / 2, -kuleEn / 2], [kuleEn / 2, kuleEn / 2], [-kuleEn / 2, kuleEn / 2]], 0, { kapali: true }), korTum = [];
  for (let i = 1; i * 16 <= kuleBoy; i++) for (const [a, b] of kor) korTum.push([[a[0], a[1] + i * 16, a[2]], [b[0], b[1] + i * 16, b[2]]]);
  lut.add(cubukKafes(THREE, korTum, 0.04, K.sari, 4));
  const asan = new THREE.Mesh(new THREE.BoxGeometry(2.4, kuleBoy - 4, 2.6), K.beyaz); asan.position.set(kuleEn / 2 + 1.5, (kuleBoy - 4) / 2 + 2, 2.2); lut.add(asan);   // asansör kulesi
  const mer = merdivenKafes({ x: kuleEn / 2 + 0.7, z0: -5.4, z1: -1.2, y0: 0, y1: kuleBoy - 6, kolBoy: 4 });
  lut.add(cubukKafes(THREE, mer.ciftler, 0.05, K.galv, 4), levhalar(THREE, mer.lev.map(l => ({ ...l, merkez: [l.merkez[0], l.merkez[1], l.merkez[2]] })), K.galv));
  const vinc = kirisCiftleri([-kuleEn * 0.9, kuleBoy + 1.6, 0], [kuleEn * 1.2, kuleBoy + 1.6, 0], { w: 1.8, h: 1.8, adim: 2 });
  lut.add(cizgiKafes(THREE, 'LUT vinci', vinc, 0.1, 0.05, K.beyaz, K.beyaz));
  const kabin = new THREE.Mesh(new THREE.BoxGeometry(3.2, 2.6, 3.2), K.beyaz); kabin.position.set(kuleEn * 0.3, kuleBoy + 0.9, 0); lut.add(kabin);
  const direk = cubukKafes(THREE, [[[0, kuleBoy, 0], [0, kuleBoy + 17, 0]]], 0.16, K.galv, 6); lut.add(direk);   // yıldırım direği
  r.grup.add(gol(lut));
  const L = kuleX - kuleEn / 2 - 5.9, kolGrp = [];
  SATURN_KOL_Y.forEach((y, i) => { const kol = salincakKol(THREE, K, { L, oda: i === SATURN_KOL_Y.length - 1, kablolar: 2 }); kol.position.set(kuleX - kuleEn / 2, y, 0); r.grup.add(kol); kolGrp.push(kol); });
  r.kollar = kolGrp;
  /* ML platformu: çevre korkuluğu, ekipman, çukur ağzı halkası */
  const k0 = s / 2 - 1.2, kPlat = korkulukCiftleri([[-k0, -k0], [k0, -k0], [k0, k0], [-k0, k0]], 0.05, { kapali: true, dikme: 2.4 });
  r.grup.add(cubukKafes(THREE, kPlat, 0.04, K.sari, 4));
  const eq = ekipmanKutulari(THREE, K, { s, r0: d / 2 + 3, tohum: 17, adet: 22, yasak: [[kuleX, 0, kuleEn]] });
  r.grup.add(gol(levhalar(THREE, eq, K.beyaz)));
  const rim = new THREE.Mesh(new THREE.TorusGeometry(d / 2 + 0.6, 0.22, 8, 72), K.plaka); rim.rotation.x = Math.PI / 2; rim.position.y = 0.15; r.grup.add(gol(rim));
  /* kuyruk servis direkleri (TSM): ML güvertesinde S-IC'nin alt ucuna göbek bağlantısı veren üç direk (1-2, 3-2, 3-4; TSM 1-2 RP-1
     arayüzü — apollomaniacs). Kanatlar köşegenlerde (dış F-1 ekseni), tutma kolları eksenlerde; direkler eksenlerde, tutma kollarının
     dışında durur ve kanatlara çarpmaz. −x ekseni boş bırakılır: T−10 s motor yakın çekimi (zaman.mjs CEKIMLER.saturn 'motorlar', kamera
     −x'te 28 m) bu eksenden bakar; direk orada çekimin önünü kapatıyordu. Direklerin azimutları GÖSTERİM (kaynakta konum açısı yok). Direk gövdesi, koruyucu başlık, karşı ağırlık,
     eğik kol ve göbek taşıyıcı plaka ile sarkan hortumlar GÖSTERİMDİR (kaynakta boy ve kesit yok). */
  { const rG = 5.03 + 0.22, yT = (tutma?.y ?? 2.4) + 4.6 + 1.0,   /* göbek plakası S-IC itki yapısı eteğinde: etek tabanı araçta 4,6 m (arac-veri itkiYapisi) */ tsm = [];
    for (const [a, ad] of [[0, 'TSM 1-2 (RP-1)'], [Math.PI / 2, 'TSM 3-2'], [-Math.PI / 2, 'TSM 3-4']]) {
      const g = new THREE.Group(); g.name = 'kuyruk servis direği ' + ad; g.rotation.y = -a;
      const X = 10.6, kutu = (b, p, m) => { const o = new THREE.Mesh(new THREE.BoxGeometry(...b), m); o.position.set(...p); g.add(o); return o; };
      kutu([3.2, 1.0, 3.2], [X, 0.5, 0], K.plaka);                 // kaide
      kutu([1.6, 10.4, 1.8], [X, 6.2, 0], K.beyaz);                 // gövde
      kutu([2.8, 1.8, 2.6], [X - 0.3, 12.3, 0], K.beyaz);           // koruyucu başlık
      kutu([1.0, 2.6, 1.4], [X + 1.2, 8.6, 0], K.koyu);            // karşı ağırlık
      const a0 = [X - 1.0, 11.4], a1 = [rG + 0.35, yT + 0.3], L = Math.hypot(a1[0] - a0[0], a1[1] - a0[1]);
      const kol = kutu([L, 0.5, 0.6], [(a0[0] + a1[0]) / 2, (a0[1] + a1[1]) / 2, 0], K.galv); kol.rotation.z = Math.atan2(a1[1] - a0[1], a1[0] - a0[0]);
      kutu([0.35, 1.4, 1.5], [rG + 0.17, yT, 0], K.koyu);          // göbek taşıyıcı plaka (etek yüzünde)
      for (const z of [-0.5, 0, 0.5]) g.add(kablo(THREE, [X - 0.9, 10.6, z], [rG + 0.4, yT - 0.4, z * 0.6], { sark: 0.8, r: 0.09, malz: K.kablo }));
      tsm.push(gol(g));
    }
    r.grup.add(...tsm); }
  const [kama, sirt] = alevSaptirici(THREE, K, { d, yuk, en: d * 0.95 }); r.grup.add(kama, sirt);
  return r;
}

/* ───────────────────────── Falcon 9 · TE + FSS + deluge ───────────────────────── */
function falconRampa(THREE, M, r, { s, d, yuk, kuleX, kuleBoy, kuleEn }) {
  const K = malzemeler(THREE); eskiyiGizle(r);
  const fss = new THREE.Group(); fss.name = 'FSS (sabit servis kulesi)'; fss.position.set(kuleX, 0, 0);
  const c = kuleCiftleri({ en: kuleEn, derin: kuleEn, boy: kuleBoy, kat: 4, icCapraz: 3, tek: false });
  fss.add(cizgiKafes(THREE, 'FSS kafesi', c, 0.26, 0.11, K.galv, K.galv));
  const kat = []; for (let i = 1; i * 8 <= kuleBoy; i++) { const y = i * 8, e = kuleEn / 2 - 0.5; for (const sg of [-1, 1]) kat.push({ merkez: [sg * e, y, 0], boyut: [1.0, 0.1, kuleEn - 1] }, { merkez: [0, y, sg * e], boyut: [kuleEn - 2.2, 0.1, 1.0] }); }
  fss.add(levhalar(THREE, kat, K.plaka));
  const mer = merdivenKafes({ x: kuleEn / 2 + 0.6, z0: -3, z1: 1.2, y0: 0, y1: kuleBoy - 4, kolBoy: 3.6 }); fss.add(cubukKafes(THREE, mer.ciftler, 0.04, K.galv, 4), levhalar(THREE, mer.lev, K.galv));
  fss.add(cubukKafes(THREE, [[[0, kuleBoy, 0], [0, kuleBoy + 14, 0]]], 0.12, K.galv, 6));
  r.grup.add(gol(fss));
  const L = kuleX - kuleEn / 2 - 3.0, kollar = [];
  for (const [y, oda] of [[20, false], [44, true]]) { const kol = salincakKol(THREE, K, { L, w: 1.8, h: 2.2, oda, kablolar: 3 }); kol.position.set(kuleX - kuleEn / 2, y, 0); r.grup.add(kol); kollar.push(kol); }
  r.kollar = kollar;
  /* taşıyıcı-dikici (TE): araç yanında dikey kafes kiriş + iki kelepçe halkası; tabanda kayak */
  const te = new THREE.Group(); te.name = 'taşıyıcı-dikici (TE)';
  const kc = kirisCiftleri([4.0, 0.2, 0], [4.0, 46, 0], { w: 3.0, h: 1.7, adim: 2.4 });
  te.add(cizgiKafes(THREE, 'TE kafesi', kc, 0.14, 0.07, K.koyu, K.koyu));
  const kelepce = []; for (const y of [8, 22, 36]) kelepce.push([[4.0, y, -1.5], [1.95, y, -0.55]], [[4.0, y, 1.5], [1.95, y, 0.55]]);
  te.add(cubukKafes(THREE, kelepce, 0.06, K.koyu, 5));
  const kayak = new THREE.Mesh(new THREE.BoxGeometry(5.4, 0.7, 4.2), K.koyu); kayak.position.set(3.6, 0.35, 0); te.add(kayak);
  /* TE tabanı ve kaldırma: kafes tabanda yatay mille menteşeli (iki çatal bloğu), FSS tarafındaki iki hidrolik silindir kafesi yatay
     taşıma konumundan dik konuma kaldırır (silindir gövdesi + mil + uç kulakları). Kelepçe uçlarında araç gövdesine oturan pabuçlar.
     Ölçüler GÖSTERİM. */
  { const yer = [];
    const kutu = (b, p, m) => { const o = new THREE.Mesh(new THREE.BoxGeometry(...b), m); o.position.set(...p); te.add(o); return o; };
    const mil = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.42, 3.8, 20), K.koyu); mil.rotation.x = Math.PI / 2; mil.position.set(4.0, 1.15, 0); te.add(mil);
    for (const z of [-1.55, 1.55]) kutu([0.9, 1.15, 0.3], [4.0, 0.95, z], K.koyu);   // menteşe çatalı
    const V = (x, y, z) => new THREE.Vector3(x, y, z), ust = new THREE.Vector3(0, 1, 0);
    for (const z of [-1.25, 1.25]) {
      const A = V(8.4, 0.5, z), B = V(4.55, 10.5, z), d = B.clone().sub(A), L = d.length(), q = new THREE.Quaternion().setFromUnitVectors(ust, d.clone().normalize());
      const g = new THREE.Group(); g.position.copy(A); g.quaternion.copy(q); te.add(g);
      const gov = new THREE.Mesh(new THREE.CylinderGeometry(0.34, 0.34, L * 0.58, 18), K.koyu); gov.position.y = L * 0.29; g.add(gov);
      const yaka = new THREE.Mesh(new THREE.CylinderGeometry(0.4, 0.4, 0.3, 18), K.koyu); yaka.position.y = L * 0.58; g.add(yaka);
      const cub = new THREE.Mesh(new THREE.CylinderGeometry(0.17, 0.17, L * 0.44, 14), K.galv); cub.position.y = L * 0.78; g.add(cub);
      kutu([1.0, 0.5, 0.7], [A.x, 0.25, z], K.koyu);                                  // zemin kulağı
      kutu([0.6, 0.6, 0.6], [B.x, B.y, z], K.koyu);                                   // kafes kulağı
    }
    for (const y of [8, 22, 36]) for (const sz of [-1, 1]) yer.push({ merkez: [1.98, y, sz * 0.55], boyut: [0.22, 0.7, 0.55], don: -sz * 0.29 });
    te.add(levhalar(THREE, yer, K.koyu)); }
  r.grup.add(gol(te));
  /* deluge: çukur ağzı çevresinde halka boru + yükselticiler + püskürtme başlıkları; yan ana hat + küresel su kulesi */
  const R = d / 2 + 1.4, halka = new THREE.Mesh(new THREE.TorusGeometry(R, 0.17, 8, 64), K.mavi); halka.rotation.x = Math.PI / 2; halka.position.y = 0.3; r.grup.add(gol(halka));
  const yuks = [], bas = new THREE.InstancedMesh(new THREE.SphereGeometry(0.16, 8, 6), K.galv, 16), m4 = new THREE.Matrix4();
  for (let i = 0; i < 16; i++) { const a = i / 16 * Math.PI * 2, x = Math.sin(a) * R, z = Math.cos(a) * R; yuks.push([[x, 0.3, z], [x, 2.1, z]]); m4.makeTranslation(x, 2.15, z); bas.setMatrixAt(i, m4); }
  r.grup.add(cubukKafes(THREE, yuks, 0.07, K.mavi, 6), bas);
  const ana = new THREE.Mesh(new THREE.CylinderGeometry(0.4, 0.4, s * 0.7, 10), K.mavi); ana.rotation.z = Math.PI / 2; ana.position.set(s * 0.3, -yuk + 1.0, -s * 0.7); ana.scale.y = 0.62; r.grup.add(gol(ana));
  const kule = new THREE.Group(); kule.name = 'su kulesi'; kule.position.set(s * 0.62, -yuk, -s * 0.7);
  const tank = new THREE.Mesh(new THREE.SphereGeometry(5.2, 28, 18), K.beyaz); tank.position.y = 26; kule.add(tank);
  const bac = []; for (const [x, z] of [[-2.6, -2.6], [2.6, -2.6], [2.6, 2.6], [-2.6, 2.6]]) { bac.push([[x, 0, z], [x * 1.1, 22, z * 1.1]]); }
  for (let i = 0; i < 4; i++) { const a = bac[i], b = bac[(i + 1) % 4]; for (const y of [8, 16]) bac.push([[a[0][0] + (a[1][0] - a[0][0]) * y / 22, y, a[0][2] + (a[1][2] - a[0][2]) * y / 22], [b[0][0] + (b[1][0] - b[0][0]) * y / 22, y, b[0][2] + (b[1][2] - b[0][2]) * y / 22]]); }
  kule.add(cubukKafes(THREE, bac, 0.14, K.galv, 6)); r.grup.add(gol(kule));
  /* yıldırım direkleri (3 ince kafes direk, çevrede) */
  for (const [x, z] of [[-30, -30], [-14, -34], [34, -30]]) { const dc = kirisCiftleri([x, -yuk, z], [x, 62, z], { w: 0.8, h: 0.8, adim: 3 }); r.grup.add(cizgiKafes(THREE, 'yıldırım direği', dc, 0.05, 0.025, K.galv, K.galv)); }
  const [kama, sirt] = alevSaptirici(THREE, K, { d: d * 1.25, yuk, en: d }); r.grup.add(kama, sirt);
  r.grup.add(gol(levhalar(THREE, ekipmanKutulari(THREE, K, { s, r0: d / 2 + 4, tohum: 29, adet: 10, yasak: [[kuleX, 0, kuleEn + 3]] }), K.beyaz)));
  falconCevre(THREE, K, r, { s, d, yuk, kuleX, kuleBoy });
  return r;
}

/** Falcon rampası çevresi (2026-12-05). Hepsi zemin seviyesinde (y = -yuk) ya da tabla kenarında; yerleşim ve ölçüler GÖSTERİMDİR.
 *  · Yıldırımdan korunma kataneri: direk tepeleri arasında ve FSS direğine gergin teller (iniş iletkenleri direk içinde). Teller aracın
 *    üstünden geçmez, yıldırımı aracın çevresinde tutan bir "kafes" kurar (LC-39A / SLC-40 düzeni).
 *  · Yakıt çiftliği: kriyojenik LOX küresi (çift cidarlı, perlit/vakum yalıtımlı; ekvator kuşağından ayaklarla taşınır), yatay RP-1
 *    tankları (bombe uçlu, beşik mesnetli), helyum tüp demeti (yüksek basınç, çerçeveli) ve rampaya giden vakum ceketli LOX transfer hattı.
 *  · Alev kanalı ağızları: tabla altındaki saptırıcı kama alevi ±z'ye ayırır; kanal tabla yan yüzlerinden çıkar, zeminde yan duvarlı,
 *    isli tabanlı açık kanal olarak devam eder. */
function falconCevre(THREE, K, r, { s, d, yuk, kuleX, kuleBoy }) {
  const yer = -yuk, cev = new THREE.Group(); cev.name = 'rampa çevresi'; r.grup.add(cev);
  /* katener: tepe noktaları yıldırım direklerinin (falconRampa) üst uçları */
  const tepe = [[-30, 62, -30], [-14, 62, -34], [34, 62, -30]], fssU = [kuleX, kuleBoy + 14, 0];
  for (const [a, b] of [[tepe[0], tepe[1]], [tepe[1], fssU], [tepe[2], fssU]]) cev.add(kablo(THREE, a, b, { sark: Math.hypot(b[0] - a[0], b[2] - a[2]) * 0.03, r: 0.045, malz: K.kablo, seg: 28 }));
  /* LOX küresi */
  const kx = -24, kz = -46, kr = 7, ky = yer + kr + 5;
  const kure = new THREE.Mesh(new THREE.SphereGeometry(kr, 48, 28), K.beyaz); kure.position.set(kx, ky, kz); kure.name = 'LOX depolama küresi (çift cidar)'; cev.add(kure);
  const kusak = new THREE.Mesh(new THREE.TorusGeometry(kr + 0.04, 0.2, 8, 72), K.galv); kusak.rotation.x = Math.PI / 2; kusak.position.copy(kure.position); cev.add(kusak);
  const ayak = [], capraz = [];
  for (let i = 0; i < 8; i++) { const a = i / 8 * Math.PI * 2; ayak.push([[kx + Math.cos(a) * kr, yer, kz + Math.sin(a) * kr], [kx + Math.cos(a) * kr, ky, kz + Math.sin(a) * kr]]); }
  for (let i = 0; i < 8; i++) { const a = ayak[i], b = ayak[(i + 1) % 8]; capraz.push([[a[0][0], yer + 0.5, a[0][2]], [b[0][0], ky - 1.2, b[0][2]]], [[a[0][0], yer + 0.6 + (ky - yer) * 0.45, a[0][2]], [b[0][0], yer + 0.6 + (ky - yer) * 0.45, b[0][2]]]); }
  cev.add(cubukKafes(THREE, ayak, 0.24, K.galv, 8), cubukKafes(THREE, capraz, 0.07, K.galv, 5));
  const ust = new THREE.Mesh(new THREE.CylinderGeometry(1.5, 1.5, 0.16, 24), K.plaka); ust.position.set(kx, ky + kr + 0.05, kz); cev.add(ust);
  const kor = []; for (let i = 0; i < 12; i++) { const a0 = i / 12 * Math.PI * 2, a1 = (i + 1) / 12 * Math.PI * 2; kor.push([[kx + Math.cos(a0) * 1.45, ky + kr + 1.1, kz + Math.sin(a0) * 1.45], [kx + Math.cos(a1) * 1.45, ky + kr + 1.1, kz + Math.sin(a1) * 1.45]]); kor.push([[kx + Math.cos(a0) * 1.45, ky + kr + 0.1, kz + Math.sin(a0) * 1.45], [kx + Math.cos(a0) * 1.45, ky + kr + 1.1, kz + Math.sin(a0) * 1.45]]); }
  cev.add(cubukKafes(THREE, kor, 0.03, K.sari, 4));
  /* küreye çıkış: kürenin batı yanında zikzak merdiven */
  const mer = merdivenKafes({ x: kx - kr - 0.9, z0: kz - 0.8, z1: kz + 0.8, y0: yer, y1: ky + kr, kolBoy: 3 }); cev.add(cubukKafes(THREE, mer.ciftler, 0.035, K.galv, 4));
  /* RP-1 tankları */
  for (const z of [-38, -43.5]) {
    const L = 15, R = 1.9, g = new THREE.Group(); g.name = 'RP-1 tankı (yatay)'; g.position.set(10, yer + R + 1.0, z);
    const gov = new THREE.Mesh(new THREE.CylinderGeometry(R, R, L, 32), K.beyaz); gov.rotation.z = Math.PI / 2; g.add(gov);
    for (const sg of [-1, 1]) {
      const bas = new THREE.Mesh(new THREE.SphereGeometry(R, 32, 10, 0, Math.PI * 2, 0, Math.PI / 2), K.beyaz); bas.scale.y = 0.5; bas.rotation.z = -sg * Math.PI / 2; bas.position.x = sg * L / 2; g.add(bas);
      const besik = new THREE.Mesh(new THREE.BoxGeometry(0.6, 2.0, R * 1.6), K.plaka); besik.position.set(sg * L * 0.3, -R, 0); g.add(besik);
      const kayis = new THREE.Mesh(new THREE.TorusGeometry(R + 0.03, 0.06, 6, 40, Math.PI), K.galv); kayis.rotation.y = Math.PI / 2; kayis.position.x = sg * L * 0.3; g.add(kayis);
    }
    const ag = new THREE.Mesh(new THREE.CylinderGeometry(0.45, 0.45, 0.5, 16), K.galv); ag.position.set(-L * 0.15, R + 0.2, 0); g.add(ag);   // adam deliği
    cev.add(g);
  }
  /* helyum tüp demeti: 3 × 4 yatay tüp, çelik çerçeve */
  { const g = new THREE.Group(); g.name = 'helyum tüp demeti'; g.position.set(-4, yer, -40);
    const tup = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.42, 0.42, 9, 18), K.galv, 12), m4 = new THREE.Matrix4(), q = new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), Math.PI / 2), bir = new THREE.Vector3(1, 1, 1);
    for (let i = 0; i < 12; i++) { m4.compose(new THREE.Vector3(0, 0.8 + Math.floor(i / 4) * 0.95, (i % 4 - 1.5) * 0.95), q, bir); tup.setMatrixAt(i, m4); }
    tup.computeBoundingSphere(); g.add(tup);
    const cer = []; for (const x of [-4.2, 0, 4.2]) for (const z of [-1.95, 1.95]) cer.push([[x, 0, z], [x, 3.4, z]]);
    for (const y of [0.25, 3.4]) for (const z of [-1.95, 1.95]) cer.push([[-4.2, y, z], [4.2, y, z]]);
    for (const x of [-4.2, 0, 4.2]) cer.push([[x, 3.4, -1.95], [x, 3.4, 1.95]]);
    g.add(cubukKafes(THREE, cer, 0.09, K.koyu, 5)); cev.add(g); }
  /* LOX transfer hattı: küreden rampaya, zemin üstünde mesnetli; tabla kenarında yükselip tabla üstüne çıkar */
  { const hy = yer + 1.1, zK = -s / 2 - 2.2, xT = -5;
    const yol = [[kx, hy, kz + kr], [kx, hy, zK], [xT, hy, zK], [xT, hy, -s / 2 - 0.4], [xT, 0.5, -s / 2 - 0.4], [xT, 0.5, -s / 2 + 3]];
    const par = []; for (let i = 0; i < yol.length - 1; i++) par.push([yol[i], yol[i + 1]]);
    cev.add(cubukKafes(THREE, par, 0.38, K.galv, 14));
    const dirsek = new THREE.InstancedMesh(new THREE.SphereGeometry(0.42, 14, 10), K.galv, yol.length), m4 = new THREE.Matrix4();
    yol.forEach((p, i) => { m4.makeTranslation(p[0], p[1], p[2]); dirsek.setMatrixAt(i, m4); }); dirsek.computeBoundingSphere(); cev.add(dirsek);
    const mes = [];
    for (let i = 0; i < 2; i++) { const [a, b] = par[i], L = Math.hypot(b[0] - a[0], b[2] - a[2]); for (let u = 3; u < L - 1; u += 4) { const t = u / L; mes.push({ merkez: [a[0] + (b[0] - a[0]) * t, yer + 0.36, a[2] + (b[2] - a[2]) * t], boyut: [0.9, 0.72, 0.9] }); } }
    cev.add(levhalar(THREE, mes, K.plaka)); }
  /* alev kanalı ağızları (±z yüzleri) ve zeminde açık kanal */
  const w = d * 1.1, hA = yuk - 1.0, kanalL = 24, kanal = [];
  const kara = new THREE.MeshStandardMaterial({ color: 0x0b0b0b, roughness: 1 });
  for (const sg of [-1, 1]) {
    const agiz = new THREE.Mesh(new THREE.PlaneGeometry(w, hA), kara); agiz.position.set(0, yer + hA / 2, sg * (s / 2 + 0.03)); if (sg < 0) agiz.rotation.y = Math.PI; agiz.name = 'alev kanalı ağzı'; cev.add(agiz);
    kanal.push({ merkez: [0, yer + hA + 0.3, sg * (s / 2 + 0.35)], boyut: [w + 1.6, 0.6, 0.7] });   // lento
    for (const sx of [-1, 1]) kanal.push({ merkez: [sx * (w / 2 + 0.5), yer + 1.5, sg * (s / 2 + kanalL / 2)], boyut: [1.0, 3.0, kanalL] });   // kanal yan duvarı
    const taban = new THREE.Mesh(new THREE.PlaneGeometry(w, kanalL), K.kuru); taban.rotation.x = -Math.PI / 2; taban.position.set(0, yer + 0.03, sg * (s / 2 + kanalL / 2)); taban.name = 'alev kanalı tabanı (isli)'; cev.add(taban);
  }
  const beton = new THREE.MeshStandardMaterial({ color: 0x8a8780, roughness: 0.95, metalness: 0 });
  cev.add(levhalar(THREE, kanal, beton));
  gol(cev);
}

/* ───────────────────────── Soyuz · Baykonur Site 1 ───────────────────────── */
function soyuzRampa(THREE, M, r, { s, d, yuk }) {
  const K = malzemeler(THREE), ek = new THREE.Group(); ek.name = 'Soyuz rampa ekleri'; r.grup.add(ek);
  const dirs = [];
  for (const sg of [-1, 1]) {   // iki servis kulesi (kafes) + her birinde üç salıncak platform kolu
    const x = sg * 17, kule = new THREE.Group(); kule.position.set(x, 0, -4);
    const c = kuleCiftleri({ en: 4.4, derin: 4.4, boy: 38, kat: 3.8, icCapraz: 2 }); kule.add(cizgiKafes(THREE, 'servis kulesi', c, 0.2, 0.09, K.galv, K.galv));
    const kat = []; for (let i = 1; i * 7.6 <= 38; i++) kat.push({ merkez: [0, i * 7.6, 0], boyut: [4.0, 0.1, 4.0] }); kule.add(levhalar(THREE, kat, K.plaka));
    ek.add(gol(kule));
    for (const y of [10, 21, 31]) { const kol = salincakKol(THREE, K, { L: 17 - 2.2 - 5.6, w: 1.8, h: 2.0, kablolar: 1, yon: sg, kolM: K.galv, kafesM: K.galv }); kol.position.set(x - sg * 2.2, y, -4); r.grup.add(kol); dirs.push(kol); }
    /* kablo direği: araca doğru eğik kafes + uçtan araca sarkan kablolar */
    const ax = sg * 9.0, mast = kirisCiftleri([ax * 1.18, 0, -9], [sg * 6.2, 29, -6.2], { w: 1.2, h: 1.2, adim: 2.4 });
    ek.add(gol(cizgiKafes(THREE, 'kablo direği', mast, 0.1, 0.05, K.kirmizi, K.kirmizi)));
    const bas = new THREE.Mesh(new THREE.BoxGeometry(1.6, 1.4, 1.6), K.beyaz); bas.position.set(sg * 6.2, 29.4, -6.2); ek.add(gol(bas));
    for (let j = 0; j < 4; j++) ek.add(kablo(THREE, [sg * 6.2, 28.8, -6.2 + (j - 1.5) * 0.35], [sg * 2.6, 20 - j * 3.2, -1.2 + (j - 1.5) * 0.3], { sark: 1.4, r: 0.075, malz: K.kablo }));
  }
  r.kollar = [...r.kollar, ...dirs];
  /* yıldırım direkleri (zemin seviyesinden): platformdan çok yüksek, ince */
  for (const [x, z] of [[-38, -34], [38, -34], [0, -40]]) { const dc = kirisCiftleri([x, -yuk, z], [x, 62, z], { w: 0.9, h: 0.9, adim: 3.2 }); ek.add(cizgiKafes(THREE, 'yıldırım direği', dc, 0.05, 0.025, K.galv, K.galv)); }
  /* platform kenar korkuluğu ve ekipman */
  const k0 = s / 2 - 0.8; ek.add(cubukKafes(THREE, korkulukCiftleri([[-k0, -k0], [k0, -k0], [k0, k0 * 0.2]], 0.05, { dikme: 2.4 }), 0.04, K.sari, 4));
  ek.add(gol(levhalar(THREE, ekipmanKutulari(THREE, K, { s: s * 0.8, r0: 9, tohum: 43, adet: 8, yasak: [[0, 0, 12]] }).map(b => ({ ...b, merkez: [b.merkez[0], b.merkez[1], b.merkez[2] - 8] })), K.beyaz)));
  /* ── platform bloğu dış yüzleri: kanal ağzı yüzünde (+z) yeraltı katlarına kapılar, havalandırma panjurları ve kablo tavaları; batı
     yüzünde (−x) zeminden platforma zikzak merdiven. Kanal (genişlik d, +z'ye açık) zeminde yan istinat duvarları ve isli, dışa doğru
     hafif yükselen tabanla sürer: alev çukurdan saptırıcıyla bu yöne atılır. Yerleşim ve ölçüler GÖSTERİM. ── */
  { const zY = s / 2, a = d / 2, yer = -yuk, w = s / 2 - a, yuz = [], kapi = [];
    for (const sx of [-1, 1]) {
      const xm = sx * (a + w / 2);
      for (const k of [-0.28, 0.28]) kapi.push({ merkez: [xm + k * w, yer + 1.6, zY + 0.06], boyut: [2.4, 3.2, 0.12] });
      yuz.push({ merkez: [xm, yer + 3.45, zY + 0.25], boyut: [w * 0.9, 0.3, 0.5] });                         // kapı saçağı
      for (let i = 0; i < 3; i++) yuz.push({ merkez: [xm + (i - 1) * w * 0.3, -4.2, zY + 0.1], boyut: [2.2, 1.4, 0.2] });   // havalandırma panjuru
      for (const y of [-2.2, -2.6]) yuz.push({ merkez: [xm, y, zY + 0.35], boyut: [w - 0.6, 0.12, 0.6] });     // kablo tavası
    }
    const kara = new THREE.MeshStandardMaterial({ color: 0x15171a, roughness: 0.6, metalness: 0.4 });
    ek.add(levhalar(THREE, kapi, kara), levhalar(THREE, yuz, K.plaka));
    const mer = merdivenKafes({ x: -s / 2 - 0.9, z0: 3, z1: 15, y0: yer, y1: 0, kolBoy: 3.5 });
    ek.add(cubukKafes(THREE, mer.ciftler, 0.05, K.galv, 4), levhalar(THREE, mer.lev, K.galv));
    const kanalL = 46, duvar = [];
    for (const sx of [-1, 1]) duvar.push({ merkez: [sx * (a + 0.6), yer + 2.0, zY + kanalL / 2], boyut: [1.2, 4.0, kanalL] });
    const beton = new THREE.MeshStandardMaterial({ color: 0x77736c, roughness: 0.95, metalness: 0 });
    ek.add(levhalar(THREE, duvar, beton));
    const taban = new THREE.Mesh(new THREE.PlaneGeometry(d, kanalL), K.kuru); taban.rotation.x = -Math.PI / 2 - 0.03; taban.position.set(0, yer + 0.05 + Math.sin(0.03) * kanalL / 2, zY + kanalL / 2); taban.name = 'alev kanalı tabanı (isli)'; taban.receiveShadow = true; ek.add(taban);
    gol(ek); }
  return r;
}

/** rampaKur çıktısını türe göre gerçekleştir. */
export function rampaIyilestir(THREE, M, r, tur, p) {
  if (tur === 'saturn') return saturnRampa(THREE, M, r, p);
  if (tur === 'falcon') return falconRampa(THREE, M, r, p);
  if (tur === 'soyuz') return soyuzRampa(THREE, M, r, p);
  return r;
}
