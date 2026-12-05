/* regulator.mjs — yaylı (ya da kubbe yüklü), dengeli popetli yüksek basınç helyum regülatörü (2026-12-05).
 * Ayrıntılar: yuva eklentisi, algılama (sense) hattı, emniyet tahliye valfi, alt kapak, tapa ve test portları, ayar vidası kilit teli,
 * denge kanallı popet, PCTFE yumuşak yuva, kıvrımlı diyafram, giriş filtresi, kapak havalandırması;
 * kesitte basınç bölgeleri renkli (giriş sıcak kırmızı, çıkış mavi, kubbe yükü yeşil). Yapı GÖSTERİMDİR (genel dome / yay yüklü regülatör).
 * Eksen +Y; giriş −X (alt oda), çıkış +X (diyafram altındaki üst oda). Kesit 'yarim' (+Z yarısı kalkar).
 * Çalışma: ana yay diyaframı aşağı iter → itme çubuğu popeti yuvadan açar; çıkış basıncı diyaframın altından yukarı
 * iter → kapatır. Denge yasası yasa.mjs regulatorDenge'de (kuvvet dengesi + gaz delik akışı). Gerçek popet kalkması
 * 0,1–1,5 mm'dir; görüntüde strok BÜYÜTÜLÜR (gösterim: xGorsel = x/xMax · 0,2 D). Oranlar gösterim. */
import { kurucu, donelGeo, cylGeoY, civatalar, daireKonum, somunGeo, akisCizgisi, oHalkaGeo, AKIS_RENK, kelepce, yayGeo, eksenX, yanRakor, gosterge, boru, pahliKutuGeo, anRakor, yonlendir, emniyetTeliDizisi, boruKelepcesi, birlestir } from './temel.mjs';

/**
 * secenek: cap (port çapı D, m), tur 'yay' | 'kubbe', pGirisUst (gösterge tam ölçeği, MPa), pCikisUst, detay.
 * ayarla({ p1, p2 (Pa), x (m, gerçek kalkma), xMax, t, pAyar }) → görsel strok, yay boyu, diyafram çökmesi, gösterge ibreleri, gaz tonu.
 */
export function kurRegulator(THREE, M, secenek = {}) {
  const D = secenek.cap ?? 0.012, K = kurucu(THREE, M, { ...secenek, olcek: D, kesitTur: 'yarim' }), g = K.kok;
  const R = 2.0 * D, yB = 0.4 * D, kubbe = secenek.tur === 'kubbe';
  /* gövde (çubuktan işlenmiş) + kelepçe flanşı */
  g.add(K.mesh(donelGeo(THREE, [[0, -2.25 * D], [R - 0.1 * D, -2.25 * D], [R, -2.15 * D, 0], [R, 0.0, 0.02 * D], [2.6 * D, 0.02 * D, 0.03 * D], [2.6 * D, yB, 0.02 * D], [0, yB]], { seg: K.s(72) }), 'paslanmaz', { isim: 'gövde' }));
  /* boşluklar: giriş deliği → alt oda → yuva deliği → üst oda → çıkış deliği; altta denge pistonu deliği */
  const silY = (r, y0, y1) => { const c = cylGeoY(r, r, y1 - y0, K.s(36)); c.translate(0, (y0 + y1) / 2, 0); return c; };
  const silX = (r, x0, x1, y) => { const c = cylGeoY(r, r, x1 - x0, K.s(28)); eksenX(c); c.translate((x0 + x1) / 2, y, 0); return c; };
  const yI = -1.3 * D, yO = -0.15 * D, rp = 0.3 * D, uc = Math.sqrt(R * R - rp * rp) * 0.998;
  [silX(rp, -uc, -0.88 * D, yI), silY(0.9 * D, -1.8 * D, -0.7 * D), silY(0.25 * D, -0.7 * D, -0.45 * D), silY(1.3 * D, -0.45 * D, yB), silX(rp, 1.27 * D, uc, yO), silY(0.3 * D, -2.2 * D, -1.8 * D)]
    .forEach(c => g.add(K.bosluk(c)));
  const rk1 = yanRakor(K, D, -1, yI, 1.0); rk1.position.x = -R + 0.02 * D; g.add(rk1);
  /* giriş filtresi: sinterlenmiş paslanmaz disk (gözenekli, mat) giriş deliğinde, iç segmanla tutulur. Yuvaya parçacık gelirse yumuşak yuva
     çizilir ve regülatör kaçırır; bu yüzden regülatör girişinde filtre olağandır (genel bilgi; gözenek boyu kaynakta yok). Bütün disk
     kesitte de görünür (kes yok). */
  { const fx = -1.55 * D, fd = cylGeoY(0.29 * D, 0.29 * D, 0.09 * D, K.s(36)); eksenX(fd); fd.translate(fx, yI, 0);
    const sinter = new THREE.MeshStandardMaterial({ color: 0x8d8a84, metalness: 0.55, roughness: 0.92 });
    g.add(K.mesh(fd, sinter, { kes: false, isim: 'giriş filtresi (sinter disk)' }));
    const seg = K.mesh(oHalkaGeo(THREE, 0.255 * D, 0.02 * D), 'paslanmaz', { kes: false, isim: 'segman' }); seg.rotation.z = Math.PI / 2; seg.position.set(fx + 0.07 * D, yI, 0); g.add(seg); }
  const rk2 = yanRakor(K, D, 1, yO, 1.0); rk2.position.x = R - 0.02 * D; g.add(rk2);
  /* yuva dudağı (alt odada, deliğin alt kenarı) */
  g.add(K.mesh(donelGeo(THREE, [[0.25 * D, -0.7 * D], [0.25 * D, -0.78 * D, 0], [0.34 * D, -0.78 * D, 0.01 * D], [0.4 * D, -0.7 * D]], { seg: K.s(40) }), 'paslanmaz'));
  /* alt kapak (denge pistonu deliğini kapatan): 6 cıvata; merkezde altıgen tapa */
  g.add(K.mesh(donelGeo(THREE, [[0, -2.25 * D], [0, -2.37 * D], [1.1 * D, -2.37 * D, 0.02 * D], [1.1 * D, -2.25 * D, 0.02 * D]], { seg: K.s(48) }), 'paslanmaz', { isim: 'alt kapak' }));
  const akc = civatalar(K, daireKonum(0.85 * D, 6, -2.37 * D, { yon: -1, faz: Math.PI / 6 }), 0.14 * D, 'paslanmaz', { uc: 0.8 }); if (akc) g.add(akc);
  const tapa = K.mesh(somunGeo(THREE, 0.55 * D, 0.2 * D, 0), 'paslanmaz', { isim: 'drenaj tapası' }); tapa.position.y = -2.37 * D - 0.2 * D; tapa.rotation.x = Math.PI; g.add(tapa);
  /* emniyet tahliye valfi (çıkış hattı üzerinde, aşağı bakar): tee bloğu + yaylı tahliye poppeti + ayar kapağı */
  const tx = R + 1.35 * D, tee = K.mesh(pahliKutuGeo(0.8 * D, 0.8 * D, 0.8 * D, 0.08 * D), 'paslanmaz', { isim: 'tee bloğu' }); tee.position.set(tx, yO, 0); g.add(tee);
  { const ro = anRakor(K, 0.3 * D, { uzun: 6 }); yonlendir(THREE, ro, [tx + 0.4 * D, yO, 0], [1, 0, 0]); g.add(ro); }
  { const rv = new THREE.Group(); rv.position.set(tx, yO - 0.4 * D, 0); rv.rotation.x = Math.PI; g.add(rv);
    rv.add(K.mesh(donelGeo(THREE, [[0.12 * D, 0], [0.34 * D, 0, 0.02 * D], [0.34 * D, 0.55 * D, 0.02 * D], [0.26 * D, 0.62 * D, 0], [0.26 * D, 1.35 * D, 0], [0.12 * D, 1.35 * D]], { seg: K.s(36) }), 'paslanmaz', { isim: 'tahliye valfi gövdesi' }));
    rv.add(K.bosluk(cylGeoY(0.12 * D, 0.12 * D, 0.5 * D, K.s(20)).translate(0, 0.28 * D, 0)));
    const ye = K.mesh(yayGeo(THREE, { R: 0.18 * D, tel: 0.045 * D, tur: 6, boy: 0.62 * D }), 'paslanmaz', { kes: false, isim: 'tahliye yayı' }); ye.position.y = 0.66 * D; rv.add(ye);
    const hk = K.mesh(somunGeo(THREE, 0.62 * D, 0.28 * D, 0), 'paslanmaz', { isim: 'ayar kapağı' }); hk.position.y = 1.35 * D; rv.add(hk); }
  /* algılama (sense) hattı: çıkış tee'sinden diyafram odasına yan porta; küçük çaplı boru + iki kelepçe */
  g.add(boru(K, [[tx, yO + 0.4 * D, 0], [tx, 0.1 * D, 0], [2.0 * D, 0.1 * D, 0], [2.6 * D, 0.1 * D, 0]], 0.1 * D, 'paslanmaz', { gerilim: 0.1 }));
  /* gaz hacimleri: basınçla koyulaşan helyum (yalnız kesitte görünür; kapaksız kırpılır) */
  const gaz = (c) => { const me = K.mesh(c, 'helyum', { golge: false }); me.userData.kapaksiz = true; me.renderOrder = 2; g.add(me); return me; };
  const gazAlt = gaz(silY(0.88 * D, -1.79 * D, -0.71 * D)), gazUst = gaz(silY(1.28 * D, -0.44 * D, yB - 0.01 * D));
  gazAlt.material = gazAlt.material.clone(); gazUst.material = gazUst.material.clone();
  for (const me of [gazAlt, gazUst]) { me.material.clippingPlanes = K.duzlemler; me.material.depthWrite = false; }
  gazAlt.material.color.set(0xff6a3d); gazUst.material.color.set(0x3da5ff);   // giriş (yüksek basınç) sıcak, çıkış (regüle) soğuk
  /* diyafram (esnek, köşe güncellemeli) */
  /* serbest halka (plaka kenarı 1,0 D … üst oda duvarı 1,3 D) aşağı doğru yarım daire bir kıvrımla (rolling convolution) geçer: strok boyunca
     diyafram gerilmeden kıvrımı yuvarlar, etkin alan neredeyse sabit kalır (genel bilgi; ölçüler GÖSTERİM). Kalınlık normal boyunca. */
  const dProf = (() => {
    const rc = 1.15 * D, Rb = 0.1 * D, t2 = 0.012 * D, orta = [];
    const yc = (r) => (Math.abs(r - rc) < Rb ? -Math.sqrt(Rb * Rb - (r - rc) ** 2) : 0);
    for (let i = 0; i <= 8; i++) orta.push(0.05 * D + (rc - Rb - 0.05 * D) * i / 8);
    for (let i = 1; i < 16; i++) orta.push(rc - Rb * Math.cos(Math.PI * i / 16));
    for (let i = 0; i <= 8; i++) orta.push(rc + Rb + (2.45 * D - rc - Rb) * i / 8);
    const P = orta.map(r => [r, yB + yc(r)]), ust = [], alt = [];
    P.forEach((p, i) => { const a = P[Math.max(0, i - 1)], b = P[Math.min(P.length - 1, i + 1)], dx = b[0] - a[0], dy = b[1] - a[1], L = Math.hypot(dx, dy) || 1, nx = -dy / L, ny = dx / L;
      ust.push([p[0] + nx * t2, p[1] + ny * t2]); alt.push([p[0] - nx * t2, p[1] - ny * t2]); });
    return [...alt, ...ust.reverse()];
  })();
  const dg = donelGeo(THREE, dProf, { seg: K.s(64), kose: 1 });
  const p0 = dg.attributes.position.array.slice();
  const diyafram = K.mesh(dg, kubbe ? 'inconel' : 'kaucuk', { isim: 'diyafram' }); g.add(diyafram);
  const plaka = K.mesh(donelGeo(THREE, [[0.1 * D, yB + 0.012 * D], [1.0 * D, yB + 0.012 * D, 0.02 * D], [0.95 * D, yB + 0.12 * D, 0.02 * D], [0.1 * D, yB + 0.12 * D]], { seg: K.s(48) }), 'paslanmaz', { kes: false, isim: 'diyafram plakası' });
  g.add(plaka);
  /* kapak (bonnet): yay odası ya da kubbe */
  const yK = kubbe ? 1.6 * D : 3.2 * D;
  const kapP = [[1.25 * D, yB + 0.012 * D], [2.6 * D, yB + 0.012 * D, 0.02 * D], [2.6 * D, yB + 0.33 * D, 0.03 * D], [1.55 * D, yB + 0.36 * D, 0.1 * D], [1.5 * D, yK, 0.5 * D], [0.6 * D, yK + 0.35 * D, 0.06 * D], [0.6 * D, yK + 0.55 * D, 0.02 * D], [0.26 * D, yK + 0.55 * D], [0.26 * D, yK + 0.1 * D, 0], [1.25 * D, yK - 0.1 * D, 0.3 * D]];
  g.add(K.mesh(donelGeo(THREE, kapP, { seg: K.s(72) }), 'aluminyum', { isim: 'kapak' }));
  const fc = civatalar(K, daireKonum(2.15 * D, 8, yB + 0.33 * D, { faz: Math.PI / 8 }), 0.16 * D, 'paslanmaz', { uc: 0.9 });
  if (fc) g.add(fc);
  if (K.Y) {
    const sg = somunGeo(THREE, 0.26 * D, 0.14 * D, 0.08 * D), so = K.ornekli(sg, 'paslanmaz', 8), m4 = new THREE.Matrix4();
    daireKonum(2.15 * D, 8, 0, { faz: Math.PI / 8 }).forEach((k, i) => { m4.makeTranslation(k.p[0], -0.15 * D + 0.02 * D, k.p[2]); so.setMatrixAt(i, m4); }); g.add(so);
  }
  /* ana yay + yay tablası + ayar vidası + kontra somun (yaylı tür) / yükleme portu (kubbe türü) */
  let yay = null, tabla = null, vida = null;
  if (!kubbe) {
    yay = K.mesh(yayGeo(THREE, { R: 0.82 * D, tel: 0.17 * D, tur: 6, boy: 2.4 * D, radyal: 10, turBasina: 24 }), 'paslanmaz', { kes: false, isim: 'ana yay' }); g.add(yay);
    tabla = K.mesh(donelGeo(THREE, [[0.2 * D, 0], [1.0 * D, 0, 0.02 * D], [1.0 * D, 0.1 * D, 0.02 * D], [0.35 * D, 0.14 * D], [0.25 * D, 0.3 * D], [0.2 * D, 0.3 * D]], { seg: K.s(40) }), 'paslanmaz', { kes: false }); g.add(tabla);
    tabla.position.y = yK - 0.32 * D;
    const vp = [[0, yK - 0.2 * D], [0.25 * D, yK - 0.2 * D, 0]]; for (let i = 0; i < (K.Y ? 24 : 2); i++) vp.push([0.25 * D - (i % 2 ? 0.025 * D : 0), yK - 0.1 * D + i * 0.06 * D, -1]); vp.push([0.25 * D, yK + 1.4 * D, 0], [0, yK + 1.4 * D]);
    vida = K.mesh(donelGeo(THREE, vp, { seg: K.s(24) }), 'paslanmaz', { kes: false, isim: 'ayar vidası' }); g.add(vida);
    const ks = K.mesh(somunGeo(THREE, 0.75 * D, 0.25 * D, 0.25 * D), 'paslanmaz', { kes: false }); ks.position.y = yK + 0.56 * D; g.add(ks);
    const bas = K.mesh(somunGeo(THREE, 0.55 * D, 0.3 * D, 0), 'paslanmaz', { kes: false }); bas.position.y = yK + 1.4 * D; g.add(bas);
    if (K.Y) g.add(emniyetTeliDizisi(K, [[[0.3 * D, yK + 0.68 * D, 0.2 * D], [1.0 * D, yK + 0.05 * D, 0.62 * D]]], { r: 0.012 * D, sarim: 6 }));   // kilit somunu → kapak: kurcalama teli
    /* kapak havalandırması: yay odası referans (ortam) basıncına açık; diyafram sızdırırsa gaz buradan çıkar (genel yapı). Elekli tapa, aşağı bakan delik. */
    { const vy = yB + 1.25 * D, bos = cylGeoY(0.16 * D, 0.16 * D, 0.26 * D, K.s(24)); eksenX(bos); bos.translate(-1.62 * D, vy, 0);
      g.add(K.mesh(bos, 'aluminyum', { isim: 'kapak havalandırması' }));
      const hv = K.mesh(somunGeo(THREE, 0.34 * D, 0.14 * D, 0), 'paslanmaz', { isim: 'elekli havalandırma tapası' }); hv.rotation.z = Math.PI / 2; hv.position.set(-1.82 * D, vy, 0); g.add(hv);
      const dl = K.mesh(cylGeoY(0.06 * D, 0.06 * D, 0.02 * D, K.s(16)), 'karanlik', { kes: false }); dl.position.set(-1.84 * D, vy - 0.135 * D, 0); g.add(dl);
      const del = cylGeoY(0.06 * D, 0.06 * D, 0.52 * D, K.s(16)); eksenX(del); del.translate(-1.5 * D, vy, 0); g.add(K.bosluk(del)); }
  } else {
    const port = yanRakor(K, D * 0.7, 1, 0, 0.9); port.rotation.z = 0; port.position.y = yK + 0.55 * D; g.add(port);
    const kg = K.mesh(silY(1.2 * D, yB + 0.05 * D, yK - 0.2 * D), 'helyum', { golge: false }); kg.userData.kapaksiz = true; kg.renderOrder = 2; kg.material = kg.material.clone(); kg.material.color.set(0x4fe08a); kg.material.clippingPlanes = K.duzlemler; kg.material.depthWrite = false; kg.material.opacity = 0.42; g.add(kg);
    /* kubbe yükleme portu: AN rakor (yan) + kubbe tahliye vidası */
    const kt = anRakor(K, 0.12 * D, { uzun: 5 }); yonlendir(THREE, kt, [-1.35 * D, yK + 0.4 * D, 0], [-1, 0, 0]); g.add(kt);
  }
  /* popet + yumuşak yuva + itme çubuğu + denge pistonu + dönüş yayı */
  const popet = new THREE.Group(); g.add(popet);
  /* DENGE KANALI: popet gövdesi eksenden delik (r 0,045 D); yuvanın çıkış tarafındaki çapraz delik çıkış basıncını popetin altındaki
     denge odasına taşır. Giriş basıncı popet başını yukarı (kapatma), denge pistonunun üst halkasını aşağı iter; iki alan yakın olduğundan
     giriş kuvveti büyük ölçüde sıfırlanır (yasa.mjs'deki %5 dengesizlik payı). Popet bu yüzden kesitte kesilir: kanal görünür. */
  popet.add(K.mesh(donelGeo(THREE, [[0.045 * D, -1.95 * D], [0.29 * D, -1.95 * D, 0.01 * D], [0.29 * D, -1.84 * D, 0], [0.12 * D, -1.84 * D, 0], [0.12 * D, -1.05 * D, 0], [0.42 * D, -1.05 * D, 0.02 * D], [0.42 * D, -0.9 * D, 0], [0.3 * D, -0.83 * D, 0], [0.09 * D, -0.81 * D, 0], [0.09 * D, yB - 0.01 * D, 0.01 * D], [0, yB - 0.01 * D], [0, -0.56 * D], [0.045 * D, -0.58 * D]], { seg: K.s(40) }), 'paslanmaz', { isim: 'popet (dengeli, denge kanallı)' }));
  for (const sx of [-1, 1]) { const c = cylGeoY(0.028 * D, 0.028 * D, 0.05 * D, K.s(16)); eksenX(c); c.translate(sx * 0.068 * D, -0.62 * D, 0); popet.add(K.bosluk(c)); }
  /* yumuşak yuva: PCTFE (Kel-F) halka, popet başına oturur (helyum regülatörlerinde olağan yuva malzemesi; genel bilgi) */
  const sy = K.mesh(donelGeo(THREE, [[0.09 * D, -0.815 * D], [0.34 * D, -0.815 * D, 0.004 * D], [0.34 * D, -0.785 * D, 0.008 * D], [0.09 * D, -0.785 * D]], { seg: K.s(40) }), 'kelF', { isim: 'yumuşak yuva (PCTFE)' }); popet.add(sy);
  const dO = K.mesh(oHalkaGeo(THREE, 0.28 * D, 0.03 * D), 'kaucuk', { isim: 'denge pistonu O-halkası' }); dO.position.y = -1.9 * D; popet.add(dO);
  const donus = K.mesh(yayGeo(THREE, { R: 0.55 * D, tel: 0.07 * D, tur: 5, boy: 0.7 * D }), 'paslanmaz', { kes: false }); donus.position.y = -1.8 * D; g.add(donus);
  /* göstergeler (giriş: 0–40 MPa, çıkış: 0–4 MPa), boru dikmeleriyle rakorlara bağlı; kadran +Z'ye bakar */
  const gG = gosterge(K, { r: 0.85 * D, ust: secenek.pGirisUst ?? 40, kirmizi: 0.8 }), gC = gosterge(K, { r: 0.85 * D, ust: secenek.pCikisUst ?? 4, kirmizi: 0.85 });
  gG.position.set(-3.1 * D, 0, 0); gC.position.set(3.1 * D, 1.4 * D, 0); g.add(gG, gC);
  g.add(boru(K, [[-3.1 * D, yI, 0], [-3.1 * D, -0.8 * D, 0], [-3.1 * D, -0.45 * D, -0.3 * D]], 0.12 * D, 'paslanmaz', { kes: false }));
  g.add(boru(K, [[3.1 * D, yO, 0], [3.1 * D, 0.5 * D, 0], [3.1 * D, 1.4 * D - 0.45 * D, -0.3 * D]], 0.12 * D, 'paslanmaz', { kes: false }));
  /* akış: giriş → alt oda → yuva → üst oda → çıkış (kesit düzleminin hemen arkasında) */
  const akis = new THREE.Group(); g.add(akis);
  const z = -0.15 * D, ak = [
    akisCizgisi(K, [[-3.4 * D, yI, z], [-1.4 * D, yI, z], [-0.7 * D, -1.3 * D, z], [-0.45 * D, -0.95 * D, z], [-0.15 * D, -0.6 * D, z], [0.3 * D, -0.3 * D, z], [1.0 * D, -0.2 * D, z], [3.4 * D, yO, z]], { n: 36, renk: AKIS_RENK.helyum, kalin: 0.05 * D, uzun: 0.28 * D }),
    akisCizgisi(K, [[-3.4 * D, yI + 0.12 * D, z * 2], [-1.2 * D, yI + 0.1 * D, z * 2], [-0.55 * D, -1.0 * D, z * 2], [-0.2 * D, -0.62 * D, z * 2], [0.6 * D, -0.25 * D, z * 2], [3.4 * D, yO - 0.1 * D, z * 2]], { n: 30, renk: AKIS_RENK.helyum, kalin: 0.04 * D, uzun: 0.24 * D }),
  ];
  ak.forEach(c => akis.add(c));
  const durum = {};
  const ayarla = ({ p1 = 20e6, p2 = 2.5e6, x = 0.2e-3, xMax = 1.5e-3, t = 0, akis: aa = true } = {}) => {
    Object.assign(durum, { p1, p2, x });
    const xs = kelepce(x / xMax, 0, 1) * 0.2 * D;                   // görsel strok (büyütülmüş)
    popet.position.y = -xs;                                          // popet aşağı açılır (yuvadan uzaklaşır)
    plaka.position.y = -xs; donus.geometry.userData.boyAyarla(0.75 * D - xs);
    /* diyafram: merkez xs kadar çöker, kelepçe kenarına doğru sıfıra iner */
    const p = dg.attributes.position;
    /* kelepçe kenarı üst oda duvarında (1,3 D): oradan dışarısı gövde ile kapak arasında sıkışık, hareket etmez */
    for (let i = 0; i < p.count; i++) { const r = Math.hypot(p0[3 * i], p0[3 * i + 2]), w = 1 - kelepce((r - 1.0 * D) / (0.3 * D), 0, 1); p.setY(i, p0[3 * i + 1] - xs * (w * w * (3 - 2 * w))); }
    p.needsUpdate = true; dg.computeVertexNormals();
    if (yay) { const yAlt = yB + 0.12 * D - xs; yay.position.y = yAlt; yay.geometry.userData.boyAyarla(tabla.position.y - yAlt); }
    gG.userData.ayarla(p1 / 1e6 / (secenek.pGirisUst ?? 40)); gC.userData.ayarla(p2 / 1e6 / (secenek.pCikisUst ?? 4));
    gazAlt.material.opacity = 0.08 + 0.5 * kelepce(p1 / 30e6, 0, 1); gazUst.material.opacity = 0.08 + 0.5 * kelepce(p2 / 30e6, 0, 1) * 3;
    akis.visible = aa; ak.forEach(c => c.userData.ayarla({ t, hiz: 6 * D, yogun: x > 1e-7 ? 1 : 0 }));
    return { strokGorsel: xs };
  };
  ayarla({});
  return K.bitir({ ad: kubbe ? 'Kubbe yüklü basınç regülatörü' : 'Yaylı basınç regülatörü', kaynak: 'gösterim (yaylı, dengeli popetli basınç düşürücü yapısı); denge yasası yasa.mjs (türetim + varsayım)', olcek: D,
    baglanti: { giris: [-R - D, yI, 0], cikis: [tx + 0.4 * D + 1.8 * D, yO, 0], tahliye: [tx, yO - 1.75 * D, 0], gostergeGiris: [-3.1 * D, 0, 0], gostergeCikis: [3.1 * D, 1.4 * D, 0] },
    ayarla, parcalar: { popet, diyafram, plaka, yay, tabla, vida, gostergeGiris: gG, gostergeCikis: gC, akis, gazAlt, gazUst } });
}
