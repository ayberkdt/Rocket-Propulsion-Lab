/* motor-aerospike.mjs — HALKA (toroidal) ve DOĞRUSAL aerospike: donanım + akış ışıması.
 *
 * Fizik model.mjs'ten (hucreliTikac, tikacSiniri, sinirEgrisi, ayrimliKisma); burada yalnız çizim.
 * Ortak yapı: hücreler kendi içinde Mc'ye genleşir (iç genleşme), akış tıkaç boyunca dışta genleşir; dış sınır ortam
 * basıncıyla biçimlenir (alçakta içe, tıkaca yaslanır; yüksekte dışa açılır). Kesik taban, türbin egzozuyla beslenen
 * taban kanaması bölgesidir (gösterim; kaynak taban kanaması ilkesini anlatır).
 *
 * Besleme: her motorda `besleme` adlı grup; yerel 0 güç başının oturduğu itki yapısı tablasının (doğrusalda kirişin)
 * üst yüzü merkezi. parca = true (tek motorlu sahne): besleme.mjs gucBasiTepe — parça kütüphanesinden iki turbopompa,
 * gaz jeneratörü + torç ateşleyici, iki ana vana, körüklü hatlar ve filtre; hatlar motorun manifoldlarına ve taban
 * kanaması kanalına bağlanır. parca = false (karşılaştırma sahnesi, altı motor birlikte): basit yer tutucu gövdeler. */
import { kalinDuvarDonel } from '../roket_3b_ortak/malzeme.mjs';
import { KESIT, kesikMi, daireDizisi, civataHalkasi, flansCifti, kaynak, bant, korukluHat, orguluHat, dikme, manifold, boru, tupluMalz, isilMalz, sicakIsik, donel, otele, yProf, tohumlu } from './parcalar.mjs';
import { halkaPlumKur, ornekle, ORNEK } from './plum-ileri.mjs';
import * as MD from './model.mjs';
import { gucBasiTepe } from './besleme.mjs';

const D2R = Math.PI / 180;
/** Etiket çapası: kameranın sağına düşen φ = 100° meridyeninde (kesit dilimi dışında). */
export const yan = (THREE, r, y, phi = 1.75) => new THREE.Vector3(r * Math.sin(phi), y, r * Math.cos(phi));

/** Süperelips kesitli loft (hücre lülesi: daireden dikdörtgene). kes: [{ y, a, b, n }] — a yerel X, b yerel Z yarı eksen. */
export function loftGeo(THREE, kes, seg = 40) {
  const p = [], uv = [], idx = [];
  kes.forEach((k, i) => {
    for (let j = 0; j <= seg; j++) {
      const t = (j / seg) * Math.PI * 2, c = Math.cos(t), s = Math.sin(t), e = 2 / k.n;
      p.push(k.a * Math.sign(c) * Math.abs(c) ** e, k.y, k.b * Math.sign(s) * Math.abs(s) ** e); uv.push(j / seg, i / (kes.length - 1));
    }
  });
  for (let i = 0; i < kes.length - 1; i++) for (let j = 0; j < seg; j++) { const a = i * (seg + 1) + j, b = a + seg + 1; idx.push(a, a + 1, b, a + 1, b + 1, b); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(idx); g.computeVertexNormals();
  return g;
}

/**
 * İtki hücresi takımı (yerel çerçeve: çıkış merkezi orijinde, akış −Y, yukarı +Y akış yukarısı). Her parça bütün
 * hücreler için tek InstancedMesh. matrisler: hücre başına dünya/yerel dönüşüm. a, b: çıkış yarı eksenleri.
 * Döner { grup, bogazMalz } — bogazMalz rengi kısmayla ayarlanır (akkor boğaz ışıması).
 */
function hucreTakimi(THREE, M, matrisler, { a, b, boy = 1, bogazMalz }) {
  const grup = new THREE.Group(), k = boy;
  const ekle = (geo, malz, yerel = [new THREE.Matrix4()]) => {
    const im = new THREE.InstancedMesh(geo, malz, Math.max(1, matrisler.length * yerel.length)); let i = 0;
    for (const m of matrisler) for (const y of yerel) im.setMatrixAt(i++, new THREE.Matrix4().multiplyMatrices(m, y));
    im.count = i; im.instanceMatrix.needsUpdate = true; im.castShadow = true; im.receiveShadow = true; grup.add(im); return im;
  };
  const rB = 0.36 * Math.min(a, b), rO = 0.78 * Math.min(a, b);
  const nozMalz = M.inconel.clone(); nozMalz.side = THREE.DoubleSide; nozMalz.color.set(0xa89f95);
  ekle(loftGeo(THREE, [{ y: 0.11 * k, a: rB, b: rB, n: 2 }, { y: 0.07 * k, a: a * 0.62, b: b * 0.62, n: 2.6 }, { y: 0.03 * k, a: a * 0.88, b: b * 0.88, n: 4 }, { y: 0, a, b, n: 7 }]), nozMalz);
  ekle(loftGeo(THREE, [{ y: 0.006, a: a * 1.06, b: b * 1.06, n: 7 }, { y: -0.004, a: a * 1.06, b: b * 1.06, n: 7 }]), M.paslanmaz);   // çıkış çerçevesi
  const yak = new THREE.LatheGeometry([[rB, 0.11 * k], [rB * 1.05, 0.125 * k], [rO * 0.92, 0.155 * k], [rO, 0.17 * k]].map(([r, y]) => new THREE.Vector2(r, y)), 32);
  ekle(yak, M.bakir);
  const oda = new THREE.CylinderGeometry(rO, rO, 0.15 * k, 32, 1, true); oda.translate(0, 0.245 * k, 0);
  ekle(oda, tupluMalz(THREE, M.inconel, { n: 26, guc: 0.6 }));
  const flansG = new THREE.CylinderGeometry(rO * 1.32, rO * 1.32, 0.018 * k, 32); flansG.translate(0, 0.33 * k, 0); ekle(flansG, M.paslanmaz);
  const kubbe = new THREE.SphereGeometry(rO * 1.02, 32, 12, 0, Math.PI * 2, 0, Math.PI / 2); kubbe.scale(1, 0.55, 1); kubbe.translate(0, 0.339 * k, 0); ekle(kubbe, M.paslanmaz);
  const bantG = new THREE.CylinderGeometry(rO * 1.06, rO * 1.06, 0.012 * k, 32); bantG.translate(0, 0.2 * k, 0); ekle(bantG, M.titanyum);
  /* flanş cıvataları (8 / hücre) */
  const civ = new THREE.CylinderGeometry(rO * 0.11, rO * 0.11, 0.012 * k, 6); const civY = [];
  for (let j = 0; j < 8; j++) { const f = j / 8 * Math.PI * 2; civY.push(new THREE.Matrix4().makeTranslation(rO * 1.17 * Math.sin(f), 0.345 * k, rO * 1.17 * Math.cos(f))); }
  ekle(civ, M.paslanmaz, civY);
  /* ateşleyici ve basınç ölçer ağızları */
  const ag = new THREE.CylinderGeometry(rO * 0.16, rO * 0.16, rO * 0.7, 10); ag.rotateX(Math.PI / 2); ag.translate(0, 0.26 * k, rO * 1.2); ekle(ag, M.titanyum);
  /* boğaz ışıması: boğazın hemen altında akkor disk (emisif, bloom) */
  const disk = new THREE.CircleGeometry(rB * 1.02, 24); disk.rotateX(Math.PI / 2); disk.translate(0, 0.108 * k, 0); ekle(disk, bogazMalz);
  return { grup, rO };
}

/** Etiket çapası: besleme montajındaki bir parçanın konumu (+dy), besleme grubunun üst nesnesinin koordinatında. */
export function parcaNoktasi(THREE, besleme, ad, dy = 0) {
  const p = besleme.userData.parcalar[ad]; return p.position.clone().add(new THREE.Vector3(0, dy, 0)).applyQuaternion(besleme.quaternion).add(besleme.position);
}

/** Hücre matrisi: konum (x, y, z), Euler YXZ (eğim, φ). */
const hucreMatrisi = (THREE, pos, egim, phi) => new THREE.Matrix4().compose(new THREE.Vector3(...pos), new THREE.Quaternion().setFromEuler(new THREE.Euler(egim, phi, 0, 'YXZ')), new THREE.Vector3(1, 1, 1));

/** Basit güç başı (yer tutucu): iki turbopompa gövdesi, gaz jeneratörü, türbin egzoz kanalı. Yerel 0: tabla üstü. */
function gucBasi(THREE, M, { olcek = 1, kesit = false }) {
  const g = new THREE.Group(); g.name = 'besleme';
  const s = olcek;
  const pompa = (x, z, r, ad, malz) => {
    const p = new THREE.Group(); p.position.set(x * s, 0, z * s);
    p.add(donel(THREE, [[0.02 * s, r * 0.7], [0.06 * s, r], [0.2 * s, r], [0.24 * s, r * 0.8], [0.3 * s, r * 0.55], [0.36 * s, r * 0.5]], malz));
    const sal = new THREE.Mesh(new THREE.TorusGeometry(r * 1.02, r * 0.28, 14, 48), M.paslanmaz); sal.rotation.x = Math.PI / 2; sal.position.y = 0.1 * s; p.add(sal);   // salyangoz
    p.add(civataHalkasi(THREE, { r: r * 0.86, y: 0.2 * s, n: 16, boyut: 0.008 * s, malz: M.paslanmaz }));
    p.add(boru(THREE, [r * 1.25, 0.1 * s, 0], [r * 1.9, 0.1 * s, 0], r * 0.26, M.paslanmaz));
    p.userData.ad = ad; g.add(p); return p;
  };
  pompa(-0.2, 0.05, 0.1 * s, 'yakıt turbopompası (LH₂)', M.inconel);
  pompa(0.2, -0.05, 0.085 * s, 'oksitleyici turbopompası (LOX)', M.paslanmaz);
  const gg = donel(THREE, [[0.06 * s, 0.035 * s], [0.08 * s, 0.05 * s], [0.2 * s, 0.05 * s], [0.23 * s, 0.03 * s]], M.inconel); gg.position.set(0, 0, 0.2 * s); g.add(gg);
  g.userData.baglanti = { konum: [0, 0, 0], aciklama: 'güç başı tablası üst yüzü merkezi; +Y yukarı; pompalar ±0,2 m (ölçek çarpanlı)' };
  g.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
  return g;
}

/* ═════════════ HALKA AEROSPIKE ═════════════ */
export function kurHalka(THREE, M, { kesit = false, adim = 48, parca = true } = {}) {
  const T = MD.halka(), re = T.re, grup = new THREE.Group(), donanim = new THREE.Group(); grup.add(donanim);
  const etiketler = [];
  const Hc = T.hucre, ycik = -0.5 * Hc.x, rcik = 0.5 * (re + Hc.r);          // hücre çıkış merkezi (Mach çizgisinin ortası)
  const egim = MD.HUCRE_ACI.halka, nH = 24;
  const a = Math.PI * rcik / nH * 0.98, b = 0.5 * Math.hypot(Hc.x, re - Hc.r) * 1.02;

  /* tıkaç: kalın cidarlı (rejeneratif soğutma tüplü bakır alaşım — gösterim), üst omuz hücrelerin içinde kalır */
  const dis = [[0.06, Hc.r - 0.008], [ycik + 0.01, Hc.r], ...yProf(T.ic)];
  const ic = otele(dis, -0.018);
  const isil = isilMalz(THREE, tupluMalz(THREE, M.bakir, { n: 180, aci: kesit ? KESIT.aci : Math.PI * 2, guc: 0.85 }), [[-T.Lkes, 620], [-0.25, 700], [ycik, 780], [0.06, 760]]);
  const tikac = kalinDuvarDonel(THREE, { ic, dis, aci: kesit ? KESIT.aci : Math.PI * 2, bas: kesit ? KESIT.bas : 0, seg: 160, malz: isil.malz, kesitMalz: M.kesit, icMalz: M.titanyum });
  donanim.add(tikac);
  /* tıkaç iç yapısı (kesitte görünür): radyal kirişler + merkez türbin egzoz kanalı */
  const kiris = new THREE.BoxGeometry(0.012, T.Lkes * 0.8, 0.0);
  for (let i = 0; i < 6; i++) {
    const phi = i / 6 * Math.PI * 2 + 0.3; if (kesikMi(phi, kesit)) continue;
    const pr = new THREE.Shape(); const pts = ic.filter(([y]) => y < 0.02);
    pr.moveTo(0.05, pts[0][0]); for (const [y, r] of pts) pr.lineTo(r - 0.004, y); pr.lineTo(0.05, pts.at(-1)[0]); pr.closePath();
    const w = new THREE.Mesh(new THREE.ExtrudeGeometry(pr, { depth: 0.01, bevelEnabled: false }), M.titanyum);
    w.geometry.translate(0, 0, -0.005); w.rotation.y = phi - Math.PI / 2; w.castShadow = true; donanim.add(w);
  }
  kiris.dispose();
  donanim.add(donel(THREE, [[-T.Lkes + 0.01, 0.07], [0.4, 0.07]], M.inconel, { kesit }));
  donanim.add(donel(THREE, [[0.4, 0.064], [-T.Lkes + 0.01, 0.064]], M.inconel, { kesit, ice: true }));
  /* taban: delikli plaka (taban kanaması), hafif akkor */
  const tabanMalz = M.inconel.clone(); tabanMalz.emissive.set(0xff6a20); tabanMalz.emissiveIntensity = 0.0;
  /* RingGeometry θ (XY) → rotation.x = +90°: (r cos θ, 0, r sin θ) → φ = π/2 − θ; kesitte φ ∈ [π/2, 2π] ⇔ θ ∈ [−3π/2, 0] */
  const tb = new THREE.Mesh(new THREE.RingGeometry(0.0, T.rTaban, 96, 1, kesit ? -1.5 * Math.PI : 0, kesit ? KESIT.aci : Math.PI * 2), tabanMalz);
  tb.rotation.x = Math.PI / 2; tb.position.y = -T.Lkes - 0.001;
  donanim.add(tb);
  const delik = new THREE.CircleGeometry(0.009, 12); delik.rotateX(Math.PI / 2);
  const delikMalz = new THREE.MeshBasicMaterial({ color: new THREE.Color(1.0, 0.45, 0.12).multiplyScalar(2.2), toneMapped: false });
  for (const [r, n] of [[0.07, 10], [0.12, 18], [0.17, 26], [0.215, 34]]) donanim.add(daireDizisi(THREE, delik, delikMalz, { n, r, y: -T.Lkes - 0.003, kesit, faz: r * 7 }));

  /* hücre halkası */
  const bogazMalz = new THREE.MeshBasicMaterial({ color: new THREE.Color(1, 0.75, 0.45).multiplyScalar(4), toneMapped: false });
  const mats = [];
  for (let i = 0; i < nH; i++) { const phi = (i + 0.5) / nH * Math.PI * 2; if (kesikMi(phi, kesit)) continue; mats.push(hucreMatrisi(THREE, [rcik * Math.sin(phi), ycik, rcik * Math.cos(phi)], egim, phi)); }
  const ht = hucreTakimi(THREE, M, mats, { a, b, boy: 1, bogazMalz }); donanim.add(ht.grup);
  /* hücre üst noktası (dünya): manifold besleme ağızları buradan */
  const ust = (h) => [rcik + Math.sin(egim) * h, ycik + Math.cos(egim) * h];
  const [rU, yU] = ust(0.36);
  /* üst tabla (itki tablası) + dış kaporta halkası */
  const tabY = yU + 0.07;
  donanim.add(donel(THREE, [[0.06, Hc.r - 0.01], [tabY - 0.03, rU - 0.06], [tabY, rU - 0.04], [tabY + 0.02, rU - 0.04], [tabY + 0.04, 0.12]], M.titanyum, { kesit }));
  donanim.add(bant(THREE, { r: rU - 0.04, y: tabY + 0.01, h: 0.03, t: 0.01, malz: M.aluminyum, kesit }));
  donanim.add(civataHalkasi(THREE, { r: rU - 0.08, y: tabY + 0.02, n: 48, boyut: 0.007, malz: M.paslanmaz, kesit }));
  donanim.add(kaynak(THREE, { r: Hc.r - 0.006, y: 0.05, kalin: 0.004, malz: M.bakir, kesit }));
  /* iki besleme manifoldu: LH₂ (dış, alçak) ve LOX (iç, yüksek) + hücre başına esnek ağız */
  const [rM1, yM1] = [rU + 0.02, yU + 0.02], [rM2, yM2] = [rU - 0.12, tabY + 0.08];
  donanim.add(manifold(THREE, { R: rM1, r: 0.03, y: yM1, malz: M.paslanmaz, kesit }));
  donanim.add(manifold(THREE, { R: rM2, r: 0.026, y: yM2, malz: M.inconel, kesit }));
  const agiz1 = boruGeo(THREE, [rM1 - 0.01, yM1 - 0.02], [rU - 0.01, yU - 0.005], 0.009);
  const agiz2 = boruGeo(THREE, [rM2, yM2 - 0.02], [rU - 0.035, yU + 0.01], 0.008);
  donanim.add(daireDizisi(THREE, agiz1, M.paslanmaz, { n: nH, r: 0, kesit, faz: 0.5 / nH * Math.PI * 2, yonlu: true }));
  donanim.add(daireDizisi(THREE, agiz2, M.inconel, { n: nH, r: 0, kesit, faz: 0.5 / nH * Math.PI * 2, yonlu: true }));

  /* itki yapısı: 8 dikme tabladan gimbal bloğuna */
  const yG = tabY + 0.62, yap = new THREE.Group();
  for (let i = 0; i < 8; i++) {
    const phi = (i + 0.5) / 8 * Math.PI * 2; if (kesikMi(phi, kesit)) continue;
    const r0 = rM2 - 0.08;
    yap.add(dikme(THREE, [r0 * Math.sin(phi), tabY + 0.05, r0 * Math.cos(phi)], [0.13 * Math.sin(phi + 0.35), yG - 0.06, 0.13 * Math.cos(phi + 0.35)], 0.016, M.aluminyum, M.titanyum));
  }
  yap.add(donel(THREE, [[yG - 0.08, 0.0], [yG - 0.08, 0.16], [yG - 0.04, 0.17], [yG + 0.02, 0.12], [yG + 0.06, 0.07], [yG + 0.1, 0.0]], M.titanyum));
  const gimbal = new THREE.Mesh(new THREE.SphereGeometry(0.07, 32, 16), M.paslanmaz); gimbal.position.y = yG + 0.12; yap.add(gimbal);
  for (const s of [-1, 1]) { const kul = new THREE.Mesh(new THREE.BoxGeometry(0.04, 0.12, 0.1), M.titanyum); kul.position.set(s * 0.085, yG + 0.12, 0); yap.add(kul); }
  donanim.add(yap);

  /* güç başı: parça kütüphanesi (tek motorlu sahne) ya da yer tutucu (karşılaştırma) */
  const y0 = tabY + 0.04;
  let besleme;
  if (parca) {
    /* pompalar ve GG tabla dış halkasında, dikme ayakları (22,5° + k·45°) arasında: φ = 90°, 270°, 0° */
    const kutup = (r, phi, y) => [r * Math.sin(phi), y - y0, r * Math.cos(phi)], P2 = Math.PI / 2, s = 1.5, yT = 0.08;
    besleme = gucBasiTepe(THREE, M, { kesit, s, rP: 0.5, yTaban: yT, phiO: P2, phiY: -P2, phiG: 0, cikis: 'teget', hedef: {
      lox: [{ p: kutup(rM2, P2 - 0.42, yM2 + 0.026), d: [0, 1, 0] }],
      yak: [{ p: kutup(rM1, -P2 - 0.42, yM1 + 0.03), d: [0, 1, 0], ara: [kutup(rM1 + 0.07, -P2 - 0.36, y0 + 0.06)] }],
      ggOks: [kutup(0.56, P2 * 0.5, y0 + 0.2)], ggYak: [kutup(0.56, -P2 * 0.5, y0 + 0.2)],
      ggTurO: [kutup(0.42, P2 * 0.55, y0 + 0.06)], ggTurY: [kutup(0.42, -P2 * 0.55, y0 + 0.06)],
      /* türbin egzozu → tıkaç içindeki kanal (taban kanaması); kanal üstü y = 0,4 */
      egzoz: [{ p: kutup(0.03, P2, 0.4), d: [0, 1, 0], ara: [kutup(0.26, P2 + 0.1, y0 + 0.045)] }, { p: kutup(0.03, -P2, 0.4), d: [0, 1, 0], ara: [kutup(0.26, -P2 + 0.1, y0 + 0.045)] }],
      ust: 0 } });
  } else {
    besleme = gucBasi(THREE, M, { olcek: 1, kesit });
    donanim.add(orguluHat(THREE, [[-0.38, tabY + 0.14, 0.05], [-0.5, tabY + 0.12, 0.2], [-rM1 * 0.7, yM1 + 0.05, rM1 * 0.7]], 0.022, M.paslanmaz, M.paslanmaz));
    donanim.add(korukluHat(THREE, [[0.36, tabY + 0.14, -0.05], [0.42, tabY + 0.13, -0.25], [rM2 * 0.55, yM2 + 0.03, -rM2 * 0.8]], 0.02, M.inconel));
    donanim.add(korukluHat(THREE, [[0, tabY + 0.1, 0.2], [0, tabY + 0.12, 0.05], [0, tabY + 0.05, 0], [0, 0.4, 0]], 0.04, M.inconel, { genlik: 0.1 }));
  }
  besleme.position.y = y0; donanim.add(besleme);

  /* sıcak gaz ışıkları */
  const isik1 = sicakIsik(THREE, { renk: 0xff9a50, guc: 3, mesafe: 2.2, kaynak: 'sıcak gaz ışıması: hücre çıkışları ve tıkaç yüzeyi' }); isik1.position.set(0.62 * Math.sin(0.9), -0.12, 0.62 * Math.cos(0.9)); grup.add(isik1);
  const isik2 = sicakIsik(THREE, { renk: 0xffb070, guc: 4, mesafe: 3, kaynak: 'plüm ışıması: taban altı' }); isik2.position.set(0, -T.Lkes - 0.5, 0); grup.add(isik2);

  /* akış ışıması */
  const plum = halkaPlumKur(THREE, { L: 6, R: 1.7, ref: re, yakit: 'metalox', parlak: 0.9, adim }); grup.add(plum.mesh);

  etiketler.push({ k: 'hucre', ad: 'Hücre halkası', alt: `${nH} itki hücresi · hücre içi ε = ${MD.ondalik(T.epsHucre, 1)} · akış içe ${Math.round(egim / D2R)}°`, p: () => yan(THREE, rcik + 0.06, ycik + 0.1) });
  etiketler.push({ k: 'tikac', ad: 'Kesik tıkaç', alt: `tam boyun %${Math.round(MD.KESIK * 100)}'i · soğutma tüplü cidar`, p: () => yan(THREE, MD.konturR(T.ic, 0.25), -0.25) });
  etiketler.push({ k: 'taban', ad: 'Taban kanaması', alt: 'türbin egzozu tabandan üflenir', p: () => yan(THREE, T.rTaban * 0.6, -T.Lkes - 0.004) });
  etiketler.push({ k: 'sinir', ad: 'Dış serbest sınır', alt: () => sinirYazi, p: () => sinirP });
  if (parca) {
    etiketler.push({ k: 'tp', ad: 'Turbopompa · LOX', alt: 'iki turbopompa · mil dönüşü yavaşlatıldı', p: () => parcaNoktasi(THREE, besleme, 'tpO', 0.09) });
    etiketler.push({ k: 'gg', ad: 'Gaz jeneratörü', alt: 'iki türbini sürer · egzoz tabandan', p: () => parcaNoktasi(THREE, besleme, 'gg', 0.03) });
    etiketler.push({ k: 'mfv', ad: 'Ana yakıt vanası', alt: 'pnömatik küresel vana · açık', p: () => parcaNoktasi(THREE, besleme, 'mfv', 0.04) });
  } else {
    etiketler.push({ k: 'yapi', ad: 'İtki yapısı ve gimbal', alt: '8 dikme · küresel yatak', p: () => new THREE.Vector3(0.0, yG + 0.12, 0.07) });
    etiketler.push({ k: 'besleme', ad: 'Turbopompalar', alt: 'basitleştirilmiş güç başı', p: () => new THREE.Vector3(0.2, tabY + 0.3, -0.05) });
  }

  let sinirYazi = '', sinirP = new THREE.Vector3(re, -0.4, 0);
  const span = T.Ltam;
  function guncelle({ oz, t, k, azHareket }) {
    if (parca) besleme.userData.ayarla({ t, k, azHareket });
    const S = oz.sinir, egri = MD.sinirEgrisi(T, S, 24, 2.6);
    const dis = ornekle(egri, span);
    const icx = [[0, Hc.r], [Hc.x, Hc.r], ...T.ic, [T.Lkes + 1e-4, T.rTaban], [T.Lkes + 1.1 * T.rTaban, T.rTaban * 0.35], [T.Lkes + 2.2 * T.rTaban, 0], [span, 0]];
    const ic = ornekle(icx, span);
    const peT = MD.basincOrani(T.Me, MD.G) * oz.pc, oran = oz.pa > 0 ? peT / oz.pa : Infinity;
    const elmas = S.tur === 'vakum' ? 0 : S.tur === 'az' ? Math.min(0.9, Math.log(oran) / 1.6) : 0.22;
    const Lc = MD.hucreBoyu(Number.isFinite(S.Ma) ? Math.max(1.05, S.Ma) : T.Me, Math.min(0.99, oz.pa / oz.pc), Math.max(0.1, S.rSon * 0.6));
    plum.guncelle({ ic, dis, span, A0: re * re - Hc.r * Hc.r, elmas, Lc: Math.max(0.35, Math.min(2.5, Lc)), yayil: S.tur === 'vakum' ? 0.35 : 0.035, taban: 0.6, icKat: 0.9, zaman: t, gaz: k });
    const kk = 0.6 + 0.4 * k;
    bogazMalz.color.setRGB(1, 0.72, 0.42).multiplyScalar(4 * kk);
    tabanMalz.emissiveIntensity = 0.25 * kk;
    isik1.intensity = 6 * kk; isik2.intensity = 10 * kk;
    isil.u.uIsGuc.value = kk;
    const j = Math.floor(egri.length * 0.42), q = egri[j];
    sinirP = new THREE.Vector3(Math.min(q[1], 1.4) * 0.92, -q[0], 0);
    const aci = S.aci / D2R;
    sinirYazi = `ilk açı ${aci >= 0 ? '+' : '−'}${MD.ondalik(Math.abs(aci), 1)}° (${aci < 0 ? 'içe, tıkaca yaslanır' : 'dışa açılır'})`;
  }
  return { grup, donanim, besleme, guncelle, etiketler, kamera: { yon: [1.0, 0.04, 1.15], hedefY: 0.05 }, plumUzunluk: 1.2 };
}

/** İki (r, y) noktası arasında φ = 0 düzleminde boru geometrisi (daireDizisi ile döndürülür). */
function boruGeo(THREE, [r0, y0], [r1, y1], rb) {
  const A = new THREE.Vector3(0, y0, r0), B = new THREE.Vector3(0, y1, r1), d = B.clone().sub(A);
  const g = new THREE.CylinderGeometry(rb, rb, d.length(), 10);
  g.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), d.clone().normalize()));
  g.translate(A.x + d.x / 2, A.y + d.y / 2, A.z + d.z / 2);
  return g;
}

/* ═════════════ DOĞRUSAL AEROSPIKE (XRS-2200 sınıfı) ═════════════ */
export function kurDogrusal(THREE, M, { kesit = false, adim = 48, parca = true } = {}) {
  const T = MD.dogrusal(), ye = T.re, W = 1.3, grup = new THREE.Group(), donanim = new THREE.Group(); grup.add(donanim);
  const etiketler = [], Hc = T.hucre, egim = MD.HUCRE_ACI.dogrusal, nS = 10;
  const z0 = -W / 2, z1 = kesit ? 0 : W / 2;
  /* rampa yüzleri: profil × z ızgarası (uv: u = z, v = profil) — soğutma tüpleri akış yönünde */
  const prof = [[-0.06, Hc.r - 0.004], [Hc.x, Hc.r], ...T.ic];   // [x, y]
  const tup = tupluMalz(THREE, M.bakir, { n: Math.round(W * 70 * (z1 - z0) / W), guc: 0.85 });
  tup.normalMap.repeat.set(Math.round(70 * (z1 - z0)), 1);
  const isil = isilMalz(THREE, tup, [[-T.Lkes, 620], [-0.2, 700], [-Hc.x, 790], [0.06, 760]]);
  const rampa = (s) => {
    const p = [], uv = [], idx = [], nz = 24;
    prof.forEach(([x, y], i) => { for (let j = 0; j <= nz; j++) { const z = z0 + (z1 - z0) * j / nz; p.push(s * y, -x, z); uv.push(j / nz, i / (prof.length - 1)); } });
    for (let i = 0; i < prof.length - 1; i++) for (let j = 0; j < nz; j++) { const a = i * (nz + 1) + j, b = a + nz + 1; if (s > 0) idx.push(a, b, a + 1, a + 1, b, b + 1); else idx.push(a, a + 1, b, a + 1, b + 1, b); }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(p, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(idx); g.computeVertexNormals();
    const m = new THREE.Mesh(g, isil.malz); m.castShadow = true; m.receiveShadow = true; return m;
  };
  donanim.add(rampa(1), rampa(-1));
  /* kesit şekli (rampa cidarı + iç boşluk) */
  const sekil = (dolu) => {
    const sh = new THREE.Shape(); sh.moveTo(prof[0][1], -prof[0][0]); for (const [x, y] of prof) sh.lineTo(y, -x);
    for (let i = prof.length - 1; i >= 0; i--) sh.lineTo(-prof[i][1], -prof[i][0]); sh.closePath();
    if (!dolu) { const o = otele(prof.map(([x, y]) => [-x, y]), -0.02); const h = new THREE.Path(); h.moveTo(o[0][1], o[0][0]); for (const [yy, r] of o) h.lineTo(r, yy); for (let i = o.length - 1; i >= 0; i--) h.lineTo(-o[i][1], o[i][0]); h.closePath(); sh.holes.push(h); }
    return sh;
  };
  /* yan plakalar: kesit şeklinden biraz büyük, kalın; takviye kaburgaları ve cıvata sırası */
  const yanPlaka = (z, s) => {
    const sh = new THREE.Shape(), pad = 0.035; sh.moveTo(prof[0][1] + pad, -prof[0][0] + 0.05);
    for (const [x, y] of prof) sh.lineTo(y + pad, -x); sh.lineTo(prof.at(-1)[1] + pad, -prof.at(-1)[0] - pad);
    sh.lineTo(-prof.at(-1)[1] - pad, -prof.at(-1)[0] - pad); for (let i = prof.length - 1; i >= 0; i--) sh.lineTo(-prof[i][1] - pad, -prof[i][0]); sh.lineTo(-prof[0][1] - pad, -prof[0][0] + 0.05); sh.closePath();
    const g = new THREE.ExtrudeGeometry(sh, { depth: 0.03, bevelEnabled: true, bevelThickness: 0.004, bevelSize: 0.004, bevelSegments: 2 });
    const m = new THREE.Mesh(g, M.inconel); m.position.z = s > 0 ? z : z - 0.03; m.castShadow = true; m.receiveShadow = true; donanim.add(m);
    for (let i = 0; i < 4; i++) { const yy = -0.04 - i * (T.Lkes - 0.06) / 3; const w = 2 * (MD.konturR(T.ic, -yy) + pad) * 0.92; const kb = new THREE.Mesh(new THREE.BoxGeometry(w, 0.012, 0.02), M.inconel); kb.position.set(0, yy, s > 0 ? z + 0.04 : z - 0.04); donanim.add(kb); }
  };
  yanPlaka(z0, -1); if (!kesit) yanPlaka(z1, 1);
  if (kesit) { const k = new THREE.Mesh(new THREE.ShapeGeometry(sekil(false)), M.kesit); k.position.z = z1; donanim.add(k); }
  /* taban plakası + kanama yarıkları */
  const tabanMalz = M.inconel.clone(); tabanMalz.emissive.set(0xff6a20); tabanMalz.emissiveIntensity = 0;
  const tb = new THREE.Mesh(new THREE.PlaneGeometry(2 * T.rTaban, z1 - z0), tabanMalz); tb.rotation.x = Math.PI / 2; tb.position.set(0, -T.Lkes - 0.001, (z0 + z1) / 2); donanim.add(tb);
  const yarikMalz = new THREE.MeshBasicMaterial({ color: new THREE.Color(1, 0.45, 0.12).multiplyScalar(2.2), toneMapped: false });
  const yarik = new THREE.PlaneGeometry(0.012, 0.07); yarik.rotateX(Math.PI / 2);
  for (const xx of [-0.08, 0, 0.08]) for (let i = 0; i < 14; i++) { const zz = z0 + 0.06 + i * (W - 0.12) / 13; if (zz > z1 - 0.03) continue; const m = new THREE.Mesh(yarik, yarikMalz); m.position.set(xx, -T.Lkes - 0.003, zz); donanim.add(m); }

  /* hücre sıraları: her rampanın üst kenarında nS hücre, akış merkez çizgisine doğru 30° */
  const ycik = -0.5 * Hc.x, xcik = 0.5 * (ye + Hc.r), a = W / nS * 0.49, b = 0.5 * Math.hypot(Hc.x, ye - Hc.r) * 1.02;
  const bogaz = [1, -1].map(() => new THREE.MeshBasicMaterial({ color: new THREE.Color(1, 0.75, 0.45).multiplyScalar(4), toneMapped: false }));
  const takimlar = [];
  for (const [si, s] of [[0, 1], [1, -1]]) {
    const mats = [];
    for (let i = 0; i < nS; i++) { const z = z0 + (i + 0.5) * W / nS; if (z > z1) continue; mats.push(hucreMatrisi(THREE, [s * xcik, ycik, z], egim, s * Math.PI / 2)); }
    const ht = hucreTakimi(THREE, M, mats, { a, b, boy: 1.15, bogazMalz: bogaz[si] }); donanim.add(ht.grup); takimlar.push(ht);
  }
  /* manifold kirişleri (her yanda iki uzun boru: LH₂ ve LOX) + hücre ağızları */
  const hUst = 0.36 * 1.15, xU = xcik + Math.sin(egim) * hUst, yU = ycik + Math.cos(egim) * hUst;
  for (const s of [1, -1]) {
    donanim.add(boru(THREE, [s * (xU + 0.05), yU + 0.02, z0 - 0.06], [s * (xU + 0.05), yU + 0.02, z1 + (kesit ? 0 : 0.06)], 0.034, M.paslanmaz));
    donanim.add(boru(THREE, [s * (xU - 0.07), yU + 0.1, z0 - 0.06], [s * (xU - 0.07), yU + 0.1, z1 + (kesit ? 0 : 0.06)], 0.028, M.inconel));
    for (let i = 0; i < nS; i++) {
      const z = z0 + (i + 0.5) * W / nS; if (z > z1) continue;
      donanim.add(boru(THREE, [s * (xU + 0.05), yU + 0.0, z], [s * (xU + 0.005), yU - 0.01, z], 0.01, M.paslanmaz));
      donanim.add(boru(THREE, [s * (xU - 0.07), yU + 0.08, z], [s * (xU - 0.02), yU + 0.02, z], 0.009, M.inconel));
    }
  }
  /* itki kirişi: iki rampanın üstünü bağlayan kutu kiriş + gimbal kulesi */
  const kirY = yU + 0.2;
  const kir = new THREE.Mesh(new THREE.BoxGeometry(2 * xU + 0.1, 0.07, z1 - z0 + 0.05), M.titanyum); kir.position.set(0, kirY, (z0 + z1) / 2); kir.castShadow = true; donanim.add(kir);
  for (const zz of [z0 + 0.1, (z0 + z1) / 2, z1 - 0.1]) { const n = new THREE.Mesh(new THREE.BoxGeometry(2 * xU + 0.12, 0.012, 0.03), M.titanyum); n.position.set(0, kirY + 0.04, zz); donanim.add(n); }
  for (const s of [1, -1]) for (const zz of [z0 + 0.12, z1 - 0.12]) if (!(kesit && zz > 0)) donanim.add(dikme(THREE, [s * (xU - 0.02), kirY + 0.04, zz], [s * 0.08, kirY + 0.5, zz * 0.25], 0.017, M.aluminyum, M.titanyum));
  const gim = new THREE.Mesh(new THREE.SphereGeometry(0.065, 32, 16), M.paslanmaz); gim.position.set(0, kirY + 0.56, 0); donanim.add(gim);
  /* güç başı (kirişin üstünde; her rampanın ayrı GG'si yerine tek güç başı — gösterim) */
  const koken = new THREE.Vector3(0, kirY + 0.035, -0.1);
  let besleme;
  if (parca) {
    const yerel = (x, y, z) => [x - koken.x, y - koken.y, z - koken.z], zU = z0 - 0.06, P2 = Math.PI / 2;
    /* LOX: iki rampanın LOX manifoldu arka uçlarına (z0 − 0,06), kirişin arka kenarının üstünden; çapraz dal pompaların arkasından.
       LH₂: LH₂ manifoldlarının üstüne, kirişin yan kenarlarından iner. */
    const lox = (x, sx) => ({ p: yerel(x, yU + 0.1, zU), d: [0, 0, -1], ara: [...(sx ? [yerel(sx * 0.3, koken.y + 0.17, -0.42), yerel(-sx * 0.3, koken.y + 0.17, -0.42)] : []), yerel(x, koken.y + 0.06, zU - 0.06)] });
    const lh2 = (x, sx) => ({ p: yerel(x, yU + 0.02 + 0.034, koken.z), d: [0, 1, 0], ara: [...(sx ? [yerel(sx * 0.3, koken.y + 0.2, -0.36), yerel(-sx * 0.3, koken.y + 0.2, -0.36)] : []), yerel(x * 1.1, koken.y + 0.06, koken.z)] });
    besleme = gucBasiTepe(THREE, M, { kesit, s: 1.4, rP: 0.28, yTaban: 0.0, phiO: P2, phiY: -P2, phiG: Math.PI, rG: 0.26, cikis: 'dis', hedef: {
      lox: [lox(xU - 0.07, 0), lox(-(xU - 0.07), 1)],
      yak: [lh2(-(xU + 0.05), 0), lh2(xU + 0.05, -1)],
      /* türbin egzozu → kirişin ortasından rampalar arasındaki taban kanaması kanalına */
      egzoz: [{ p: yerel(0.03, koken.y, 0), d: [0, 1, 0], ara: [yerel(0.14, koken.y + 0.05, -0.02)] }, { p: yerel(-0.03, koken.y, 0), d: [0, 1, 0], ara: [yerel(-0.14, koken.y + 0.05, -0.02)] }],
      ust: 0 } });
  } else {
    besleme = gucBasi(THREE, M, { olcek: 1.1, kesit });
    for (const s of [1, -1]) donanim.add(orguluHat(THREE, [[s * 0.22, kirY + 0.15, -0.32], [s * 0.4, kirY + 0.18, -0.45], [s * (xU + 0.05), yU + 0.06, z0 - 0.06]], 0.022, M.paslanmaz, M.paslanmaz));
  }
  besleme.position.copy(koken); donanim.add(besleme);

  const isik1 = sicakIsik(THREE, { renk: 0xff9a50, guc: 3, mesafe: 2.2, kaynak: 'sıcak gaz ışıması: hücre sırası ve rampa yüzü' }); isik1.position.set(0, -0.15, 0.2); grup.add(isik1);
  const isik2 = sicakIsik(THREE, { renk: 0xffb070, guc: 4, mesafe: 3, kaynak: 'plüm ışıması: taban altı' }); isik2.position.set(0, -T.Lkes - 0.5, 0); grup.add(isik2);
  const plum = halkaPlumKur(THREE, { L: 5.5, R: 1.6, ref: ye, planar: true, W: (z1 - z0) / 2, yakit: 'hidrolox', parlak: 0.8, adim }); plum.mesh.position.z = (z0 + z1) / 2; grup.add(plum.mesh);

  let kisma = { sol: 1, sag: 1 }, sinirYazi = '', sinirP = new THREE.Vector3(ye, -0.4, 0);
  const d = 0.5 * (xcik + T.rTaban);   // rampa itki merkezinin eksenden uzaklığı (gösterim, geometriden)
  etiketler.push({ k: 'hucre', ad: 'Hücre sıraları', alt: `2 × ${nS} hücre · akış içe ${Math.round(egim / D2R)}°`, p: () => new THREE.Vector3(xcik, ycik + 0.1, z1 - 0.1) });
  etiketler.push({ k: 'rampa', ad: 'Rampa (doğrusal tıkaç)', alt: `ε = ${T.eps} (XRS-2200 kaynaklı) · kesik %${Math.round(MD.KESIK * 100)}`, p: () => new THREE.Vector3(MD.konturR(T.ic, 0.28), -0.28, z1 * 0.6) });
  etiketler.push({ k: 'yan', ad: 'Yan plakalar', alt: 'akışı iki uçta sınırlar', p: () => new THREE.Vector3(0, -0.15, z0 - 0.03) });
  etiketler.push({ k: 'kisma', ad: 'Ayrımlı kısma', alt: () => `sol %${Math.round(kisma.sol * 100)} · sağ %${Math.round(kisma.sag * 100)}`, p: () => new THREE.Vector3(-xU, yU + 0.1, z1) });
  etiketler.push({ k: 'sinir', ad: 'Dış serbest sınır', alt: () => sinirYazi, p: () => sinirP });
  if (parca) {
    etiketler.push({ k: 'tp', ad: 'Turbopompa · LOX', alt: 'iki turbopompa · mil dönüşü yavaşlatıldı', p: () => parcaNoktasi(THREE, besleme, 'tpO', 0.09) });
    etiketler.push({ k: 'gg', ad: 'Gaz jeneratörü', alt: 'iki türbini sürer · egzoz tabana', p: () => parcaNoktasi(THREE, besleme, 'gg', 0.03) });
  }

  const span = T.Ltam;
  function guncelle({ oz, t, k, azHareket }) {
    if (parca) besleme.userData.ayarla({ t, k, azHareket });
    const S = oz.sinir, egri = MD.sinirEgrisi(T, S, 24, 2.6);
    const dis = ornekle(egri, span);
    const ic = ornekle([[0, Hc.r], [Hc.x, Hc.r], ...T.ic, [T.Lkes + 1e-4, T.rTaban], [T.Lkes + 1.2 * T.rTaban, T.rTaban * 0.3], [T.Lkes + 2.4 * T.rTaban, 0], [span, 0]], span);
    kisma = MD.ayrimliKisma(azHareket ? 1.5 : t, { k, d });
    const peT = MD.basincOrani(T.Me, MD.G) * oz.pc, oran = oz.pa > 0 ? peT / oz.pa : Infinity;
    const elmas = S.tur === 'vakum' ? 0 : S.tur === 'az' ? Math.min(0.9, Math.log(oran) / 1.6) : 0.2;
    plum.guncelle({ ic, dis, span, A0: ye - Hc.r, elmas, Lc: Math.max(0.3, ye * 2.2), yayil: S.tur === 'vakum' ? 0.32 : 0.03, taban: 0.6, icKat: 0.9, zaman: t, gaz: 1, solSag: [kisma.sol, kisma.sag] });
    bogaz[0].color.setRGB(1, 0.72, 0.42).multiplyScalar(4 * kisma.sag); bogaz[1].color.setRGB(1, 0.72, 0.42).multiplyScalar(4 * kisma.sol);
    tabanMalz.emissiveIntensity = 0.25 * (0.6 + 0.4 * k); isil.u.uIsGuc.value = 0.6 + 0.4 * k;
    isik1.intensity = 6 * (0.6 + 0.4 * k); isik2.intensity = 10 * (0.6 + 0.4 * k);
    const q = egri[Math.floor(egri.length * 0.4)]; sinirP = new THREE.Vector3(Math.min(q[1], 1.2) * 0.95, -q[0], z1 * 0.5);
    const aci = S.aci / D2R; sinirYazi = `ilk açı ${aci >= 0 ? '+' : '−'}${MD.ondalik(Math.abs(aci), 1)}° (${aci < 0 ? 'içe' : 'dışa'})`;
  }
  return { grup, donanim, besleme, guncelle, etiketler, kamera: { yon: [1.0, -0.02, 0.62], hedefY: 0.05 }, kisma: () => kisma, momentKolu: d };
}
