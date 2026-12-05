/* borulama.mjs — besleme hattı ve tesisat parçaları: B-somunlu AN rakor, cıvatalı flanş çifti (conta), kayan (slip) eklem,
 * vakum ceketli ve köpük yalıtımlı boru, hat desteği, doldurma/boşaltma vanası ve bunlarla kurulan LOX besleme hattı
 * (tank flanşından motor girişine; prevalf, körük, debimetre, chilldown hattı) (2026-12-05).
 *
 * Yapı GÖSTERİMDİR: genel havacılık / kriyojenik tesisat yapısı, belirli bir araç ya da üretici çizimi değil. Çap 200 mm LOX hattı
 * ve 25 mm chilldown hattı VARSAYIMDIR (roket_tank_3b/model.mjs HAT). AN rakor: 37° alev bağlantısı, mavi eloksal somun geleneği
 * (Wikipedia "Flare fitting", erişim 2026-12-05); "dash = tüp dış çapı / 1⁄16 in" kuralı genel bilgi, DOĞRULANMADI.
 * Eksen sözleşmesi: yardımcılar +Y ekseninde kurulur (boru yönü), hat montajı +X'e döndürür (rotation.z = −π/2). Kesit 'yarim'. */
import { kurucu, donelGeo, cylGeoY, civatalar, daireKonum, somunGeo, pahliKutuGeo, konnektor, emniyetTeli, akisCizgisi, kaynakGeo, boru, birlestir, AKIS_RENK, TAM, kelepce, eksenX } from './temel.mjs';
import { kurKureselVana, kurCekValf } from './vana.mjs';
import { kurSolenoidVana } from './vana2.mjs';
import { kurKorukluHat, kurDebimetre } from './yapi.mjs';

/* grup.add yerine: eklenen nesneyi döndürür (konum / geometri ayarı zincirlenebilsin) */
const koy = (grup, o) => { grup.add(o); return o; };

/** Boru gövdesi (içi boş): iç yarıçap ri, dış ro, y0..y1. */
export function tupGovde(K, ri, ro, y0, y1, ad = 'paslanmaz', o = {}) {
  return K.mesh(donelGeo(K.THREE, [[ri, y0], [ro, y0], [ro, y1], [ri, y1]], { seg: K.s(o.seg ?? 48) }), ad, o);
}

/**
 * B-SOMUNLU AN RAKOR (birleşim): tüp, iki yanda mavi eloksal B-somun (altıgen), ortada birleşim gövdesi, her somun kenarında
 * alev yuvası halkası, iki somun arasında emniyet teli. Eksen +Y, y = 0 .. L. r: tüp dış yarıçapı. mat: malzeme adı ya da nesne.
 */
export function anRakor(K, r, { L = 8 * r, mat = 'paslanmaz', teli = true } = {}) {
  const { THREE } = K, g = new THREE.Group(), ri = r * 0.8;
  g.add(tupGovde(K, ri, r, 0, L, mat));
  const somun = (y0, h) => { const m = K.mesh(somunGeo(THREE, 3.0 * r, h, r * 1.02), 'maviAnot'); m.position.y = y0; return m; };
  g.add(somun(L * 0.5 - 3.4 * r, 1.9 * r), somun(L * 0.5 + 1.5 * r, 1.9 * r));
  const govde = K.mesh(somunGeo(THREE, 2.6 * r, 1.0 * r, ri), mat); govde.position.y = L * 0.5 - 0.5 * r; g.add(govde);
  /* alev yuvası halkaları (somunun gövdeye oturduğu koni) */
  for (const s of [-1, 1]) g.add(K.mesh(donelGeo(THREE, [[r, L * 0.5 + s * 0.55 * r], [1.35 * r, L * 0.5 + s * 0.55 * r, 0], [1.35 * r, L * 0.5 + s * 1.5 * r, 0.04 * r], [r, L * 0.5 + s * 1.5 * r]], { seg: K.s(36) }), mat));
  if (teli && K.Y) g.add(emniyetTeli(K, [1.62 * r, L * 0.5 - 2.5 * r, 0.3 * r], [1.62 * r, L * 0.5 + 2.4 * r, 0.3 * r], { r: 0.07 * r, sarim: 7, sehim: 0.2 }));
  return g;
}

/**
 * CIVATALI FLANŞ ÇİFTİ (kaynak boyunlu) + spiral sargılı conta. Eksen +Y; birleşim düzlemi y = 0. r: boru dış yarıçapı, rb: cıvata
 * çemberi yarıçapı, ro: flanş dış yarıçapı, h: flanş kalınlığı, n cıvata, d cıvata çapı. mat: flanş malzemesi.
 */
export function flansCifti(K, { r, rb = 1.55 * r, ro = 1.95 * r, h = 0.42 * r, n = 12, d = 0.18 * r, mat = 'paslanmaz', boyun = 1.4 * r } = {}) {
  const { THREE } = K, g = new THREE.Group(), ri = r * 0.9, gap = 0.04 * r;
  for (const s of [-1, 1]) {
    const y0 = s * gap, y1 = s * (gap + h), y2 = s * (gap + h + boyun);
    g.add(K.mesh(donelGeo(THREE, [[ri, y0], [ro, y0, 0.02 * r], [ro, y1, 0.03 * r], [r * 1.22, y1, 0.04 * r], [r * 1.02, y2, 0.05 * r], [ri, y2]], { seg: K.s(72) }), mat, { isim: 'flanş' }));
    koy(g, K.mesh(kaynakGeo(THREE, r * 1.03, 0.07 * r, { seg: K.Y ? 96 : 48, dalga: 48 }), 'paslanmaz', { golge: false })).position.y = y2;
  }
  /* conta: kelepçe halkası (spiral sargılı, iç ve dış kılavuz halka) */
  g.add(K.mesh(donelGeo(THREE, [[ri, -gap], [rb - 1.8 * d, -gap], [rb - 1.8 * d, gap], [ri, gap]], { seg: K.s(72) }), 'kelF', { isim: 'conta' }));
  /* cıvata (örnekli): gövde + baş, öte yanda somun; hepsi tek örnekli ağ çifti */
  const konum = daireKonum(rb, n, 0, { eksen: 'y', yon: 1 });
  const bas = h * 2 + gap * 2 + 0.5 * d, sh = cylGeoY(d * 0.48, d * 0.48, bas + 0.3 * d, 10);
  const basGeo = donelGeo(THREE, [[0, 0], [0.85 * d, 0], [0.85 * d, 0.65 * d, 0.03 * d], [0, 0.65 * d]], { seg: 6, duz: true });
  if (K.Y || true) {
    const kok = K.ornekli(birlestir(THREE, [sh.clone(), basGeo.clone().translate(0, bas / 2 + 0.15 * d, 0)]), 'paslanmaz', n);
    const som = K.ornekli(somunGeo(THREE, 1.7 * d, 0.85 * d), 'paslanmaz', n);
    const m4 = new THREE.Matrix4(), m5 = new THREE.Matrix4();
    konum.forEach((k, i) => { m4.makeTranslation(...k.p); kok.setMatrixAt(i, m4); m5.makeTranslation(k.p[0], -(bas / 2) - 0.3 * d, k.p[2]); som.setMatrixAt(i, m5); });
    kok.instanceMatrix.needsUpdate = true; som.instanceMatrix.needsUpdate = true; kok.computeBoundingSphere?.(); som.computeBoundingSphere?.();
    g.add(kok, som);
  }
  return g;
}

/**
 * KAYAN (slip) EKLEM: dış gövde (salmastra odası, gland somunu, cıvatalı gland halkası) + içinde kayan boru; ısıl büzülmeyi karşılar.
 * Eksen +Y, y = 0 .. L. ayarla(s 0..1): s = 0 tam açık, 1 tam kapalı (kayan boru gövdeye girer). strok (m).
 */
export function kayanEklem(K, r, { L = 7 * r, strok = 0.25 * r } = {}) {
  const { THREE } = K, g = new THREE.Group(), ri = r * 0.9, rs = r * 1.55;
  /* dış gövde: y 0 .. 0.62 L, iç yarıçap r·1,12 (kayan boruyu sarar) */
  g.add(K.mesh(donelGeo(THREE, [[r * 1.12, 0], [rs, 0, 0.02 * r], [rs, 0.62 * L, 0.02 * r], [r * 1.12, 0.62 * L]], { seg: K.s(64) }), 'paslanmaz', { isim: 'dış gövde' }));
  g.add(K.mesh(donelGeo(THREE, [[ri, -0.7 * r], [r, -0.7 * r], [r, 0], [rs, 0]], { seg: K.s(48) }), 'paslanmaz'));   // alt uç boru boynu
  g.add(tupGovde(K, ri, r, -1.6 * r, 0, 'paslanmaz'));
  /* salmastra paketi (iki O-halka + yük halkası) ve gland somunu */
  const yS = 0.62 * L;
  for (const k of [-0.55, -1.25]) g.add(K.mesh(donelGeo(THREE, [[r * 1.0, yS + k * r], [r * 1.12, yS + k * r], [r * 1.12, yS + (k + 0.4) * r], [r * 1.0, yS + (k + 0.4) * r]], { seg: K.s(48) }), 'kaucuk', { kes: true }));
  g.add(K.mesh(donelGeo(THREE, [[r * 1.02, yS], [rs * 1.18, yS, 0.02 * r], [rs * 1.18, yS + 0.55 * r, 0.02 * r], [r * 1.02, yS + 0.55 * r]], { seg: K.s(48) }), 'paslanmaz', { isim: 'gland halkası' }));
  const cv = civatalar(K, daireKonum(rs * 1.07, 8, yS + 0.55 * r, { yon: 1 }), 0.2 * r, 'paslanmaz', { tur: 'altigen', uc: 0.1 }); if (cv) g.add(cv);
  /* kayan boru: gövdeye 0.5 L girer; ic grubu y yönünde kayar */
  const ic = new THREE.Group(); g.add(ic);
  ic.add(tupGovde(K, ri, r, 0.12 * L, 1.2 * L, 'paslanmaz'));
  ic.add(K.mesh(donelGeo(THREE, [[ri, 1.2 * L - 0.5 * r], [r * 1.15, 1.2 * L - 0.5 * r, 0.02 * r], [r * 1.15, 1.2 * L, 0.02 * r], [ri, 1.2 * L]], { seg: K.s(48) }), 'paslanmaz'));
  /* konum göstergesi: dış gövdede mikro çentikler, kayan boruda kırmızı bant */
  const bant = K.mesh(donelGeo(THREE, [[r, 0.72 * L], [r * 1.015, 0.72 * L], [r * 1.015, 0.72 * L + 0.4 * r], [r, 0.72 * L + 0.4 * r]], { seg: K.s(48) }), 'kirmizi', { kes: false, golge: false }); ic.add(bant);
  const tik = K.ornekli(new THREE.BoxGeometry(0.06 * r, 0.04 * r, 0.12 * r), 'siyahAnot', 9, { kes: false, golge: false }), m4 = new THREE.Matrix4();
  for (let i = 0; i < 9; i++) { m4.makeTranslation(rs + 0.01 * r, 0.1 * L + i * strok / 8 + 0.2 * r, 0); tik.setMatrixAt(i, m4); }
  tik.instanceMatrix.needsUpdate = true; g.add(tik);
  g.userData.ayarla = (s = 0) => { ic.position.y = -kelepce(s, 0, 1) * strok; };
  g.userData.ayarla(0);
  g.userData.ic = ic;
  return g;
}

/**
 * YALITIMLI BORU (y = 0 .. L): 'vakum' → iç boru, dış ceket, uç kapama halkaları, geçişler, pompalama bağlantısı (kapaklı);
 * 'kopuk' → iç boru + kırmızı-turuncu püskürtme köpük + paslanmaz kuşaklar. İçinde sıvı sütunu (sivi: ölçeklenebilir) ve akış çizgileri.
 */
export function yalitimliBoru(K, r, L, { tur = 'vakum', renk = AKIS_RENK.lox } = {}) {
  const { THREE } = K, g = new THREE.Group(), ri = r * 0.9;
  g.add(tupGovde(K, ri, r, 0, L, 'paslanmaz', { isim: 'iç boru' }));
  const parcalar = {};
  if (tur === 'vakum') {
    const rj = r * 1.7, rji = r * 1.64;
    g.add(K.mesh(donelGeo(THREE, [[rji, 0.08 * r], [rj, 0.08 * r], [rj, L - 0.08 * r], [rji, L - 0.08 * r]], { seg: K.s(72) }), 'aluminyum', { isim: 'vakum ceketi' }));
    for (const [y, s] of [[0.08 * r, 1], [L - 0.08 * r, -1]]) {
      g.add(K.mesh(donelGeo(THREE, [[r, y], [rj, y, 0.02 * r], [rj, y + s * 0.5 * r, 0.02 * r], [r * 1.12, y + s * 1.0 * r, 0.1 * r], [r, y + s * 1.0 * r]], { seg: K.s(72) }), 'paslanmaz', { isim: 'ceket kapama' }));
      koy(g, K.mesh(kaynakGeo(THREE, rj * 1.0, 0.06 * r, { seg: K.Y ? 96 : 48, dalga: 56 }), 'paslanmaz', { golge: false })).position.y = y;
    }
    /* ara ceket kaynak halkası (friction-stir benzeri düz dikiş) */
    /* geçişler (spacer): üç yerde üçer pabuç, G10 (krem) — vakum aralığının içinde, kesitte görünür */
    const pab = K.ornekli(new THREE.BoxGeometry(0.5 * r, 0.12 * r, 0.3 * r), 'kelF', 9), m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), e = new THREE.Vector3(0, 1, 0);
    let k = 0;
    for (const yy of [0.2, 0.5, 0.8]) for (let a = 0; a < 3; a++) { const f = a / 3 * TAM + 0.4; q.setFromAxisAngle(e, f); m4.compose(new THREE.Vector3(Math.sin(f) * r * 1.32, L * yy, Math.cos(f) * r * 1.32), q, new THREE.Vector3(1, 1, 1)); m4.makeRotationFromQuaternion(q).setPosition(Math.sin(f) * r * 1.32, L * yy, Math.cos(f) * r * 1.32); pab.setMatrixAt(k++, m4); }
    pab.instanceMatrix.needsUpdate = true; g.add(pab);
    /* vakum aralığı (kesitte görünen boşluk) */
    g.add(K.bosluk(donelGeo(THREE, [[r * 1.02, 0.2 * r], [rji * 0.995, 0.2 * r], [rji * 0.995, L - 0.2 * r], [r * 1.02, L - 0.2 * r]], { seg: K.s(48) }), 'paslanmaz'));
    /* pompalama bağlantısı: ceketten yan çıkış, kapaklı */
    const pb = new THREE.Group(); pb.position.set(rj, L * 0.18, 0); pb.rotation.z = -Math.PI / 2;
    pb.add(K.mesh(donelGeo(THREE, [[0.2 * r, 0], [0.34 * r, 0], [0.34 * r, 0.9 * r, 0.02 * r], [0.2 * r, 0.9 * r]], { seg: K.s(24) }), 'paslanmaz'));
    pb.add(K.mesh(donelGeo(THREE, [[0, 0.9 * r], [0.5 * r, 0.9 * r, 0.04 * r], [0.5 * r, 1.15 * r, 0.04 * r], [0, 1.15 * r]], { seg: K.s(24) }), 'siyahAnot'));
    g.add(pb);
    parcalar.ceket = null;
  } else {
    const rk = r * 1.52;
    g.add(K.mesh(donelGeo(THREE, [[r, 0], [rk, 0, 0.03 * r], [rk, L, 0.03 * r], [r, L]], { seg: K.s(72) }), 'kopuk', { isim: 'püskürtme köpük' }));
    /* köpük yüzeyinde yatay kuşaklar ve derz hatları */
    const nk = Math.max(3, Math.round(L / (1.6 * r)));
    for (let i = 0; i < nk; i++) { const y = (i + 0.5) / nk * L; g.add(K.mesh(donelGeo(THREE, [[rk, y - 0.08 * r], [rk + 0.07 * r, y - 0.08 * r, 0.01 * r], [rk + 0.07 * r, y + 0.08 * r, 0.01 * r], [rk, y + 0.08 * r]], { seg: K.s(48) }), 'paslanmaz', { golge: false })); }
    /* kablo demeti: ısıtıcı ve sıcaklık sensörü hatları boy boyunca */
    g.add(boru(K, [[rk + 0.08 * r, 0.02 * L, 0.3 * r], [rk + 0.14 * r, 0.3 * L, 0.55 * r], [rk + 0.14 * r, 0.7 * L, 0.55 * r], [rk + 0.08 * r, 0.98 * L, 0.3 * r]], 0.07 * r, 'kaucuk', { kes: false }));
  }
  /* içteki sıvı ve akış çizgileri */
  const sivi = new THREE.Mesh(cylGeoY(ri * 0.97, ri * 0.97, L, K.s(32)).translate(0, L / 2, 0), K.m('lox', false));
  sivi.userData.akis = true; K.kesKayit(sivi); g.add(sivi);
  const ak = akisCizgisi(K, [[0, 0, -0.25 * ri], [0, L * 0.5, -0.25 * ri], [0, L, -0.25 * ri]], { n: K.Y ? 26 : 12, renk, kalin: 0.05 * r, uzun: 0.5 * r }); g.add(ak);
  parcalar.sivi = sivi; parcalar.akis = ak;
  g.userData.parcalar = parcalar;
  g.userData.ayarla = ({ dolu = 1, t = 0, hiz = 1 } = {}) => { sivi.scale.y = Math.max(1e-3, kelepce(dolu, 0, 1)); sivi.visible = dolu > 0.01; ak.visible = dolu > 0.5; ak.userData.ayarla({ t, hiz: 4 * r * hiz, yogun: dolu > 0.5 ? 1 : 0 }); };
  return g;
}

/**
 * HAT DESTEĞİ: boruyu saran iki yarım kelepçe (cıvatalı), yalıtkan pabuç (G10), dikme ve taban plakası. Eksen X (hat yönü), taban −Y'de.
 * r: kelepçenin saracağı dış yarıçap, h: hat ekseninden taban plakasına mesafe.
 */
export function hatDestegi(K, r, h) {
  const { THREE } = K, g = new THREE.Group();
  g.add(K.mesh(donelGeo(THREE, [[r, -0.25 * r], [r * 1.22, -0.25 * r, 0.02 * r], [r * 1.22, 0.25 * r, 0.02 * r], [r, 0.25 * r]], { seg: K.s(48), eksen: 'x' }), 'siyahAnot', { isim: 'kelepçe' }));
  g.add(K.mesh(donelGeo(THREE, [[r * 0.98, -0.22 * r], [r * 1.0, -0.22 * r], [r * 1.0, 0.22 * r], [r * 0.98, 0.22 * r]], { seg: K.s(48), eksen: 'x' }), 'kelF', { golge: false }));
  for (const s of [-1, 1]) g.add(K.mesh(pahliKutuGeo(0.28 * r, 0.2 * r, 0.5 * r, 0.02 * r).translate(0, 0, s * r * 1.3), 'siyahAnot'));
  const cv = civatalar(K, [-1, 1].map(s => ({ p: [0, 0.1 * r, s * r * 1.3], n: [0, 1, 0] })), 0.07 * r, 'paslanmaz'); if (cv) g.add(cv);
  g.add(K.mesh(pahliKutuGeo(0.5 * r, h - r * 1.2, 0.5 * r, 0.04 * r).translate(0, -(h + r * 1.2) / 2 + 0.05 * r, 0), 'siyahAnot', { isim: 'dikme' }));
  g.add(K.mesh(pahliKutuGeo(1.6 * r, 0.12 * r, 1.4 * r, 0.02 * r).translate(0, -h, 0), 'siyahAnot'));
  const cv2 = civatalar(K, [[-1, -1], [-1, 1], [1, -1], [1, 1]].map(([a, b]) => ({ p: [a * 0.62 * r, -h + 0.06 * r, b * 0.5 * r], n: [0, 1, 0] })), 0.07 * r, 'paslanmaz'); if (cv2) g.add(cv2);
  return g;
}

/**
 * DOLDURMA / BOŞALTMA VANASI (hava tipi, Schrader benzeri): B-somunlu giriş, altıgen gövde, çekirdek, zincirli kapak, emniyet teli.
 * Eksen +Y, y = 0 (bağlantı yüzü) .. ~ 7 r. r: boru dış yarıçapı.
 */
export function doldurmaVanasi(K, r) {
  const { THREE } = K, g = new THREE.Group();
  g.add(tupGovde(K, r * 0.62, r, 0, 2.2 * r));
  const somun = K.mesh(somunGeo(THREE, 3.0 * r, 1.7 * r, r * 1.0), 'maviAnot'); somun.position.y = 0.2 * r; g.add(somun);
  const gv = K.mesh(somunGeo(THREE, 2.7 * r, 2.2 * r, r * 0.55), 'paslanmaz'); gv.position.y = 2.0 * r; g.add(gv);
  g.add(K.mesh(donelGeo(THREE, [[0, 4.2 * r], [0.95 * r, 4.2 * r, 0.04 * r], [0.95 * r, 4.7 * r, 0.04 * r], [0.5 * r, 5.0 * r, 0.1 * r], [0.5 * r, 6.0 * r, 0.1 * r], [0, 6.0 * r]], { seg: K.s(24) }), 'paslanmaz', { isim: 'gövde' }));
  /* kapak: tırtıllı (30 köşeli) */
  g.add(K.mesh(donelGeo(THREE, [[0, 4.9 * r], [1.15 * r, 4.9 * r, 0.03 * r], [1.15 * r, 6.4 * r, 0.03 * r], [1.0 * r, 6.8 * r, 0.05 * r], [0, 6.8 * r]], { seg: K.Y ? 30 : 14, duz: true }), 'siyahAnot', { isim: 'kapak' }));
  /* zincir: kapaktan gövde yanına sarkan halka dizisi */
  if (K.Y) {
    const hlk = K.ornekli(new THREE.TorusGeometry(0.28 * r, 0.07 * r, 6, 12), 'paslanmaz', 7), m4 = new THREE.Matrix4(), q = new THREE.Quaternion();
    for (let i = 0; i < 7; i++) { q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), i % 2 ? 0 : Math.PI / 2); m4.makeRotationFromQuaternion(q).setPosition(1.1 * r, 5.2 * r - i * 0.42 * r, 0.2 * r * Math.sin(i)); hlk.setMatrixAt(i, m4); }
    hlk.instanceMatrix.needsUpdate = true; g.add(hlk);
    g.add(emniyetTeli(K, [0.9 * r, 1.0 * r, 1.3 * r], [0.9 * r, 2.6 * r, 1.3 * r], { r: 0.07 * r, sarim: 5, sehim: 0.2 }));
  }
  return g;
}

/* bir parçayı X eksenli hatta yerleştir: kendi giris portu x = cur'a oturur; yeni cur = cikis portu (parça dönmemiş: akış +X) */
function hatYerlestir(parca, cur, y = 0) {
  const b = parca.userData.baglanti, gi = b.giris, ci = b.cikis;
  parca.position.set(cur - gi[0], y - gi[1], 0);
  return cur + (ci[0] - gi[0]);
}
/* Y çevresinde π döndürülmüş (akış −X) parçayı giris portu (xs, ys)'ye oturt; döner: cikis portunun x'i */
function hatYerlestirTers(parca, xs, ys) {
  const b = parca.userData.baglanti, gi = b.giris, ci = b.cikis;
  parca.rotation.y = Math.PI; parca.position.set(xs + gi[0], ys - gi[1], 0);
  return xs - (ci[0] - gi[0]);
}

/**
 * LOX BESLEME HATTI (tank çıkışından motor girişine): tank dibi (kaynaklı kubbe + anti-vorteks) → flanş → prevalf (küresel vana)
 * → flanş → vakum ceketli boru → kayan eklem → gimbal körüğü → köpük yalıtımlı boru → türbinli debimetre → te → flanş → motor girişi
 * (volüt); yan hat: chilldown (AN rakorlu, solenoid ve çek valfli), hat destekleri. Eksen +X (tank solda). secenek: cap (hat çapı ≈ 0,2).
 * ayarla({ t, akis 0..1, dolu 0..1 (ıslanma önü), soguk 0..1 (don), strok 0..1, aci (rad), chill 0..1 }).
 */
export function kurBeslemeHatti(THREE, M, secenek = {}) {
  const D = secenek.cap ?? 0.2, r = D / 2, K = kurucu(THREE, M, { ...secenek, olcek: D, kesitTur: 'yarim' }), g = K.kok;
  const alt = { detay: K.D ? 'dusuk' : 'orta', birlestir: secenek.birlestir ?? K.D };
  /* don (frost) için paylaşılan malzeme: rakor ve te yüzeyleri; ayarla({ soguk }) rengini kaydırır */
  const buzTaban = M.paslanmaz.clone(), buz = K.m(buzTaban);
  const renk0 = buz.color.clone(), renk1 = new THREE.Color(0xe9f2fa), rg0 = buz.roughness;
  const sivilar = [];
  const xe = (grup, cur) => { grup.rotation.z = -Math.PI / 2; grup.position.x = cur; g.add(grup); return grup; };   // +Y → +X
  let cur = 0;

  /* ── tank dibi: dışbükey kubbe (apeks x = −3r, motor tarafına bakar), boyun, kaynak, anti-vorteks ── */
  const bas = new THREE.Group(); g.add(bas);
  const xa0 = -3 * r, Rr = 2.9 * D, hD = 1.25 * D, dd = 0.05 * D, r0 = 1.3 * r;
  const a0 = Math.asin(r0 / Rr), pts = [];
  for (let i = 0; i <= 20; i++) { const a = a0 + (Math.PI / 2 - a0) * i / 20; pts.push([Rr * Math.sin(a), xa0 - hD * (1 - Math.cos(a)) * (1 - 0)]); }
  const dis = pts.map(([rr, xx]) => [rr, xx, -1]), ic = pts.map(([rr, xx]) => [Math.max(rr - 0.0, rr * 0.985), xx - dd, -1]).reverse();
  const loop = dis.concat([[Rr, xa0 - hD - 0.45 * D, 0]], [[Rr * 0.985, xa0 - hD - 0.45 * D, 0]], ic);
  loop[0][2] = 0; loop[dis.length - 1][2] = 0; loop[loop.length - 1][2] = 0;
  bas.add(K.mesh(donelGeo(THREE, loop, { seg: K.s(96), eksen: 'x' }), 'aluminyum', { isim: 'tank dibi' }));
  bas.add(K.mesh(donelGeo(THREE, [[r0, xa0 - 0.8 * r], [r0 * 1.25, xa0 - 0.8 * r, 0.03 * r], [r0 * 1.25, xa0 + 0.5 * r, 0.03 * r], [r * 0.9, xa0 + 1.2 * r], [r * 0.9, xa0 - 0.8 * r]], { seg: K.s(64), eksen: 'x' }), 'aluminyum', { isim: 'boyun takviyesi' }));
  koy(bas, K.mesh(kaynakGeo(THREE, r0 * 1.0, 0.04 * D, { seg: K.Y ? 96 : 48, dalga: 48 }).rotateZ(-Math.PI / 2), 'paslanmaz', { golge: false })).position.x = xa0 + 0.2 * r;
  koy(bas, K.mesh(kaynakGeo(THREE, Rr, 0.025 * D, { seg: K.Y ? 128 : 64, dalga: 90 }).rotateZ(-Math.PI / 2), 'paslanmaz', { golge: false })).position.x = xa0 - hD;
  koy(bas, tupGovde(K, r * 0.9, r, -3 * r, 0, 'paslanmaz')).geometry.rotateZ(-Math.PI / 2);
  /* anti-vorteks: haç levha + disk, çıkışın önünde (tank içi) */
  const av = new THREE.Group(); av.position.x = xa0 - 0.95 * D; bas.add(av);
  for (let i = 0; i < 2; i++) { const l = K.mesh(new THREE.BoxGeometry(0.4 * D, 1.3 * D, 0.02 * D), 'aluminyum', { isim: 'anti-vorteks' }); l.rotation.x = i * Math.PI / 2; av.add(l); }
  koy(av, K.mesh(donelGeo(THREE, [[0, 0], [0.7 * D, 0, 0.01 * D], [0.7 * D, 0.025 * D, 0.01 * D], [0, 0.025 * D]], { seg: K.s(40), eksen: 'x' }), 'aluminyum')).position.x = -0.2 * D;
  for (const [yy, zz] of [[0.6, 0.6], [-0.6, 0.6], [0.6, -0.6], [-0.6, -0.6]]) { const k = K.mesh(new THREE.BoxGeometry(0.58 * D, 0.02 * D, 0.02 * D), 'aluminyum'); k.position.set(-0.1 * D, yy * 0.5 * D, zz * 0.5 * D); k.rotation.set(0, 0, 0); void k; }
  const btk = (cx) => { const f = flansCifti(K, { r, rb: 1.5 * r, ro: 1.85 * r, h: 0.42 * r, n: 12, d: 0.17 * r }); xe(f, cx); return f; };
  btk(cur); cur += 1.9 * r + 0.3 * r;

  /* ── prevalf: küresel vana ── */
  const pre = kurKureselVana(THREE, M, { ...alt, cap: D, eyleyici: 'pnomatik' }); K.alt(pre);
  const preX0 = cur; cur = hatYerlestir(pre, cur); cur += 0.3 * r; btk(cur); cur += 1.9 * r + 0.3 * r;
  /* ── vakum ceketli boru ── */
  const L1 = 3.0 * D, vk = yalitimliBoru(K, r, L1, { tur: 'vakum' }); xe(vk, cur); const vkX = cur; cur += L1; sivilar.push(vk);
  /* ── kayan eklem ── */
  const strok = 0.2 * D, ke = kayanEklem(K, r, { L: 3.6 * D, strok }); xe(ke, cur); const keX = cur; cur += 3.0 * D;
  /* ── gimbal körüğü ── */
  const kor = kurKorukluHat(THREE, M, { ...alt, cap: D }); K.alt(kor); kor.rotation.z = -Math.PI / 2; const kb = kor.userData.baglanti;
  kor.position.x = cur - kb.giris[1]; const korX = kor.position.x; cur = korX + kb.cikis[1];
  /* ── köpük yalıtımlı boru ── */
  const L2 = 1.6 * D, kp = yalitimliBoru(K, r, L2, { tur: 'kopuk' }); xe(kp, cur); const kpX = cur; cur += L2; sivilar.push(kp);
  /* ── debimetre ── */
  const dm = kurDebimetre(THREE, M, { ...alt, cap: D }); K.alt(dm); cur = hatYerlestir(dm, cur); const dmX = dm.position.x;
  /* ── chilldown te (kısa makara) ── */
  const Lm = 3.2 * r, makara = tupGovde(K, r * 0.9, r, 0, Lm, 'paslanmaz'); xe(makara, cur); const teX = cur + Lm / 2; cur += Lm;
  /* ── motor girişi: flanş + volüt ── */
  cur += 0.3 * r; btk(cur); const motorFlansX = cur; cur += 1.9 * r + 0.3 * r;
  const mg = new THREE.Group(); g.add(mg);
  /* POMPA GİRİŞİ: indüktör muhafazası (eksenel giriş, kesitte açılır) → çark çevresinde SPİRAL VOLÜT → teğet çıkış ağzı; arkada rulman
     yuvası. Volütün kesit alanı açıyla doğrusal büyür (merkezkaç pompada çevreye eşit debi toplanırken akış hızı sabit kalsın diye;
     genel pompa tasarım kuralı). Çıkış ağzı +Y'ye bakar (kesit +Z yarısını kaldırır). Volüt bütün çizilir (kes yok): ince cidarlı
     döküm; kesit kapağı yöntemi sıfır kalınlıklı yüzeyde dolu görünürdü. Ölçüler GÖSTERİM (hat çapına oranlı). */
  mg.add(K.mesh(donelGeo(THREE, [[r * 0.9, cur], [r * 1.18, cur, 0.02 * r], [r * 1.18, cur + 2.3 * r, 0.02 * r], [r * 1.4, cur + 2.5 * r, 0.04 * r], [r * 1.4, cur + 2.7 * r], [r * 0.9, cur + 2.7 * r]], { seg: K.s(72), eksen: 'x' }), 'inconel', { isim: 'indüktör muhafazası' }));
  { const x0 = cur + 3.45 * r, R0 = 1.32 * r, R1 = 1.78 * r, a0 = 0.16 * r, a1 = 0.72 * r, th0 = -Math.PI / 2, NT = K.s(96), NF = K.s(24);
    const poz = [], idx = [], c = (th) => { const u = (th - th0) / TAM; return { Rc: R0 + (R1 - R0) * u, a: a0 + (a1 - a0) * u }; };
    for (let i = 0; i <= NT; i++) {
      const th = th0 + TAM * i / NT, { Rc, a } = c(th), er = [0, Math.cos(th), Math.sin(th)];
      for (let j = 0; j <= NF; j++) { const ph = TAM * j / NF; poz.push(x0 + a * Math.sin(ph), er[1] * (Rc + a * Math.cos(ph)), er[2] * (Rc + a * Math.cos(ph))); }
    }
    for (let i = 0; i < NT; i++) for (let j = 0; j < NF; j++) { const p = i * (NF + 1) + j, q = p + NF + 1; idx.push(p, q, p + 1, q, q + 1, p + 1); }
    const vg = new THREE.BufferGeometry(); vg.setAttribute('position', new THREE.Float32BufferAttribute(poz, 3)); vg.setIndex(idx); vg.computeVertexNormals();
    mg.add(K.mesh(vg, 'inconel', { kes: false, isim: 'pompa volütü' }));
    /* volüt dili (cutwater) ucunun kapağı + çark arka plakası + teğet çıkış ağzı ve flanşı */
    const bas0 = K.mesh(new THREE.SphereGeometry(a0, K.s(16), K.s(10)), 'inconel', { kes: false }); bas0.position.set(x0, 0, -R0); mg.add(bas0);
    mg.add(K.mesh(cylGeoY(R0 + 0.05 * r, R0 + 0.05 * r, 1.0 * r, K.s(64)).rotateZ(Math.PI / 2).translate(x0, 0, 0), 'inconel', { kes: false, isim: 'çark gövdesi' }));
    const cA = [x0, 0, -R1], Lc = 2.2 * r;
    mg.add(K.mesh(cylGeoY(a1, a1 * 0.92, Lc, K.s(36)).translate(cA[0], Lc / 2, cA[2]), 'inconel', { kes: false, isim: 'volüt çıkış ağzı' }));
    mg.add(K.mesh(cylGeoY(a1 * 1.45, a1 * 1.45, 0.22 * r, K.s(36)).translate(cA[0], Lc, cA[2]), 'paslanmaz', { kes: false, isim: 'çıkış flanşı' }));
    const cvC = civatalar(K, daireKonum(a1 * 1.22, 8, Lc + 0.11 * r, { faz: Math.PI / 8 }).map(k => ({ ...k, p: [k.p[0] + cA[0], k.p[1], k.p[2] + cA[2]] })), 0.07 * r, 'paslanmaz', { uc: 0.6 }); if (cvC) mg.add(cvC);
    /* rulman yuvası ve arka kapak (türbin tarafına giden mil muhafazası) */
    mg.add(K.mesh(donelGeo(THREE, [[0, x0 + 0.5 * r], [0.95 * r, x0 + 0.5 * r, 0.03 * r], [0.95 * r, cur + 5.9 * r, 0.05 * r], [0.7 * r, cur + 6.2 * r, 0.05 * r], [0, cur + 6.2 * r]], { seg: K.s(48), eksen: 'x' }), 'satenPaslanmaz', { kes: false, isim: 'rulman yuvası' }));
  }
  koy(mg, K.mesh(kaynakGeo(THREE, r * 1.5, 0.03 * D, { seg: K.Y ? 96 : 48, dalga: 56 }).rotateZ(-Math.PI / 2), 'paslanmaz', { golge: false })).position.x = cur;
  const motorX = cur + 6.2 * r;

  /* ── hat destekleri + yapı kirişi ── */
  const hSup = 2.4 * D, destekler = [];
  for (const [sx, rr] of [[vkX + 0.5 * L1, r * 1.7], [kpX + 0.5 * L2, r * 1.52]]) { const sp = hatDestegi(K, rr, hSup); sp.position.x = sx; g.add(sp); destekler.push(sp); }
  g.add(K.mesh(pahliKutuGeo(motorX - xa0 - hD * 0, 0.2 * D, 1.0 * D, 0.02 * D).translate((motorX + xa0) / 2, -hSup - 0.1 * D, 0), 'siyahAnot', { isim: 'yapı kirişi' }));

  /* ── chilldown hattı: te → yukarı → tanka doğru (−X), solenoid, AN birleşim, çek valf ── */
  const rc = 0.025 / 0.2 * r, yv = 3.2 * r, ra0 = 9 * rc;
  const stub = tupGovde(K, rc * 0.8, rc * 1.15, r * 0.95, r + 3 * rc, buzTaban); stub.position.x = teX; g.add(stub);   // te çıkış ağzı (dikey)
  koy(g, K.mesh(kaynakGeo(THREE, rc * 1.15, 0.2 * rc, { seg: 32, dalga: 16 }), 'paslanmaz', { golge: false })).position.set(teX, r + 0.2 * rc, 0);
  const sol = kurSolenoidVana(THREE, M, { ...alt, cap: 0.03 }); K.alt(sol);
  const xs0 = teX - 1.6 * D, xs1 = hatYerlestirTers(sol, xs0, yv);
  const xRak = xs1 - 1.0 * D, rak = anRakor(K, rc, { L: ra0, mat: buzTaban }); rak.rotation.z = Math.PI / 2; rak.position.set(xRak + ra0 / 2, yv, 0); g.add(rak);   // +Y → −X
  const cek = kurCekValf(THREE, M, { ...alt, cap: 0.035 }); K.alt(cek);
  const xc0 = xRak - ra0 / 2 - 0.6 * D, xc1 = hatYerlestirTers(cek, xc0, yv);
  const xt = -0.55 * D;   // tank dibi üzerindeki giriş ağzı (x)
  const hat1 = boru(K, [[teX, r + 3 * rc, 0], [teX, yv - 1.2 * rc, 0], [teX - 0.2 * D, yv, 0], [xs0, yv, 0]], rc, buzTaban, { kes: true }); g.add(hat1);
  const hat2 = boru(K, [[xs1, yv, 0], [xRak + ra0 / 2 + 0.1 * D, yv, 0]], rc, buzTaban, { kes: true }); g.add(hat2);
  const hat3 = boru(K, [[xRak - ra0 / 2, yv, 0], [xc0, yv, 0]], rc, buzTaban, { kes: true }); g.add(hat3);
  const hat4 = boru(K, [[xc1, yv, 0], [xc1 - 0.5 * D, yv, 0], [xt - 1.2 * D, yv * 0.86, 0], [xa0 - 0.5 * D, yv * 0.78, 0]], rc, buzTaban, { kes: true }); g.add(hat4);
  const buzBoru = [hat1.material, hat2.material, hat3.material, hat4.material];
  /* chilldown hat desteği: iki küçük kelepçe */
  for (const sx of [xs1 - 0.3 * D, xc1 - 0.2 * D]) { const sp = hatDestegi(K, rc * 1.3, yv - r * 0.0 + hSup * 0 + 0.4 * D + 0.0); sp.position.set(sx, yv, 0); g.add(sp); }

  const kirp = (v) => kelepce(v, 0, 1);
  const ayarla = ({ t = 0, akis = 1, dolu = 1, soguk = 0, strok: ss = 0, aci = 0, chill = 0 } = {}) => {
    const dl = (u0, u1) => kirp((dolu - u0) / (u1 - u0));   // ıslanma önü tanktan motora ilerler
    pre.userData.ayarla({ acik: kirp(dolu * 3), t, akis: dolu > 0.1 });
    vk.userData.ayarla({ dolu: dl(0.1, 0.5), t, hiz: akis });
    ke.userData.ayarla(ss);
    kor.userData.ayarla({ aci, t, akis: dolu > 0.55 ? akis : 0 });
    kp.userData.ayarla({ dolu: dl(0.55, 0.8), t, hiz: akis });
    dm.userData.ayarla({ t, oran: dolu > 0.8 ? akis : 0 });
    sol.userData.ayarla({ acik: chill, t, enerji: chill });
    cek.userData.ayarla({ dp: chill > 0.1 ? 120e3 : 0, t });
    const k = kirp(soguk), rn = 0.26 + 0.6 * k;
    buz.color.lerpColors(renk0, renk1, 0.9 * k); buz.roughness = Math.max(rg0, rn);
    for (const m of buzBoru) { m.color.lerpColors(renk0, renk1, 0.9 * k); m.roughness = Math.max(rg0, rn); }
    return {};
  };
  ayarla({});
  return K.bitir({ ad: 'LOX besleme hattı', kaynak: 'gösterim (kriyojenik besleme hattı genel yapısı: kaynaklı tank dibi, flanşlar, prevalf, vakum ceketli ve köpük yalıtımlı boru, kayan eklem, gimbal körüğü, debimetre, chilldown hattı); çap 200 mm ve 25 mm VARSAYIM', olcek: D,
    baglanti: { tank: [0, 0, 0], motor: [motorFlansX, 0, 0], motorUc: [motorX, 0, 0] }, ayarla,
    parcalar: { prevalf: pre, vakumBoru: vk, kayanEklem: ke, korukHat: kor, kopukBoru: kp, debimetre: dm, solenoid: sol, cekValf: cek, tankDibi: bas, destekler, motorGirisi: mg, makara },
    ek: { hat: { D, r, rc, preX0, vkX, keX, korX, kpX, dmX, teX, motorFlansX, motorX, L1, L2, strok, xTankApeks: xa0, yChill: yv, anDash: 16 } } });
}
void eksenX; void cylGeoY; void TAM; void daireKonum; void konnektor; void pahliKutuGeo; void boru;
