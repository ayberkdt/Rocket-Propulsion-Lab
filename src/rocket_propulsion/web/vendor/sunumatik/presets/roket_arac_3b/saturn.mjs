/* saturn.mjs — SATURN V (Apollo 11) 3B modeli: S-IC, S-II, S-IVB, IU, SLA, SM, CM (BPC altında), LES; kesit modeli.
 *
 * Boylar arac-veri.mjs SATURN.yigin'den (kaynaklı); bölüm oranları, kaporta/kanat biçimi, desen yerleşimi GÖSTERİMDİR.
 * Boya: beyaz gövde + siyah-beyaz yuvarlanma deseni (itki yapısı, ara tank, ön etek damalı; yakıt tankında dört siyah şerit).
 * Logo, bayrak, kurum yazısı YOK; yalnız kademe adı ("S-IC") gibi genel işaretler.
 * Motor bağlantı grupları (ayrıntılı motor takılacak yer):
 *   'itki:S-IC'  y = 5,8 (gimbal düzlemi), F-1 × 5 (merkez + 45° köşegenlerde R = 3,9), ölçek 1
 *   'itki:S-II'  y = 46,0, J-2 × 5 (R = 2,6), ölçek 1          'itki:S-IVB'  y = 70,6, J-2 × 1, ölçek 1 */
import { SATURN as S, yiginKonumlari, motorKonumlari } from './arac-veri.mjs';
import { boyaDokusu, boyaliMalz, kabuk, kubbe, donel, ornekci, cubukKafes, tankProfil, sivi } from './parca.mjs';
import { kalinDuvarDonel } from '../roket_3b_ortak/malzeme.mjs';
import { f1, j2, plumBagla, perdeKur } from './motor.mjs';
import { plumKur } from '../roket_3b_ortak/plum.mjs';

const BEYAZ = '#e9e8e3', SIYAH = '#141518';
const dama = (n, v0, v1, faz = 0) => Array.from({ length: n / 2 }, (_, i) => ({ u0: (2 * i + faz) / n, u1: (2 * i + 1 + faz) / n, v0, v1, renk: SIYAH }));

export function saturnKur(THREE, M, MM) {
  const Y = Object.fromEntries(yiginKonumlari(S).map(p => [p.id, p]));
  const R = S.cap.v / 2, R4 = 6.6 / 2, Rc = S.cm.cap.v / 2;
  const B = S.bolumler;
  const kok = new THREE.Group(); kok.name = 'arac:Saturn V';
  const sic = new THREE.Group(); sic.name = 'kademe:S-IC';
  const etek = new THREE.Group(); etek.name = 'ara kademe:S-IC/S-II';
  const ust = new THREE.Group(); ust.name = 'yığın:S-II ve üstü';
  const kule = new THREE.Group(); kule.name = 'LES';
  const sicP = new THREE.Group(); sicP.name = 'eksen:S-IC'; sicP.position.y = 21; sic.position.y = -21; sicP.add(sic);
  const kuleP = new THREE.Group(); kuleP.name = 'eksen:LES'; kok.add(sicP, etek, ust); ust.add(kuleP); kuleP.add(kule);
  /* cıvata ve kiriş örnekleri ayrılan her parça için ayrı InstancedMesh (S-IC, ara kademe eteği, üst yığın): ayrılmada birlikte gitsinler */
  const civataGeo = new THREE.CylinderGeometry(0.035, 0.035, 0.05, 6);
  const civata = ornekci(THREE, civataGeo, M.paslanmaz), civataE = ornekci(THREE, civataGeo, M.paslanmaz), civataU = ornekci(THREE, civataGeo, M.paslanmaz);
  const kirisGeo = new THREE.BoxGeometry(1, 1, 1), kirisM = boyaliMalz(THREE, M.beyazBoya, boyaDokusu(THREE, { en: 64, boy: 256, taban: BEYAZ, kir: 0.4, tohum: 4 }));
  const kiris = ornekci(THREE, kirisGeo, kirisM), kirisE = ornekci(THREE, kirisGeo, kirisM);
  const tank = (y0, y1, r) => ({ y0, y1, r });
  const buzlu = [];                                     // [malz, temizMap, buzluMap]
  const bolum = (grup, { r0, r1 = r0, y0, y1, desen = [], cizgi = {}, kir = 0.3, buz = 0, oluk = null, tohum = 1, yazi = [], seg = 128 }) => {
    const ops = { taban: BEYAZ, bloklar: desen, cizgiler: { renk: 'rgba(0,0,0,0.16)', ...cizgi }, kir, tohum, yazilar: yazi, percin: cizgi.percin ?? null };
    const b = boyaDokusu(THREE, ops), m = boyaliMalz(THREE, M.beyazBoya, b);
    if (buz) { const bz = boyaDokusu(THREE, { ...ops, buz }); buzlu.push([m, b, bz]); }
    const k = kabuk(THREE, { r0, r1, y0, y1, malz: m, oluk, seg }); grup.add(k); return k;
  };

  /* ═══ S-IC ═══ */
  const [it0, it1] = B.itkiYapisi.v, [yt0, yt1] = B.yakitTanki.v, [at0, at1] = B.araTank.v, [lt0, lt1] = B.loxTanki.v, [oe0, oe1] = B.onEtek.v;
  bolum(sic, { r0: R, y0: it0, y1: it1, desen: dama(8, 0, 1, 0), cizgi: { yatay: [0.5], dikey: 32 }, oluk: { n: 144, derin: 0.035 }, kir: 0.6, tohum: 2 });
  bolum(sic, { r0: R, y0: yt0, y1: yt1, desen: [0, 1, 2, 3].map(i => ({ u0: i / 4 + 0.105, u1: i / 4 + 0.145, v0: 0, v1: 1, renk: SIYAH })), cizgi: { yatay: [0.33, 0.66], dikey: 8, percin: { satirlar: [0.33, 0.66], n: 400 } }, kir: 0.35, tohum: 3, yazi: [{ metin: 'S-IC', u: 0.5, v: 0.45, boy: 110, don: true }] });
  bolum(sic, { r0: R, y0: at0, y1: at1, desen: dama(8, 0, 1, 1), cizgi: { yatay: [] }, oluk: { n: 216, derin: 0.05 }, kir: 0.25, tohum: 4 });
  bolum(sic, { r0: R, y0: lt0, y1: lt1, cizgi: { yatay: [0.25, 0.5, 0.75], dikey: 8, percin: { satirlar: [0.25, 0.5, 0.75], n: 400 } }, kir: 0.2, buz: 0.8, tohum: 5 });
  bolum(sic, { r0: R, y0: oe0, y1: oe1, desen: dama(8, 0, 1, 0), oluk: { n: 216, derin: 0.05 }, kir: 0.2, tohum: 6 });
  for (const y of [it1, yt1, at1, lt1]) civata.halka(R + 0.02, y, 320);
  /* taban ısı kalkanı */
  const kalkan = new THREE.Mesh(new THREE.CircleGeometry(R, 96), new THREE.MeshStandardMaterial({ color: 0x1c1b1a, roughness: 0.9, metalness: 0.1 }));
  kalkan.rotation.x = Math.PI / 2; kalkan.position.y = it0; sic.add(kalkan);
  /* kablo tünelleri (0° ve 180°), göbek plakaları */
  const tunelM = boyaliMalz(THREE, M.beyazBoya, boyaDokusu(THREE, { en: 64, boy: 512, taban: BEYAZ, kir: 0.5, cizgiler: { yatay: Array.from({ length: 20 }, (_, i) => i / 20) }, tohum: 9 }));
  for (const f of [0, Math.PI]) {
    const t = new THREE.Mesh(new THREE.CylinderGeometry(0.32, 0.32, oe0 - it0 - 1, 16, 1, false, -Math.PI / 2, Math.PI), tunelM);
    t.position.set(R * Math.sin(f), (it0 + oe0) / 2 + 0.5, R * Math.cos(f)); t.rotation.y = f; t.castShadow = true; sic.add(t);
  }
  for (const [y, f] of [[14, 1.6], [24.5, 1.6], [33, 1.75]]) { const p = new THREE.Mesh(new THREE.BoxGeometry(1.2, 0.9, 0.12), M.siyahBoya); p.position.set((R + 0.04) * Math.sin(f), y, (R + 0.04) * Math.cos(f)); p.rotation.y = f; sic.add(p); }
  /* dört motor kaportası (koni, dış F-1 ekseninde) + kanat + retro roketler */
  const yer = motorKonumlari({ tur: 'besli', R: S.yerlesim.sic.R, aci0: S.yerlesim.sic.aci0 });
  const kaportaM = boyaliMalz(THREE, M.beyazBoya, boyaDokusu(THREE, { en: 256, boy: 512, taban: BEYAZ, kir: 0.8, cizgiler: { yatay: [0.3, 0.6], dikey: 6 }, tohum: 12 }));
  const finM = boyaliMalz(THREE, M.beyazBoya, boyaDokusu(THREE, { en: 256, boy: 256, taban: BEYAZ, kir: 0.7, bloklar: [{ u0: 0, u1: 1, v0: 0, v1: 0.12, renk: '#2a2a2a' }], tohum: 13 }));
  const retroG = [];
  for (let i = 1; i <= 4; i++) {
    const [x, z] = yer[i], f = Math.atan2(x, z);
    const kp = donel(THREE, [[it0 - 1.6, 1.95], [it0 - 1.2, 2.0], [it0 + 1.0, 1.85], [it0 + 3.6, 1.1], [it0 + 5.8, 0.25], [it0 + 6.2, 0.01]], kaportaM, 48);
    kp.position.set(x, 0, z); sic.add(kp);
    /* kanat: kök kaporta yüzeyinde (dış yön), firar kenarı yatay */
    const fin = S.fin, sh = new THREE.Shape();
    sh.moveTo(0, 0); sh.lineTo(0, fin.kok.v); sh.lineTo(fin.aciklik.v, fin.uc.v); sh.lineTo(fin.aciklik.v, 0); sh.closePath();
    const fg = new THREE.ExtrudeGeometry(sh, { depth: 0.22, bevelEnabled: true, bevelThickness: 0.04, bevelSize: 0.04, bevelSegments: 2 }); fg.translate(0, 0, -0.11);
    const fm = new THREE.Mesh(fg, finM); fm.castShadow = true; fm.receiveShadow = true;
    const fp = new THREE.Group(); fp.add(fm); fp.position.set(x + Math.sin(f) * 1.55, it0 - 1.3, z + Math.cos(f) * 1.55); fp.rotation.y = f - Math.PI / 2; sic.add(fp);
    /* iki retro roket ağzı kaporta tepesine yakın, yukarı-dışa bakar */
    for (const s of [-1, 1]) {
      const rg = new THREE.Group(); const fa = f + s * 0.16;
      rg.position.set(x + Math.sin(fa) * 0.75, it0 + 3.3, z + Math.cos(fa) * 0.75); rg.rotation.set(0, fa, 0);
      const a = new THREE.Group(); a.rotation.x = -0.45 - Math.PI; rg.add(a);   // ağız yukarı-dışa: plüm −Y yerelinde akar
      const n = new THREE.Mesh(new THREE.CylinderGeometry(0.12, 0.2, 0.35, 14, 1, true), M.siyahBoya); n.position.y = -0.17; a.add(n);
      const c = new THREE.Object3D(); c.name = 'cikis'; c.position.y = -0.35; a.add(c);
      sic.add(rg); retroG.push(a);
    }
  }
  /* F-1 kümesi */
  const itkiSIC = new THREE.Group(); itkiSIC.name = 'itki:S-IC'; itkiSIC.position.y = S.motor['F-1'].boy.v; sic.add(itkiSIC);
  itkiSIC.userData.baglanti = { konum: [0, S.motor['F-1'].boy.v, 0], olcek: 1, not: 'F-1 gimbal düzlemi; motorlar x–z yerleşimde' };
  const F1 = yer.map(([x, z], i) => { const e = f1(THREE, MM.sic, S.motor['F-1'], { eyleyici: i > 0 }); e.position.set(x, 0, z); e.rotation.y = Math.atan2(x, z) + Math.PI; e.userData.motor.baglanti = [x, S.motor['F-1'].boy.v, z]; itkiSIC.add(e); return e; });
  /* ara tank çevresinde tank köprüsü kirişleri yok; itki yapısında iç kirişler kaporta arkasından görünmez → atlandı */

  /* ═══ S-IC/S-II ara kademesi (etek) + dört ullage motoru ═══ */
  const sii = Y['S-II'], aIk = sii.y0 + S.araKademe.sicSii.v;
  bolum(etek, { r0: R, y0: sii.y0, y1: aIk, cizgi: { yatay: [0.02, 0.98], dikey: 0 }, kir: 0.2, tohum: 21 });
  kirisE.kiris(R + 0.04, sii.y0 + 0.15, aIk - 0.15, 96, 0.09, 0.08);
  civataE.halka(R + 0.03, sii.y0 + 0.1, 320); civataE.halka(R + 0.03, aIk - 0.1, 320);
  const ullageG = [];
  for (let i = 0; i < S.ullage.v; i++) {
    const f = i * Math.PI / 2 + Math.PI / 4 + 0.2;
    const ug = new THREE.Group(); ug.position.set((R + 0.32) * Math.sin(f), sii.y0 + 2.6, (R + 0.32) * Math.cos(f)); ug.rotation.y = f;
    const gov = new THREE.Mesh(new THREE.CylinderGeometry(0.26, 0.26, 2.3, 18), M.beyazBoya); gov.castShadow = true; ug.add(gov);
    const bur = new THREE.Mesh(new THREE.ConeGeometry(0.26, 0.6, 18), M.beyazBoya); bur.position.y = 1.45; ug.add(bur);
    const a = new THREE.Group(); a.position.y = -1.15; a.rotation.z = 0; a.rotation.x = 0.35; ug.add(a);
    const nz = new THREE.Mesh(new THREE.CylinderGeometry(0.1, 0.19, 0.35, 14, 1, true), M.siyahBoya); nz.position.y = -0.17; a.add(nz);
    const c = new THREE.Object3D(); c.name = 'cikis'; c.position.y = -0.35; a.add(c); ullageG.push(a);
    etek.add(ug);
  }

  /* ═══ S-II ═══ */
  const s2etek = aIk + 1.9, s2ust = sii.y1 - 2.6;
  bolum(ust, { r0: R, y0: aIk, y1: s2etek, cizgi: { dikey: 0 }, kir: 0.2, tohum: 22 }); kiris.kiris(R + 0.04, aIk + 0.1, s2etek - 0.1, 96, 0.08, 0.07);
  bolum(ust, { r0: R, y0: s2etek, y1: s2ust, cizgi: { yatay: [0.08, 0.2, 0.32, 0.44, 0.56, 0.68, 0.8, 0.92], dikey: 12, percin: { satirlar: [0.08, 0.32, 0.56, 0.8], n: 360 } }, kir: 0.15, buz: 0.35, tohum: 23, yazi: [{ metin: 'S-II', u: 0.5, v: 0.5, boy: 90, don: true }] });
  bolum(ust, { r0: R, y0: s2ust, y1: sii.y1, oluk: { n: 216, derin: 0.045 }, kir: 0.15, tohum: 24 });
  for (const y of [s2etek, s2ust]) civataU.halka(R + 0.02, y, 320);
  const sisTunel = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.28, s2ust - s2etek, 16, 1, false, -Math.PI / 2, Math.PI), tunelM);
  sisTunel.position.set(0, (s2etek + s2ust) / 2, R); sisTunel.castShadow = true; ust.add(sisTunel);
  const itkiSII = new THREE.Group(); itkiSII.name = 'itki:S-II'; itkiSII.position.y = aIk + 0.45; ust.add(itkiSII);
  itkiSII.userData.baglanti = { konum: [0, aIk + 0.45, 0], olcek: 1 };
  const s2taban = new THREE.Mesh(new THREE.CircleGeometry(R - 0.05, 96), new THREE.MeshStandardMaterial({ color: 0x9a9c9e, roughness: 0.6, metalness: 0.6, side: THREE.DoubleSide })); s2taban.rotation.x = Math.PI / 2; s2taban.position.y = aIk + 0.5; ust.add(s2taban);
  const J2 = motorKonumlari({ tur: 'besli', R: S.yerlesim.sii.R, aci0: S.yerlesim.sii.aci0 }).map(([x, z], i) => { const e = j2(THREE, MM.sii, S.motor['J-2'], { eyleyici: i > 0 }); e.position.set(x, 0, z); e.rotation.y = Math.atan2(x, z); itkiSII.add(e); return e; });

  /* ═══ S-II/S-IVB ara kademesi (koni) ve S-IVB ═══ */
  const s4 = Y['S-IVB'], koniUst = s4.y0 + S.araKademe.siiSivb.v;
  bolum(ust, { r0: R, r1: R4, y0: s4.y0, y1: koniUst, cizgi: { yatay: [0.5], dikey: 16 }, kir: 0.2, tohum: 31 });
  const s4etek = koniUst + 1.8, s4on = s4.y1 - 1.4;
  bolum(ust, { r0: R4, y0: koniUst, y1: s4etek, desen: dama(4, 0, 1, 0), oluk: { n: 144, derin: 0.03 }, kir: 0.3, tohum: 32 });
  bolum(ust, { r0: R4, y0: s4etek, y1: s4on, cizgi: { yatay: [0.33, 0.66], dikey: 8, percin: { satirlar: [0.33, 0.66], n: 300 } }, kir: 0.12, buz: 0.4, tohum: 33, yazi: [{ metin: 'S-IVB', u: 0.5, v: 0.5, boy: 80, don: true }] });
  bolum(ust, { r0: R4, y0: s4on, y1: s4.y1, oluk: { n: 144, derin: 0.03 }, kir: 0.1, tohum: 34 });
  for (const y of [koniUst, s4etek, s4on]) civataU.halka(R4 + 0.02, y, 220);
  /* iki APS modülü (S-IVB arka eteği, karşılıklı) */
  for (const f of [Math.PI / 2, -Math.PI / 2]) {
    const ap = new THREE.Mesh(new THREE.CapsuleGeometry(0.42, 1.6, 6, 16), boyaliMalz(THREE, M.beyazBoya, boyaDokusu(THREE, { en: 128, boy: 256, taban: BEYAZ, bloklar: [{ u0: 0, u1: 0.5, v0: 0, v1: 1, renk: SIYAH }], kir: 0.3, tohum: 35 })));
    ap.scale.set(1, 1, 0.6); ap.position.set((R4 + 0.25) * Math.sin(f), koniUst + 1.4, (R4 + 0.25) * Math.cos(f)); ap.rotation.y = f; ap.castShadow = true; ust.add(ap);
  }
  const itkiSIVB = new THREE.Group(); itkiSIVB.name = 'itki:S-IVB'; itkiSIVB.position.y = koniUst + 1.2; ust.add(itkiSIVB);
  itkiSIVB.userData.baglanti = { konum: [0, koniUst + 1.2, 0], olcek: 1 };
  itkiSIVB.add(j2(THREE, MM.sivb, S.motor['J-2'], {}));

  /* ═══ IU, SLA, SM, CM/BPC, LES ═══ */
  const iu = Y.IU, sla = Y.SLA, sm = Y.SM, les = Y.LES;
  bolum(ust, { r0: R4, y0: iu.y0, y1: iu.y1, desen: [], cizgi: { yatay: [0.1, 0.9], dikey: 24 }, kir: 0.1, tohum: 41 });
  bolum(ust, { r0: R4, r1: Rc, y0: sla.y0, y1: sla.y1, cizgi: { yatay: [0.55], dikey: 4, kalin: 3, percin: { satirlar: [0.03, 0.55, 0.97], n: 260 } }, kir: 0.15, tohum: 42 });
  const smM = M.aluminyum.clone(); smM.color.set(0xd4d6d9); smM.roughness = 0.32;
  const smB = boyaDokusu(THREE, { en: 1024, boy: 512, taban: '#cfd2d6', bloklar: [0, 1, 2, 3, 4, 5].map(i => ({ u0: i / 6 + 0.02, u1: i / 6 + 0.1, v0: 0.18, v1: 0.82, renk: '#eef0f2' })), cizgiler: { yatay: [0.12, 0.88], dikey: 6 }, kir: 0.05, pur: 0.35, tohum: 43 });
  const smMesh = kabuk(THREE, { r0: Rc, y0: sm.y0, y1: sm.y1, malz: boyaliMalz(THREE, smM, smB) }); ust.add(smMesh);
  for (let i = 0; i < 4; i++) {   // RCS dörtlüleri
    const f = i * Math.PI / 2 + Math.PI / 4, q = new THREE.Group(); q.position.set((Rc + 0.15) * Math.sin(f), sm.y1 - 1.0, (Rc + 0.15) * Math.cos(f)); q.rotation.y = f;
    q.add(Object.assign(new THREE.Mesh(new THREE.BoxGeometry(0.7, 0.9, 0.3), M.beyazBoya), { castShadow: true }));
    for (const [a, b] of [[0, 1], [0, -1], [1, 0], [-1, 0]]) { const n = new THREE.Mesh(new THREE.ConeGeometry(0.06, 0.2, 10, 1, true), M.niyobyum); n.position.set(a * 0.42, b * 0.5, 0.05); n.rotation.z = a ? -a * Math.PI / 2 : (b > 0 ? 0 : Math.PI); q.add(n); }
    ust.add(q);
  }
  /* BPC: CM'yi örten beyaz koni (CM boyu, taban CSM çapı) */
  const cm = S.cm.boy.v;
  ust.add(donel(THREE, [[sm.y1, Rc + 0.02], [sm.y1 + 0.25, Rc - 0.02], [sm.y1 + cm - 0.35, 0.55], [sm.y1 + cm - 0.1, 0.42], [sm.y1 + cm, 0.38]], boyaliMalz(THREE, M.beyazBoya, boyaDokusu(THREE, { en: 512, boy: 512, taban: '#f1f0ec', cizgiler: { dikey: 16, yatay: [0.4] }, kir: 0.12, tohum: 44 })), 64));
  /* LES kulesi (titanyum kafes, kırmızı-turuncu), kaçış motoru (4 ağız), atma motoru, burun + kanardlar + Q-topu */
  const kTaban = sm.y1 + cm, kTepe = kTaban + 3.05, a0 = 0.61, a1 = 0.46, ciftler = [];
  const K4 = (a, y) => [[-a, y, -a], [a, y, -a], [a, y, a], [-a, y, a]];
  for (let k = 0; k < 4; k++) { const b0 = K4(a0, kTaban), b1 = K4(a1, kTepe), m = K4((a0 + a1) / 2, (kTaban + kTepe) / 2); ciftler.push([b0[k], b1[k]], [b0[k], m[(k + 1) % 4]], [m[(k + 1) % 4], b1[k]], [m[k], m[(k + 1) % 4]], [b1[k], b1[(k + 1) % 4]]); }
  const kuleM = new THREE.MeshStandardMaterial({ color: 0xa8341f, roughness: 0.55, metalness: 0.4 });
  kule.add(cubukKafes(THREE, ciftler, 0.045, kuleM, 8));
  const motM = boyaliMalz(THREE, M.beyazBoya, boyaDokusu(THREE, { en: 256, boy: 512, taban: '#f2f1ed', bloklar: [{ u0: 0, u1: 1, v0: 0.0, v1: 0.1, renk: SIYAH }, { u0: 0, u1: 1, v0: 0.62, v1: 0.68, renk: SIYAH }], kir: 0.15, tohum: 45 }));
  const rM = 0.33, mot0 = kTepe;
  kule.add(donel(THREE, [[mot0, 0.42], [mot0 + 0.25, rM], [mot0 + 4.0, rM], [mot0 + 4.4, 0.27], [mot0 + 5.2, 0.27], [mot0 + 5.6, 0.2], [les.y1 - 0.5, 0.12], [les.y1 - 0.12, 0.06], [les.y1 - 0.12, 0.07]], motM, 40));
  const qTop = new THREE.Mesh(new THREE.SphereGeometry(0.09, 14, 10), M.paslanmaz); qTop.position.y = les.y1 - 0.09; kule.add(qTop);
  const kacisAgiz = [];
  for (let i = 0; i < 4; i++) {
    const f = i * Math.PI / 2 + Math.PI / 4, n = new THREE.Group(); n.position.set(0.36 * Math.sin(f), mot0 + 0.15, 0.36 * Math.cos(f)); n.rotation.set(0, f, 0);
    const a = new THREE.Group(); a.rotation.x = 0.6; n.add(a);
    const m = new THREE.Mesh(new THREE.CylinderGeometry(0.1, 0.17, 0.4, 14, 1, true), M.siyahBoya); m.position.y = -0.2; a.add(m);
    const c = new THREE.Object3D(); c.name = 'cikis'; c.position.y = -0.4; a.add(c); kule.add(n); kacisAgiz.push(a);
  }
  for (const s of [-1, 1]) { const kn = new THREE.Mesh(new THREE.BoxGeometry(0.03, 0.9, 0.5), kuleM); kn.position.set(s * 0.24, les.y1 - 1.6, 0); kn.rotation.z = s * 0.12; kule.add(kn); }   // katlı kanardlar
  for (let i = 0; i < 3; i++) { const f = i * 2.094, n = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.09, 0.22, 10, 1, true), M.siyahBoya); n.position.set(0.3 * Math.sin(f), mot0 + 4.45, 0.3 * Math.cos(f)); n.rotation.set(-0.7 * Math.cos(f), 0, 0.7 * Math.sin(f)); kule.add(n); }   // kule atma motoru ağızları

  sic.add(civata.kur()); etek.add(civataE.kur(), kirisE.kur()); ust.add(civataU.kur(), kiris.kur());
  const kuleY = (kTaban + les.y1) / 2; kuleP.position.y = kuleY; kule.position.y = -kuleY;

  /* ═══ plümler ═══ */
  const F = S.motor['F-1'], Jm = S.motor['J-2'];
  const pSIC = plumBagla(THREE, Object.assign(new THREE.Object3D(), { name: 'cikis' }), { re: Math.sqrt(5) * F.cap.v / 2, eps: F.eps.v, pc: F.pc.v, yakit: 'kerolox', uzunluk: 120, parlak: 0.8, adim: 44 });
  const pSICo = new THREE.Group(); pSICo.add(pSIC.mesh); sic.add(pSICo);
  const pSII = plumBagla(THREE, Object.assign(new THREE.Object3D(), { name: 'cikis' }), { re: Math.sqrt(5) * 1.0, eps: Jm.eps.v, pc: Jm.pc.v, yakit: 'hidrolox', uzunluk: 70, parlak: 0.5, adim: 40 });
  const pSIIo = new THREE.Group(); pSIIo.position.y = itkiSII.position.y - Jm.boy.v; pSIIo.add(pSII.mesh); ust.add(pSIIo);
  /* rampada her F-1'in kendi alevi (ateşleme sırası görünsün: merkez önce, karşılıklı çiftler 0,3 s arayla) + türbin egzozu perdesi;
     yükselince tek birleşik küme plümüne geçilir (performans: 5 ışın yürütmeli plüm yalnız yakın çekimde). */
  const pF1 = F1.map(e => plumBagla(THREE, e, { re: F.cap.v / 2, eps: F.eps.v, pc: F.pc.v, yakit: 'kerolox', uzunluk: 30, parlak: 0.28, adim: 32 }));
  const perde = F1.map(e => { const p = perdeKur(THREE, { re: F.cap.v / 2 }); e.getObjectByName('cikis').add(p.mesh); return p; });
  const kucuk = (a, re, L) => { const p = plumKur(THREE, { re, uzunluk: L, yakit: 'kati', parlak: 0.5, adim: 16 }); a.getObjectByName('cikis').add(p.mesh); p.mesh.visible = false; return p; };
  const pRetro = retroG.map(a => kucuk(a, 0.12, 5)), pUllage = ullageG.map(a => kucuk(a, 0.1, 4.5)), pKacis = kacisAgiz.map(a => kucuk(a, 0.09, 3));
  const kucukDurum = { tur: 'vakum', Me: 3, pe: 1, peOran: Infinity, Mj: null, rj: 0.4, Ls: null, sinirAci: 0.5, machDiski: null, reEtkin: 0.12 };

  /* ═══ plüm ışığı (adlandırılmış) ═══ */
  const isik = new THREE.PointLight(0xff9a4a, 0, 0, 1.6); isik.position.set(0, -6, 0); isik.userData.source = 'F-1 plümü ışıması (kerosen kurum alevi)'; sic.add(isik);

  /* ═══ etiketler (kahraman çekimi, ≤ 7) ═══ */
  const etiketler = [
    { id: 'les', ad: 'Kaçış kulesi (LES)', alt: '10,20 m · 3 motor + kanard', nesne: kule, yerel: [0, les.y1 - 3.0, 0] },
    { id: 'csm', ad: 'Komuta / servis modülü', alt: 'CM 3,48 m · SM 4,52 m', nesne: ust, yerel: [Rc, sm.y0 + 2, 0] },
    { id: 'sivb', ad: 'S-IVB · 1 × J-2', alt: '17,86 m · Ø 6,60 m', nesne: ust, yerel: [R4, (s4etek + s4on) / 2, 0] },
    { id: 'sii', ad: 'S-II · 5 × J-2', alt: '24,87 m · LOX / LH₂', nesne: ust, yerel: [R, (s2etek + s2ust) / 2, 0] },
    { id: 'sic', ad: 'S-IC · 5 × F-1', alt: '42,06 m · LOX / RP-1', nesne: sic, yerel: [R, (yt0 + yt1) / 2, 0] },
    { id: 'ara', ad: 'Oluklu ara tank', alt: 'yuvarlanma deseni', nesne: sic, yerel: [-R, (at0 + at1) / 2, 0] },
    { id: 'fin', ad: 'Kanat + motor kaportası', alt: '4 adet · retro roketler içinde', nesne: sic, yerel: [yer[2][0] * 1.3, it0, yer[2][1] * 1.3] },
  ];

  let durum = null;
  function uygula(d, { zaman = 0, pa = 101325, ortam = 'rampa' } = {}) {
    durum = d;
    sicP.position.y = 21 - d.sicAyr; sicP.rotation.z = d.sicDon * 0.35; sicP.rotation.x = d.sicDon * 0.15;
    etek.position.y = d.g >= 193 ? -d.etekAyr : 0; etek.rotation.x = d.g >= 193 ? 0.002 * (d.g - 193) ** 2 : 0;
    kuleP.position.set(d.kuleAyr * 0.16, kuleY + d.kuleAyr, 0); kuleP.rotation.z = -d.kuleDon;
    const gSIC = Math.max(d.gaz.merkez, ...d.gaz.dis), dort = d.gaz.dis.reduce((a, b) => a + b, 0) / 4;
    const tek = ortam === 'rampa' && d.h < 60;
    const motorGaz = [d.gaz.merkez, ...d.gaz.dis];
    pF1.forEach((p, i) => p.guncelle(pa, zaman, tek ? motorGaz[i] : 0));
    perde.forEach((p, i) => p.guncelle(motorGaz[i], zaman, pa));
    pSIC.guncelle(pa, zaman, tek ? 0 : (d.gaz.merkez + 4 * dort) / 5);
    pSII.guncelle(pa, zaman, d.gaz.s2);
    MM.sic.ic.emissiveIntensity = 2.4 * gSIC; MM.sii.ic.emissiveIntensity = 2.4 * d.gaz.s2;
    isik.intensity = 500 * gSIC * (pa > 3e4 ? 1 : 0.35);
    for (const p of pRetro) { p.mesh.visible = d.retro > 0.01; if (p.mesh.visible) p.guncelle(kucukDurum, { zaman, gaz: d.retro }); }
    for (const p of pUllage) { p.mesh.visible = d.ullage > 0.01; if (p.mesh.visible) p.guncelle(kucukDurum, { zaman, gaz: d.ullage }); }
    for (const p of pKacis) { p.mesh.visible = d.kuleMotor > 0.01; if (p.mesh.visible) p.guncelle(kucukDurum, { zaman, gaz: d.kuleMotor }); }
    for (const [m, temiz, bz] of buzlu) { const hedef = d.buz ? bz : temiz; if (m.map !== hedef.map) { m.map = hedef.map; m.roughnessMap = hedef.rough; m.normalMap = hedef.normal; m.needsUpdate = true; } }
  }

  /* ═══ kesit modeli (çeyrek açık): tanklar, ortak perdeler, LOX iniş hatları, motorlar ═══ */
  let kesitG = null;
  function kesit() {
    if (kesitG) return kesitG;
    const g = new THREE.Group(); g.name = 'kesit:Saturn V';
    const bas = Math.PI / 2, aci = Math.PI * 1.5, kal = 0.08;
    const kab = (r0, y0, y1, malz, r1 = r0) => g.add(kabuk(THREE, { r0, r1, y0, y1, malz, bas, aci }));
    const govdeM = M.beyazBoya.clone(); govdeM.side = THREE.DoubleSide;
    const tankKur = (P, malz) => g.add(kalinDuvarDonel(THREE, { ic: P, kalinlik: kal, malz, kesitMalz: M.kesit, bas, aci, seg: 72 }));
    const alu = M.aluminyum;
    /* S-IC: RP-1 (alt), LOX (üst); beş LOX iniş hattı yakıt tankının içinden motorlara iner */
    const Prp = tankProfil(R - 0.1, yt0 + 0.6, yt1 - 0.6, 2.2, 2.2), Plx = tankProfil(R - 0.1, lt0 - 0.4, lt1 - 0.6, 2.4, 2.4);
    const i0 = g.children.length;
    tankKur(Prp, alu); tankKur(Plx, alu);
    kab(R, it0, oe1, govdeM);
    kab(R, oe1, aIk, govdeM);   // S-IC/S-II ara kademesi: kademeler bitişik (boşluk yalnız ayrılma anında)
    const sv = [sivi(THREE, Prp, M.rp1, { bas, aci }), sivi(THREE, Plx, M.lox, { bas, aci })];
    for (const [x, z] of yer) {
      const h = new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.22, Plx[0][0] - S.motor['F-1'].boy.v, 16), M.paslanmaz);
      h.position.set(x * 0.32, (Plx[0][0] + S.motor['F-1'].boy.v) / 2, z * 0.32); g.add(h);
    }
    const altParca = g.children.slice(i0);
    /* S-II: LOX (alt), LH2 (üst), ortak perde */
    const Ps2lox = tankProfil(R - 0.1, s2etek + 1.6, s2etek + 2.6, 2.6, -1.7), Ps2lh2 = tankProfil(R - 0.1, s2etek + 2.7, s2ust - 0.4, -1.6, 2.6);
    tankKur(Ps2lox, alu); tankKur(Ps2lh2, alu); kab(R, aIk, sii.y1, govdeM);
    sv.push(sivi(THREE, Ps2lox, M.lox, { bas, aci }), sivi(THREE, Ps2lh2, M.lh2, { bas, aci }));
    /* S-IVB: LOX (alt), LH2 (üst), ortak perde */
    const Ps4lox = tankProfil(R4 - 0.08, s4etek + 1.2, s4etek + 1.8, 1.7, -1.1), Ps4lh2 = tankProfil(R4 - 0.08, s4etek + 1.9, s4on - 0.2, -1.0, 1.7);
    tankKur(Ps4lox, alu); tankKur(Ps4lh2, alu); kab(R, s4.y0, koniUst, govdeM, R4); kab(R4, koniUst, s4.y1, govdeM);
    sv.push(sivi(THREE, Ps4lox, M.lox, { bas, aci }), sivi(THREE, Ps4lh2, M.lh2, { bas, aci }));
    for (const s of sv) g.add(s.grup);
    /* motorlar (yeni örnek) */
    const ek = new THREE.Group(); ek.position.y = S.motor['F-1'].boy.v; g.add(ek);
    yer.forEach(([x, z]) => { const e = f1(THREE, MM.kesit, F, {}); e.position.set(x, 0, z); e.rotation.y = Math.atan2(x, z) + Math.PI; ek.add(e); });
    const ek2 = new THREE.Group(); ek2.position.y = aIk + 0.45; g.add(ek2);
    motorKonumlari({ tur: 'besli', R: S.yerlesim.sii.R, aci0: S.yerlesim.sii.aci0 }).forEach(([x, z]) => { const e = j2(THREE, MM.kesit, Jm, {}); e.position.set(x, 0, z); ek2.add(e); });
    const ek3 = j2(THREE, MM.kesit, Jm, {}); ek3.position.y = koniUst + 1.2; g.add(ek3);
    /* IU ve üstü: dış görünüş (kesitsiz) */
    g.add(kabuk(THREE, { r0: R4, y0: iu.y0, y1: iu.y1, malz: M.beyazBoya }), kabuk(THREE, { r0: R4, r1: Rc, y0: sla.y0, y1: sla.y1, malz: M.beyazBoya, bas, aci }));
    g.add(kabuk(THREE, { r0: Rc, y0: sm.y0, y1: sm.y1, malz: smM }));
    g.add(donel(THREE, [[sm.y1, Rc], [sm.y1 + cm, 0.38]], M.beyazBoya, 48));
    g.add(kabuk(THREE, { r0: 0.3, y0: kTaban, y1: les.y1 - 1, malz: M.beyazBoya }));
    g.userData.sivilar = [
      { s: sv[0], P: Prp, sira: 0, ad: 'RP-1' }, { s: sv[1], P: Plx, sira: 0, ad: 'LOX' },
      { s: sv[2], P: Ps2lox, sira: 1, ad: 'LOX' }, { s: sv[3], P: Ps2lh2, sira: 1, ad: 'LH₂' },
      { s: sv[4], P: Ps4lox, sira: 2, ad: 'LOX' }, { s: sv[5], P: Ps4lh2, sira: 2, ad: 'LH₂' },
    ];
    g.userData.kademeSayisi = 3;
    g.userData.ayrilan = [{ sira: 0, mesafe: 40, parcalar: [...altParca, sv[0].grup, sv[1].grup, ek] }];   // S-IC kesiti ayrılmada düşer
    g.userData.etiketler = [
      { id: 'k-lox', ad: 'LOX tankı (S-IC)', alt: 'sıvı oksijen · 90 K', yerel: [-R * 0.5, (lt0 + lt1) / 2, -R * 0.3] },
      { id: 'k-rp1', ad: 'RP-1 tankı', alt: 'kerosen', yerel: [-R * 0.5, (yt0 + yt1) / 2, -R * 0.3] },
      { id: 'k-hat', ad: 'LOX iniş hatları', alt: '5 adet · yakıt tankının içinden', yerel: [yer[1][0] * 0.32, (it1 + yt0) / 2 + 3, yer[1][1] * 0.32] },
      { id: 'k-lh2', ad: 'LH₂ tankı (S-II)', alt: 'sıvı hidrojen · 20 K', yerel: [-R * 0.5, s2ust - 4, -R * 0.3] },
      { id: 'k-perde', ad: 'Ortak perde (S-II)', alt: 'LOX ile LH₂ arasında', yerel: [-R * 0.5, s2etek + 2.0, -R * 0.4] },
      { id: 'k-s4', ad: 'S-IVB tankları', alt: 'ortak perdeli LOX / LH₂', yerel: [-R4 * 0.5, (s4etek + s4on) / 2, -R4 * 0.3] },
      { id: 'k-f1', ad: 'F-1 motorları', alt: '5 × 6 770 kN (deniz)', yerel: [0, 2.5, -R] },
    ];
    kesitG = g; return g;
  }

  return { grup: kok, parcalar: { sic, sicP, etek, ust, kule, kuleP }, itki: { sic: itkiSIC, sii: itkiSII, sivb: itkiSIVB }, motorlar: { F1, J2 }, etiketler, uygula, kesit, boy: S.toplamBoy.v, R, isik };
}
