/* yanma.mjs — yanma ve ateşleme parçaları: itki odası (rejeneratif soğutmalı gömlek + lüle uzantısı), gaz jeneratörü /
 * ön yakıcı, torç ateşleyici ve TEA-TEB kartuşu (2026-12-04). Eksen: akış −Y (enjektör yüzü y = 0, çıkış aşağıda).
 * Kontur: fizik.mjs yakinsakKontur (oda + yakınsak) ve raoKontur (Rao parabolik yaklaşım, boy %80) — kaynak o dosyada.
 * Alevler katmanlı toplamalı kabuklardır (GÖSTERİM); renkleri çağıranın verdiği durumdan: yanma 0..1, yesil 0..1
 * (TEA-TEB bor yeşili; craft_blocks/ignition-model.mjs yesilPay), flas 0..1 (ignitorFlasi). */
import { kurucu, donelGeo, cylGeoY, civatalar, daireKonum, AKIS_RENK, TAM, kelepce, akisCizgisi, yanRakor, konnektor, boru, emniyetTeli, somunGeo } from './temel.mjs';
import { yakinsakKontur, raoKontur } from '../../roket_motor_ortak/fizik.mjs';
import { isilRenk } from '../malzeme.mjs';

/* (r, y) çoklu çizgisini dış normal boyunca ötele (y aşağı akan kontur için dış = (−dy, dr)) */
function otele(pts, d) {
  return pts.map((p, i) => {
    const a = pts[Math.max(0, i - 1)], b = pts[Math.min(pts.length - 1, i + 1)];
    let dr = b[0] - a[0], dy = b[1] - a[1]; const L = Math.hypot(dr, dy) || 1; dr /= L; dy /= L;
    const k = typeof d === 'function' ? d(i, p) : d;
    return [p[0] - dy * k, p[1] + dr * k];
  });
}
/* iki çizgiden kapalı profil: iç (baştan sona) + dış (sondan başa); uçlar keskin, gövde yumuşak */
function kabukProfil(ic, dis) {
  const p = ic.map(([r, y]) => [r, y, -1]).concat(dis.slice().reverse().map(([r, y]) => [r, y, -1]));
  p[0][2] = 0; p[ic.length - 1][2] = 0; p[ic.length][2] = 0; p[p.length - 1][2] = 0;
  return p;
}
/** Alev: iç içe toplamalı kabuklar (çekirdek parlak, dış soluk). profil(u) → yarıçap, boy L (−Y). Döner: { grup, ayarla } */
export function alev(K, { L, rMax, sekil = (u) => Math.sin(Math.PI * Math.min(1, u * 1.15)) ** 0.7, katman = 3, kes = true } = {}) {
  const { THREE } = K, g = new THREE.Group(), kab = [];
  for (let k = 0; k < katman; k++) {
    const olc = 1 - k * 0.28, p = [];
    for (let i = 0; i <= 16; i++) { const u = i / 16; p.push([Math.max(1e-4, rMax * olc * sekil(u)), -u * L * (1 - k * 0.12)]); }
    const geo = donelGeo(THREE, p.map(([r, y], i) => [r, y, i === 0 || i === 16 ? 0 : -1]).concat([[1e-4, -L * (1 - k * 0.12), 0], [1e-4, 0, 0]]).reverse(), { seg: K.s(32) });
    const mz = new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.3, blending: THREE.AdditiveBlending, depthWrite: false, toneMapped: false, side: THREE.DoubleSide });   // kesitte arka yarı içten görünür
    const me = new THREE.Mesh(geo, mz); me.userData.akis = true; me.renderOrder = 5 + k; if (kes) K.kesKayit(me); g.add(me); kab.push(me);
  }
  const c = new (K.THREE.Color)(), sicak = new (K.THREE.Color)(), yes = new (K.THREE.Color)(AKIS_RENK.teateb);
  g.userData.ayarla = ({ yanma = 1, yesil = 0, renk = '#ff8a3a', cekirdek = '#ffe0b0', titre = 0, t = 0 } = {}) => {
    g.visible = yanma > 0.01;
    kab.forEach((me, k) => {
      sicak.set(k === kab.length - 1 ? cekirdek : renk); c.copy(sicak).lerp(yes, yesil);
      me.material.color.copy(c).multiplyScalar((0.45 + 0.8 * k) * yanma * (1 + 0.8 * yesil));
      me.material.opacity = 1;
      const s = 1 + titre * 0.04 * Math.sin(t * 37 + k * 2.1);
      me.scale.set(s, 0.6 + 0.4 * yanma, s);
    });
  };
  g.userData.ayarla({ yanma: 0 });
  return g;
}

/**
 * İTKİ ODASI: bakır alaşım iç gömlek + soğutma kanalı (boşluk) + nikel kapama, oda/boğaz/ıraksak bölüm (ε_reg'e kadar
 * rejeneratif), sonra ince cidarlı lüle uzantısı (Inconel ya da niyobyum) ve yakıt dönüş manifoldu.
 * secenek: rt (boğaz yarıçapı, m; 0,05), eps (alan oranı; 16), ec (daralma oranı; 3), epsReg (rejeneratif bölüm sonu; 5),
 * uzanti 'inconel' | 'niyobyum', Lc (silindirik oda boyu). ayarla({ yanma 0..1, t, yesil }).
 * 2026-12-05 ekleri (hepsi isteğe bağlı; verilmezse yapı eskisiyle aynıdır):
 *   boy        Rao çan boyu kesri (0,8)              disMalz    kapama/dış ceket malzemesi ('paslanmaz')
 *   uzantiTup  false → uzantı düz levha + çember kuşaklar (ışınımla soğutulan niyobyum; tüp demeti değil)
 *   filmHalka  true → enjektör yüzünün hemen altında film soğutma halkası (manifold + yarık; kesitte okunur)
 *   akisRenk   soğutucu akış çizgisi rengi (AKIS_RENK.rp1)    disIsil  [[y, T_K]] (y artan) ya da L → profil: dış ceket temper rengi (gösterim)
 * Niyobyum uzantı akkor ışır: ayarla({ yanma }) ile uIsGuc (ısıl profil: ek yerinde 1650 K, çıkışta 1050 K; gösterim). */
export function kurItkiOdasi(THREE, M, secenek = {}) {
  const rt = secenek.rt ?? 0.05, eps = secenek.eps ?? 16, ec = secenek.ec ?? 3, epsReg = Math.min(secenek.epsReg ?? 5, eps);
  const K = kurucu(THREE, M, { ...secenek, olcek: 2 * rt * Math.sqrt(eps), kesitTur: secenek.kesitTur ?? 'yarim' }), g = K.kok;
  const Y = yakinsakKontur({ rt, ec, Lc: secenek.Lc ?? 2.2 * rt * Math.sqrt(ec), n: K.Y ? 28 : 16 }), Rr = raoKontur({ rt, eps, boy: secenek.boy ?? 0.8, n: K.Y ? 48 : 28 });
  const x0 = Y.xEnjektor, ic = Y.pts.map(([x, r]) => [r, -(x - x0)]).concat(Rr.pts.slice(1).map(([x, r]) => [r, -(x - x0)]));
  const yBogaz = x0, rReg = rt * Math.sqrt(epsReg);
  let iReg = ic.findIndex((p, i) => i > Y.pts.length && p[0] >= rReg); if (iReg < 0) iReg = ic.length - 1;
  const icReg = ic.slice(0, iReg + 1), icUz = ic.slice(iReg);
  const t1 = 0.05 * rt, t2 = 0.06 * rt, t3 = 0.05 * rt;
  const o1 = otele(icReg, t1), o2 = otele(icReg, t1 + t2), o3 = otele(icReg, t1 + t2 + t3);
  g.add(K.mesh(donelGeo(THREE, kabukProfil(icReg, o1), { seg: K.s(96) }), 'bakir', { isim: 'iç gömlek (bakır alaşım)' }));
  g.add(K.bosluk(donelGeo(THREE, kabukProfil(o1, o2), { seg: K.s(96) }), 'bakir'));
  /* dış ceket: disIsil verilirse ayrı (klon) malzeme alır; temper rengi aynı malzemeyi paylaşan flanşlara bulaşmaz */
  const disAd = secenek.disMalz ?? 'paslanmaz', disKay = secenek.disIsil ? (typeof disAd === 'string' ? (M[disAd] ?? K.E[disAd]) : disAd).clone() : disAd;
  g.add(K.mesh(donelGeo(THREE, kabukProfil(o2, o3), { seg: K.s(96) }), disKay, { isim: 'nikel kapama' }));
  if (secenek.disIsil) isilRenk(THREE, K.m(disKay), typeof secenek.disIsil === 'function' ? secenek.disIsil(-ic[ic.length - 1][1]) : secenek.disIsil, { yerel: true, guc: 0 });   // dış ceket temper renkleri (gösterim; akkor yok)
  /* soğutma kanalı kaburgaları: kanal halkasında radyal ince levhalar (örnekli) — kesitte kanal/kaburga dizisi okunur */
  const nK = K.Y ? 72 : 40, adim = Math.max(1, Math.round(o1.length / 40)), seyrek = (a) => a.filter((_, i) => i % adim === 0 || i === a.length - 1);
  const ks = new THREE.Shape(), a1 = seyrek(o1), a2 = seyrek(o2).reverse();
  a1.forEach(([x, y], i) => (i ? ks.lineTo(x, y) : ks.moveTo(x, y))); a2.forEach(([x, y]) => ks.lineTo(x, y)); ks.closePath();
  const kw = Math.PI * 2 * rt * 1.2 / nK * 0.35, kGeo = new THREE.ExtrudeGeometry(ks, { depth: kw, bevelEnabled: false }).translate(0, 0, -kw / 2);   // kaburga: (r, y) düzleminde, z kalınlık
  const kab = K.ornekli(kGeo, 'bakir', nK), m4 = new THREE.Matrix4();
  for (let i = 0; i < nK; i++) { m4.makeRotationY(i / nK * TAM + Math.PI / 2); kab.setMatrixAt(i, m4); }
  g.add(kab);
  /* enjektör flanşı ve yakıt manifoldları (giriş: rejeneratif bölüm sonunda, dönüş: enjektör ucunda) */
  const rC = ic[0][0], rFl = rC + t1 + t2 + t3;
  g.add(K.mesh(donelGeo(THREE, [[rC, 0], [rFl + 0.35 * rt, 0, 0.01 * rt], [rFl + 0.35 * rt, -0.16 * rt, 0.01 * rt], [rFl, -0.24 * rt, 0.03 * rt], [rC, -0.24 * rt]], { seg: K.s(96) }), 'paslanmaz', { isim: 'oda flanşı' }));
  const cv = civatalar(K, daireKonum(rFl + 0.2 * rt, K.Y ? 24 : 0, 0, { yon: 1 }), 0.07 * rt); if (cv) g.add(cv);
  let filmMan = null;
  if (secenek.filmHalka) {   // film soğutma halkası: dış manifold torusu + gömlekte çevresel yarık (yalnız kesitte iç yarık görünür)
    const yF = -0.42 * rt, aF = 0.12 * rt, p = []; for (let i = 0; i <= 18; i++) { const f = i / 18 * TAM; p.push([rFl + aF * 1.2 + aF * Math.cos(f), yF + aF * Math.sin(f), -1]); } p.pop();
    filmMan = K.mesh(donelGeo(THREE, p, { seg: K.s(72) }), 'paslanmaz', { isim: 'film soğutma manifoldu' }); g.add(filmMan);
    g.add(K.bosluk(donelGeo(THREE, [[rC - 0.002 * rt, yF + 0.012 * rt], [rFl + 0.02 * rt, yF + 0.012 * rt], [rFl + 0.02 * rt, yF - 0.012 * rt], [rC - 0.002 * rt, yF - 0.012 * rt]], { seg: K.s(72) })));
  }
  const manifold = (y, r, a, isim) => { const p = []; for (let i = 0; i <= 18; i++) { const f = i / 18 * TAM; p.push([r + a * Math.cos(f), y + a * Math.sin(f), -1]); } p.pop(); return K.mesh(donelGeo(THREE, p, { seg: K.s(72) }), 'paslanmaz', { isim }); };
  const pR = o3[o3.length - 1], aM = 0.22 * rt;
  g.add(manifold(pR[1] + 0.1 * rt, pR[0] + aM * 0.7, aM, 'yakıt giriş manifoldu'));
  const pE = o3[Math.round(o3.length * 0.12)];
  g.add(manifold(pE[1], pE[0] + aM * 0.6, aM * 0.8, 'yakıt dönüş manifoldu'));
  const rk = yanRakor(K, 0.32 * rt, 1, pR[1] + 0.1 * rt, 1.3); rk.position.x = pR[0] + aM * 1.5; g.add(rk);
  /* lüle uzantısı: tüplü cidar (RS-25 / Vinci sınıfı lehimli tüp demeti — gösterim) + ısıl temper rengi + çember kuşaklar.
   * Tüpler: iç yüz akışa doğru, dış yüz dışa doğru kabarır (et kalınlığı ≥ tU); kapalı kabuk korunur, kesit kapağı bozulmaz. */
  const uzM = secenek.uzanti === 'niyobyum' ? 'niyobyum' : 'fircaInconel', tupVar = secenek.uzantiTup !== false, tU = (tupVar ? 0.025 : 0.02) * rt;
  let uzIsil = null, uzMesh = null;
  const nTup = K.Y ? 120 : 60, tupR = (r) => Math.PI * r / nTup;          // tüp yarıçapı ≈ çevre / (2 · tüp sayısı)
  const rIcUz = (y) => { for (let i = 1; i < icUz.length; i++) { const [ra, ya] = icUz[i - 1], [rb, yb] = icUz[i]; if ((y <= ya && y >= yb) || (y >= ya && y <= yb)) return ra + (rb - ra) * (y - ya) / ((yb - ya) || 1e-9); } return icUz.at(-1)[0]; };
  if (icUz.length > 2) {
    const uzGeo = donelGeo(THREE, kabukProfil(icUz, otele(icUz, tU)), { seg: nTup * 4 }), pu = uzGeo.attributes.position;
    for (let i = 0; i < pu.count; i++) {
      const x = pu.getX(i), y = pu.getY(i), z = pu.getZ(i), r = Math.hypot(x, z); if (r < 1e-9) continue;
      if (!tupVar) continue;   // düz levha uzantı: tüp kabartması yok
      const f = Math.atan2(x, z), s = Math.sqrt(Math.abs(Math.cos(nTup * f / 2))), ic = Math.abs(r - rIcUz(y)) < tU * 0.5;
      const r2 = r + (ic ? -0.5 : 0.5) * tupR(r) * s; pu.setXYZ(i, x * r2 / r, y, z * r2 / r);
    }
    uzGeo.computeVertexNormals();
    const uzKay = (M[uzM] ?? K.E[uzM]), uzMz = K.m(uzKay);
    if (uzM === 'fircaInconel') isilRenk(THREE, uzMz, [[icUz.at(-1)[1], 560], [icUz[0][1], 790]], { yerel: true, guc: 0 });   // temper: boğaza yakın mavi-mor, çıkışta saman; akkor yok (guc 0)
    else uzIsil = isilRenk(THREE, uzMz, [[icUz.at(-1)[1], 1050], [(icUz.at(-1)[1] + icUz[0][1]) / 2, 1350], [icUz[0][1], 1650]], { yerel: true, guc: 0 });   // niyobyum: yanarken akkor (gösterim)
    uzMesh = K.mesh(uzGeo, uzKay, { isim: 'lüle uzantısı' }); g.add(uzMesh);
    g.add(K.mesh(donelGeo(THREE, [[pR[0] - 0.02 * rt, pR[1] + 0.05 * rt], [pR[0] + 0.12 * rt, pR[1] + 0.05 * rt, 0.01 * rt], [pR[0] + 0.12 * rt, pR[1] - 0.1 * rt, 0.01 * rt], [icUz[0][0] + tU, pR[1] - 0.12 * rt]], { seg: K.s(96) }), 'paslanmaz', { isim: 'uzantı flanşı' }));
    for (const u of tupVar ? [0.35, 0.68, 1] : [0.12, 0.3, 0.5, 0.7, 0.88, 1]) {
      const p = icUz[Math.min(icUz.length - 1, Math.round(u * (icUz.length - 1)))], h = 0.06 * rt, rb = p[0] + tU + (tupVar ? 0.5 * tupR(p[0]) : 0);
      g.add(K.mesh(donelGeo(THREE, [[rb, p[1] + h], [rb + 0.05 * rt, p[1] + h, 0.005 * rt], [rb + 0.05 * rt, p[1] - h, 0.005 * rt], [rb, p[1] - h]], { seg: K.s(128) }), 'paslanmaz'));
    }
  }
  /* oda alevi ve boğaz ısısı */
  const L = -ic[ic.length - 1][1];
  const al = alev(K, { L: -yBogaz * 1.05, rMax: rC * 0.92, sekil: (u) => (u < 0.08 ? 0.5 + 6 * u : 1) * (1 - 0.62 * Math.max(0, (u - 0.6) / 0.4) ** 1.2) });
  g.add(al);
  const isk = new THREE.PointLight(0xff9a50, 0, rC * 12, 2); isk.position.y = yBogaz * 0.5; isk.userData.source = 'itki odası içi: yanma ışığı (kesitte iç yüzleri aydınlatır; gösterim)'; g.add(isk);
  const akYakit = [];
  for (const fz of [Math.PI * 0.94, Math.PI * 1.06]) {
    const p = o1.map(([r, y]) => [Math.sin(fz) * (r + t2 / 2), y, Math.cos(fz) * (r + t2 / 2)]).reverse().filter((_, i) => i % 3 === 0);
    const c = akisCizgisi(K, p, { n: K.Y ? 60 : 30, renk: secenek.akisRenk ?? AKIS_RENK.rp1, kalin: 0.018 * rt, uzun: 0.12 * rt }); g.add(c); akYakit.push(c);
  }
  const ayarla = ({ yanma = 0, t = 0, yesil = 0, akis = yanma } = {}) => {
    al.userData.ayarla({ yanma, yesil, t, titre: 1, renk: '#ff7a2a', cekirdek: '#fff1d8' });
    isk.intensity = 4 * rC * rC * yanma;   // duvarda ≈ 4 lx mertebesi (gösterim)
    for (const c of akYakit) c.userData.ayarla({ t, hiz: 0.4 * rt / 0.05, yogun: akis });
    if (uzIsil) uzIsil.uIsGuc.value = 0.55 * yanma;
    return {};
  };
  ayarla({ yanma: 0 });
  return K.bitir({ ad: 'İtki odası', kaynak: 'kontur fizik.mjs yakinsakKontur + raoKontur (Rao parabolik yaklaşım); soğutma kanalı yapısı gösterim (bakır alaşım gömlek, nikel kapama — RS-25 / Vulcain sınıfı genel yapı)', olcek: 2 * rt * Math.sqrt(eps),
    baglanti: { enjektor: [0, 0, 0], bogaz: [0, yBogaz, 0], cikis: [0, -L, 0], yakitGiris: [pR[0] + aM * 1.5 + 0.42 * rt, pR[1] + 0.1 * rt, 0] }, ayarla,
    parcalar: { alev: al, isik: isk, rC, rt, re: rt * Math.sqrt(eps), L, yBogaz, icKontur: ic, disKontur: o3, regSon: pR, uzanti: uzMesh, filmMan } });
}

/**
 * GAZ JENERATÖRÜ / ÖN YAKICI: enjektör kubbesi (LOX ve yakıt girişi), eleman plakası, silindirik oda, ateşleyici
 * bossu (TEA-TEB / piro), basınç algılayıcı, 90° çıkış dirseği (türbin manifolduna). secenek: cap (oda iç çapı, m; 0,12).
 * ayarla({ yanma 0..1, yesil 0..1, t }). Yakıtça zengin GG gazı ≈ 900–1100 K: alev koyu turuncu, isli (gösterim).
 */
export function kurGazJeneratoru(THREE, M, secenek = {}) {
  const D = secenek.cap ?? 0.12, r = D / 2, K = kurucu(THREE, M, { ...secenek, olcek: D, kesitTur: secenek.kesitTur ?? 'yarim' }), g = K.kok;
  const L = 2.2 * D, w = 0.09 * r, m4 = new THREE.Matrix4();
  /* kubbe + enjektör plakası */
  g.add(K.mesh(donelGeo(THREE, [[0, 0.62 * D], [0.18 * r, 0.62 * D, 0.01 * r], [0.18 * r, 0.5 * D, 0.02 * r], [r * 0.85, 0.32 * D, -1], [r + w, 0.12 * D, 0.03 * r], [r + w + 0.25 * r, 0.1 * D, 0.01 * r], [r + w + 0.25 * r, 0, 0.01 * r], [r, 0, 0], [r, 0.08 * D, 0], [r * 0.8, 0.26 * D, -1], [0.1 * r, 0.42 * D, 0], [0, 0.42 * D]], { seg: K.s(72) }), 'paslanmaz', { isim: 'GG kubbesi' }));
  g.add(K.mesh(donelGeo(THREE, [[0, 0], [r, 0], [r, 0.07 * D, 0], [0, 0.07 * D]], { seg: K.s(72) }), 'bakir', { isim: 'enjektör plakası' }));
  const nE = 19, el = [[0, 0]]; for (let i = 0; i < 6; i++) el.push([0.36 * r, i / 6 * TAM]); for (let i = 0; i < 12; i++) el.push([0.72 * r, (i + 0.5) / 12 * TAM]);
  const ag = K.ornekli(cylGeoY(0.06 * r, 0.06 * r, 0.004 * D, 12), 'karanlik', nE);
  el.forEach(([rr, f], i) => { m4.makeTranslation(Math.sin(f) * rr, -0.001 * D, Math.cos(f) * rr); ag.setMatrixAt(i, m4); }); g.add(ag);
  /* oda (Inconel) + dirsek */
  g.add(K.mesh(donelGeo(THREE, [[r, 0], [r + w + 0.25 * r, 0, 0.01 * r], [r + w + 0.25 * r, -0.08 * D, 0.01 * r], [r + w, -0.14 * D, 0.02 * r], [r + w, -L, 0], [r, -L]], { seg: K.s(72) }), 'inconel', { isim: 'GG odası' }));
  const cv = civatalar(K, daireKonum(r + w + 0.14 * r, K.Y ? 16 : 0, 0.1 * D), 0.06 * r); if (cv) g.add(cv);
  const RB = 1.1 * D, dirsekYol = []; for (let i = 0; i <= 16; i++) { const a = i / 16 * Math.PI / 2; dirsekYol.push(new THREE.Vector3(RB - RB * Math.cos(a), -L - RB * Math.sin(a), 0)); }
  dirsekYol.push(new THREE.Vector3(RB + 0.6 * D, -L - RB, 0));
  const dGeo = new THREE.TubeGeometry(new THREE.CatmullRomCurve3(dirsekYol), K.s(40), r + w, K.s(32), false);
  g.add(K.mesh(dGeo, 'inconel', { isim: 'çıkış dirseği' }));
  g.add(K.bosluk(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(dirsekYol), K.s(40), r, K.s(32), false), 'inconel'));
  const fl = K.mesh(donelGeo(THREE, [[r, 0], [r + w + 0.3 * r, 0, 0.01 * r], [r + w + 0.3 * r, 0.12 * D, 0.01 * r], [r, 0.12 * D]], { seg: K.s(48), eksen: 'x' }), 'inconel'); fl.position.set(RB + 0.6 * D - 0.12 * D, -L - RB, 0); g.add(fl);
  /* girişler: LOX (üst eksenel), yakıt (yan); ateşleyici bossu + konnektör; basınç algılayıcı */
  g.add(boru(K, [[0, 0.62 * D, 0], [0, 0.95 * D, 0], [0.2 * D, 1.15 * D, 0], [0.7 * D, 1.2 * D, 0]], 0.15 * r, 'paslanmaz'));
  const rkY = yanRakor(K, 0.32 * D, -1, 0.04 * D, 1.4); rkY.position.x = -(r + w + 0.25 * r); g.add(rkY);
  const bos = new THREE.Group(); bos.position.set(0, -0.28 * D, -(r + w)); bos.rotation.x = -Math.PI / 2; g.add(bos);
  bos.add(K.mesh(donelGeo(THREE, [[0, -0.02 * D], [0.22 * r, -0.02 * D], [0.22 * r, 0.12 * D, 0], [0.16 * r, 0.16 * D, 0], [0, 0.16 * D]], { seg: K.s(24) }), 'paslanmaz'));
  const kn = konnektor(K, { r: 0.1 * r }); kn.position.y = 0.16 * D; bos.add(kn);
  const pt = new THREE.Group(); pt.position.set(r + w, -0.9 * D, 0); pt.rotation.z = -Math.PI / 2; g.add(pt);
  pt.add(K.mesh(somunGeo(THREE, 0.3 * r, 0.08 * D), 'paslanmaz'), K.mesh(donelGeo(THREE, [[0, 0.08 * D], [0.12 * r, 0.08 * D], [0.12 * r, 0.32 * D, 0.02 * r], [0, 0.32 * D]], { seg: 16 }), 'paslanmaz'));
  /* alev: yakıtça zengin, koyu turuncu; dirsekte sıcak gaz akışı */
  const al = alev(K, { L: L * 0.95, rMax: r * 0.9, sekil: (u) => (u < 0.1 ? 0.4 + 6 * u : 1) * (1 - 0.3 * u) });
  al.position.y = -0.01 * D; g.add(al);
  const isk = new THREE.PointLight(0xff7a30, 0, D * 6, 2); isk.position.y = -L * 0.4; isk.userData.source = 'GG içi yanma ışığı (gösterim)'; g.add(isk);
  const gaz = akisCizgisi(K, dirsekYol.map(v => [v.x, v.y, -0.3 * r]).filter((_, i) => i % 2 === 0), { n: K.Y ? 40 : 20, renk: AKIS_RENK.sicakGaz, kalin: 0.05 * r, uzun: 0.25 * r, parlak: 1.4 }); g.add(gaz);
  const ayarla = ({ yanma = 0, yesil = 0, t = 0 } = {}) => {
    al.userData.ayarla({ yanma, yesil, t, titre: 1, renk: '#d8541c', cekirdek: '#ffb060' });
    isk.intensity = 4 * r * r * yanma * (1 + yesil);
    isk.color.set(yesil > 0.2 ? AKIS_RENK.teateb : '#ff7a30');
    gaz.userData.ayarla({ t, hiz: 0.5 * D / 0.12, yogun: yanma });
    return {};
  };
  ayarla({ yanma: 0 });
  return K.bitir({ ad: 'Gaz jeneratörü', kaynak: 'gösterim (GG yapısı: kubbe, eleman plakası, oda, dirsek — F-1 / Merlin 1 sınıfı genel düzen); yakıtça zengin çalışma sıcaklığı aralığı cevrim.mjs GG gaz özelliği (T0 1093 K, varsayım)', olcek: D,
    baglanti: { oks: [0.7 * D, 1.2 * D, 0], yak: [-(r + w + 0.25 * r) - 0.45 * D, 0.04 * D, 0], cikis: [RB + 0.6 * D, -L - RB, 0], atesleyici: [0, -0.28 * D, -(r + w) - 0.3 * D] }, ayarla,
    parcalar: { alev: al, isik: isk, gaz } });
}

/**
 * ATEŞLEYİCİ. tur 'torc': buji (seramik yalıtkan, elektrot), GOX ve yakıt girişleri, küçük oda (boşluk), torç tüpü ve
 * jet. tur 'teateb': TEA-TEB kartuşu (iki patlama diyaframı arasında piroforik sıvı), azot itme hattı, çek valf,
 * çıkış hattı ve yeşil jet. secenek: cap (gövde çapı, m; 0,03). ayarla({ ates (s; ateşlemeden beri, < 0 bekliyor), t,
 * yesil 0..1, flas 0..1, yanma 0..1 }).
 */
export function kurAtesleyici(THREE, M, secenek = {}) {
  const D = secenek.cap ?? 0.03, r = D / 2, tea = secenek.tur === 'teateb';
  const K = kurucu(THREE, M, { ...secenek, olcek: D, kesitTur: 'yarim' }), g = K.kok;
  let jetL;
  if (!tea) {
    /* gövde + oda boşluğu + torç tüpü */
    g.add(K.mesh(donelGeo(THREE, [[0.12 * r, -1.0 * D], [0.32 * r, -1.0 * D, 0.01 * r], [0.32 * r, -0.2 * D, 0.03 * r], [r, 0, 0.04 * r], [r, 1.1 * D, 0.04 * r], [0.5 * r, 1.25 * D, 0.03 * r], [0.5 * r, 1.4 * D, 0], [0.24 * r, 1.4 * D], [0.24 * r, 1.0 * D, 0], [0.55 * r, 0.9 * D, 0], [0.55 * r, 0.2 * D, -1], [0.12 * r, 0.05 * D, 0]], { seg: K.s(48) }), 'paslanmaz', { isim: 'torç gövdesi' }));
    g.add(K.bosluk(donelGeo(THREE, [[0, -1.0 * D], [0.12 * r, -1.0 * D], [0.12 * r, 0.05 * D], [0.55 * r, 0.2 * D, -1], [0.55 * r, 0.9 * D, 0], [0, 0.9 * D]], { seg: K.s(32) })));
    /* buji: altıgen, seramik yalıtkan, merkez elektrot, konnektör */
    const b = new THREE.Group(); b.position.y = 1.4 * D; g.add(b);
    b.add(K.mesh(somunGeo(THREE, 0.9 * r, 0.25 * D, 0.2 * r), 'paslanmaz'));
    b.add(K.mesh(donelGeo(THREE, [[0, -0.55 * D], [0.18 * r, -0.55 * D, 0.02 * r], [0.22 * r, -0.4 * D, 0], [0.22 * r, 0.25 * D, 0], [0.3 * r, 0.3 * D, 0.02 * r], [0.3 * r, 0.75 * D, 0.03 * r], [0, 0.8 * D]], { seg: K.s(32) }), 'seramik', { isim: 'buji yalıtkanı' }));
    b.add(K.mesh(cylGeoY(0.05 * r, 0.05 * r, 0.12 * D, 8).translate(0, -0.6 * D, 0), 'paslanmaz'));
    const kn = konnektor(K, { r: 0.22 * r }); kn.position.y = 0.8 * D; b.add(kn);
    /* girişler */
    const rk1 = yanRakor(K, 0.4 * D, 1, 0.55 * D, 1.2); rk1.position.x = r; g.add(rk1);
    const rk2 = yanRakor(K, 0.4 * D, -1, 0.75 * D, 1.2); rk2.position.x = -r; g.add(rk2);
    jetL = 2.2 * D;
  } else {
    /* TEA-TEB kartuşu (yatay gövde +Y'de), iki diyafram, azot girişi + çek valf, çıkış hattı aşağı */
    const kt = new THREE.Group(); g.add(kt);
    kt.add(K.mesh(donelGeo(THREE, [[0.45 * r, 0], [r, 0, 0.03 * r], [r, 2.4 * D, 0.03 * r], [0.45 * r, 2.4 * D], [0.45 * r, 2.2 * D, 0], [0.7 * r, 2.1 * D, 0], [0.7 * r, 0.3 * D, 0], [0.45 * r, 0.2 * D, 0]], { seg: K.s(48) }), 'paslanmaz', { isim: 'TEA-TEB kartuşu' }));
    kt.add(K.bosluk(donelGeo(THREE, [[0, 0.2 * D], [0.45 * r, 0.2 * D], [0.7 * r, 0.3 * D, 0], [0.7 * r, 2.1 * D, 0], [0.45 * r, 2.2 * D, 0], [0, 2.2 * D]], { seg: K.s(32) })));
    const sivi = new THREE.Mesh(donelGeo(THREE, [[0, 0.32 * D], [0.66 * r, 0.32 * D], [0.66 * r, 2.08 * D, 0], [0, 2.08 * D]], { seg: K.s(32) }), new THREE.MeshStandardMaterial({ color: 0xd8d2b0, roughness: 0.1, metalness: 0, transparent: true, opacity: 0.55 }));
    sivi.name = 'TEA-TEB (piroforik sıvı)'; kt.add(sivi);
    const diyafram = (y) => { const d = K.mesh(cylGeoY(0.47 * r, 0.47 * r, 0.015 * D, K.s(24)), 'paslanmaz'); d.position.y = y; kt.add(d); return d; };
    const d1 = diyafram(0.12 * D), d2 = diyafram(2.28 * D);
    g.add(boru(K, [[0, 2.4 * D, 0], [0, 2.9 * D, 0], [0.6 * D, 3.2 * D, 0], [1.4 * D, 3.2 * D, 0]], 0.2 * r, 'paslanmaz'));
    const cek = K.mesh(donelGeo(THREE, [[0, -0.2 * D], [0.4 * r, -0.2 * D, 0.02 * r], [0.4 * r, 0.2 * D, 0.02 * r], [0, 0.2 * D]], { seg: 6, duz: true, eksen: 'x' }), 'maviAnot', { isim: 'çek valf' }); cek.position.set(0.9 * D, 3.2 * D, 0); g.add(cek);
    g.add(K.mesh(donelGeo(THREE, [[0.12 * r, -1.2 * D], [0.3 * r, -1.2 * D, 0.01 * r], [0.3 * r, 0, 0.02 * r], [0.12 * r, 0]], { seg: K.s(24) }), 'paslanmaz', { isim: 'çıkış hattı' }));
    g.add(emniyetTeli(K, [0.9 * D, 3.2 * D + 0.4 * r, 0], [0.3 * D, 3.2 * D + 0.2 * r, 0.1 * r], { r: 0.012 * r }));
    kt.userData.d = [d1, d2];
    g.userData.diyafram = [d1, d2]; g.userData.sivi = sivi;
    jetL = 2.4 * D;
  }
  const yJet = tea ? -1.2 * D : -1.0 * D;
  const jet = alev(K, { L: jetL * 1.3, rMax: 0.6 * r, sekil: (u) => (u < 0.15 ? 0.3 + 4.5 * u : 1) * (1 - 0.5 * u) }); jet.position.y = yJet; g.add(jet);
  const oda = tea ? null : alev(K, { L: 0.8 * D, rMax: 0.5 * r, katman: 2 }); if (oda) { oda.position.y = 0.88 * D; g.add(oda); }
  const isk = new THREE.PointLight(tea ? AKIS_RENK.teateb : 0xffa060, 0, D * 10, 2); isk.position.y = yJet - jetL * 0.4; isk.userData.source = tea ? 'TEA-TEB yeşil flaşı (bor yanması) — gösterim' : 'torç jeti ışığı — gösterim'; g.add(isk);
  const ayarla = ({ ates = -1, t = 0, yesil = 0, flas = 0, yanma = null } = {}) => {
    const y = yanma ?? (ates >= 0 ? (tea ? Math.max(yesil, flas) : kelepce(ates / 0.1, 0, 1) * (ates < 4 ? 1 : 0)) : 0);
    jet.userData.ayarla({ yanma: y, yesil: tea ? Math.min(1, yesil * 1.4 + 0.3 * (y > 0)) : 0, t, titre: 1, renk: tea ? '#7dff6a' : '#ff9a4a', cekirdek: tea ? '#e8ffd8' : '#fff4e0' });
    oda?.userData.ayarla({ yanma: y, t, titre: 1, renk: '#ff9a4a', cekirdek: '#fff8ec' });
    isk.intensity = 6 * D * D * y;
    if (tea) for (const d of g.userData.diyafram) d.visible = ates < 0;   // ateşlemede diyaframlar patlar
    if (tea) {   // azot sıvı sütununu üstten iter: üst yüzey 0,3 s'de tabana iner (gösterim süresi); taban 0,32·D sabit
      const k = ates < 0 ? 1 : kelepce(1 - ates / 0.3, 0, 1), sv = g.userData.sivi;
      sv.visible = k > 0.01; sv.scale.y = Math.max(0.01, k); sv.position.y = 0.32 * D * (1 - sv.scale.y);
    }
    return { yanma: y };
  };
  ayarla({});
  return K.bitir({ ad: tea ? 'TEA-TEB ateşleme kartuşu' : 'Torç ateşleyici', kaynak: tea ? 'gösterim (TEA-TEB kartuşu yapısı: iki patlama diyaframı, azot itme, çek valf — Merlin / F-1 sınıfı ateşleme düzeni); yeşil pay craft_blocks/ignition-model.mjs yesilPay' : 'gösterim (buji ateşlemeli torç: GOX + yakıt, RS-25 ASI / J-2 sınıfı genel yapı)', olcek: D,
    baglanti: tea ? { azot: [1.4 * D, 3.2 * D, 0], cikis: [0, -1.2 * D, 0] } : { oks: [r + 0.48 * D, 0.55 * D, 0], yak: [-r - 0.48 * D, 0.75 * D, 0], cikis: [0, -1.0 * D, 0] }, ayarla,
    parcalar: { jet, oda, isik: isk } });
}

/* ───────────────────────── 2026-12-05: soğutma duvarı dilimi ───────────────────────── */
/** İç ve dış (r, y) eğrileri arasında φ ∈ [f0, f1] kapalı katı (4 yüz + 2 uç kapağı, yüz grupları ayrı köşeli: kenarlar keskin).
 *  ic, dis: aynı uzunlukta, y azalan. nf: açısal dilim. Normaller dışa (yön elle kuruldu, denetim: yonDuzelt gerekmez). */
export function halkaDilimGeo(THREE, ic, dis, f0, f1, nf = 8) {
  const n = ic.length, pos = [], idx = [], P = (r, y, f) => pos.push(r * Math.sin(f), y, r * Math.cos(f)), F = (j) => f0 + (f1 - f0) * j / nf;
  const izgara = (c) => { const i0 = pos.length / 3; for (let i = 0; i < n; i++) for (let j = 0; j <= nf; j++) P(c[i][0], c[i][1], F(j)); return i0; };
  const W = nf + 1, gi = izgara(ic), go = izgara(dis);
  for (let i = 0; i < n - 1; i++) for (let j = 0; j < nf; j++) {
    const a = i * W + j, b = a + 1, c = a + W + 1, d = a + W;
    idx.push(gi + a, gi + b, gi + c, gi + a, gi + c, gi + d);      // iç yüz: normal −e_r
    idx.push(go + a, go + c, go + b, go + a, go + d, go + c);      // dış yüz: +e_r
  }
  for (const [j, s] of [[0, -1], [nf, 1]]) {                       // φ kapakları
    const i0 = pos.length / 3; for (let i = 0; i < n; i++) { P(ic[i][0], ic[i][1], F(j)); P(dis[i][0], dis[i][1], F(j)); }
    for (let i = 0; i < n - 1; i++) { const I = i0 + 2 * i, O = I + 1, I2 = I + 2, O2 = I + 3; if (s > 0) idx.push(I, O, O2, I, O2, I2); else idx.push(I, I2, O2, I, O2, O); }
  }
  for (const [i, s] of [[0, 1], [n - 1, -1]]) {                    // y kapakları (üst +e_y, alt −e_y)
    const i0 = pos.length / 3; for (let j = 0; j <= nf; j++) { P(ic[i][0], ic[i][1], F(j)); P(dis[i][0], dis[i][1], F(j)); }
    for (let j = 0; j < nf; j++) { const I = i0 + 2 * j, O = I + 1, I2 = I + 2, O2 = I + 3; if (s > 0) idx.push(I, O2, I2, I, O, O2); else idx.push(I, I2, O2, I, O2, O); }
  }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setIndex(idx); g.computeVertexNormals();
  return g;
}
/** Tek yüzey şeridi (iç yüz kaplaması): c eğrisi, φ ∈ [f0, f1]; köşe rengi öznitelikli (renkAyarla ile güncellenir). */
function yuzeyGeo(THREE, c, f0, f1, nf) {
  const n = c.length, pos = [], idx = [], W = nf + 1;
  for (let i = 0; i < n; i++) for (let j = 0; j <= nf; j++) { const f = f0 + (f1 - f0) * j / nf; pos.push(c[i][0] * Math.sin(f), c[i][1], c[i][0] * Math.cos(f)); }
  for (let i = 0; i < n - 1; i++) for (let j = 0; j < nf; j++) { const a = i * W + j; idx.push(a, a + 1, a + W + 1, a, a + W + 1, a + W); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(new Float32Array(pos.length).fill(1), 3));
  g.setIndex(idx); g.computeVertexNormals(); g.userData.satir = n; g.userData.W = W;
  return g;
}
/** Eğriyi dış normal boyunca ötele: y azalan (r, y) için dış = (−dy, dr) — otele() ile aynı, dışa aktarım. */
export const konturOtele = (c, d) => otele(c, d);

/**
 * SOĞUTMA DUVARI DİLİMİ: itki odası duvarının açısal dilimi (enjektör yüzünden kesit konumuna kadar), uç yüzünde gerçek kesit.
 * secenek:
 *   ic        iç kontur [[r, y]] (y = 0 enjektör yüzü, aşağı negatif; zorunlu)
 *   tur       'kanal' (frezeli bakır astar + kanatlar + elektroform nikel ceket) | 'tup' (lehimli tüp demeti) | 'film'
 *             (kanal + film yarığı) | 'ablatif' | 'isinim' (ince niyobyum levha) | 'transpirasyon' (gözenekli astar) | 'emici' (kalın bakır)
 *   aci       dilim açısı (rad; π/3)   N  kanal ya da tüp sayısı (tam çevre; 240)   t, w, h  astar, kanal genişliği, yüksekliği (m)
 *   tj        dış ceket kalınlığı (m; 1,5 mm)   tAbl  ablatif kalınlık (m; 12 mm)   buyut  radyal katman büyütmesi (3; GÖSTERİM)
 *   pencere   dış ceketin açılan kesri (0,4): kanallar ve içindeki soğutucu dışarıdan görünür   akisRenk  soğutucu rengi
 * ayarla({ t, akis }) — soğutucu karşı akışla (lüle → enjektör) akar. parcalar.yuzeyRenk(f(y) → [r, g, b]) gaz yüzü rengini,
 * parcalar.filmYogun(f(y) → 0..1) film perdesini, parcalar.isinim(f(y) → 0..1) akkor ışımayı ayarlar. Boyutlar sayfadan gelir;
 * yapılar GÖSTERİMDİR (RS-25 / Vulcain kanallı astar, F-1 / RS-25 lülesi tüp duvar genel yapısı).
 */
export function kurKanalDilimi(THREE, M, secenek = {}) {
  /* ic verilmezse kurItkiOdasi varsayılan odası (rt 0,05 m, ε 16, ec 3, Rao %80): fabrika tablosu (FABRIKALAR) bu fabrikayı seçeneksiz de kurar */
  const ic = secenek.ic ?? (() => { const rt = 0.05, Yk = yakinsakKontur({ rt, ec: 3, Lc: 2.2 * rt * Math.sqrt(3), n: 28 }), Rr = raoKontur({ rt, eps: 16, boy: 0.8, n: 48 }), x0 = Yk.xEnjektor;
    return Yk.pts.map(([x, r]) => [r, -(x - x0)]).concat(Rr.pts.slice(1).map(([x, r]) => [r, -(x - x0)])); })();
  const tur = secenek.tur ?? 'kanal', A = secenek.aci ?? Math.PI / 3, f0 = -A / 2, f1 = A / 2;
  const B = secenek.buyut ?? 3, N = secenek.N ?? 240, t = (secenek.t ?? 1e-3) * B, w = secenek.w ?? 1.8e-3, h = (secenek.h ?? 6e-3) * B, tj = (secenek.tj ?? 1.5e-3) * B;
  const rMax = Math.max(...ic.map(p => p[0])), K = kurucu(THREE, M, { ...secenek, olcek: rMax * 2, birlestir: secenek.birlestir ?? true }), g = K.kok;
  const nf = (aci) => Math.max(2, Math.round(K.s(96) * aci / TAM * 2));
  const kanalli = tur === 'kanal' || tur === 'film', pencere = secenek.pencere ?? 0.4, fP = f1 - pencere * A;
  const akisRenk = secenek.akisRenk ?? AKIS_RENK.ch4, akislar = [];
  const ust = Math.min(...ic.map(p => p[1])), boyY = -ust;
  let astarDis = ic;
  if (kanalli || tur === 'emici' || tur === 'transpirasyon' || tur === 'isinim') {
    const kal = tur === 'emici' ? (secenek.tEmici ?? 0.02) : tur === 'isinim' ? 1e-3 * B : t;
    astarDis = otele(ic, kal);
    g.add(K.mesh(halkaDilimGeo(THREE, ic, astarDis, f0, f1, nf(A)), tur === 'isinim' ? 'niyobyum' : 'bakir', { kes: false, isim: tur === 'isinim' ? 'niyobyum levha' : tur === 'transpirasyon' ? 'gözenekli astar (sinter tel örgü)' : 'bakır alaşım astar' }));
  }
  if (kanalli) {
    /* kanatlar (land): her kanal adımında açısal genişliği sabit kanat; arası kanal (boş). Hepsi tek ağ. */
    const adim = TAM / N, rBog = Math.min(...ic.map(p => p[0])), kanat = adim * Math.max(0.15, 1 - w / (rBog * adim)), kanalDis = otele(ic, t + h), parcalar = [];
    const nK = Math.floor(A / adim);
    for (let k = 0; k < nK; k++) { const fm = f0 + (k + 0.5) * adim; parcalar.push(halkaDilimGeo(THREE, astarDis, kanalDis, fm - kanat / 2, fm + kanat / 2, 1)); }
    const kg = geoBirlestirBasit(THREE, parcalar);
    g.add(K.mesh(kg, 'bakir', { kes: false, isim: 'kanatlar (frezeli kanal duvarları)' }));
    /* elektroform nikel ceket: pencere dışında kapalı */
    const ceketDis = otele(ic, t + h + tj);
    g.add(K.mesh(halkaDilimGeo(THREE, kanalDis, ceketDis, f0, fP, nf(A - pencere * A)), secenek.ceketMalz ?? 'nikel', { kes: false, isim: 'elektroform nikel ceket' }));
    /* SOĞUTUCU MANİFOLDLARI: karşı akışta soğutucu kanallara lüle ucundaki GİRİŞ manifoldundan girer, enjektör yüzünün hemen
       altındaki ÇIKIŞ manifoldundan enjektöre gider (RP-1 / CH₄ yakıtlı kanallı odaların genel düzeni). Kesit D biçimli
       halka (ceket dış yüzüne kaynaklı; boy 5·h, yükseklik 1,7·h — GÖSTERİM, katmanlar gibi ×B büyütülmüş). Giriş
       manifoldunda kapalı bölgede tek besleme ağzı. Manifoldlar bütün dilim açısı boyunca: pencerede kanal uçlarını örter. */
    const yolU = [0]; for (let i = 1; i < ceketDis.length; i++) yolU.push(yolU[i - 1] + Math.hypot(ceketDis[i][0] - ceketDis[i - 1][0], ceketDis[i][1] - ceketDis[i - 1][1]));
    const Ltop = yolU[yolU.length - 1], Lm = Math.min(5 * h, 0.1 * Ltop), Hm = 1.7 * h;
    const manifold = (u0, isim) => {
      /* yay boyu [u0, u0 + Lm] aralığını ceket konturundan örnekle (aradeğerli, 9 nokta), dışa yarım-sinüs şişkin D profili */
      const n = 9, seg = [];
      for (let k = 0; k < n; k++) { const u = u0 + Lm * k / (n - 1); let i = 1; while (i < yolU.length - 1 && yolU[i] < u) i++; const a = ceketDis[i - 1], b = ceketDis[i], q = (u - yolU[i - 1]) / Math.max(1e-9, yolU[i] - yolU[i - 1]); seg.push([a[0] + (b[0] - a[0]) * q, a[1] + (b[1] - a[1]) * q]); }
      const ici = otele(seg, 1e-4), disi = otele(seg, (k) => 1e-4 + Hm * Math.pow(Math.sin(Math.PI * k / (n - 1)), 0.55));
      g.add(K.mesh(halkaDilimGeo(THREE, ici, disi, f0, f1, nf(A)), 'satenPaslanmaz', { kes: false, isim }));
      return seg;
    };
    const gSeg = manifold(Ltop - Lm - 0.01 * Ltop, 'soğutucu giriş manifoldu');
    manifold(0.03 * Ltop, 'soğutucu çıkış manifoldu (enjektöre)');
    { /* besleme ağzı: giriş manifoldunun ortasından dışa, kapalı bölgenin ortasında (pencereye düşmez) */
      const [rm, ym] = gSeg[4], fm = (f0 + fP) / 2, rA = 0.32 * Lm, Lb = 1.6 * Hm, ag = new THREE.Group();
      ag.position.set(Math.sin(fm) * (rm + 0.8 * Hm), ym, Math.cos(fm) * (rm + 0.8 * Hm)); ag.rotation.y = fm; g.add(ag);
      const bo = K.mesh(cylGeoY(rA, rA, Lb, K.s(24)), 'inconel', { kes: false, isim: 'giriş besleme ağzı' }); bo.rotation.x = Math.PI / 2; bo.position.z = Lb / 2; ag.add(bo);
      const fl = K.mesh(cylGeoY(1.55 * rA, 1.55 * rA, 0.22 * rA, K.s(24)), 'paslanmaz', { kes: false, isim: 'besleme flanşı' }); fl.rotation.x = Math.PI / 2; fl.position.z = Lb; ag.add(fl);
    }
    /* soğutucu: kanal ortasından, lüle ucundan enjektöre (karşı akış) */
    for (let k = 0; k < nK; k += Math.max(1, Math.round(nK / 10))) {
      const fm = f0 + (k + 1) * adim, orta = otele(ic, t + h / 2).map(([r, y]) => [Math.sin(fm) * r, y, Math.cos(fm) * r]).reverse();
      const c = akisCizgisi(K, orta.filter((_, i) => i % 2 === 0), { n: K.Y ? 40 : 20, renk: akisRenk, kalin: Math.min(w, h) * 0.22, uzun: h * 0.9, kes: false }); g.add(c); akislar.push(c);
    }
  } else if (tur === 'tup') {
    /* lehimli tüp demeti: tüpler çevreyi doldurur (r_tüp = π r / N), kesit ucunda tüp halkaları okunur; dışta kuşaklar */
    const Nt = secenek.N ?? 180, nT = Math.floor(A / (TAM / Nt)), tuplar = [];
    const merk = (fm) => ic.map(([r, y]) => { const rt = Math.PI * r / Nt; return [new THREE.Vector3(Math.sin(fm) * (r + rt), y, Math.cos(fm) * (r + rt)), rt]; });
    for (let k = 0; k < nT; k++) {
      const fm = f0 + (k + 0.5) * TAM / Nt, m = merk(fm);
      tuplar.push(tupGeo(THREE, m, fm, 0.98, K.Y ? 14 : 8, false), tupGeo(THREE, m, fm, 0.78, K.Y ? 14 : 8, true));
      if (k % Math.max(1, Math.round(nT / 6)) === 2) { const c = akisCizgisi(K, m.map(a => a[0].toArray()).reverse().filter((_, i) => i % 2 === 0), { n: K.Y ? 30 : 16, renk: akisRenk, kalin: m[0][1] * 0.25, uzun: m[0][1] * 2, kes: false }); g.add(c); akislar.push(c); }
    }
    g.add(K.mesh(geoBirlestirBasit(THREE, tuplar), 'paslanmaz', { kes: false, isim: 'lehimli tüp demeti' }));
    /* lehim dolgusu: tüpler arası ince şerit (dış yüzde), çember kuşaklar */
    for (const u of [0.18, 0.5, 0.82]) {
      const i = Math.round(u * (ic.length - 1)), [r, y] = ic[i], rb = r + 2 * Math.PI * r / Nt + 0.002;
      g.add(K.mesh(halkaDilimGeo(THREE, [[rb, y + 0.01], [rb, y - 0.01]], [[rb + 0.004, y + 0.01], [rb + 0.004, y - 0.01]], f0, fP, nf(A)), 'inconel', { kes: false, isim: 'çember kuşak' }));
    }
  } else if (tur === 'ablatif') {
    const tA = secenek.tAbl ?? 0.012, disA = otele(ic, tA);
    g.add(K.mesh(halkaDilimGeo(THREE, ic, disA, f0, f1, nf(A)), 'karbon', { kes: false, isim: 'silika-fenolik astar' }));
    g.add(K.mesh(halkaDilimGeo(THREE, disA, otele(ic, tA + 0.003), f0, f1, nf(A)), 'paslanmaz', { kes: false, isim: 'çelik gövde' }));
    astarDis = disA;
  }
  /* transpirasyon: gözenekler (örnekli koyu noktacıklar) + üflenen soğutucu damlacıkları (iç yüzden içe) */
  let gozenek = null, ufleme = null;
  if (tur === 'transpirasyon') {
    const n = K.Y ? 700 : 300, rnd = tohumluSayi(5); gozenek = K.ornekli(new THREE.SphereGeometry(1, 6, 4), 'karanlik', n, { kes: false });
    ufleme = new THREE.InstancedMesh(new THREE.SphereGeometry(1, 6, 4), new THREE.MeshBasicMaterial({ color: akisRenk }), n); ufleme.userData.akis = true; ufleme.frustumCulled = false;
    const m4 = new THREE.Matrix4(), yer = [];
    for (let i = 0; i < n; i++) { const k = Math.floor(rnd() * (ic.length - 1)), u = rnd(), f = f0 + rnd() * A, r = ic[k][0] + (ic[k + 1][0] - ic[k][0]) * u, y = ic[k][1] + (ic[k + 1][1] - ic[k][1]) * u; yer.push([r, y, f, rnd()]); m4.compose(new THREE.Vector3(Math.sin(f) * r * 0.999, y, Math.cos(f) * r * 0.999), new THREE.Quaternion(), new THREE.Vector3(0.0012, 0.0012, 0.0012)); gozenek.setMatrixAt(i, m4); }
    g.add(gozenek, ufleme); ufleme.userData.yer = yer;
  }
  /* gaz yüzü kaplaması: sıcaklık rengi (köşe rengi; sayfa model sonucundan boyar). Hafif içe (çakışma titremesi olmasın). */
  const kap = new THREE.Mesh(yuzeyGeo(THREE, otele(ic, -0.0006), f0, f1, nf(A)), new THREE.MeshBasicMaterial({ vertexColors: true, transparent: true, opacity: 0.9, side: THREE.DoubleSide, toneMapped: false, depthWrite: false }));
  kap.name = 'gaz yüzü sıcaklığı'; kap.renderOrder = 2; kap.userData.akis = true; g.add(kap);
  /* film perdesi: içe doğru ince, eklemeli, soğutucu renginde; yoğunluk η(y) */
  let film = null;
  if (tur === 'film') {
    film = new THREE.Mesh(yuzeyGeo(THREE, otele(ic, -0.004), f0, f1, nf(A)), new THREE.MeshBasicMaterial({ vertexColors: true, transparent: true, opacity: 1, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide }));
    film.name = 'film perdesi'; film.renderOrder = 3; film.userData.akis = true; g.add(film);
    const yF = -0.42 * Math.min(...ic.map(p => p[0])), p = [];   // yarık manifoldu (dış)
    for (const [r, y] of ic) if (Math.abs(y - yF) < 0.02) p.push([r, y]);
    if (p.length >= 2) g.add(K.mesh(halkaDilimGeo(THREE, otele(p, t + h + tj), otele(p, t + h + tj + 0.012), f0, fP, nf(A)), 'paslanmaz', { kes: false, isim: 'film yarığı manifoldu' }));
  }
  const renkYaz = (me, f) => { if (!me) return; const g2 = me.geometry, c = g2.attributes.color, p = g2.attributes.position; for (let i = 0; i < c.count; i++) { const [r, gg, b] = f(p.getY(i)); c.setXYZ(i, r, gg, b); } c.needsUpdate = true; };
  const ayarla = ({ t: zaman = 0, akis = 1 } = {}) => {
    for (const c of akislar) c.userData.ayarla({ t: zaman, hiz: 0.25 * boyY, yogun: akis });
    if (ufleme) {
      const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), s = new THREE.Vector3(), p = new THREE.Vector3(), yer = ufleme.userData.yer;
      for (let i = 0; i < yer.length; i++) { const [r, y, f, ph] = yer[i], u = ((zaman * 0.6 + ph) % 1), rr = r - u * 0.02; p.set(Math.sin(f) * rr, y - u * 0.01, Math.cos(f) * rr); const k = akis > 0 ? 0.0014 * (1 - u) : 0; s.set(k, k, k); m4.compose(p, q, s); ufleme.setMatrixAt(i, m4); }
      ufleme.instanceMatrix.needsUpdate = true;
    }
    return {};
  };
  ayarla({});
  return K.bitir({ ad: 'Soğutma duvarı dilimi', kaynak: 'gösterim: katman sırası RS-25 / Vulcain kanallı astar (bakır alaşım + elektroform nikel), F-1 / RS-25 tüp duvar, ablatif ve ışınım soğutmalı levha genel yapısı; radyal katmanlar ×' + B + ' büyütülmüş', olcek: rMax * 2,
    baglanti: { enjektor: [0, 0, 0], kesit: [0, ust, 0] }, ayarla,
    parcalar: { kaplama: kap, film, akislar, gozenek, ufleme, astarDis, buyut: B, yuzeyRenk: (f) => renkYaz(kap, f), filmYogun: (f) => renkYaz(film, (y) => { const k = f(y); const c = new THREE.Color(akisRenk); return [c.r * k, c.g * k, c.b * k]; }) } });
}
/* yardımcılar: indeksli geometrileri tek indeksli geometride topla (yalnız konum + normal); ters yüz (iç tüp yüzeyi) */
function geoBirlestirBasit(THREE, liste) {
  let nv = 0, ni = 0; for (const g of liste) { nv += g.attributes.position.count; ni += g.index.count; }
  const pos = new Float32Array(nv * 3), nor = new Float32Array(nv * 3), idx = new Uint32Array(ni); let ov = 0, oi = 0;
  for (const g of liste) { if (!g.attributes.normal) g.computeVertexNormals(); pos.set(g.attributes.position.array, ov * 3); nor.set(g.attributes.normal.array, ov * 3); const ix = g.index.array; for (let k = 0; k < ix.length; k++) idx[oi++] = ix[k] + ov; ov += g.attributes.position.count; }
  const b = new THREE.BufferGeometry(); b.setAttribute('position', new THREE.BufferAttribute(pos, 3)); b.setAttribute('normal', new THREE.BufferAttribute(nor, 3)); b.setIndex(new THREE.BufferAttribute(idx, 1));
  return b;
}
/* meridyen düzlemindeki tüp (φ = fm sabit): halka tabanı N = T × e_φ ve e_φ; normaller kapalı biçimde (ters: iç yüz, içe bakar) */
function tupGeo(THREE, m, fm, olc, radyal, ters) {
  const n = m.length, pos = [], nor = [], idx = [], ef = new THREE.Vector3(Math.cos(fm), 0, -Math.sin(fm)), T = new THREE.Vector3(), Nv = new THREE.Vector3(), d = new THREE.Vector3();
  for (let i = 0; i < n; i++) {
    T.subVectors(m[Math.min(n - 1, i + 1)][0], m[Math.max(0, i - 1)][0]).normalize(); Nv.crossVectors(T, ef).normalize();
    for (let j = 0; j <= radyal; j++) { const a = j / radyal * TAM; d.copy(Nv).multiplyScalar(Math.cos(a)).addScaledVector(ef, Math.sin(a)); const c = m[i][0], r = m[i][1] * olc; pos.push(c.x + d.x * r, c.y + d.y * r, c.z + d.z * r); const k = ters ? -1 : 1; nor.push(d.x * k, d.y * k, d.z * k); }
  }
  const W = radyal + 1;
  for (let i = 0; i < n - 1; i++) for (let j = 0; j < radyal; j++) { const a = i * W + j, b = a + 1, c = a + W + 1, e = a + W; if (ters) idx.push(a, b, c, a, c, e); else idx.push(a, c, b, a, e, c); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('normal', new THREE.Float32BufferAttribute(nor, 3)); g.setIndex(idx);
  return g;
}
function tohumluSayi(seed) { let a = seed >>> 0; return () => { a = (a + 0x6D2B79F5) | 0; let t = Math.imul(a ^ (a >>> 15), 1 | a); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; }
