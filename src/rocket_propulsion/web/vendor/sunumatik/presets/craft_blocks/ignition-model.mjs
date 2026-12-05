// ignition-model.mjs — Motor ateşleme geçici rejimi: DOM'suz, THREE'siz saf çekirdek.
//
// craft-effects.mjs bu modülden okur; scripts/validate-engine-fx.mjs sınar.
// Her durum, ateşleme kenarından bu yana geçen süre (igT) ve tohumun SAF
// fonksiyonudur — kare hızı, dt dizisi ya da önceki kareler sonucu değiştirmez.
//
// ─── NEDEN (eski sürüm "karikatür" okunuyordu, 29.09.2026) ─────────────────
// Eski çizelge 55 ms'de tepe flaş, ~70 ms'de tam basınç, düz beyaz bir basınç
// HALKASI ve küre kabuğuna eşit dağılmış yuvarlak kıvılcımlar kullanıyordu:
// ateşleme bir "BAM" gibi okunuyordu. Gerçek sıvı yakıtlı motorun devreye
// girmesi saniyeler sürer ve yakıtça zengin başlar (Everyday Astronaut, "How
// to start a rocket engine": RS-25 ~5 s'de tam güç, başlangıç yakıtça zengin
// — bu oturumda sayfa özetinden okundu, birincil NASA belgesinden DEĞİL).
// Şok elmasları ancak oda basıncı dış basıncın yeterince üstüne çıkınca
// belirir; ilk elmasa uzaklık x ≈ 0,67·D₀·√(P₀/P₁) (Wikipedia "Shock
// diamond") — basınç yükseldikçe elmas dizisi ağızdan UZAKLAŞIR.
//
// ─── MODEL (illüstratif; süre ~4× sıkıştırılmış) ───────────────────────────
//   0.000–0.10  ignitör: ağızda küçük, kısa flaş; kıvılcımlar AKIŞ YÖNÜNDE
//               çizgi olarak savrulur (atmosferde sürüklenmeyle yavaşlar,
//               vakumda p = v·t düz uçar)
//   0.06–0.35   yakıtça zengin, düşük basınçlı başlangıç: kısa, geniş, tembel,
//               turuncu alev; ağızdan alev/is bulutları puflar (atmosferde
//               yavaşlayıp dumana döner, vakumda serbest genleşip söner)
//   0.38–1.15   basınç rampası; plüm sertleşir, çekirdek ısınır, şok elmasları
//               basınçla birlikte belirir
//   1.15 →      kararlı yanma
// Tam ekran flaş, halka, "patlama" yok. Hızlar ve renkler illüstratiftir.
//
// ─── ATEŞLEYİCİ TÜRÜ ───────────────────────────────────────────────────────
//   'piro'    — piroteknik/kıvılcımlı ateşleyici (varsayılan): kıvılcım çizgileri
//   'tea-teb' — trietilalüminyum–trietilboran (Falcon 9 Merlin). Wikipedia
//               "Triethylborane" (29.09.2026 okundu): TEB güçlü piroforiktir ve
//               "bor bileşiklerine özgü elma yeşili alevle" yanar; Merlin motorları
//               TEA-TEB'i 1. ve 2. kademe ateşleyicisi olarak kullanır. Sıvı ve
//               piroforik olduğu için KATI KIVILCIM ÜRETMEZ → kıvılcım yok; ilk
//               alev ve ilk puflar yeşil, ana yanma başlayınca turuncuya döner.
//               Yeşil evrenin SÜRESİ (~0,3 s) kaynaktan değil, illüstratiftir.

export const clamp01 = (x) => Math.min(1, Math.max(0, x));
export const smoothstep = (a, b, x) => {
  const t = clamp01((x - a) / (b - a));
  return t * t * (3 - 2 * t);
};

export function mulberry32(a) {
  return function () {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export const IGNITORLER = Object.freeze(['piro', 'tea-teb']);

export const ATESLEME = Object.freeze({
  // ignitör flaşı: tepe 35 ms, 12 ms yükseliş, 55 ms sönüm (koşu başına bir kez)
  flas: Object.freeze({ tepe: 0.035, yukselis: 0.012, sonum: 0.055, bitis: 0.35 }),
  // oda basıncı (gaz oranı): yakıtça zengin plato + ana rampa
  plato: 0.22, platoBas: 0.06, platoSon: 0.18,
  rampaBas: 0.38, rampaSon: 1.15,
  // plüm sertliği (yakıtça zengin → kararlı): 0 tembel/turuncu, 1 kararlı
  sertBas: 0.30, sertSon: 1.10,
  // TEA-TEB yeşil payı: 20 ms'de dolar, 0,12 s tutar, sonra söner; 0,6 s'de tam 0.
  yesil: Object.freeze({ yukselis: 0.02, plato: 0.12, sonum: 0.10, bitis: 0.60 }),
  kivilcim: Object.freeze({ n: 44, dogumSon: 0.26, omurMin: 0.22, omurMax: 0.55, pozlama: 0.028 }),
  bulut: Object.freeze({ n: 34, dogumBas: 0.07, dogumSon: 0.48 }),
  // Bu süreden sonra geçici öğeler çizilmez. 1,8 s iken son puflar hâlâ
  // %2,5 örtücülükteydi ve duman 'pat' diye kayboluyordu (doğrulayıcı yakaladı).
  sure: 2.4,
});

// ─── KATI YAKITLI MOTOR ('kati') ──────────────────────────────────────────
// APCP (amonyum perklorat + alüminyum tozu + HTPB) — GEM 63'ün yakıtı
// (Wikipedia "GEM 63"). Sıvı motorun yakıtça zengin, yavaş rampası YOKTUR:
// ateşleyici tüm tane yüzeyini tutuşturur, alev yayılır, oda dolar
// (tutuşma → alev yayılması → oda dolması; evreler arama özetinden okundu,
// büyük bir iticinin toplam süresi kaynaktan OKUNMADI). Rampa süresi
// (0,02–0,35 s) illüstratiftir. Egzozdaki alüminyum oksit parçacıkları
// (Wikipedia "APCP": ~3 000 K'de bile sıvı Al damlacıkları) plümü parlak ve
// opak, dumanı BEYAZ yapar; HCl havadaki nemi yoğuşturup izi güçlendirir.
export const KATI_ATESLEME = Object.freeze({ rampaBas: 0.02, rampaSon: 0.35 });

/** Oda basıncı / gaz — igT'nin tekdüze artan fonksiyonu, 0'dan 1'e, aşımsız.
 *  tip 'kati': yakıtça zengin plato yok, hızlı tek rampa. */
export function basincProfili(igT, tip) {
  if (tip === 'kati') return smoothstep(KATI_ATESLEME.rampaBas, KATI_ATESLEME.rampaSon, igT);
  const A = ATESLEME;
  return A.plato * smoothstep(A.platoBas, A.platoSon, igT)
       + (1 - A.plato) * smoothstep(A.rampaBas, A.rampaSon, igT);
}

/** 0 = yakıtça zengin tembel alev, 1 = kararlı sert huzme. Katı motorda
 *  yakıtça zengin evre yoktur → hep 1. */
export const sertlik = (igT, tip) => (tip === 'kati' ? 1 : smoothstep(ATESLEME.sertBas, ATESLEME.sertSon, igT));

/** İgnitör flaşı zarfı, tepe 1 (C0-sürekli), igT > bitis'te tam 0. */
export function ignitorFlasi(igT) {
  const F = ATESLEME.flas;
  if (!(igT >= 0) || igT > F.bitis) return 0;
  const d = igT - F.tepe;
  return d < 0 ? Math.exp(-((d / F.yukselis) ** 2)) : Math.exp(-d / F.sonum);
}

/** Alev renginde TEA-TEB (bor) yeşilinin payı 0..1; 'piro' için hep 0. */
export function yesilPay(igT, ignitor = 'piro') {
  if (ignitor !== 'tea-teb' || !(igT >= 0)) return 0;
  const Y = ATESLEME.yesil;
  if (igT >= Y.bitis) return 0;
  const yuk = smoothstep(0, Y.yukselis, igT);
  const son = igT < Y.plato ? 1 : Math.exp(-(igT - Y.plato) / Y.sonum);
  return yuk * son * (1 - smoothstep(Y.bitis - 0.15, Y.bitis, igT));
}

// Ortam kuralı: atmosferde parçacıklar sürüklenmeyle yavaşlar (τ), vakumda
// sürüklenme YOKTUR → τ = ∞, konum v·t (doğrulayıcı p(2t) = 2·p(t) sınar).
const SURUKLENME = Object.freeze({ atmosfer: 0.22, kati: 0.22, vakum: Infinity, hover: Infinity });
const BULUT_SURUK = Object.freeze({ atmosfer: 0.35, kati: 0.35, vakum: Infinity, hover: Infinity });
/** Atmosferde çalışan tipler (sürüklenme, kaldırma, duman). */
export const havali = (tip) => tip === 'atmosfer' || tip === 'kati';

/** Kıvılcımlar: akış yönünde (−X) koni içinde, birimler "plüm boyu" L.
 *  TEA-TEB sıvı ve piroforiktir: katı kıvılcım yok → boş dizi. */
export function kivilcimlar(seed, tip = 'atmosfer', ignitor = 'piro') {
  if (ignitor === 'tea-teb') return [];
  const K = ATESLEME.kivilcim;
  const r = mulberry32(((seed | 0) * 7919 + 13) || 1);
  const koni = havali(tip) ? 0.42 : 0.85;             // yarı açı (rad)
  const cMin = Math.cos(koni);
  return Array.from({ length: K.n }, () => {
    const c = cMin + (1 - cMin) * r();                   // cos θ düzgün → katı açıda düzgün
    const s = Math.sqrt(1 - c * c), a = r() * Math.PI * 2;
    const hiz = 1.4 + 3.2 * r() ** 1.5;                  // L/s
    return {
      dogum: K.dogumSon * r() ** 1.4,                    // çoğu ilk anlarda
      omur: K.omurMin + (K.omurMax - K.omurMin) * r(),
      v: [-c * hiz, s * Math.cos(a) * hiz, s * Math.sin(a) * hiz],
      tau: SURUKLENME[tip] ?? Infinity,
    };
  });
}

/** Bir parçacığın yaşı a'daki yer değiştirmesi (sürüklenmeli ya da düz). */
export function yerDegistirme(v, tau, a) {
  const k = Number.isFinite(tau) ? tau * (1 - Math.exp(-a / tau)) : a;
  return [v[0] * k, v[1] * k, v[2] * k];
}

/** Kıvılcım görünürlüğü ve sıcaklığı: yaş a'da (0..1, 0..1). */
export function kivilcimDurumu(k, a) {
  if (a < 0 || a > k.omur) return { parlak: 0, T: 0 };
  const x = a / k.omur;
  return { parlak: (1 - x) ** 1.5, T: 1.0 * Math.exp(-2.2 * x) + 0.18 };
}

/** Alev/is bulutları: ağızdan puflayan yakıtça zengin gaz. Konum L (plüm boyu)
 *  biriminde; yarıçap AĞIZ YARIÇAPI biriminde — puf motor ölçeğindedir, plüm
 *  ölçeğinde değil (ilk denemede L ile ölçeklenince ateş topuna dönüştü). */
export function bulutlar(seed, tip = 'atmosfer') {
  const B = ATESLEME.bulut;
  const r = mulberry32(((seed | 0) * 104729 + 71) || 1);
  const atm = havali(tip), kati = tip === 'kati';
  const koni = atm ? 0.55 : 0.90;                        // akışla sürüklenir, dudaktan az taşar
  const cMin = Math.cos(koni);
  return Array.from({ length: B.n }, (_, i) => {
    const c = cMin + (1 - cMin) * r();
    const s = Math.sqrt(1 - c * c), a = r() * Math.PI * 2;
    const hiz = atm ? 1.6 + 1.8 * r() : 2.0 + 2.0 * r();
    return {
      dogum: B.dogumBas + (B.dogumSon - B.dogumBas) * ((i + r()) / B.n),
      v: [-c * hiz, s * Math.cos(a) * hiz, s * Math.sin(a) * hiz],
      tau: BULUT_SURUK[tip] ?? Infinity,
      // Boy dağılımı çarpık: çoğu küçük, birkaçı iri (tek boy puf "baloncuk" okunur).
      r0: atm ? 0.7 + 1.1 * r() ** 2 : 0.6 + 0.7 * r() ** 2,  // ağız yarıçapı birimi
      buyume: atm ? 2.0 + 1.2 * r() : 5.0 + 3.0 * r(),   // 1/s
      alevOmur: kati ? 0.05 + 0.04 * r() : atm ? 0.09 + 0.07 * r() : 0.06 + 0.04 * r(),
      // Vakumda karşı basınç yok: gaz hızla seyrelir, ışıma sönük ve kısadır.
      isimaKat: atm ? 1 : 0.5,
      // Katı yakıt: kısa alev, yoğun beyaz Al₂O₃ dumanı. Vakumda duman yok.
      duman: kati ? 0.45 + 0.20 * r() : atm ? 0.22 + 0.15 * r() : 0,
      tohum: r(),
    };
  });
}

// ─── ZEMİN BULUTLARI ───────────────────────────────────────────────────────
// Rampada plüm çarpma düzlemine (alev deliği / zemin) vurur, dışa akar ve
// sıcak gaz KALDIRMA kuvvetiyle yükselir. Yalnız atmosferde: vakumda ne
// kaldırma ne sürüklenme vardır (craft-effects bunu yalnız 'atmosfer' için
// kurar). Üretim SÜREKLİDİR ama durum yine zamanın saf fonksiyonudur: her
// parçacık kendi ömrüyle yinelenir, yaş = (zt − faz) mod ömür; her turda
// yön altın açı kadar döner (aynı yol tekrar etmez). Tur başında ve sonunda
// görünürlük 0 → yeniden doğuş "pat" etmez (doğrulayıcı sınar).
// Birimler: konum L (plüm boyu), yarıçap ağız yarıçapı. İllüstratif.
export const ZEMIN_BULUT = Object.freeze({ n: 36, omurMin: 1.6, omurMax: 2.8, tau: 0.45, koni: 0.45 });

export function zeminBulutlari(seed) {
  const Z = ZEMIN_BULUT;
  const r = mulberry32(((seed | 0) * 6007 + 29) || 1);
  const omurOrt = (Z.omurMin + Z.omurMax) / 2;
  return Array.from({ length: Z.n }, (_, i) => ({
    faz: ((i + r()) / Z.n) * omurOrt,                  // ilk tura yayılmış doğuşlar
    omur: Z.omurMin + (Z.omurMax - Z.omurMin) * r(),
    aci: r() * Math.PI * 2,                            // yönsüz akışta azimut
    sap: r() * 2 - 1,                                  // yönlü akışta koni içi sapma
    hiz: 1.0 + 1.4 * r(),                              // L/s, dışa
    yuk: 0.10 + 0.18 * r(),                            // L/s, kaldırma
    r0: 1.2 + 1.0 * r(),
    buyume: 1.4 + 1.2 * r(),                           // 1/s
    duman: 0.30 + 0.25 * r(),
    tohum: r(),
  }));
}

/** Zemin bulutu durumu, zt = ateşlemeden beri süre. dongu: tur sayısı. */
export function zeminBulutuDurumu(b, zt) {
  if (!(zt >= b.faz)) return { gorunur: false, rho: 0, h: 0, yaricap: 0, isima: 0, T: 0, duman: 0, dongu: 0, aci: b.aci };
  const gecen = zt - b.faz;
  const dongu = Math.floor(gecen / b.omur);
  const a = gecen - dongu * b.omur, x = a / b.omur;
  const tau = ZEMIN_BULUT.tau;
  const giris = smoothstep(0, 0.06, a), cikis = 1 - smoothstep(0.55, 1, x);
  const d = {
    gorunur: true,
    rho: b.hiz * tau * (1 - Math.exp(-a / tau)),       // sürüklenmeyle yavaşlayan dışa akış
    h: b.yuk * a * (0.4 + 0.6 * x),                    // kaldırma zamanla hızlanır
    yaricap: b.r0 * (1 + b.buyume * a),
    isima: 0.9 * giris * Math.exp(-a / 0.22) * cikis,  // çarpma noktasında sıcak
    T: 0.34 * Math.exp(-a / 0.4) + 0.14,
    duman: b.duman * smoothstep(0, 0.12, a) * cikis,
    dongu,
    aci: b.aci + 2.399963 * dongu,                     // altın açı
  };
  return d;
}

// ─── DUMAN İZİ ─────────────────────────────────────────────────────────────
// Katı itici egzozunun gökte bıraktığı beyaz sütun. Yarıçap türbülanslı
// yayılmayla √yaş ile büyür, örtücülük yaşla üstel söner (illüstratif
// katsayılar; ölçülmüş bir iz değil). Birim: tüketicinin dünya birimi.
export const DUMAN_IZI = Object.freeze({ sonum: 75, giris: 0.25 });
/** İz yarıçapı, yaş (s) → r0 + yayılma·√yaş. */
export const izYaricap = (yas, r0, yayilma) => r0 + yayilma * Math.sqrt(Math.max(0, yas));
/** İz örtücülüğü 0..1, yaşla üstel söner; en genç kısım plümün içinde doğar. */
export const izOpaklik = (yas) => smoothstep(0, DUMAN_IZI.giris, yas) * Math.exp(-Math.max(0, yas) / DUMAN_IZI.sonum);

/** Bulut durumu yaş a'da: yarıçap, alev ışıması, alev sıcaklığı, duman örtüsü. */
export function bulutDurumu(b, a) {
  if (a < 0) return { yaricap: 0, isima: 0, T: 0, duman: 0 };
  const dogus = smoothstep(0, 0.04, a);                  // pop yok
  return {
    yaricap: b.r0 * (1 + b.buyume * a),
    isima: dogus * Math.exp(-a / b.alevOmur) * (b.isimaKat ?? 1),
    T: 0.40 * Math.exp(-a / 0.30) + 0.16,                // turuncu → kızıl
    duman: b.duman * smoothstep(0.03, 0.20, a) * Math.exp(-a / 0.50),
  };
}
