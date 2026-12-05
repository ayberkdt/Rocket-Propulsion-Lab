/* enjektor.mjs — enjektör elemanları ve tam enjektör kafası (2026-12-05; 2026-12-04 sürümünün gerçekçi yeniden yazımı).
 * Eksen: enjeksiyon −Y yönünde (yüz plakası y = 0, eleman gövdesi yukarıda, oda aşağıda). Kesit 'yarim' (+Z yarısı).
 * Sprey açıları ve hızlar çağırandan gelir (sayfa: enj-model.mjs hesapla → girdapAci, vO, vF, delta, koni):
 *   girdap  α (koni yarım açısı, rad)      çarpışmalı  γ (jet açısı), δ (bileşke sapması)      pintle  θ = atan(TMR)
 * Püskürtme: levha → bağ → damla (enjektor2.mjs; damla çapı Rosin-Rammler q = 2,5 VARSAYIM). Hepsi GÖSTERİMDİR.
 *
 * KAYNAKLAR (erişim 2026-12-05): Wikipedia "RS-25": ana enjektör ve kubbe sıcak gaz manifolduna kaynaklıdır; yapı koaksiyel
 *   oksijen-hidrojen enjektördür. Eleman SAYISI (≈ 600) ve bölme (baffle) deseni görevin tanımından alındı, bu oturumda
 *   birincil kaynaktan DOĞRULANMADI. Wikipedia "Rocketdyne F-1": koaksiyel enjektör tasarımları denendi, enjektör plakası
 *   var; bölme sayısı ve delik sayısı yazılmadı. Wikipedia "SpaceX Merlin": pintle tipi enjektör (Apollo LM iniş motorundan).
 *   Kafadaki eleman sayısı halka aralığından türer (varsayılan 11 halka ≈ 400 eleman) — gerçek bir kafanın deseni DEĞİLDİR.
 *   Boyut oranları (post, halka aralığı, plaka kalınlığı) GÖSTERİMDİR. */
import { kurucu, donelGeo, cylGeoY, pahliKutuGeo, civatalar, daireKonum, somunGeo, AKIS_RENK, kelepce, TAM, tohumlu, eksenX, yanRakor, boru, coneGeoY, birlestir, kaynakGeo, oHalkaGeo } from './temel.mjs';
import { spreyKatmanli, koniLevha, yelpazeLevha, tegetGeo, hacim, levhaKirilma, kurKaymaElemani, kurDusBasligi } from './enjektor2.mjs';
export { kurKaymaElemani, kurDusBasligi };

/* ── eski püskürtme: örnekli damlacıklar (dışa aktarma korunur) ── */
export function sprey(K, { n = 400, yol, boyut = 0.0015, renkler = [AKIS_RENK.lox], tohum = 3, kes = true } = {}) {
  const { THREE } = K, rnd = tohumlu(tohum);
  const geo = new THREE.IcosahedronGeometry(1, 0), mz = new THREE.MeshBasicMaterial({ color: 0xffffff, toneMapped: true });
  const me = new THREE.InstancedMesh(geo, mz, n); me.frustumCulled = false; me.castShadow = false; me.userData.akis = true;
  if (kes) K.kesKayit(me);
  const D = Array.from({ length: n }, (_, i) => ({ faz: rnd(), a: rnd(), b: rnd(), c: rnd(), k: i % renkler.length }));
  const col = new THREE.Color();
  D.forEach((d, i) => { col.set(renkler[d.k]); me.setColorAt(i, col); });
  const m4 = new THREE.Matrix4(), p = [0, 0, 0];
  me.userData.ayarla = ({ t = 0, hiz = 1, yogun = 1, ek = {} } = {}) => {
    for (let i = 0; i < n; i++) {
      const d = D[i], u = ((d.faz + hiz * t) % 1 + 1) % 1, on = i / n < yogun && hiz > 0;
      const s = on ? boyut * yol(d, u, p, ek) : 0;
      m4.makeScale(s, s, s); m4.setPosition(p[0], p[1], p[2]); me.setMatrixAt(i, m4);
    }
    me.instanceMatrix.needsUpdate = true;
  };
  me.userData.ayarla({ t: 0, hiz: 0 });
  return me;
}

/* iç sınırı dışa bakan "boşluk" için ters geometri (örnekli boşluk: K.bosluk yalnız tek ağ alır) */
function tersGeo(g) {
  g = g.index ? g.toNonIndexed() : g.clone(); const p = g.attributes.position, n = g.attributes.normal;
  for (let i = 0; i < p.count; i += 3) for (const at of [p, n, g.attributes.uv].filter(Boolean)) for (let k = 0; k < at.itemSize; k++) { const a = at.getComponent(i, k); at.setComponent(i, k, at.getComponent(i + 2, k)); at.setComponent(i + 2, k, a); }
  for (let i = 0; i < n.count; i++) n.setXYZ(i, -n.getX(i), -n.getY(i), -n.getZ(i));
  return g;
}

/**
 * EŞ EKSENLİ GİRDAPLI ELEMAN (çift girdap, RD-170/RD-180 sınıfı yapı; gösterim). secenek: cap (eleman dış çapı, m), alfa (LOX
 * koni yarım açısı, rad), alfaYak (yakıt koni açısı, rad; varsayılan 0,7·alfa — gösterim), detay.
 * Gerçek geometri: LOX postu (kapalı tepe, 4 teğet giriş, girdap odası, yakınsak koni, lüle, geri çekilme = recess, ince uç
 * kalınlığı), yakıt kovanı (4 teğet yarık, halka aralığı), yüz plakası, ara plaka, kaynak ve lehim (braze) izleri.
 * Kesitte: LOX manifoldu → teğet girişler → girdap odası (hava çekirdekli sıvı filmi) → lüle; yakıt manifoldu → yarıklar → halka.
 * ayarla({ t, akis 0..1, hiz }) — hiz: görsel damlacık hızı çarpanı.
 */
export function kurGirdapElemani(THREE, M, secenek = {}) {
  const D = secenek.cap ?? 0.02, K = kurucu(THREE, M, { ...secenek, olcek: D, kesitTur: 'yarim' }), g = K.kok;
  const alfa = secenek.alfa ?? 0.9, alfaY = secenek.alfaYak ?? alfa * 0.7;
  const rn = 0.075 * D, rs = 0.19 * D, rPo = 0.27 * D, rSi = 0.36 * D, rSo = 0.45 * D, Rp = 1.5 * D;
  const tF = 0.14 * D, hY = 0.55 * D, tA = 0.14 * D, hO = 0.75 * D, tU = 0.12 * D;
  const yA0 = tF + hY, yO0 = yA0 + tA, yU0 = yO0 + hO, yT = yU0 + tU;
  const rec = 0.18 * D, yOr = rec + 0.1 * D, yCn = 0.55 * D, yCh = yO0 + 0.55 * hO, yPT = yO0 + 0.62 * hO, uc = 0.04 * D, seg = K.s(48);
  /* plakalar ve dış duvar */
  g.add(K.mesh(donelGeo(THREE, [[rSo, 0], [Rp, 0, 0.008 * D], [Rp, tF, 0], [rSo, tF]], { seg: K.s(72) }), 'bakir', { isim: 'yüz plakası' }));
  g.add(K.mesh(donelGeo(THREE, [[rSo, yA0], [Rp, yA0], [Rp, yO0], [rSo, yO0]], { seg: K.s(72) }), 'paslanmaz', { isim: 'ara plaka' }));
  g.add(K.mesh(donelGeo(THREE, [[Rp - 0.07 * D, 0], [Rp, 0], [Rp, yT, 0.008 * D], [Rp - 0.07 * D, yT]], { seg: K.s(72) }), 'paslanmaz', { isim: 'dış duvar' }));
  g.add(K.mesh(donelGeo(THREE, [[0, yU0], [Rp, yU0], [Rp, yT, 0.01 * D], [0, yT]], { seg: K.s(72) }), 'paslanmaz', { isim: 'üst kapak' }));
  /* yakıt kovanı: halka aralığının dış duvarı; ara plakada tabana kapalı */
  g.add(K.mesh(donelGeo(THREE, [[rSi, 0], [rSo, 0], [rSo, yO0], [rPo * 1.001, yO0], [rPo * 1.001, yA0], [rSi, yA0]], { seg }), 'paslanmaz', { isim: 'yakıt kovanı' }));
  /* LOX postu: kapalı tepe, girdap odası, yakınsak koni, lüle; uç kalınlığı 0,04·D; lüle ağzı yüzün 0,18·D üstünde (recess) */
  g.add(K.mesh(donelGeo(THREE, [[0, yPT], [rPo, yPT, 0.008 * D], [rPo, rec + 0.07 * D], [rn + uc, rec], [rn, rec], [rn, yOr], [rs, yCn], [rs, yCh], [0, yCh]], { seg }), 'inconel', { isim: 'LOX postu' }));
  g.add(K.bosluk(tegetGeo(THREE, { n: 4, rOff: rs - 0.035 * D, rp: 0.035 * D, y: yO0 + 0.25 * hO, rDis: rPo + 0.02 * D, faz: 0.3, seg: 10 })));   // LOX teğet girişleri
  g.add(K.bosluk(tegetGeo(THREE, { n: 4, rOff: rSi - 0.045 * D, rp: 0.035 * D, y: tF + 0.5 * hY, rDis: rSo + 0.01 * D, faz: 0.8, seg: 10 })));  // yakıt teğet yarıkları
  /* kaynak ve lehim izleri */
  for (const [r, y, k, ad, isim] of [[rSo, tF, 0.012 * D, 'bakir', 'lehim (braze) izi'], [rPo, yA0, 0.01 * D, 'bakir', 'lehim (braze) izi'], [rSo, yO0, 0.01 * D, 'bakir', 'lehim (braze) izi'], [Rp, tF, 0.014 * D, 'paslanmaz', 'çevre kaynağı'], [Rp, yU0, 0.014 * D, 'paslanmaz', 'çevre kaynağı']]) {
    const w = K.mesh(kaynakGeo(THREE, r, k, { seg: K.s(96) }), ad, { isim }); w.position.y = y; g.add(w);
  }
  /* sıvı hacimleri (yarı saydam): yakıt halkası ve manifoldu, LOX kubbe manifoldu, girdap odasında hava çekirdekli film */
  const h = 0.55;
  g.add(hacim(K, [[rPo * 1.004, 0.002 * D, -1], [rSi * 0.996, 0.002 * D, -1], [rSi * 0.996, yA0 - 0.003 * D, -1], [rPo * 1.004, yA0 - 0.003 * D, -1]], AKIS_RENK.rp1, 0.3));
  g.add(hacim(K, [[rSo * 1.01, tF + 0.003 * D, -1], [Rp - 0.075 * D, tF + 0.003 * D, -1], [Rp - 0.075 * D, yA0 - 0.003 * D, -1], [rSo * 1.01, yA0 - 0.003 * D, -1]], AKIS_RENK.rp1, 0.14));
  g.add(hacim(K, [[rPo * 1.01, yO0 + 0.003 * D, -1], [Rp - 0.075 * D, yO0 + 0.003 * D, -1], [Rp - 0.075 * D, yU0 - 0.003 * D, -1], [rPo * 1.01, yU0 - 0.003 * D, -1]], AKIS_RENK.lox, 0.14));
  g.add(hacim(K, [[rn * h, rec + 0.001 * D, -1], [rn * 0.99, rec + 0.001 * D, -1], [rn * 0.99, yOr, -1], [rs * 0.99, yCn, -1], [rs * 0.99, yCh - 0.002 * D, -1], [rs * h, yCh - 0.002 * D, -1], [rs * h, yCn, -1], [rn * h, yOr, -1]], AKIS_RENK.lox, 0.5));
  /* bağlantılar: LOX girişi (+X), yakıt girişi (−X), cıvata halkası */
  const rkO = yanRakor(K, 0.5 * D, 1, yO0 + 0.5 * hO, 1.4); rkO.position.x = Rp; g.add(rkO);
  const rkY = yanRakor(K, 0.5 * D, -1, tF + 0.5 * hY, 1.4); rkY.position.x = -Rp; g.add(rkY);
  const cv = civatalar(K, daireKonum(Rp - 0.035 * D, 12, yT), 0.05 * D); if (cv) g.add(cv);
  /* püskürtme: iki içi boş koni levhası → bağlar → damlalar */
  const L = 3.2 * D, Lb = 0.4, rY0 = (rPo + rSi) / 2;
  const levhaO = koniLevha(K, { r0: rn, alfa, L, Lb, renk: AKIS_RENK.lox, opaklik: 0.42, faz: 0.4 }); levhaO.position.y = rec;
  const levhaY = koniLevha(K, { r0: rY0, alfa: alfaY, L, Lb: 0.46, renk: AKIS_RENK.rp1, opaklik: 0.36, faz: 1.7 });
  g.add(levhaO, levhaY);
  const yolK = (r0, a0, y0, don, lb, ph) => (d, u, o) => {
    const fi0 = d.b * TAM, uA = lb * levhaKirilma(fi0, ph), uB = uA + 0.16, s = u * L, fi = fi0 + u * don;
    const tg = Math.tan(a0) * (0.92 + 0.16 * d.a), r = r0 + s * tg * (u > uA ? 1 + 0.2 * (u - uA) : 1);
    o.p[0] = Math.sin(fi) * r; o.p[1] = y0 - s; o.p[2] = Math.cos(fi) * r;
    o.d[0] = Math.sin(fi) * tg + Math.cos(fi) * 0.35; o.d[1] = -1; o.d[2] = Math.cos(fi) * tg - Math.sin(fi) * 0.35;
    if (u < uA) return 0; if (u < uB) { o.a = (u - uA) / (uB - uA); return 1; } return 2;
  };
  const loxS = spreyKatmanli(K, { n: K.Y ? 900 : 360, boyut: 0.011 * D, renkler: [AKIS_RENK.lox], tohum: 5, yol: yolK(rn, alfa, rec, 2.2, Lb, 0.4) });
  const yakS = spreyKatmanli(K, { n: K.Y ? 700 : 280, boyut: 0.011 * D, renkler: [AKIS_RENK.rp1], tohum: 9, yol: yolK(rY0, alfaY, 0, -1.6, 0.46, 1.7) });
  g.add(loxS, yakS);
  const ayarla = ({ t = 0, akis = 1, hiz = 0.9 } = {}) => {
    loxS.userData.ayarla({ t, hiz, yogun: akis }); yakS.userData.ayarla({ t: t + 0.37, hiz: hiz * 0.85, yogun: akis });
    for (const [l, k] of [[levhaO, 0.42], [levhaY, 0.36]]) { l.visible = akis > 0.02; l.material.opacity = k * kelepce(akis, 0, 1); }
    return {};
  };
  ayarla({ t: 0.5 });
  return K.bitir({ ad: 'Eş eksenli girdaplı enjektör elemanı', kaynak: 'gösterim (çift girdaplı eleman yapısı, RD-170/RD-180 sınıfı; boyut oranları varsayım); koni açısı enj-model.mjs girdap çözümünden; damla çapı Rosin-Rammler q = 2,5 VARSAYIM', olcek: D,
    baglanti: { oks: [Rp + 1.4 * 0.5 * D, yO0 + 0.5 * hO, 0], yak: [-Rp - 1.4 * 0.5 * D, tF + 0.5 * hY, 0], cikis: [0, 0, 0] }, ayarla,
    parcalar: { lox: loxS, yakit: yakS, loxLevha: levhaO, yakLevha: levhaY, plaka: g, akis: new THREE.Group(), damla: loxS.userData.damla, olcu: { rn, rs, rPo, rSi, rSo, Rp, rec, yO0, yA0, yT, yCh, yPT, yCn } } });
}

/**
 * ÇARPIŞMALI ELEMANLAR (karşıt ikili, benzer ikili, üçlü), üç eleman sıra hâlinde. secenek: cap (yüz plakası parçası boyu, m),
 * tur 'ikili' (unlike doublet: LOX ↔ yakıt) | 'ikiz' (like-on-like: LOX ↔ LOX ve yakıt ↔ yakıt) | 'uclu', gama (jet yarı açısı, rad),
 * delta (bileşke sapması, rad; ikili için carpismaAcisi'ndan). ayarla({ t, akis 0..1, hiz, delta }).
 * Orifisler yüze γ açısıyla delinir ve çarpışma noktasında (yüzün 0,35·D altı) buluşur; üstlerinde besleme cepleri.
 * Yelpaze levhası jet düzlemine diktir; kenarında bağlar, ötesinde damlalar.
 */
export function kurCarpismali(THREE, M, secenek = {}) {
  const D = secenek.cap ?? 0.06, K = kurucu(THREE, M, { ...secenek, olcek: D, kesitTur: 'yarim' }), g = K.kok, uclu = secenek.tur === 'uclu', ikiz = secenek.tur === 'ikiz';
  const gama = secenek.gama ?? 0.52, T = 0.18 * D, W = 3.1 * D, Z = 0.7 * D, Hu = 0.34 * D, ad = 0.95 * D;
  g.add(K.mesh(pahliKutuGeo(W, T, Z, 0.012 * D).translate(0, T / 2, 0), 'bakir', { isim: 'yüz plakası' }));
  g.add(K.mesh(pahliKutuGeo(W, Hu, Z, 0.012 * D).translate(0, T + Hu / 2, 0), 'paslanmaz', { isim: 'manifold plakası' }));
  const lim = 0.35 * D, s = 2 * lim * Math.tan(gama);       // çarpışma mesafesi ve delik aralığı (aynı noktada buluşma)
  const xs = [-ad, 0, ad], jetler = [], col = [], cepO = [], cepY = [];
  const delik = (x0, aci, r, lox) => {
    const L = T / Math.cos(aci), c = cylGeoY(r, r, L, K.s(12)); c.rotateZ(aci); const xUst = x0 - Math.tan(aci) * T; c.translate(x0 - Math.tan(aci) * T / 2, T / 2, 0); g.add(K.bosluk(c, 'bakir'));   // aşağı jet yönü (sin a, −cos a)
    (lox ? cepO : cepY).push(cylGeoY(0.1 * D, 0.1 * D, 0.24 * D, K.s(16)).translate(xUst, T + 0.12 * D, 0));
    const ag = K.mesh(cylGeoY(r * 1.05, r * 1.05, 0.003 * D, 12).rotateZ(aci), 'karanlik', { kes: false }); ag.position.set(x0, -0.0005 * D, 0); g.add(ag);
  };
  xs.forEach((xe, i) => {
    if (uclu) {
      delik(xe - s / 2, gama, 0.022 * D, true); delik(xe + s / 2, -gama, 0.022 * D, true); delik(xe, 0, 0.03 * D, false);
      jetler.push({ x0: xe - s / 2, aci: gama, renk: AKIS_RENK.lox, r: 0.02 * D }, { x0: xe + s / 2, aci: -gama, renk: AKIS_RENK.lox, r: 0.02 * D }, { x0: xe, aci: 0, renk: AKIS_RENK.rp1, r: 0.026 * D, merkez: true });
    } else if (ikiz) {
      const lox = i % 2 === 0, r = (lox ? 0.024 : 0.02) * D, renk = lox ? AKIS_RENK.lox : AKIS_RENK.rp1;
      delik(xe - s / 2, gama, r, lox); delik(xe + s / 2, -gama, r, lox);
      jetler.push({ x0: xe - s / 2, aci: gama, renk, r: r * 0.85 }, { x0: xe + s / 2, aci: -gama, renk, r: r * 0.85 });
    } else {
      delik(xe - s / 2, gama, 0.026 * D, true); delik(xe + s / 2, -gama, 0.022 * D, false);
      jetler.push({ x0: xe - s / 2, aci: gama, renk: AKIS_RENK.lox, r: 0.024 * D }, { x0: xe + s / 2, aci: -gama, renk: AKIS_RENK.rp1, r: 0.02 * D });
    }
    col.push(xe);
  });
  /* besleme cepleri (boşluk) ve sıvı dolgusu */
  if (cepO.length) { g.add(K.bosluk(birlestir(THREE, cepO))); g.add(K.bosluk(birlestir(THREE, cepY))); }
  const dolgu = (geos, renk) => { if (!geos.length) return; const me = new THREE.Mesh(birlestir(THREE, geos.map(x => x.clone().scale(0.97, 0.96, 0.97))), new THREE.MeshStandardMaterial({ color: renk, metalness: 0, roughness: 0.25, transparent: true, opacity: 0.3, depthWrite: false })); me.userData.akis = true; me.renderOrder = 1; K.kesKayit(me); g.add(me); };
  dolgu(cepO, AKIS_RENK.lox); dolgu(cepY, AKIS_RENK.rp1);
  for (const sg of [-1, 1]) { const rk = yanRakor(K, 0.34 * D, sg, T + Hu * 0.55, 1.3); rk.position.x = sg * W / 2; g.add(rk); }
  /* sıvı sütunları: delikten çarpışma noktasına (çözünmüş jet, sürekli) */
  const sutunlar = jetler.map(j => {
    const L = j.merkez ? lim : lim / Math.cos(j.aci), me = new THREE.Mesh(cylGeoY(j.r, j.r * 0.9, L, 10), new THREE.MeshBasicMaterial({ color: j.renk, transparent: true, opacity: 0.85, depthWrite: false }));
    me.geometry.translate(0, -L / 2, 0); me.rotation.z = j.aci; me.position.set(j.x0, 0, 0); me.userData.akis = true; g.add(me); return me;
  });
  /* yelpaze levhası: jet düzlemine (XY) dik, Z boyunca açılır; bileşke yönü −Y'den δ kadar sapar */
  const S = 1.6 * D, psiM = 1, Lb = 0.5;
  const karisim = new THREE.Color(AKIS_RENK.lox).lerp(new THREE.Color(AKIS_RENK.rp1), 0.35);
  const levha = yelpazeLevha(K, { S, Lb, psiM, renk: '#' + karisim.getHexString(), opaklik: 0.36 }); levha.count = col.length; g.add(levha);
  const renkler = uclu ? [AKIS_RENK.lox, AKIS_RENK.lox, AKIS_RENK.rp1] : [AKIS_RENK.lox, AKIS_RENK.rp1];
  const alt = (k) => ikiz ? (k === 0 ? [0, 2] : [1]) : col.map((_, i) => i);
  const fan = spreyKatmanli(K, { n: K.Y ? 1800 : 600, boyut: 0.0075 * D, renkler, tohum: 21, yol: (d, u, o, ek) => {
    const liste = alt(d.k), e = liste[Math.min(liste.length - 1, Math.floor(d.a * liste.length))], xe = col[e], del = ek.delta ?? 0;
    const sY = u * S, yay = (d.b - 0.5) * 2 * psiM, yan = Math.sin(yay) * sY, ileri = Math.cos(yay) * sY;
    const kar = (d.k === 0 ? -1 : 1) * (1 - u) * 0.04 * D;
    o.p[0] = xe + Math.sin(del) * ileri + kar; o.p[1] = -lim - Math.cos(del) * ileri; o.p[2] = yan + (d.c - 0.5) * u * 0.05 * D;
    o.d[0] = Math.cos(yay) * Math.sin(del); o.d[1] = -Math.cos(yay) * Math.cos(del); o.d[2] = Math.sin(yay);
    const uA = Lb * (0.75 + 0.25 * Math.cos(yay * 1.2)) * levhaKirilma(yay * 3, 0), uB = uA + 0.14;
    if (u < uA) return 0; if (u < uB) { o.a = (u - uA) / (uB - uA); return 1; } return 2;
  } });
  g.add(fan);
  const civ = civatalar(K, [[-1, -1], [-1, 1], [1, -1], [1, 1], [0, -1], [0, 1]].map(([a, b]) => ({ p: [a * W * 0.46, T + Hu, b * Z * 0.36], n: [0, 1, 0] })), 0.05 * D); if (civ) g.add(civ);
  const m4 = new THREE.Matrix4(), q4 = new THREE.Quaternion(), zE = new THREE.Vector3(0, 0, 1), v3 = new THREE.Vector3(), one = new THREE.Vector3(1, 1, 1);
  const ayarla = ({ t = 0, akis = 1, hiz = 1.1, delta = secenek.delta ?? 0 } = {}) => {
    for (const me of sutunlar) { me.visible = akis > 0.02; me.material.opacity = 0.85 * akis; }
    fan.userData.ayarla({ t, hiz, yogun: akis, ek: { delta } });
    q4.setFromAxisAngle(zE, delta);
    col.forEach((xe, i) => { m4.compose(v3.set(xe, -lim, 0), q4, one); levha.setMatrixAt(i, m4); }); levha.instanceMatrix.needsUpdate = true;
    levha.visible = akis > 0.02; levha.material.opacity = 0.36 * akis;
    return {};
  };
  ayarla({ t: 0.5 });
  const tur = uclu ? 'Çarpışmalı üçlü elemanlar' : ikiz ? 'Çarpışmalı benzer ikili (like-on-like) elemanlar' : 'Çarpışmalı karşıt ikili elemanlar';
  return K.bitir({ ad: tur, kaynak: 'gösterim (delik deseni temsilî); bileşke açı fizik.mjs carpismaAcisi; damla çapı Rosin-Rammler q = 2,5 VARSAYIM', olcek: D,
    baglanti: { oks: [-W / 2 - 0.34 * D * 1.3, T + Hu * 0.55, 0], yak: [W / 2 + 0.34 * D * 1.3, T + Hu * 0.55, 0] }, ayarla, parcalar: { fan, sutunlar, cizgi: lim, levha, damla: fan.userData.damla, aralik: s } });
}

/**
 * PINTLE ENJEKTÖR (Merlin / TRW sınıfı yapı). secenek: cap (pintle çapı Dp, m), teta (koni yarım açısı, rad).
 * Radyal LOX jetleri pintle ucundaki iki sıra delikten, yakıt pintle çevresindeki halka aralıktan eksenel tabaka olarak çıkar;
 * çarpışan iki akım θ = atan(TMR) açısıyla içi boş koni levhası yapar; levha → bağ → damla.
 * ayarla({ t, akis, kisma 0.3..1, teta }) — kısma manşonu konumu (TRW LMDE tipi hareketli manşon; Merlin 1D'de manşon yoktur,
 * gösterim). Kaynak: Wikipedia "SpaceX Merlin" — enjektör pintle tipinde (Apollo LM iniş motorundan); ölçüler gösterim.
 */
export function kurPintle(THREE, M, secenek = {}) {
  const D = secenek.cap ?? 0.04, K = kurucu(THREE, M, { ...secenek, olcek: D, kesitTur: 'yarim' }), g = K.kok, rp = D / 2;
  /* enjektör gövdesi (yakıt manifoldu halkası) + pintle tutucusu. rp·1,5 = 0,75·D: aynı noktayı iki kez yazmak köşe yuvarlamada sıfır boy → NaN verir */
  g.add(K.mesh(donelGeo(THREE, [[rp * 1.12, 0], [2.4 * D, 0, 0.01 * D], [2.4 * D, 0.5 * D, 0.02 * D], [1.0 * D, 0.55 * D, 0.06 * D], [rp * 1.5, 1.1 * D, 0.02 * D], [rp * 1.5, 0.3 * D, 0], [rp * 1.12, 0.2 * D, 0]], { seg: K.s(72) }), 'paslanmaz', { isim: 'enjektör gövdesi' }));
  g.add(K.bosluk((() => { const c = donelGeo(THREE, [[rp * 1.55, 0.25 * D], [1.6 * D, 0.25 * D], [1.6 * D, 0.42 * D], [rp * 1.55, 0.42 * D]], { seg: K.s(48) }); return c; })()));
  g.add(hacim(K, [[rp * 1.56, 0.255 * D, -1], [1.59 * D, 0.255 * D, -1], [1.59 * D, 0.415 * D, -1], [rp * 1.56, 0.415 * D, -1]], AKIS_RENK.rp1, 0.22));
  g.add(hacim(K, [[rp * 1.005, -0.02 * D, -1], [rp * 1.11, -0.02 * D, -1], [rp * 1.11, 0.22 * D, -1], [rp * 1.005, 0.22 * D, -1]], AKIS_RENK.rp1, 0.3));
  g.add(hacim(K, [[0.001, -0.34 * D, -1], [rp * 0.6, -0.34 * D, -1], [rp * 0.6, 2.4 * D, -1], [0.001, 2.4 * D, -1]], AKIS_RENK.lox, 0.3));
  const rk = yanRakor(K, D * 0.5, 1, 0.34 * D, 1.4); rk.position.x = 2.4 * D; g.add(rk);
  const rk2 = yanRakor(K, D * 0.5, -1, 0.34 * D, 1.4); rk2.position.x = -2.4 * D; g.add(rk2);
  /* pintle: içi boş (LOX), ucu kapalı, iki sıra radyal delik */
  const pinP = [[0, -0.62 * D], [rp * 0.6, -0.62 * D, 0.02 * D], [rp, -0.48 * D, 0.03 * D], [rp, 2.2 * D, 0], [rp * 1.6, 2.2 * D, 0.01 * D], [rp * 1.6, 2.45 * D, 0.01 * D], [rp * 0.62, 2.45 * D], [rp * 0.62, -0.38 * D, 0], [0, -0.42 * D]];
  g.add(K.mesh(donelGeo(THREE, pinP, { seg: K.s(64) }), 'paslanmaz', { isim: 'pintle' }));
  const nD = 16, sira = [[-0.3 * D, 0.06 * D], [-0.16 * D, 0.04 * D]], deliklar = [];
  for (const [y, r] of sira) for (let i = 0; i < nD; i++) {
    const f = (i + (y > -0.2 * D ? 0.5 : 0)) / nD * TAM; deliklar.push({ y, r, f });
    const c = cylGeoY(r, r, rp * 0.45, 10); c.rotateX(Math.PI / 2); c.rotateY(f); c.translate(Math.sin(f) * rp * 0.8, y, Math.cos(f) * rp * 0.8); g.add(K.bosluk(c));
  }
  const ag = K.ornekli(cylGeoY(1, 1, 1, 10), 'karanlik', deliklar.length), m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), Yv = new THREE.Vector3(0, 1, 0);
  deliklar.forEach((d, i) => { q.setFromUnitVectors(Yv, new THREE.Vector3(Math.sin(d.f), 0, Math.cos(d.f))); m4.compose(new THREE.Vector3(Math.sin(d.f) * rp * 1.001, d.y, Math.cos(d.f) * rp * 1.001), q, new THREE.Vector3(d.r, 0.004 * D, d.r)); ag.setMatrixAt(i, m4); });
  g.add(ag);
  /* kısma manşonu: yakıt halka aralığını daraltır (eksenel kayar) */
  const manson = K.mesh(donelGeo(THREE, [[rp * 1.06, -0.04 * D], [rp * 1.38, -0.04 * D, 0.01 * D], [rp * 1.38, 0.7 * D, 0], [rp * 1.06, 0.7 * D]], { seg: K.s(48) }), 'titanyum', { isim: 'kısma manşonu' });
  g.add(manson);
  const LOXflanş = K.mesh(donelGeo(THREE, [[rp * 0.62, 2.45 * D], [rp * 2.2, 2.45 * D, 0.01 * D], [rp * 2.2, 2.6 * D, 0.01 * D], [rp * 0.62, 2.6 * D]], { seg: K.s(48) }), 'paslanmaz'); g.add(LOXflanş);
  const cv = civatalar(K, daireKonum(rp * 1.85, 6, 2.6 * D), 0.06 * D); if (cv) g.add(cv);
  for (const [r, y] of [[rp * 1.3, 2.2 * D], [rp * 1.0, 0.6 * D]]) { const o = K.mesh(oHalkaGeo(THREE, r, 0.03 * D), 'kaucuk', { golge: false }); o.position.y = y; g.add(o); }
  const kw = K.mesh(kaynakGeo(THREE, rp * 1.5, 0.014 * D, { seg: K.s(72) }), 'paslanmaz', { isim: 'çevre kaynağı' }); kw.position.y = 1.1 * D; g.add(kw);
  g.add(boru(K, [[0, 2.6 * D, 0], [0, 3.1 * D, 0], [0.4 * D, 3.5 * D, 0], [1.4 * D, 3.6 * D, 0]], rp * 0.6, 'paslanmaz'));
  /* püskürtme: radyal LOX jetleri (sütun) + yakıt perdesi → levha → bağ → damla */
  const L = 2.6 * D, r0 = rp + 0.18 * D, yI = -0.22 * D, teta0 = secenek.teta ?? 0.6;
  const jetG = K.ornekli(cylGeoY(0.024 * D, 0.02 * D, 0.2 * D, 8), 'lox', deliklar.length, { kes: false, golge: false });
  deliklar.forEach((d, i) => { q.setFromUnitVectors(Yv, new THREE.Vector3(Math.sin(d.f), 0, Math.cos(d.f))); m4.compose(new THREE.Vector3(Math.sin(d.f) * (rp + 0.09 * D), d.y, Math.cos(d.f) * (rp + 0.09 * D)), q, new THREE.Vector3(1, 1, 1)); jetG.setMatrixAt(i, m4); });
  const perde = K.mesh(cylGeoY(rp * 1.2, rp * 1.2, 0.2 * D, K.s(48), true).translate(0, -0.12 * D, 0), 'rp1', { kes: false, golge: false }); perde.userData.akis = true;
  perde.material = perde.material.clone(); Object.assign(perde.material, { transparent: true, opacity: 0.4, depthWrite: false });   // yakıt perdesi yarı saydam: gri etek değil, jetlerin geçtiği ince amber tabaka
  g.add(jetG, perde);
  const levha = koniLevha(K, { r0, alfa: teta0, L, Lb: 0.36, renk: AKIS_RENK.lox, opaklik: 0.55, faz: 0.9, lob: deliklar.length }); levha.position.y = yI; g.add(levha);
  const s = spreyKatmanli(K, { n: K.Y ? 1400 : 520, boyut: 0.018 * D, renkler: [AKIS_RENK.lox, AKIS_RENK.rp1], tohum: 31, yol: (d, u, o, ek) => {
    const th = ek.teta ?? teta0, f = deliklar[Math.floor(d.b * deliklar.length)].f + (d.c - 0.5) * 0.12, uA = 0.36 * levhaKirilma(f, 0.9), uB = uA + 0.16, sY = u * L, tg = Math.sin(th);
    const r = r0 + tg * sY * (0.9 + 0.2 * d.a) * (u > uA ? 1 + 0.2 * (u - uA) : 1), y = yI - Math.cos(th) * sY * (0.92 + 0.16 * d.a);
    o.p[0] = Math.sin(f) * r; o.p[1] = y; o.p[2] = Math.cos(f) * r; o.d[0] = Math.sin(f) * tg; o.d[1] = -Math.cos(th); o.d[2] = Math.cos(f) * tg;
    if (u < uA) return 0; if (u < uB) { o.a = (u - uA) / (uB - uA); return 1; } return 2;
  } });
  g.add(s);
  const ayarla = ({ t = 0, akis = 1, kisma = 1, hiz = 0.8, teta = teta0 } = {}) => {
    manson.position.y = -(1 - kelepce(kisma, 0.2, 1)) * 0.25 * D;
    s.userData.ayarla({ t, hiz: hiz * (0.6 + 0.4 * kisma), yogun: akis * (0.45 + 0.55 * kisma), ek: { teta } });
    const ol = Math.tan(kelepce(teta, 0.1, 1.3)) / Math.tan(teta0); levha.scale.set(ol, 1, ol); levha.visible = jetG.visible = perde.visible = akis > 0.02; levha.material.opacity = 0.55 * akis;
    return {};
  };
  ayarla({ t: 0.5 });
  return K.bitir({ ad: 'Pintle enjektör', kaynak: 'gösterim (pintle yapısı: radyal oksitleyici delikleri, eksenel yakıt tabakası; Wikipedia "SpaceX Merlin", erişim 2026-12-05); koni açısı enj-model.mjs pintleAcisi; damla çapı Rosin-Rammler q = 2,5 VARSAYIM', olcek: D,
    baglanti: { oks: [1.4 * D, 3.6 * D, 0], yak: [2.4 * D + 0.7 * D, 0.34 * D, 0] }, ayarla, parcalar: { sprey: s, manson, levha, damla: s.userData.damla } });
}

/**
 * TAM ENJEKTÖR KAFASI: LOX kubbesi, yakıt manifoldu, yüz plakası eleman deseni (eş eksenli elemanlar, halkalarda), soğutmalı
 * bölme kanatları (baffle) ve göbek halkası, dış halka film soğutma delikleri, akustik oyuk halkası, merkez ateşleyici portu.
 * secenek: cap (oda iç çapı Dc, m), halka (eleman halkası sayısı), bolme (radyal bölme sayısı), alfa (sprey koni açısı).
 * ayarla({ t, akis }). Eksen −Y = odaya doğru. Kesitte yukarıdan aşağı: LOX kubbesi → LOX postları (içi boş borular, kovan
 * flanşları) → yakıt manifoldu (halka aralıkları) → bakır yüz plakası; her elemanda post çevresinde yakıt halka deliği (delinmiş
 * boşluk) ve lehim halkası. Eleman sayısı halka aralığından türer (≈ 400 varsayılan; RS-25 ≈ 600 bu oturumda doğrulanmadı).
 */
export function kurEnjektorKafasi(THREE, M, secenek = {}) {
  const Dc = secenek.cap ?? 0.4, K = kurucu(THREE, M, { ...secenek, olcek: Dc, kesitTur: secenek.kesitTur ?? 'ceyrek' }), g = K.kok, rc = Dc / 2;
  const T = 0.05 * rc, H1 = 0.16 * rc, H2 = 0.42 * rc;
  /* yüz plakası (bakır), ara plaka, yakıt manifoldu çevre halkası, LOX kubbesi */
  g.add(K.mesh(donelGeo(THREE, [[0.06 * rc, 0], [rc, 0, 0.004 * rc], [rc, T, 0], [0.06 * rc, T]], { seg: K.s(96) }), 'bakir', { isim: 'yüz plakası' }));
  g.add(K.mesh(donelGeo(THREE, [[0.06 * rc, T + H1], [rc * 1.02, T + H1], [rc * 1.02, T + H1 + T * 1.4], [0.06 * rc, T + H1 + T * 1.4]], { seg: K.s(96) }), 'satenPaslanmaz', { isim: 'ara plaka' }));
  g.add(K.mesh(donelGeo(THREE, [[rc, -0.02 * rc], [rc * 1.22, -0.02 * rc, 0.01 * rc], [rc * 1.22, T + H1 + T * 1.4, 0.01 * rc], [rc * 1.02, T + H1 + T * 1.4], [rc * 1.02, T, 0], [rc, T]], { seg: K.s(96) }), 'satenPaslanmaz', { isim: 'yakıt manifoldu' }));
  const yK = T + H1 + T * 1.4, kub = [[rc * 1.02, yK], [rc * 1.16, yK, 0.01 * rc], [rc * 1.16, yK + 0.06 * rc, 0.02 * rc]];
  for (let i = 0; i <= 10; i++) { const a = i / 10 * Math.PI / 2; kub.push([Math.max(0.14 * rc, rc * 1.12 * Math.cos(a)), yK + 0.06 * rc + H2 * Math.sin(a), -1]); }
  kub.push([0.14 * rc, yK + H2 + 0.25 * rc, 0.01 * rc], [0.2 * rc, yK + H2 + 0.25 * rc, 0.01 * rc], [0.2 * rc, yK + H2 + 0.31 * rc, 0.01 * rc], [0.1 * rc, yK + H2 + 0.31 * rc], [0.1 * rc, yK + H2 + 0.1 * rc, 0]);
  for (let i = 10; i >= 0; i--) { const a = i / 10 * Math.PI / 2; kub.push([Math.max(0.1 * rc, rc * 1.06 * Math.cos(a)), yK + 0.06 * rc + (H2 - 0.04 * rc) * Math.sin(a), -1]); }
  kub.push([rc * 1.02, yK + 0.04 * rc, 0]);
  g.add(K.mesh(donelGeo(THREE, kub, { seg: K.s(96) }), 'satenPaslanmaz', { isim: 'LOX kubbesi' }));
  const cvK = civatalar(K, daireKonum(rc * 1.1, K.Y ? 36 : 0, yK + 0.06 * rc), 0.022 * rc, 'paslanmaz'); if (cvK) g.add(cvK);
  /* yakıt girişleri (iki karşıt) ve çevre kaynakları (kubbe tabanı, manifold–plaka) */
  const rkY = yanRakor(K, 0.18 * rc, 1, T + H1 / 2, 1.2); rkY.position.x = rc * 1.22; g.add(rkY);
  if (!K.D) { const rk2 = yanRakor(K, 0.18 * rc, -1, T + H1 / 2, 1.2); rk2.position.x = -rc * 1.22; g.add(rk2); }
  if (K.Y) for (const [r, y, k] of [[rc * 1.16, yK + 0.06 * rc, 0.012 * rc], [rc * 1.02, yK + 0.04 * rc, 0.01 * rc], [rc * 1.22, -0.02 * rc, 0.01 * rc]]) { const w = K.mesh(kaynakGeo(THREE, r, k, { seg: K.s(120) }), 'paslanmaz', { isim: 'çevre kaynağı' }); w.position.y = y; g.add(w); }
  /* eleman deseni: eş merkezli halkalar, bölme kanatlarından ve göbek halkasından açıklıkla (örnekli) */
  const nb = secenek.bolme ?? 6, hb = 0.32 * rc, rh = 0.42 * rc;
  /* kanat açısı kayması: hiçbir kanat çeyrek kesit düzlemine (90°nin katları) oturmasın; oturan kanadın orta düzlemi kesitte kocaman bakır levha gibi görünüyordu */
  const bKay = (() => { const ad = TAM / nb; let en = 0, iy = -1; for (let s = 0; s < 64; s++) { const k = (s / 64) * ad; let m = Infinity; for (let b = 0; b < nb; b++) { const a = (((b + 0.5) * ad + k) % (TAM / 4) + TAM / 4) % (TAM / 4); m = Math.min(m, a, TAM / 4 - a); } if (m > iy) { iy = m; en = k; } } return en; })();
  const bAci = (b) => (b + 0.5) / nb * TAM + bKay;
  const halkalar = secenek.halka ?? 11, rIc = 0.12 * rc, rDis = 0.9 * rc, adim = (rDis - rIc) / Math.max(1, halkalar - 1), re = Math.min(0.042 * rc, 0.3 * adim);
  const el = [];
  for (let h = 0; h < halkalar; h++) {
    const r = rIc + h * adim;
    if (Math.abs(r - rh) < 0.025 * rc + 1.3 * re) continue;                     // bölme göbeği halkası
    const n = Math.max(6, Math.floor(TAM * r / adim));
    for (let i = 0; i < n; i++) {
      const f = (i + (h % 2) * 0.5) / n * TAM;
      let yakin = Infinity; for (let b = 0; b < nb; b++) { let d = Math.abs((((f - bAci(b)) % TAM) + TAM) % TAM); d = Math.min(d, TAM - d); yakin = Math.min(yakin, d * r); }
      if (r > rh && yakin < 0.025 * rc + 1.3 * re) continue;                    // radyal bölme kanadı (göbekten dışarıda)
      el.push({ r, f });
    }
  }
  const m4 = new THREE.Matrix4(), yP = yK + 0.07 * rc, sg = K.Y ? 12 : 6, ro = 0.5 * re, rb = 0.3 * re;
  /* yüzde yakıt halka ağzı (koyu) */
  const agiz = K.ornekli(donelGeo(THREE, [[ro, -0.001 * rc], [re, -0.001 * rc], [re, 0.002 * rc], [ro, 0.002 * rc]], { seg: sg }), 'karanlik', el.length);
  /* LOX postu: içi boş boru; yakıt manifoldu içinde kovan flanşı; ara plakadan kubbeye uzanır */
  const yf0 = T + H1 - 0.45 * T;
  const uc = K.ornekli(donelGeo(THREE, [[rb, -0.002 * rc], [ro, -0.002 * rc], [ro, yf0], [1.7 * ro, yf0, 0.002 * rc], [1.7 * ro, T + H1 + 0.2 * T], [ro, T + H1 + 0.2 * T], [ro, yP], [rb, yP]], { seg: sg }), 'paslanmaz', el.length);
  el.forEach((e, i) => { m4.makeTranslation(Math.sin(e.f) * e.r, 0, Math.cos(e.f) * e.r); agiz.setMatrixAt(i, m4); uc.setMatrixAt(i, m4); });
  g.add(agiz, uc);
  let void_ = null, bore = null;
  if (!K.D) {
    /* lehim halkaları: kovan flanşı altında (altın rengi) */
    const br = K.ornekli(new THREE.TorusGeometry(1.72 * ro, 0.2 * ro, K.Y ? 5 : 3, sg).rotateX(Math.PI / 2), 'altinFolyo', el.length);
    el.forEach((e, i) => { m4.makeTranslation(Math.sin(e.f) * e.r, T + H1, Math.cos(e.f) * e.r); br.setMatrixAt(i, m4); }); g.add(br);
    /* yakıt halka deliği: yüz plakasında post çevresinde delinmiş boşluk (yalnız kesitte görünür) */
    void_ = K.ornekli(tersGeo(donelGeo(THREE, [[ro * 1.003, 0], [re * 0.997, 0], [re * 0.997, T], [ro * 1.003, T]], { seg: sg })), 'bakir', el.length, { golge: false });
    void_.userData.kapaksiz = true; void_.visible = false; el.forEach((e, i) => { m4.makeTranslation(Math.sin(e.f) * e.r, 0, Math.cos(e.f) * e.r); void_.setMatrixAt(i, m4); }); g.add(void_);
    /* post içi LOX sütunu (yarı saydam) */
    bore = new THREE.InstancedMesh(cylGeoY(rb * 0.97, rb * 0.97, yP + 0.002 * rc, 8).translate(0, (yP - 0.002 * rc) / 2, 0), new THREE.MeshStandardMaterial({ color: AKIS_RENK.lox, metalness: 0, roughness: 0.25, transparent: true, opacity: 0.45, depthWrite: false }), el.length);
    bore.userData.akis = true; bore.renderOrder = 1; bore.castShadow = false; K.kesKayit(bore);
    el.forEach((e, i) => { m4.makeTranslation(Math.sin(e.f) * e.r, 0, Math.cos(e.f) * e.r); bore.setMatrixAt(i, m4); }); g.add(bore);
  }
  /* itki hacimleri (yalnız kesitte anlamlı): kubbede LOX, yüz plakası ile ara plaka arasında yakıt — yarı saydam */
  const loxP = [[0.062 * rc, yK + 0.003 * rc, -1], [rc * 1.0, yK + 0.003 * rc, -1]];
  for (let i = 0; i <= 10; i++) { const a = i / 10 * Math.PI / 2; loxP.push([Math.max(0.062 * rc, rc * 1.05 * Math.cos(a)), yK + 0.055 * rc + (H2 - 0.05 * rc) * Math.sin(a), -1]); }
  const loxHacmi = hacim(K, loxP, AKIS_RENK.lox, 0.2);
  const yakHacmi = hacim(K, [[0.062 * rc, T + 0.002 * rc, -1], [rc * 1.0, T + 0.002 * rc, -1], [rc * 1.0, T + H1 - 0.002 * rc, -1], [0.062 * rc, T + H1 - 0.002 * rc, -1]], AKIS_RENK.rp1, 0.16);
  g.add(loxHacmi, yakHacmi);
  /* soğutmalı bölmeler: göbek halkası + radyal kanatlar (yüzden aşağı, tek birleşik ağ); kanatlarda soğutucu delikleri */
  g.add(K.mesh(donelGeo(THREE, [[rh - 0.025 * rc, -hb], [rh + 0.025 * rc, -hb, 0.012 * rc], [rh + 0.025 * rc, 0, 0], [rh - 0.025 * rc, 0, 0]], { seg: K.s(72) }), 'bakir', { isim: 'bölme göbeği' }));
  const kan = [], kalan = rc - rh - 0.05 * rc;
  for (let i = 0; i < nb; i++) { const f = bAci(i), c = pahliKutuGeo(0.05 * rc, hb, kalan, 0.008 * rc).translate(0, -hb / 2, (rc + rh) / 2); c.rotateY(f); kan.push(c); }
  g.add(K.mesh(birlestir(THREE, kan), 'bakir', { isim: 'bölme kanatları' }));
  if (K.Y) {
    const dn = 4, dd = K.ornekli(cylGeoY(0.011 * rc, 0.011 * rc, 0.056 * rc, 10).rotateZ(Math.PI / 2), 'karanlik', nb * dn);
    for (let i = 0; i < nb; i++) for (let j = 0; j < dn; j++) { const f = bAci(i), r = rh + 0.06 * rc + (j + 0.5) / dn * (rc - rh - 0.12 * rc); m4.makeRotationY(f).setPosition(Math.sin(f) * r, -0.5 * hb, Math.cos(f) * r); dd.setMatrixAt(i * dn + j, m4); }
    g.add(dd);
  }
  /* akustik oyuk halkası (çevrede yarıklar) ve dış halka film soğutma delikleri */
  const ny = K.Y ? 48 : 0;
  if (ny) { const yr = K.ornekli(new THREE.BoxGeometry(0.03 * rc, 0.004 * rc, 0.08 * rc), 'karanlik', ny); for (let i = 0; i < ny; i++) { const f = i / ny * TAM; m4.makeRotationY(f).setPosition(Math.sin(f) * rc * 0.93, -0.001 * rc, Math.cos(f) * rc * 0.93); yr.setMatrixAt(i, m4); } g.add(yr); }
  const nf = K.D ? 0 : K.Y ? 96 : 48;
  if (nf) { const fh = K.ornekli(cylGeoY(0.007 * rc, 0.007 * rc, 0.004 * rc, 8), 'karanlik', nf); for (let i = 0; i < nf; i++) { const f = (i + 0.5) / nf * TAM; m4.makeTranslation(Math.sin(f) * rc * 0.97, -0.001 * rc, Math.cos(f) * rc * 0.97); fh.setMatrixAt(i, m4); } g.add(fh); }
  /* merkez ateşleyici portu: gövde + bağlantı flanşı + cıvata halkası */
  const at = K.mesh(donelGeo(THREE, [[0, -0.02 * rc], [0.06 * rc, -0.02 * rc, 0.005 * rc], [0.06 * rc, yK + H2 + 0.5 * rc, 0.005 * rc], [0, yK + H2 + 0.5 * rc]], { seg: K.s(32) }), 'inconel', { isim: 'ateşleyici portu' }); g.add(at);
  if (!K.D) { const fl = K.mesh(donelGeo(THREE, [[0.05 * rc, yK + H2 + 0.38 * rc], [0.13 * rc, yK + H2 + 0.38 * rc, 0.004 * rc], [0.13 * rc, yK + H2 + 0.42 * rc, 0.004 * rc], [0.05 * rc, yK + H2 + 0.42 * rc]], { seg: K.s(48) }), 'inconel', { isim: 'ateşleyici flanşı' }); g.add(fl);
    const cvA = civatalar(K, daireKonum(0.1 * rc, 6, yK + H2 + 0.42 * rc), 0.016 * rc); if (cvA) g.add(cvA); }
  /* sprey: her elemandan içi boş iki koni (LOX içte geniş, yakıt dışta dar) — yarı saydam koni yüzeyi + levha → bağ → damla */
  const alfa = secenek.alfa ?? 0.85, Lk = 0.12 * rc, L = 0.55 * rc;
  const koniGeo = coneGeoY(1, 1, K.Y ? 20 : 12, true).translate(0, -0.5, 0);    // tepe y = 0'da, taban y = −1
  { const py = koniGeo.attributes.position, ka = new Float32Array(py.count * 4);       // saydamlık tepede 1 → tabanda 0: koni ağızları seçilir, birleşen bölge sis kalır
    for (let i = 0; i < py.count; i++) ka.set([1, 1, 1, kelepce(1 + py.getY(i), 0, 1)], i * 4);
    koniGeo.setAttribute('color', new THREE.BufferAttribute(ka, 4)); }
  const koniMz = (renk) => new THREE.MeshBasicMaterial({ color: renk, vertexColors: true, transparent: true, opacity: 0.34, depthWrite: false, side: THREE.DoubleSide });
  const koniler = [[AKIS_RENK.lox, alfa], [AKIS_RENK.rp1, alfa * 0.75]].map(([renk, a]) => {
    const km = new THREE.InstancedMesh(koniGeo, koniMz(renk), el.length); km.userData.akis = true; km.castShadow = false;   // kesilmez: kesitte de koniler yüzün altında görünür
    const rr = Lk * Math.tan(a);
    el.forEach((e, i) => { m4.makeScale(rr, Lk, rr).setPosition(Math.sin(e.f) * e.r, -0.002 * rc, Math.cos(e.f) * e.r); km.setMatrixAt(i, m4); });
    g.add(km); return km;
  });
  const s = spreyKatmanli(K, { n: K.Y ? 3200 : 700, boyut: 0.0042 * rc, renkler: [AKIS_RENK.lox, AKIS_RENK.rp1], tohum: 41, kes: true, yol: (d, u, o) => {
    const e = el[Math.floor(d.a * el.length)], x0 = Math.sin(e.f) * e.r, z0 = Math.cos(e.f) * e.r, sY = u * L, fi0 = d.b * TAM, fi = fi0 + u * 2, tg = Math.tan(d.k === 0 ? alfa : alfa * 0.75);
    const rr = re * 0.5 + sY * tg, uA = 0.3 * levhaKirilma(fi0, d.k), uB = uA + 0.12;
    o.p[0] = x0 + Math.sin(fi) * rr; o.p[1] = -sY; o.p[2] = z0 + Math.cos(fi) * rr; o.d[0] = Math.sin(fi) * tg; o.d[1] = -1; o.d[2] = Math.cos(fi) * tg;
    if (u < uA) return 0; if (u < uB) { o.a = (u - uA) / (uB - uA); return 1; } return 2;
  } });
  g.add(s);
  const ayarla = ({ t = 0, akis = 1, hiz = 0.9 } = {}) => {
    s.userData.ayarla({ t, hiz, yogun: akis });
    for (const km of koniler) { km.visible = akis > 0.02; km.material.opacity = 0.34 * kelepce(akis, 0, 1); }
    return {};
  };
  ayarla({ t: 0.3, akis: 0 });
  const r = K.bitir({ ad: 'Enjektör kafası', kaynak: 'gösterim (eş eksenli eleman deseni, soğutmalı bölmeler, akustik oyuk, film soğutma — RS-25 / F-1 sınıfı genel yapı; Wikipedia "RS-25", "Rocketdyne F-1", erişim 2026-12-05); eleman sayısı halka aralığından (varsayılan 11 halka, ≈ 400 eleman), gerçek bir kafanın deseni değildir; damla çapı Rosin-Rammler q = 2,5 VARSAYIM', olcek: Dc,
    baglanti: { oks: [0, yK + H2 + 0.31 * rc, 0], yak: [rc * 1.22 + 0.2 * rc, T + H1 / 2, 0], atesleyici: [0, yK + H2 + 0.5 * rc, 0], yuz: [0, 0, 0] }, ayarla,
    parcalar: { sprey: s, elemanSayisi: el.length, yK, ust: yK + H2 + 0.31 * rc, koniler, loxHacmi, yakHacmi, postlar: uc, bolmeSayisi: nb, damla: s.userData.damla, olcu: { rc, T, H1, H2, re, ro, rb, rh, hb, yP } } });
  if (void_ || bore) { const k0 = r.userData.kesit; r.userData.kesit = (a) => { k0(a); if (void_) void_.visible = !!a; }; }
  return r;
}
void somunGeo; void eksenX;
