/* arac-veri.mjs — GERÇEK ROKETLER 3B: üç aracın bütün boyutları, motor yerleşimleri ve uçuş olayları (saf; THREE/DOM yok).
 *
 * Her sayı { v, tur, k, not } taşır:
 *   tur 'kaynak'     k kaynağından okundu (erişim ERISIM)
 *   tur 'türetilmiş' kaynaklı sayılardan hesaplandı (not: nasıl)
 *   tur 'gösterim'   görsel oran / yerleşim; kaynakta yok, çizimden ya da yerleşim kısıtından seçildi
 *   tur 'varsayım'   kaynakta bulunamayan, makul kabul edilen değer
 * denetim.mjs bu modülü node'da sınar (kademe boyları toplamı = toplam boy, motor sayıları, çaplar, olay sırası).
 * Eksen sözleşmesi: y = 0 birinci kademe lüle çıkış düzlemi; boylar metre. */

export const ERISIM = '2026-12-04';
export const FT = 0.3048;

export const KAYNAKLAR = Object.freeze({
  W_SATV: { ad: 'Wikipedia, "Saturn V"', url: 'https://en.wikipedia.org/wiki/Saturn_V' },
  W_SIC: { ad: 'Wikipedia, "S-IC"', url: 'https://en.wikipedia.org/wiki/S-IC' },
  W_F1: { ad: 'Wikipedia, "Rocketdyne F-1"', url: 'https://en.wikipedia.org/wiki/Rocketdyne_F-1' },
  W_J2: { ad: 'Wikipedia, "Rocketdyne J-2"', url: 'https://en.wikipedia.org/wiki/Rocketdyne_J-2' },
  W_CSM: { ad: 'Wikipedia, "Apollo command and service module"', url: 'https://en.wikipedia.org/wiki/Apollo_command_and_service_module' },
  NASA_KF: { ad: 'NASA SP-4029, "Launch Vehicle/Spacecraft Key Facts" (Apollo 11)', url: 'https://www.nasa.gov/wp-content/uploads/static/history/SP-4029/Apollo_18-13_Launch_Vehicle-Spacecraft_Key_Facts.htm' },
  AFJ11: { ad: 'Apollo Flight Journal, Apollo 11 "Launch and Reaching Earth Orbit"', url: 'https://apollojournals.org/afj/ap11fj/01launch.html' },
  W_F9: { ad: 'Wikipedia, "Falcon 9"', url: 'https://en.wikipedia.org/wiki/Falcon_9' },
  W_F9B5: { ad: 'Wikipedia, "Falcon 9 Block 5"', url: 'https://en.wikipedia.org/wiki/Falcon_9_Block_5' },
  W_MERLIN: { ad: 'Wikipedia, "Merlin (rocket engine family)"', url: 'https://en.wikipedia.org/wiki/Merlin_(rocket_engine_family)' },
  SLS_F9: { ad: 'Space Launch Schedule, "Falcon 9 Block 5 | Starlink Group 10-12" görev zaman çizelgesi', url: 'https://www.spacelaunchschedule.com/launch/falcon-9-block-5-starlink-group-10-12/' },
  W_SOYUZ2: { ad: 'Wikipedia, "Soyuz-2"', url: 'https://en.wikipedia.org/wiki/Soyuz-2' },
  W_RD107: { ad: 'Wikipedia, "RD-107"', url: 'https://en.wikipedia.org/wiki/RD-107' },
  W_RD0110: { ad: 'Wikipedia, "RD-0110"', url: 'https://en.wikipedia.org/wiki/RD-0110' },
  SLS_SOY: { ad: 'Space Launch Schedule, "Soyuz 2.1a | Progress MS-34 (95P)" görev zaman çizelgesi', url: 'https://www.spacelaunchschedule.com/launch/soyuz-2-1a-progress-ms-34-95p/' },
  IGN: { ad: 'sunumatik craft_blocks/ignition-model.mjs (TEA-TEB yeşil alevi; Wikipedia "Triethylborane")', url: '../craft_blocks/ignition-model.mjs' },
  RSW_R7: { ad: 'RussianSpaceWeb (A. Zak), Baikonur R-7 fırlatma kompleksi (Site 1): "tulip-like trusses … holding the vehicle at its waist"', url: 'https://www.russianspaceweb.com/baikonur_r7_1.html' },
  MODULOR: { ad: 'Wikipedia, "Modulor" (1.83 m; core/gorunum-3b.mjs MODULOR_BOY)', url: 'https://en.wikipedia.org/wiki/Modulor' },
});

const K = (v, k, not = '') => Object.freeze({ v, tur: 'kaynak', k, not });
const T = (v, not) => Object.freeze({ v, tur: 'türetilmiş', not });
const G = (v, not) => Object.freeze({ v, tur: 'gösterim', not });
const V = (v, not) => Object.freeze({ v, tur: 'varsayım', not });
const top = (a) => a.reduce((s, x) => s + x, 0);

/* ───────────────────────────── SATURN V (Apollo 11 yapılandırması) ───────────────────────────── */
const SAT_TOPLAM = 363.013 * FT;                                   // 110,646 m
const SAT_SIC = 138 * FT, SAT_SII = 24.87, SAT_SIVB = 17.86, SAT_IU = 0.91, SAT_SM = 4.52, SAT_LES = 33.46 * FT;
const SAT_SLA = SAT_TOPLAM - (SAT_SIC + SAT_SII + SAT_SIVB + SAT_IU + SAT_SM + SAT_LES);

export const SATURN = Object.freeze({
  id: 'saturn', ad: 'Saturn V', gorev: 'Apollo 11 (AS-506)',
  toplamBoy: K(SAT_TOPLAM, 'NASA_KF', 'Apollo 11 araç boyu 363,013 ft'),
  cap: K(33 * FT, 'W_SIC', '10 m (33 ft)'),
  /* yığın: alttan üste; her parça [y0, y0 + boy]. CM, LES'in koruyucu örtüsü (BPC) içinde kalır (varsayım aşağıda). */
  yigin: Object.freeze([
    { id: 'S-IC', boy: K(SAT_SIC, 'W_SIC', '42 m (138 ft)'), cap: K(33 * FT, 'W_SIC', '10 m (33 ft)'), motor: 'F-1', adet: K(5, 'W_SATV', '5 × F-1'), yakit: 'kerolox', yanma: K(150, 'W_SATV', '150 s') },
    { id: 'S-II', boy: K(SAT_SII, 'W_SATV', '24,87 m (81 ft 7 in); S-IC/S-II ara kademesi dahil (varsayım)'), cap: K(33 * FT, 'W_SATV', '10 m (33 ft)'), motor: 'J-2', adet: K(5, 'W_SATV', '5 × J-2'), yakit: 'hidrolox', yanma: K(395, 'W_SATV', '395 s') },
    { id: 'S-IVB', boy: K(SAT_SIVB, 'W_SATV', '17,86 m (58 ft 7 in); S-II/S-IVB ara kademesi dahil (varsayım)'), cap: K(6.60, 'W_SATV', '6,60 m (21 ft 8 in)'), motor: 'J-2', adet: K(1, 'W_SATV', '1 × J-2'), yakit: 'hidrolox', yanma: K(165 + 312, 'W_SATV', '165 + 312 s (2 yanma)') },
    { id: 'IU', boy: K(SAT_IU, 'W_SATV', '0,91 m (36 in)'), cap: K(6.60, 'W_SATV', 'S-IVB çapı') },
    { id: 'SLA', boy: T(SAT_SLA, 'toplam boy − diğer parçalar (LES boyu CM tabanından ölçülürse); yaygın verilen 8,5 m (28 ft) bu oturumda doğrulanmadı'), cap: K(6.60, 'W_SATV', 'altta S-IVB çapı; üstte CSM çapı') },
    { id: 'SM', boy: K(SAT_SM, 'W_CSM', '4,52 m (14 ft 10 in), çap 3,91 m'), cap: K(12.833 * FT, 'NASA_KF', 'CM çapı 12,833 ft') },
    { id: 'LES', boy: K(SAT_LES, 'NASA_KF', 'LES 33,460 ft; burada CM tabanından uca ölçüldüğü varsayıldı'), cap: K(4.0 * FT, 'NASA_KF', 'LES çapı 4,000 ft (kule tabanı)') },
  ]),
  cm: Object.freeze({ boy: K(11.417 * FT, 'NASA_KF', 'CM 11,417 ft (sonda dahil)'), cap: K(12.833 * FT, 'NASA_KF', '12,833 ft'), bpcOrtusu: V(true, 'BPC (koruyucu örtü) CM konisini tümüyle örter; LES boyu CM tabanından ölçülür') }),
  smLuleUzantisi: G(2.9, 'SM ana motor lülesi SLA içinde; W_CSM motorlu SM boyu 7,49 m → 7,49 − 4,52 ≈ 3,0 m'),
  araKademe: Object.freeze({ sicSii: G(5.5, 'S-IC/S-II ara kademesi; S-II boyunun içinde'), siiSivb: G(5.3, 'S-II/S-IVB konik ara kademe; S-IVB boyunun içinde') }),
  bolumler: Object.freeze({   // S-IC dış görünüş bölümleri (y aralığı, gösterim: oranlar çizimden)
    tabanKalkani: G(4.6, 'F-1 çanlarının S-IC tabanı altında kalan boyu'),
    itkiYapisi: G([4.6, 10.6], 'itki yapısı (siyah-beyaz yuvarlanma deseni)'),
    yakitTanki: G([10.6, 21.0], 'RP-1 tankı'), araTank: G([21.0, 27.6], 'tanklar arası (oluklu)'), loxTanki: G([27.6, 38.8], 'LOX tankı'), onEtek: G([38.8, SAT_SIC], 'ön etek'),
  }),
  fin: Object.freeze({ adet: K(4, 'W_SIC', 'dört kararlılık kanadı'), kok: G(5.4, 'kök veter'), uc: G(2.4, 'uç veter'), aciklik: G(3.4, 'kanat açıklığı') }),
  motor: Object.freeze({
    'F-1': { boy: K(5.8, 'W_F1', 'özellik tablosu 5,8 m (bilgi kutusu boyu 5,6 m)'), cap: K(3.7, 'W_F1', '3,7 m (12,2 ft)'), eps: K(16, 'W_F1', 'uzantıyla 10:1 → 16:1'), epsUzantiBas: K(10, 'W_F1', 'uzantı 10:1 kesitinde başlar'), pc: K(7.0e6, 'W_F1', '70 bar'), itkiDeniz: K(6.77e6, 'W_F1', '6 770 kN'), kuru: K(8400, 'W_F1', '8 400 kg'), yakit: 'kerolox' },
    'J-2': { boy: K(3.4, 'W_J2', '3,4 m'), cap: K(2.1, 'W_J2', '2,1 m (tablo 2,01 m)'), eps: K(27.5, 'W_J2', '27,5:1'), pc: K(5.26e6, 'W_J2', '5 260 kPa'), itkiVakum: K(1.0331e6, 'W_J2', '1 033,1 kN'), yakit: 'hidrolox' },
  }),
  /* beşli yerleşim: merkez + 45°'lik köşegenlerde dört dış motor. R kaynakta yok: çanlar çakışmasın diye R ≥ çap, R√2 ≥ çap. */
  yerlesim: Object.freeze({
    sic: { tur: 'besli', R: G(3.9, 'dış F-1 eksen yarıçapı; çakışmasızlık R ≥ 3,7 m ve kaporta gereksinimi'), aci0: G(Math.PI / 4, 'köşegen'), sabitMerkez: K(true, 'W_SIC', 'merkez motor sabit; dört dış motor gimballi') },
    sii: { tur: 'besli', R: G(2.6, 'dış J-2 eksen yarıçapı'), aci0: G(Math.PI / 4, 'köşegen') },
  }),
  retro: K(8, 'AFJ11', 'S-IC taban kaportalarında sekiz retro roket (W_SIC: her kaportada iki)'),
  ullage: K(4, 'AFJ11', 'ara kademe çevresinde dört ullage motoru (Apollo 11)'),
  apsModul: G(2, 'S-IVB yardımcı itki modülü (APS) sayısı; Saturn V sayfası sayı vermiyor'),
});

/* ───────────────────────────── FALCON 9 BLOCK 5 ───────────────────────────── */
const F9_TOPLAM = 70, F9_S1 = 41.2, F9_S1_ARA = 47.7, F9_S2 = 13.8, F9_KAP = 13;
export const FALCON = Object.freeze({
  id: 'falcon', ad: 'Falcon 9 Block 5', gorev: 'Starlink (dron gemisine iniş)',
  toplamBoy: K(F9_TOPLAM, 'W_F9', 'Block 5 başarım tablosu 70 m (bilgi kutusu 69,8 m)'),
  cap: K(3.66, 'W_F9', 'tablo 3,66 m (bilgi kutusu 3,7 m)'),
  yigin: Object.freeze([
    { id: '1. kademe', boy: K(F9_S1, 'W_F9', '41,2 m (ara kademesiz)'), cap: K(3.66, 'W_F9', '3,66 m'), motor: 'Merlin 1D', adet: K(9, 'W_F9', '9 × Merlin 1D'), yakit: 'kerolox', yanma: K(162, 'W_F9', '162 s') },
    { id: 'ara kademe', boy: T(F9_S1_ARA - F9_S1, '47,7 m (ara kademeli) − 41,2 m'), cap: K(3.66, 'W_F9', '3,66 m') },
    { id: '2. kademe', boy: K(F9_S2, 'W_F9', '13,8 m (MVac dahil)'), cap: K(3.66, 'W_F9', '3,66 m'), motor: 'Merlin 1D Vacuum', adet: K(1, 'W_F9', '1 × MVac'), yakit: 'kerolox', yanma: K(397, 'W_F9', '397 s') },
    { id: 'kaporta', boy: K(F9_KAP, 'W_F9', '13 m'), cap: K(5.2, 'W_F9', '5,2 m') },
  ]),
  /* 2. kademenin ara kademe içine giren boyu: yığın toplamı − toplam boy (MVac lülesi ara kademenin içinde durur) */
  s2Ortusme: T(F9_S1_ARA + F9_S2 + F9_KAP - F9_TOPLAM, '41,2 + 6,5 + 13,8 + 13 − 70: MVac lülesi ara kademe içinde'),
  motor: Object.freeze({
    'Merlin 1D': { boy: V(2.2, 'Merlin 1D boyu kaynakta yok'), cap: K(0.92, 'W_MERLIN', 'deniz seviyesi 0,92 m'), eps: V(16, 'W_MERLIN: 2011 hedefi 16'), pc: K(9.7e6, 'W_MERLIN', '9,7 MPa'), itkiDeniz: K(845e3, 'W_MERLIN', '845 kN'), itkiVakum: K(981e3, 'W_MERLIN', '981 kN'), atesleyici: K('tea-teb', 'IGN', 'TEA-TEB, yeşil ilk alev'), yakit: 'kerolox' },
    'Merlin 1D Vacuum': { boy: T(F9_S1_ARA + F9_S2 + F9_KAP - F9_TOPLAM + 0.35, 'ara kademe örtüşmesi + motor tepesi (gösterim payı 0,35 m)'), cap: K(3.3, 'W_MERLIN', 'vakum 3,3 m'), eps: K(165, 'W_MERLIN', '165:1'), pc: K(9.7e6, 'W_MERLIN', 'Merlin 1D ile aynı oda (varsayım)'), itkiVakum: K(981e3, 'W_MERLIN', '981 kN'), yakit: 'kerolox' },
  }),
  yerlesim: Object.freeze({ s1: { tur: 'oktaweb', R: G(1.3, 'dış sekiz motor eksen yarıçapı: çakışmasızlık 2R sin 22,5° ≥ 0,92 ve R + 0,46 ≤ 1,83'), aci0: G(0, '') } }),
  gridFin: Object.freeze({ adet: G(4, 'dört ızgara kanat'), malzeme: K('titanyum', 'W_F9', 'tek parça döküm ve kesilmiş titanyum'), en: G(1.2, ''), boy: G(1.5, '') }),
  bacak: Object.freeze({ adet: K(4, 'W_F9', 'dört uzatılabilir iniş bacağı'), malzeme: K('karbon fiber + alüminyum bal peteği', 'W_F9', ''), boy: G(9.0, 'bacak boyu kaynakta yok'), acikAci: G(1.15, 'açık bacak eğimi (rad, düşeyden); ayak açıklığı ≈ 20 m, ayaklar lüle çıkışının ≈ 2 m altında') }),
  siyahKoruma: K(true, 'W_F9B5', 'iniş bacakları, kablo kanalı ve ara kademede siyah ısıl koruma katmanı'),
  sogukGaz: K('azot', 'W_F9B5', '1. kademe süzülme/iniş yönelimi: azot gaz iticileri ve ızgara kanatlar'),
  yukZarfi: V(4.6, 'kaporta içi yük zarfı çapı (kaynakta yok)'),
});

/* ───────────────────────────── SOYUZ-2.1a ───────────────────────────── */
const SOY_TOPLAM = 46.3, SOY_A = 27.1, SOY_I = 6.7;
export const SOYUZ = Object.freeze({
  id: 'soyuz', ad: 'Soyuz-2.1a', gorev: 'Progress kargo uçuşu (zaman çizelgesi)',
  toplamBoy: K(SOY_TOPLAM, 'W_SOYUZ2', '46,3 m'),
  aciklik: K(10.3, 'W_SOYUZ2', 'toplam çap 10,3 m (yan iticiler dahil)'),
  yigin: Object.freeze([
    { id: 'çekirdek (Blok A)', boy: K(SOY_A, 'W_SOYUZ2', '27,1 m'), cap: K(2.95, 'W_SOYUZ2', '2,95 m'), motor: 'RD-108A', adet: K(1, 'W_SOYUZ2', '1 × RD-108A'), yakit: 'kerolox', yanma: K(286, 'W_SOYUZ2', '286 s') },
    { id: '3. kademe (Blok I)', boy: K(SOY_I, 'W_SOYUZ2', '6,7 m (kafes ara kademe dahil, varsayım)'), cap: K(2.66, 'W_SOYUZ2', '2,66 m'), motor: 'RD-0110', adet: K(1, 'W_SOYUZ2', 'RD-0110 (2.1a)'), yakit: 'kerolox', yanma: K(250, 'W_SOYUZ2', '250 s (2.1a)') },
    { id: 'kaporta + yük', boy: T(SOY_TOPLAM - SOY_A - SOY_I, '46,3 − 27,1 − 6,7'), cap: V(3.0, 'SLS_SOY araç çapını 3,0 m verir; kaporta çapı kaynakta yok') },
  ]),
  yanItici: Object.freeze({ adet: G(4, 'Blok B, V, G, D'), boy: K(19.6, 'W_SOYUZ2', '19,6 m'), cap: K(2.68, 'W_SOYUZ2', '2,68 m'), motor: 'RD-107A', yanma: K(118, 'W_SOYUZ2', '118 s') }),
  cekirdekBel: V(2.05, 'çekirdeğin yan iticilerin arasında kalan dar bel çapı (kaynakta yok)'),
  motor: Object.freeze({
    'RD-107A': { oda: K(4, 'W_RD107', 'dört ana yanma odası'), vernier: K(2, 'W_RD107', 'iki vernier'), cap: K(1.85, 'W_RD107', '1 850 mm (aile tablosu)'), boy: V(2.578, 'aile tablosu 2 865 / 2 578 mm, varyant eşlemesi belirsiz'), pc: K(6.0e6, 'W_RD107', '6 MPa'), eps: V(16, 'RD-107A alan oranı kaynakta okunmadı'), itkiDeniz: K(839.48e3, 'W_RD107', '839,48 kN'), yakit: 'kerolox' },
    'RD-108A': { oda: K(4, 'W_RD107', 'dört ana yanma odası'), vernier: K(4, 'W_RD107', 'dört vernier'), cap: K(1.95, 'W_RD107', '1 950 mm'), boy: K(2.865, 'W_RD107', '2 865 mm'), pc: K(5.44e6, 'W_RD107', '5,44 MPa'), eps: V(16, 'kaynakta okunmadı'), itkiDeniz: K(792.41e3, 'W_RD107', '792,41 kN'), yakit: 'kerolox' },
    'RD-0110': { oda: K(4, 'W_RD0110', '4 ana'), vernier: K(4, 'W_RD0110', '4 vernier (türbin egzozu)'), cap: K(2.24, 'W_RD0110', '2 240 mm'), boy: K(1.575, 'W_RD0110', '1 575 mm'), pc: K(6.8e6, 'W_RD0110', '6,8 MPa'), eps: V(40, 'kaynakta okunmadı'), itkiVakum: K(298.03e3, 'W_RD0110', '298,03 kN'), yakit: 'kerolox' },
  }),
  yukZarfi: V(2.6, 'kaporta içi yük zarfı çapı (Progress gövdesi ~2,7 m, doğrulanmadı)'),
});

export const ARACLAR = Object.freeze({ saturn: SATURN, falcon: FALCON, soyuz: SOYUZ });
export const INSAN_BOY = K(1.83, 'MODULOR', 'Modulor insanı 1,83 m');

/** Yığın: [{ id, y0, y1, cap }] — y0 alttan birikir; Falcon'da 2. kademe ara kademeye s2Ortusme kadar girer. */
export function yiginKonumlari(arac) {
  let y = 0; const out = [];
  for (const p of arac.yigin) {
    let y0 = y;
    if (arac.id === 'falcon' && p.id === '2. kademe') y0 = y - arac.s2Ortusme.v;
    out.push({ id: p.id, y0, y1: y0 + p.boy.v, cap: p.cap?.v ?? null });
    y = y0 + p.boy.v;
  }
  return out;
}
/** Hesaplanan yığın boyu (en üst parçanın tepesi). */
export const yiginBoyu = (arac) => { const k = yiginKonumlari(arac); return k[k.length - 1].y1; };

/** Motor yerleşimi: [[x, z], ...] (merkez önce). tur 'besli' | 'oktaweb'. */
export function motorKonumlari({ tur, R, aci0 = 0 }) {
  const r = R.v ?? R, a0 = aci0.v ?? aci0;
  if (tur === 'besli') return [[0, 0], ...[0, 1, 2, 3].map(i => [r * Math.cos(a0 + i * Math.PI / 2), r * Math.sin(a0 + i * Math.PI / 2)])];
  if (tur === 'oktaweb') return [[0, 0], ...Array.from({ length: 8 }, (_, i) => [r * Math.cos(a0 + i * Math.PI / 4), r * Math.sin(a0 + i * Math.PI / 4)])];
  throw new Error('bilinmeyen yerleşim ' + tur);
}
/** En küçük çan-çan aralığı (eksenler arası uzaklık − çap); < 0 → çanlar çakışır. */
export function enKucukAralik(konumlar, cap) {
  let m = Infinity;
  for (let i = 0; i < konumlar.length; i++) for (let j = i + 1; j < konumlar.length; j++) m = Math.min(m, Math.hypot(konumlar[i][0] - konumlar[j][0], konumlar[i][1] - konumlar[j][1]) - cap);
  return m;
}
export const toplam = top;
