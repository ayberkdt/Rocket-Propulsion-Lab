/* enjektor2.mjs — enjektör yardımcıları ve iki ek eleman: koaksiyel kayma (shear) ve duş başlığı (2026-12-05).
 *
 * PÜSKÜRTME GÖRSELLEŞTİRMESİ (hepsi GÖSTERİM; damla çapı korelasyonu kullanılmadı):
 *   levha (sheet)  →  bağ (ligament)  →  damla
 *   - Girdapta içi boş koni levhası, çarpışmalı çiftte yelpaze (fan) levhası: yarı saydam yüzey, kenarı düzensiz
 *     (kırılma uzunluğu azimut ya da yelpaze açısına göre ±%22 oynar), kıvrım ve halka dalgaları köşe saydamlığında.
 *   - Levha kenarında sıvı bağlar: parçacık uzar (hız yönünde elipsoit), uzunluğu kırılmaya doğru kısalır.
 *   - Bağların ötesinde damlalar; her damlanın çapı Rosin-Rammler dağılımından tohumlu sabit çekilir.
 *   Zaman: her parçacığın yaşı u = frac(faz + hız·t); sahne zamanı tutulmaz, ayarla({t}) saf fonksiyondur.
 *
 * ROSIN-RAMMLER (varsayım etiketli): hacim kümülatifi Q(D) = 1 − exp(−(D/X)^q); dağılım üssü q = 2,5 VARSAYIMDIR
 *   (püskürtmeler için tipik aralık yaklaşık 1,5–4; bu oturumda birincil kaynaktan okunmadı, ders kitabı genel bilgisi).
 *   Sauter ortalama çapı D32 = X / Γ(1 − 1/q) → X = D32·Γ(1 − 1/q). D32 hesaplanmaz; görsel ölçek olarak 1 alınır.
 *   Örnekleme sayı ağırlıklıdır: hacim yoğunluğunun D⁻³ ile bölünmesi (ret yöntemi), D ∈ [0,25; 3,2]·D32 kesilir.
 *   Yani ekrandaki damla sayısı kesik sayı dağılımıdır, hacim dağılımı değil; yalnız çap çeşitliliğini gösterir. */
import { donelGeo, cylGeoY, birlestir, AKIS_RENK, TAM, tohumlu, kelepce, kurucu, civatalar, daireKonum, kaynakGeo, boru } from './temel.mjs';

export const RR_Q = 2.5;                                   // VARSAYIM
/** Lanczos yaklaşımı (g = 7, n = 9): Γ(z). */
export function gamma(z) {
  if (z < 0.5) return Math.PI / (Math.sin(Math.PI * z) * gamma(1 - z));
  z -= 1;
  const c = [0.99999999999980993, 676.5203681218851, -1259.1392167224028, 771.32342877765313, -176.61502916214059, 12.507343278686905, -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7];
  let x = c[0]; for (let i = 1; i < 9; i++) x += c[i] / (z + i);
  const t = z + 7.5; return Math.sqrt(TAM) * t ** (z + 0.5) * Math.exp(-t) * x;
}
export const rosinRammlerX = (d32, q = RR_Q) => d32 * gamma(1 - 1 / q);
export const hacimKumulatif = (D, X, q = RR_Q) => 1 - Math.exp(-((D / X) ** q));
/** n damla çapı (D32 birimi): sayı ağırlıklı, kesik Rosin-Rammler. rnd: tohumlu rastgele. */
export function damlaBoyutlari(n, rnd, { q = RR_Q, d32 = 1, alt = 0.25, ust = 3.2 } = {}) {
  const X = rosinRammlerX(d32, q), out = new Float32Array(n), dmin = alt * d32;
  for (let i = 0; i < n; i++) {
    let D = d32;
    for (let k = 0; k < 200; k++) {
      const u = rnd(), d = X * (-Math.log(1 - u)) ** (1 / q);
      if (d < dmin || d > ust * d32) continue;
      if (rnd() < (dmin / d) ** 3) { D = d; break; }
    }
    out[i] = D;
  }
  return out;
}
/** Levha kırılma uzunluğunun açıya göre oynaması (1 ± 0,22): hem yüzey hem parçacık aynı fonksiyonu kullanır. */
export const levhaKirilma = (a, ph = 0) => 1 + 0.22 * (0.55 * Math.sin(3 * a + ph) + 0.3 * Math.sin(7 * a + 2 * ph) + 0.15 * Math.sin(13 * a + 3 * ph));

/**
 * Katmanlı püskürtme parçacıkları. yol(d, u, o, ek): o.p (konum), o.d (hız yönü, birim), o.a (faz içi ilerleme 0..1) doldurur;
 * dönüş: 0 levha (parçacık çizilmez, yüzey çizer), 1 bağ (uzamış), 2 damla (küre, boyu Rosin-Rammler).
 * d = { faz, a, b, c, k, D, i }. Konum gizli parçacıkta da yazılır (ölçüm sınaması konumu okur).
 */
export function spreyKatmanli(K, { n = 400, yol, boyut = 0.0015, renkler = [AKIS_RENK.lox], tohum = 3, kes = false, q = RR_Q } = {}) {
  const { THREE } = K, rnd = tohumlu(tohum);
  const geo = new THREE.IcosahedronGeometry(1, K.Y && n <= 1400 ? 1 : 0), mz = new THREE.MeshBasicMaterial({ color: 0xffffff, toneMapped: true });
  const me = new THREE.InstancedMesh(geo, mz, n); me.frustumCulled = false; me.castShadow = false; me.userData.akis = true;
  if (kes) K.kesKayit(me);
  const Dn = damlaBoyutlari(n, rnd, { q });
  const D = Array.from({ length: n }, (_, i) => ({ faz: rnd(), a: rnd(), b: rnd(), c: rnd(), k: i % renkler.length, D: Dn[i], i }));
  const col = new THREE.Color(); D.forEach((d, i) => { col.set(renkler[d.k]); me.setColorAt(i, col); });
  const m4 = new THREE.Matrix4(), q4 = new THREE.Quaternion(), Yv = new THREE.Vector3(0, 1, 0), v = new THREE.Vector3(), sc = new THREE.Vector3(), ps = new THREE.Vector3(), o = { p: [0, 0, 0], d: [0, -1, 0], a: 0 };
  me.userData.ayarla = ({ t = 0, hiz = 1, yogun = 1, ek = {} } = {}) => {
    for (let i = 0; i < n; i++) {
      const d = D[i], u = ((d.faz + hiz * t) % 1 + 1) % 1, on = i / n < yogun && hiz > 0;
      o.d[0] = 0; o.d[1] = -1; o.d[2] = 0; o.a = 0;
      const f = yol(d, u, o, ek); ps.set(o.p[0], o.p[1], o.p[2]);
      if (!on || f === 0) { sc.set(0, 0, 0); q4.identity(); }
      else if (f === 1) {
        const r = boyut * (0.5 + 0.4 * d.c) * (1 - 0.45 * o.a), L = boyut * (2.2 + 4.6 * (1 - o.a)) * (0.6 + 0.8 * d.a);
        sc.set(r, L, r); q4.setFromUnitVectors(Yv, v.set(o.d[0], o.d[1], o.d[2]).normalize());
      } else { const r = boyut * 0.5 * d.D * (1 - 0.3 * u); sc.set(r, r, r); q4.identity(); }
      m4.compose(ps, q4, sc); me.setMatrixAt(i, m4);
    }
    me.instanceMatrix.needsUpdate = true;
  };
  me.userData.damla = { q, X: rosinRammlerX(1, q), n, boyutlar: Dn };
  me.userData.ayarla({ t: 0, hiz: 0 });
  return me;
}

function levhaMalz(THREE, renk, opak) { return new THREE.MeshBasicMaterial({ color: 0xffffff, vertexColors: true, transparent: true, opacity: opak, depthWrite: false, side: THREE.DoubleSide, toneMapped: true }); }
function levhaGeo(THREE, pos, col, nA, nS) {
  const idx = [], W = nS + 1;
  for (let j = 0; j < nA; j++) for (let i = 0; i < nS; i++) { const a = j * W + i, b = a + W; idx.push(a, b, a + 1, a + 1, b, b + 1); }
  const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('color', new THREE.Float32BufferAttribute(col, 4)); g.setIndex(idx); return g;
}
/** İçi boş koni levhası (girdap): tepe y = 0, eksen −Y. r0: ilk yarıçap, alfa: koni yarım açısı, L: eksenel uzunluk, Lb: kırılma kesri. */
export function koniLevha(K, { r0 = 0.001, alfa = 0.8, L = 0.05, Lb = 0.4, renk = AKIS_RENK.lox, opaklik = 0.4, faz = 0, lob = 0 } = {}) {
  const { THREE } = K, nA = K.Y ? 64 : 24, nS = K.Y ? 12 : 6, pos = [], col = [], c = new THREE.Color(renk), tg = Math.tan(alfa);
  for (let j = 0; j <= nA; j++) {
    const a = j / nA * TAM, Lk = L * Lb * levhaKirilma(a, faz);
    for (let i = 0; i <= nS; i++) {
      const w = i / nS, s = w * Lk, r = r0 + s * tg + 0.03 * L * w * w * Math.sin(a * 9 + faz + w * 4);
      pos.push(Math.sin(a) * r, -s, Math.cos(a) * r);
      const halka = 0.62 + 0.38 * Math.sin(a * 17 + w * 11 + faz), kenar = 0.55 * Math.exp(-(((w - 0.88) / 0.07) ** 2));
      /* lob > 0: ayrık sıra jetlerin çarpıştığı bölgelerde levha lobları (lob = jet sayısı); aralarda levha neredeyse saydam */
      const lobK = lob > 0 ? 0.06 + 0.94 * Math.cos(lob * a / 2) ** 4 : 1;
      col.push(c.r, c.g, c.b, i === 0 ? (lob > 0 ? 0.9 * lobK : 0.9) : kelepce(((1 - w * w) * halka + kenar) * lobK, 0, 1));
    }
  }
  const me = new THREE.Mesh(levhaGeo(THREE, pos, col, nA, nS), levhaMalz(THREE, renk, opaklik));
  me.userData.akis = true; me.castShadow = false; me.frustumCulled = false; me.renderOrder = 2; return me;
}
/** Yelpaze levhası (çarpışma): çarpışma noktası orijin, bileşke −Y, levha XY'ye dik düzlemde (Y, Z) açılır. psiM: yarı açıklık, S: yarıçap. */
export function yelpazeLevha(K, { S = 0.05, Lb = 0.5, psiM = 1.15, renk = '#c9d6ff', opaklik = 0.34, faz = 0 } = {}) {
  const { THREE } = K, nA = K.Y ? 56 : 22, nS = K.Y ? 12 : 6, pos = [], col = [], c = new THREE.Color(renk);
  for (let j = 0; j <= nA; j++) {
    const psi = (j / nA * 2 - 1) * psiM, Lk = S * Lb * (0.75 + 0.25 * Math.cos(psi * 1.2)) * levhaKirilma(psi * 3, faz);
    for (let i = 0; i <= nS; i++) {
      const w = i / nS, s = w * Lk, dalga = 0.012 * S * Math.sin(w * 14 + faz) * w;
      pos.push(dalga, -s * Math.cos(psi), s * Math.sin(psi));
      const halka = 0.65 + 0.35 * Math.sin(w * 13 + psi * 5 + faz), kenar = 0.6 * Math.exp(-(((w - 0.9) / 0.06) ** 2));
      col.push(c.r, c.g, c.b, i === 0 ? 0.95 : kelepce((1 - w ** 2.2) * halka * (0.55 + 0.45 * Math.cos(psi * 1.1)) + kenar, 0, 1));
    }
  }
  const me = new THREE.InstancedMesh(levhaGeo(THREE, pos, col, nA, nS), levhaMalz(THREE, renk, opaklik), 8);
  me.count = 1; me.userData.akis = true; me.castShadow = false; me.frustumCulled = false; me.renderOrder = 2; return me;
}

/** Teğet delikler (boşluk geometrisi): n adet, eksenden rOff uzaklıkta, yarıçap rp, y yüksekliğinde; içte rIc yarıçaplı odaya teğet, dışta rDis'e kadar. */
export function tegetGeo(THREE, { n = 4, rOff, rp, y, rDis, faz = 0, seg = 10 }) {
  const par = [], sD = Math.sqrt(Math.max(1e-12, rDis * rDis - rOff * rOff));
  for (let k = 0; k < n; k++) {
    const f = faz + k / n * TAM, c = cylGeoY(rp, rp, sD, seg); c.rotateZ(-Math.PI / 2); c.rotateY(f);
    c.translate(Math.sin(f) * rOff + Math.cos(f) * sD / 2, y, Math.cos(f) * rOff - Math.sin(f) * sD / 2); par.push(c);
  }
  return birlestir(THREE, par);
}
/** Yarı saydam sıvı hacmi (dönel profil). */
export function hacim(K, nokta, renk, op = 0.2) {
  const { THREE } = K, mz = new THREE.MeshStandardMaterial({ color: renk, metalness: 0, roughness: 0.25, transparent: true, opacity: op, depthWrite: false });
  const me = new THREE.Mesh(donelGeo(THREE, nokta, { seg: K.s(48) }), mz); me.userData.akis = true; me.renderOrder = 1; me.castShadow = false; K.kesKayit(me); return me;
}

/**
 * KOAKSİYEL KAYMA (shear) ELEMANI: düz oksitleyici postu (geri çekilme yok: post ucu yüzle hizalı), çevresinde yüksek
 * hızlı yakıt halkası. Çekirdek sıvı jet, yüzeyinde hız farkından dalgalanma; ligamanlar sıyrılır, damlalara kırılır.
 * secenek: cap (eleman çapı, m), hizOrani (yakıt/oksitleyici hız oranı, görsel). ayarla({ t, akis, hiz }).
 */
export function kurKaymaElemani(THREE, M, secenek = {}) {
  const D = secenek.cap ?? 0.02, K = kurucu(THREE, M, { ...secenek, olcek: D, kesitTur: 'yarim' }), g = K.kok;
  const rIc = 0.14 * D, rPo = 0.2 * D, rSi = 0.3 * D, rSo = 0.4 * D, Rp = 1.5 * D, tF = 0.14 * D, hY = 0.5 * D, tA = 0.14 * D, hO = 0.6 * D, tU = 0.12 * D;
  const yA0 = tF + hY, yO0 = yA0 + tA, yU0 = yO0 + hO, yT = yU0 + tU;
  g.add(K.mesh(donelGeo(THREE, [[rSo, 0], [Rp, 0, 0.008 * D], [Rp, tF, 0], [rSo, tF]], { seg: K.s(64) }), 'bakir', { isim: 'yüz plakası' }));
  g.add(K.mesh(donelGeo(THREE, [[rSo, yA0], [Rp, yA0], [Rp, yO0], [rSo, yO0]], { seg: K.s(64) }), 'paslanmaz', { isim: 'ara plaka' }));
  g.add(K.mesh(donelGeo(THREE, [[Rp - 0.07 * D, 0], [Rp, 0], [Rp, yT, 0.008 * D], [Rp - 0.07 * D, yT]], { seg: K.s(64) }), 'paslanmaz', { isim: 'dış duvar' }));
  g.add(K.mesh(donelGeo(THREE, [[0, yU0], [Rp, yU0], [Rp, yT, 0.01 * D], [0, yT]], { seg: K.s(64) }), 'paslanmaz', { isim: 'üst kapak' }));
  /* kovan: yakıt halkası dış duvarı, ara plakada kapalı, teğet yakıt girişleri */
  g.add(K.mesh(donelGeo(THREE, [[rSi, 0], [rSo, 0], [rSo, yO0], [rPo * 1.001, yO0], [rPo * 1.001, yA0], [rSi, yA0]], { seg: K.s(48) }), 'paslanmaz', { isim: 'yakıt kovanı' }));
  /* LOX postu: düz boru (tutma flanşı ara plakada), uç kalınlığı 0,05·D, yüzle hizalı */
  g.add(K.mesh(donelGeo(THREE, [[rIc, 0], [rPo, 0, 0.004 * D], [rPo, yO0 + 0.1 * D], [rPo * 1.35, yO0 + 0.1 * D, 0.01 * D], [rPo * 1.35, yO0 + 0.3 * D], [rIc, yO0 + 0.3 * D]], { seg: K.s(48) }), 'inconel', { isim: 'LOX postu' }));
  g.add(K.bosluk(tegetGeo(THREE, { n: 4, rOff: rSi - 0.05 * D, rp: 0.035 * D, y: tF + 0.5 * hY, rDis: rSo + 0.01 * D, faz: 0.4, seg: 10 })));
  for (const [r, y, k] of [[rSo, tF, 0.012 * D], [rPo, yA0, 0.01 * D]]) { const w = K.mesh(kaynakGeo(THREE, r, k, { seg: K.s(72) }), 'bakir', { isim: 'lehim (braze) izi' }); w.position.y = y; g.add(w); }
  const ww = K.mesh(kaynakGeo(THREE, Rp, 0.014 * D, { seg: K.s(96) }), 'paslanmaz'); ww.position.y = tF; g.add(ww);
  g.add(hacim(K, [[rPo * 1.004, 0.002 * D, -1], [rSi * 0.996, 0.002 * D, -1], [rSi * 0.996, yA0 - 0.003 * D, -1], [rPo * 1.004, yA0 - 0.003 * D, -1]], AKIS_RENK.rp1, 0.3));
  g.add(hacim(K, [[0.001 * D, 0, -1], [rIc * 0.99, 0, -1], [rIc * 0.99, yO0 + 0.29 * D, -1], [0.001 * D, yO0 + 0.29 * D, -1]], AKIS_RENK.lox, 0.3));
  g.add(hacim(K, [[rSo * 1.01, tF + 0.003 * D, -1], [Rp - 0.075 * D, tF + 0.003 * D, -1], [Rp - 0.075 * D, yA0 - 0.003 * D, -1], [rSo * 1.01, yA0 - 0.003 * D, -1]], AKIS_RENK.rp1, 0.14));
  g.add(hacim(K, [[rPo * 1.38, yO0 + 0.003 * D, -1], [Rp - 0.075 * D, yO0 + 0.003 * D, -1], [Rp - 0.075 * D, yU0 - 0.003 * D, -1], [rPo * 1.38, yU0 - 0.003 * D, -1]], AKIS_RENK.lox, 0.14));
  const cv = civatalar(K, daireKonum(Rp - 0.035 * D, 12, yT), 0.05 * D); if (cv) g.add(cv);
  /* püskürtme: çekirdek jet (eksenel, çapı rIc) + sıyrılan ligamanlar + damlalar (dar koni) */
  const L = 3 * D, Lc = 0.95 * D, hizO = secenek.hizOrani ?? 3;
  const jet = new THREE.Mesh(cylGeoY(rIc * 0.98, rIc * 0.62, Lc, 14).translate(0, -Lc / 2, 0), new THREE.MeshBasicMaterial({ color: AKIS_RENK.lox, transparent: true, opacity: 0.85, depthWrite: false }));
  jet.userData.akis = true; g.add(jet);
  const kiril = (a) => 1 + 0.2 * Math.sin(5 * a) * Math.cos(2 * a);
  const sp = spreyKatmanli(K, { n: K.Y ? 1100 : 420, boyut: 0.014 * D, renkler: [AKIS_RENK.lox, AKIS_RENK.lox, AKIS_RENK.rp1], tohum: 61, yol: (d, u, o) => {
    const s = u * L, fi = d.b * TAM, yay = Math.tan(0.14 + 0.1 * hizO / 4);
    const uA = 0.12 * kiril(fi), uB = uA + 0.1, r = (d.k === 2 ? rSi * 0.8 : rIc * 0.9) + Math.max(0, s - Lc * 0.6) * yay * (0.7 + 0.6 * d.a);
    o.p[0] = Math.sin(fi) * r; o.p[1] = -s; o.p[2] = Math.cos(fi) * r; o.d[0] = Math.sin(fi) * yay * 0.6; o.d[1] = -1; o.d[2] = Math.cos(fi) * yay * 0.6;
    if (u < uA) return 0; if (u < uB) { o.a = (u - uA) / (uB - uA); return 1; } return 2;
  } });
  g.add(sp);
  const ayarla = ({ t = 0, akis = 1, hiz = 0.9 } = {}) => { jet.visible = akis > 0.02; jet.material.opacity = 0.85 * akis; sp.userData.ayarla({ t, hiz, yogun: akis }); return {}; };
  ayarla({ t: 0.5 });
  return K.bitir({ ad: 'Koaksiyel kayma (shear) enjektör elemanı', kaynak: 'gösterim (düz LOX postu + yakıt halkası, kayma atomizasyonu: genel yapı); hız oranı enj-model.mjs kayma çözümünden; damla çapı Rosin-Rammler q = 2,5 VARSAYIM', olcek: D,
    baglanti: { oks: [0, yT, 0], yak: [Rp, tF + hY / 2, 0], cikis: [0, 0, 0] }, ayarla, parcalar: { sprey: sp, cekirdek: jet, damla: sp.userData.damla } });
}

/**
 * DUŞ BAŞLIĞI (showerhead): yüz plakasında paralel eksenel delikler, oksitleyici ve yakıt dönüşümlü; jetler çarpışmaz,
 * Rayleigh kırılmasıyla damla dizisine ayrılır (yavaş karışım). ayarla({ t, akis, hiz }).
 */
export function kurDusBasligi(THREE, M, secenek = {}) {
  const D = secenek.cap ?? 0.04, K = kurucu(THREE, M, { ...secenek, olcek: D, kesitTur: 'yarim' }), g = K.kok;
  const W = 2.4 * D, Z = 0.9 * D, T = 0.2 * D, H = 0.55 * D, r = 0.05 * D, adim = 0.34 * D, N = 6;
  g.add(K.mesh(donelGeo(THREE, [[0, 0], [1.4 * D, 0, 0.01 * D], [1.4 * D, T, 0], [0, T]], { seg: K.s(64) }), 'bakir', { isim: 'yüz plakası' }));
  g.add(K.mesh(donelGeo(THREE, [[0, T + 0.32 * D], [1.4 * D, T + 0.32 * D], [1.4 * D, T + 0.32 * D + 0.14 * D], [0, T + 0.32 * D + 0.14 * D]], { seg: K.s(64) }), 'paslanmaz', { isim: 'ara plaka' }));
  g.add(K.mesh(donelGeo(THREE, [[1.33 * D, T], [1.4 * D, T], [1.4 * D, T + H + 0.2 * D, 0.01 * D], [1.33 * D, T + H + 0.2 * D]], { seg: K.s(64) }), 'paslanmaz'));
  g.add(K.mesh(donelGeo(THREE, [[0, T + H], [1.4 * D, T + H], [1.4 * D, T + H + 0.2 * D, 0.01 * D], [0, T + H + 0.2 * D]], { seg: K.s(64) }), 'paslanmaz', { isim: 'üst kapak' }));
  void W; void Z;
  const xs = Array.from({ length: N }, (_, i) => (i - (N - 1) / 2) * adim), kolon = [];
  xs.forEach((x, i) => {
    const lox = i % 2 === 0, yo = T + 0.32 * D + 0.14 * D, yBas = lox ? yo : T;
    const c = cylGeoY(r, r, T, 12).translate(x, T / 2, 0); g.add(K.bosluk(c));
    if (lox) { g.add(K.bosluk(cylGeoY(r * 1.1, r * 1.1, 0.46 * D, 12).translate(x, T + 0.46 * D / 2 + 0.0, 0))); }
    kolon.push({ x, lox, yBas });
  });
  g.add(hacim(K, [[0.001, T + 0.003 * D, -1], [1.3 * D, T + 0.003 * D, -1], [1.3 * D, T + 0.3 * D, -1], [0.001, T + 0.3 * D, -1]], AKIS_RENK.rp1, 0.14));
  g.add(hacim(K, [[0.001, T + 0.32 * D + 0.14 * D + 0.003 * D, -1], [1.3 * D, T + 0.32 * D + 0.14 * D + 0.003 * D, -1], [1.3 * D, T + H - 0.003 * D, -1], [0.001, T + H - 0.003 * D, -1]], AKIS_RENK.lox, 0.14));
  const ag = K.ornekli(cylGeoY(r * 1.12, r * 1.12, 0.004 * D, 12), 'karanlik', N), m4 = new THREE.Matrix4();
  xs.forEach((x, i) => { m4.makeTranslation(x, -0.001 * D, 0); ag.setMatrixAt(i, m4); }); g.add(ag);
  const cv = civatalar(K, daireKonum(1.2 * D, 8, T + H + 0.2 * D), 0.06 * D); if (cv) g.add(cv);
  /* jetler: delikten Lj boyunca yalın sütun, sonra Rayleigh damla dizisi (dalga boyu ≈ 4,5·d: klasik Rayleigh sonucu, ders kitabı bilgisi, doğrulanmadı) */
  const Lj = 0.9 * D, L = 3 * D, lam = 9 * r;
  const sut = kolon.map(c => { const m = new THREE.Mesh(cylGeoY(r * 0.95, r * 0.9, Lj, 10).translate(0, -Lj / 2, 0), new THREE.MeshBasicMaterial({ color: c.lox ? AKIS_RENK.lox : AKIS_RENK.rp1, transparent: true, opacity: 0.85, depthWrite: false })); m.position.set(c.x, 0, 0); m.userData.akis = true; g.add(m); return m; });
  const sp = spreyKatmanli(K, { n: K.Y ? 900 : 360, boyut: 0.012 * D, renkler: [AKIS_RENK.lox, AKIS_RENK.rp1], tohum: 77, yol: (d, u, o) => {
    const c = kolon[Math.floor(d.a * N) % N], s = Lj * 0.7 + u * (L - Lj * 0.7), sp = Math.max(0, s - Lj) / L;
    o.p[0] = c.x + (d.b - 0.5) * 2 * sp * 0.5 * D + (c.lox ? 1 : -1) * sp * 0.2 * D; o.p[1] = -s; o.p[2] = (d.c - 0.5) * 2 * sp * 0.4 * D;
    o.d[0] = 0.12 * (d.b - 0.5); o.d[1] = -1; o.d[2] = 0.1 * (d.c - 0.5);
    const faz = Math.floor(s / lam) % 2 ? 1 : 0; void faz;
    if (s < Lj) return 0; if (s < Lj + 0.3 * D) { o.a = (s - Lj) / (0.3 * D); return 1; } return 2;
  } });
  sp.userData.damla && (sp.userData.damla.lambda = lam);
  g.add(sp);
  const ayarla = ({ t = 0, akis = 1, hiz = 0.8 } = {}) => { for (const m of sut) { m.visible = akis > 0.02; m.material.opacity = 0.85 * akis; } sp.userData.ayarla({ t, hiz, yogun: akis }); return {}; };
  ayarla({ t: 0.5 });
  return K.bitir({ ad: 'Duş başlığı (showerhead) enjektör elemanı', kaynak: 'gösterim (paralel jet deseni, yavaş karışım); damla çapı Rosin-Rammler q = 2,5 VARSAYIM', olcek: D,
    baglanti: { oks: [0, T + H + 0.2 * D, 0], yak: [1.4 * D, T + 0.16 * D, 0], cikis: [0, 0, 0] }, ayarla, parcalar: { sprey: sp, sutunlar: sut, damla: sp.userData.damla } });
}
void boru;
