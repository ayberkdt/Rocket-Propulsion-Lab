/* soyuz.mjs — SOYUZ-2.1a 3B modeli: dört konik yan itici (RD-107A: 4 oda + 2 vernier, hava dümenli kanat), dar belli çekirdek
 * (RD-108A: 4 oda + 4 vernier), kafes ara kademe, 3. kademe (RD-0110, atılan kuyruk bölümü), kaporta; rampa destek kolları.
 *
 * Boylar arac-veri.mjs SOYUZ'dan (kaynaklı): toplam 46,3 · çekirdek 27,1 / Ø 2,95 · itici 19,6 / Ø 2,68 · 3. kademe 6,7 / Ø 2,66 · açıklık 10,3.
 * Çekirdek bel çapı, itici koni başlangıcı, kanat ölçüleri GÖSTERİM/VARSAYIM. İtici konisi çekirdeğe doğru KAYDIRILIR (motorlar düşey kalır):
 * itici ucu çekirdeğin genişleyen omzunun altındaki yuvaya oturur. Logo ve yazı YOK.
 * Motor bağlantı grupları:
 *   'itki:çekirdek'      y = 2,865 (RD-108A tepe halkası), ölçek 1
 *   'itki:itici-<B|V|G|D>' itici tabanına göre y = 2,578 (RD-107A), ölçek 1
 *   'itki:3. kademe'     y = 29,6 (RD-0110), ölçek 1 */
import { SOYUZ as S, yiginKonumlari } from './arac-veri.mjs';
import { boyaDokusu, boyaliMalz, kabuk, donel, ornekci, cubukKafes, halkaKafes, tankProfil, sivi } from './parca.mjs';
import { kalinDuvarDonel } from '../roket_3b_ortak/malzeme.mjs';
import { rd107, rd0110, plumBagla } from './motor.mjs';
import { dumanKur } from './ortam.mjs';

const GRI = '#93a9a4';   // açık gri-yeşil fabrika boyası (gösterim)

export function soyuzKur(THREE, M, MM) {
  const Y = Object.fromEntries(yiginKonumlari(S).map(p => [p.id, p]));
  const Rmax = S.yigin[0].cap.v / 2, Rbel = S.cekirdekBel.v / 2, R3 = S.yigin[1].cap.v / 2, Rk = S.yigin[2].cap.v / 2;
  const Ri = S.yanItici.cap.v / 2, Li = S.yanItici.boy.v;
  const kok = new THREE.Group(); kok.name = 'arac:Soyuz-2.1a';
  const cek = new THREE.Group(); cek.name = 'kademe:çekirdek';
  const ust = new THREE.Group(); ust.name = 'yığın:3. kademe + kaporta';
  kok.add(cek, ust);
  const buzlu = [];
  const boya = (o) => { const b = boyaDokusu(THREE, { taban: GRI, cizgiler: { renk: 'rgba(0,0,0,0.15)', ...(o.cizgi ?? {}) }, kir: 0.35, ...o }); return b; };
  const malz = (o, buz = 0) => { const b = boya(o), m = boyaliMalz(THREE, M.beyazBoya, b); m.clearcoat = 0.12; if (buz) buzlu.push([m, b, boya({ ...o, buz })]); return m; };
  const civataGeo = new THREE.CylinderGeometry(0.02, 0.02, 0.03, 6), civata = ornekci(THREE, civataGeo, M.paslanmaz), civata3 = ornekci(THREE, civataGeo, M.paslanmaz);   // çekirdek / 3. kademe ayrı

  /* ═══ çekirdek (Blok A): dar bel → genişleyen omuz (LOX) → hafif daralan tepe ═══ */
  const ePr = S.motor['RD-108A'], yA1 = Y['çekirdek (Blok A)'].y1;
  const omuz0 = 18.6, omuz1 = 21.6, ust0 = 25.4;
  const altM = malz({ cizgi: { yatay: [0.3, 0.62, 0.9], dikey: 6, percin: { satirlar: [0.3, 0.62], n: 220 } }, tohum: 91 }, 0.35);
  const ustM = malz({ cizgi: { yatay: [0.25, 0.75], dikey: 8 }, tohum: 92 }, 0.5);
  cek.add(donel(THREE, [[ePr.boy.v - 0.15, 0.95], [ePr.boy.v + 0.4, Rbel], [omuz0, Rbel]], altM, 72));
  cek.add(donel(THREE, [[omuz0, Rbel], [omuz1, Rmax], [ust0, Rmax], [yA1, R3]], ustM, 72));
  for (const y of [omuz0, omuz1, ust0]) civata.halka(y === omuz0 ? Rbel + 0.01 : Rmax + 0.01, y, 140);
  const kanal = new THREE.Mesh(new THREE.BoxGeometry(0.22, omuz0 - 4, 0.1), M.siyahBoya); kanal.position.set(0, (omuz0 + 4) / 2, Rbel + 0.04); cek.add(kanal);
  const itkiC = new THREE.Group(); itkiC.name = 'itki:çekirdek'; itkiC.position.y = ePr.boy.v; cek.add(itkiC);
  itkiC.userData.baglanti = { konum: [0, ePr.boy.v, 0], olcek: 1 };
  const RD108 = rd107(THREE, MM.cek, ePr, { vernierAdet: 4, kumeYar: 0.42, tur: 'RD-108A' }); RD108.rotation.y = Math.PI / 4; itkiC.add(RD108);

  /* ═══ dört yan itici: düşey gövde + çekirdeğe kaydırılmış koni + uçta LOX tahliye valfi; dışta kanat + hava dümeni ═══ */
  const Rb = S.aciklik.v / 2 - Ri - 0.62;               // itici ekseni (taban): açıklık = 2 (Rb + Ri + kanat taşması 0,62)
  const yKoni = 7.4, ucY = Li - 0.15, ucR = Rbel + 0.2, kay = Rb - ucR;
  const kaydir = (geo) => { const p = geo.attributes.position; for (let i = 0; i < p.count; i++) { const y = p.getY(i); if (y > yKoni) p.setX(i, p.getX(i) - kay * Math.min(1, (y - yKoni) / (ucY - yKoni))); } p.needsUpdate = true; geo.computeVertexNormals(); };
  const iticiM = malz({ cizgi: { yatay: [0.22, 0.45], dikey: 6 }, tohum: 93 }, 0);
  const koniM = malz({ cizgi: { yatay: [0.3, 0.6], dikey: 8, percin: { satirlar: [0.3, 0.6], n: 200 } }, tohum: 94 }, 0.45);
  const iticiler = [], ad = ['B', 'V', 'G', 'D'];
  const eIt = S.motor['RD-107A'];
  for (let i = 0; i < 4; i++) {
    const f = i * Math.PI / 2 + Math.PI / 4;
    /* mafsal: alt iç bağlantı (çekirdeğe yakın) — ayrılmada itici bunun çevresinde dışa döner */
    const mafsal = new THREE.Group(); mafsal.name = 'mafsal:' + ad[i]; mafsal.rotation.y = f; kok.add(mafsal);
    const piv = new THREE.Group(); piv.position.set(0, 3.0, Rbel + 0.25); mafsal.add(piv);
    const it = new THREE.Group(); it.name = 'itici:' + ad[i]; it.position.set(0, -3.0, Rb - Rbel - 0.25); piv.add(it);
    /* gövde yerel ekseninde kurulur, +X çekirdekten uzağa olsun diye −90° döndürülür (kaydırma −X yönünde) */
    const gov = new THREE.Group(); gov.rotation.y = -Math.PI / 2; it.add(gov);
    const alt = donel(THREE, [[eIt.boy.v - 0.3, 1.05], [eIt.boy.v + 0.2, Ri], [yKoni, Ri]], iticiM, 56);
    const koni = donel(THREE, [[yKoni, Ri], [ucY - 0.6, 0.34], [ucY - 0.25, 0.2], [ucY, 0.16], [Li, 0.001]], koniM, 56, 0, Math.PI * 2);
    koni.geometry = koni.geometry.toNonIndexed ? koni.geometry : koni.geometry; kaydir(koni.geometry);
    gov.add(alt, koni);
    /* uç bağlantı pimi (bilyeli mafsal) çekirdeğe doğru */
    const pim = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.07, 0.5, 10), M.paslanmaz); pim.rotation.z = Math.PI / 2; pim.position.set(-kay - 0.1, ucY - 0.3, 0); gov.add(pim);
    /* kanat + hava dümeni (dışta) */
    const sh = new THREE.Shape(); sh.moveTo(0, 0.5); sh.lineTo(0, 3.6); sh.lineTo(0.62, 1.2); sh.lineTo(0.62, 0.5); sh.closePath();
    const fg = new THREE.ExtrudeGeometry(sh, { depth: 0.08, bevelEnabled: false }); fg.translate(0, 0, -0.04);
    const fin = new THREE.Mesh(fg, iticiM); fin.position.x = Ri - 0.02; fin.castShadow = true; gov.add(fin);
    const dumen = new THREE.Mesh(new THREE.BoxGeometry(0.55, 0.6, 0.05), M.siyahBoya); dumen.position.set(Ri + 0.33, 0.2, 0); gov.add(dumen);
    const ti = new THREE.Group(); ti.name = 'itki:itici-' + ad[i]; ti.position.y = eIt.boy.v; gov.add(ti);
    ti.userData.baglanti = { konum: [0, eIt.boy.v, 0], olcek: 1, not: 'itici yerel ekseni (taban = itici lüle çıkışı)' };
    const e = rd107(THREE, MM.itici, eIt, { vernierAdet: 2, kumeYar: 0.42 }); e.rotation.y = 0; ti.add(e);
    const tahliye = dumanKur(THREE, { n: 18, yayilma: 5, yatay: 0.55, omur: 1.6, boy0: 0.4, boy1: 2.8, renk: [0.86, 0.88, 0.9], tohum: 40 + i, dogum: 1.4, yukselme: 0 });
    tahliye.u.uOpak.value = 0.42; tahliye.u.uOrtam.value = 0.45; tahliye.mesh.visible = false; kok.add(tahliye.mesh);
    const ucNokta = new THREE.Object3D(); ucNokta.position.set(-kay, ucY, 0); gov.add(ucNokta);
    iticiler.push({ mafsal, piv, it, e, tahliye, ucNokta, f });
  }

  /* ═══ kafes ara kademe + 3. kademe (Blok I) ═══ */
  const k3 = Y['3. kademe (Blok I)'], kaf1 = k3.y0 + 1.05, kuy1 = kaf1 + 1.15;
  const kafM = new THREE.MeshStandardMaterial({ color: 0x2c2e30, roughness: 0.6, metalness: 0.6 });
  ust.add(cubukKafes(THREE, halkaKafes(R3 - 0.05, k3.y0, R3 - 0.05, kaf1, 14), 0.045, kafM, 8));
  const halkaM = M.aluminyum;
  for (const y of [k3.y0 + 0.04, kaf1 - 0.04]) { const h = new THREE.Mesh(new THREE.TorusGeometry(R3 - 0.05, 0.06, 8, 72), halkaM); h.rotation.x = Math.PI / 2; h.position.y = y; ust.add(h); }
  const kuyruk = [];
  for (let i = 0; i < 3; i++) {
    const p = new THREE.Group(); p.rotation.y = i * 2.094; ust.add(p);
    const pan = kabuk(THREE, { r0: R3, y0: kaf1, y1: kuy1, malz: malz({ cizgi: { yatay: [0.5], dikey: 3 }, tohum: 95 + i }), bas: 0.02, aci: 2.094 - 0.04, seg: 32 });
    p.add(pan); kuyruk.push(p);
  }
  ust.add(kabuk(THREE, { r0: R3, y0: kuy1, y1: k3.y1, malz: malz({ cizgi: { yatay: [0.15, 0.5, 0.85], dikey: 6 }, tohum: 98 }, 0.6), seg: 72 }));
  civata3.halka(R3 + 0.01, kuy1, 140);
  const e3 = S.motor['RD-0110'];
  const itki3 = new THREE.Group(); itki3.name = 'itki:3. kademe'; itki3.position.y = kuy1 + 0.3; ust.add(itki3);
  itki3.userData.baglanti = { konum: [0, kuy1 + 0.3, 0], olcek: 1 };
  const RD0110 = rd0110(THREE, MM.ucuncu, e3); itki3.add(RD0110);

  /* ═══ kaporta (iki yarı) + temsilî yük ═══ */
  const kap = Y['kaporta + yük'], a1 = kap.y0 + 0.8, sil1 = kap.y1 - 4.6;
  const prof = [[kap.y0, R3], [a1, Rk], [sil1, Rk]];
  for (let i = 1; i <= 14; i++) { const s = i / 14, x = (kap.y1 - sil1) * s; prof.push([sil1 + x, i === 14 ? 0.001 : Math.max(0.2, Rk * Math.sqrt(Math.max(0, 1 - s ** 2.1)))]); }
  const kapM = malz({ taban: '#b3c1c0', cizgi: { yatay: [0.1, 0.62], dikey: 2, kalin: 3 }, tohum: 99 });
  const yarilar = [];
  for (const s of [1, -1]) {
    const pivot = new THREE.Group(); pivot.position.set(s * R3, kap.y0, 0); ust.add(pivot);
    const y = donel(THREE, prof, kapM, 64, s > 0 ? 0 : Math.PI, Math.PI); y.position.set(-s * R3, -kap.y0, 0); pivot.add(y);
    const ic = donel(THREE, prof.map(([a, r]) => [a, Math.max(0.001, r - 0.04)]), new THREE.MeshStandardMaterial({ color: 0x7c7e80, roughness: 0.85, side: THREE.BackSide }), 40, s > 0 ? 0 : Math.PI, Math.PI); ic.position.copy(y.position); pivot.add(ic);
    yarilar.push({ pivot, s });
  }
  const yuk = new THREE.Group(); yuk.name = 'temsilî yük';
  yuk.add(kabuk(THREE, { r0: 1.2, y0: k3.y1 + 0.3, y1: k3.y1 + 4.2, malz: M.altinFolyo, acik: false, seg: 48 }));
  yuk.add(kabuk(THREE, { r0: 1.2, r1: 0.6, y0: k3.y1 + 4.2, y1: k3.y1 + 6.4, malz: M.beyazBoya, acik: false, seg: 48 }));
  ust.add(yuk);
  cek.add(civata.kur()); ust.add(civata3.kur());

  /* ═══ plümler ve ışık ═══ */
  const C = (re) => ({ re, eps: ePr.eps.v, pc: ePr.pc.v, yakit: 'kerolox', parlak: 0.4, adim: 36 });
  const pCek = plumBagla(THREE, Object.assign(new THREE.Object3D(), { name: 'cikis' }), { ...C(0.84), uzunluk: 30, parlak: 0.22 }); const oC = new THREE.Group(); oC.add(pCek.mesh); cek.add(oC);
  const pIt = iticiler.map(t => { const p = plumBagla(THREE, Object.assign(new THREE.Object3D(), { name: 'cikis' }), { ...C(0.84), uzunluk: 28, adim: 32 }); const o = new THREE.Group(); o.add(p.mesh); t.it.add(o); return p; });
  const p3 = plumBagla(THREE, RD0110, { re: 0.42, eps: e3.eps.v, pc: e3.pc.v, yakit: 'kerolox', uzunluk: 16, parlak: 0.2, adim: 32 });
  const isik = new THREE.PointLight(0xff9c50, 0, 0, 1.6); isik.position.set(0, -3, 0); isik.userData.source = 'RD-107A / RD-108A plüm ışıması'; kok.add(isik);
  const isik3 = new THREE.PointLight(0xffb070, 0, 0, 1.8); isik3.position.set(0, k3.y0 - 1, 0); isik3.userData.source = 'RD-0110 plümü (sıcak ayrılmada kafesin içinden)'; ust.add(isik3);

  /* ═══ rampa destek kafesleri ("lale"): dört kafes kiriş alev deliğinin kenarında menteşeli, aracı belinden (itici uçlarıyla
     çekirdeğin buluştuğu bölge) taşır; kalkışta araç ağırlığı kalkınca kendi ağırlıklarıyla dışa, geriye düşerler.
     Kaynak: RSW_R7 ("tulip-like trusses … holding the vehicle at its waist … fall back under force of gravity").
     Kafes kesiti, menteşe yeri (r = 6,5 m) ve tutma yüksekliği (≈ 17 m) GÖSTERİMDİR. ═══ */
  const kollar = new THREE.Group(); kollar.name = 'destek kafesleri (lale)';
  const kolM = new THREE.MeshStandardMaterial({ color: 0x6d7175, roughness: 0.55, metalness: 0.6 }), kolG = [];
  const hY = -2.2, hR = 6.5, tY = 17.0, tR = 2.35;   // menteşe (tabla üstü) ve tutma ucu (araç yereli)
  for (let i = 0; i < 4; i++) {
    const f = i * Math.PI / 2, g = new THREE.Group(); g.rotation.y = f; kollar.add(g);
    const piv = new THREE.Group(); piv.position.set(0, hY, hR); g.add(piv);
    const L = tY - hY, dz = tR - hR, ci = [];
    const P = (u, x, ek = 0) => [x, u * L, u * dz + ek];
    for (const x of [-0.55, 0.55]) ci.push([P(0, x, 0.5), P(1, x * 0.6, 0.2)], [P(0, x, -0.5), P(1, x * 0.6, -0.25)]);   // dört ana dikme
    for (let k = 0; k < 8; k++) {
      const u0 = k / 8, u1 = (k + 1) / 8, w0 = 0.55 - 0.22 * u0, w1 = 0.55 - 0.22 * u1;
      ci.push([P(u0, -w0, 0.5 - 0.3 * u0), P(u1, w1, 0.5 - 0.3 * u1)], [P(u0, w0, -0.5 + 0.25 * u0), P(u1, -w1, -0.5 + 0.25 * u1)]);   // yan çaprazlar
      ci.push([P(u1, -w1, 0.5 - 0.3 * u1), P(u1, w1, 0.5 - 0.3 * u1)], [P(u1, -w1, -0.5 + 0.25 * u1), P(u1, w1, -0.5 + 0.25 * u1)], [P(u0, 0, 0.5 - 0.3 * u0), P(u1, 0, -0.5 + 0.25 * u1)]);
    }
    piv.add(cubukKafes(THREE, ci, 0.13, kolM, 8));
    /* taşıma başlığı: kafes ucunda taban plakası, iki yanak, yanaklar arasında pimle tutulan küresel yatak ve araca bakan yük pabucu
       (itici tepesindeki taşıma noktasına oturur; araç yükselince pabuç ayrılır, kafes geriye düşer). Ölçüler GÖSTERİM. */
    { const by = L - 0.2, bz = dz - 0.15, parca = [];
      const kutu = (b, p, m = kolM) => { const o = new THREE.Mesh(new THREE.BoxGeometry(...b), m); o.position.set(...p); parca.push(o); return o; };
      kutu([1.15, 0.22, 1.25], [0, by - 0.42, bz]);                                   // taban plakası
      for (const sx of [-1, 1]) kutu([0.14, 0.82, 1.05], [sx * 0.46, by, bz]);         // yanaklar
      const pim = new THREE.Mesh(new THREE.CylinderGeometry(0.085, 0.085, 1.16, 14), M.paslanmaz); pim.rotation.z = Math.PI / 2; pim.position.set(0, by + 0.05, bz); parca.push(pim);
      const yat = new THREE.Mesh(new THREE.SphereGeometry(0.27, 20, 14), M.paslanmaz); yat.position.set(0, by + 0.05, bz - 0.12); parca.push(yat);   // küresel yatak
      const pab = new THREE.Mesh(new THREE.CylinderGeometry(0.36, 0.4, 0.16, 24), kolM); pab.rotation.x = Math.PI / 2; pab.position.set(0, by + 0.05, bz - 0.5); parca.push(pab);   // yük pabucu
      const yas = new THREE.Mesh(new THREE.CylinderGeometry(0.3, 0.3, 0.04, 24), M.kaucuk ?? kolM); yas.rotation.x = Math.PI / 2; yas.position.set(0, by + 0.05, bz - 0.6); parca.push(yas);   // temas yastığı
      for (const o of parca) { o.castShadow = true; o.receiveShadow = true; piv.add(o); } }
    const men = new THREE.Mesh(new THREE.CylinderGeometry(0.32, 0.32, 1.6, 16), M.paslanmaz); men.rotation.z = Math.PI / 2; piv.add(men);                  // menteşe mili
    /* menteşe çatalı (sabit, tabla üstünde): iki kulak levhası + taban plakası + mil kapakları; kafes bunun içinde döner */
    for (const sx of [-1, 1]) {
      const kl = new THREE.Mesh(new THREE.BoxGeometry(0.16, 0.95, 1.15), kolM); kl.position.set(sx * 0.92, hY + 0.12, hR); kl.castShadow = kl.receiveShadow = true; g.add(kl);
      const kp = new THREE.Mesh(new THREE.CylinderGeometry(0.2, 0.2, 0.08, 16), M.paslanmaz); kp.rotation.z = Math.PI / 2; kp.position.set(sx * 1.04, hY, hR); g.add(kp);
    }
    { const tp = new THREE.Mesh(new THREE.BoxGeometry(2.3, 0.12, 1.6), kolM); tp.position.set(0, hY + 0.06, hR + 0.5); tp.receiveShadow = true; g.add(tp); }
    kolG.push(piv);
  }

  const etiketler = [
    { id: 'kap', ad: 'Kaporta', alt: 'Ø 3,0 m (varsayım) · 12,5 m (türetilmiş)', nesne: ust, yerel: [Rk, sil1 - 2, 0] },
    { id: 'b3', ad: '3. kademe · RD-0110', alt: '6,7 m · Ø 2,66 m', nesne: ust, yerel: [R3, (kuy1 + k3.y1) / 2, 0] },
    { id: 'kaf', ad: 'Kafes ara kademe', alt: 'sıcak ayrılma: alev kafesten çıkar', nesne: ust, yerel: [-R3, (k3.y0 + kaf1) / 2, 0] },
    { id: 'cek', ad: 'Çekirdek (Blok A) · RD-108A', alt: '27,1 m · Ø 2,95 m · 4 oda + 4 vernier', nesne: cek, yerel: [-Rmax, ust0 - 1.5, 0] },
    { id: 'it', ad: 'Yan itici × 4 · RD-107A', alt: '19,6 m · Ø 2,68 m · 4 oda + 2 vernier', nesne: iticiler[0].it, yerel: [0, 9, Ri] },
    { id: 'uc', ad: 'Konik itici ucu', alt: 'LOX tahliye valfi · bilyeli mafsal', nesne: iticiler[1].it, yerel: [0, ucY - 0.5, 0] },
  ];

  function uygula(d, { zaman = 0, pa = 101325, ortam = 'rampa' } = {}) {
    for (const t of iticiler) {
      t.piv.rotation.x = d.iticiDon;
      t.piv.position.set(0, 3.0 - d.iticiAsagi, Rbel + 0.25 + d.iticiDis);
      t.it.visible = d.iticiDis < 400;
      const v = d.tahliye > 0 && ortam !== 'rampa';
      t.tahliye.mesh.visible = v;
      if (v) { t.ucNokta.getWorldPosition(t.tahliye.u.uKaynak.value); t.tahliye.mesh.parent.worldToLocal(t.tahliye.u.uKaynak.value); t.tahliye.u.uZaman.value = d.g - 118; }
    }
    cek.position.y = -d.cekAyr; cek.visible = d.cekAyr < 400;
    for (const t of iticiler) t.mafsal.position.y = 0;
    for (const { pivot, s } of yarilar) { pivot.rotation.z = -s * d.kaportaAci; pivot.position.x = s * (R3 + d.kaportaAyr); pivot.position.y = kap.y0 - d.kaportaAyr * 0.3; pivot.visible = d.kaportaAyr < 50; }
    kuyruk.forEach((p, i) => { const a = d.kuyrukAyr; p.position.set(Math.sin(i * 2.094 + 1.047) * a * 2.2, -a * a * 1.5, Math.cos(i * 2.094 + 1.047) * a * 2.2); p.rotation.x = 0; p.visible = a < 20; });
    pCek.guncelle(pa, zaman, d.gaz.cekirdek); pIt.forEach(p => p.guncelle(pa, zaman, Math.max(d.gaz.itici, d.iticiIz ?? 0))); p3.guncelle(pa, zaman, d.gaz.ucuncu);
    MM.cek.ic.emissiveIntensity = 2.4 * d.gaz.cekirdek; MM.itici.ic.emissiveIntensity = 2.4 * d.gaz.itici; MM.ucuncu.ic.emissiveIntensity = 2.4 * d.gaz.ucuncu;
    isik.intensity = 550 * Math.max(d.gaz.itici, d.gaz.cekirdek * 0.4); isik3.intensity = 160 * d.gaz.ucuncu;
    kolG.forEach(k => { k.rotation.x = d.kollar * 0.78; });
    kollar.visible = ortam === 'rampa';
    for (const [m, temiz, bz] of buzlu) { const h = d.buz ? bz : temiz; if (m.map !== h.map) { m.map = h.map; m.roughnessMap = h.rough; m.normalMap = h.normal; m.needsUpdate = true; } }
  }

  /* ═══ kesit: çekirdek (LOX üstte geniş omuzda, kerosen altta), bir itici (konik LOX, silindirik kerosen), 3. kademe ═══ */
  let kesitG = null;
  function kesit() {
    if (kesitG) return kesitG;
    const g = new THREE.Group(); g.name = 'kesit:Soyuz';
    const bas = Math.PI / 2, aci = Math.PI * 1.5;
    const tk = (P, grup = g) => { const t = kalinDuvarDonel(THREE, { ic: P, kalinlik: 0.03, malz: M.aluminyum, kesitMalz: M.kesit, bas, aci, seg: 56 }); grup.add(t); return t; };
    const Pke = tankProfil(Rbel - 0.05, 4.6, omuz0 - 1.4, 0.6, 0.6), Plx = [[omuz0 - 0.4, 0.01], [omuz0, Rbel - 0.05], [omuz1, Rmax - 0.05], [ust0, Rmax - 0.05], [yA1 - 0.5, R3 - 0.1], [yA1 - 0.2, 0.01]];
    tk(Pke); tk(Plx);
    const kabM = new THREE.MeshStandardMaterial({ color: 0xc4c8c1, roughness: 0.55, side: THREE.DoubleSide });
    g.add(donel(THREE, [[ePr.boy.v, Rbel + 0.01], [omuz0, Rbel + 0.01], [omuz1, Rmax + 0.01], [ust0, Rmax + 0.01], [yA1, R3 + 0.01]], kabM, 56, bas, aci));
    const h2o2 = new THREE.Mesh(new THREE.TorusGeometry(0.55, 0.22, 12, 32), M.titanyum); h2o2.rotation.x = Math.PI / 2; h2o2.position.y = 3.9; g.add(h2o2);
    const sv = [sivi(THREE, Pke, M.rp1, { bas, aci }), sivi(THREE, Plx, M.lox, { bas, aci })];
    /* bir itici (+X yönündeki, kameraya dönük): koni LOX, silindir kerosen */
    const ig = new THREE.Group(); ig.position.set(Rb, 0, 0); g.add(ig);
    const ib = new THREE.Group(); ig.add(ib);     // +X yönündeki itici: açık çeyreği (+Z…+X) kameraya döner, iç tanklar görünür
    const PiK = tankProfil(Ri - 0.06, 3.3, yKoni - 0.4, 0.5, 0.5), PiL = [[yKoni - 0.2, 0.01], [yKoni, Ri - 0.06], [ucY - 1.2, 0.3], [ucY - 0.9, 0.01]];
    const a = tk(PiK, ib), b = tk(PiL, ib); b.traverse(o => { if (o.isMesh) kaydir(o.geometry); });
    const kabI = donel(THREE, [[2.3, Ri + 0.01], [yKoni, Ri + 0.01], [ucY, 0.18]], kabM, 48, bas, aci); kaydir(kabI.geometry); ib.add(kabI);
    const svi = [sivi(THREE, PiK, M.rp1, { bas, aci }), sivi(THREE, PiL, M.lox, { bas, aci })];
    ib.add(svi[0].grup, svi[1].grup);
    /* 3. kademe tankları */
    const P3a = tankProfil(R3 - 0.06, kuy1 + 0.6, kuy1 + 2.0, 0.5, 0.5), P3b = tankProfil(R3 - 0.06, kuy1 + 2.7, k3.y1 - 0.6, 0.5, 0.5);
    tk(P3a); tk(P3b); g.add(kabuk(THREE, { r0: R3, y0: kuy1, y1: k3.y1, malz: kabM, bas, aci }));
    g.add(cubukKafes(THREE, halkaKafes(R3 - 0.05, k3.y0, R3 - 0.05, kaf1, 14), 0.045, kafM, 8));
    const sv3 = [sivi(THREE, P3a, M.rp1, { bas, aci }), sivi(THREE, P3b, M.lox, { bas, aci })];
    for (const s of [...sv, ...sv3]) g.add(s.grup);
    const ek = rd107(THREE, MM.kesit, ePr, { vernierAdet: 4, kumeYar: 0.42, tur: 'RD-108A' }); ek.position.y = ePr.boy.v; ek.rotation.y = Math.PI / 4; g.add(ek);
    const ei = rd107(THREE, MM.kesit, eIt, { vernierAdet: 2, kumeYar: 0.42 }); ei.position.set(Rb, eIt.boy.v, 0); g.add(ei);
    const e3k = rd0110(THREE, MM.kesit, e3); e3k.position.y = kuy1 + 0.3; g.add(e3k);
    /* kaporta: gövdeyle aynı açık çeyrek (çift yüzlü kabuk) + içinde temsilî yük */
    g.add(donel(THREE, prof, kabM, 56, bas, aci));
    g.add(kabuk(THREE, { r0: 1.2, y0: k3.y1 + 0.3, y1: k3.y1 + 4.2, malz: M.altinFolyo, acik: false, seg: 40 }));
    g.add(kabuk(THREE, { r0: 1.2, r1: 0.6, y0: k3.y1 + 4.2, y1: k3.y1 + 6.4, malz: M.beyazBoya, acik: false, seg: 40 }));
    g.userData.sivilar = [{ s: svi[0], P: PiK, sira: 0 }, { s: svi[1], P: PiL, sira: 0 }, { s: sv[0], P: Pke, sira: 0, oran: 118 / 286 }, { s: sv[1], P: Plx, sira: 0, oran: 118 / 286 }, { s: sv3[0], P: P3a, sira: 1 }, { s: sv3[1], P: P3b, sira: 1 }];
    g.userData.kademeSayisi = 2;
    g.userData.etiketler = [
      { id: 'k-lox', ad: 'Çekirdek LOX tankı', alt: 'geniş omuzda', yerel: [Rmax * -0.4, 23, -Rmax * 0.3] },
      { id: 'k-ker', ad: 'Çekirdek kerosen tankı', alt: 'dar belde', yerel: [-Rbel * 0.4, 11, -Rbel * 0.3] },
      { id: 'k-h2o2', ad: 'H₂O₂ tankı (gösterim)', alt: 'turbopompa gaz üreteci', yerel: [0.0, 3.9, -0.55] },
      { id: 'k-ilox', ad: 'İtici konisi: LOX', alt: 'uçta tahliye valfi', yerel: [Rb - 0.6, 12, 0.3] },
      { id: 'k-iker', ad: 'İtici silindiri: kerosen', alt: 'Ø 2,68 m', yerel: [Rb + 0.2, 5.2, 0.3] },
      { id: 'k-3', ad: '3. kademe tankları', alt: 'yerleşim varsayım', yerel: [-R3 * 0.4, kuy1 + 2.5, -R3 * 0.3] },
    ];
    kesitG = g; return g;
  }

  return { grup: kok, parcalar: { cek, ust, iticiler, kollar }, kollar, itki: { cek: itkiC, ucuncu: itki3 }, etiketler, uygula, kesit, boy: S.toplamBoy.v, R: Rmax, Rb, isik };
}
