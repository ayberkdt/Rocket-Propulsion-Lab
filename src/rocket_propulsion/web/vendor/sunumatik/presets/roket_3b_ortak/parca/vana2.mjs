/* vana2.mjs — solenoid (popet) vana, piro vana (normalde kapalı, makaslamalı), patlama diski (2026-12-04).
 * Yerel çerçeve vana.mjs ile aynı: akış X, eyleyici +Y, izleyici +Z; kesit 'yarim' (+Z yarısı kalkar).
 * Gövde blokları kapalı katıdır; iç kanallar BOŞLUK (temel.mjs: içe dönük kapalı katı) ile kesitte açılır.
 * Oranlar GÖSTERİM: belirli bir üreticinin çizimi değildir. Piro vanada makaslanan "ana metal" tüp kapağı ve
 * akış delikli piston (ram) kavramı genel NC piro vana yapısıdır; NASA Standart Başlatıcı (NSI) adı genel kullanım. */
import { kurucu, donelGeo, kaynakGeo, pahliKutuGeo, cylGeoY, civatalar, daireKonum, somunGeo, konnektor, akisCizgisi, oHalkaGeo, AKIS_RENK, kelepce, yumusak, TAM, yayGeo, eksenX, yanRakor, birlestir, anRakor, kaynakliEk, emniyetTeliDizisi, yonlendir } from './temel.mjs';

/**
 * SOLENOİD VANA (normalde kapalı, doğrudan etkili popet). secenek: cap (port çapı D), akiskan. ayarla({ acik 0..1, t, enerji }).
 * Bobin enerjilenince manyetik kuvvet dalgıcı (armatür) kutup parçasına çeker; yay geri kapatır. Giriş basıncı popetin
 * üstüne basar (basınçla kapanma desteği).
 */
export function kurSolenoidVana(THREE, M, secenek = {}) {
  const D = secenek.cap ?? 0.02, K = kurucu(THREE, M, { ...secenek, olcek: D, kesitTur: 'yarim' }), g = K.kok;
  const W = 2.6 * D, H = 1.8 * D, Z = 1.9 * D, yU = H / 2;
  g.add(K.mesh(pahliKutuGeo(W, H, Z, 0.08 * D), 'paslanmaz', { isim: 'gövde' }));
  /* iç kanallar (bitişik boşluklar): giriş deliği → üst oda → yuva deliği → alt oda → çıkış deliği */
  const gx = (r, h, seg = 32) => cylGeoY(r, r, h, K.s(seg));
  const b1 = gx(0.26 * D, W / 2 - 0.52 * D); eksenX(b1); b1.translate(-(W / 2 + 0.52 * D) / 2, 0.38 * D, 0); g.add(K.bosluk(b1));
  const oda = gx(0.55 * D, yU - 0.06 * D); oda.translate(0, 0.06 * D + (yU - 0.06 * D) / 2, 0); g.add(K.bosluk(oda));
  const del = gx(0.15 * D, 0.32 * D); del.translate(0, -0.1 * D, 0); g.add(K.bosluk(del));
  const ao = gx(0.42 * D, 0.42 * D); ao.translate(0, -0.47 * D, 0); g.add(K.bosluk(ao));
  const b2 = gx(0.26 * D, W / 2 - 0.4 * D); eksenX(b2); b2.translate((W / 2 + 0.4 * D) / 2, -0.47 * D, 0); g.add(K.bosluk(b2));
  g.add(yanRakor(K, D, -1, 0.38 * D)); g.children.at(-1).position.x = -W / 2;
  g.add(yanRakor(K, D, 1, -0.47 * D)); g.children.at(-1).position.x = W / 2;
  /* yuva dudağı */
  const dud = K.mesh(donelGeo(THREE, [[0.15 * D, 0.06 * D], [0.28 * D, 0.06 * D, 0], [0.24 * D, 0.13 * D, 0.01 * D], [0.15 * D, 0.13 * D]], { seg: K.s(40) }), 'paslanmaz'); g.add(dud);
  /* operatör: kılavuz tüp, kutup parçası, bobin gövdesi, sargı, somun, konnektör */
  const yT = yU, ust = yT + 3.0 * D;
  g.add(K.mesh(donelGeo(THREE, [[0.4 * D, yT], [0.72 * D, yT, 0], [0.72 * D, yT + 0.22 * D, 0.02 * D], [0.46 * D, yT + 0.26 * D, 0], [0.46 * D, ust, 0.02 * D], [0.4 * D, ust]], { seg: K.s(48) }), 'paslanmaz'));
  const fv = civatalar(K, daireKonum(0.62 * D, 4, yT + 0.22 * D, { faz: Math.PI / 4 }), 0.1 * D, 'paslanmaz', { tur: 'altigen', uc: 0.2 }); if (fv) g.add(fv);
  const kutup = K.mesh(donelGeo(THREE, [[0, yT + 1.75 * D], [0.395 * D, yT + 1.75 * D, 0.01 * D], [0.395 * D, ust, 0], [0, ust]], { seg: K.s(32) }), 'titanyum', { isim: 'kutup parçası' });
  g.add(kutup);
  const bobKasa = K.mesh(donelGeo(THREE, [[0.47 * D, yT + 0.45 * D], [1.08 * D, yT + 0.45 * D, 0.03 * D], [1.08 * D, ust - 0.15 * D, 0.03 * D], [0.47 * D, ust - 0.15 * D], [0.47 * D, ust - 0.3 * D, 0], [0.98 * D, ust - 0.3 * D, 0], [0.98 * D, yT + 0.6 * D, 0], [0.47 * D, yT + 0.6 * D, 0]], { seg: K.s(48) }), 'siyahAnot', { isim: 'bobin gövdesi' });
  g.add(bobKasa);
  /* sargı: katmanlı bakır tel görünümü (ince dalgalı profil) */
  const sp = [[0.5 * D, yT + 0.62 * D]]; for (let i = 0; i <= 14; i++) sp.push([0.95 * D + (i % 2 ? 0.012 * D : -0.004 * D), yT + 0.62 * D + i * (ust - 0.32 * D - yT - 0.62 * D) / 14, -1]); sp.push([0.5 * D, ust - 0.32 * D]);
  const sargi = K.mesh(donelGeo(THREE, sp, { seg: K.s(64) }), 'bakirTel', { isim: 'sargı' }); g.add(sargi);
  const som = K.mesh(somunGeo(THREE, 0.8 * D, 0.22 * D, 0.2 * D), 'paslanmaz'); som.position.y = ust - 0.15 * D; g.add(som);
  /* makara (bobbin) flanşları ve reçine dolgu: sargı iki kaygan flanş arasında; akı dönüş halkası (alt) ve çerçeve (üst) */
  for (const y of [yT + 0.60 * D, ust - 0.34 * D]) g.add(K.mesh(donelGeo(THREE, [[0.48 * D, y], [0.99 * D, y, 0.01 * D], [0.99 * D, y + 0.03 * D, 0.01 * D], [0.48 * D, y + 0.03 * D]], { seg: K.s(48) }), 'kaucuk', { isim: 'makara flanşı' }));
  g.add(K.mesh(donelGeo(THREE, [[0.99 * D, yT + 0.63 * D], [1.04 * D, yT + 0.63 * D, 0], [1.04 * D, ust - 0.34 * D, 0], [0.99 * D, ust - 0.34 * D]], { seg: K.s(48) }), 'kopuk', { isim: 'reçine dolgu' }));
  /* Gölge halkası YOK: bakır kısa devre halkası yalnız AC solenoidlerde sıfır geçişindeki titreşimi keser; uzay aracı vanaları DC
     (28 V hat) ile sürülür. Manuel ezme düğmesi de yok (endüstriyel vana ayrıntısı): kılavuz tüpün ucu kaynaklı bir kapakla kapanır,
     sızdırmazlık conta değil kaynakla sağlanır (uçuş vanalarında olağan; genel bilgi). */
  g.add(K.mesh(donelGeo(THREE, [[0, ust], [0.46 * D, ust, 0.02 * D], [0.46 * D, ust + 0.08 * D, 0.03 * D], [0.3 * D, ust + 0.16 * D, 0.08 * D], [0, ust + 0.18 * D]], { seg: K.s(40) }), 'paslanmaz', { isim: 'kaynaklı uç kapak' }));
  g.add(K.mesh(kaynakGeo(THREE, 0.46 * D, 0.018 * D, { seg: K.Y ? 64 : 24, dalga: 40 }).translate(0, ust + 0.005 * D, 0), 'paslanmaz', { golge: false, isim: 'uç kapak kaynağı' }));
  /* bağlama ayağı: gövde altında, iki cıvata (yapıya montaj) */
  g.add(K.mesh(pahliKutuGeo(W + 0.7 * D, 0.2 * D, 1.1 * D, 0.04 * D).translate(0, -H / 2 - 0.1 * D, 0), 'paslanmaz', { isim: 'bağlama ayağı' }));
  { const ay = civatalar(K, [-1, 1].map(sx => ({ p: [sx * (W / 2 + 0.2 * D), -H / 2, 0], n: [0, 1, 0] })), 0.09 * D, 'paslanmaz'); if (ay) g.add(ay); }
  const kon = konnektor(K, { r: 0.18 * D, kablo: [[0, 0.68 * D, 0], [0, 1.0 * D, 0], [0.2 * D, 1.3 * D, 0], [0.9 * D, 1.4 * D, 0]] });
  kon.rotation.z = -Math.PI / 2; kon.position.set(1.08 * D, yT + 1.6 * D, 0); g.add(kon);
  /* dalgıç (armatür) + popet contası + yay */
  const dal = new THREE.Group(); g.add(dal);
  dal.add(K.mesh(donelGeo(THREE, [[0, 0], [0.3 * D, 0, 0.01 * D], [0.37 * D, 0.08 * D, 0], [0.37 * D, 1.5 * D, 0.02 * D], [0.18 * D, 1.5 * D, 0], [0.18 * D, 1.42 * D, 0], [0, 1.42 * D]], { seg: K.s(40) }), 'titanyum', { kes: false, isim: 'dalgıç' }));
  const pc = K.mesh(cylGeoY(0.24 * D, 0.24 * D, 0.06 * D, K.s(32)), 'kaucuk', { kes: false }); pc.position.y = 0.0; dal.add(pc);
  /* pilot pimi: armatürün alt ucundaki konik uç; ana yuvanın içindeki küçük pilot deliğini kapatır (pilot kademe) */
  dal.add(K.mesh(donelGeo(THREE, [[0, -0.10 * D], [0.05 * D, -0.06 * D, 0], [0.09 * D, 0.0, 0], [0, 0.0]], { seg: K.s(20) }), 'siyahAnot', { kes: false, isim: 'pilot pimi' }));
  const yay = K.mesh(yayGeo(THREE, { R: 0.13 * D, tel: 0.035 * D, tur: 7, boy: 0.42 * D }), 'paslanmaz', { kes: false }); g.add(yay);
  const akis = new THREE.Group(); g.add(akis);
  const ak = [akisCizgisi(K, [[-W / 2 - D, 0.38 * D, 0], [-0.8 * D, 0.38 * D, 0], [-0.35 * D, 0.3 * D, 0], [-0.1 * D, 0.12 * D, 0], [0, -0.1 * D, 0], [0.05 * D, -0.42 * D, 0], [0.5 * D, -0.47 * D, 0], [W / 2 + D, -0.47 * D, 0]], { n: 34, renk: AKIS_RENK[secenek.akiskan ?? 'helyum'], kalin: 0.05 * D, uzun: 0.3 * D })];
  ak.forEach(c => akis.add(c));
  const strok = 0.16 * D, y0 = 0.135 * D;
  const ayarla = ({ acik = 1, t = 0, akis: aa = true } = {}) => {
    const k = kelepce(acik, 0, 1); dal.position.y = y0 + strok * k;
    const yb = y0 + 1.42 * D + strok * k; yay.position.y = yb; yay.geometry.userData.boyAyarla(yT + 1.75 * D - yb + 0.0);
    /* sargı ısınmaz; enerji göstergesi yok — kuvvet görünür hareketle anlatılır */
    akis.visible = aa; ak.forEach(c => c.userData.ayarla({ t, hiz: 9 * D * k, yogun: k > 0.05 ? 1 : 0 }));
    return { strokMm: strok * k * 1e3 };
  };
  ayarla({ acik: 0 });
  return K.bitir({ ad: 'Solenoid vana (popet)', kaynak: 'gösterim (doğrudan etkili NC solenoid popet yapısı)', olcek: D,
    baglanti: { giris: [-W / 2 - D, 0.38 * D, 0], cikis: [W / 2 + D, -0.47 * D, 0], elektrik: [1.08 * D, yT + 1.6 * D, 0] }, ayarla, parcalar: { dalgic: dal, yay, sargi, akis } });
}

/**
 * PİRO VANA (normalde kapalı). secenek: cap (tüp iç çapı D). ayarla({ ates: s (ateşlemeden beri geçen süre; < 0 kurulu), t }).
 * Başlatıcı (NSI sınıfı) gaz üretir → piston (ram) aşağı iner, ana metal tüpün kapalı makas kesitini koparıp cebe iter;
 * pistonun yan deliği tüp eksenine oturur ve akış açılır. Tek kullanımlık, geri kapanmaz.
 */
export function kurPiroVana(THREE, M, secenek = {}) {
  const D = secenek.cap ?? 0.012, K = kurucu(THREE, M, { ...secenek, olcek: D, kesitTur: 'yarim' }), g = K.kok;
  const W = 3.4 * D, rR = 0.5 * D, rT = 0.52 * D, rb = 0.3 * D;
  /* GÖVDE (çubuktan işlenmiş, tek parça): akış ekseninde silindirik göbek, altta makas kapağının düştüğü cep boğazı, üstte piston
     strokunu ve başlatıcıları taşıyan blok, en altta iki cıvatalı bağlama ayağı. Piston kurulu konumda üst yüzü 2,55 D'dedir; delik
     2,72 D'ye kadar sürer, üstünde başlatıcıların gazını toplayan kanal vardır (önceki düz kutuda delik 1,4 D'de bitiyor, piston
     gövdeden başlatıcının içine taşıyordu). Oranlar GÖSTERİM. */
  const yTop = 3.1 * D, yCep = -1.62 * D, yDel = 2.72 * D;
  g.add(K.mesh(donelGeo(THREE, [[0, -W / 2], [1.02 * D, -W / 2, 0.06 * D], [1.02 * D, W / 2, 0.06 * D], [0, W / 2]], { seg: K.s(48), eksen: 'x' }), 'paslanmaz', { isim: 'gövde' }));
  g.add(K.mesh(donelGeo(THREE, [[0, yCep], [0.82 * D, yCep, 0.05 * D], [0.82 * D, 0], [0, 0]], { seg: K.s(40) }), 'paslanmaz', { isim: 'cep boğazı' }));
  g.add(K.mesh(pahliKutuGeo(2.9 * D, yTop - 0.15 * D, 1.75 * D, 0.12 * D).translate(0, (yTop + 0.15 * D) / 2, 0), 'paslanmaz', { isim: 'başlatıcı bloğu' }));
  g.add(K.mesh(pahliKutuGeo(3.2 * D, 0.28 * D, 2.0 * D, 0.06 * D).translate(0, yCep - 0.14 * D, 0), 'paslanmaz', { isim: 'bağlama ayağı' }));
  { const ay = civatalar(K, [-1, 1].flatMap(sx => [-1, 1].map(sz => ({ p: [sx * 1.25 * D, yCep, sz * 0.72 * D], n: [0, 1, 0] }))), 0.12 * D, 'paslanmaz'); if (ay) g.add(ay); }
  /* boşluklar: piston deliği (Y, cepten gaz odasına), gaz toplama kanalı (iki başlatıcı ucundan deliğe; delikle örtüşmesin diye iki parça), iki tüp yuvası (X) */
  const pd = cylGeoY(rR * 1.01, rR * 1.01, yDel - (yCep + 0.12 * D), K.s(36)); pd.translate(0, (yDel + yCep + 0.12 * D) / 2, 0); g.add(K.bosluk(pd));
  for (const sx of [-1, 1]) { const kn = cylGeoY(0.11 * D, 0.11 * D, 0.75 * D - rR * 1.01, K.s(16)); eksenX(kn); kn.translate(sx * (0.75 * D + rR * 1.01) / 2, 2.62 * D, 0); g.add(K.bosluk(kn)); }
  for (const s of [-1, 1]) { const tb = cylGeoY(rT * 1.01, rT * 1.01, W / 2 - rR * 1.01, K.s(32)); eksenX(tb); tb.translate(s * (W / 2 + rR * 1.01) / 2, 0, 0); g.add(K.bosluk(tb)); }
  /* ana metal tüp: giriş ve çıkış kolları (tek parça; ortadaki makas kesiti ayrı parça olarak kopar) */
  for (const s of [-1, 1]) {
    g.add(K.mesh(donelGeo(THREE, [[rb, s * 0.52 * D], [rT, s * 0.52 * D, 0], [rT, s * 3.6 * D], [rb, s * 3.6 * D]], { seg: K.s(32), eksen: 'x' }), 'inconel'));
    const kd = K.mesh(donelGeo(THREE, [[rT * 0.98, s * W / 2], [rT * 1.3, s * W / 2, 0.02 * D], [rT * 1.3, s * (W / 2 + 0.12 * D)], [rT * 0.98, s * (W / 2 + 0.25 * D)]], { seg: K.s(32), eksen: 'x' }), 'inconel'); g.add(kd);
  }
  const makas = new THREE.Group(); g.add(makas);
  makas.add(K.mesh(donelGeo(THREE, [[0, -0.5 * D], [rT, -0.5 * D, 0.02 * D], [rT, 0.5 * D, 0.02 * D], [0, 0.5 * D]], { seg: K.s(32), eksen: 'x' }), 'inconel', { kes: false, isim: 'makas kesiti' }));
  /* piston: yan akış delikli (kesitte görünür boşluk değil: delik ayrı içe dönük silindir), iki O-halka */
  const ram = new THREE.Group(); g.add(ram);
  ram.add(K.mesh(donelGeo(THREE, [[0, 0], [rR * 0.98, 0, 0.02 * D], [rR * 0.98, 2.0 * D, 0.03 * D], [0, 2.0 * D]], { seg: K.s(36) }), 'paslanmaz', { isim: 'piston' }));
  const rd = cylGeoY(rb, rb, 2 * rR * 0.99, K.s(24)); eksenX(rd); rd.translate(0, 0.5 * D, 0); ram.add(K.bosluk(rd));
  for (const y of [1.3, 1.6]) { const o = K.mesh(oHalkaGeo(THREE, rR * 0.97, 0.05 * D), 'kaucuk'); o.position.y = y * D; ram.add(o); }
  /* ÇİFT BAŞLATICI (yedekli): iki NSI sınıfı başlatıcı yan yana; biri ateşlemezse öteki pistonu tek başına sürer (uçuş piro
     vanalarında olağan yedeklilik; genel bilgi). Her biri: dişli gövde + altıgen + konnektör + cam-metal başlık + iki iğne. */
  const basKur = (sx) => {
    const b = new THREE.Group(); b.position.set(sx * 0.7 * D, yTop, 0); g.add(b);
    b.add(K.mesh(donelGeo(THREE, [[0, -0.4 * D], [0.42 * D, -0.4 * D, 0], [0.42 * D, 0, 0], [0.62 * D, 0, 0], [0.62 * D, 0.1 * D, 0], [0.42 * D, 0.1 * D, 0], [0.42 * D, 0.95 * D, 0.03 * D], [0, 0.95 * D]], { seg: K.s(36) }), 'piroSari', { isim: 'başlatıcı' }));
    const hx = K.mesh(somunGeo(THREE, 1.1 * D, 0.3 * D, 0.4 * D), 'piroSari'); hx.position.y = 0.1 * D; b.add(hx);
    const kon = konnektor(K, { r: 0.28 * D, kablo: [[0, 1.0 * D, 0], [0, 1.6 * D, 0], [sx * 0.5 * D, 2.2 * D, 0], [sx * 1.6 * D, 2.4 * D, 0]] }); kon.position.y = 0.95 * D; b.add(kon);
    b.add(K.mesh(donelGeo(THREE, [[0.05 * D, 0.55 * D], [0.34 * D, 0.55 * D, 0], [0.34 * D, 0.7 * D, 0], [0.05 * D, 0.7 * D]], { seg: K.s(32) }), 'seramik', { isim: 'cam-metal başlık' }));
    if (K.Y) for (const px of [-1, 1]) { const ig = K.mesh(cylGeoY(0.025 * D, 0.025 * D, 0.55 * D, 8), 'bakirTel', { isim: 'iğne' }); ig.position.set(px * 0.12 * D, 0.97 * D, 0); b.add(ig); }
    return b;
  };
  const bas = basKur(-1), bas2 = basKur(1);
  /* makas çentikleri: kapağın iki ucunda tüp duvarı inceltilmiş V oluk; piston bu iki kesitten koparır */
  for (const sx of [-1, 1]) { const ct = K.mesh(new THREE.TorusGeometry(rT, 0.035 * D, 8, K.s(32)), 'karanlik', { isim: 'makas çentiği' }); ct.rotation.y = Math.PI / 2; ct.position.x = sx * 0.51 * D; g.add(ct); }
  /* piston kesici kenarı (sertleştirilmiş halka) ve tüp uçlarında küt kaynak halkaları */
  ram.add(K.mesh(donelGeo(THREE, [[rR * 0.5, -0.05 * D], [rR * 0.98, 0.0, 0], [rR * 0.98, 0.08 * D, 0], [rR * 0.5, 0.08 * D]], { seg: K.s(36) }), 'parlakInconel', { isim: 'kesici kenar' }));
  for (const sg of [-1, 1]) g.add(kaynakliEk(K, [sg * 3.6 * D, 0, 0], [1, 0, 0], rT));
  const flasK = new THREE.Mesh(new THREE.SphereGeometry(0.42 * D, 20, 14), K.m('alev', false)); flasK.position.y = 2.62 * D; g.add(flasK);
  const isik = new THREE.PointLight(0xffb070, 0, 6 * D, 2); isik.position.copy(flasK.position); isik.userData.source = 'piro başlatıcı yanma gazı ışıması'; g.add(isik);
  const akis = new THREE.Group(); g.add(akis);
  const ak = akisCizgisi(K, [[-3.6 * D, 0, 0], [0, 0, 0], [3.6 * D, 0, 0]], { n: 30, renk: AKIS_RENK[secenek.akiskan ?? 'rp1'], kalin: 0.06 * D, uzun: 0.4 * D }); akis.add(ak);
  const yUst = 0.55 * D, yAlt = -0.5 * D;     // piston alt yüzü: kurulu / atılmış (yan delik y = 0'a oturur)
  const ayarla = ({ ates = -1, t = 0, akis: aa = true } = {}) => {
    const k = ates < 0 ? 0 : yumusak(0.02, 0.35, ates);        // görsel olarak yavaşlatılmış strok (gerçekte ms mertebesi)
    ram.position.y = yUst + (yAlt - yUst) * k;
    const kop = ates < 0 ? 0 : yumusak(0.08, 0.4, ates);
    makas.position.y = -kop * 1.0 * D; makas.rotation.z = kop * 0.18;
    const fl = ates < 0 ? 0 : Math.exp(-Math.max(0, ates - 0.03) / 0.12) * yumusak(0, 0.03, ates);
    flasK.visible = fl > 0.01; flasK.scale.setScalar(0.6 + 0.6 * fl); flasK.material.color.setRGB(3.2 * fl, 1.9 * fl, 0.8 * fl); isik.intensity = 3 * fl;
    const acik = yumusak(0.25, 0.4, ates < 0 ? 0 : ates);
    akis.visible = aa; ak.userData.ayarla({ t, hiz: 10 * D * acik, yogun: acik > 0.05 ? 1 : 0 });
    return { strok: k, acik };
  };
  ayarla({ ates: -1 });
  return K.bitir({ ad: 'Piro vana (normalde kapalı)', kaynak: 'gösterim (makaslanan ana metal kapaklı NC piro vana kavramı)', olcek: D,
    baglanti: { giris: [-3.6 * D, 0, 0], cikis: [3.6 * D, 0, 0], elektrik: [-0.7 * D, yTop + 0.95 * D, 0], elektrik2: [0.7 * D, yTop + 0.95 * D, 0] }, ayarla, parcalar: { piston: ram, makas, baslatici: bas, baslatici2: bas2, akis } });
}

/**
 * PATLAMA DİSKİ (ileri etkili, çapraz çentikli kubbe) + tutucu flanşlar. Eksen +Y (basınç alttan).
 * secenek: cap (delik çapı D). ayarla({ oran: p/p_patlama, patladi: 0..1 }) — oran 1'e yaklaştıkça kubbe şişer
 * (gösterim), patladi > 0'da dört yaprak çentik çizgilerinden açılır.
 */
export function kurPatlamaDiski(THREE, M, secenek = {}) {
  const D = secenek.cap ?? 0.03, K = kurucu(THREE, M, { ...secenek, olcek: D, kesitTur: 'ceyrek' }), g = K.kok, a = D / 2;
  for (const s of [-1, 1]) {
    const p = [[a, s * 0.0], [1.15 * D, s * 0.0, 0.01 * D], [1.15 * D, s * 0.22 * D, 0.01 * D], [0.62 * D, s * 0.24 * D, 0.03 * D], [0.55 * D, s * 0.5 * D, 0.04 * D], [0.55 * D, s * 1.1 * D, 0], [a, s * 1.1 * D]];
    g.add(K.mesh(donelGeo(THREE, p, { seg: K.s(64) }), 'paslanmaz', { isim: s > 0 ? 'çıkış tutucusu' : 'giriş tutucusu' }));
  }
  const cv = civatalar(K, daireKonum(0.93 * D, 6, 0.22 * D, { faz: Math.PI / 6 }), 0.1 * D, 'paslanmaz', { uc: 3.0 }); if (cv) g.add(cv);
  const halka = K.mesh(donelGeo(THREE, [[a * 0.96, -0.012 * D], [0.8 * D, -0.012 * D], [0.8 * D, 0.012 * D], [a * 0.96, 0.012 * D]], { seg: K.s(64) }), 'inconel'); g.add(halka);
  /* etiket sekmesi (gerçek disklerde yön/basınç etiketi dışarı taşar) */
  const sek = K.mesh(pahliKutuGeo(0.5 * D, 0.02 * D, 0.35 * D, 0.005 * D), 'inconel'); sek.position.set(1.25 * D, 0, 0); g.add(sek);
  /* dört yaprak: küresel başlık çeyrekleri, kenarda menteşe. Geometri bir kez (h0); şişme menteşe çerçevesinde y ölçeği */
  const yap = [], h0 = 0.14 * D, mz = K.m('inconel', false); mz.side = THREE.DoubleSide;
  const Rs = (a * a + h0 * h0) / (2 * h0), tc = Math.asin(a / Rs);
  for (let i = 0; i < 4; i++) {
    const fm = (i + 0.5) / 4 * TAM, piv = new THREE.Group();
    piv.position.set(a * Math.sin(fm), 0, a * Math.cos(fm)); g.add(piv);
    /* SphereGeometry: x = −cos φ sin θ, z = sin φ sin θ → yön (sin fm, cos fm) için φ = fm + π/2 */
    const geo = new THREE.SphereGeometry(Rs, K.s(24), K.s(10), fm + Math.PI / 2 - TAM / 8, TAM / 4, 0, tc);
    geo.translate(-a * Math.sin(fm), -(Rs - h0), -a * Math.cos(fm));
    const me = new THREE.Mesh(geo, mz); me.castShadow = true; piv.add(me); yap.push({ piv, me, fm });
    /* skor (çentik) çizgisi: yaprağın bir kenarı boyunca ince koyu şerit; yaprakla birlikte şişer ve açılır */
    { const fe = fm + Math.PI / 2 - TAM / 8, pts = []; for (let k = 0; k <= 10; k++) { const th = tc * k / 10; pts.push(new THREE.Vector3(-Rs * Math.cos(fe) * Math.sin(th) * 1.002 - a * Math.sin(fm), Rs * Math.cos(th) * 1.002 - (Rs - h0) , Rs * Math.sin(fe) * Math.sin(th) * 1.002 - a * Math.cos(fm))); }
      const sk = new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 24, 0.012 * D, 5, false), K.m('siyahAnot', false)); me.add(sk); }
  }
  const ayarla = ({ oran = 0.5, patladi = 0 } = {}) => {
    const h = h0 * (1 + 0.45 * kelepce(oran, 0, 1.2)), ac = yumusak(0, 1, patladi) * 1.25;
    for (const y of yap) {
      y.me.scale.y = h / h0;
      /* menteşe ekseni kenar teğeti (cos fm, 0, −sin fm); + açı yaprağı yukarı ve dışa açar (t × içe = +Y) */
      y.piv.quaternion.setFromAxisAngle(new THREE.Vector3(Math.cos(y.fm), 0, -Math.sin(y.fm)), ac);
    }
    return { kubbeMm: h * 1e3 };
  };
  ayarla({ oran: 0.5 });
  return K.bitir({ ad: 'Patlama diski', kaynak: 'gösterim (ileri etkili çapraz çentikli disk; kubbe şişmesi temsilî)', olcek: D,
    baglanti: { giris: [0, -1.1 * D, 0], cikis: [0, 1.1 * D, 0] }, ayarla, parcalar: { yapraklar: yap.map(y => y.piv) } });
}
