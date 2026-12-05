/* besleme.mjs — motorların besleme sistemleri ve tek motorlu sahnelerde gimbal + iki TVC eyleyicisi.
 *
 * Parçalar roket_3b_ortak/parca kütüphanesinden YALNIZ içe aktarılır (sözleşme ve API: parca/README.md):
 * kurTurbopompa, kurGazJeneratoru, kurAtesleyici, kurKureselVana, kurKorukluHat, kurFiltre, kurGimbal, kurEyleyici, boru.
 * Hat uçları parça portlarına (userData.baglanti) oturur; her port ağzından portun eksen yönünde kısa bir düz uç çıkar.
 *
 * Parça boyutları gösterimdir: her motorda ölçek çarpanı s (motor boyuna göre) ile büyür; her parçanın karakteristik
 * boyu userData.olcek'tir ve Kaynak panelinde `olcekMetni` olarak listelenir. Mil açısı aci = ω·t, ω = 2π·MIL_HZ
 * (görsel hız; gerçek turbopompa devri çok daha yüksektir).
 *
 * KESİT (tek yerden): bütün parçalar TEK ortak dünya düzlem çiftiyle kesilir: x > 0 ∧ z > 0 çeyreği kalkar
 * (parcalar.mjs KESIT dilimiyle aynı: φ = atan2(x, z) ∈ (0, π/2)). Sayfanın Kesit düğmesi motoru yeniden kurar;
 * motor kurucusu `kesit` değerini hem kendi geometrisine hem montajın userData.kesit(kesit) çağrısına verir.
 * Tek motorlu sahnede motor grubu dünya orijininde ve döndürülmemiş durur; karşılaştırmada kesit kapalıdır. */
import { kurucu, boru, akisCizgisi, AKIS_RENK, kurTurbopompa, kurGazJeneratoru, kurAtesleyici, kurKureselVana, kurKorukluHat, kurFiltre, kurGimbal, kurEyleyici } from '../roket_3b_ortak/parca/index.mjs';
import * as MD from './model.mjs';

export const DETAY = 'orta';
export const MIL_HZ = 2.5;              // gösterim: mil görsel devri (tur/s)
export const YALPA = 2 * Math.PI / 180;  // gösterim: tırmanışta gimbal yalpası genliği (±2°)

/** Ortak kesit düzlemleri (dünya): x > 0 ∧ z > 0 çeyreği kırpılır (kesisim). */
export const kesitDuzlemleri = (THREE) => [new THREE.Plane(new THREE.Vector3(-1, 0, 0), 0), new THREE.Plane(new THREE.Vector3(0, 0, -1), 0)];
/** Başarım: parça ağlarında gölge dökümü kapalı (gölge geçişinde ~300 ek çizim çağrısı; ölçüm: çift çan 42 → 54 fps). Gölge alırlar. */
const golgesiz = (g) => { g.traverse(o => { if (o.isMesh) o.castShadow = false; }); return g; };
const kutupsal = (r, phi, y) => [r * Math.sin(phi), y, r * Math.cos(phi)];

/**
 * Montaj bağlamı: tek kurucu (ortak düzlemler, detay 'orta'); parçaları koyar, portları okur, hatları çeker.
 * Bütün konumlar montaj kökünün yerel koordinatındadır (kök kurulurken birim dönüşümdedir).
 */
function montaj(THREE, M, { kesit, olcek, ad }) {
  const duzlemler = kesitDuzlemleri(THREE);
  const K = kurucu(THREE, M, { detay: DETAY, olcek, duzlemler, kesisim: true });
  const ortak = { detay: DETAY, duzlemler, kesisim: true };
  const kok = K.kok, P = {}, yonlar = {}, roller = {}, hatlar = [], sira = [];
  const V = (a) => (a.isVector3 ? a.clone() : new THREE.Vector3(...a));
  const Yv = new THREE.Vector3(0, 1, 0), Xv = new THREE.Vector3(1, 0, 0);

  function koy(ad, parca, { konum = [0, 0, 0], q = null, yon = {}, rol = '' } = {}) {
    K.alt(parca); parca.position.copy(V(konum)); if (q) parca.quaternion.copy(q); parca.updateMatrix();
    P[ad] = parca; yonlar[ad] = yon; roller[ad] = rol; sira.push(ad); return parca;
  }
  /** Port konumu (kök koordinatı). */
  function port(ad, p) {
    const g = P[ad], b = g?.userData.baglanti?.[p]; if (!b) throw new Error(`port yok: ${ad}.${p}`);
    g.updateMatrix(); return new THREE.Vector3(...b).applyMatrix4(g.matrix);
  }
  /** Port ağzının dışa yönü: verilmediyse port vektörünün baskın yerel ekseni (parça dönüşüyle). */
  function yon(ad, p) {
    const g = P[ad]; let d = yonlar[ad][p];
    if (!d) { const b = g.userData.baglanti[p]; const i = [0, 1, 2].reduce((m, k) => (Math.abs(b[k]) > Math.abs(b[m]) ? k : m), 0); d = [0, 0, 0]; d[i] = Math.sign(b[i]) || 1; }
    return new THREE.Vector3(...d).applyQuaternion(g.quaternion).normalize();
  }
  /** Parçayı, portu verilen noktaya oturacak biçimde konumlar (dönüş önceden verilmiş olmalı). */
  function oturt(ad, p, hedef) {
    const g = P[ad], b = new THREE.Vector3(...g.userData.baglanti[p]).applyQuaternion(g.quaternion);
    g.position.copy(V(hedef)).sub(b); g.updateMatrix(); return g;
  }
  const uc = (x) => {
    if (typeof x === 'string') { const [a, b] = x.split('.'); return { p: port(a, b), d: yon(a, b) }; }
    if (x.p) return { p: V(x.p), d: x.d ? V(x.d).normalize() : null };
    return { p: V(x), d: null };
  };
  /** Hat: bas/son = 'parça.port' | { p, d } | [x, y, z]; ara: ara noktalar. Ağızlarda port yönünde düz uç. */
  function hat(bas, son, ara = [], { r, renk = AKIS_RENK.lox, anahtar = 'sivi', ad = '', malz = 'paslanmaz' } = {}) {
    const A = uc(bas), B = uc(son), u = Math.min(3 * r, A.p.distanceTo(B.p) / 3);
    const pts = [A.p]; if (A.d) pts.push(A.p.clone().addScaledVector(A.d, u));
    for (const q of ara) pts.push(V(q));
    if (B.d) pts.push(B.p.clone().addScaledVector(B.d, u)); pts.push(B.p);
    const me = boru(K, pts.map(p => p.toArray()), r, malz, { gerilim: 0.35 }); me.name = ad; kok.add(me);
    const c = akisCizgisi(K, me.userData.egri, { n: 20, renk, kalin: r * 0.5, uzun: r * 3, parlak: anahtar === 'gaz' ? 1.4 : 1 }); kok.add(c);
    hatlar.push({ me, c, anahtar }); return me;
  }
  /* parça kurucuları (dönüşleri burada; konum sonra oturt ile de verilebilir) */
  const qEksen = (yerel, hedef) => new THREE.Quaternion().setFromUnitVectors(yerel.clone().normalize(), V(hedef).normalize());
  /** Dikey turbopompa: mil +Y (pompa girişi yukarı, türbin egzozu aşağı); salyangoz çıkışı φ yönünde dışa
   *  (cikis 'dis') ya da teğet (cikis 'teget': φ'nin azaldığı yöne). */
  const tp = (ad, { cap, phi, r, y, cikis = 'dis' }) => {
    const q = new THREE.Quaternion().setFromAxisAngle(Yv, phi + (cikis === 'teget' ? 0 : Math.PI / 2)).multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 0, 1), Math.PI / 2));
    return koy(ad, kurTurbopompa(THREE, M, { ...ortak, cap, salyangozAci: Math.PI }), { konum: kutupsal(r, phi, y), q, yon: { cikis: [0, 1, 0] }, rol: 'tp' });
  };
  const gg = (ad, { cap, konum, donus = 0 }) => koy(ad, kurGazJeneratoru(THREE, M, { ...ortak, cap }), { konum, q: new THREE.Quaternion().setFromAxisAngle(Yv, donus), rol: 'gg' });
  const ates = (ad, { cap, konum, donus = 0 }) => koy(ad, kurAtesleyici(THREE, M, { ...ortak, cap, tur: 'torc' }), { konum, q: new THREE.Quaternion().setFromAxisAngle(Yv, donus), rol: 'ates' });
  const vana = (ad, { cap, yon: d }) => koy(ad, kurKureselVana(THREE, M, { ...ortak, cap, eyleyici: 'pnomatik' }), { q: qEksen(Xv, d), rol: 'vana' });
  const koruk = (ad, { cap, yon: d = [0, 1, 0], renk }) => koy(ad, kurKorukluHat(THREE, M, { ...ortak, cap, renk }), { q: qEksen(Yv, d), rol: 'koruk' });
  const filtre = (ad, { cap, yon: d = [1, 0, 0], renk }) => koy(ad, kurFiltre(THREE, M, { ...ortak, cap, renk }), { q: qEksen(Xv, d), rol: 'filtre' });

  /** Çalışır durum: pompa milleri döner, vanalar açık, GG yanıyor; ateşleyici ateşlemeden sonra söner. */
  function calistir({ t = 0, k = 1, azHareket = false, yunus = 0 } = {}) {
    const aci = azHareket ? 0.6 : 2 * Math.PI * MIL_HZ * t, kk = 0.6 + 0.4 * k;
    for (const a of sira) {
      const u = P[a].userData, rol = roller[a];
      if (rol === 'tp') u.ayarla({ aci, t, akis: kk, sicak: 1, kavitasyon: 0 });
      else if (rol === 'vana') u.ayarla({ acik: 1, t, akis: true });
      else if (rol === 'gg') u.ayarla({ yanma: kk, yesil: 0, t });
      else if (rol === 'ates') u.ayarla({ ates: 10, t });
      else if (rol === 'koruk') u.ayarla({ aci: yunus, t, akis: kk });
      else if (rol === 'filtre') u.ayarla({ t, akis: kk });
    }
    for (const h of hatlar) h.c.userData.ayarla({ t, hiz: (h.anahtar === 'gaz' ? 0.5 : 0.25) * olcek, yogun: kk });
  }
  function bitir({ kaynak, baglanti = {}, ek = {} }) {
    calistir({});
    const g = K.bitir({ ad, kaynak, olcek, baglanti, ayarla: calistir, parcalar: P, ek });
    g.name = 'besleme';
    g.userData.olcekler = sira.map(a => ({ ad: P[a].userData.ad, olcek: P[a].userData.olcek }));
    g.userData.kesit(kesit);
    return golgesiz(g);
  }
  return { K, kok, P, koy, port, yon, oturt, hat, tp, gg, ates, vana, koruk, filtre, bitir, V };
}

/** Kaynak paneli için ölçek listesi: aynı ad ve boydaki parçalar birleşir ("Turbopompa × 2: 14 cm"). */
export function olcekMetni(...listeler) {
  const say = new Map();
  for (const l of listeler) for (const { ad, olcek } of l ?? []) { const k = `${ad}|${olcek.toFixed(4)}`; say.set(k, { ad, olcek, n: (say.get(k)?.n ?? 0) + 1 }); }
  return [...say.values()].map(({ ad, olcek, n }) => `${ad}${n > 1 ? ` × ${n}` : ''} ${MD.ondalik(olcek * 100, olcek < 0.1 ? 1 : 0)} cm`).join(' · ');
}

/* ═══════════ A: TEPEDEN GÜÇ BAŞI (aerospike) ═══════════
 * Yerel 0: itki yapısı tablasının (ya da kirişin) üst yüzü merkezi, +Y yukarı. İki dikey turbopompa, gaz jeneratörü +
 * torç ateşleyici, iki ana vana, besleme hatlarında körüklü hat (+ yakıt hattında filtre). Türbin egzozu hedef.egzoz'a
 * (taban kanaması kanalı) gider. hedef: { lox: [{p,d,ara}], yak: [{p,d,ara}], egzoz: [{p,d,ara}] × 2, ust (tank ağzı y),
 * ggOks/ggYak/ggTurO/ggTurY: isteğe bağlı ara noktalar }. rP, phiO/phiY/phiG: pompa ve GG yerleri (dikme aralarında). */
export function gucBasiTepe(THREE, M, { kesit = false, s = 1, rP = 0.5, yTaban = 0.08, phiO = Math.PI / 2, phiY = -Math.PI / 2, phiG = 0, rG = rP, cikis = 'teget', hedef }) {
  const m = montaj(THREE, M, { kesit, olcek: 0.6 * s, ad: 'Güç başı (gaz jeneratörlü çevrim)' });
  const c = 0.07 * s, rI = 0.2 * c, rD = 0.18 * c, yP = yTaban + 2.73 * c;
  m.tp('tpO', { cap: c, phi: phiO, r: rP, y: yP, cikis });
  m.tp('tpY', { cap: c, phi: phiY, r: rP, y: yP, cikis });
  /* ana vanalar: salyangoz çıkışının hemen ardında */
  for (const [v, p] of [['mov', 'tpO'], ['mfv', 'tpY']]) { m.vana(v, { cap: 2 * rD, yon: m.yon(p, 'cikis') }); m.oturt(v, 'giris', m.port(p, 'cikis').addScaledVector(m.yon(p, 'cikis'), 0.035 * s)); m.hat(`${p}.cikis`, `${v}.giris`, [], { r: rD, renk: p === 'tpO' ? AKIS_RENK.lox : AKIS_RENK.lh2 }); }
  for (const h of hedef.lox) m.hat('mov.cikis', h, h.ara ?? [], { r: rD, renk: AKIS_RENK.lox, ad: 'LOX ana hattı' });
  for (const h of hedef.yak) m.hat('mfv.cikis', h, h.ara ?? [], { r: rD, renk: AKIS_RENK.lh2, ad: 'Yakıt ana hattı' });
  /* gaz jeneratörü (egzozu iki türbine) + torç ateşleyici */
  const g = 0.05 * s;
  m.gg('gg', { cap: g, konum: kutupsal(rG, phiG, yTaban + 4 * g), donus: phiG - Math.PI / 2 });
  const ap = m.port('gg', 'atesleyici'), ad = m.yon('gg', 'atesleyici'), a = 0.014 * s;
  m.ates('ates', { cap: a, konum: ap.clone().addScaledVector(ad, 0.03 * s).add(new THREE.Vector3(0, 1.0 * a + 0.025 * s, 0)) });
  m.hat('ates.cikis', 'gg.atesleyici', [], { r: 0.2 * a, renk: AKIS_RENK.sicakGaz, anahtar: 'gaz' });
  m.hat('tpO.cikis', 'gg.oks', hedef.ggOks ?? [], { r: 0.35 * rD, renk: AKIS_RENK.lox });
  m.hat('tpY.cikis', 'gg.yak', hedef.ggYak ?? [], { r: 0.35 * rD, renk: AKIS_RENK.lh2 });
  m.hat('gg.cikis', 'tpO.gazGiris', hedef.ggTurO ?? [], { r: 0.16 * c, renk: AKIS_RENK.sicakGaz, anahtar: 'gaz', ad: 'GG gazı → LOX türbini' });
  m.hat('gg.cikis', 'tpY.gazGiris', hedef.ggTurY ?? [], { r: 0.16 * c, renk: AKIS_RENK.sicakGaz, anahtar: 'gaz', ad: 'GG gazı → yakıt türbini' });
  m.hat('tpO.egzoz', hedef.egzoz[0], hedef.egzoz[0].ara ?? [], { r: 0.22 * c, renk: AKIS_RENK.sicakGaz, anahtar: 'gaz', ad: 'Türbin egzozu' });
  m.hat('tpY.egzoz', hedef.egzoz[1], hedef.egzoz[1].ara ?? [], { r: 0.22 * c, renk: AKIS_RENK.sicakGaz, anahtar: 'gaz', ad: 'Türbin egzozu' });
  /* besleme hatları: pompa girişinin üstünde körüklü hat (akış aşağı), yakıtta üstte filtre; uçta tank ağzı */
  const yukari = new THREE.Vector3(0, 1, 0);
  m.koruk('kO', { cap: 2 * rI, yon: [0, -1, 0], renk: AKIS_RENK.lox }); m.oturt('kO', 'cikis', m.port('tpO', 'giris').addScaledVector(yukari, 0.03 * s));
  m.koruk('kY', { cap: 2 * rI, yon: [0, -1, 0], renk: AKIS_RENK.lh2 }); m.oturt('kY', 'cikis', m.port('tpY', 'giris').addScaledVector(yukari, 0.03 * s));
  m.hat('kO.cikis', 'tpO.giris', [], { r: rI, renk: AKIS_RENK.lox }); m.hat('kY.cikis', 'tpY.giris', [], { r: rI, renk: AKIS_RENK.lh2 });
  m.filtre('fY', { cap: rI / 0.45, yon: [0, -1, 0], renk: AKIS_RENK.lh2 }); m.oturt('fY', 'cikis', m.port('kY', 'giris').addScaledVector(yukari, 0.03 * s));
  m.hat('fY.cikis', 'kY.giris', [], { r: rI, renk: AKIS_RENK.lh2 });
  const tank = (bas, renk) => { const p = m.port(...bas.split('.')); m.hat(bas, { p: [p.x, Math.max(hedef.ust, p.y + 0.06 * s), p.z] }, [], { r: rI, renk }); };
  tank('kO.giris', AKIS_RENK.lox); tank('fY.giris', AKIS_RENK.lh2);
  return m.bitir({ kaynak: 'parça kütüphanesi (roket_3b_ortak/parca): yapılar gösterim; boyutlar motor boyuna orantılı (s), güç başı J-2S / XRS-2200 sınıfı gaz jeneratörlü düzen (gösterim)' });
}

/* ═══════════ B: YANDAN GÜÇ BAŞI (çan motorları) ═══════════
 * Yerel 0: enjektör kubbesi tepesi (gimbal altı), +Y yukarı; oda dış yarıçapı R, enjektör yüzü yEnj (yerel).
 * cevrim 'gg' (J-2: iki turbopompa + GG), 'genlestirici' (RL10: iki turbopompa, GG yok; türbini soğutma ceketinde
 * ısınan H₂ döndürür), 'tek' (tek turbopompa + GG). hedef: { lox: {p,d}, yak: {p,d,ara}, ceket: {p,d}, enjYak: {p,d},
 * ust, dokum: y (egzoz ağzı) }. */
export function gucBasiYan(THREE, M, { kesit = false, s = 1, R, cevrim = 'gg', hedef, c: cIst }) {
  const ADLAR = { gg: 'Güç başı (gaz jeneratörlü çevrim, J-2 düzeni)', genlestirici: 'Güç başı (genleştirici çevrim, RL10 düzeni)', tek: 'Güç başı (tek turbopompa + GG)' };
  const m = montaj(THREE, M, { kesit, olcek: 0.5 * s, ad: ADLAR[cevrim] });
  const c = cIst ?? 0.09 * s, rI = 0.2 * c, rD = 0.18 * c, yP = -0.2 * s, rP = R + 0.17 * s;
  const phiO = 1.77, phiY = phiO + Math.PI, yukari = new THREE.Vector3(0, 1, 0);
  const yakRenk = AKIS_RENK.lh2;
  m.tp('tpY', { cap: c, phi: phiY, r: rP, y: yP });
  if (cevrim !== 'tek') m.tp('tpO', { cap: c * 0.85, phi: phiO, r: rP - 0.01 * s, y: yP + 0.02 * s });
  /* yakıt: pompa → MFV → soğutma ceketi girişi */
  m.vana('mfv', { cap: 2 * rD, yon: m.yon('tpY', 'cikis') }); m.oturt('mfv', 'giris', m.port('tpY', 'cikis').addScaledVector(m.yon('tpY', 'cikis'), 0.035 * s));
  m.hat('tpY.cikis', 'mfv.giris', [], { r: rD, renk: yakRenk });
  m.hat('mfv.cikis', hedef.yak, hedef.yak.ara ?? [], { r: rD, renk: yakRenk, ad: 'Yakıt ana hattı → soğutma ceketi' });
  /* oksitleyici: pompa (ya da tank) → MOV → enjektör kubbesi */
  const dO = new THREE.Vector3(Math.sin(phiO), 0, Math.cos(phiO));
  if (cevrim !== 'tek') {
    m.vana('mov', { cap: 2 * rD, yon: m.yon('tpO', 'cikis') }); m.oturt('mov', 'giris', m.port('tpO', 'cikis').addScaledVector(m.yon('tpO', 'cikis'), 0.035 * s));
    m.hat('tpO.cikis', 'mov.giris', [], { r: rD, renk: AKIS_RENK.lox });
  } else {
    m.vana('mov', { cap: 2 * rD, yon: dO.clone().negate() }); m.oturt('mov', 'giris', dO.clone().multiplyScalar(R + 0.2 * s).setY(-0.02 * s));
  }
  m.hat('mov.cikis', hedef.lox, hedef.lox.ara ?? [], { r: rD, renk: AKIS_RENK.lox, ad: 'LOX ana hattı → kubbe' });
  /* besleme hatları: körüklü hat (+ yakıtta filtre), tank ağzı yukarıda */
  const tank = (bas, renk) => { const p = m.port(...bas.split('.')); m.hat(bas, { p: [p.x, hedef.ust, p.z] }, [], { r: rI, renk }); };
  m.koruk('kY', { cap: 2 * rI, yon: [0, -1, 0], renk: yakRenk }); m.oturt('kY', 'cikis', m.port('tpY', 'giris').addScaledVector(yukari, 0.03 * s));
  m.hat('kY.cikis', 'tpY.giris', [], { r: rI, renk: yakRenk });
  m.filtre('fY', { cap: rI / 0.45, yon: [0, -1, 0], renk: yakRenk }); m.oturt('fY', 'cikis', m.port('kY', 'giris').addScaledVector(yukari, 0.03 * s));
  m.hat('fY.cikis', 'kY.giris', [], { r: rI, renk: yakRenk }); tank('fY.giris', yakRenk);
  if (cevrim !== 'tek') {
    m.koruk('kO', { cap: 2 * rI, yon: [0, -1, 0], renk: AKIS_RENK.lox }); m.oturt('kO', 'cikis', m.port('tpO', 'giris').addScaledVector(yukari, 0.03 * s));
    m.hat('kO.cikis', 'tpO.giris', [], { r: rI, renk: AKIS_RENK.lox }); tank('kO.giris', AKIS_RENK.lox);
  } else {
    m.koruk('kO', { cap: 2 * rI, yon: [0, -1, 0], renk: AKIS_RENK.lox }); m.oturt('kO', 'cikis', m.port('mov', 'giris').addScaledVector(dO, 0.05 * s).add(new THREE.Vector3(0, 0.05 * s, 0)));
    m.hat('kO.cikis', 'mov.giris', [], { r: rD, renk: AKIS_RENK.lox }); tank('kO.giris', AKIS_RENK.lox);
  }
  /* türbin sürüşü */
  if (cevrim === 'genlestirici') {
    m.hat(hedef.ceket, 'tpY.gazGiris', [], { r: 0.16 * c, renk: AKIS_RENK.lh2, anahtar: 'gaz', ad: 'Isınmış H₂ → yakıt türbini' });
    const arka = kutupsal(R + 0.12 * s, Math.PI * 0.98, yP - 0.12 * s);
    m.hat('tpY.egzoz', 'tpO.gazGiris', [arka], { r: 0.16 * c, renk: AKIS_RENK.lh2, anahtar: 'gaz', ad: 'Türbin çıkışı → LOX türbini' });
    m.hat('tpO.egzoz', hedef.enjYak, [kutupsal(R + 0.1 * s, phiO - 0.5, yP - 0.05 * s)], { r: 0.2 * c, renk: AKIS_RENK.lh2, anahtar: 'gaz', ad: 'Türbin çıkışı → enjektör' });
  } else {
    const g = 0.04 * s, phiG = -0.55;
    m.gg('gg', { cap: g, konum: kutupsal(R + 0.13 * s, phiG, yP + 0.02 * s), donus: phiG + Math.PI });
    const ap = m.port('gg', 'atesleyici'), ad = m.yon('gg', 'atesleyici'), a = 0.012 * s;
    m.ates('ates', { cap: a, konum: ap.clone().addScaledVector(ad, 0.03 * s).add(new THREE.Vector3(0, 1.0 * a + 0.025 * s, 0)) });
    m.hat('ates.cikis', 'gg.atesleyici', [], { r: 0.2 * a, renk: AKIS_RENK.sicakGaz, anahtar: 'gaz' });
    m.hat('tpY.cikis', 'gg.yak', [], { r: 0.35 * rD, renk: yakRenk });
    m.hat(cevrim === 'tek' ? 'mov.cikis' : 'tpO.cikis', 'gg.oks', [], { r: 0.35 * rD, renk: AKIS_RENK.lox });
    for (const p of cevrim === 'tek' ? ['tpY'] : ['tpY', 'tpO']) {
      m.hat('gg.cikis', `${p}.gazGiris`, p === 'tpO' ? [kutupsal(R + 0.1 * s, Math.PI * 0.2, yP - 0.25 * s)] : [], { r: 0.16 * c, renk: AKIS_RENK.sicakGaz, anahtar: 'gaz', ad: 'GG gazı → türbin' });
      const e = m.port(p, 'egzoz');
      m.hat(`${p}.egzoz`, [e.x * 1.12, hedef.dokum, e.z * 1.12], [], { r: 0.22 * c, renk: AKIS_RENK.sicakGaz, anahtar: 'gaz', ad: 'Türbin egzozu (atılır)' });
    }
  }
  const KAY = {
    gg: 'J-2 sınıfı gaz jeneratörlü düzen (iki turbopompa, GG gazı iki türbine paralel; egzoz atılır)',
    genlestirici: 'RL10 sınıfı genleştirici çevrim: soğutma ceketinde ısınan H₂ türbinleri sırayla döndürüp enjektöre gider (RL10\'da tek türbin iki pompayı dişliyle döndürür; burada iki ayrı turbopompa çizildi)',
    tek: 'tek milli turbopompa + GG (iki pompalı mil tek gövde olarak çizildi)',
  };
  return m.bitir({ kaynak:`parça kütüphanesi (roket_3b_ortak/parca): yapılar gösterim; boyutlar motor boyuna orantılı (s); ${KAY[cevrim]} (gösterim)` });
}

/* ═══════════ C: RDE besleme: iki ana vana + plenumlara hat ═══════════
 * Yerel 0: besleme tablası üst yüzü merkezi. hedef: { yak: {p,d,ara}, oks: {p,d,ara}, ust }. */
export function beslemeRDE(THREE, M, { kesit = false, hedef }) {
  const m = montaj(THREE, M, { kesit, olcek: 0.2, ad: 'Besleme (iki ana vana)' });
  const rD = 0.006, D = 2 * rD;
  for (const [v, phi, h, renk] of [['mfv', Math.PI * 0.6, hedef.yak, AKIS_RENK.ch4], ['mov', Math.PI * 1.9, hedef.oks, AKIS_RENK.lox]]) {
    const ic = new THREE.Vector3(-Math.sin(phi), 0, -Math.cos(phi));
    m.vana(v, { cap: D, yon: ic }); m.oturt(v, 'cikis', [0.165 * Math.sin(phi), 0.045, 0.165 * Math.cos(phi)]);
    m.hat(`${v}.cikis`, h, h.ara ?? [], { r: rD, renk, ad: v === 'mfv' ? 'Yakıt hattı → yakıt plenumu' : 'Oksitleyici hattı → oksitleyici plenumu' });
    const g = m.port(v, 'giris');
    m.hat(`${v}.giris`, { p: [g.x * 1.5, hedef.ust, g.z * 1.5] }, [[g.x * 1.35, g.y + 0.01, g.z * 1.35]], { r: rD, renk });
  }
  return m.bitir({ kaynak: 'parça kütüphanesi (roket_3b_ortak/parca): pnömatik küresel vanalar ve hatlar gösterim; deney tezgâhı besleme düzeni (gösterim)' });
}

/* ═══════════ D: gimbal + iki TVC eyleyicisi (tek motorlu sahneler) ═══════════
 * Motor koordinatında kurulur (sabit kısım: itki yapısı levhası, gimbal, eyleyiciler). pivot: gimbal haçı.
 * baglar: [{ A: levha altı (sabit), B: oda kulağı (motorla döner) }]. salinan: motorla birlikte dönen grup.
 * ayarla({ yunus, sapma }) motoru pivot çevresinde döndürür, eyleyicileri yeniden yerleştirir. */
export function tvcKur(THREE, M, { kesit = false, s = 1, yTop, R, yEnj, salinan, phis = [Math.PI * 0.75, Math.PI * 1.25] }) {
  const Dg = 0.16 * s;
  const m = montaj(THREE, M, { kesit, olcek: 0.4 * s, ad: 'Gimbal ve TVC eyleyicileri' });
  const pivot = new THREE.Vector3(0, yTop + 0.55 * Dg, 0);
  const gim = m.koy('gimbal', kurGimbal(THREE, M, { detay: DETAY, duzlemler: m.K.duzlemler, kesisim: true, cap: Dg }), { konum: pivot, rol: '' });
  const yLevha = pivot.y + 0.5 * Dg;
  const levha = m.K.mesh(new THREE.BoxGeometry(0.34 * s, 0.03 * s, 0.34 * s), 'aluminyum'); levha.position.y = yLevha + 0.015 * s; m.kok.add(levha);
  const baglar = phis.map(phi => {
    const ax = Math.sin(phi), az = Math.cos(phi);
    const A = new THREE.Vector3(ax * 0.16 * s, yLevha, az * 0.16 * s), B0 = new THREE.Vector3(ax * (R + 0.035 * s), yEnj - 0.12 * s, az * (R + 0.035 * s));
    const L = A.distanceTo(B0);
    const e = m.koy(`ey${phi.toFixed(2)}`, kurEyleyici(THREE, M, { detay: DETAY, duzlemler: m.K.duzlemler, kesisim: true, boy: 0.88 * L, cap: 0.045 * s, tur: 'ema' }), { rol: '' });
    e.userData.yerlestir(A, B0);
    return { A, B0, e };
  });
  const g = m.bitir({ kaynak: 'parça kütüphanesi (roket_3b_ortak/parca): kardan gimbal ve elektromekanik eyleyiciler gösterim; yalpa genliği ±2° gösterim' });
  const q = new THREE.Quaternion(), qx = new THREE.Quaternion(), qz = new THREE.Quaternion(), X = new THREE.Vector3(1, 0, 0), Z = new THREE.Vector3(0, 0, 1), B = new THREE.Vector3();
  function ayarla({ yunus = 0, sapma = 0 } = {}) {
    qx.setFromAxisAngle(X, yunus); qz.setFromAxisAngle(Z, sapma); q.copy(qx).multiply(qz);
    salinan.quaternion.copy(q); salinan.position.copy(pivot).sub(pivot.clone().applyQuaternion(q));
    gim.userData.ayarla({ yunus, sapma });
    for (const b of baglar) { B.copy(b.B0).sub(pivot).applyQuaternion(q).add(pivot); b.e.userData.yerlestir(b.A, B); }
  }
  ayarla({});
  return { sabit: g, pivot, ayarla, yLevha };
}

/** Tırmanışta yalpa: zarf (0 → 1, ~1 s) × iki farklı frekanslı sinüs (gösterim). Saf: zarf durumu dışarıda tutulur. */
export function yalpaHesap(durum, { t, tirman, azHareket }) {
  const dt = durum.t == null ? 0 : Math.max(0, Math.min(0.1, t - durum.t)); durum.t = t;
  const hedef = tirman && !azHareket ? 1 : 0;
  durum.z = (durum.z ?? 0) + (hedef - (durum.z ?? 0)) * Math.min(1, dt * 1.5);
  return { yunus: YALPA * durum.z * Math.sin(2 * Math.PI * 0.35 * t), sapma: 0.75 * YALPA * durum.z * Math.sin(2 * Math.PI * 0.23 * t + 1.1) };
}
