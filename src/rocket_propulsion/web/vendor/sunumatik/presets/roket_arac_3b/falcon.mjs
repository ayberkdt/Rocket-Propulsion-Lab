/* falcon.mjs — FALCON 9 BLOCK 5 3B modeli: 1. kademe (oktaweb, 9 × Merlin 1D, katlı/açık iniş bacakları, siyah kablo kanalı),
 * siyah ara kademe + titanyum ızgara kanatlar + azot iticileri, 2. kademe + MVac (radyatif niyobyum uzantı), 5,2 m kaporta yarıları.
 *
 * Boylar arac-veri.mjs FALCON'dan (kaynaklı); bölüm içi oranlar, bacak/kanat ölçüleri GÖSTERİMDİR. Logo ve yazı YOK.
 * Motor bağlantı grupları:
 *   'itki:1. kademe'  y = 2,2 (Merlin gimbal düzlemi), Merlin 1D × 9 (merkez + R = 1,3 halkasında 8), ölçek 1
 *   'itki:2. kademe'  y = 43,2 + MVac boyu (gimbal), MVac × 1, ölçek 1 */
import { FALCON as F, yiginKonumlari, motorKonumlari } from './arac-veri.mjs';
import { boyaDokusu, boyaliMalz, kabuk, kubbe, donel, ornekci, tankProfil, sivi } from './parca.mjs';
import { kalinDuvarDonel } from '../roket_3b_ortak/malzeme.mjs';
import { PLUM_YAKIT } from '../roket_3b_ortak/plum.mjs';
import { merlin, mvac, plumBagla } from './motor.mjs';
import { girisEfektKur } from './giris-efekt.mjs';

const BEYAZ = '#ecebe7';
const YESIL = [0.32, 1.0, 0.36];

export function falconKur(THREE, M, MM) {
  const Y = Object.fromEntries(yiginKonumlari(F).map(p => [p.id, p]));
  const R = F.cap.v / 2, Rk = F.yigin[3].cap.v / 2;
  const kok = new THREE.Group(); kok.name = 'arac:Falcon 9';
  const s1P = new THREE.Group(); s1P.name = 'eksen:1. kademe'; s1P.position.y = 22;
  const s1 = new THREE.Group(); s1.name = 'kademe:1'; s1.position.y = -22; s1P.add(s1);
  const s2 = new THREE.Group(); s2.name = 'kademe:2 + kaporta';
  kok.add(s1P, s2);
  const civataGeo = new THREE.CylinderGeometry(0.02, 0.02, 0.03, 6), civata = ornekci(THREE, civataGeo, M.paslanmaz), civata2 = ornekci(THREE, civataGeo, M.paslanmaz);   // 1. / 2. kademe ayrı
  const buzlu = [];
  const bolum = (grup, { r0, r1 = r0, y0, y1, taban = BEYAZ, desen = [], cizgi = {}, kir = 0.25, kurum = 0, buz = 0, tohum = 1, malz = M.beyazBoya, pur = 0.5 }) => {
    const ops = { taban, bloklar: desen, cizgiler: { renk: 'rgba(0,0,0,0.13)', ...cizgi }, kir, kurum, tohum, pur, percin: cizgi.percin ?? null };
    const b = boyaDokusu(THREE, ops), m = boyaliMalz(THREE, malz, b);
    if (buz) buzlu.push([m, b, boyaDokusu(THREE, { ...ops, buz })]);
    const k = kabuk(THREE, { r0, r1, y0, y1, malz: m, seg: 96 }); grup.add(k); return k;
  };
  const siyahM = M.siyahBoya.clone(); siyahM.roughness = 0.7; siyahM.clearcoat = 0.05;

  /* ═══ 1. kademe ═══ */
  const tabanY = 1.4, etekY = 3.4, s1y1 = Y['1. kademe'].y1, ortak = 15.6;
  bolum(s1, { r0: R, y0: tabanY, y1: etekY, cizgi: { yatay: [0.5], dikey: 8 }, kir: 0.6, kurum: 0.45, tohum: 51 });
  bolum(s1, { r0: R, y0: etekY, y1: ortak, cizgi: { yatay: [0.2, 0.4, 0.6, 0.8], dikey: 4 }, kir: 0.35, kurum: 0.2, tohum: 52 });
  bolum(s1, { r0: R, y0: ortak, y1: s1y1, cizgi: { yatay: [0.1, 0.22, 0.34, 0.46, 0.58, 0.7, 0.82, 0.94], dikey: 4 }, kir: 0.25, kurum: 0.08, buz: 0.7, tohum: 53 });
  for (const y of [etekY, ortak, s1y1]) civata.halka(R + 0.01, y, 180);
  /* siyah kablo kanalı (tam boy, 0° yönünde) */
  const kanal = new THREE.Mesh(new THREE.BoxGeometry(0.34, s1y1 - etekY, 0.16), siyahM); kanal.position.set(0, (etekY + s1y1) / 2, R + 0.06); kanal.castShadow = true; s1.add(kanal);
  /* ısı kalkanı + motor çizmeleri */
  const kalkan = new THREE.Mesh(new THREE.CircleGeometry(R, 64), new THREE.MeshStandardMaterial({ color: 0x232323, roughness: 0.92 })); kalkan.rotation.x = Math.PI / 2; kalkan.position.y = tabanY; s1.add(kalkan);
  const yer = motorKonumlari({ tur: 'oktaweb', R: F.yerlesim.s1.R, aci0: F.yerlesim.s1.aci0 });
  const cizmeM = new THREE.MeshStandardMaterial({ color: 0x3b3a38, roughness: 0.95 });
  for (const [x, z] of yer) { const c = new THREE.Mesh(new THREE.CylinderGeometry(0.33, 0.42, 0.32, 20, 1, true), cizmeM); c.position.set(x, tabanY - 0.16, z); s1.add(c); }
  const itki1 = new THREE.Group(); itki1.name = 'itki:1. kademe'; itki1.position.y = F.motor['Merlin 1D'].boy.v; s1.add(itki1);
  itki1.userData.baglanti = { konum: [0, F.motor['Merlin 1D'].boy.v, 0], olcek: 1, not: 'oktaweb: merkez + 8 dış Merlin' };
  const ML = yer.map(([x, z]) => { const e = merlin(THREE, MM.s1, F.motor['Merlin 1D']); e.position.set(x, 0, z); e.rotation.y = Math.atan2(x, z); e.userData.motor.baglanti = [x, F.motor['Merlin 1D'].boy.v, z]; itki1.add(e); return e; });

  /* iniş bacakları: menteşe tabanda (y = 1,6), katlıyken gövde boyunca yukarı; açıkken düşeyden acikAci kadar dışa-aşağı */
  const AYAK_DUS = Math.max(0, F.bacak.boy.v * Math.cos(F.bacak.acikAci.v) - 1.6) + 0.07;   // açık ayak tabanının araç tabanı altındaki derinliği (güverteye oturma)
  const bacakM = siyahM, bacakL = F.bacak.boy.v, bacaklar = [];
  for (let i = 0; i < F.bacak.adet.v; i++) {
    const f = i * Math.PI / 2 + Math.PI / 4;
    const m = new THREE.Group(); m.position.set((R + 0.12) * Math.sin(f), 1.6, (R + 0.12) * Math.cos(f)); m.rotation.y = f;
    const kol = new THREE.Group(); m.add(kol);    // kol yerel +Y boyunca uzanır; dönüş ekseni yerel X (teğet)
    const sh = new THREE.Shape(); sh.moveTo(-0.32, 0); sh.lineTo(0.32, 0); sh.lineTo(0.16, bacakL); sh.lineTo(-0.16, bacakL); sh.closePath();
    const g = new THREE.ExtrudeGeometry(sh, { depth: 0.22, bevelEnabled: false }); g.translate(0, 0, -0.11);
    const gov = new THREE.Mesh(g, bacakM); gov.castShadow = true; kol.add(gov);
    const ayak = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.5, 0.14, 20), M.aluminyum); ayak.position.y = bacakL; ayak.rotation.x = Math.PI / 2; kol.add(ayak);
    const ic = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.07, bacakL * 0.55, 10), M.paslanmaz); ic.position.set(0, bacakL * 0.3, -0.16); kol.add(ic);   // itici silindir (katlıyken)
    s1.add(m); bacaklar.push(kol);
  }

  /* ═══ ara kademe (siyah karbon) + ızgara kanatlar + azot iticileri ═══ */
  const ara = Y['ara kademe'];
  const karbonB = boyaDokusu(THREE, { en: 512, boy: 512, taban: '#191a1c', cizgiler: { yatay: [0.08, 0.92], dikey: 8, renk: 'rgba(255,255,255,0.05)' }, kir: 0.5, pur: 0.72, tohum: 61 });
  const araK = kabuk(THREE, { r0: R, y0: ara.y0, y1: ara.y1, malz: boyaliMalz(THREE, siyahM, karbonB), seg: 96 }); s1.add(araK);
  civata.halka(R + 0.01, ara.y1 - 0.05, 180);
  const tiM = M.titanyum.clone(); tiM.color.set(0x6a665f); tiM.roughness = 0.5;
  const izgara = [];
  for (let i = 0; i < 4; i++) {
    const f = i * Math.PI / 2, G = F.gridFin, en = G.en.v, boy = G.boy.v;
    const mente = new THREE.Group(); mente.position.set((R + 0.08) * Math.sin(f), ara.y1 - 0.55, (R + 0.08) * Math.cos(f)); mente.rotation.y = f; s1.add(mente);
    const kanat = new THREE.Group(); mente.add(kanat);   // katlı: kanat yukarı (+Y); açık: dışa (+Z)
    const o = ornekci(THREE, new THREE.BoxGeometry(1, 1, 1), tiM);
    const d = 0.12, N = 9;
    o.ekle([0, boy / 2, 0], undefined, [en, 0.05, d]); o.ekle([-en / 2, boy / 2, 0], undefined, [0.05, boy, d]); o.ekle([en / 2, boy / 2, 0], undefined, [0.05, boy, d]);
    o.ekle([0, boy, 0], undefined, [en, 0.06, d]); o.ekle([0, 0.02, 0], undefined, [en, 0.06, d]);
    /* ±45° kafes plakaları: çerçeveye kırpılmış doğrular */
    for (const s of [1, -1]) for (let k = -N; k <= N; k++) {
      const c = k * (en + boy) / (2 * N);          // x − s·(y − boy/2) = c doğrusu
      const P = [];
      for (const x of [-en / 2, en / 2]) { const y = (x - c) * s + boy / 2; if (y >= 0 && y <= boy) P.push([x, y]); }
      for (const y of [0, boy]) { const x = c + s * (y - boy / 2); if (x >= -en / 2 && x <= en / 2) P.push([x, y]); }
      if (P.length < 2) continue;
      const [a, b] = P, L = Math.hypot(b[0] - a[0], b[1] - a[1]); if (L < 0.05) continue;
      o.ekle([(a[0] + b[0]) / 2, (a[1] + b[1]) / 2, 0], new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), Math.atan2(b[1] - a[1], b[0] - a[0])), [L, 0.018, d]);
    }
    const kan = o.kur(); kanat.add(kan);
    const kok2 = new THREE.Mesh(new THREE.BoxGeometry(0.3, 0.25, 0.25), tiM); kok2.position.y = -0.05; mente.add(kok2);
    izgara.push(kanat);
  }
  const iticiler = [];
  for (const f of [Math.PI / 4 + Math.PI / 2, -Math.PI / 4 - Math.PI / 2]) {   // azot itici blokları (iki yanda)
    const b = new THREE.Group(); b.position.set((R + 0.06) * Math.sin(f), ara.y1 - 1.6, (R + 0.06) * Math.cos(f)); b.rotation.y = f;
    b.add(Object.assign(new THREE.Mesh(new THREE.BoxGeometry(0.5, 0.6, 0.18), siyahM), { castShadow: true }));
    for (const [x, y] of [[-0.18, 0.22], [0.18, 0.22], [-0.18, -0.22], [0.18, -0.22]]) { const n = new THREE.Mesh(new THREE.ConeGeometry(0.035, 0.1, 8, 1, true), M.paslanmaz); n.position.set(x, y, 0.12); n.rotation.x = Math.PI / 2; b.add(n); }
    const c = new THREE.Object3D(); c.position.set(0, 0, 0.2); b.add(c); iticiler.push(c);
    s1.add(b);
  }

  /* ═══ 2. kademe ═══ */
  const k2 = Y['2. kademe'], s2gor = ara.y1;   // görünür gövde ara kademenin üstünden başlar
  const MV = F.motor['Merlin 1D Vacuum'];
  bolum(s2, { r0: R, y0: s2gor - 0.6, y1: k2.y1, cizgi: { yatay: [0.06, 0.3, 0.55, 0.8], dikey: 4 }, kir: 0.12, buz: 0.5, tohum: 71 });
  const s2kubbe = kubbe(THREE, { r: R - 0.02, h: 1.1, y: s2gor - 0.6, yukari: -1, malz: new THREE.MeshStandardMaterial({ color: 0x8d8f91, roughness: 0.5, metalness: 0.7 }) }); s2.add(s2kubbe);
  const kanal2 = new THREE.Mesh(new THREE.BoxGeometry(0.22, k2.y1 - s2gor, 0.1), siyahM); kanal2.position.set(0, (s2gor + k2.y1) / 2, R + 0.04); s2.add(kanal2);
  civata2.halka(R + 0.01, k2.y1 - 0.02, 180);
  const itki2 = new THREE.Group(); itki2.name = 'itki:2. kademe'; itki2.position.y = k2.y0 + MV.boy.v; s2.add(itki2);
  itki2.userData.baglanti = { konum: [0, k2.y0 + MV.boy.v, 0], olcek: 1, not: 'MVac gimbal; çıkış düzlemi 2. kademe tabanında' };
  const MVg = mvac(THREE, MM.s2, MV); itki2.add(MVg);

  /* ═══ kaporta yarıları (menteşe tabanda, ±X) + temsilî yük ═══ */
  const kap = Y.kaporta, y0 = kap.y0;
  const prof = [[y0, R], [y0 + 0.2, R], [y0 + 1.6, Rk], [y0 + 6.6, Rk]];
  const og = kap.y1 - (y0 + 6.6);
  for (let i = 1; i <= 16; i++) { const s = i / 16, x = og * s; const r = Math.max(0.28, Rk * Math.sqrt(Math.max(0, 1 - (x / og) ** 2.15))); prof.push([y0 + 6.6 + x * (i === 16 ? 1 : 1), i === 16 ? 0.001 : r]); }
  const kapM = boyaliMalz(THREE, M.beyazBoya, boyaDokusu(THREE, { en: 1024, boy: 1024, taban: '#f0efeb', cizgiler: { yatay: [0.12, 0.27, 0.42, 0.5, 0.62, 0.78], dikey: 6, kalin: 3, percin: { satirlar: [0.12, 0.5], n: 260 } }, percin: { satirlar: [0.12, 0.5], n: 260 }, kir: 0.12, pur: 0.42, tohum: 81 }));
  const yarilar = [];
  for (const s of [1, -1]) {
    const pivot = new THREE.Group(); pivot.position.set(s * R, y0, 0); s2.add(pivot);
    const y = donel(THREE, prof, kapM, 72, s > 0 ? 0 : Math.PI, Math.PI); y.position.set(-s * R, -y0, 0); pivot.add(y);
    const ic = donel(THREE, prof.map(([a, r]) => [a, Math.max(0.001, r - 0.05)]), new THREE.MeshStandardMaterial({ color: 0x8a8c8e, roughness: 0.8, side: THREE.BackSide }), 48, s > 0 ? 0 : Math.PI, Math.PI); ic.position.copy(y.position); pivot.add(ic);
    for (const z of [-0.6, 0.6]) { const n = new THREE.Mesh(new THREE.ConeGeometry(0.04, 0.12, 8, 1, true), M.paslanmaz); n.position.set(-s * R + s * (Rk * 0.72), kap.y1 - y0 - 3.4, z); n.rotation.z = -s * Math.PI / 2; pivot.add(n); }
    yarilar.push({ pivot, s });
  }
  const yuk = new THREE.Group(); yuk.name = 'temsilî yük';
  const yukM = M.altinFolyo.clone(); const panelM = new THREE.MeshPhysicalMaterial({ color: 0x1d2433, roughness: 0.25, metalness: 0.6 });
  for (let i = 0; i < 14; i++) { const p = new THREE.Mesh(new THREE.BoxGeometry(2.6, 0.32, 1.4), i % 2 ? yukM : panelM); p.position.y = y0 + 1.4 + i * 0.36; p.castShadow = true; yuk.add(p); }
  const adaptor = kabuk(THREE, { r0: R * 0.95, r1: 0.9, y0: k2.y1, y1: y0 + 1.25, malz: M.aluminyum, acik: false }); yuk.add(adaptor);
  s2.add(yuk);

  s1.add(civata.kur()); s2.add(civata2.kur());

  /* ═══ uçuş sonrası kurum: giriş ve iniş yakışında egzoz gövdeyi yalar — alt yarı koyu, akıntılı; ızgara kanat çevresi isli.
     Saydam kaplama (alfa haritası tuvalden); opaklık durumdaki kurum ile (gösterim, fotoğraf gözlemi). ═══ */
  const kc = document.createElement('canvas'); kc.width = 256; kc.height = 1024; const kg = kc.getContext('2d'), KR = (() => { let a = 77; return () => ((a = (a * 16807) % 2147483647) / 2147483647); })();
  const kd = kg.createLinearGradient(0, 1024, 0, 0); kd.addColorStop(0, 'rgb(245,245,245)'); kd.addColorStop(0.3, 'rgb(170,170,170)'); kd.addColorStop(0.55, 'rgb(40,40,40)'); kd.addColorStop(0.7, 'rgb(0,0,0)');
  kg.fillStyle = kd; kg.fillRect(0, 0, 256, 1024);
  for (let i = 0; i < 260; i++) { const x = KR() * 256, w = 1 + KR() * 6, h = 200 + KR() * 520, a = 0.08 + KR() * 0.25; const g = kg.createLinearGradient(0, 1024 - h, 0, 1024); g.addColorStop(0, 'rgba(255,255,255,0)'); g.addColorStop(1, `rgba(255,255,255,${a})`); kg.fillStyle = g; kg.fillRect(x, 1024 - h, w, h); }
  const kb = kg.createLinearGradient(0, 0, 0, 90); kb.addColorStop(0, 'rgba(255,255,255,0.85)'); kb.addColorStop(1, 'rgba(255,255,255,0)'); kg.fillStyle = kb; kg.fillRect(0, 0, 256, 90);   // ızgara kanat bandı
  for (let i = 0; i < 90; i++) { const x = KR() * 256, h = 40 + KR() * 160; const g = kg.createLinearGradient(0, 0, 0, h); g.addColorStop(0, 'rgba(255,255,255,0.35)'); g.addColorStop(1, 'rgba(255,255,255,0)'); kg.fillStyle = g; kg.fillRect(x, 0, 1 + KR() * 3, h); }
  const kurumM = new THREE.MeshStandardMaterial({ color: 0x17130f, roughness: 0.96, metalness: 0, transparent: true, opacity: 0, alphaMap: new THREE.CanvasTexture(kc), depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2 });
  const kurumK = kabuk(THREE, { r0: R + 0.012, y0: tabanY, y1: ara.y1, malz: kurumM, seg: 96 }); kurumK.castShadow = false; kurumK.name = 'uçuş sonrası kurum'; s1.add(kurumK);
  const tiTemiz = tiM.color.clone(), tiIsli = new THREE.Color(0x1c1a17);

  /* ═══ plümler ═══ */
  const Mm = F.motor['Merlin 1D'];
  const kume = (re, L, parlak = 0.4) => { const o = new THREE.Group(); const p = plumBagla(THREE, Object.assign(new THREE.Object3D(), { name: 'cikis' }), { re, eps: Mm.eps.v, pc: Mm.pc.v, yakit: 'kerolox', uzunluk: L, parlak, adim: 44 }); o.add(p.mesh); s1.add(o); return p; };
  const p9 = kume(3 * Mm.cap.v / 2, 60), p3 = kume(Math.sqrt(3) * Mm.cap.v / 2, 40, 0.16), p1 = kume(Mm.cap.v / 2, 26);
  const pMV = plumBagla(THREE, MVg, { re: MV.cap.v / 2, eps: MV.eps.v, pc: MV.pc.v, yakit: 'kerolox', uzunluk: 40, parlak: 0.3, adim: 40 });
  const isik = new THREE.PointLight(0xffa255, 0, 0, 1.6); isik.position.set(0, -3, 0); isik.userData.source = 'Merlin plümü ışıması'; s1.add(isik);
  const GE = girisEfektKur(THREE, { R, tabanY }); s1.add(GE.grup);   // dönüş: SRP plüm balonu + taban ısınması (giris-efekt.mjs)
  const isik2 = new THREE.PointLight(0xffb070, 0, 0, 1.8); isik2.position.set(0, k2.y0 - 2, 0); isik2.userData.source = 'MVac plümü ve akkor uzantı ışıması'; s2.add(isik2);
  const yesilla = (p, y) => { const u = p.ham.uniforms, K = PLUM_YAKIT.kerolox; u.uCekirdek.value.set(...K.cekirdek.map((c, i) => c + (YESIL[i] - c) * y)); u.uKenar.value.set(...K.kenar.map((c, i) => c + (YESIL[i] * 0.8 - c) * y)); };

  const etiketler = [
    { id: 'kap', ad: 'Kaporta (2 yarı)', alt: 'Ø 5,2 m · 13 m', nesne: s2, yerel: [Rk, kap.y0 + 6, 0] },
    { id: 's2', ad: '2. kademe · 1 × MVac', alt: '13,8 m · lüle ara kademede', nesne: s2, yerel: [R, (s2gor + k2.y1) / 2, 0] },
    { id: 'izg', ad: 'Izgara kanatlar', alt: '4 · tek parça titanyum', nesne: s1, yerel: [R, ara.y1 - 0.3, 0] },
    { id: 'ara', ad: 'Ara kademe', alt: 'siyah ısıl koruma', nesne: s1, yerel: [-R, (ara.y0 + ara.y1) / 2, 0] },
    { id: 'lox', ad: '1. kademe · LOX / RP-1', alt: '41,2 m · Ø 3,66 m', nesne: s1, yerel: [-R, 26, 0] },
    { id: 'bacak', ad: 'İniş bacakları (katlı)', alt: '4 · karbon fiber + Al petek', nesne: s1, yerel: [R * 0.75, 6.5, R * 0.75] },
    { id: 'okta', ad: 'Oktaweb · 9 × Merlin 1D', alt: '9 × 845 kN (deniz)', nesne: s1, yerel: [0, 0.6, R] },
  ];

  const s2Taban = [];
  function uygula(d, { zaman = 0, pa = 101325, ortam = 'rampa' } = {}) {
    const ayrildi = d.g > 148;
    s2.visible = !(ortam === 'deniz' || (ortam === 'ucus' && d.g > 300));
    s1P.position.y = 22; s1P.rotation.set(0, 0, 0);
    if (ortam === 'deniz') { s1P.position.y = 22 + d.inisH + AYAK_DUS * d.bacak; }
    else if (ayrildi && d.g < 300) { s1P.rotation.z = d.donus; s1P.position.y = 22 - (d.g - 148) * 1.1; }
    s2.position.y = ayrildi ? d.s2Ayr + (d.g - 148) * 0 : 0;
    for (const { pivot, s } of yarilar) {
      pivot.rotation.z = -s * d.kaportaAci; pivot.position.x = s * (R + d.kaportaAyr * 0.8); pivot.position.y = y0 - d.kaportaAyr * 0.25;
      pivot.visible = d.kaportaAyr < 60;
    }
    for (const k of izgara) k.rotation.x = d.izgara * Math.PI / 2;
    const kr = ortam === 'rampa' ? 0 : (d.kurum ?? 0); kurumM.opacity = kr; kurumK.visible = kr > 0.01; tiM.color.lerpColors(tiTemiz, tiIsli, kr * 0.8);
    const acik = d.bacak, aci = acik * (Math.PI - F.bacak.acikAci.v);
    for (const b of bacaklar) b.rotation.x = aci;
    const g9 = ortam === 'deniz' || (ortam === 'ucus' && d.g > 300) ? 0 : d.gaz.s1;
    p9.guncelle(pa, zaman, g9); p3.guncelle(pa, zaman, d.gaz.giris); p1.guncelle(pa, zaman, d.gaz.inis);
    if (ortam === 'deniz') p1.mesh.scale.y *= Math.min(1, Math.max(0.05, (d.inisH + 2.5) / 26));   // güverteye yaklaşınca plüm güverteye çarpar (kısalır)
    yesilla(p9, d.yesil); yesilla(p3, d.yesil); yesilla(p1, d.yesil);
    pMV.guncelle(pa, zaman, s2.visible ? d.gaz.mvac : 0); yesilla(pMV, d.yesilMvac);
    MM.s1.ic.emissiveIntensity = 2.4 * Math.max(g9, d.gaz.giris, d.gaz.inis); MM.s2.ic.emissiveIntensity = 2.0 * d.gaz.mvac;
    for (const u of MVg.userData.isil) u.uIsGuc.value = d.mvacKizil * 0.9;
    isik.intensity = 450 * Math.max(g9, d.gaz.giris * 0.6, d.gaz.inis * 0.5);
    isik.color.setRGB(1, 0.64 + 0.36 * d.yesil * 0.0, 0.33).lerp(new THREE.Color(0.4, 1, 0.45), d.yesil);
    isik2.intensity = 260 * d.gaz.mvac + 90 * d.mvacKizil;
    GE.guncelle(d, { zaman, irtifa: d.irtifa ?? 0, ortam });
    for (const [m, temiz, bz] of buzlu) { const h = d.buz ? bz : temiz; if (m.map !== h.map) { m.map = h.map; m.roughnessMap = h.rough; m.normalMap = h.normal; m.needsUpdate = true; } }
  }

  /* ═══ kesit: LOX üstte, RP-1 altta, ortak perde; LOX iniş borusu ve helyum COPV'leri ═══ */
  let kesitG = null;
  function kesit() {
    if (kesitG) return kesitG;
    const g = new THREE.Group(); g.name = 'kesit:Falcon 9';
    const bas = Math.PI / 2, aci = Math.PI * 1.5;
    const govdeM = M.beyazBoya.clone(); govdeM.side = THREE.DoubleSide;
    const tk = (P) => g.add(kalinDuvarDonel(THREE, { ic: P, kalinlik: 0.035, malz: M.aluminyum, kesitMalz: M.kesit, bas, aci, seg: 64 }));
    const Prp = tankProfil(R - 0.04, etekY + 0.9, ortak - 0.05, 1.0, -0.8), Plx = tankProfil(R - 0.04, ortak + 0.05, s1y1 - 1.1, -0.8, 1.0);
    const i0 = g.children.length;
    tk(Prp); tk(Plx);
    g.add(kabuk(THREE, { r0: R, y0: tabanY, y1: s1y1, malz: govdeM, bas, aci }), kabuk(THREE, { r0: R, y0: ara.y0, y1: ara.y1, malz: siyahM, bas, aci }));
    const boru = new THREE.Mesh(new THREE.CylinderGeometry(0.17, 0.17, Plx[0][0] - 2.2, 16), M.paslanmaz); boru.position.y = (Plx[0][0] + 2.2) / 2; g.add(boru);
    const copvM = new THREE.MeshPhysicalMaterial({ color: 0x2b2b2e, roughness: 0.45, metalness: 0.3, clearcoat: 0.6 });
    for (const f of [0.6, 2.7, 4.8]) { const c = new THREE.Mesh(new THREE.CapsuleGeometry(0.28, 1.1, 6, 16), copvM); c.position.set(1.05 * Math.sin(f), s1y1 - 3.2, 1.05 * Math.cos(f)); g.add(c); }
    const altParca = g.children.slice(i0);
    const P2rp = tankProfil(R - 0.04, s2gor + 0.2, s2gor + 3.0, 0.9, -0.7), P2lx = tankProfil(R - 0.04, s2gor + 3.1, k2.y1 - 0.9, -0.7, 0.9);
    tk(P2rp); tk(P2lx); g.add(kabuk(THREE, { r0: R, y0: s2gor, y1: k2.y1, malz: govdeM, bas, aci }));
    const sv = [sivi(THREE, Prp, M.rp1, { bas, aci }), sivi(THREE, Plx, M.lox, { bas, aci }), sivi(THREE, P2rp, M.rp1, { bas, aci }), sivi(THREE, P2lx, M.lox, { bas, aci })];
    for (const s of sv) g.add(s.grup);
    const e1 = new THREE.Group(); e1.position.y = F.motor['Merlin 1D'].boy.v; g.add(e1);
    yer.forEach(([x, z]) => { const e = merlin(THREE, MM.kesit, F.motor['Merlin 1D']); e.position.set(x, 0, z); e.rotation.y = Math.atan2(x, z); e1.add(e); });
    const e2 = mvac(THREE, MM.kesit, MV); e2.position.y = k2.y0 + MV.boy.v; g.add(e2);
    g.add(donel(THREE, prof, kapM, 64, Math.PI, Math.PI));
    g.userData.sivilar = [{ s: sv[0], P: Prp, sira: 0 }, { s: sv[1], P: Plx, sira: 0 }, { s: sv[2], P: P2rp, sira: 1 }, { s: sv[3], P: P2lx, sira: 1 }];
    g.userData.ayrilan = [{ sira: 0, mesafe: 26, parcalar: [...altParca, sv[0].grup, sv[1].grup, e1] }];   // MECO'da 1. kademe kesiti düşer
    g.userData.kademeSayisi = 2;
    g.userData.etiketler = [
      { id: 'k-lox', ad: 'LOX tankı (1. kademe)', alt: 'üstte · ortak perdeli', yerel: [-R * 0.5, 28, -R * 0.3] },
      { id: 'k-copv', ad: 'Helyum COPV', alt: 'LOX içinde (gösterim)', yerel: [1.05 * Math.sin(4.8), s1y1 - 3.2, 1.05 * Math.cos(4.8)] },
      { id: 'k-rp1', ad: 'RP-1 tankı', alt: 'altta', yerel: [-R * 0.5, 9.5, -R * 0.3] },
      { id: 'k-boru', ad: 'LOX iniş borusu', alt: 'yakıt tankının içinden (gösterim)', yerel: [0, 8, 0] },
      { id: 'k-s2', ad: '2. kademe tankları', alt: 'LOX / RP-1 (yerleşim varsayım)', yerel: [-R * 0.5, s2gor + 4, -R * 0.3] },
      { id: 'k-mvac', ad: 'MVac lülesi', alt: 'ε = 165 · ara kademe içinde', yerel: [0, k2.y0 + 1.2, -1.2] },
    ];
    kesitG = g; return g;
  }

  return { grup: kok, parcalar: { s1, s1P, s2, yuk }, itki: { s1: itki1, s2: itki2 }, motorlar: { ML, MVg }, etiketler, uygula, kesit, boy: F.toplamBoy.v, R, isik, s2Taban };
}
