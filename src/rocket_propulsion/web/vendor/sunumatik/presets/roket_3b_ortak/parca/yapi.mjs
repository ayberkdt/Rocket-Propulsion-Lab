/* (2026-12-05 gerçekçilik turu: kardan halkası + itki pulu, mafsal başlıkları + LVDT, COPV jeodezik sarım şeritleri + çember katları,
 * körükte örgü halkaları + bağlantı halkaları, filtre ve debimetrede saplama / Δp portu / AN uçlar.)
 * yapi.mjs — yapı ve besleme parçaları: gimbal yatağı, itki vektör eyleyicisi (EMA / hidrolik), COPV (helyum tüpü),
 * gimbal mafsallı körüklü besleme hattı, hat filtresi, türbinli debimetre (2026-12-04).
 * COPV sarım açısı Clairaut koşulu (jeodezik sarım): r·sin α = sabit → silindirde α₀ = asin(r_boss / r_silindir)
 * (türetim; fiber yolu jeodeziktir varsayımı). Diğer boyutlar GÖSTERİMDİR. */
import { kurucu, donelGeo, cylGeoY, civatalar, daireKonum, AKIS_RENK, TAM, kelepce, akisCizgisi, konnektor, boru, cubuk, somunGeo, yanRakor, pahliKutuGeo, eksenX, birlestir, anRakor, kaynakliEk, yonlendir, emniyetTeliDizisi, oHalkaGeo } from './temel.mjs';

/** Clairaut: jeodezik helis açısı (rad) — silindir yarıçapı R, kutup bossu yarıçapı r0. */
export const clairautAcisi = (R, r0) => Math.asin(kelepce(r0 / R, 0, 1));

/**
 * GİMBAL YATAĞI (kardan haçı): üst çatal itki yapısına, alt çatal enjektör kubbesine bağlanır. secenek: cap (çatal
 * genişliği, m; 0,2). ayarla({ yunus, sapma }) (rad): haç X ekseni çevresinde yunus, alt çatal Z ekseni çevresinde
 * sapma. parcalar.alt: motorun asılacağı grup (alt çatal tabanı y = −0,55·cap).
 */
export function kurGimbal(THREE, M, secenek = {}) {
  const D = secenek.cap ?? 0.2, K = kurucu(THREE, M, { ...secenek, olcek: D, kesitTur: 'yarim' }), g = K.kok;
  const ust = new THREE.Group(), hac = new THREE.Group(), alt = new THREE.Group(); g.add(ust, hac); hac.add(alt);
  /* üst çatal: taban plakası + iki kulak (X ekseni pimleri) */
  ust.add(K.mesh(pahliKutuGeo(0.9 * D, 0.1 * D, 0.9 * D, 0.02 * D).translate(0, 0.45 * D, 0), 'titanyum', { isim: 'üst çatal' }));
  for (const s of [-1, 1]) { const k = K.mesh(pahliKutuGeo(0.1 * D, 0.45 * D, 0.32 * D, 0.02 * D).translate(s * 0.32 * D, 0.2 * D, 0), 'titanyum'); ust.add(k); }
  const cv = civatalar(K, [[-1, -1], [-1, 1], [1, -1], [1, 1]].map(([a, b]) => ({ p: [a * 0.36 * D, 0.5 * D, b * 0.36 * D], n: [0, 1, 0] })), 0.06 * D); if (cv) ust.add(cv);
  /* haç: merkez blok + dört pim (X ekseninde üst, Z ekseninde alt) */
  hac.add(K.mesh(donelGeo(THREE, [[0.23 * D, -0.09 * D], [0.36 * D, -0.09 * D, 0.02 * D], [0.36 * D, 0.09 * D, 0.02 * D], [0.23 * D, 0.09 * D]], { seg: K.s(64) }), 'satenPaslanmaz', { isim: 'kardan halkası' }));
  /* itki pulu (küresel yük yastığı): üst çatalın tabanında, merkezde; yük halkaya değil pula iner */
  ust.add(K.mesh(donelGeo(THREE, [[0, 0.40 * D], [0.28 * D, 0.40 * D, 0.01 * D], [0.28 * D, 0.45 * D, 0.01 * D], [0.18 * D, 0.45 * D, 0], [0, 0.34 * D]], { seg: K.s(48) }), 'titanyum', { isim: 'itki pulu' }));
  /* pim burçları (bronz): pimler çatal kulaklarından geçer */
  for (const sx of [-1, 1]) {
    const pf = [[0.06 * D, -0.05 * D], [0.1 * D, -0.05 * D, 0], [0.1 * D, 0.05 * D, 0], [0.06 * D, 0.05 * D]];
    const bx = K.mesh(donelGeo(THREE, pf, { seg: K.s(28), eksen: 'x' }), 'bakir', { isim: 'pim burcu' }); bx.position.x = sx * 0.32 * D; hac.add(bx);
    const bz = K.mesh(donelGeo(THREE, pf, { seg: K.s(28), eksen: 'z' }), 'bakir', { isim: 'pim burcu' }); bz.position.z = sx * 0.32 * D; hac.add(bz);
  }
  const pX = cylGeoY(0.06 * D, 0.06 * D, 0.78 * D, K.s(24)); eksenX(pX); hac.add(K.mesh(pX, 'paslanmaz'));
  const pZ = cylGeoY(0.06 * D, 0.06 * D, 0.78 * D, K.s(24)).rotateX(Math.PI / 2); hac.add(K.mesh(pZ, 'paslanmaz'));
  for (const s of [-1, 1]) { const y = K.mesh(cylGeoY(0.1 * D, 0.1 * D, 0.06 * D, K.s(24)), 'siyahAnot'); eksenX(y.geometry); y.position.x = s * 0.39 * D; hac.add(y); }
  /* alt çatal: iki kulak (Z pimleri) + taban flanşı */
  for (const s of [-1, 1]) alt.add(K.mesh(pahliKutuGeo(0.32 * D, 0.45 * D, 0.1 * D, 0.02 * D).translate(0, -0.2 * D, s * 0.32 * D), 'titanyum'));
  alt.add(K.mesh(donelGeo(THREE, [[0, -0.55 * D], [0.42 * D, -0.55 * D, 0.01 * D], [0.42 * D, -0.45 * D, 0.01 * D], [0.2 * D, -0.4 * D, 0.03 * D], [0, -0.4 * D]], { seg: K.s(48) }), 'titanyum', { isim: 'alt çatal' }));
  const cv2 = civatalar(K, daireKonum(0.34 * D, K.Y ? 12 : 0, -0.55 * D, { yon: -1 }), 0.05 * D); if (cv2) alt.add(cv2);
  if (K.Y) { const kk = daireKonum(0.34 * D, 12, -0.55 * D, { yon: -1 }); alt.add(emniyetTeliDizisi(K, [0, 3, 6, 9].map(i => [[kk[i].p[0], -0.55 * D - 0.03 * D, kk[i].p[2]], [kk[i + 1].p[0], -0.55 * D - 0.03 * D, kk[i + 1].p[2]]]), { r: 0.0035 * D, sarim: 6 })); }
  const ayarla = ({ yunus = 0, sapma = 0 } = {}) => { hac.rotation.x = yunus; alt.rotation.z = sapma; return {}; };
  return K.bitir({ ad: 'Gimbal yatağı', kaynak: 'gösterim (kardan haçlı gimbal yatağı, genel yapı)', olcek: D, baglanti: { yapi: [0, 0.5 * D, 0], motor: [0, -0.55 * D, 0] }, ayarla, parcalar: { ust, hac, alt } });
}

/**
 * EYLEYİCİ: gövde silindiri + mil + iki küresel mafsal ucu. tur 'ema' (elektromekanik: motor + dişli kutusu + konnektör)
 * | 'hidrolik' (servo-valf bloğu + iki hat). secenek: boy (mafsallar arası en kısa boy L0, m; 0,6), cap (gövde çapı).
 * userData.yerlestir(A, B): kök mafsal A'da, uç mafsal B'de (üst nesne koordinatı, Vector3) → mil uzaması döner (m).
 */
export function kurEyleyici(THREE, M, secenek = {}) {
  const L0 = secenek.boy ?? 0.6, D = secenek.cap ?? 0.1 * L0 / 0.6 * 0.9, r = D / 2, ema = secenek.tur !== 'hidrolik';
  const K = kurucu(THREE, M, { ...secenek, olcek: L0, kesitTur: 'yarim' }), g = K.kok;
  const ic = new THREE.Group(); g.add(ic);                     // eksen +Y: kök mafsal y = 0, uç mafsal y = L0 + uzama
  const mafsal = (ad, yon = 1) => {
    const m = new THREE.Group();
    m.add(K.mesh(new THREE.SphereGeometry(0.42 * r, K.s(20), K.s(14)), 'satenPaslanmaz', { kes: false }));
    const k = K.mesh(donelGeo(THREE, [[0.42 * r, -0.28 * r], [0.75 * r, -0.28 * r, 0.04 * r], [0.75 * r, 0.28 * r, 0.04 * r], [0.42 * r, 0.28 * r]], { seg: K.s(24), eksen: 'z' }), ad); m.add(k);
    /* mafsal boynu + dişli şaft + kontra somun (yon +1: kök mafsal şaftı +Y'ye, -1: uç mafsal şaftı -Y'ye) */
    m.add(K.mesh(donelGeo(THREE, [[0, yon * 0.55 * r], [0.52 * r, yon * 0.55 * r, 0.05 * r], [0.42 * r, yon * 1.05 * r, 0], [0.3 * r, yon * 1.05 * r], [0.3 * r, yon * 1.9 * r], [0, yon * 1.9 * r]], { seg: K.s(24) }), ad, { isim: 'mafsal boynu' }));
    const kn = K.mesh(somunGeo(THREE, 0.95 * r, 0.3 * r, 0.3 * r), 'paslanmaz', { isim: 'kontra somun' }); kn.position.y = yon > 0 ? 1.0 * r : -1.3 * r; m.add(kn);
    if (K.Y) { const gr = K.mesh(cylGeoY(0.08 * r, 0.08 * r, 0.26 * r, 8), 'sari', { isim: 'gres nipeli' }); gr.rotation.z = Math.PI / 2; gr.position.set(0.9 * r, 0, 0); m.add(gr); }
    return m;
  };
  const kokM = mafsal('siyahAnot', 1); ic.add(kokM);
  const Lg = 0.58 * L0;
  ic.add(K.mesh(donelGeo(THREE, [[0, 0.5 * r], [0.35 * r, 0.6 * r, 0.05 * r], [r, 1.1 * r, 0.08 * r], [r, Lg, 0.06 * r], [0.8 * r, Lg + 0.15 * r, 0.04 * r], [0.4 * r, Lg + 0.15 * r], [0.4 * r, Lg - 0.3 * r, 0], [0, Lg - 0.3 * r]], { seg: K.s(40) }), ema ? 'beyazBoya' : 'aluminyum', { isim: 'eyleyici gövdesi' }));
  const mil = new THREE.Group(); ic.add(mil);
  const yM0 = Lg - 0.3 * L0, Lm = L0 - yM0; mil.add(K.mesh(cylGeoY(0.36 * r, 0.36 * r, Lm, K.s(24)).translate(0, yM0 + Lm / 2, 0), 'paslanmaz', { isim: 'mil' }));   // gövde içinden uç mafsala
  const ucM = mafsal('paslanmaz', -1); mil.add(ucM);
  if (ema) {
    const mot = new THREE.Group(); mot.position.set(1.6 * r, 0.9 * r, 0); ic.add(mot);
    mot.add(K.mesh(donelGeo(THREE, [[0, 0], [0.7 * r, 0, 0.05 * r], [0.7 * r, 2.4 * r, 0.1 * r], [0, 2.4 * r]], { seg: K.s(32) }), 'siyahAnot', { isim: 'motor' }));
    ic.add(K.mesh(pahliKutuGeo(2.4 * r, 1.0 * r, 1.4 * r, 0.12 * r).translate(0.8 * r, 0.6 * r, 0), 'siyahAnot', { isim: 'dişli kutusu' }));
    const kn = konnektor(K, { r: 0.25 * r, kablo: [[0, 3.6 * r, 0], [0, 5 * r, 0], [-r, 6 * r, 0]] }); kn.position.y = 2.4 * r; mot.add(kn);
  } else {
    const sv = K.mesh(pahliKutuGeo(1.4 * r, 1.2 * r, 1.4 * r, 0.1 * r).translate(1.3 * r, 1.4 * r, 0), 'aluminyum', { isim: 'servo-valf' }); ic.add(sv);
    for (const s of [-1, 1]) ic.add(boru(K, [[1.3 * r + s * 0.4 * r, 2.0 * r, 0], [1.3 * r + s * 0.4 * r, 3.2 * r, 0], [1.3 * r + s * 0.4 * r + 1.6 * r, 3.6 * r, 0]], 0.13 * r, 'paslanmaz'));
    const kn = konnektor(K, { r: 0.2 * r }); kn.position.set(1.3 * r, 1.4 * r, 0.7 * r); kn.rotation.x = Math.PI / 2; ic.add(kn);
    if (K.Y) for (const sg of [-1, 1]) { const rk = anRakor(K, 0.13 * r * 1.2, { uzun: 4 }); yonlendir(THREE, rk, [1.3 * r + sg * 0.4 * r + 1.6 * r, 3.6 * r, 0], [1, 0, 0]); ic.add(rk); }
    /* piston çubuğu sıyırıcı / conta gövdesi */
    ic.add(K.mesh(donelGeo(THREE, [[0.36 * r, Lg + 0.15 * r], [0.7 * r, Lg + 0.15 * r, 0.03 * r], [0.7 * r, Lg + 0.5 * r, 0.03 * r], [0.36 * r, Lg + 0.5 * r]], { seg: K.s(28) }), 'siyahAnot', { isim: 'çubuk contası gövdesi' }));
  }
  /* LVDT (doğrusal konum algılayıcı): gövdeye paralel silindir, iki braketle bağlı */
  if (K.Y) {
    ic.add(K.mesh(cylGeoY(0.2 * r, 0.2 * r, 0.42 * L0, K.s(16)).translate(-1.55 * r, 0.12 * L0 + 0.21 * L0, 0), 'aluminyum', { isim: 'LVDT gövdesi' }));
    for (const y of [0.16, 0.5]) ic.add(K.mesh(pahliKutuGeo(0.6 * r, 0.12 * r, 0.5 * r, 0.02 * r).translate(-1.3 * r, y * L0, 0), 'aluminyum', { isim: 'LVDT braketi' }));
    const lk = konnektor(K, { r: 0.14 * r, kablo: [[0, 0.5 * r, 0], [0, 0.9 * r, 0], [-0.8 * r, 1.4 * r, 0], [-2.4 * r, 1.6 * r, 0]] }); lk.position.set(-1.55 * r, 0.54 * L0, 0); ic.add(lk);
  }
  let uzama = 0;
  const ayarla = ({ uzama: u = uzama } = {}) => { uzama = u; mil.position.y = u; return { uzama }; };   // uç mafsal milin çocuğu: y = L0 + u
  ucM.position.y = L0;
  const Y = new THREE.Vector3(0, 1, 0);
  g.userData.yerlestir = (A, B) => { const d = new THREE.Vector3().subVectors(B, A), L = d.length(); g.position.copy(A); g.quaternion.setFromUnitVectors(Y, d.normalize()); ayarla({ uzama: L - L0 }); return L - L0; };
  return K.bitir({ ad: ema ? 'Elektromekanik eyleyici (EMA)' : 'Hidrolik eyleyici', kaynak: 'gösterim (itki vektör denetim eyleyicisi genel yapısı)', olcek: L0,
    baglanti: { kok: [0, 0, 0], uc: [0, L0, 0] }, ayarla, parcalar: { mil, kokM, ucM }, ek: { yerlestir: g.userData.yerlestir } });
}

/**
 * COPV: titanyum astar + karbon elyaf sarım (helis + çember katları) + kutup bossu ve rakor. secenek: cap (dış çap, m;
 * 0,4), boy (silindir boyu / çap; 1,2). Kesit 'ceyrek'. ayarla({ p (Pa), pMax (Pa) }): içteki helyum hacmi basınçla
 * yoğunlaşır (görsel yoğunluk ∝ p / pMax).
 */
export function kurCOPV(THREE, M, secenek = {}) {
  const D = secenek.cap ?? 0.4, R = D / 2, Ls = (secenek.boy ?? 1.2) * D, K = kurucu(THREE, M, { ...secenek, olcek: D, kesitTur: 'ceyrek' }), g = K.kok;
  const r0 = 0.16 * R, tL = 0.03 * R, tC = 0.08 * R;
  /* izotensoid'e yakın kubbe: elips (oran 0,62) — gösterim */
  const kubbe = (rr, k, ust) => { const p = []; for (let i = 0; i <= 14; i++) { const a = i / 14 * Math.PI / 2, r = Math.max(r0, rr * Math.cos(a)); p.push([r, (ust ? 1 : -1) * (Ls / 2 + 0.62 * rr * Math.sin(a) * k)]); } return p; };
  const katman = (ri, ro, ad, isim) => {
    const ic = kubbe(ri, 1, false).reverse().concat(kubbe(ri, 1, true)), dis = kubbe(ro, 1, false).reverse().concat(kubbe(ro, 1, true));
    const p = ic.map(([r, y]) => [r, y, -1]).concat(dis.reverse().map(([r, y]) => [r, y, -1])); p[0][2] = 0; p[ic.length - 1][2] = 0; p[ic.length][2] = 0; p[p.length - 1][2] = 0;
    return K.mesh(donelGeo(THREE, p, { seg: K.s(72) }), ad, { isim });
  };
  const astarMalz = secenek.astar === 'aluminyum' ? 'aluminyum' : 'titanyum';
  g.add(katman(R - tC - tL, R - tC, astarMalz, astarMalz + ' astar'));
  const sarim = katman(R - tC, R, 'karbonSarim', 'karbon elyaf sarım'); g.add(sarim);
  const alfa = clairautAcisi(R, r0 + 0.04 * R);
  if (K.Y) {
    /* sarım şeritleri: jeodezik yol dφ/ds = tan α / r, sin α = r_b / r (Clairaut, türetim) kutup bossu yarıçapı r_b = r0 + 0,04 R'den
     * silindir üstünden geçip öbür kutba. Şerit yüzeyin 0,4 % üstünde; 14 başlangıç açısı. Çember katları silindirde ince halkalar. */
    const rb = r0 + 0.04 * R, N = 14, dis = R + 0.003 * R, ust = []; const mer = [];
    const dome = (isaret) => { for (let i = 0; i <= 28; i++) { const a = (isaret > 0 ? 1 - i / 28 : i / 28) * Math.PI / 2; mer.push([Math.max(rb * 1.001, dis * Math.cos(a)), isaret * (Ls / 2 + 0.62 * dis * Math.sin(a))]); } };
    dome(1); for (let i = 1; i < 24; i++) mer.push([dis, (0.5 - i / 24) * Ls]); dome(-1);
    const yol = []; let phi = 0;
    for (let i = 0; i < mer.length; i++) { if (i) { const ds = Math.hypot(mer[i][0] - mer[i - 1][0], mer[i][1] - mer[i - 1][1]), rr = Math.max(rb * 1.001, (mer[i][0] + mer[i - 1][0]) / 2), sa = Math.min(0.999, rb / rr); phi += ds * (sa / Math.sqrt(1 - sa * sa)) / rr; } yol.push([mer[i][0], mer[i][1], phi]); }
    const tubeler = [];
    for (let k = 0; k < N; k++) {
      const pts = yol.map(([rr, y, ph]) => new THREE.Vector3(rr * Math.cos(ph + k / N * TAM), y, rr * Math.sin(ph + k / N * TAM)));
      tubeler.push(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 120, 0.014 * R, 4, false));
    }
    g.add(K.mesh(birlestir(THREE, tubeler), 'siyahAnot', { isim: 'helisel sarım şeritleri', kes: true }));
    const hl = [];
    for (let i = 0; i < 16; i++) { const y = (-0.5 + (i + 0.5) / 16) * Ls; hl.push(donelGeo(THREE, [[R, y - 0.012 * R], [R + 0.012 * R, y - 0.012 * R, 0], [R + 0.012 * R, y + 0.012 * R, 0], [R, y + 0.012 * R]], { seg: 64 })); }
    g.add(K.mesh(birlestir(THREE, hl), 'karbonSarim', { isim: 'çember sarım katı' }));
  }
  const tx = sarim.material.map; if (tx) { tx.rotation = 0; tx.repeat?.set(3, 3 * Ls / D); }
  /* kutup bossları + rakor (üst), kör tapa (alt) */
  for (const s of [1, -1]) {
    const y0 = s * (Ls / 2 + 0.62 * (R - tC) - 0.02 * R);
    const b = K.mesh(donelGeo(THREE, [[0.06 * R, 0], [r0 + 0.08 * R, 0, 0.01 * R], [r0 + 0.08 * R, 0.12 * R, 0.02 * R], [r0, 0.2 * R, 0], [r0, 0.3 * R, 0.01 * R], [0.06 * R, 0.3 * R]], { seg: K.s(32) }), 'titanyum', { isim: s > 0 ? 'kutup bossu' : '' });
    b.position.y = y0; b.scale.y = s; g.add(b);
  }
  const rk = new THREE.Group(); rk.position.y = Ls / 2 + 0.62 * (R - tC) + 0.26 * R; g.add(rk);
  rk.add(K.mesh(somunGeo(THREE, 0.22 * R, 0.08 * R, 0.04 * R), 'paslanmaz'));
  if (K.Y) { const o = K.mesh(oHalkaGeo(THREE, 0.12 * R, 0.012 * R), 'kaucuk'); o.position.y = 0.0; rk.add(o); }
  rk.add(boru(K, [[0, 0.08 * R, 0], [0, 0.3 * R, 0], [0.1 * R, 0.45 * R, 0], [0.5 * R, 0.5 * R, 0]], 0.04 * R, 'paslanmaz'));
  /* bağlama kuşakları */
  for (const s of [-0.3, 0.3]) g.add(K.mesh(donelGeo(THREE, [[R, s * Ls - 0.04 * R], [R + 0.03 * R, s * Ls - 0.04 * R, 0.005 * R], [R + 0.03 * R, s * Ls + 0.04 * R, 0.005 * R], [R, s * Ls + 0.04 * R]], { seg: K.s(72) }), 'siyahAnot'));
  /* helyum hacmi */
  const gazMz = new THREE.MeshBasicMaterial({ color: AKIS_RENK.helyum, transparent: true, opacity: 0.2, depthWrite: false });
  const gp = kubbe(R - tC - tL - 0.005 * R, 1, false).reverse().concat(kubbe(R - tC - tL - 0.005 * R, 1, true)); gp.unshift([0.001, gp[0][1]]); gp.push([0.001, gp[gp.length - 1][1]]);
  const gaz = new THREE.Mesh(donelGeo(THREE, gp.map(([r, y]) => [r, y, -1]), { seg: K.s(48) }), gazMz); gaz.userData.akis = true; K.kesKayit(gaz); g.add(gaz);
  const ayarla = ({ p = 30e6, pMax = 30e6 } = {}) => { const o = kelepce(p / pMax, 0, 1); gazMz.opacity = 0.05 + 0.3 * o; return { oran: o }; };
  ayarla({});
  return K.bitir({ ad: 'COPV (helyum tüpü)', kaynak: 'sarım açısı Clairaut jeodezik koşulu (türetim); boyutlar ve kat kalınlıkları gösterim', olcek: D,
    baglanti: { cikis: [0.5 * R, Ls / 2 + 0.62 * (R - tC) + 0.76 * R, 0] }, ayarla, parcalar: { gaz, sarim }, ek: { sarimAcisi: alfa, r0, R } });
}

/**
 * GİMBAL MAFSALLI KÖRÜKLÜ HAT: iki boru ucu, dalgalı körük (paslanmaz), dış gimbal halkası, iki pim ve bağ kulakları.
 * secenek: cap (boru dış çapı, m; 0,08). Eksen +Y (giriş altta). ayarla({ aci (rad), t, akis 0..1, renk }) — körük
 * pim (X) ekseni çevresinde bükülür; dalgalar açıyla paylaşılır.
 */
export function kurKorukluHat(THREE, M, secenek = {}) {
  const D = secenek.cap ?? 0.08, r = D / 2, K = kurucu(THREE, M, { ...secenek, olcek: D, kesitTur: 'yarim' }), g = K.kok;
  const n = K.Y ? 12 : 8, adim = 0.12 * D, Lk = n * adim;
  const alt = new THREE.Group(), ust = new THREE.Group(); g.add(alt, ust);
  const ucBoru = (grup, s) => {
    grup.add(K.mesh(donelGeo(THREE, [[r * 0.86, 0], [r, 0, 0], [r, s * 1.2 * D, 0], [r * 0.86, s * 1.2 * D]], { seg: K.s(40) }), 'paslanmaz'));
    grup.add(K.mesh(donelGeo(THREE, [[r, s * 0.05 * D], [r * 1.12, s * 0.05 * D, 0.02 * r], [r * 1.12, s * 0.2 * D, 0.02 * r], [r, s * 0.25 * D]], { seg: K.s(40) }), 'paslanmaz'));   // kaynak boynu
    for (const z of [-1, 1]) grup.add(K.mesh(pahliKutuGeo(0.22 * D, 0.5 * D, 0.1 * D, 0.02 * D).translate(0, s * 0.15 * D, z * (r * 1.45)), 'paslanmaz'));   // bağ kulağı
  };
  ucBoru(alt, -1); ucBoru(ust, 1);
  ust.position.y = Lk; alt.position.y = 0;
  const halkalar = [];
  const dalga = donelGeo(THREE, (() => { const p = []; for (let i = 0; i <= 12; i++) { const u = i / 12; p.push([r * (1.02 + 0.16 * Math.sin(Math.PI * u)), u * adim, -1]); } for (let i = 12; i >= 0; i--) { const u = i / 12; p.push([r * (0.96 + 0.16 * Math.sin(Math.PI * u)), u * adim, -1]); } p[0][2] = 0; p[12][2] = 0; p[13][2] = 0; p[25][2] = 0; return p; })(), { seg: K.s(40) });
  for (let i = 0; i < n; i++) {
    const h = K.mesh(dalga, 'paslanmaz'); g.add(h); halkalar.push(h);
    /* örgülü kılıf: her dalganın tepesinde ince örgü halkası (bükülmede dalgayla birlikte hareket eder) */
    if (K.Y) { const og = K.mesh(oHalkaGeo(THREE, r * 1.2, 0.022 * r), 'inconel', { isim: 'örgü halkası' }); og.position.y = adim * 0.5; h.add(og); }
  }
  /* bağlantı halkaları: körük uçlarını boru gövdesine saran sıkıştırma bantları + kaynak dikişleri */
  if (K.Y) for (const [yy, s1] of [[0, -1], [Lk, 1]]) { for (const [grup, yl] of [[yy === 0 ? alt : ust, s1 * 0.02 * D]]) { grup.add(K.mesh(donelGeo(THREE, [[r * 1.12, yl - 0.04 * D], [r * 1.3, yl - 0.04 * D, 0.01 * D], [r * 1.3, yl + 0.04 * D, 0.01 * D], [r * 1.12, yl + 0.04 * D]], { seg: 40 }), 'satenPaslanmaz', { isim: 'bağlantı halkası' })); grup.add(kaynakliEk(K, [0, s1 * 0.0, 0], [0, 1, 0], r * 1.0)); } }
  /* dış gimbal halkası + pimler (X ekseni, körük ortasında) */
  const hk = K.mesh(donelGeo(THREE, [[r * 1.3, -0.12 * D], [r * 1.45, -0.12 * D, 0.01 * D], [r * 1.45, 0.12 * D, 0.01 * D], [r * 1.3, 0.12 * D]], { seg: K.s(48) }), 'paslanmaz', { isim: 'gimbal halkası' }); g.add(hk);
  const pimler = []; for (const z of [-1, 1]) { const p = K.mesh(cylGeoY(0.06 * D, 0.06 * D, 0.2 * D, 12).rotateX(Math.PI / 2), 'siyahAnot'); p.position.z = z * r * 1.45; g.add(p); pimler.push(p); }
  const ak = akisCizgisi(K, [[0, -1.2 * D, -0.3 * r], [0, Lk / 2, -0.3 * r], [0, Lk + 1.2 * D, -0.3 * r]], { n: K.Y ? 30 : 16, renk: secenek.renk ?? AKIS_RENK.lox, kalin: 0.04 * r, uzun: 0.25 * r }); g.add(ak);
  const ayarla = ({ aci = 0, t = 0, akis = 1 } = {}) => {
    /* halka ve pim körük ortasında; alt ve üst yarı ±aci/2 */
    const yc = Lk / 2;
    hk.position.y = yc; for (const p of pimler) p.position.y = yc;
    const poz = (yy, a) => { const v = new THREE.Vector3(0, yy - yc, 0).applyAxisAngle(new THREE.Vector3(1, 0, 0), a); v.y += yc; return v; };
    alt.position.copy(poz(0, -aci / 2)); alt.rotation.x = -aci / 2;
    ust.position.copy(poz(Lk, aci / 2)); ust.rotation.x = aci / 2;
    halkalar.forEach((h, i) => { const a = (-0.5 + (i + 0.5) / n) * aci; h.position.copy(poz(i * adim, a)); h.rotation.x = a; });
    ak.visible = Math.abs(aci) < 0.01; ak.userData.ayarla({ t, hiz: 0.6 * D / 0.08 * 0.2, yogun: akis });
    hk.rotation.x = 0;
    return {};
  };
  ayarla({});
  return K.bitir({ ad: 'Gimbal mafsallı körüklü hat', kaynak: 'gösterim (gimbal mafsallı metal körük — motor gimbal hareketini besleme hattında karşılar)', olcek: D,
    baglanti: { giris: [0, -1.2 * D, 0], cikis: [0, Lk + 1.2 * D, 0] }, ayarla, parcalar: { halkalar, alt, ust } });
}

/**
 * HAT FİLTRESİ: iki flanşlı gövde, katlı (pileli) elek kartuşu, kartuş tutucu; akış dıştan içe. Eksen +X.
 * secenek: cap (boru çapı, m; 0,05). ayarla({ t, akis }).
 */
export function kurFiltre(THREE, M, secenek = {}) {
  const D = secenek.cap ?? 0.05, r = D / 2, K = kurucu(THREE, M, { ...secenek, olcek: D, kesitTur: 'yarim' }), g = K.kok;
  const ic = new THREE.Group(); ic.rotation.z = -Math.PI / 2; g.add(ic);
  const R = 1.5 * D, L = 3.2 * D;
  ic.add(K.mesh(donelGeo(THREE, [[r * 0.86, -L / 2 - 0.6 * D], [r * 1.1, -L / 2 - 0.6 * D, 0.01 * D], [r * 1.1, -L / 2 - 0.2 * D, 0], [R + 0.08 * D, -L / 2, 0.08 * D], [R + 0.08 * D, L / 2, 0.08 * D], [r * 1.1, L / 2 + 0.2 * D, 0], [r * 1.1, L / 2 + 0.6 * D, 0.01 * D], [r * 0.86, L / 2 + 0.6 * D], [r * 0.86, L / 2 + 0.25 * D, 0], [R, L / 2 - 0.08 * D, 0.06 * D], [R, -L / 2 + 0.08 * D, 0.06 * D], [r * 0.86, -L / 2 - 0.25 * D, 0]], { seg: K.s(48) }), 'paslanmaz', { isim: 'filtre gövdesi' }));
  const fl = (y, s) => ic.add(K.mesh(donelGeo(THREE, [[r * 0.86, y], [r * 2.2, y, 0.01 * D], [r * 2.2, y + s * 0.15 * D, 0.01 * D], [r * 0.86, y + s * 0.15 * D]], { seg: K.s(48) }), 'paslanmaz'));
  fl(-L / 2 - 0.6 * D, 1); fl(L / 2 + 0.6 * D, -1);
  /* gövde ayrıntıları: flanşlarda 6'şar saplama başı, Δp (fark basınç) portu ve drenaj tapası, kartuş kapağı kilit teli */
  if (K.Y) {
    for (const [y, s] of [[-L / 2 - 0.6 * D, 1], [L / 2 + 0.6 * D, -1]]) { const cv = civatalar(K, daireKonum(r * 1.75, 6, y + s * 0.15 * D, { yon: s }), 0.12 * D, 'paslanmaz', { tur: 'altigen', uc: 0 }); if (cv) ic.add(cv); }
    const dp = anRakor(K, 0.1 * D, { uzun: 4 }); yonlendir(THREE, dp, [R * 0.7, 0.0, 0], [1, 0, 0]); dp.position.set(R * 0.7, L / 2 - 0.1 * D, 0); ic.add(dp);
    const tp = K.mesh(somunGeo(THREE, 0.5 * D, 0.2 * D, 0), 'paslanmaz', { isim: 'drenaj tapası' }); tp.rotation.z = Math.PI / 2; tp.position.set(R + 0.08 * D, -L / 2 + 0.3 * D, 0); ic.add(tp);
  }
  /* kartuş: pileler (örnekli ince levhalar) + uç kapakları + delikli iç tüp */
  const nP = K.Y ? 64 : 36, rI = 0.55 * R, rO = 0.88 * R, pl = K.ornekli(new THREE.BoxGeometry(0.012 * D, L * 0.78, rO - rI).translate(0, 0, (rI + rO) / 2), 'kelF', nP), m4 = new THREE.Matrix4();
  for (let i = 0; i < nP; i++) { m4.makeRotationY(i / nP * TAM); pl.setMatrixAt(i, m4); } ic.add(pl);
  for (const s of [-1, 1]) ic.add(K.mesh(donelGeo(THREE, [[rI * 0.9, s * L * 0.39], [rO * 1.02, s * L * 0.39, 0.01 * D], [rO * 1.02, s * L * 0.43, 0.01 * D], [rI * 0.9, s * L * 0.43]], { seg: K.s(48) }), 'paslanmaz'));
  ic.add(K.mesh(donelGeo(THREE, [[rI * 0.82, -L * 0.39], [rI * 0.9, -L * 0.39], [rI * 0.9, L * 0.39, 0], [rI * 0.82, L * 0.39]], { seg: K.s(32) }), 'paslanmaz'));
  const ak = [];
  for (const z of [-0.6, 0.6]) {
    const p = [[-L / 2 - 1.0 * D, 0, z * r * 0.3], [-L / 2, 0, z * r * 0.3], [-L * 0.3, z * 0.95 * R, -0.3 * R], [L * 0.1, z * 0.7 * R, -0.3 * R], [L * 0.3, z * 0.3 * R, -0.2 * R], [L / 2, 0, -0.1 * r], [L / 2 + 1.0 * D, 0, -0.1 * r]];
    const c = akisCizgisi(K, p, { n: K.Y ? 30 : 16, renk: secenek.renk ?? AKIS_RENK.rp1, kalin: 0.05 * r, uzun: 0.3 * r }); g.add(c); ak.push(c);
  }
  const ayarla = ({ t = 0, akis = 1 } = {}) => { for (const c of ak) c.userData.ayarla({ t, hiz: 0.15 * D / 0.05, yogun: akis }); return {}; };
  ayarla({ t: 0.4 });
  return K.bitir({ ad: 'Hat filtresi', kaynak: 'gösterim (pileli elek kartuşlu hat filtresi)', olcek: D, baglanti: { giris: [-L / 2 - 0.6 * D, 0, 0], cikis: [L / 2 + 0.6 * D, 0, 0] }, ayarla, parcalar: { kartus: pl } });
}

/**
 * TÜRBİNLİ DEBİMETRE: boru gövde, akış düzeltici kanatlar, dönen rotor (6 kanat), manyetik algılayıcı + konnektör.
 * Eksen +X. secenek: cap (m; 0,04). ayarla({ t, oran 0..1 (debi / anma) }) — rotor açısı ∝ ∫debi (gösterim: oran·t).
 */
export function kurDebimetre(THREE, M, secenek = {}) {
  const D = secenek.cap ?? 0.04, r = D / 2, K = kurucu(THREE, M, { ...secenek, olcek: D, kesitTur: 'yarim' }), g = K.kok;
  const ic = new THREE.Group(); ic.rotation.z = -Math.PI / 2; g.add(ic);
  const L = 3 * D;
  ic.add(K.mesh(donelGeo(THREE, [[r, -L / 2], [r * 1.3, -L / 2, 0.01 * D], [r * 1.3, L / 2, 0.01 * D], [r, L / 2]], { seg: K.s(48) }), 'paslanmaz', { isim: 'debimetre gövdesi' }));
  for (const s of [-1, 1]) ic.add(K.mesh(somunGeo(THREE, 1.9 * r * 1.3, 0.3 * D, r * 1.25).translate(0, s > 0 ? L / 2 - 0.3 * D : -L / 2, 0), 'paslanmaz'));
  for (let i = 0; i < 4; i++) { const k = K.mesh(new THREE.BoxGeometry(0.03 * D, 0.5 * D, r).translate(0, -0.7 * D, r / 2), 'paslanmaz'); k.rotation.y = i / 4 * TAM; ic.add(k); }
  const rotor = new THREE.Group(); ic.add(rotor);
  rotor.add(K.mesh(donelGeo(THREE, [[0, -0.35 * D], [0.18 * r, -0.3 * D, 0.03 * r], [0.22 * r, 0.25 * D, 0.03 * r], [0, 0.35 * D]], { seg: K.s(24) }), 'paslanmaz', { kes: false }));
  for (let i = 0; i < 6; i++) { const k = K.mesh(new THREE.BoxGeometry(0.03 * D, 0.32 * D, 0.76 * r).translate(0, 0, 0.5 * r), 'paslanmaz', { kes: false }); k.rotation.y = i / 6 * TAM; k.rotateOnAxis(new THREE.Vector3(0, 0, 1), 0.5); rotor.add(k); }
  const kn = konnektor(K, { r: 0.18 * r }); kn.position.set(0, 1.3 * r, 0); g.add(kn);   // manyetik algılayıcı
  const ak = akisCizgisi(K, [[-L / 2 - 0.5 * D, 0.5 * r, -0.4 * r], [L / 2 + 0.5 * D, 0.5 * r, -0.4 * r]], { n: 16, renk: secenek.renk ?? AKIS_RENK.lox, kalin: 0.05 * r, uzun: 0.3 * r }); g.add(ak);
  const ayarla = ({ t = 0, oran = 1 } = {}) => { rotor.rotation.y = 9 * oran * t; ak.userData.ayarla({ t, hiz: 0.25 * D / 0.04 * oran, yogun: oran > 0.02 ? 1 : 0 }); return {}; };
  ayarla({});
  return K.bitir({ ad: 'Türbinli debimetre', kaynak: 'gösterim (türbinli debimetre: rotor devri hacimsel debiyle orantılı)', olcek: D, baglanti: { giris: [-L / 2, 0, 0], cikis: [L / 2, 0, 0] }, ayarla, parcalar: { rotor } });
}
void cubuk; void yanRakor;
