/* insan-figur.mjs — PROSEDÜREL İNSAN FİGÜRÜ: `insan-iskelet.mjs` sözleşmesinin görünen yüzü.
 *
 * Her eklem kendi grubudur ve grubun orijini EKLEM MERKEZİDİR (kalça eklemi, diz menteşesi, glenohumeral
 * merkez…). Uzuv gövdeleri o gruptan çocuk eklemine doğru uzanır. Böylece bir eklemin dönmesi parçayı
 * doğru noktadan döndürür; pivotu mesh'in ortasına koymak (uyluğu ortasından çevirmek) yapısal olarak
 * imkânsızdır. Açılar `insan-iskelet.yerelDonmeler`den geçer, yani ROM ve kırpma kaydı aynıdır.
 *
 * Çerçeve +X ileri, +Y sol, +Z yukarı; figürün orijini iki ayağın arasında, zeminde. +Y yukarı kullanan
 * sahneler `yukariY: true` ister (dış grup tek eksenle çevrilir).
 *
 *   const f = insanKur(THREE, { boy: 1.72, renk: { ust: 0x31527a, alt: 0x2a2c33 } });
 *   sahne.add(f.kok);
 *   f.uygula({ kol: [{ fleks: 40, dirsek: 70 }, {}] });     // anatomik açılar
 *   f.yuru(mesafe);                                        // yol boyunca alınan mesafeyle, kaymasız
 */
import { antropometri, iskeletKur, yerelDonmeler, ROM, yuruyusCoz, yuruyusPozu, kolHedefle, bacakHedefle, pozla } from './insan-iskelet.mjs';
import { latheGeoY, eksenZ, kureGeoZ } from './geometry-axis.mjs';

/** Varsayılan renkler. Ten, gerçek ten tonlarının orta aralığından; giysi koyu ve doygunluğu düşük. */
export const INSAN_RENK = Object.freeze({ ust: 0x31527a, alt: 0x2a2c33, ten: 0xc89a7a, sac: 0x2b211b, ayakkabi: 0x1d1d1f });

/* Yuvarlak kesitli uzuv: (r, z) profili, z 0'dan aşağı. Lathe +Y'de kurulur, sonra +Z'ye çevrilir. */
function uzuvGeo(THREE, profil, seg = 14) {
  return eksenZ(latheGeoY(profil.map(([r, z]) => new THREE.Vector2(Math.max(1e-4, r), z)), seg));
}

/**
 * Figürü kurar. Seçenekler:
 *   boy (m) · renk { ust, alt, ten, sac, ayakkabi } · kisaKol (ön kol ten rengi) · etek (kalça kabuğu uzun)
 *   ayrinti 'orta' | 'dusuk' (dusuk: daha az segment; kalabalık sahneler) · yukariY · rom (giysi kısıtı)
 *   sacTip 'kisa' | 'uzun' | 'yok' · malzeme (hepsi için tek malzeme)
 */
export function insanKur(THREE, { boy = 1.75, renk = {}, kisaKol = false, etek = false, ayrinti = 'orta', yukariY = false,
  rom = ROM, sacTip = 'kisa', oranlar = {}, malzeme = null } = {}) {
  const R = { ...INSAN_RENK, ...renk };
  const A = antropometri(boy, oranlar), isk = iskeletKur(A), H = A.boy;
  const seg = ayrinti === 'dusuk' ? 10 : 16;
  const m = (c, r = 0.8) => new THREE.MeshStandardMaterial({ color: c, roughness: r, metalness: 0 });
  /* `malzeme` verilirse figür tek malzemedir (mimari maketteki kil ölçek insanı gibi) */
  const M = malzeme ? { ust: malzeme, alt: malzeme, ten: malzeme, sac: malzeme, ayakkabi: malzeme }
    : { ust: m(R.ust, 0.85), alt: m(R.alt, 0.85), ten: m(R.ten, 0.62), sac: m(R.sac, 0.7), ayakkabi: m(R.ayakkabi, 0.55) };

  const dis = new THREE.Group();
  dis.name = 'insan';
  if (yukariY) dis.rotation.x = -Math.PI / 2;     // +Z → +Y (tek eksen)
  const G = new Map();
  for (const j of isk.eklemler) {
    const g = new THREE.Group();
    g.name = j.ad;
    g.position.set(j.ofset[0], j.ofset[1], j.ofset[2]);
    (j.ust ? G.get(j.ust) : dis).add(g);
    G.set(j.ad, g);
  }
  const ekle = (ad, mesh, poz = [0, 0, 0], olcek = null) => {
    mesh.position.set(poz[0], poz[1], poz[2]);
    if (olcek) mesh.scale.set(olcek[0], olcek[1], olcek[2]);
    mesh.castShadow = true; mesh.receiveShadow = true;
    G.get(ad).add(mesh);
    return mesh;
  };
  const kure = (r, mat) => new THREE.Mesh(new THREE.SphereGeometry(r, seg, Math.max(6, seg - 4)), mat);
  const uzuv = (profil, mat) => new THREE.Mesh(uzuvGeo(THREE, profil, seg), mat);
  const j = (ad) => isk.eklemler[isk.indeks.get(ad)];

  /* ── gövde: üç omurga segmenti, her biri kendi ekleminden bir üstekine. Kesit eliptik (yanlara geniş).
     Ölçüler boy oranı: göğüs genişliği ~0,17H, bel ~0,15H, kalça ~0,19H (Drillis & Contini genişlikleri). */
  const pelvisUst = j('lomber').ofset[2];
  ekle('pelvis', uzuv([[0.050 * H, -0.075 * H], [0.088 * H, -0.050 * H], [0.093 * H, -0.010 * H], [0.084 * H, 0.030 * H], [0.074 * H, pelvisUst + 0.01 * H]], etek ? M.ust : M.alt),
    [-0.004 * H, 0, 0], [0.70, 1.0, 1]);
  const l2t = j('torakal').ofset[2], t2g = j('gogus').ofset[2], g2b = j('boyun').ofset[2];
  ekle('lomber', uzuv([[0.074 * H, -0.01 * H], [0.070 * H, l2t * 0.5], [0.074 * H, l2t + 0.01 * H]], M.ust), [0.002 * H, 0, 0], [0.70, 1.0, 1]);
  ekle('torakal', uzuv([[0.074 * H, -0.01 * H], [0.084 * H, t2g * 0.6], [0.088 * H, t2g + 0.01 * H]], M.ust), [0.004 * H, 0, 0], [0.70, 1.0, 1]);
  ekle('gogus', uzuv([[0.088 * H, -0.01 * H], [0.092 * H, g2b * 0.35], [0.090 * H, g2b * 0.75], [0.060 * H, g2b + 0.004 * H], [0.030 * H, g2b + 0.014 * H]], M.ust), [-0.002 * H, 0, 0], [0.64, 1.0, 1]);
  /* boyun ve baş */
  const b2b = j('bas').ofset;
  ekle('boyun', uzuv([[0.027 * H, -0.01 * H], [0.024 * H, b2b[2] * 0.5], [0.025 * H, b2b[2] + 0.01 * H]], M.ten), [0.004 * H, 0, 0]);
  const kafa = ekle('bas', kure(0.062 * H, M.ten), [0.010 * H, 0, 0.047 * H], [1.06, 0.86, 1.16]);   // kafatası ve çene tek yüzey: iki kürenin kesişimi yüzde testere dişi bırakıyordu
  kafa.name = 'kafa';
  ekle('bas', kure(0.010 * H, M.ten), [0.074 * H, 0, 0.045 * H], [1.2, 0.8, 1.3]);            // burun
  for (const s of [1, -1]) ekle('bas', kure(0.011 * H, M.ten), [0.004 * H, s * 0.054 * H, 0.047 * H], [0.6, 0.5, 1.2]);   // kulak
  if (sacTip !== 'yok') {
    /* saç kafatasıyla AYNI merkezde ve biraz büyük bir kubbe; yalnız üst ~%40'ı. Öne taşan bir saç kapağı
       alnı ve gözleri kapatıyordu (kafatasıyla üst üste binip yüzde leke yapıyordu). Arkaya doğru kaydırılır:
       saç çizgisi alnın üstünde, ensede aşağıda. */
    const sac = new THREE.Mesh(kureGeoZ(0.0655 * H, seg, Math.max(6, seg - 4), 0, Math.PI * 2, 0, Math.PI * 0.42), M.sac);
    const kubbe = ekle('bas', sac, [0.003 * H, 0, 0.053 * H], [1.08, 0.9, 1.12]);
    kubbe.rotation.y = -0.38;
    if (sacTip === 'uzun') ekle('bas', uzuv([[0.05 * H, 0.03 * H], [0.052 * H, -0.02 * H], [0.03 * H, -0.075 * H]], M.sac), [-0.03 * H, 0, 0.04 * H], [0.6, 1.1, 1]);
  }

  /* ── kollar ve bacaklar */
  for (const [s, Y] of [['L', 1], ['R', -1]]) {
    const ust = kisaKol ? M.ust : M.ust;
    /* omuz başı (deltoid) glenohumeral merkezde: kolla birlikte döner, göğüs kabuğunun omuz köşesini örter */
    ekle(`omuz${s}`, kure(0.032 * H, M.ust), [-0.002 * H, Y * 0.002 * H, -0.008 * H], [1, 0.95, 1.05]);
    ekle(`omuz${s}`, uzuv([[0.032 * H, 0], [0.030 * H, -0.3 * A.ustKol], [0.025 * H, -0.85 * A.ustKol], [0.022 * H, -A.ustKol]], ust));
    ekle(`dirsek${s}`, kure(0.022 * H, kisaKol ? M.ten : M.ust));
    ekle(`onkol${s}`, uzuv([[0.022 * H, 0], [0.024 * H, -0.25 * A.onKol], [0.017 * H, -0.9 * A.onKol], [0.016 * H, -A.onKol]], kisaKol ? M.ten : M.ust));
    /* el: avuç uyluğa bakar (yerel −Y solda), başparmak öne (+X). Parmaklar hafif bükük - açık düz bir el
       ölü görünür ve gerçekte gevşek elin parmakları ~20-30° büküktür. */
    const avuc = ekle(`bilek${s}`, kure(0.03 * H, M.ten), [0.002 * H, 0, -0.030 * H], [0.88, 0.32, 1.0]);
    avuc.name = 'avuc';
    const parmak = ekle(`bilek${s}`, kure(0.026 * H, M.ten), [0.000 * H, -Y * 0.005 * H, -0.068 * H], [0.9, 0.3, 1.0]);
    parmak.rotation.x = Y * 0.35;
    const bas = ekle(`bilek${s}`, uzuv([[0.007 * H, 0], [0.007 * H, -0.02 * H], [0.006 * H, -0.04 * H]], M.ten), [0.026 * H, -Y * 0.004 * H, -0.012 * H]);
    bas.rotation.y = -0.45;

    ekle(`kalca${s}`, kure(0.050 * H, M.alt), [0, 0, -0.006 * H], [1, 0.9, 1]);
    ekle(`kalca${s}`, uzuv([[0.050 * H, 0], [0.047 * H, -0.25 * A.uyluk], [0.036 * H, -0.85 * A.uyluk], [0.032 * H, -A.uyluk]], M.alt), [0, 0, 0], [1.05, 0.98, 1]);
    ekle(`diz${s}`, kure(0.031 * H, M.alt), [0.004 * H, 0, 0]);
    /* baldır kası arkada: profil eksenden −X'e kaydırılır */
    ekle(`diz${s}`, uzuv([[0.031 * H, 0], [0.033 * H, -0.28 * A.baldir], [0.024 * H, -0.70 * A.baldir], [0.019 * H, -0.95 * A.baldir], [0.020 * H, -A.baldir]], M.alt), [-0.003 * H, 0, 0]);
    /* ayakkabı: topuktan tarağa sert kısım, tarağın önü parmak ekleminde - ayak parmakları kalkınca
       ayakkabının ucu da kalkar */
    const tabanZ = -A.bilekZ, uz = A.mtpIleri + A.topukGeri;
    ekle(`ayak${s}`, new THREE.Mesh(new THREE.BoxGeometry(uz, A.ayakEn * 1.05, A.bilekZ * 1.05), M.ayakkabi), [(A.mtpIleri - A.topukGeri) / 2, 0, tabanZ + A.bilekZ * 0.52]);
    ekle(`ayak${s}`, kure(0.026 * H, M.ayakkabi), [-A.topukGeri * 0.55, 0, tabanZ + 0.0265 * H], [1.1, 0.95, 1]);   // topuk: alt ucu tabanla aynı düzlemde
    const pj = j(`parmak${s}`).ofset, uc = A.burunIleri - A.mtpIleri;
    ekle(`parmak${s}`, new THREE.Mesh(new THREE.BoxGeometry(uc, A.ayakEn * 1.0, A.bilekZ * 0.55), M.ayakkabi), [uc / 2, 0, tabanZ - pj[2] + A.bilekZ * 0.28], null);
    ekle(`ayak${s}`, kure(0.024 * H, M.alt), [0, 0, 0.004 * H]);    // bilek / paça
  }

  let sonPoz = {};
  let yurOnbellek = new Map();
  const nesne = {
    kok: dis, isk, A, gruplar: G, malzeme: M, rom,
    /** Anatomik pozu uygular. Döner: kırpma listesi (ROM dışına taşan istekler). */
    uygula(poz = {}) {
      const { yerel, kirpma } = yerelDonmeler(poz, rom);
      for (const [ad, g] of G) {
        const qq = yerel.get(ad);
        if (qq) g.quaternion.set(qq[0], qq[1], qq[2], qq[3]);
      }
      const K = poz.kok ?? {}, k0 = j('kok').ofset;
      G.get('kok').position.set(k0[0] + (K.x ?? 0), k0[1] + (K.y ?? 0), k0[2] + (K.z ?? 0));
      sonPoz = poz;
      return kirpma;
    },
    /** Yürüyüş çözümü (seçeneğe göre önbellekli): adım boyu, kök salınımı. */
    yuruyus(secenek = {}) {
      const anahtar = JSON.stringify(secenek);
      if (!yurOnbellek.has(anahtar)) yurOnbellek.set(anahtar, yuruyusCoz(isk, secenek, 160));
      return yurOnbellek.get(anahtar);
    },
    /**
     * Yol boyunca `mesafe` metre yürümüş figürün pozu. Figürün kendisi (dış grup) yolda düzgün ilerletilir;
     * kökün düzgünlükten sapması ve yüksekliği burada eklenir, böylece basan ayak yerde KAYMAZ.
     * Döner: faz.
     */
    yuru(mesafe, secenek = {}) {
      const Y = nesne.yuruyus(secenek);
      const faz = (((mesafe / Y.adim) % 1) + 1) % 1;
      nesne.uygula(yuruyusPozu(isk, Y, faz, 0));
      return faz;
    },
    /** Eli bir noktaya götürür (figür çerçevesinde, m) ve pozu uygular. Döner: kalan hata (m). */
    elHedef(i, hedef, pol = null, poz = sonPoz) {
      const p = structuredClone(poz); const e = kolHedefle(isk, p, i, hedef, pol, rom); nesne.uygula(p); return e;
    },
    ayakHedef(i, hedef, pol = null, poz = sonPoz) {
      const p = structuredClone(poz); const e = bacakHedefle(isk, p, i, hedef, pol, rom); nesne.uygula(p); return e;
    },
    get poz() { return sonPoz; },
    /** Saf hesapla eklemlerin figür çerçevesindeki konumları (doğrulayıcı için; THREE'ye bakmaz). */
    eklemKonumlari(poz = sonPoz) { return pozla(isk, poz, rom).dunya; },
  };
  nesne.uygula({});
  dis.userData.insan = nesne;
  return nesne;
}

/* ── HAZIR DURUŞLAR (anatomik açılarla; hepsi ROM içinde) ─────────────────────────────────────────────── */
export const DURUSLAR = Object.freeze({
  /* rahat ayakta: kollar hafif önde, dirsek ~15° bükük, ağırlık iki ayakta */
  ayakta: { kol: [{ fleks: 4, abd: 6, donme: 6, dirsek: 14, pron: 8 }, { fleks: 4, abd: 6, donme: 6, dirsek: 14, pron: 8 }],
    bacak: [{ fleks: 2, abd: 2, diz: 3, dorsi: 1 }, { fleks: 2, abd: 2, diz: 3, dorsi: 1 }] },
  /* sandalyede oturuş: kalça ~90°, diz ~90°, ayak tabanı yerde; eller uyluk üstünde */
  oturan: { govde: { fleks: 8 }, boyun: { fleks: -6 },
    kol: [{ fleks: 28, abd: 10, donme: 30, dirsek: 62, pron: 70 }, { fleks: 28, abd: 10, donme: 30, dirsek: 62, pron: 70 }],
    bacak: [{ fleks: 90, abd: 6, diz: 88, dorsi: -2 }, { fleks: 90, abd: 6, diz: 88, dorsi: -2 }] },
});
