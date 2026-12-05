/* zaman.mjs — GERÇEK ROKETLER 3B: uçuş olayları, canlandırma ↔ görev saati eşlemesi, araç durumları ve kamera çekimleri (saf).
 *
 * Her şey zamanın SAF fonksiyonudur: a (canlandırma saniyesi) → g (görev saniyesi, T+) → durum. Kare hızı, önceki kare ya da
 * dt sonucu değiştirmez; ?export=1&t=a her seferinde aynı kareyi verir.
 * Görev saatleri kaynaklıdır (arac-veri KAYNAKLAR); aradaki ivmeler, dönüş açıları ve ayrılma hızları GÖSTERİMDİR
 * (gerçek değerlerin büyüklük mertebesinde, görülebilir olsun diye seçildi; denetim.mjs sırayı ve tekdüzeliği sınar).
 * Ateşleme rampası ve TEA-TEB yeşil payı craft_blocks/ignition-model.mjs'ten alınır (yeniden yazılmadı). */
import { basincProfili, yesilPay, smoothstep, clamp01 } from '../craft_blocks/ignition-model.mjs';

const K = (v, k, not = '') => ({ v, tur: 'kaynak', k, not });
const T = (v, not) => ({ v, tur: 'türetilmiş', not });
const V = (v, not) => ({ v, tur: 'varsayım', not });
export const G0 = 9.80665;

/* ── olaylar (görev saati, s) ── */
export const OLAYLAR = Object.freeze({
  saturn: [
    { id: 'atesleme', ad: 'F-1 ateşleme dizisi', t: V(-8.9, 'T−8,9 s; merkez motor önce, karşılıklı çiftler 0,3 s arayla (gösterim)') },
    { id: 'kalkis', ad: 'Kalkış', t: K(0, 'AFJ11') },
    { id: 'ceco', ad: 'Merkez F-1 kesmesi', t: K(137, 'AFJ11', '000:02:17 "Inboard cut-off"') },
    { id: 'oeco', ad: 'Dış F-1 kesmesi', t: T(163.2, 'ayrılmadan < 1 s önce (W_SATV)') },
    { id: 'ullage', ad: 'Ullage motorları', t: T(163.7, 'kesmeden 0,5 s sonra (AFJ11)') },
    { id: 'retro', ad: 'Retro roketler', t: T(163.9, 'ullage + 0,2 s (AFJ11)') },
    { id: 'ayrilma', ad: 'S-IC / S-II ayrılması', t: K(164, 'AFJ11', '000:02:44 "Staging"') },
    { id: 's2ates', ad: 'S-II ateşleme', t: K(166, 'AFJ11', '000:02:46 "And ignition"') },
    { id: 'etek', ad: 'Ara kademe ayrılması', t: K(193, 'AFJ11', '000:03:13 "skirt sep"') },
    { id: 'kule', ad: 'Kaçış kulesi atıldı', t: K(197, 'AFJ11', '000:03:17 "Tower\'s gone"') },
  ],
  falcon: [
    { id: 'atesleme', ad: 'Merlin ateşleme (TEA-TEB)', t: V(-3, 'T−3 s (kaynakta okunmadı)') },
    { id: 'kalkis', ad: 'Kalkış', t: K(0, 'SLS_F9') },
    { id: 'maxq', ad: 'Max-Q', t: K(69, 'SLS_F9', 'T+01:09') },
    { id: 'meco', ad: 'MECO', t: K(145, 'SLS_F9', 'T+02:25') },
    { id: 'ayrilma', ad: 'Kademe ayrılması', t: K(148, 'SLS_F9', 'T+02:28') },
    { id: 'izgara', ad: 'Izgara kanatlar açılır', t: V(150, 'ayrılmadan hemen sonra') },
    { id: 'ses1', ad: 'MVac ateşleme (SES-1)', t: K(155, 'SLS_F9', 'T+02:35') },
    { id: 'kaporta', ad: 'Kaporta ayrılması', t: K(188, 'SLS_F9', 'T+03:08') },
    { id: 'giris', ad: 'Giriş yakışı', t: K(365, 'SLS_F9', 'T+06:05') },
    { id: 'girisSon', ad: 'Giriş yakışı biter', t: K(390, 'SLS_F9', 'T+06:30') },
    { id: 'inisYakis', ad: 'İniş yakışı', t: K(472, 'SLS_F9', 'T+07:52') },
    { id: 'bacak', ad: 'İniş bacakları açılır', t: V(487, 'inişten ~8 s önce') },
    { id: 'inis', ad: 'İniş', t: K(495, 'SLS_F9', 'T+08:15') },
  ],
  soyuz: [
    { id: 'atesleme', ad: 'Ana kademe ateşleme', t: V(-5, 'ön kademe → ana kademe geçişi sıkıştırıldı (gösterim)') },
    { id: 'kalkis', ad: 'Kalkış', t: K(0, 'SLS_SOY') },
    { id: 'itici', ad: 'Yan itici ayrılması (Korolev haçı)', t: K(118, 'SLS_SOY', 'T+01:58; yanma 118 s (W_SOYUZ2)') },
    { id: 'kaporta', ad: 'Kaporta ayrılması', t: K(183, 'SLS_SOY', 'T+03:03') },
    { id: 'ucuncu', ad: '3. kademe ateşleme (sıcak ayrılma)', t: V(285, 'çekirdek ayrılmadan ~2 s önce, kafes içinden') },
    { id: 'cekirdek', ad: 'Çekirdek ayrılması', t: K(287, 'SLS_SOY', 'T+04:47 "Stage 2 Separation"') },
    { id: 'kuyruk', ad: '3. kademe kuyruk bölümü atılır', t: V(290, 'üç parça') },
  ],
});
export const olay = (arac, id) => OLAYLAR[arac].find(o => o.id === id).t.v;

/* ── canlandırma saati → görev saati: parça parça doğrusal, tekdüze artan [a, g] düğümleri ── */
export const SEKANS = Object.freeze({
  saturn: { sure: 46, harita: [[0, -13], [4, -10], [16, 3], [21, 30], [21.4, 132], [27, 160], [35, 170.4], [42, 200], [46, 203]] },
  falcon: { sure: 50, harita: [[0, -6.5], [3, -4], [4, -3.05], [5.5, -2.5], [13, 8.5], [16, 40], [16.4, 141], [26, 160], [27, 186.5], [30, 196], [30.4, 356], [36.5, 396], [36.9, 462], [46, 497], [50, 500]] },
  soyuz: { sure: 44, harita: [[0, -8.5], [3, -6], [12, 5], [15, 30], [15.4, 112], [19.5, 117.4], [26, 123], [26.4, 179], [31, 189], [31.4, 281], [40, 296], [44, 299]] },
  kesit: { sure: 24, harita: [[0, 0], [24, 1]] },
  olcek: { sure: 26, harita: [[0, 0], [26, 1]] },
  yorunge: { sure: 44, harita: [[0, 0], [44, 800]] },   // g = ortak görev saati (s) · yorunge.mjs tablosu
  yakalama: { sure: 28, harita: [[0, 0], [28, 28]] },   // a = yakalama saati (s) · starship.yakalamaDurum
});

export function gorevSaati(id, a) {
  const h = SEKANS[id].harita;
  if (a <= h[0][0]) return h[0][1];
  for (let i = 1; i < h.length; i++) if (a <= h[i][0]) { const [a0, g0] = h[i - 1], [a1, g1] = h[i]; return g0 + (g1 - g0) * (a - a0) / (a1 - a0); }
  return h[h.length - 1][1];
}
/** T± biçimi: 'T+ 02:44' (dakika:saniye). */
export function saatYazi(g) {
  const s = Math.abs(Math.round(g)), m = Math.floor(s / 60);
  return `T${g < -0.5 ? '−' : '+'} ${String(m).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
}
/** Şu ana kadar gerçekleşen son olay. */
export function sonOlay(arac, g) { let o = null; for (const e of OLAYLAR[arac]) if (g >= e.t.v) o = e; return o; }

/* ── yardımcılar ── */
const rampa = (g, t0, sure) => smoothstep(t0, t0 + sure, g);
const kes = (g, t0, sure = 0.35) => 1 - smoothstep(t0, t0 + sure, g);
/** Parça parça sabit ivmeli bağıl hareket: segs [[t0, a], ...] artan; t < segs[0][0] → 0. Konum (m) ve hız döner. */
export function bagilHareket(t, segs, v0 = 0) {
  let x = 0, v = v0;
  if (t <= segs[0][0]) return { x: 0, v: 0 };
  for (let i = 0; i < segs.length; i++) {
    const [ta, a] = segs[i], tb = i + 1 < segs.length ? segs[i + 1][0] : Infinity;
    if (t <= ta) break;
    const d = Math.min(t, tb) - ta; x += v * d + 0.5 * a * d * d; v += a * d;
  }
  return { x, v };
}
/** Sıvı motor ateşleme gazı: ignition-model basınç profili (yakıtça zengin plato + rampa), igT = g − t0. */
export const atesGaz = (g, t0) => (g < t0 ? 0 : basincProfili(g - t0, 'atmosfer'));
export const yesil = (g, t0) => yesilPay(g - t0, 'tea-teb');

/* ── kalkış yükselişi: h = ½ a t² (+ kütle azalmasıyla hafif artan ivme). a0 = (T/W − 1) g ── */
export const KALKIS = Object.freeze({
  saturn: { TW: T(5 * 6.77e6 / (2.9e6 * G0), '5 × 6 770 kN / (2,9 × 10⁶ kg · g); kütle W_SATV aralığının ortası') },
  falcon: { TW: T(9 * 845e3 / (549e3 * G0), '9 × 845 kN / (549 t · g); kalkış kütlesi 549 t varsayım') },
  soyuz: { TW: T(4149e3 / (312e3 * G0), '4 149 kN / (312 t · g) — SLS_SOY') },
});
export function kalkisYuksekligi(arac, g) {
  if (g <= 0) return 0;
  const a0 = (KALKIS[arac].TW.v - 1) * G0;
  return 0.5 * a0 * g * g * (1 + g / 60);
}
/** Uçuş irtifası (m), gökyüzü ve plüm dış basıncı için — GÖSTERİM profili (tipik yükseliş, kaynaklı değil). */
const IRTIFA = { saturn: [[0, 0], [30, 2e3], [60, 8e3], [137, 44e3], [164, 67e3], [200, 92e3]], falcon: [[0, 0], [30, 2e3], [70, 12e3], [145, 66e3], [200, 110e3], [365, 60e3], [390, 38e3], [472, 3e3], [495, 0]], soyuz: [[0, 0], [30, 2e3], [118, 45e3], [183, 85e3], [287, 160e3], [300, 168e3]] };
export function irtifa(arac, g) {
  const h = IRTIFA[arac]; if (g <= h[0][0]) return 0;
  for (let i = 1; i < h.length; i++) if (g <= h[i][0]) { const [a, b] = h[i - 1], [c, d] = h[i]; return b + (d - b) * (g - a) / (c - a); }
  return h[h.length - 1][1];
}
/** Dış basınç (Pa), üstel atmosfer H = 7,2 km (gösterim). */
export const disBasinc = (h) => 101325 * Math.exp(-Math.max(0, h) / 7200);

/* ── araç durumları (görev saati g → görünür durum) ── */
export function saturnDurum(g) {
  const O = (id) => olay('saturn', id), t0 = O('atesleme');
  const dis = [0.3, 0.3, 0.6, 0.6].map(d => atesGaz(g, t0 + d) * kes(g, O('oeco')));
  const ayr = O('ayrilma'), s2 = O('s2ates');
  /* S-IC ayrılması: retro + ullage ~3 m/s² bağıl, S-II ateşlenince + 7,7 m/s² (5 × 1 033 kN / ~670 t, gösterim) */
  const sic = bagilHareket(g, [[ayr, 3.0], [s2 + 1, 10.5]]);
  const etek = bagilHareket(g, [[O('etek'), 7.7]]);
  const kule = bagilHareket(g, [[O('kule'), 32], [O('kule') + 1.0, -7.7]]);
  return {
    g, h: kalkisYuksekligi('saturn', g), irtifa: irtifa('saturn', g),
    gaz: { merkez: atesGaz(g, t0) * kes(g, O('ceco')), dis, s2: atesGaz(g, s2) * 1, s4: 0 },
    ullage: g >= O('ullage') && g < O('ullage') + 3.7 ? smoothstep(O('ullage'), O('ullage') + 0.15, g) * kes(g, O('ullage') + 3.5, 0.2) : 0,
    retro: g >= O('retro') && g < O('retro') + 0.9 ? smoothstep(O('retro'), O('retro') + 0.08, g) * kes(g, O('retro') + 0.7, 0.2) : 0,
    sicAyr: sic.x, sicDon: g > ayr ? 0.012 * (g - ayr) * (g - ayr) : 0,
    etekAyr: etek.x, kuleAyr: kule.x, kuleDon: g > O('kule') ? 0.06 * (g - O('kule')) ** 1.6 : 0,
    kuleMotor: g >= O('kule') && g < O('kule') + 1.2 ? kes(g, O('kule') + 1.0, 0.2) : 0,
    buz: g < 20 ? 1 : 0,
    kollar: clamp01(g / 2.5),
  };
}

export function falconDurum(g) {
  const O = (id) => olay('falcon', id), t0 = O('atesleme');
  const ayr = O('ayrilma'), ses = O('ses1'), kap = O('kaporta');
  const s2 = bagilHareket(g, [[ayr, 1.2], [ses, 8.5]], 0);
  const kapH = bagilHareket(g, [[kap, 0.0], [kap + 1.6, 8.5]]);
  /* iniş: son 23 s sabit yavaşlama (h = ½ a τ², τ = t_iniş − g; a = 7,6 m/s² gösterim) */
  const tau = Math.max(0, O('inis') - g);
  return {
    g, h: kalkisYuksekligi('falcon', g), irtifa: irtifa('falcon', g),
    gaz: {
      s1: atesGaz(g, t0) * kes(g, O('meco'), 0.4),
      giris: atesGaz(g, O('giris')) * kes(g, O('girisSon'), 0.4),
      inis: atesGaz(g, O('inisYakis')) * kes(g, O('inis'), 0.25),
      mvac: atesGaz(g, ses),
    },
    yesil: Math.max(yesil(g, t0), yesil(g, O('giris')), yesil(g, O('inisYakis'))), yesilMvac: yesil(g, ses),
    mvacKizil: smoothstep(ses + 1, ses + 14, g),
    s2Ayr: s2.x, kaportaAci: g > kap ? 0.95 * smoothstep(kap, kap + 2.6, g) : 0, kaportaAyr: kapH.x + (g > kap ? 0.9 * (g - kap) : 0),
    izgara: smoothstep(O('izgara'), O('izgara') + 1.6, g),
    donus: g > ayr ? Math.PI * 0.85 * smoothstep(ayr + 3, ayr + 30, g) : 0,
    sogukGaz: g > ayr + 2 && g < ayr + 28 ? 0.5 + 0.5 * Math.sin((g - ayr) * 2.4) : 0,
    inisH: 0.5 * 7.6 * tau * tau, bacak: smoothstep(O('bacak'), O('bacak') + 2.2, g),
    kurum: smoothstep(O('giris'), O('girisSon') + 6, g),   // giriş yakışı egzozu gövdeyi isler (gösterim)
    buz: g < 20 ? 1 : 0, kollar: clamp01((g + 1) / 2),
  };
}

export function soyuzDurum(g) {
  const O = (id) => olay('soyuz', id), t0 = O('atesleme'), it = O('itici');
  /* Korolev haçı: üst bağlantı bırakılır, itici alt mafsal çevresinde dışa döner (α = 0,22 rad/s², 1,5 s), sonra serbest kalır;
     çekirdek 8 m/s² ile uzaklaşır (RD-108A 792 kN / ~100 t, gösterim). Uçtaki LOX tahliye valfi açılıp ucu dışa iter. */
  const tt = Math.max(0, g - it), mafsal = 1.5;
  const don = tt <= mafsal ? 0.5 * 0.22 * tt * tt : 0.5 * 0.22 * mafsal * mafsal + 0.22 * mafsal * (tt - mafsal) * 1.6;
  const serbest = Math.max(0, tt - mafsal);
  const cek = bagilHareket(g, [[O('cekirdek'), 11.5]]);
  return {
    g, h: kalkisYuksekligi('soyuz', g), irtifa: irtifa('soyuz', g),
    gaz: { itici: atesGaz(g, t0) * kes(g, it, 0.3), cekirdek: atesGaz(g, t0) * kes(g, O('cekirdek') - 1, 0.3), ucuncu: atesGaz(g, O('ucuncu')) },
    iticiIz: g > it ? 0.75 * Math.exp(-(g - it) / 1.2) : 0,   // Korolev haçı: ayrılan iticinin sönen kuyruk alevi (gösterim)
    iticiDon: g > it ? don : 0, iticiDis: 1.6 * serbest + 0.4 * serbest * serbest, iticiAsagi: 0.5 * 8 * serbest * serbest,
    tahliye: g > it && g < it + 2.2 ? kes(g, it + 1.6, 0.6) * smoothstep(it, it + 0.15, g) : 0,
    kaportaAci: g > O('kaporta') ? 0.6 * smoothstep(O('kaporta'), O('kaporta') + 2, g) : 0, kaportaAyr: Math.max(0, g - O('kaporta') - 1.2) * 1.4,
    cekAyr: cek.x, kuyrukAyr: Math.max(0, g - O('kuyruk')),
    buz: g < 20 ? 1 : 0, kollar: clamp01(g / 1.2),
  };
}
export const DURUM = Object.freeze({ saturn: saturnDurum, falcon: falconDurum, soyuz: soyuzDurum });

/* ── kamera çekimleri: canlandırma saatinde başlar; odak noktasına göre kamera ofseti k0→k1 ve bakış ofseti h0→h1 (m).
 *    ortam: 'rampa' (kalkış sahnesi), 'ucus' (yüksek irtifa, Dünya ufku), 'deniz' (dron gemisi). Çekimler arası kesme sert.
 *    odak: 'arac' (ofsetler araca göre), 'inis' (dron gemisi üstü iniş noktası), 's2' (ayrılan 2. kademe), 'yer' (kamera yerde sabit, bakış aracı izler). ── */
export const CEKIMLER = Object.freeze({
  /* fov: dikey görüş açısı (°; küçük = teleobjektif). kay: aracın ekranda yatay kayması (+1/6 → sağ üçte bir çizgisi). buhar: T− tahliye buharı çarpanı (yakın motor çekimlerinde < 1). ayrinti: motorlarda roket_3b_ortak/parca yakın çekim parçaları görünür (LOD). */
  saturn: [
    { a: 0, ortam: 'rampa', odak: 'arac', k0: [262, 5, 332], k1: [250, 5, 318], h0: [0, 53, 0], h1: [0, 52, 0], fov: 16, kay: 0.16, ad: 'kahraman' },
    { a: 4, ortam: 'rampa', odak: 'arac', k0: [-28, 0.4, 1.2], k1: [-25, 0.6, 0.6], h0: [0, 2.2, 0], h1: [0, 2.4, 0], fov: 22, kay: 0, buhar: 0, ayrinti: true, ad: 'motorlar' },
    { a: 10.5, ortam: 'rampa', odak: 'yer', k0: [54, 2, 36], k1: [56, 2, 38], h0: [0, 44, 0], h1: [0, 40, 0], fov: 30, kay: 0.12, ad: 'kule yanından kalkış' },
    { a: 16, ortam: 'rampa', odak: 'yer', k0: [-640, 2, 500], k1: [-640, 2, 500], h0: [0, 50, 0], h1: [0, 30, 0], fov: 8.5, kay: 0.15, ad: 'uzun odakla takip' },
    { a: 21, ortam: 'ucus', odak: 'arac', k0: [70, 10, 95], k1: [58, 22, 75], h0: [0, 36, 0], h1: [0, 40, 0], fov: 26, kay: 0.12, ad: 'CECO' },
    { a: 27, ortam: 'ucus', odak: 'arac', k0: [150, 34, 8], k1: [160, 28, 14], h0: [0, 36, 0], h1: [0, 28, 0], fov: 26, kay: 0, ad: 'ayrılma: yan profil' },
    { a: 35, ortam: 'ucus', odak: 'arac', k0: [38, 72, 52], k1: [46, 92, 66], h0: [0, 62, 0], h1: [0, 84, 0], fov: 30, kay: 0.1, ad: 'S-II ve kule' },
    { a: 42, ortam: 'ucus', odak: 'arac', k0: [62, 70, 96], k1: [70, 74, 108], h0: [0, 72, 0], h1: [0, 74, 0], fov: 30, kay: 0.1, ad: 'son' },
  ],
  falcon: [
    { a: 0, ortam: 'rampa', odak: 'arac', k0: [-152, 3, 202], k1: [-144, 3, 192], h0: [0, 35, 0], h1: [0, 34, 0], fov: 18, kay: 0.16, ad: 'kahraman' },
    { a: 3, ortam: 'rampa', odak: 'arac', k0: [9.5, 0.2, 11.5], k1: [8.2, 0.5, 9.8], h0: [0, 1.2, 0], h1: [0, 1.5, 0], fov: 26, kay: 0, buhar: 0, ayrinti: true, ad: 'oktaweb' },   // Merlin'ler çerçevenin ortasında (ayrıntılı Merlin 1D örneklenir)
    { a: 8, ortam: 'rampa', odak: 'yer', k0: [26, 2, 30], k1: [27, 2, 31], h0: [0, 30, 0], h1: [0, 22, 0], fov: 30, kay: 0.12, ad: 'kule yanından kalkış' },
    { a: 13, ortam: 'rampa', odak: 'yer', k0: [-520, 2, 400], k1: [-520, 2, 400], h0: [0, 32, 0], h1: [0, 26, 0], fov: 7, kay: 0.15, ad: 'uzun odakla takip' },
    { a: 16, ortam: 'ucus', odak: 'arac', k0: [70, 34, 6], k1: [76, 42, 12], h0: [0, 40, 0], h1: [0, 42, 0], fov: 26, kay: 0, ad: 'MECO ve ayrılma' },
    { a: 26, ortam: 'ucus', odak: 's2', k0: [36, 60, 42], k1: [30, 59, 36], h0: [0, 56, 0], h1: [0, 57, 0], fov: 30, kay: 0, ad: 'kaporta' },
    { a: 30, ortam: 'ucus', odak: 'arac', k0: [46, -14, 54], k1: [40, -4, 48], h0: [0, 10, 0], h1: [0, 14, 0], fov: 28, kay: 0.1, ad: 'giriş yakışı' },
    { a: 36.5, ortam: 'deniz', odak: 'inis', k0: [154, 26, 186], k1: [140, 22, 168], h0: [0, 15, 0], h1: [0, 16, 0], fov: 24, kay: 0.12, ad: 'iniş' },
  ],
  soyuz: [
    { a: 0, ortam: 'rampa', odak: 'arac', k0: [150, 38, 112], k1: [136, 62, 100], h0: [8, 14, -6], h1: [12, 14, -10], fov: 24, kay: 0.16, ad: 'kahraman' },   // vinç yükselir: 14 m platformun ve aracın gölgesi zeminde görünür (alçak çekimde platform arkasında kalıyordu)
    { a: 3, ortam: 'rampa', odak: 'arac', k0: [12, 1.2, 15], k1: [10.5, 1.6, 13], h0: [0, 5, 0], h1: [0, 6, 0], fov: 30, kay: 0, buhar: 0.25, ayrinti: true, ad: 'motorlar' },
    { a: 8, ortam: 'rampa', odak: 'yer', k0: [-40, 2, 36], k1: [-41, 2, 37], h0: [0, 20, 0], h1: [0, 14, 0], fov: 30, kay: 0.12, ad: 'lale kolları açılır' },
    { a: 12, ortam: 'rampa', odak: 'yer', k0: [-420, 2, 320], k1: [-420, 2, 320], h0: [0, 22, 0], h1: [0, 16, 0], fov: 6, kay: 0.15, ad: 'uzun odakla takip' },
    { a: 15, ortam: 'ucus', odak: 'arac', k0: [46, 4, 58], k1: [52, 8, 64], h0: [0, 14, 0], h1: [0, 15, 0], fov: 26, kay: 0.1, ad: 'itici yanması' },
    { a: 19.5, ortam: 'ucus', odak: 'arac', k0: [16, -52, 22], k1: [22, -66, 28], h0: [0, 6, 0], h1: [0, -8, 0], fov: 30, kay: 0, ad: 'Korolev haçı' },
    { a: 26, ortam: 'ucus', odak: 'arac', k0: [22, 40, 26], k1: [26, 44, 30], h0: [0, 38, 0], h1: [0, 40, 0], fov: 30, kay: 0.1, ad: 'kaporta' },
    { a: 31, ortam: 'ucus', odak: 'arac', k0: [26, 30, 32], k1: [34, 26, 42], h0: [0, 27, 0], h1: [0, 24, 0], fov: 30, kay: 0.1, ad: 'sıcak ayrılma' },
  ],
});
/** Çekim ve çekim içi oran (0..1). */
export function cekim(id, a) {
  const C = CEKIMLER[id]; let i = 0;
  while (i + 1 < C.length && a >= C[i + 1].a) i++;
  const son = i + 1 < C.length ? C[i + 1].a : SEKANS[id].sure;
  const u = clamp01((a - C[i].a) / Math.max(1e-6, son - C[i].a));
  return { c: C[i], i, u: u * u * u * (u * (u * 6 - 15) + 10) };
}
/** Kesit: yakıt seviyesi kademe yanma süresi boyunca doğrusal azalır (0..1 canlandırma oranı → her kademe sırayla). */
export function yakitSeviyesi(u, sira, toplamKademe) {
  const p = 1 / toplamKademe, a = sira * p;
  return 1 - clamp01((u - a) / p);
}
