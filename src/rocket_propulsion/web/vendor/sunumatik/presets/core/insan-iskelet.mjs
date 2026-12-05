/* insan-iskelet.mjs — İNSAN İSKELETİ: eklem hiyerarşisi, hareket açıklığı, ters kinematik ve yürüyüş.
 *
 * NEDEN VAR
 * ─────────
 * Sitedeki her insan figürü (yaya, bisikletli, astronot, ölçek insanı, robotik sahnesindeki yürüyen kişi)
 * kendi eklemlerini kendisi kuruyordu ve hepsi aynı üç hatayı yapıyordu:
 *   1. Eklem sırası yanlış: "kol kendi ekseninde dönsün" açısı fleksiyondan ÖNCE uygulanınca, kol
 *      kalktıkça o açı kendi ekseni etrafında dönme olmaktan çıkıp kolu yana savuran bir yatay açılmaya
 *      dönüşür. Astronotun yürürken kollarını yana atması buydu.
 *   2. Eksik eklem: dizsiz bacak, dirseksiz kol, tek parça gövde, klavikulasız omuz. Kol kalkınca omuz
 *      noktası yerinde kalır (insanda ~30° yükselir) ve hareket kuklaya döner.
 *   3. Sınırsız açı: diz ters bükülebiliyor, dirsek 180°'yi geçebiliyordu; kimse ölçmüyordu.
 * Bu dosya tek bir sözleşme koyar ve `scripts/validate-insan.mjs` her tüketiciyi ona karşı ölçer.
 *
 * SÖZLEŞME
 * ────────
 * Çerçeve: +X İLERİ (göğsün baktığı yön), +Y SOL, +Z YUKARI. Uzunluk metre, açı derece.
 * Nötr duruş: ayakta, kollar yanda sarkık, avuçlar uyluğa bakar (başparmak ileri), ayaklar ileri.
 * Bütün açılar ANATOMİK adlarıyla verilir ve İŞARETLERİ iki tarafta da aynı anlamı taşır:
 *   kalça.fleks +  uyluk öne      diz.fleks +  baldır GERİYE (diz yalnız bu yöne bükülür)
 *   omuz.yukselme  kol gövdeden uzaklaşır; omuz.duzlem 0 = yana (abdüksiyon), 90 = öne (fleksiyon)
 *   dirsek.fleks + ön kol öne/yukarı       onkol.pron + avuç geriye/aşağı döner
 *   ... tam liste `ROM` tablosunda. Sol taraf formülle kurulur, sağ taraf onun XZ düzlemindeki aynasıdır:
 *   aynalanmış dönme (x, y, z, w) → (−x, y, −z, w). Böylece "sağ dirsek ters bükülür" türünden bir hata
 *   yazılamaz: sağın ayrı formülü yoktur.
 *
 * Bileşim sırası ISB önerilerini izler (Wu vd. 2002 alt ekstremite ve omurga, Wu vd. 2005 üst
 * ekstremite): kalça fleksiyon → abdüksiyon → kendi ekseninde dönme; omuz yükselme düzlemi → yükselme →
 * kendi ekseninde dönme (küre / "globe" sistemi). Kendi ekseninde dönme HER ZAMAN en son ve uzvun kendi
 * uzun ekseni etrafındadır.
 *
 * Sayıların kaynağı: docs/insan-hareketi-arastirma.md (her değerin yanında kaynak ve okunma durumu).
 * Bu modül THREE kullanmaz: doğrulayıcı Node'da tarayıcısız koşar.
 */

const RAD = Math.PI / 180;
const DER = 180 / Math.PI;

/* ── küçük kuaterniyon kitaplığı: [x, y, z, w] ────────────────────────────────────────────────────────────── */
export const q = {
  bir: () => [0, 0, 0, 1],
  eksen(ax, ay, az, aciDeg) { const h = aciDeg * RAD / 2, s = Math.sin(h); return [ax * s, ay * s, az * s, Math.cos(h)]; },
  x: (a) => q.eksen(1, 0, 0, a), y: (a) => q.eksen(0, 1, 0, a), z: (a) => q.eksen(0, 0, 1, a),
  carp(a, b) {
    return [a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1],
      a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0],
      a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3],
      a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2]];
  },
  zincir(...l) { return l.reduce((a, b) => q.carp(a, b), q.bir()); },
  ters: (a) => [-a[0], -a[1], -a[2], a[3]],
  norm(a) { const n = Math.hypot(...a) || 1; return a.map((v) => v / n); },
  ayna: (a) => [-a[0], a[1], -a[2], a[3]],
  dondur(a, v) {   // a·v·a⁻¹
    const [x, y, z, w] = a, [vx, vy, vz] = v;
    const ix = w * vx + y * vz - z * vy, iy = w * vy + z * vx - x * vz, iz = w * vz + x * vy - y * vx, iw = -x * vx - y * vy - z * vz;
    return [ix * w + iw * -x + iy * -z - iz * -y, iy * w + iw * -y + iz * -x - ix * -z, iz * w + iw * -z + ix * -y - iy * -x];
  },
  /** Ortonormal taban (sütunlar: yerel X, Y, Z'nin dünyadaki yönü) → kuaterniyon. */
  tabandan(X, Y, Z) {
    const m00 = X[0], m10 = X[1], m20 = X[2], m01 = Y[0], m11 = Y[1], m21 = Y[2], m02 = Z[0], m12 = Z[1], m22 = Z[2];
    const iz = m00 + m11 + m22;
    if (iz > 0) { const s = 0.5 / Math.sqrt(iz + 1); return [(m21 - m12) * s, (m02 - m20) * s, (m10 - m01) * s, 0.25 / s]; }
    if (m00 > m11 && m00 > m22) { const s = 2 * Math.sqrt(1 + m00 - m11 - m22); return [0.25 * s, (m01 + m10) / s, (m02 + m20) / s, (m21 - m12) / s]; }
    if (m11 > m22) { const s = 2 * Math.sqrt(1 + m11 - m00 - m22); return [(m01 + m10) / s, 0.25 * s, (m12 + m21) / s, (m02 - m20) / s]; }
    const s = 2 * Math.sqrt(1 + m22 - m00 - m11); return [(m02 + m20) / s, (m12 + m21) / s, 0.25 * s, (m10 - m01) / s];
  },
  /** İki birim vektör arasındaki en kısa dönme. */
  vektordenVektore(a, b) {
    const d = a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
    if (d < -0.999999) { const ek = Math.abs(a[0]) < 0.9 ? [1, 0, 0] : [0, 1, 0]; const c = v.norm(v.capraz(a, ek)); return [c[0], c[1], c[2], 0]; }
    const c = v.capraz(a, b); return q.norm([c[0], c[1], c[2], 1 + d]);
  },
  /** Yerel eksen etrafındaki burulmayı ayırır: q = salınım · burulma. Açı derece. */
  burulma(a, eksen) {
    const p = a[0] * eksen[0] + a[1] * eksen[1] + a[2] * eksen[2];
    const t = q.norm([eksen[0] * p, eksen[1] * p, eksen[2] * p, a[3]]);
    const aci = 2 * Math.atan2(t[0] * eksen[0] + t[1] * eksen[1] + t[2] * eksen[2], t[3]) * DER;
    return { burulma: t, salinim: q.carp(a, q.ters(t)), aci: ((aci + 540) % 360) - 180 };
  },
  aci(a, b) { const d = Math.abs(a[0] * b[0] + a[1] * b[1] + a[2] * b[2] + a[3] * b[3]); return 2 * Math.acos(Math.min(1, d)) * DER; },
};
export const v = {
  topla: (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]],
  cikar: (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]],
  olcek: (a, s) => [a[0] * s, a[1] * s, a[2] * s],
  nokta: (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2],
  capraz: (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]],
  boy: (a) => Math.hypot(a[0], a[1], a[2]),
  norm(a) { const n = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / n, a[1] / n, a[2] / n]; },
  /** a'nın b'ye dik bileşeni. */
  dik(a, b) { const bn = v.norm(b); return v.cikar(a, v.olcek(bn, v.nokta(a, bn))); },
};
const kis = (x, a, b) => Math.max(a, Math.min(b, x));

/* ── ANTROPOMETRİ ─────────────────────────────────────────────────────────────────────────────────────────
 * Boyun kesri olarak segment boyları EKLEM MERKEZLERİ arasındadır: de Leva (1996) erkek örneklemi
 * (araştırma notu §4.1 [K24]; üst kol SJC–EJC 0,162, ön kol EJC–WJC 0,154, uyluk HJC–KJC 0,243, baldır
 * 0,249, ayak topuk–burun 0,148). Drillis & Contini / Winter oranları bu oturumda okunamadı [K26✗] ve
 * kemik işaretleri arasıdır (akromiyon–dirsek 0,186): eklem merkezli bir iskelete uymaz. Kalça eklem
 * merkezleri arası Hara vd. (2016) bacak boyu denkleminden (§4.3 [K25]: 0,53H bacakta Y ≈ ±0,050H);
 * omuz merkezi akromiyonun ~34 mm altında [K24], biakromiyal genişlik 0,232–0,240H [K14]. */
export const ORAN = Object.freeze({
  omuzYuk: 0.818, cene: 0.870, goz: 0.936, kalcaYuk: 0.530, dizYuk: 0.285, bilekYuk: 0.039,
  ustKol: 0.162, onKol: 0.154, el: 0.108, uyluk: 0.243, baldir: 0.249,
  omuzGen: 0.236, kalcaGen: 0.193, ayakBoy: 0.148, ayakEn: 0.055,
  omuzMerkezY: 0.100, kalcaMerkezY: 0.050,
  /* omurga eklem yükseklikleri (L3, T10, T4, C7) ve sternoklaviküler eklem */
  lomberYuk: 0.590, torakalYuk: 0.670, gogusYuk: 0.745, boyunYuk: 0.818, basYuk: 0.880,
  skYuk: 0.800, skY: 0.016, skX: 0.030,
  /* ayak: topuk bileğin ~3 cm gerisinde, MTP eklemi ayak boyunun ~%73'ünde, burun ayak boyunun ucunda */
  topukGeri: 0.028, mtpIleri: 0.080, burunIleri: 0.120,
});

/** Boydan (m) iskeletin bütün ölçüleri. `oranlar` ile tek tek değer ezilebilir (giysi, karikatür). */
export function antropometri(boy = 1.75, oranlar = {}) {
  const O = { ...ORAN, ...oranlar };
  const H = boy;
  return Object.freeze({
    boy: H, O,
    kalcaZ: H * O.kalcaYuk,
    uyluk: H * O.uyluk, baldir: H * O.baldir, bilekZ: H * O.bilekYuk,
    ustKol: H * O.ustKol, onKol: H * O.onKol, el: H * O.el,
    omuzY: H * O.omuzMerkezY, kalcaY: H * O.kalcaMerkezY,
    ayakBoy: H * O.ayakBoy, ayakEn: H * O.ayakEn,
    topukGeri: H * O.topukGeri, mtpIleri: H * O.mtpIleri, burunIleri: H * O.burunIleri,
  });
}

/* ── EKLEM HİYERARŞİSİ ────────────────────────────────────────────────────────────────────────────────────
 * H-Anim (ISO/IEC 19774) LOA 1'e yakın bir alt küme: 3 omurga eklemi, boyun, baş, klavikula, omuz, dirsek,
 * ön kol (pronasyon ayrı eklemde: dirsek menteşesi değil, radioulnar eklem), el bileği, kalça, diz, ayak
 * bileği, ayak parmakları. Toplam 25 eklem. `ust` ebeveyn, `ofset` ebeveyn ekleminden bu ekleme nötr
 * duruştaki vektör (ebeveyn çerçevesinde). */
export function iskeletKur(A) {
  const H = A.boy, O = A.O;
  const J = [];
  const ekle = (ad, ust, ofset, hanim) => J.push({ ad, ust, ofset, hanim });
  ekle('kok', null, [0, 0, A.kalcaZ], 'HumanoidRoot');
  ekle('pelvis', 'kok', [0, 0, 0], 'sacroiliac');
  ekle('lomber', 'pelvis', [-0.010 * H, 0, (O.lomberYuk - O.kalcaYuk) * H], 'vl3');
  ekle('torakal', 'lomber', [-0.006 * H, 0, (O.torakalYuk - O.lomberYuk) * H], 'vt10');
  ekle('gogus', 'torakal', [0.004 * H, 0, (O.gogusYuk - O.torakalYuk) * H], 'vt4');
  ekle('boyun', 'gogus', [-0.004 * H, 0, (O.boyunYuk - O.gogusYuk) * H], 'vc7');
  ekle('bas', 'boyun', [0.010 * H, 0, (O.basYuk - O.boyunYuk) * H], 'skullbase');
  for (const [s, Y] of [['L', 1], ['R', -1]]) {
    ekle(`klavikula${s}`, 'gogus', [O.skX * H, Y * O.skY * H, (O.skYuk - O.gogusYuk) * H], `${s.toLowerCase()}_sternoclavicular`);
    ekle(`omuz${s}`, `klavikula${s}`, [-O.skX * H, Y * (A.omuzY - O.skY * H), (O.omuzYuk - O.skYuk) * H - 0.012 * H], `${s.toLowerCase()}_shoulder`);
    ekle(`dirsek${s}`, `omuz${s}`, [0, 0, -A.ustKol], `${s.toLowerCase()}_elbow`);
    ekle(`onkol${s}`, `dirsek${s}`, [0, 0, 0], `${s.toLowerCase()}_radioulnar`);
    ekle(`bilek${s}`, `onkol${s}`, [0, 0, -A.onKol], `${s.toLowerCase()}_wrist`);
    ekle(`kalca${s}`, 'pelvis', [0, Y * A.kalcaY, 0], `${s.toLowerCase()}_hip`);
    ekle(`diz${s}`, `kalca${s}`, [0, 0, -A.uyluk], `${s.toLowerCase()}_knee`);
    ekle(`ayak${s}`, `diz${s}`, [0, 0, -A.baldir], `${s.toLowerCase()}_talocrural`);
    ekle(`parmak${s}`, `ayak${s}`, [A.mtpIleri, 0, -A.bilekZ * 0.72], `${s.toLowerCase()}_metatarsophalangeal_2`);
  }
  const ad = new Map(J.map((j, i) => [j.ad, i]));
  return { A, eklemler: J, indeks: ad };
}

/* ── HAREKET AÇIKLIĞI (ROM) ───────────────────────────────────────────────────────────────────────────────
 * Her serbestlik derecesi için [min, maks] derece; araştırma notu §9.1 (CDC Normal Joint ROM / Soucie vd.
 * 2011 [K9], AAOS [K11△], DSHS [K12]; omurga dağılımı §3.5). Sınır = okunan normatif değerlerin en
 * yükseği, yani bu tablo "sağlıklı bir insanın yapabileceği"dir. Giysi ve sahne kısıtları `romBirlestir`
 * ile DARALTILIR, genişletilemez. Gövde ve boyun satırları segmentlerin TOPLAMIDIR. */
export const ROM = Object.freeze({
  pelvis:  { egim: [-10, 15], yana: [-10, 10], donme: [-15, 15] },         // öneri sınırlar, yürüyüş genliklerinden [K28]
  govde:   { fleks: [-47, 76], yana: [-50, 50], donme: [-38, 38] },        // lomber + iki torakal (§3.5)
  boyun:   { fleks: [-60, 65], yana: [-45, 45], donme: [-80, 80] },        // boyun + baş [K12][K13]
  klavikula: { yukselme: [0, 13], protraksiyon: [-5, 5] },                 // [K21]; yükselme ≈ 0,07·θ
  omuz:    { yukselme: [0, 180], donme: [-90, 70] },                       // donme +: iç rotasyon [K11]
  dirsek:  { fleks: [0, 150] },                                            // [K9] (hiperekstansiyon ≤ 4,7° kullanılmaz)
  onkol:   { pron: [-91, 82] },                                            // +: pronasyon, −: supinasyon [K9]
  bilek:   { fleks: [-70, 80], sapma: [-30, 20] },                         // sapma +: radyal [K11][K12]
  kalca:   { fleks: [-30, 134], abd: [-30, 45], donme: [-45, 45] },        // donme +: iç [K9][K11]
  diz:     { fleks: [0, 142] },                                            // [K9]: yalnız tek yön
  ayak:    { dorsi: [-62, 20], inv: [-15, 35] },                           // dorsi −: plantar fleksiyon [K9][K11]
  parmak:  { eks: [-35, 65] },                                             // MTP [K36b△]
});
/* Diz düzken hamstring kalça fleksiyonunu kısar; normatif sayı okunamadı, öneri: diz < 20° iken ≤ 90° (§3.4). */
export const DUZ_DIZ_KALCA_SINIR = Object.freeze({ dizEsik: 20, kalcaMaks: 90 });
/* Omuzun yükselme sınırı DÜZLEME bağlıdır: kol öne ve yana 180°'ye kalkar ama geriye (ekstansiyon)
   ~60°'de, gövdenin önünden çaprazına ise gövde engeline kadar gider. [düzlem, en büyük yükselme]. */
export const OMUZ_KONI = Object.freeze([[-180, 35], [-135, 45], [-90, 60], [-45, 110], [0, 180], [90, 180], [135, 140], [180, 40]]);
export function omuzKoniSinir(duzlem, koni = OMUZ_KONI) {
  const d = ((duzlem + 540) % 360) - 180;
  for (let i = 0; i < koni.length - 1; i++) {
    const [a, ya] = koni[i], [b, yb] = koni[i + 1];
    if (d >= a && d <= b) return ya + (yb - ya) * (d - a) / (b - a);
  }
  return koni[koni.length - 1][1];
}
/** Bir ROM'u bir kısıt tablosuyla daraltır (kesişim): giysi bir eklemi genişletemez. */
export function romBirlestir(taban, kisit = {}) {
  const out = {};
  for (const [e, dofs] of Object.entries(taban)) {
    out[e] = {};
    for (const [d, [a, b]] of Object.entries(dofs)) {
      const k = kisit[e]?.[d];
      out[e][d] = k ? [Math.max(a, k[0]), Math.min(b, k[1])] : [a, b];
    }
  }
  if (kisit.omuzKoni) out.omuzKoni = kisit.omuzKoni;
  return Object.freeze(out);
}

/* Omurga hareketinin segmentlere dağılımı (araştırma notu §3.5, segment sınırlarının toplama oranı):
   fleksiyonun 2/3'ü lomberde (50 / 13 / 13), dönmenin çoğu torakalde (8 / 15 / 15). [lomber, T10, T4] */
export const OMURGA_PAY = Object.freeze({ fleks: [0.66, 0.17, 0.17], yana: [0.40, 0.30, 0.30], donme: [0.21, 0.395, 0.395] });
/* Boyun / baş (Occ–C1–C2): aksiyal dönmenin %63-73'ü C1-C2'de [K15], yani BAŞ ekleminde. [boyun, bas] */
export const BOYUN_PAY = Object.freeze({ fleks: [0.8, 0.2], yana: [0.89, 0.11], donme: [0.35, 0.65] });

/* Omuz kuşağı (araştırma notu §3.3): GH:ST ≈ 2,34-2,4:1 [K20][K21]; klavikula elevasyonu kol
   yükselmesinin ~0,07 katı ve en çok ~13° [K21], çoğu ilk 90°'de. Kuşak burada tek klavikula ekleminde
   temsil edilir: omuz noktasını kaldırır (kol başın üstüne kalkınca omuz çıkıntısı yükselir) ve öne
   yükselmede hafif protraksiyon verir. Kol YÖNÜ yine istenen yöndür: kuşak dönmesi omuz ekleminden
   çıkarılır, yani klavikula elin nereye gittiğini değiştirmez. */
export const KUSAK = Object.freeze({ esik: 0, klavYukselmeKat: 0.07, klavProtrKat: 0.03 });

/* ── POZ → YEREL DÖNMELER ─────────────────────────────────────────────────────────────────────────────── */
/* Sol tarafın tek eksenli dönmeleri; işaretler dosya başındaki sözleşmeye göre (her biri bir kez ölçüldü:
   `validate-insan` "işaret" bölümü her işareti uzuv ucunun gittiği yönle sınar). */
const SOL = {
  kalca: (f, a, r) => q.zincir(q.y(-f), q.x(a), q.z(-r)),
  diz: (f) => q.y(f),
  ayak: (d, i) => q.zincir(q.y(-d), q.x(-i)),
  parmak: (e) => q.y(-e),
  /* omuz küre sistemi: düzlem φ'de θ kadar yüksel (burulmasız en kısa salınım), sonra kendi ekseninde ψ */
  omuz: (duzlem, yuk, don) => q.zincir(q.z(-duzlem), q.x(yuk), q.z(duzlem), q.z(-don)),
  klavikula: (y, p) => q.zincir(q.z(-p), q.x(y)),
  dirsek: (f) => q.y(-f),
  onkol: (p) => q.z(-p),
  bilek: (f, s) => q.zincir(q.x(-f), q.y(-s)),
  /* gövde ve boyun: ISB (fleksiyon → yana eğilme → dönme). yana +: SOLA eğilme, donme +: SOLA dönme */
  omurga: (f, y, d) => q.zincir(q.y(f), q.x(-y), q.z(d)),
};
const yanli = (yan, qq) => (yan === 1 ? qq : q.ayna(qq));

/** Kol için (fleks, abd) yazımını küre sistemine çevirir. Fleks öne kaldırma, abd yana kaldırma. */
export function kolYonu(fleks = 0, abd = 0) {
  const d = [Math.cos(abd * RAD) * Math.sin(fleks * RAD), Math.sin(abd * RAD), -Math.cos(abd * RAD) * Math.cos(fleks * RAD)];
  const yuk = Math.acos(kis(-d[2], -1, 1)) * DER;
  const duzlem = yuk < 1e-6 ? 0 : Math.atan2(d[0], d[1]) * DER;
  return { duzlem, yukselme: yuk };
}

/**
 * POZ BİÇİMİ (eksik alan 0 sayılır; kollar ve bacaklar [sol, sağ]):
 * { kok: { x, y, z, yaw }, pelvis: { egim, yana, donme }, govde: { fleks, yana, donme }, boyun: { fleks, yana, donme },
 *   kol: [{ duzlem, yukselme | fleks, abd, donme, dirsek, pron, bilekFleks, bilekSapma, klavYukselme, klavProtr }, …],
 *   bacak: [{ fleks, abd, donme, diz, dorsi, inv, parmak }, …] }
 * Döner: { yerel: Map<eklem, kuaterniyon>, kirpma: [{ eklem, dof, istenen, uygulanan }] }.
 * Her açı ROM'a kırpılır ve kırpılan her değer KAYDEDİLİR: sessiz kırpma, hatanın görünmez olmasıdır.
 */
export function yerelDonmeler(poz = {}, rom = ROM) {
  const yerel = new Map(), kirpma = [];
  const k = (eklem, dof, deger, sinir) => {
    const x = deger ?? 0, [a, b] = sinir ?? rom[eklem][dof], y = kis(x, a, b);
    if (Math.abs(y - x) > 1e-6) kirpma.push({ eklem, dof, istenen: x, uygulanan: y });
    return y;
  };
  const P = poz.pelvis ?? {};
  yerel.set('kok', q.z(poz.kok?.yaw ?? 0));
  yerel.set('pelvis', SOL.omurga(k('pelvis', 'egim', P.egim), k('pelvis', 'yana', P.yana), k('pelvis', 'donme', P.donme)));
  const G = poz.govde ?? {};
  const gf = k('govde', 'fleks', G.fleks), gy = k('govde', 'yana', G.yana), gd = k('govde', 'donme', G.donme);
  ['lomber', 'torakal', 'gogus'].forEach((ad, i) =>
    yerel.set(ad, SOL.omurga(gf * OMURGA_PAY.fleks[i], gy * OMURGA_PAY.yana[i], gd * OMURGA_PAY.donme[i])));
  const B = poz.boyun ?? {};
  const bf = k('boyun', 'fleks', B.fleks), by = k('boyun', 'yana', B.yana), bd = k('boyun', 'donme', B.donme);
  yerel.set('boyun', SOL.omurga(bf * BOYUN_PAY.fleks[0], by * BOYUN_PAY.yana[0], bd * BOYUN_PAY.donme[0]));
  yerel.set('bas', SOL.omurga(bf * BOYUN_PAY.fleks[1], by * BOYUN_PAY.yana[1], bd * BOYUN_PAY.donme[1]));

  for (let i = 0; i < 2; i++) {
    const s = i === 0 ? 'L' : 'R', yan = i === 0 ? 1 : -1;
    const K = poz.kol?.[i] ?? {};
    let duzlem = K.duzlem, yuk = K.yukselme;
    if (yuk == null) ({ duzlem, yukselme: yuk } = kolYonu(K.fleks ?? 0, K.abd ?? 0));
    duzlem = duzlem ?? 0;
    yuk = k('omuz', 'yukselme', yuk, [0, Math.min(rom.omuz.yukselme[1], omuzKoniSinir(duzlem, rom.omuzKoni))]);
    const don = k('omuz', 'donme', K.donme);
    /* omuz kuşağı: verilmemişse ritimden türetilir */
    const fazla = Math.max(0, yuk - KUSAK.esik);
    const onePay = Math.max(0, Math.sin(duzlem * RAD));
    const ky = k('klavikula', 'yukselme', K.klavYukselme ?? fazla * KUSAK.klavYukselmeKat);
    const kp = k('klavikula', 'protraksiyon', K.klavProtr ?? fazla * KUSAK.klavProtrKat * onePay);
    const qKlav = SOL.klavikula(ky, kp);
    /* İSTENEN göğüs→kol dönmesi; klavikula onu taşıdığı için omuz ekleminin payı = klav⁻¹ · istenen */
    const qIst = SOL.omuz(duzlem, yuk, don);
    yerel.set(`klavikula${s}`, yanli(yan, qKlav));
    yerel.set(`omuz${s}`, yanli(yan, q.carp(q.ters(qKlav), qIst)));
    yerel.set(`dirsek${s}`, yanli(yan, SOL.dirsek(k('dirsek', 'fleks', K.dirsek))));
    yerel.set(`onkol${s}`, yanli(yan, SOL.onkol(k('onkol', 'pron', K.pron))));
    yerel.set(`bilek${s}`, yanli(yan, SOL.bilek(k('bilek', 'fleks', K.bilekFleks), k('bilek', 'sapma', K.bilekSapma))));

    const L = poz.bacak?.[i] ?? {};
    const dizF = k('diz', 'fleks', L.diz);
    const kalcaSinir = dizF < DUZ_DIZ_KALCA_SINIR.dizEsik ? [rom.kalca.fleks[0], Math.min(rom.kalca.fleks[1], DUZ_DIZ_KALCA_SINIR.kalcaMaks)] : rom.kalca.fleks;
    yerel.set(`kalca${s}`, yanli(yan, SOL.kalca(k('kalca', 'fleks', L.fleks, kalcaSinir), k('kalca', 'abd', L.abd), k('kalca', 'donme', L.donme))));
    yerel.set(`diz${s}`, yanli(yan, SOL.diz(dizF)));
    yerel.set(`ayak${s}`, yanli(yan, SOL.ayak(k('ayak', 'dorsi', L.dorsi), k('ayak', 'inv', L.inv))));
    yerel.set(`parmak${s}`, yanli(yan, SOL.parmak(k('parmak', 'eks', L.parmak))));
  }
  return { yerel, kirpma };
}

/** İleri kinematik: her eklemin dünya konumu ve dönmesi. `kokKonum` verilmezse poz.kok kullanılır. */
export function ileriKinematik(isk, yerel, kokKonum = [0, 0, 0]) {
  const dunya = new Map();
  for (const j of isk.eklemler) {
    const qy = yerel.get(j.ad) ?? q.bir();
    if (!j.ust) {
      dunya.set(j.ad, { p: v.topla(kokKonum, j.ofset), r: qy });
      continue;
    }
    const u = dunya.get(j.ust);
    dunya.set(j.ad, { p: v.topla(u.p, q.dondur(u.r, j.ofset)), r: q.norm(q.carp(u.r, qy)) });
  }
  return dunya;
}

/** Pozdan doğrudan dünya: kolaylık. */
export function pozla(isk, poz, rom = ROM) {
  const { yerel, kirpma } = yerelDonmeler(poz, rom);
  const K = poz.kok ?? {};
  return { dunya: ileriKinematik(isk, yerel, [K.x ?? 0, K.y ?? 0, K.z ?? 0]), yerel, kirpma };
}

/* ── TERS KİNEMATİK ───────────────────────────────────────────────────────────────────────────────────────
 * İki uzuvlu analitik çözüm. Dönüş değeri ANATOMİK AÇILARDIR (poz alanları), dönme değil: çözüm ROM'dan
 * ve aynı kırpma kaydından geçer, ve "ters dirsek" çözümü YAPISAL olarak üretilemez - dirsek menteşesi
 * yalnız tek yöne bükülür ve kolun burulması, ön kolun bu yönde kalacağı şekilde SEÇİLİR. */
function ikiUzuv(L1, L2, d) {
  const dd = kis(d, Math.abs(L1 - L2) + 1e-4, (L1 + L2) * 0.9995);
  const ic = Math.acos(kis((L1 * L1 + L2 * L2 - dd * dd) / (2 * L1 * L2), -1, 1));
  const alfa = Math.acos(kis((L1 * L1 + dd * dd - L2 * L2) / (2 * L1 * dd), -1, 1));
  return { bukum: 180 - ic * DER, alfa, dd };
}

/**
 * Kol IK. `hedef` el bileği konumu, `pol` dirseğin gitmesi istenen yön (dünya), hepsi verilen
 * `ustCerceve` (göğüs eklemi dünya dönmesi) ve `omuzKonum` ile. Sol için i=0, sağ için i=1.
 * Döner: { duzlem, yukselme, donme, dirsek, eksik } — eksik: hedefe ulaşılamayan mesafe (m).
 */
export function kolIK(A, i, omuzKonum, gogusR, hedef, pol = null) {
  const yan = i === 0 ? 1 : -1;
  const L1 = A.ustKol, L2 = A.onKol;
  /* göğüs çerçevesine geç; sağ tarafı sola aynala */
  const yereleAl = (w) => { const p = q.dondur(q.ters(gogusR), w); return [p[0], p[1] * yan, p[2]]; };
  const t = yereleAl(v.cikar(hedef, omuzKonum));
  const d = v.boy(t), tn = v.norm(t);
  const { bukum, alfa, dd } = ikiUzuv(L1, L2, d);
  /* varsayılan pol: dirsek GERİ, biraz DIŞA ve AŞAĞI - insan kolunun doğal düzlemi */
  let p = pol ? yereleAl(pol) : [-0.6, 0.35, -0.7];
  let pd = v.dik(p, tn);
  if (v.boy(pd) < 1e-6) pd = v.dik([-1, 0.3, -0.2], tn);
  pd = v.norm(pd);
  const dirsek = v.topla(v.olcek(tn, Math.cos(alfa) * L1), v.olcek(pd, Math.sin(alfa) * L1));
  const u = v.norm(dirsek);                       // üst kol yönü
  const elD = v.cikar(v.olcek(tn, dd), dirsek);   // ön kol vektörü
  /* üst kolun yerel tabanı: Z = −u, X = ön kolun üst kola dik bileşeni (dirsek fleksiyonu ön kolu yerel
     +X'e döndürür). Kol düzse X kendiliğinden belirsizdir: o zaman pol yönünün tersi (dirsek geride). */
  let X = v.dik(elD, u);
  if (v.boy(X) < 1e-5) X = v.dik(v.olcek(pd, -1), u);
  X = v.norm(X);
  const Z = v.olcek(u, -1), Y = v.capraz(Z, X);
  const qKol = q.tabandan(X, Y, Z);
  /* küre açılarına ayrıştır: salınım düzlem/yükselme, burulma donme */
  const { aci: burul, salinim } = q.burulma(qKol, [0, 0, 1]);
  const yon = q.dondur(salinim, [0, 0, -1]);
  const yukselme = Math.acos(kis(-yon[2], -1, 1)) * DER;
  const duzlem = yukselme < 1e-4 ? 0 : Math.atan2(yon[0], yon[1]) * DER;
  /* SOL.omuz = Rz(−φ)Rx(θ)Rz(φ)Rz(−ψ): salınım Rz(−φ)Rx(θ)Rz(φ) burulmasız olduğundan burulma Rz(−ψ) */
  return { duzlem, yukselme, donme: -burul, dirsek: bukum, eksik: Math.max(0, d - dd) };
}

/**
 * Bacak IK: `hedef` ayak bileği konumu, `pol` dizin gitmesi istenen yön (varsayılan: pelvisin önü).
 * Döner: { fleks, abd, donme, diz, eksik }. Diz menteşesi yalnız GERİ bükülür: baldır uyluğun arkasına
 * düşecek şekilde uyluğun burulması seçilir, yani ters diz yapısal olarak yoktur.
 */
export function bacakIK(A, i, kalcaKonum, pelvisR, hedef, pol = null) {
  const yan = i === 0 ? 1 : -1;
  const L1 = A.uyluk, L2 = A.baldir;
  const yereleAl = (w) => { const p = q.dondur(q.ters(pelvisR), w); return [p[0], p[1] * yan, p[2]]; };
  const t = yereleAl(v.cikar(hedef, kalcaKonum));
  const d = v.boy(t), tn = v.norm(t);
  const { bukum, alfa, dd } = ikiUzuv(L1, L2, d);
  let p = pol ? yereleAl(pol) : [1, 0.08, 0];
  let pd = v.dik(p, tn);
  if (v.boy(pd) < 1e-6) pd = v.dik([1, 0, 0], tn);
  pd = v.norm(pd);
  const diz = v.topla(v.olcek(tn, Math.cos(alfa) * L1), v.olcek(pd, Math.sin(alfa) * L1));
  const u = v.norm(diz);
  const baldir = v.cikar(v.olcek(tn, dd), diz);
  /* diz fleksiyonu baldırı yerel −X'e götürür → X = −(baldırın uyluğa dik bileşeni) */
  let X = v.olcek(v.dik(baldir, u), -1);
  if (v.boy(X) < 1e-5) X = v.dik(pd, u);
  X = v.norm(X);
  const Z = v.olcek(u, -1), Y = v.capraz(Z, X);
  const qU = q.tabandan(X, Y, Z);
  const sonuc = kardanKalca(qU);
  return { ...sonuc, diz: bukum, eksik: Math.max(0, d - dd) };
}
/** qU = Ry(−f)·Rx(a)·Rz(−r) ayrıştırması (sol taraf). */
export function kardanKalca(qU) {
  /* Z sütunu = R·ẑ = Ry(−f)Rx(a)ẑ = Ry(−f)(0, −sin a, cos a) = (−cos a sin f, −sin a, cos a cos f);
     f ve a buradan, r kalan Rz'den. */
  const Zs = q.dondur(qU, [0, 0, 1]);
  const a = Math.asin(kis(-Zs[1], -1, 1));
  const f = Math.atan2(-Zs[0], Zs[2]);
  const kalan = q.carp(q.ters(q.zincir(q.y(-f * DER), q.x(a * DER))), qU);   // = Rz(−r)
  const r = -2 * Math.atan2(kalan[2], kalan[3]) * DER;
  return { fleks: f * DER, abd: a * DER, donme: ((r + 540) % 360) - 180 };
}

/* ── YÜRÜYÜŞ ──────────────────────────────────────────────────────────────────────────────────────────────
 * Araştırma notu §9.2. Kalça, diz, ayak bileği: UCI "Multivariate Gait Data", 10 sağlıklı denek, 10 döngü
 * × 2 bacak ortalaması (ÖLÇÜLMÜŞ [K27]). Pelvis, omuz, dirsek: genlikleri okunmuş kaynaklardan
 * (pelvis [K28], kol [K31][K33][K34△]), fazları varsayım (SENTEZ). Döngü aynı tarafın topuk temasıyla
 * başlar; 21 nokta, %5 aralık; karşı taraf %50 kaydırılmış aynı eğridir.
 * Kalça açısı ANATOMİK pelvise göredir ve pelvis yürürken ~8,6° öne eğiktir (§5.4): bu eğim pelvise
 * GERÇEKTEN verilir ve gövde lomber ekstansiyonla dik tutulur. Yani uyluğun düşeye açısı kalça − eğimdir. */
export const YURUYUS_EGRI = {
  /*                0     5    10    15    20    25    30    35    40    45    50    55    60    65    70    75    80    85    90    95   100 */
  kalca:       [ 21.8, 21.6, 20.1, 17.3, 12.7,  8.2,  3.9,  0.2, -3.0, -5.9, -8.4, -9.7, -7.8, -0.5,  8.6, 16.9, 23.3, 27.2, 27.6, 24.5, 21.8],
  diz:         [  3.1,  7.8, 13.4, 17.4, 17.2, 15.4, 13.2, 11.1,  9.4,  8.3,  9.6, 14.6, 25.6, 42.9, 59.4, 67.9, 65.3, 53.6, 35.5, 14.5,  3.2],
  ayak:        [  3.8,  1.1, -1.5,  2.3,  5.3,  7.1,  8.3,  9.6, 10.8, 12.5, 14.3, 15.2, 11.9, -0.2, -9.8, -4.5,  1.4,  4.7,  4.4,  2.5,  3.7],
  pelvisEgim:  [  9.5,  9.0,  8.2,  7.7,  7.4,  7.7,  8.2,  9.0,  9.5,  9.8,  9.5,  9.0,  8.2,  7.7,  7.4,  7.7,  8.2,  9.0,  9.5,  9.8,  9.5],
  pelvisObl:   [  2.9,  4.0,  4.7,  4.9,  4.7,  4.0,  2.9,  1.5,  0.0, -1.5, -2.9, -4.0, -4.7, -4.9, -4.7, -4.0, -2.9, -1.5,  0.0,  1.5,  2.9],   // aynı taraf yukarı +
  pelvisRot:   [  6.0,  5.7,  4.9,  3.5,  1.9,  0.0, -1.9, -3.5, -4.9, -5.7, -6.0, -5.7, -4.9, -3.5, -1.9,  0.0,  1.9,  3.5,  4.9,  5.7,  6.0],   // aynı taraf öne +
  omuz:        [-21.0,-20.3,-18.1,-14.8,-10.6, -6.0, -1.4,  2.8,  6.1,  8.3,  9.0,  8.3,  6.1,  2.8, -1.4, -6.0,-10.6,-14.8,-18.1,-20.3,-21.0],   // fleksiyon +
  dirsek:      [ 23.0, 23.6, 25.3, 27.9, 31.3, 35.0, 38.7, 42.1, 44.7, 46.4, 47.0, 46.4, 44.7, 42.1, 38.7, 35.0, 31.3, 27.9, 25.3, 23.6, 23.0],
};
/** Periyodik Catmull-Rom ara değer; u ∈ [0, 1). */
export function egriOku(dizi, u) {
  const n = dizi.length - 1;           // son nokta ilkin tekrarı
  const x = (((u % 1) + 1) % 1) * n, i = Math.floor(x), t = x - i;
  const p = (k) => dizi[((k % n) + n) % n];
  const p0 = p(i - 1), p1 = p(i), p2 = p(i + 1), p3 = p(i + 2);
  return 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t * t * t);
}

/**
 * Yürüyüş pozu. `faz` sol ayağın döngüsündeki yeri [0, 1); sağ ayak yarım döngü geridedir.
 * `siddet` adımın büyüklüğü (1 = olağan hız ~1,3 m/s; açılar kalça/diz/omuz için doğrusal ölçeklenir,
 * yavaş yürüyüşte genlikler küçülür - araştırma notu §5'teki hız etkisi).
 * KÖK yatayı ve yüksekliği burada verilmez: basan ayağın kaymaması için `yuruyusKok` ile çözülür.
 */
/* ADIM BOYU KALİBRASYONU. UCI eğrisi koşu bandında, hızı bilinmeyen bir yürüyüştür ve topuk temasındaki kalça
   fleksiyonu (21,8°) yer yürüyüşünün tipik değerinin altındadır. Bu iskelette eğri olduğu gibi kullanılınca adım
   boyu boyun 0,32'si çıkıyor; ölçülen değer kendi seçtiği hızda (1,45 m/s) 0,43'tür ([K28], §5.2) ve kısa adım
   aynı hızda ~140 adım/dk'lık "telaşlı" bir kadans verir. Eğrinin BİÇİMİ korunur, kalça genliği ortalaması
   etrafında `KALCA_KAZANC` kadar büyütülür; `validate-insan` siddet = 1'de adım/boy'u 0,43 ± 0,03 ile sınar. */
export const KALCA_ORT = 6.1, KALCA_KAZANC = 1.38;
export function yuruyusAcilari(faz, { siddet = 1, kolSalinim = 1, govdeOne = 2, dorsiEk = null } = {}) {
  const E = YURUYUS_EGRI, s = siddet;
  /* pelvis sol tarafın döngüsünden okunur; işaretler bu modelin sözleşmesine çevrilir:
     oblikite "sol yukarı +" → yana (sola eğilme +, sol kalça AŞAĞI) = −obl;
     rotasyon "sol öne +" → donme (sola dönme +, sol kalça GERİ) = −rot. */
  const egim = egriOku(E.pelvisEgim, faz);
  const pYan = -egriOku(E.pelvisObl, faz) * s, pDon = -egriOku(E.pelvisRot, faz) * s;
  const bacak = [0, 0.5].map((o, i) => {
    const u = faz + o, yan = i === 0 ? 1 : -1;
    const dizO = egriOku(E.diz, u), uu = ((u % 1) + 1) % 1;
    return {
      fleks: KALCA_ORT + (egriOku(E.kalca, u) - KALCA_ORT) * KALCA_KAZANC * (0.5 + 0.5 * s) + (1 - s) * 4,
      diz: 3 + (dizO - 3) * (0.8 + 0.2 * s),
      dorsi: egriOku(E.ayak, u) * (0.6 + 0.4 * s) + (dorsiEk ? dorsiEk(u) : 0),
      /* ayak parmakları itme evresinde (topuk kalkınca, %45-62) bükülür: burun yerde kalır */
      parmak: uu > 0.42 && uu < 0.64 ? 30 * Math.sin(Math.PI * (uu - 0.42) / 0.22) : 0,
      /* PELVİS DÖNERKEN AYAK DÖNMEZ. Basan ayak yere sabittir; leğenin düşey eksende dönmesi ve yana
         düşmesi uyluğun ÜSTÜNDE olur, yani kalçada eşit ve ters bir dönme/açılma olarak görünür.
         Bunu yapmamak basan ayağı her adımda ±6° döndürüyor ve yana kaydırıyordu. */
      donme: yan * pDon, abd: yan * pYan,
    };
  });
  /* kol: `E.omuz` AYNI TARAFIN bacak döngüsüne göre yazılıdır (topuk temasında aynı taraf kol geride), yani
     sol kol sol bacağın fazını okur ve kendiliğinden sağ bacakla birlikte öne gelir. Burada bir de yarım
     faz kaydırmak (ilk yazımda yapıldı) kolu bacakla AYNI yöne sallıyordu - ölçüldü, düzeltildi.
     Dönme ve pronasyon küçük ve sabit: sarkan kolda avuç uyluğa, başparmak öne bakar. */
  const kol = [0, 0.5].map((o) => {
    const u = faz + o;
    return { fleks: egriOku(E.omuz, u) * s * kolSalinim + 4, abd: 7, donme: 4, dirsek: egriOku(E.dirsek, u) * (0.7 + 0.3 * s), pron: 8 };
  });
  return {
    pelvis: { egim, donme: pDon, yana: pYan },
    /* gövde: pelvisin öne eğimi lomber ekstansiyonla dengelenir (gövde dik), pelvisin tersine döner
       (omuz-leğen karşı dönmesi, ROM ~12,5° [K28]) ve yana düşmeyi dengeler; baş ufka bakar */
    govde: { fleks: govdeOne - egim, donme: -pDon * 1.1, yana: -pYan * 0.8 },
    boyun: { donme: pDon * 0.8, yana: -pYan * 0.2, fleks: -govdeOne * 0.5 },
    kol, bacak,
  };
}

/** Ayağın yere değen noktaları (ayak eklemi çerçevesinde): topuk, ayak tabanı başı (MTP altı), burun. */
export function ayakNoktalari(A) {
  return {
    topuk: [-A.topukGeri, 0, -A.bilekZ],
    tarak: [A.mtpIleri, 0, -A.bilekZ],
    burun: [A.burunIleri, 0, -A.bilekZ * 0.92],
  };
}
/** Bir ayağın dünyadaki en alçak temas noktası (parmak eklemini de hesaba katar). */
export function ayakTemas(isk, dunya, s) {
  const A = isk.A, N = ayakNoktalari(A);
  const ay = dunya.get(`ayak${s}`), pm = dunya.get(`parmak${s}`);
  const topuk = v.topla(ay.p, q.dondur(ay.r, N.topuk));
  const tarak = v.topla(ay.p, q.dondur(ay.r, N.tarak));
  const burun = v.topla(pm.p, q.dondur(pm.r, v.cikar(N.burun, isk.eklemler[isk.indeks.get(`parmak${s}`)].ofset)));
  let enAd = 'topuk'; for (const [ad, p] of [['tarak', tarak], ['burun', burun]]) if (p[2] < (enAd === 'topuk' ? topuk : enAd === 'tarak' ? tarak : burun)[2]) enAd = ad;
  const en = enAd === 'topuk' ? topuk : enAd === 'tarak' ? tarak : burun;
  return { topuk, tarak, burun, en, enAd };
}

/* Duruş evresi döngünün ~%60'ıdır (araştırma §5); iki çift destek (%0-10 ve %50-60) yükün bir ayaktan
   ötekine geçtiği yerdir. Yükü taşıyan ayak FAZDAN bilinir, yükseklikten tahmin edilmez: salınan ayağın
   burnu yere birkaç mm yaklaştığında onu "basan" sanmak kökü geriye yürütüyordu (ölçüldü). Geçiş, çift
   desteğin ortasında. */
export const DURUS_ORANI = 0.6;
export function yukTasiyan(faz) { const u = ((faz % 1) + 1) % 1; return u >= 0.05 && u < 0.55 ? 'L' : 'R'; }

/**
 * YÜRÜYÜŞ ÇÖZÜMÜ (bir kez, kurulumda): açılar eğriden gelir ama KÖKÜN hareketi BASAN AYAKTAN çıkar.
 * Kök sabit tutulup açılar döngü boyunca uygulanır, her fazda iki ayağın en alçak temas noktası ölçülür:
 *   - kök yüksekliği: en alçak temas noktası tam zemine (z = 0) oturacak kadar;
 *   - kök ilerlemesi: o fazda yükü taşıyan ayağın (daha alçak olan) yatay olarak YERİNDE kalacağı kadar.
 * Böylece ayak kayması bir varsayım değil, kurulumun sonucudur; kalan kayma doğrulayıcıda ölçülür.
 * Döner: { adim (bir tam döngüde alınan yol, m), kokX(faz), kokZ(faz), ofsetX(faz) } — ofsetX, düzgün
 * ilerleyen bir yol üstündeki kökün düzgünlükten sapması (kök gerçekte basma ortasında hızlanır).
 */
export function yuruyusCoz(isk, secenek = {}, N = 240) {
  const A = isk.A;
  /* SALINIMDA AYAK UCU YERE SÜRTMEZ. Ortalama eğriler ortalama bir bacağındır; bu iskeletin ayak ve baldır
     oranlarıyla orta salınımda burun yere değebiliyor (ölçüldü: 0 mm). İnsanda en küçük burun açıklığı
     ~1-2 cm'dir (araştırma §5). Eksik kalan açıklık, salınım evresine yayılmış küçük bir dorsifleksiyon
     ekiyle kapatılır ve bu ek ROM içinde kalır; ne kadar eklendiği `dorsiEkMaks` olarak raporlanır. */
  const M = 48, ek = new Array(M + 1).fill(0);
  const dorsiEk = (u) => { const x = (((u % 1) + 1) % 1) * M, i = Math.floor(x), t = x - i; return ek[i] * (1 - t) + ek[i + 1] * t; };
  const hedefAciklik = 0.015 * A.boy / 1.75;
  let kayit = null, kokZ = null;
  for (let tur = 0; tur < 6; tur++) {
    kayit = [];
    for (let k = 0; k < N; k++) {
      const faz = k / N;
      const { dunya } = pozla(isk, yuruyusAcilari(faz, { ...secenek, dorsiEk }));
      kayit.push({ faz, L: ayakTemas(isk, dunya, 'L'), R: ayakTemas(isk, dunya, 'R') });
    }
    kokZ = kayit.map((r) => A.kalcaZ - Math.min(r.L.en[2], r.R.en[2]));
    let degisti = false;
    for (let m = 0; m <= M; m++) {
      const u = m / M;
      if (u < 0.72 || u > 0.95) continue;           // orta salınım: parmak yerden yeni kalkarken (%60-72) burnun yere yakın olması doğaldır
      const k = Math.round(u * N) % N, r = kayit[k];
      const yerden = r.L.burun[2] - (A.kalcaZ - kokZ[k]);
      if (yerden < hedefAciklik) {
        const gerek = Math.asin(kis((hedefAciklik - yerden) / A.burunIleri, 0, 0.5)) * DER;
        for (let j = Math.max(0, m - 3); j <= Math.min(M, m + 3); j++) ek[j] = Math.min(18, ek[j] + gerek * (1 - Math.abs(j - m) / 4));
        degisti = true;
      }
    }
    if (!degisti) break;
  }
  /* ilerleme: yükü taşıyan ayağın YERE DEĞEN NOKTASI (topuk, tarak ya da burun - hangisi en alçaksa)
     yatayda sabit kalsın → kök, o noktanın köke göre geri gidişi kadar ilerler. Aynı nokta iki karede
     karşılaştırılır; noktanın kimliği topuktan tarağa geçerken değişmesi bir kayma sayılmaz. Yanal (y)
     yön de aynı şekilde çözülür: gövde basan ayağın üstüne yatar. */
  const kokX = [0], kokY = [0];
  const fark = (a, b) => { const s = yukTasiyan(b.faz), n = b[s].enAd; return [-(b[s][n][0] - a[s][n][0]), -(b[s][n][1] - a[s][n][1])]; };
  for (let k = 1; k < N; k++) { const [dx, dy] = fark(kayit[k - 1], kayit[k]); kokX.push(kokX[k - 1] + dx); kokY.push(kokY[k - 1] + dy); }
  const [sx, sy] = fark(kayit[N - 1], kayit[0]);
  const adim = kokX[N - 1] + sx, yanKayma = kokY[N - 1] + sy;
  const ofsetX = kokX.map((x, k) => x - adim * (k / N)), ofsetY = kokY.map((y, k) => y - yanKayma * (k / N));
  const ortX = ofsetX.reduce((a, b) => a + b, 0) / N, ortY = ofsetY.reduce((a, b) => a + b, 0) / N;
  const oku = (dizi) => (faz) => { const x = (((faz % 1) + 1) % 1) * N, i = Math.floor(x), t = x - i; return dizi[i] * (1 - t) + dizi[(i + 1) % N] * t; };
  return { adim, yanKayma, kokZ: oku(kokZ), ofsetX: oku(ofsetX.map((x) => x - ortX)), ofsetY: oku(ofsetY.map((y) => y - ortY)),
    dorsiEk, dorsiEkMaks: Math.max(...ek), kayit, N, secenek: { ...secenek, dorsiEk } };
}

/** Çözülmüş yürüyüşten bir fazın tam pozu: `ilerleme` kökün yol boyunca aldığı mesafe (m). */
export function yuruyusPozu(isk, Y, faz, ilerleme = null) {
  const A = isk.A;
  const poz = yuruyusAcilari(faz, Y.secenek);
  const x = (ilerleme ?? Y.adim * faz) + Y.ofsetX(faz);
  poz.kok = { x, y: Y.ofsetY(faz), z: Y.kokZ(faz) - A.kalcaZ };
  return poz;
}

/* ── DENETİM YARDIMCILARI (validate-insan ve tüketicilerin kendi testleri için) ─────────────────────── */
/** Dizin ve dirseğin DOĞRU yöne büküldüğünü dünya konumlarından ölçer: dönüş değeri işaretli mesafe (m);
 *  pozitif = doğru taraf. Diz: ayak bileği, kalça→diz doğrusunun pelvis-ön yönüne göre ARKASINDA olmalı;
 *  dirsek: bilek, omuz→dirsek doğrusunun göğüs-ön yönüne göre ÖNÜNDE (dirsek bükülüyken). */
export function bukulmeYonu(isk, dunya) {
  const out = {};
  for (const s of ['L', 'R']) {
    const k = dunya.get(`kalca${s}`).p, d = dunya.get(`diz${s}`).p, a = dunya.get(`ayak${s}`).p;
    const ileri = q.dondur(dunya.get(`kalca${s}`).r, [1, 0, 0]);
    const ust = v.norm(v.cikar(d, k));
    out[`diz${s}`] = -v.nokta(v.dik(v.cikar(a, d), ust), ileri);
    const o = dunya.get(`omuz${s}`).p, e = dunya.get(`dirsek${s}`).p, b = dunya.get(`bilek${s}`).p;
    const kolIleri = q.dondur(dunya.get(`omuz${s}`).r, [1, 0, 0]);
    out[`dirsek${s}`] = v.nokta(v.dik(v.cikar(b, e), v.norm(v.cikar(e, o))), kolIleri);
  }
  return out;
}
/** Segment boyları poz değişince sabit kalmalı (sert gövde): eklemler arası mesafeler. */
export function segmentBoylari(isk, dunya) {
  const out = {};
  for (const j of isk.eklemler) if (j.ust) out[j.ad] = v.boy(v.cikar(dunya.get(j.ad).p, dunya.get(j.ust).p));
  return out;
}

/** Eli bir dünya noktasına götürür: kol IK'sını, klavikula ritmi omuz noktasını oynattığı için birkaç kez
 *  tekrarlar ve sonucu `poz.kol[i]`'ye yazar. Döner: kalan hata (m). */
export function kolHedefle(isk, poz, i, hedef, pol = null, rom = ROM) {
  const s = i === 0 ? 'L' : 'R';
  let hata = Infinity;
  poz.kol = poz.kol ?? [{}, {}];
  for (let t = 0; t < 4; t++) {
    const { dunya } = pozla(isk, poz, rom);
    const c = kolIK(isk.A, i, dunya.get(`omuz${s}`).p, dunya.get('gogus').r, hedef, pol);
    const K = poz.kol[i] ?? {};
    poz.kol[i] = { ...K, duzlem: c.duzlem, yukselme: c.yukselme, donme: c.donme, dirsek: c.dirsek, fleks: undefined, abd: undefined };
    hata = v.boy(v.cikar(pozla(isk, poz, rom).dunya.get(`bilek${s}`).p, hedef));
    if (hata < 1e-4) break;
  }
  return hata;
}
/** Ayak bileğini bir dünya noktasına götürür (bacak IK) ve `poz.bacak[i]`'ye yazar. Döner: kalan hata (m). */
export function bacakHedefle(isk, poz, i, hedef, pol = null, rom = ROM) {
  const s = i === 0 ? 'L' : 'R';
  poz.bacak = poz.bacak ?? [{}, {}];
  const { dunya } = pozla(isk, poz, rom);
  const c = bacakIK(isk.A, i, dunya.get(`kalca${s}`).p, dunya.get('pelvis').r, hedef, pol);
  poz.bacak[i] = { ...(poz.bacak[i] ?? {}), fleks: c.fleks, abd: c.abd, donme: c.donme, diz: c.diz };
  return v.boy(v.cikar(pozla(isk, poz, rom).dunya.get(`ayak${s}`).p, hedef));
}

/**
 * Yürüyüşü ölçer (doğrulayıcı ve ayar için). Kök, `yuruyusCoz`un verdiği gibi ilerletilir; her karede
 * iki ayağın temas noktaları dünyada izlenir.
 *   kaymaMm      yükü taşıyan ayağın yerdeki noktasının bir karede yatay kayması (en büyük)
 *   burunAcikMm  salınımdaki ayağın burnunun yerden en küçük yüksekliği (insanda ~1-2 cm; araştırma §5)
 *   batmaMm      herhangi bir temas noktasının zemin altına inmesi (en büyük)
 */
export function yuruyusOlc(isk, Y, N = 360) {
  const A = isk.A;
  let kayma = 0, burunMin = Infinity, batma = 0, onceki = null;
  for (let k = 0; k <= N; k++) {
    const faz = k / N;
    const poz = yuruyusPozu(isk, Y, faz % 1, Y.adim * faz);
    const { dunya } = pozla(isk, poz);
    const T = { L: ayakTemas(isk, dunya, 'L'), R: ayakTemas(isk, dunya, 'R') };
    const destek = yukTasiyan(faz);
    for (const s of ['L', 'R']) for (const n of ['topuk', 'tarak', 'burun']) batma = Math.max(batma, -T[s][n][2]);
    /* orta salınım (döngünün %70-95'i): burnun yere en çok yaklaştığı yer (MTC) burasıdır; ayak parmağı
       yerden kalkarken (%60-70) burnun birkaç mm'de olması doğaldır ve sayılmaz */
    for (const [s, o] of [['L', 0], ['R', 0.5]]) { const u = (((faz + o) % 1) + 1) % 1; if (u > 0.70 && u < 0.95) burunMin = Math.min(burunMin, T[s].burun[2]); }
    if (onceki && onceki.destek === destek) {
      const n = T[destek].enAd, a = T[destek][n], b = onceki.T[destek][n];
      if (a[2] < 0.003 && b[2] < 0.003) kayma = Math.max(kayma, Math.hypot(a[0] - b[0], a[1] - b[1]));
    }
    onceki = { T, destek };
  }
  return { kaymaMm: kayma * 1000, burunAcikMm: burunMin * 1000, batmaMm: batma * 1000, adim: Y.adim };
}

/**
 * Başka bir rige (astronot giysisi gibi kendi düğüm ağacı olan figürler) omuz dönmesi vermek için:
 * kolun YÖNÜ verilir (birim vektör, ebeveyn çerçevesinde, sarkık kol = (0, 0, −1)), kendi ekseninde
 * iç rotasyon `donIc` derece. Döner [x, y, z, w]. `yan` 1 sol, −1 sağ; yön SOL tarafın çerçevesinde
 * verilir (sağ için y'si aynalanmış). Kendi ekseninde dönme HER ZAMAN en son ve kolun ekseni
 * etrafındadır: fleksiyondan önce uygulanan bir "dönme" kol kalkınca yatay açılmaya dönüşür.
 */
export function omuzDonmesi(yon, donIc = 0, yan = 1) {
  const d = v.norm(yon);
  const yuk = Math.acos(kis(-d[2], -1, 1)) * DER;
  const duzlem = yuk < 1e-6 ? 0 : Math.atan2(d[0], d[1]) * DER;
  return yanli(yan, SOL.omuz(duzlem, yuk, donIc));
}
