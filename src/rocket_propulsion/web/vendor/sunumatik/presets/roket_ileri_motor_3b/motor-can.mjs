/* motor-can.mjs — ÇİFT ÇAN ve UZAYAN LÜLE (RL10B-2 sınıfı): donanım + iç akış + plüm.
 *
 * Fizik model.mjs'ten (ciftcan, ciftcanAyrilma, uzayan, uzayanAcik) ve roket_3b_ortak/plum.mjs plumDurumu'ndan; burada
 * yalnız çizim. Lüle içi akış halkaPlum ile (iç sınır 0, dış sınır duvar) çizilir; dış plüm paylaşılan plumKur.
 * Ayrılmış akışta plüm ayrılma kesitinden başlar (çift çanda dönüm noktası, uzayan lülede Summerfield kesiti).
 *
 * Besleme: `besleme` grubu, yerel orijin enjektör kubbesinin tepesi (gimbal altı), +Y yukarı. parca = true (tek motorlu
 * sahne): besleme.mjs gucBasiYan (parça kütüphanesi; çift çanda J-2 düzeni, uzayanda RL10 genleştirici düzeni, GG yok)
 * ve tvcKur (gimbal + iki EMA eyleyici; motor `salinan` grubuyla gimbal haçı çevresinde döner, tırmanışta ±2° yalpa —
 * gösterim). parca = false (karşılaştırma): basit yer tutucular. */
import { kalinDuvarDonel } from '../roket_3b_ortak/malzeme.mjs';
import { plumKur, plumDurumu } from '../roket_3b_ortak/plum.mjs';
import { yakinsakKontur, konturR, SUMMERFIELD } from '../roket_motor_ortak/fizik.mjs';
import { KESIT, kesikMi, doku, daireDizisi, civataHalkasi, flansCifti, kaynak, bant, korukluHat, orguluHat, dikme, manifold, boru, tupluMalz, isilMalz, sicakIsik, donel, otele, yProf, simitGeo } from './parcalar.mjs';
import { halkaPlumKur, ornekle } from './plum-ileri.mjs';
import { parcaNoktasi } from './motor-aerospike.mjs';
import * as MD from './model.mjs';
import { gucBasiYan, tvcKur, yalpaHesap } from './besleme.mjs';

const aciK = (kesit) => ({ aci: kesit ? KESIT.aci : Math.PI * 2, bas: kesit ? KESIT.bas : 0 });

/** Enjektör kubbesi ve flanş; parca = false iken gimbal, iki TVC dikmesi ve basit güç başı (yer tutucu) da.
 *  parca = true iken gimbal/eyleyiciler (tvcKur) ve güç başı (gucBasiYan) çağıran tarafta kurulur; oda kulakları kalır. */
export function ustYapi(THREE, M, { yEnj, rc, t, kesit = false, s = 1, parca = false }) {
  const g = new THREE.Group();
  const R = rc + t;
  g.add(flansCifti(THREE, { r0: R - 0.004 * s, r1: R + 0.05 * s, y: yEnj + 0.02 * s, h: 0.018 * s, n: 28, malz: M.paslanmaz, civataMalz: M.titanyum, contaMalz: M.kaucuk, kesit }));
  const kub = [[yEnj + 0.04 * s, R + 0.03 * s], [yEnj + 0.07 * s, R + 0.02 * s], [yEnj + 0.12 * s, R * 0.82], [yEnj + 0.17 * s, R * 0.5], [yEnj + 0.195 * s, R * 0.22], [yEnj + 0.2 * s, 0.001]];
  g.add(donel(THREE, kub, M.paslanmaz, { kesit }));
  if (kesit) g.add(donel(THREE, otele(kub, -0.008 * s), M.paslanmaz, { kesit, ice: true }));
  /* oksitleyici girişi (kubbe tepesi, dirsek) + gimbal */
  const yTop = yEnj + 0.2 * s;
  if (parca) {
    for (const phi of [Math.PI * 0.75, Math.PI * 1.25]) {   // eyleyici kulakları (motor tarafı)
      if (kesikMi(phi, kesit)) continue;
      const kul = new THREE.Mesh(new THREE.BoxGeometry(0.03 * s, 0.05 * s, 0.05 * s), M.titanyum); kul.position.set(Math.sin(phi) * (R + 0.01 * s), yEnj - 0.12 * s, Math.cos(phi) * (R + 0.01 * s)); kul.rotation.y = phi; g.add(kul);
    }
    return { grup: g, besleme: null, yTop, R };
  }
  const gim = new THREE.Group(); gim.position.y = yTop;
  gim.add(donel(THREE, [[0, 0.09 * s], [0.04 * s, 0.09 * s], [0.06 * s, 0.06 * s], [0.12 * s, 0.05 * s]], M.titanyum));
  const kure = new THREE.Mesh(new THREE.SphereGeometry(0.055 * s, 32, 16), M.paslanmaz); kure.position.y = 0.15 * s; gim.add(kure);
  for (const k of [-1, 1]) { const kl = new THREE.Mesh(new THREE.BoxGeometry(0.03 * s, 0.1 * s, 0.09 * s), M.titanyum); kl.position.set(k * 0.07 * s, 0.15 * s, 0); gim.add(kl); }
  const ust = new THREE.Mesh(new THREE.BoxGeometry(0.34 * s, 0.03 * s, 0.34 * s), M.aluminyum); ust.position.y = 0.22 * s; gim.add(ust);
  g.add(gim);
  g.add(orguluHat(THREE, [[0.0, yTop + 0.06 * s, 0.12 * s], [0.0, yTop + 0.02 * s, 0.24 * s], [0.0, yEnj + 0.16 * s, R * 0.55]], 0.03 * s, M.paslanmaz, M.paslanmaz));
  /* TVC eyleyicileri: tavan çerçevesinden oda gövdesindeki kulaklara */
  for (const phi of [Math.PI * 0.75, Math.PI * 1.25]) {
    if (kesikMi(phi, kesit)) continue;
    const ax = Math.sin(phi), az = Math.cos(phi);
    g.add(dikme(THREE, [ax * 0.16 * s, yTop + 0.2 * s, az * 0.16 * s], [ax * (R + 0.035 * s), yEnj - 0.12 * s, az * (R + 0.035 * s)], 0.022 * s, M.paslanmaz, M.titanyum));
    const kul = new THREE.Mesh(new THREE.BoxGeometry(0.03 * s, 0.05 * s, 0.05 * s), M.titanyum); kul.position.set(ax * (R + 0.01 * s), yEnj - 0.12 * s, az * (R + 0.01 * s)); kul.rotation.y = phi; g.add(kul);
  }
  const besleme = new THREE.Group(); besleme.name = 'besleme'; besleme.position.y = yTop;
  const pompa = (x, z, r, malz) => { const p = donel(THREE, [[0.0, r * 0.6], [0.04 * s, r], [0.18 * s, r], [0.22 * s, r * 0.7], [0.28 * s, r * 0.45]], malz); p.position.set(x, -0.05 * s, z); besleme.add(p);
    const sal = new THREE.Mesh(new THREE.TorusGeometry(r * 1.05, r * 0.3, 14, 48), M.paslanmaz); sal.rotation.x = Math.PI / 2; sal.position.set(x, 0.04 * s, z); besleme.add(sal); };
  pompa(-0.3 * s, -0.12 * s, 0.075 * s, M.inconel); pompa(0.3 * s, -0.12 * s, 0.065 * s, M.paslanmaz);
  besleme.userData.baglanti = { aciklama: 'yerel 0: enjektör kubbesi tepesi (gimbal altı); pompalar x = ±0,3·s, z = −0,12·s', olcek: s };
  besleme.traverse(o => { if (o.isMesh) { o.castShadow = true; o.receiveShadow = true; } });
  g.add(besleme);
  return { grup: g, besleme, yTop, R };
}

/** Kubbe yüzeyinde bir giriş noktası ve dışa-yukarı yönü (ustYapi kubbe profili, y = yEnj + 0,16·s). */
function kubbeGirisi(yEnj, R, s, phi, yTop) {
  const r = 0.564 * R;
  return { p: [r * Math.sin(phi), yEnj + 0.16 * s - yTop, r * Math.cos(phi)], d: [0.6 * Math.sin(phi), 0.8, 0.6 * Math.cos(phi)] };
}

/** Lüle içi akış ışıması (halkaPlum): duvar profilinden [x, r] örnekleri. */
function icAkis(THREE, { ref, L, kontur, yakit = 'hidrolox', parlak = 0.3, adim = 40 }) {
  /* vekil yüzey duvarın %1 içinden: ön yüz lülenin arka iç duvarının önünde kalır (bkz. plum-ileri.mjs vekil) */
  const vekil = kontur.filter(p => p[0] >= 0).map(([x, r]) => [x, r * 0.99]);
  return halkaPlumKur(THREE, { L, R: ref * 1.05, ref, yakit, parlak, adim, vekil });
}

/* ═════════════ ÇİFT ÇAN ═════════════ */
export function kurCiftcan(THREE, M, { kesit = false, adim = 48, parca = true } = {}) {
  const geo = MD.ciftcan(), rt = 0.1, t = 0.016;
  const grup = new THREE.Group(), salinan = new THREE.Group(), donanim = new THREE.Group(); grup.add(salinan); salinan.add(donanim);
  const yak = geo.yakinsak, xI = geo.xDonum, rI = konturR(geo.kontur, xI);
  const tabanIc = [...yak.pts.map(p => [...p]), ...geo.kontur.filter(p => p[0] > 1e-9 && p[0] <= xI + 1e-9)];
  const uzIc = geo.kontur.filter(p => p[0] >= xI - 1e-9);
  const A = aciK(kesit);
  /* taban çan + oda: rejeneratif soğutma tüplü inconel ceket (gösterim) */
  const isil1 = isilMalz(THREE, tupluMalz(THREE, M.inconel, { n: 160, aci: A.aci, guc: 0.8 }), [[-xI, 620], [-0.3, 700], [0, 820], [0.25, 760]]);
  donanim.add(kalinDuvarDonel(THREE, { ic: yProf(tabanIc), kalinlik: t, ...A, seg: 160, malz: isil1.malz, kesitMalz: M.kesit, icMalz: M.bakir }));
  /* uzantı: radyatif soğutmalı niyobyum alaşımı (gösterim) — akış tutununca ısınır */
  const isil2 = isilMalz(THREE, M.niyobyum, [[-geo.L, 950], [-(xI + geo.L) / 2, 1250], [-xI, 1450]], { guc: 0 });
  donanim.add(kalinDuvarDonel(THREE, { ic: yProf(uzIc), kalinlik: 0.008, ...A, seg: 160, malz: isil2.malz, kesitMalz: M.kesit }));
  /* dönüm noktası bağlantısı: flanş çifti + kaynak dikişleri + takviye bantları */
  donanim.add(flansCifti(THREE, { r0: rI + t * 0.6, r1: rI + 0.06, y: -xI, h: 0.016, n: 40, malz: M.inconel, civataMalz: M.paslanmaz, contaMalz: M.kaucuk, kesit }));
  for (const f of [0.35, 0.62, 0.86]) { const x = xI + (geo.L - xI) * f; donanim.add(bant(THREE, { r: konturR(geo.kontur, x) + 0.008, y: -x, h: 0.035, t: 0.01, malz: M.titanyum, kesit })); }
  donanim.add(kaynak(THREE, { r: konturR(geo.kontur, 0.28) + t, y: -0.28, kalin: 0.004, malz: M.inconel, kesit }));
  /* soğutucu manifoldları: giriş (dönüm önü) ve çıkış (oda üstü), hat ile bağlı */
  const xM = xI * 0.82, rM = konturR(geo.kontur, xM) + t + 0.035;
  donanim.add(manifold(THREE, { R: rM, r: 0.03, y: -xM, malz: M.paslanmaz, kesit, n: 36, agizBoy: 0.03, agizR: 0.008, agizYon: 1 }));
  donanim.add(manifold(THREE, { R: yak.rc + t + 0.03, r: 0.026, y: -yak.xEnjektor - 0.08, malz: M.paslanmaz, kesit }));
  const yEnj = -yak.xEnjektor, ust = ustYapi(THREE, M, { yEnj, rc: yak.rc, t, kesit, parca }); donanim.add(ust.grup);
  let besleme = ust.besleme, tvc = null;
  if (parca) {
    const yT = ust.yTop, kut = (r, phi, y) => [r * Math.sin(phi), y - yT, r * Math.cos(phi)], phiY = 1.77 + Math.PI;
    besleme = gucBasiYan(THREE, M, { kesit, s: 1, R: ust.R, cevrim: 'gg', hedef: {
      lox: kubbeGirisi(yEnj, ust.R, 1, 1.9, yT),
      yak: { p: kut(rM, phiY, -xM + 0.03), d: [0, 1, 0], ara: [kut(rM + 0.14, phiY, -xM + 0.45)] },
      ust: 0.22, dokum: -0.8 } });
    besleme.position.y = yT; donanim.add(besleme);
    tvc = tvcKur(THREE, M, { kesit, s: 1, yTop: yT, R: ust.R, yEnj, salinan }); grup.add(tvc.sabit);
  } else {
    const phiH = Math.PI * 1.1;
    donanim.add(korukluHat(THREE, [[Math.sin(phiH) * rM, -xM, Math.cos(phiH) * rM], [Math.sin(phiH) * (rM + 0.12), -xM + 0.3, Math.cos(phiH) * (rM + 0.12)], [Math.sin(phiH) * 0.42, ust.yTop - 0.05, Math.cos(phiH) * 0.42], [-0.3, ust.yTop - 0.04, -0.12]], 0.028, M.inconel));
  }
  /* kontrollü ayrılma halkası: ayrılma çizgisinde duvar içi ince akkor halka (ayrılma kesitinde sıcak gaz–soğuk dönüş akışı) */
  const ayrMalz = new THREE.MeshBasicMaterial({ color: new THREE.Color(1, 0.6, 0.3).multiplyScalar(3), toneMapped: false, transparent: true });
  const ayrHalka = new THREE.Mesh(simitGeo(THREE, rI - 0.004, 0.0045, { kesit, rs: 8 }), ayrMalz); ayrHalka.position.y = -xI; donanim.add(ayrHalka);
  /* ışık (motorla birlikte salınır) */
  const isik1 = sicakIsik(THREE, { renk: 0xffa060, guc: 2.5, mesafe: 2.2, kaynak: 'sıcak gaz ışıması: lüle içi (boğaz → dönüm)' }); isik1.position.set(0, -0.45, 0); salinan.add(isik1);
  const isik2 = sicakIsik(THREE, { renk: 0xffb070, guc: 3, mesafe: 3, kaynak: 'plüm ışıması: çıkış altı' }); isik2.position.set(0, -geo.L - 0.4, 0); salinan.add(isik2);
  /* iç akış + dış plüm */
  const ic = icAkis(THREE, { ref: geo.re, L: geo.L + 0.01, kontur: geo.kontur, parlak: 0.32, adim: Math.min(40, adim) }); salinan.add(ic.mesh);
  const plum = plumKur(THREE, { re: geo.re, uzunluk: geo.re * 9, yakit: 'hidrolox', parlak: 0.6, adim }); salinan.add(plum.mesh);

  const etiketler = [];
  let modYazi = '', xSep = xI;
  etiketler.push({ k: 'taban', ad: 'Taban çan', alt: `ε₁ = ${geo.eps1} · soğutma tüplü`, p: () => new THREE.Vector3(Math.sin(-0.6) * (konturR(geo.kontur, xI * 0.6) + t), -xI * 0.6, Math.cos(-0.6) * (konturR(geo.kontur, xI * 0.6) + t)) });
  etiketler.push({ k: 'donum', ad: 'Dönüm noktası', alt: 'duvar açısı +10° sıçrar', p: () => new THREE.Vector3(Math.sin(-0.4) * (rI + 0.06), -xI, Math.cos(-0.4) * (rI + 0.06)) });
  etiketler.push({ k: 'uzanti', ad: 'Uzantı çanı', alt: `ε = ${geo.eps} · radyatif soğutma`, p: () => { const x = xI + (geo.L - xI) * 0.5, r = konturR(geo.kontur, x); return new THREE.Vector3(Math.sin(-0.5) * r, -x, Math.cos(-0.5) * r); } });
  etiketler.push({ k: 'ayrilma', ad: 'Ayrılma çizgisi', alt: () => modYazi, p: () => new THREE.Vector3(-(konturR(geo.kontur, xSep)) * 0.7, -xSep, -(konturR(geo.kontur, xSep)) * 0.7) });
  if (parca) {
    etiketler.push({ k: 'enj', ad: 'Gimbal ve TVC eyleyicileri', alt: 'kardan yatak · 2 EMA · yalpa ±2° (gösterim)', p: () => tvc.pivot.clone().add(new THREE.Vector3(0, 0, 0.05)) });
    etiketler.push({ k: 'tp', ad: 'Turbopompa · LOX', alt: 'J-2 düzeni · iki turbopompa', p: () => parcaNoktasi(THREE, besleme, 'tpO', 0.08) });
    etiketler.push({ k: 'gg', ad: 'Gaz jeneratörü', alt: 'iki türbini sürer · egzoz atılır', p: () => parcaNoktasi(THREE, besleme, 'gg', 0.03) });
  } else etiketler.push({ k: 'enj', ad: 'Enjektör kubbesi ve gimbal', alt: 'LOX girişi · iki TVC eyleyicisi', p: () => new THREE.Vector3(0, ust.yTop + 0.15, 0.05) });
  const yalpa = {};

  function guncelle({ oz, t: zaman, h, k, azHareket, tirman }) {
    if (parca) { const y = yalpaHesap(yalpa, { t: zaman, tirman, azHareket }); tvc.ayarla(y); besleme.userData.ayarla({ t: zaman, k, azHareket, yunus: y.yunus }); }
    const u = MD.ciftcanAyrilma(h, k);                     // 0: dönümde ayrık, 1: tam çana tutunmuş
    xSep = xI + (geo.L - xI) * u; const rSep = konturR(geo.kontur, xSep);
    ayrHalka.position.y = -xSep; ayrHalka.scale.setScalar(rSep / rI * (1 - 0.006 / rSep));
    ayrMalz.opacity = u >= 0.999 ? 0 : 1; ayrHalka.visible = u < 0.999;
    /* iç akış: boğazdan ayrılma kesitine kadar duvara yaslı */
    const pts = geo.kontur.filter(p => p[0] <= xSep + 1e-9);
    ic.guncelle({ ic: new Array(16).fill(0), dis: ornekle(pts, xSep, r => r * 0.985), span: xSep, A0: rt * rt, elmas: 0, yayil: 0, taban: 0, icKat: 0.35, zaman, gaz: k });
    ic.uniforms.uL.value = xSep;
    /* dış plüm: ayrılma kesitinden, o kesitin alan oranıyla */
    const eps = (rSep / rt) ** 2, d = plumDurumu({ g: MD.G, eps, pc: oz.pc, pa: oz.pa, re: rSep });
    plum.mesh.position.y = -xSep; plum.guncelle(d, { zaman, gaz: 0.7 + 0.3 * k });
    isil2.u.uIsGuc.value = u * (0.6 + 0.4 * k); isil1.u.uIsGuc.value = 0.6 + 0.4 * k;
    isik1.intensity = 6 * (0.6 + 0.4 * k); isik2.intensity = 9 * (0.6 + 0.4 * k);
    modYazi = u < 0.01 ? 'alçak kip: akış dönümde ayrılır' : u > 0.99 ? 'yüksek kip: tam çana tutunur' : 'kip geçişi: ayrılma çıkışa koşuyor';
  }
  return { grup, donanim, besleme, tvc: tvc?.sabit ?? null, cerceve: tvc ? [donanim, tvc.sabit] : null, guncelle, etiketler, kamera: { yon: [1.0, -0.06, 1.0], hedefY: 0 } };
}

/* ═════════════ UZAYAN LÜLE (RL10B-2 sınıfı) ═════════════ */
export function kurUzayan(THREE, M, { kesit = false, adim = 48, parca = true } = {}) {
  const U = MD.uzayan(), rt = U.rt, t = 0.012, A = aciK(kesit);
  const grup = new THREE.Group(), salinan = new THREE.Group(), donanim = new THREE.Group(); grup.add(salinan); salinan.add(donanim);
  const yak = yakinsakKontur({ rt });
  const sabitIc = [...yak.pts.map(p => [...p]), ...U.sabit.filter(p => p[0] > 1e-9)];
  const isil1 = isilMalz(THREE, tupluMalz(THREE, M.inconel, { n: 180, aci: A.aci, guc: 0.8 }), [[-U.x1, 640], [-0.2, 760], [0, 840], [0.2, 760]]);
  donanim.add(kalinDuvarDonel(THREE, { ic: yProf(sabitIc), kalinlik: t, ...A, seg: 192, malz: isil1.malz, kesitMalz: M.kesit, icMalz: M.bakir }));
  donanim.add(bant(THREE, { r: U.re * 0 + konturR(U.ek.pts, U.x1) + t, y: -U.x1 + 0.02, h: 0.04, t: 0.012, malz: M.titanyum, kesit }));
  donanim.add(manifold(THREE, { R: konturR(U.ek.pts, U.x1 * 0.9) + t + 0.03, r: 0.025, y: -U.x1 * 0.9, malz: M.paslanmaz, kesit, n: 40, agizBoy: 0.025, agizR: 0.006, agizYon: 1 }));
  donanim.add(kaynak(THREE, { r: konturR(U.ek.pts, 0.35) + t, y: -0.35, malz: M.inconel, kesit }));
  donanim.add(kaynak(THREE, { r: konturR(U.ek.pts, 0.7) + t, y: -0.7, malz: M.inconel, kesit }));
  const yEnj = -yak.xEnjektor, ust = ustYapi(THREE, M, { yEnj, rc: yak.rc, t, kesit, s: 0.85, parca }); donanim.add(ust.grup);
  let besleme = ust.besleme, tvc = null;
  if (parca) {
    /* RL10 genleştirici düzeni: yakıt soğutma ceketine (boğaz üstü — etek kapalıyken sabit lülenin dışını örter), ceketten
       ısınan H₂ türbinlere, oradan enjektöre (gösterim) */
    const yT = ust.yTop, kut = (r, phi, y) => [r * Math.sin(phi), y - yT, r * Math.cos(phi)], phiY = 1.77 + Math.PI, s = 0.85;
    const yJ = 0.1, rJ = konturR(yak.pts, -yJ) + t + 0.01;
    besleme = gucBasiYan(THREE, M, { kesit, s, R: ust.R, cevrim: 'genlestirici', c: 0.055 * s / 0.85, hedef: {
      lox: kubbeGirisi(yEnj, ust.R, s, 1.9, yT),
      yak: { p: kut(rJ, phiY, yJ), d: [Math.sin(phiY), 0, Math.cos(phiY)], ara: [kut(rJ + 0.16, phiY, yJ + 0.1)] },
      ceket: { p: kut(ust.R, phiY - 0.45, yEnj - 0.05), d: [Math.sin(phiY - 0.45), 0, Math.cos(phiY - 0.45)] },
      enjYak: kubbeGirisi(yEnj, ust.R, s, 2.45, yT),
      ust: 0.2, dokum: -0.7 } });
    besleme.position.y = yT; donanim.add(besleme);
    tvc = tvcKur(THREE, M, { kesit, s, yTop: yT, R: ust.R, yEnj, salinan }); grup.add(tvc.sabit);
  }

  /* iki etek kesiti: karbon–karbon (KAYNAK.rl10), radyatif soğutma — sıcakta akkor (sıcaklıklar gösterim) */
  /* C-C: koyu gri-siyah, mat, 2×2 dimi dokuma normal haritası. Akkor boğaz tarafında (etek üstü) güçlü, çıkışa doğru
   * söner; profil nesne koordinatında (etek açılırken profil eteğe bağlı kalır). Sıcaklıklar gösterim. */
  const ccMalz = M.karbon.clone(); ccMalz.color.set(0x1d1e21); ccMalz.roughness = 0.78; ccMalz.metalness = 0.05;
  { const d = doku(THREE, 'dokuma').clone(); d.needsUpdate = true; d.generateMipmaps = true; d.minFilter = THREE.LinearMipmapLinearFilter; d.anisotropy = 8;
    d.repeat.set(44, 7); ccMalz.normalMap = d; ccMalz.normalScale = new THREE.Vector2(0.4, 0.4); }
  const isilEtek = isilMalz(THREE, ccMalz, [[-U.L, 420], [-U.xA - 0.25, 640], [-U.xA, 900], [-U.x1 - 0.12, 1250], [-U.x1, 1550]], { guc: 0 });
  const etek = (pts) => {
    const g = new THREE.Group();
    g.add(kalinDuvarDonel(THREE, { ic: yProf(pts), kalinlik: 0.007, ...A, seg: 192, malz: isilEtek.malz, kesitMalz: M.kesit }));
    const r0 = pts[0][1];
    g.add(bant(THREE, { r: r0 + 0.007, y: -pts[0][0] - 0.02, h: 0.04, t: 0.014, malz: M.titanyum, kesit }));
    g.add(civataHalkasi(THREE, { r: r0 + 0.02, y: -pts[0][0] - 0.0, n: 36, boyut: 0.006, malz: M.paslanmaz, kesit }));
    const rs = pts.at(-1)[1]; g.add(bant(THREE, { r: rs + 0.007, y: -pts.at(-1)[0] + 0.012, h: 0.024, t: 0.008, malz: M.titanyum, kesit }));
    return g;
  };
  const etekA = etek(U.etekA), etekB = etek(U.etekB); donanim.add(etekA, etekB);
  const l = U.Lext / 2;
  /* açma düzeneği: 3 bilyalı vida mili (üstte motor), etek bileziklerinde somun–kızak */
  const rV = konturR(U.ek.pts, U.L) * 0 + konturR(U.ek.pts, U.xA) + 0.09, yV0 = 0.02, yV1 = -(U.xA + 0.05);
  const disMalz = M.paslanmaz.clone(); disMalz.normalMap = (() => { const c = document.createElement('canvas'); c.width = 4; c.height = 32; const g2 = c.getContext('2d'); for (let y = 0; y < 32; y++) { const v = Math.round(128 + 110 * Math.sin(y / 32 * Math.PI * 2)); g2.fillStyle = `rgb(128,${v},255)`; g2.fillRect(0, y, 4, 1); } const tx = new THREE.CanvasTexture(c); tx.wrapS = tx.wrapT = THREE.RepeatWrapping; tx.repeat.set(1, 260); return tx; })();
  const somunlar = [];
  for (const phi of [Math.PI / 6 + Math.PI * 2 / 3, Math.PI / 6 + Math.PI * 4 / 3, Math.PI / 6]) {
    if (kesikMi(phi, kesit)) continue;
    const x = rV * Math.sin(phi), z = rV * Math.cos(phi);
    donanim.add(boru(THREE, [x, yV0, z], [x, yV1, z], 0.016, disMalz, 16));
    const mot = new THREE.Mesh(new THREE.CylinderGeometry(0.045, 0.045, 0.14, 24), M.siyahBoya); mot.position.set(x, yV0 + 0.08, z); donanim.add(mot);
    const kap = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.05, 0.02, 24), M.aluminyum); kap.position.set(x, yV0 + 0.16, z); donanim.add(kap);
    /* üst bağlantı: oda bileziğine kol */
    donanim.add(dikme(THREE, [x * 0.92, yV0 + 0.02, z * 0.92], [Math.sin(phi) * (yak.rc + 0.05), -yak.xEnjektor - 0.1, Math.cos(phi) * (yak.rc + 0.05)], 0.014, M.aluminyum, M.titanyum));
    const alt = new THREE.Mesh(new THREE.BoxGeometry(0.05, 0.04, 0.05), M.titanyum); alt.position.set(x, yV1, z); donanim.add(alt);
    for (const [et, pts] of [[etekA, U.etekA], [etekB, U.etekB]]) {
      const r0 = pts[0][1] + 0.02, kol = new THREE.Group();
      const so = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.03, 0.06, 6), M.titanyum); so.position.set(x, -pts[0][0] - 0.02, z); kol.add(so);
      kol.add(boru(THREE, [Math.sin(phi) * r0, -pts[0][0] - 0.02, Math.cos(phi) * r0], [x, -pts[0][0] - 0.02, z], 0.012, M.titanyum));
      et.add(kol); somunlar.push(so);
    }
  }
  /* ışıklar, iç akış, plüm */
  const isik1 = sicakIsik(THREE, { renk: 0xffa060, guc: 2.5, mesafe: 2.5, kaynak: 'sıcak gaz ışıması: lüle içi' }); isik1.position.set(0, -0.6, 0); salinan.add(isik1);
  const isik2 = sicakIsik(THREE, { renk: 0xffb070, guc: 3, mesafe: 3.5, kaynak: 'plüm ışıması: çıkış altı' }); salinan.add(isik2);
  const ic = icAkis(THREE, { ref: U.re, L: U.L, kontur: U.ek.pts, parlak: 0.32, adim: Math.min(40, adim) }); salinan.add(ic.mesh);
  const plum = plumKur(THREE, { re: U.re, uzunluk: U.re * 7, yakit: 'hidrolox', parlak: 0.55, adim }); salinan.add(plum.mesh);

  let acik = 1, durumYazi = '';
  const etiketler = [];
  /* çapalar sağ yarıda ve yukarıdan aşağı sıralı: sütun etiketlerinin liderleri kesişmez (sabit üstte, mil altta) */
  etiketler.push({ k: 'sabit', ad: 'Sabit lüle', alt: `ε₁ = ${MD.ondalik(U.eps1, 0)} (boylardan türetildi)`, p: () => { const x = U.x1 * (acik > 0.5 ? 0.45 : 0.12), r = konturR(U.ek.pts, x) + t; return new THREE.Vector3(Math.sin(1.75) * r, -x, Math.cos(1.75) * r); } });   // kapalıyken etek sabit lülenin altını örter: çapa boğaza yakın
  etiketler.push({ k: 'etek', ad: 'Karbon–karbon etek', alt: () => `iki kesit · ${durumYazi}`, p: () => { const x = U.xA + l * 0.4 - (1 - acik) * 2 * l, r = konturR(U.ek.pts, x + (1 - acik) * 2 * l) + 0.01; return new THREE.Vector3(Math.sin(1.75) * r, -x, Math.cos(1.75) * r); } });
  etiketler.push({ k: 'vida', ad: 'Bilyalı vida milleri', alt: '3 mil · üstte elektrik motoru', p: () => new THREE.Vector3(rV * Math.sin(Math.PI / 6 + Math.PI * 2 / 3), Math.max(yV1 * 0.85, -U.x1 * 0.95), rV * Math.cos(Math.PI / 6 + Math.PI * 2 / 3)) });
  if (parca) {
    etiketler.push({ k: 'enj', ad: 'Gimbal ve TVC eyleyicileri', alt: 'kardan yatak · 2 EMA · yalpa ±2° (gösterim)', p: () => tvc.pivot.clone().add(new THREE.Vector3(0, 0, 0.05)) });
    etiketler.push({ k: 'tp', ad: 'Turbopompa · LH₂', alt: 'genleştirici çevrim: ısınmış H₂ türbini döndürür', p: () => parcaNoktasi(THREE, besleme, 'tpY', 0.07) });
    etiketler.push({ k: 'mov', ad: 'Ana LOX vanası', alt: 'pnömatik küresel vana · açık', p: () => parcaNoktasi(THREE, besleme, 'mov', 0.03) });
  } else etiketler.push({ k: 'enj', ad: 'Oda, enjektör ve gimbal', alt: 'RL10B-2 sınıfı (gösterim)', p: () => new THREE.Vector3(0, ust.yTop + 0.12, 0.05) });
  const yalpa = {};

  function guncelle({ oz, t: zaman, h, k, azHareket, tirman }) {
    if (parca) { const y = yalpaHesap(yalpa, { t: zaman, tirman, azHareket }); tvc.ayarla(y); besleme.userData.ayarla({ t: zaman, k, azHareket, yunus: y.yunus }); }
    acik = MD.uzayanAcik(h, k);
    etekA.position.y = (1 - acik) * l; etekB.position.y = (1 - acik) * 2 * l;
    const tam = acik > 0.999;
    /* akışın çıktığı kesit: etek açılmadıysa sabit lüle çıkışı; ayrılma varsa Summerfield kesiti */
    const epsCik = tam ? U.eps : U.eps1;
    const d0 = plumDurumu({ g: MD.G, eps: epsCik, pc: oz.pc, pa: oz.pa, re: tam ? U.re : konturR(U.ek.pts, U.x1) });
    const rCik = d0.reEtkin ?? (tam ? U.re : konturR(U.ek.pts, U.x1));
    let xCik = tam ? U.L : U.x1;
    if (d0.ayrilma) { for (let i = 1; i < U.ek.pts.length; i++) if (U.ek.pts[i][1] >= rCik) { xCik = U.ek.pts[i][0]; break; } }
    plum.mesh.position.y = -xCik; plum.guncelle(d0, { zaman, gaz: 0.7 + 0.3 * k });
    const pts = U.ek.pts.filter(p => p[0] <= xCik + 1e-9);
    ic.guncelle({ ic: new Array(16).fill(0), dis: ornekle(pts, xCik, r => r * 0.985), span: xCik, A0: rt * rt, elmas: 0, yayil: 0, taban: 0, icKat: 0.35, zaman, gaz: k });
    ic.uniforms.uL.value = xCik;
    isik2.position.set(0, -xCik - 0.5, 0);
    isilEtek.u.uIsGuc.value = (tam ? 1 : 0) * (0.6 + 0.4 * k); isil1.u.uIsGuc.value = 0.6 + 0.4 * k;
    isik1.intensity = 6 * (0.6 + 0.4 * k); isik2.intensity = 9 * (0.6 + 0.4 * k);
    durumYazi = acik < 0.01 ? 'kapalı (yukarıda)' : tam ? 'açık, ε = 280' : `açılıyor %${Math.round(acik * 100)}`;
  }
  return { grup, donanim, besleme, tvc: tvc?.sabit ?? null, cerceve: tvc ? [donanim, tvc.sabit] : null, guncelle, etiketler, kamera: { yon: [1.0, 0.1, 1.05], hedefY: 0 }, acik: () => acik };
}
