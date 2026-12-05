/* motor.mjs — GERÇEK ROKETLER 3B: motor montajları (F-1, J-2, Merlin 1D, MVac, RD-107/108 odaları, vernier, RD-0110) ve plüm bağlama.
 *
 * DEĞİŞTİRME SÖZLEŞMESİ (sonraki geçişte roket_3b_ortak/parca/ ayrıntılı montajları buraya takılacak):
 *   - Her motor kendi THREE.Group'udur; adı 'motor:<tip>' (ör. 'motor:F-1'), userData.motor = { tip, baglanti, olcek, cikisY, re }.
 *   - Yerel köken = GİMBAL / BAĞLANTI NOKTASI (motorun tepesi). Lüle −Y yönünde iner; çıkış düzlemi y = cikisY (< 0).
 *   - olcek = 1 gerçek boyuttur (metre). Kümeyi taşıyan grup ('itki:<kademe>') motorları x–z konumlarına koyar.
 *   - Plüm, motorun 'cikis' adlı alt nesnesine (y = cikisY) bağlanır; ayrıntılı motor takılırken aynı ad korunmalı.
 * Boyutlar arac-veri.mjs'ten gelir (kaynaklı boy, çap, alan oranı); iç ayrıntı oranları (oda, pompa, manifold) GÖSTERİMDİR. */
import { kalinDuvarDonel, hat } from '../roket_3b_ortak/malzeme.mjs';
import { plumKur, plumDurumu } from '../roket_3b_ortak/plum.mjs';
import { boruNormal, halkaDokusu, yerelIsil, donel } from './parca.mjs';
import { kurTurbopompa, kurGazJeneratoru, kurKureselVana, kurKorukluHat, kurEyleyici, kurMerlin1D } from '../roket_3b_ortak/parca/index.mjs';
import { ornekle } from './ornekle.mjs';

/** Lüle iç profili [y, r], tepeden (y = 0 enjektör yüzü) aşağı: oda silindiri → yakınsak → Rao benzeri çan (ikinci derece Bézier). */
export function canProfili({ rc, Lc, rt, re, L, tetaN = 0.55, tetaE = 0.14, n = 28 }) {
  const P = [[0, rc], [-Lc, rc]];
  const Lk = (rc - rt) * 1.35, yt = -Lc - Lk;
  for (let i = 1; i <= 8; i++) { const s = i / 8, k = 0.5 - 0.5 * Math.cos(Math.PI * s); P.push([-Lc - Lk * s, rc + (rt - rc) * k]); }
  /* çan: boğazdan (yt, rt) açı tetaN ile çıkıp (−L, re) noktasına tetaE açısıyla varır; kontrol noktası iki teğetin kesişimi */
  const ye = -L, a = Math.tan(tetaN), b = Math.tan(tetaE);
  const dy = (re - rt - b * (yt - ye)) / (a - b);      // aşağı doğru mesafe (boğazdan)
  const C = [yt - dy, rt + a * dy];
  for (let i = 1; i <= n; i++) {
    const s = i / n, u = 1 - s;
    P.push([u * u * yt + 2 * u * s * C[0] + s * s * ye, u * u * rt + 2 * u * s * C[1] + s * s * re]);
  }
  return P;
}

let _boru = null;
const boruDoku = (THREE) => (_boru ??= boruNormal(THREE, { n: 32 }));

/** Ortak malzeme seti (sahne başına bir kez). */
export function motorMalzemeleri(THREE, M) {
  const boru = boruDoku(THREE);
  const boruDuvar = (renk, tekrar, metal = 1, pur = 0.42) => { const m = M.inconel.clone(); m.color.set(renk); m.normalMap = boru.clone(); m.normalMap.repeat.set(tekrar, 1); m.normalMap.needsUpdate = true; m.normalScale = new THREE.Vector2(1.1, 1.1); m.roughness = pur; m.metalness = metal; return m; };
  const ic = new THREE.MeshStandardMaterial({ color: 0x2a221c, roughness: 0.7, metalness: 0.3, emissive: 0xff7a2a, emissiveIntensity: 0, side: THREE.FrontSide });
  const halka = halkaDokusu(THREE, {});
  return {
    f1Boru: boruDuvar(0x1c1a18, 178 / 32, 0.55, 0.5), f1Uzanti: new THREE.MeshStandardMaterial({ color: 0x121110, roughness: 0.85, metalness: 0.15 }),
    f1Manifold: new THREE.MeshPhysicalMaterial({ color: 0x3a3632, roughness: 0.32, metalness: 0.85, clearcoat: 0.3 }),
    j2Boru: boruDuvar(0xb3aa9c, 180 / 32), merlin: new THREE.MeshPhysicalMaterial({ color: 0x2c2724, roughness: 0.45, metalness: 0.85 }),
    niyobyum: M.niyobyum.clone(), rd: new THREE.MeshStandardMaterial({ color: 0xffffff, map: halka, roughness: 0.55, metalness: 0.7 }),
    ic, pompa: M.paslanmaz, kaplama: M.altinFolyo, siyah: M.siyahBoya, gimbal: M.titanyum, hat: M.paslanmaz, kauc: M.kaucuk,
  };
}

/** Lüle: profil → kalın cidarlı dönel katı (dış malz, iç malz). Döner Group. */
function lule(THREE, prof, kalin, malz, icMalz, seg = 64) {
  const g = kalinDuvarDonel(THREE, { ic: prof, kalinlik: kalin, malz, icMalz, seg, ucKapat: true });
  return g;
}
const silindir = (THREE, r, h, malz, seg = 24) => { const m = new THREE.Mesh(new THREE.CylinderGeometry(r, r, h, seg), malz); m.castShadow = true; m.receiveShadow = true; return m; };
const torus = (THREE, R, r, malz) => { const m = new THREE.Mesh(new THREE.TorusGeometry(R, r, 12, 56), malz); m.rotation.x = Math.PI / 2; m.castShadow = true; return m; };
const koy = (o, p, s = null) => { o.position.set(...p); if (s) o.scale.set(...s); return o; };
const kure = (THREE, r, malz) => { const m = new THREE.Mesh(new THREE.SphereGeometry(r, 20, 14), malz); m.castShadow = true; return m; };

function motorGrubu(THREE, tip, cikisY, re, ekstra = {}) {
  const g = new THREE.Group(); g.name = 'motor:' + tip;
  const c = new THREE.Object3D(); c.name = 'cikis'; c.position.y = cikisY; g.add(c);
  g.userData.motor = { tip, baglanti: [0, 0, 0], olcek: 1, cikisY, re, ...ekstra };
  return g;
}
/** Gimbal bloğu (kardan): küp + iki pim, tepede. */
function gimbal(THREE, MM, s) {
  const g = new THREE.Group();
  const b = new THREE.Mesh(new THREE.BoxGeometry(s, s * 0.7, s), MM.gimbal); b.position.y = -s * 0.35; b.castShadow = true; g.add(b);
  for (const ax of [0, 1]) { const p = silindir(THREE, s * 0.16, s * 1.5, MM.gimbal, 12); p.rotation[ax ? 'x' : 'z'] = Math.PI / 2; p.position.y = -s * 0.35; g.add(p); }
  return g;
}
/** İki gimbal eyleyicisi (hidrolik): odadan itki yapısına. */
function eyleyiciler(THREE, MM, r0, y0, r1, y1) {
  const g = new THREE.Group();
  for (const f of [0, Math.PI / 2]) {
    const a = [r0 * Math.sin(f), y0, r0 * Math.cos(f)], b = [r1 * Math.sin(f), y1, r1 * Math.cos(f)];
    g.add(hat(THREE, [a, [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, (a[2] + b[2]) / 2], b], 0.045 * Math.max(1, r1), MM.siyah, { radyal: 10 }));
    const silin = silindir(THREE, 0.08 * Math.max(1, r1), 0.5 * Math.max(1, r1), MM.pompa, 14); silin.position.set(b[0] * 0.8 + a[0] * 0.2, b[1] * 0.8 + a[1] * 0.2, b[2] * 0.8 + a[2] * 0.2); g.add(silin);
  }
  return g;
}

/* ─────────────── Rocketdyne F-1 (Saturn V S-IC) ─────────────── */
export function f1(THREE, MM, V, { eyleyici = true } = {}) {
  const L = V.boy.v, re = V.cap.v / 2, rt = re / Math.sqrt(V.eps.v), rUz = rt * Math.sqrt(V.epsUzantiBas.v);
  const prof = canProfili({ rc: 0.5, Lc: 0.95, rt, re, L: L - 0.5, tetaN: 0.5, tetaE: 0.1 }).map(([y, r]) => [y - 0.5, r]);
  const k = prof.findIndex(p => p[1] >= rUz && p[0] < -2);
  const g = motorGrubu(THREE, 'F-1', -L, re);
  const ust = lule(THREE, prof.slice(0, k + 1), 0.035, MM.f1Boru, MM.ic), uz = lule(THREE, prof.slice(k), 0.03, MM.f1Uzanti, MM.ic);
  g.add(ust, uz);
  const yM = prof[k][0];
  g.add(koy(torus(THREE, rUz + 0.2, 0.21, MM.f1Manifold ?? MM.f1Uzanti), [0, yM + 0.05, 0]));   // türbin egzoz manifoldu (torus)
  const kub = kure(THREE, 0.55, MM.pompa); kub.scale.y = 0.55; kub.position.y = -0.45; g.add(kub);                          // LOX kubbesi
  g.add(gimbal(THREE, MM, 0.45));
  /* turbopompa (oda yanında dikey), ısı değiştirici, egzoz kanalı manifolda */
  const tp = new THREE.Group(); tp.position.set(0.98, -1.05, 0);
  tp.add(silindir(THREE, 0.42, 1.5, MM.pompa, 28), koy(silindir(THREE, 0.47, 0.12, MM.siyah, 28), [0, 0.55, 0]), koy(silindir(THREE, 0.47, 0.12, MM.siyah, 28), [0, -0.55, 0]));
  const hx = silindir(THREE, 0.3, 0.5, MM.kaplama, 20); hx.position.y = 1.0; tp.add(hx);
  tp.userData.basit = true; g.add(tp);
  g.add(hat(THREE, [[0.98, -1.8, 0], [1.25, -2.3, 0.05], [rUz + 0.16, yM + 0.1, 0.1]], 0.2, MM.f1Uzanti));
  for (const s of [-1, 1]) {   // yakıt ve LOX giriş dirsekleri (itki yapısına çıkar)
    g.add(hat(THREE, [[0.98, -0.7, 0.3 * s], [0.9, -0.1, 0.6 * s], [0.65, 0.35, 0.7 * s]], 0.2, MM.hat));
    g.add(hat(THREE, [[0.45, -0.6, 0.45 * s], [0.2, -0.15, 0.6 * s], [0.0, 0.3, 0.55 * s]], 0.13, MM.hat));
  }
  if (eyleyici) { const ey = eyleyiciler(THREE, MM, 0.62, -1.15, 1.1, 0.2); ey.userData.basit = true; g.add(ey); }
  g.traverse(o => { if (o.isMesh) o.castShadow = true; });
  return g;
}

/* ─────────────── Rocketdyne J-2 (S-II ×5, S-IVB ×1) ─────────────── */
export function j2(THREE, MM, V, { eyleyici = true } = {}) {
  const L = V.boy.v, re = 2.0 / 2, rt = re / Math.sqrt(V.eps.v);
  const prof = canProfili({ rc: 0.24, Lc: 0.42, rt, re, L: L - 0.32, tetaN: 0.6, tetaE: 0.13 }).map(([y, r]) => [y - 0.32, r]);
  const g = motorGrubu(THREE, 'J-2', -L, re);
  g.add(lule(THREE, prof, 0.025, MM.j2Boru, MM.ic));
  const kub = kure(THREE, 0.3, MM.pompa); kub.scale.y = 0.6; kub.position.y = -0.27; g.add(kub);
  g.add(gimbal(THREE, MM, 0.26));
  /* türbin egzoz manifoldu: çanın üst üçte birinde halka */
  const iy = prof.findIndex(p => p[0] < -1.55); g.add(koy(torus(THREE, prof[iy][1] + 0.07, 0.07, MM.j2Boru), [0, prof[iy][0], 0]));
  const lh2 = silindir(THREE, 0.22, 0.85, MM.pompa, 24); lh2.position.set(0.55, -0.62, 0.1); g.add(lh2);
  const lox = silindir(THREE, 0.17, 0.55, MM.pompa, 24); lox.position.set(-0.5, -0.55, -0.1); g.add(lox);
  const gg = kure(THREE, 0.1, MM.siyah); gg.position.set(0.15, -0.5, 0.42); g.add(gg);
  g.add(hat(THREE, [[0.55, -1.05, 0.1], [0.62, -1.35, 0.05], [prof[iy][1] + 0.07, prof[iy][0] + 0.05, 0]], 0.075, MM.hat));
  g.add(hat(THREE, [[-0.5, -0.83, -0.1], [-0.6, -1.25, -0.05], [-(prof[iy][1] + 0.07), prof[iy][0] + 0.05, 0]], 0.06, MM.hat));
  for (const [x, z] of [[0.55, 0.1], [-0.5, -0.1]]) g.add(hat(THREE, [[x, -0.2, z], [x * 0.8, 0.05, z * 2 + 0.2], [x * 0.5, 0.3, z * 3 + 0.3]], 0.1, MM.hat));
  if (eyleyici) g.add(eyleyiciler(THREE, MM, 0.3, -0.62, 0.62, 0.1));
  return g;
}

/* ─────────────── Merlin 1D (deniz seviyesi) ─────────────── */
export function merlin(THREE, MM, V) {
  const L = V.boy.v, re = V.cap.v / 2, rt = re / Math.sqrt(V.eps.v);
  const prof = canProfili({ rc: 0.16, Lc: 0.3, rt, re, L: L - 0.3, tetaN: 0.55, tetaE: 0.14 }).map(([y, r]) => [y - 0.3, r]);
  const g = motorGrubu(THREE, 'Merlin 1D', -L, re);
  g.add(lule(THREE, prof, 0.018, MM.merlin, MM.ic, 48));
  g.add(koy(kure(THREE, 0.17, MM.pompa), [0, -0.22, 0], [1, 0.6, 1]));
  g.add(gimbal(THREE, MM, 0.16));
  const tp = silindir(THREE, 0.12, 0.42, MM.pompa, 20); tp.position.set(0.3, -0.42, 0); tp.userData.basit = true; g.add(tp);
  /* gaz jeneratörü egzozu: siyah boru, çan boyunca iner, ağzı genişler */
  const ex = hat(THREE, [[0.3, -0.65, 0], [0.36, -0.9, 0.05], [re + 0.05, -L + 0.5, 0.1], [re + 0.07, -L + 0.25, 0.1]], 0.05, MM.siyah, { radyal: 12 }); g.add(ex);
  g.add(hat(THREE, [[0.3, -0.25, 0], [0.22, 0.0, 0.12], [0.12, 0.2, 0.12]], 0.06, MM.hat, { radyal: 10 }));
  return g;
}

/* ─────────────── Merlin 1D Vacuum (2. kademe): rejeneratif bölüm + radyatif soğutmalı niyobyum uzantı ─────────────── */
export function mvac(THREE, MM, V) {
  const L = V.boy.v, re = V.cap.v / 2, rt = re / Math.sqrt(V.eps.v);
  const prof = canProfili({ rc: 0.17, Lc: 0.3, rt, re, L: L - 0.3, tetaN: 0.62, tetaE: 0.1, n: 36 }).map(([y, r]) => [y - 0.3, r]);
  const k = prof.findIndex(p => p[1] >= rt * 4 && p[0] < -0.6);
  const g = motorGrubu(THREE, 'Merlin 1D Vacuum', -L, re);
  const reg = lule(THREE, prof.slice(0, k + 1), 0.02, MM.merlin, MM.ic, 48);
  const uzMalz = MM.niyobyum.clone(); uzMalz.side = THREE.FrontSide; uzMalz.roughness = 0.5; uzMalz.metalness = 0.7; uzMalz.color.set(0x55585e);
  const uzIc = uzMalz.clone();
  const yJ = prof[k][0];
  /* ısıl profil (nesne y): ek yerinde ~1 650 K, çıkışta ~1 050 K — radyatif uzantının parlayan turuncusu (gösterim) */
  const isil = yerelIsil(THREE, uzMalz, [[-L, 1050], [-L * 0.6, 1350], [yJ, 1650]], { guc: 0, renkKayma: 0.4 });
  const isilIc = yerelIsil(THREE, uzIc, [[-L, 1100], [-L * 0.6, 1400], [yJ, 1700]], { guc: 0, renkKayma: 0.4 });
  const uz = lule(THREE, prof.slice(k), 0.012, uzMalz, uzIc, 96);
  g.add(reg, uz);
  g.add(koy(torus(THREE, prof[k][1] + 0.03, 0.04, MM.pompa), [0, yJ, 0]));
  g.add(koy(kure(THREE, 0.18, MM.pompa), [0, -0.22, 0], [1, 0.6, 1]));
  g.add(gimbal(THREE, MM, 0.17));
  const tp = silindir(THREE, 0.13, 0.42, MM.pompa, 20); tp.position.set(0.32, -0.42, 0); g.add(tp);
  g.add(hat(THREE, [[0.32, -0.65, 0], [0.42, -0.85, 0.05], [0.55, -1.25, 0.1], [0.62, -1.45, 0.1]], 0.055, MM.siyah, { radyal: 12 }));
  g.userData.isil = [isil, isilIc];
  return g;
}

/* ─────────────── R-7 ailesi odası (RD-107A / RD-108A ana oda) ve vernier ─────────────── */
export function rdOda(THREE, MM, { re = 0.36, eps = 16, L = 1.45, rc = 0.2 } = {}) {
  const rt = re / Math.sqrt(eps);
  const prof = canProfili({ rc, Lc: 0.42, rt, re, L, tetaN: 0.5, tetaE: 0.16 });
  const g = new THREE.Group();
  g.add(lule(THREE, prof, 0.02, MM.rd, MM.ic, 40));
  g.add(koy(kure(THREE, rc, MM.pompa), [0, 0, 0], [1, 0.5, 1]));
  g.userData.cikisY = -L; return g;
}
export function vernier(THREE, MM, { re = 0.13, L = 0.62 } = {}) {
  const g = new THREE.Group(); g.name = 'vernier';
  const ic = new THREE.Group(); g.add(ic);
  ic.add(lule(THREE, canProfili({ rc: 0.08, Lc: 0.16, rt: 0.04, re, L, tetaN: 0.5, tetaE: 0.15 }), 0.012, MM.rd, MM.ic, 28));
  for (const s of [-1, 1]) { const k = new THREE.Mesh(new THREE.BoxGeometry(0.04, 0.32, 0.06), MM.siyah); k.position.set(s * 0.15, -0.05, 0); ic.add(k); }   // döner yatak çatalı
  const pim = silindir(THREE, 0.025, 0.36, MM.gimbal, 10); pim.rotation.z = Math.PI / 2; pim.position.y = -0.12; g.add(pim);
  g.userData.ic = ic; g.userData.cikisY = -L; return g;
}

/** RD-107A (yan itici): 4 ana oda 2×2 kare + 2 vernier (dış kenarda), tepe turbopompa. Kökeni bağlantı halkası. */
export function rd107(THREE, MM, V, { vernierAdet = 2, kumeYar = 0.45, tur = 'RD-107A' } = {}) {
  const g = motorGrubu(THREE, tur, -V.boy.v, kumeYar + 0.36);
  const odaL = 1.45, yOda = -(V.boy.v - odaL);
  for (const [x, z] of [[1, 1], [1, -1], [-1, 1], [-1, -1]]) { const o = rdOda(THREE, MM, {}); o.position.set(x * kumeYar, yOda, z * kumeYar); g.add(o); }
  const tp = silindir(THREE, 0.34, 0.8, MM.pompa, 28); tp.position.y = -0.55; g.add(tp);
  const hp = kure(THREE, 0.22, MM.siyah); hp.position.set(0.42, -0.4, 0); g.add(hp);
  for (const [x, z] of [[1, 1], [1, -1], [-1, 1], [-1, -1]]) g.add(hat(THREE, [[x * 0.15, -0.9, z * 0.15], [x * 0.35, -1.05, z * 0.35], [x * kumeYar, yOda + 0.05, z * kumeYar]], 0.07, MM.hat, { radyal: 10 }));
  const ver = [];
  const yer = vernierAdet === 2 ? [[1.05, 0], [-1.05, 0]] : [[1.05, 0], [-1.05, 0], [0, 1.05], [0, -1.05]];
  for (const [x, z] of yer) { const v = vernier(THREE, MM, {}); v.position.set(x * (kumeYar + 0.55), yOda - 0.35, z * (kumeYar + 0.55)); v.rotation.y = Math.atan2(x, z); g.add(v); ver.push(v); }
  g.userData.verniler = ver;
  return g;
}

/** RD-0110: 4 küçük oda + 4 vernier lülesi (türbin egzozu). */
export function rd0110(THREE, MM, V) {
  const g = motorGrubu(THREE, 'RD-0110', -V.boy.v, 0.75);
  const L = V.boy.v, odaL = 1.05, yOda = -(L - odaL);
  for (const [x, z] of [[1, 1], [1, -1], [-1, 1], [-1, -1]]) { const o = rdOda(THREE, MM, { re: 0.2, eps: V.eps.v, L: odaL, rc: 0.11 }); o.position.set(x * 0.3, yOda, z * 0.3); g.add(o); }
  g.add(koy(silindir(THREE, 0.3, 0.5, MM.pompa, 24), [0, -0.3, 0]));
  const ver = [];
  for (const f of [0, 1, 2, 3]) { const a = f * Math.PI / 2 + Math.PI / 4, v = vernier(THREE, MM, { re: 0.08, L: 0.38 }); v.position.set(Math.sin(a) * 0.95, yOda - 0.3, Math.cos(a) * 0.95); v.rotation.y = a; g.add(v); ver.push(v); }
  g.userData.verniler = ver;
  return g;
}

/** Plüm bağla: motor 'cikis' noktasına plumKur; guncelle(pa, zaman, gaz) plumDurumu ile akış rejimini kurar. */
export function plumBagla(THREE, hedef, { re, eps, pc, yakit, uzunluk = null, parlak = 0.16, adim = 40, g = 1.2 }) {
  const p = plumKur(THREE, { re, uzunluk, yakit, parlak, adim });
  const c = hedef.getObjectByName?.('cikis') ?? hedef; c.add(p.mesh);
  let sonPa = NaN, durum = null;
  return {
    mesh: p.mesh, ham: p,
    guncelle(pa, zaman, gaz) {
      p.mesh.visible = gaz > 0.002;
      if (!p.mesh.visible) return;
      const q = pa > 50 ? Math.round(Math.log(pa) * 24) : -1;            // basıncı nicele: plumDurumu her karede yeniden çözülmesin
      if (q !== sonPa) { sonPa = q; durum = plumDurumu({ g, eps, pc, pa: pa > 50 ? pa : 0, re }); }
      p.guncelle(durum, { zaman, gaz });
    },
  };
}

/** F-1 türbin egzozu perdesi: gaz jeneratörünün yakıtça zengin, soğuk egzozu çan uzantısının iç yüzünü film gibi örter ve
 *  çıkışta plümün çevresinde KOYU bir kılıf oluşturur; birkaç metre aşağıda havayla karışıp tutuşur (turuncu dil). Gösterim:
 *  boy ≈ 1,6·re, açılma ve renk fotoğraf gözlemi (Apollo kalkış görüntüleri), ölçülmüş değil. guncelle(gaz, zaman, pa). */
export function perdeKur(THREE, { re, L = re * 1.7 }) {
  const geo = new THREE.CylinderGeometry(re * 1.02, re * 1.42, L, 40, 8, true); geo.translate(0, -L / 2, 0);
  const u = { uGaz: { value: 0 }, uZaman: { value: 0 }, uL: { value: L }, uHava: { value: 1 } };
  const malz = new THREE.ShaderMaterial({
    uniforms: u, transparent: true, depthWrite: false, side: THREE.DoubleSide, toneMapped: false,
    vertexShader: 'varying vec3 vP; void main(){ vP = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: /* glsl */`
      varying vec3 vP; uniform float uGaz, uZaman, uL, uHava;
      float h(vec2 p){ return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
      float g2(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.0-2.0*f); return mix(mix(h(i), h(i+vec2(1,0)), f.x), mix(h(i+vec2(0,1)), h(i+vec2(1,1)), f.x), f.y); }
      void main(){
        float s = clamp(-vP.y / uL, 0.0, 1.0), f = atan(vP.x, vP.z);
        vec2 q = vec2(f * 3.0, s * 4.0 + uZaman * 9.0);
        float n = g2(q) * 0.6 + g2(q * 2.3 + 7.0) * 0.4;
        float kalin = (1.0 - smoothstep(0.45, 1.0, s + (n - 0.5) * 0.35)) * smoothstep(0.0, 0.04, s);
        float tutus = smoothstep(0.35, 0.8, s + (n - 0.5) * 0.4) * (1.0 - smoothstep(0.8, 1.0, s)) * uHava;
        vec3 koyu = vec3(0.035, 0.026, 0.02) * (0.7 + 0.6 * n);
        vec3 alev = vec3(3.2, 1.25, 0.35) * (0.6 + 0.8 * n);
        float a = uGaz * clamp(kalin * (0.75 + 0.25 * n) * mix(0.35, 1.0, uHava) + tutus * 0.55, 0.0, 0.95);
        if (a < 0.003) discard;
        gl_FragColor = vec4(mix(koyu, alev, tutus * (0.4 + 0.6 * n)), a);
      }`,
  });
  const mesh = new THREE.Mesh(geo, malz); mesh.renderOrder = 11; mesh.frustumCulled = false; mesh.name = 'türbin egzozu perdesi';
  return { mesh, guncelle(gaz, zaman, pa) { mesh.visible = gaz > 0.01; u.uGaz.value = Math.min(1, gaz * 1.4); u.uZaman.value = zaman; u.uHava.value = Math.min(1, pa / 40000); } };
}

/** Lüle iç ışıması (ateşlemede boğaz ve çan içi akkor). */
export function icIsima(MM, gaz) { MM.ic.emissiveIntensity = 2.6 * gaz; }
export { donel };

/**
 * Yakın çekim LOD: roket_3b_ortak/parca kütüphanesinden ayrıntılı parçalar (yalnız içe aktarılır, detay 'orta').
 *   F-1: turbopompa (mil düşey, türbin altta), gaz jeneratörü, iki küresel ana vana (LOX, yakıt), iki körüklü besleme hattı,
 *        iki gimbal eyleyicisi (yerlestir ile odadan itki yapısına). Motor başına ayrı kurulur.
 *   Merlin 1D: TAM motor (kurMerlin1D, detay 'orta', birlestir): gimbal, enjektör, oda ve lüle, turbopompa, GG, vanalar, TEA-TEB, eyleyiciler.
 *        Şablon BİR kez kurulur ve `tumMotorlar` (aynı ebeveynin çocukları) için ornekle() ile çizilir: çizim çağrısı motor sayısından
 *        bağımsız. Basit motorun çanı, boruları ve gimbali gizlenir; yalnız 'cikis' düğümü (plüm) kalır ve çıkış düzlemi ona hizalanır.
 * Parçaların içindeki PointLight'lar kaldırılır (ışık sayısı değişirse bütün gölgelendiriciler yeniden derlenir).
 * Döner: { grup, basit[], goster(acik), ayarla(gaz, t) } ya da desteklenmeyen tipte null. Yerleşim ve ölçek GÖSTERİMDİR.
 */
export function ayrintiTak(THREE, M, motor, tumMotorlar = null) {
  const tip = motor.userData.motor?.tip;
  if (tip !== 'F-1' && tip !== 'Merlin 1D') return null;
  if (tip === 'Merlin 1D') return merlinKume(THREE, M, tumMotorlar ?? [motor]);
  const g = new THREE.Group(); g.name = 'ayrıntı (yakın çekim, roket_3b_ortak/parca)'; g.visible = false;
  const o = { detay: 'orta' }, V = (x, y, z) => new THREE.Vector3(x, y, z);
  const ekle = (p, konum, don) => { p.position.set(...konum); if (don) p.rotation.set(...don); g.add(p); return p; };
  const eyleyici = (boy, A, B) => { const e = kurEyleyici(THREE, M, { ...o, boy }); g.add(e); e.userData.yerlestir(A, B); return e; };
  let tp, gg;
  if (tip === 'F-1') {
    tp = ekle(kurTurbopompa(THREE, M, { ...o, cap: 0.42 }), [1.3, -1.25, 0], [0, 0, Math.PI / 2]);
    gg = ekle(kurGazJeneratoru(THREE, M, { ...o, cap: 0.36 }), [1.0, -2.4, 0.86]);
    for (const s of [-1, 1]) {
      ekle(kurKureselVana(THREE, M, { ...o, cap: 0.24, akiskan: s > 0 ? 'lox' : 'rp1' }), [0.62, -0.2, 0.85 * s], [0, s > 0 ? 0 : Math.PI, 0]);
      ekle(kurKorukluHat(THREE, M, { ...o, cap: 0.3, renk: s > 0 ? '#7fc3ff' : '#e8c66a' }), [1.3, -0.35, 0.36 * s]);
    }
    for (const f of [0, -Math.PI / 2]) eyleyici(1.0, V(0.62 * Math.sin(f), -1.15, 0.62 * Math.cos(f)), V(1.1 * Math.sin(f), 0.2, 1.1 * Math.cos(f)));
  }
  const isiklar = []; g.traverse(x => { if (x.isLight) isiklar.push(x); }); for (const l of isiklar) l.parent.remove(l);
  /* GG seçilebilsin: rampa ortam ışığı kısık (0,12), tam metal yalnız ortamı yansıttığından GG kara çanın önünde kayboluyordu.
     GG'nin metal yüzeyleri güneşi dağınık yansıtan çıplak çeliğe çevrilir (metallik 0,35; gösterim). Birleştirmeden önce. */
  gg.traverse(x => { if (x.isMesh && !x.isInstancedMesh && x.material?.isMeshStandardMaterial && x.material.metalness > 0.6 && !x.material.transparent) x.material = ggCelik(x.material); });
  /* çizim çağrısı azaltma: her parçanın durağan, opak ağları malzemeye göre tek ağda birleştirilir (dönen rotor hariç).
     Ölçüm (Saturn motorlar çekimi): birleştirmeden önce parça başına ≈ 200 ağ, 5 F-1 ile 30 fps. */
  for (const p of [...g.children]) { const haric = new Set(); if (p === tp) rotorBul(tp, haric); birlestir(THREE, p, haric); for (const h of haric) birlestir(THREE, h, new Set()); }
  g.traverse(x => { if (x.isInstancedMesh) x.visible = false; });   // cıvata örnekleri: bu kamera uzaklığında görünmez, yalnız çizim çağrısı ekler
  g.traverse(x => { if (x.isMesh) { x.castShadow = false; x.receiveShadow = true; } });
  motor.add(g);
  const basit = []; motor.traverse(x => { if (x.userData.basit) basit.push(x); });
  let acik = null;
  return {
    grup: g, basit,
    goster(a) { if (a === acik) return; acik = a; g.visible = a; for (const b of basit) b.visible = !a; },
    /* pompa mili döner (görsel hız, gösterim), GG yanar */
    ayarla(gaz, t) { tp.userData.ayarla({ aci: t * 7 * gaz, t, akis: gaz, sicak: gaz }); gg.userData.ayarla({ yanma: gaz, t }); },
  };
}

/* Merlin 1D: kurMerlin1D şablonu bir kez, motorlar.length kopya (ornekle). Hizalama (gösterim): çıkış YARIÇAPI basit motorunki (0,46 m;
   kurMerlin1D 0,46 m = MERLIN_GEO.reDeniz, kaynak: Wikipedia "SpaceX Merlin") olacak biçimde ölçek, çıkış DÜZLEMİ basit motorun 'cikis' düğümüne
   oturacak biçimde y kayması. Ayrıntılı lüle basit çandan uzun (≈ 2,45 m, ε 12,8 türetilmiş; basit model boy 2,2 m, ε 16 gösterim): kayma
   gimbal tarafını yukarı, itki yapısının içine taşır; plüm ve lüle ağzı aynı düzlemde kalır. */
function merlinKume(THREE, M, motorlar) {
  const ilk = motorlar[0], mo = ilk.userData.motor;
  const sab = kurMerlin1D(THREE, M, { detay: 'orta', birlestir: true });
  const s = mo.re / sab.userData.motor.re, dy = mo.cikisY - s * sab.userData.baglanti.cikis[1];
  const A = new THREE.Matrix4().compose(new THREE.Vector3(0, dy, 0), new THREE.Quaternion(), new THREE.Vector3(s, s, s));
  const kume = ornekle(THREE, sab, motorlar.length);
  kume.grup.name = 'ayrıntı (yakın çekim, kurMerlin1D × ' + motorlar.length + ')'; kume.grup.visible = false;
  const mat = motorlar.map(m => { m.updateMatrix(); return m.matrix.clone().multiply(A); });
  const ebeveyn = ilk.parent; ebeveyn.add(kume.grup);
  /* basit motorun 'cikis' dışındaki her çocuğu ayrıntı açıkken gizlenir */
  const basit = motorlar.flatMap(m => m.children.filter(c => c.name !== 'cikis'));
  let acik = null;
  return {
    grup: kume.grup, basit, kume, olcek: s, kayma: dy, sablon: sab,
    goster(a) { if (a === acik) return; acik = a; kume.grup.visible = a; for (const b of basit) b.visible = !a; },
    /* TEA-TEB yeşil alevi ateşlemeden sonraki ilk 0,4 s (gaz > 0 olan t); ayarla({ ates }) bu bilgiyi ister */
    ayarla(gaz, t) { sab.userData.ayarla({ t, yanma: gaz, akis: gaz, ates: gaz > 0.002 ? t : -1 }); kume.guncelle(mat, motorlar.length); },
  };
}

/* GG çıplak çelik kopyası (renk ve pürüz kaynağınki; metallik düşük): kaynak malzeme başına tek kopya. */
const _ggCelik = new Map();
function ggCelik(m) {
  if (!_ggCelik.has(m)) { const c = m.clone(); c.metalness = 0.35; c.roughness = Math.max(0.42, m.roughness); c.color.multiplyScalar(1.08); c.name = (m.name || 'metal') + ' · GG çıplak çelik'; _ggCelik.set(m, c); }
  return _ggCelik.get(m);
}

/* Turbopompa rotoru: ayarla({ aci }) ile rotation.y'si değişen düğüm (birleştirmeye girmez, döner). */
function rotorBul(tp, haric) {
  const once = new Map(); tp.traverse(o => once.set(o, o.rotation.y));
  tp.userData.ayarla({ aci: 1.2345 });
  tp.traverse(o => { if (Math.abs(o.rotation.y - 1.2345) < 1e-9 && once.get(o) !== 1.2345) haric.add(o); });
  tp.userData.ayarla({ aci: 0 });
}

/* Malzeme anahtarı: aynı görünen opak malzemeler tek örnekte toplanır (parça kurucuları her ağ için kopya üretir). */
const _malzKume = new Map();
function malzOrtak(m) {
  const k = [m.type, m.color?.getHex(), m.emissive?.getHex(), m.emissiveIntensity, m.roughness, m.metalness, m.side, m.map?.uuid, m.normalMap?.uuid,
    m.roughnessMap?.uuid, m.metalnessMap?.uuid, m.clearcoat, m.clearcoatRoughness, m.flatShading, m.envMapIntensity].join('|');
  if (!_malzKume.has(k)) _malzKume.set(k, m);
  return _malzKume.get(k);
}

/**
 * kok altındaki durağan opak ağları (InstancedMesh, saydam, gölgelendirici, özel derlemeli, çok malzemeli ve gizli ağlar hariç;
 * haric kümesindeki alt ağaçlar hariç) malzemeye göre tek BufferGeometry'de birleştirir. Konumlar kok yerel uzayına taşınır.
 */
function birlestir(THREE, kok, haric) {
  kok.updateMatrixWorld(true);
  const ters = new THREE.Matrix4().copy(kok.matrixWorld).invert(), m4 = new THREE.Matrix4(), n3 = new THREE.Matrix3();
  const kovalar = new Map(), silinecek = [];
  const gez = (o, gorunur) => {
    if (haric.has(o)) return;
    const v = gorunur && o.visible;
    if (o.isMesh && !o.isInstancedMesh && v && !Array.isArray(o.material)) {
      const m = o.material, g = o.geometry;
      const uygun = !m.isShaderMaterial && !m.transparent && !Object.prototype.hasOwnProperty.call(m, 'onBeforeCompile') && !m.vertexColors && g.attributes.position && g.attributes.normal && !g.morphAttributes?.position;
      if (uygun) {
        const mo = malzOrtak(m), anahtar = mo.uuid + (g.attributes.uv ? '|uv' : '');
        if (!kovalar.has(anahtar)) kovalar.set(anahtar, { malz: mo, uv: !!g.attributes.uv, parcalar: [] });
        m4.multiplyMatrices(ters, o.matrixWorld); kovalar.get(anahtar).parcalar.push({ g, m: m4.clone() });
        silinecek.push(o);
      }
    }
    for (const c of o.children) gez(c, v);
  };
  for (const c of kok.children) gez(c, true);
  for (const o of silinecek) { o.parent.remove(o); }
  for (const { malz, uv, parcalar } of kovalar.values()) {
    let nv = 0, ni = 0;
    for (const { g } of parcalar) { const c = g.attributes.position.count; nv += c; ni += g.index ? g.index.count : c; }
    const P = new Float32Array(nv * 3), N = new Float32Array(nv * 3), U = uv ? new Float32Array(nv * 2) : null, I = nv > 65535 ? new Uint32Array(ni) : new Uint16Array(ni);
    let ov = 0, oi = 0; const v = new THREE.Vector3();
    for (const { g, m } of parcalar) {
      const p = g.attributes.position, n = g.attributes.normal, u = g.attributes.uv, c = p.count; n3.getNormalMatrix(m);
      for (let i = 0; i < c; i++) {
        const k = (ov + i) * 3;
        v.fromBufferAttribute(p, i).applyMatrix4(m); P[k] = v.x; P[k + 1] = v.y; P[k + 2] = v.z;
        v.fromBufferAttribute(n, i).applyMatrix3(n3).normalize(); N[k] = v.x; N[k + 1] = v.y; N[k + 2] = v.z;
        if (U) { U[(ov + i) * 2] = u.getX(i); U[(ov + i) * 2 + 1] = u.getY(i); }
      }
      if (g.index) for (let i = 0; i < g.index.count; i++) I[oi + i] = g.index.getX(i) + ov; else for (let i = 0; i < c; i++) I[oi + i] = i + ov;
      oi += g.index ? g.index.count : c; ov += c;
    }
    const bg = new THREE.BufferGeometry();
    bg.setAttribute('position', new THREE.BufferAttribute(P, 3)); bg.setAttribute('normal', new THREE.BufferAttribute(N, 3)); if (U) bg.setAttribute('uv', new THREE.BufferAttribute(U, 2));
    bg.setIndex(new THREE.BufferAttribute(I, 1)); bg.computeBoundingSphere();
    const me = new THREE.Mesh(bg, malz); me.name = 'birleşik: ' + (kok.userData.ad ?? kok.name); kok.add(me);
  }
}
