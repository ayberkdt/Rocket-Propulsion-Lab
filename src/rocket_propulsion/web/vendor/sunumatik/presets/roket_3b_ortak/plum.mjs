/* plum.mjs — EGZOZ PLÜMÜ: fizik durumu (saf JS, node'da sınanır) + hacimsel ışın yürütmeli gölgelendirici.
 * 2026-12-04 ilk sürüm; 2026-12-05 fizik tabanlı yenileme (plum-fizik.mjs).
 *
 * Fizik (plum-fizik.mjs'te kaynaklı; burada yalnız bağlanır):
 *   Me = M(ε) (izantropik, süpersonik kök) · pe = pc·(p/p0)(Me)
 *   tam genişlemiş jet: Mj = M(pa/pc), Dj kütle sürekliliğinden                                    [lule.mjs jetHucresi]
 *   şok hücresi: ilk hücre Ls = 1,306·Dj·√(Mj² − 1) (Pack), ortalama 1,1·Dj·√(Mj² − 1) (Norum & Seiner);
 *     hücreler geometrik kısalır (L_k = Ls·q^k); süpersonik çekirdek 4,2 + 1,1·Mj² çap (Lau ve ark. 1979, dış değerlendirme).
 *   jet sınırının ilk açısı: eksikte Prandtl–Meyer yelpazesi, aşırıda dudak eğik şoku (θ–β–M)          [lule.mjs jetSinirAcisi]
 *   lüle içi ayrılma: Summerfield pw ≤ 0,4·pa                                                       [fizik.mjs ayrilmaliCF]
 *   Mach diski (güçlü eksik genleşme, pe/pa > 2): xM = 0,67·D*·√(p0/pa) (Ashkenas & Sherman 1966), çap 0,36·D*·√(p0/pa − 3,9)
 *     (Addy 1981), disk önü Mach Adamson–Nicholls (disk arkası p ≈ pa) → arkasındaki sıcaklık T2/T0 ≈ 0,99.
 *   Mach yansıması (aşırı genleşme): dudak şoku β, düz şok eksene re/tan β'da varır; eksenel simetride eksende küçük bir
 *     Mach diski oluşur — konum üçlü noktadan türetilmiş, YARIÇAP GÖSTERİM (korelasyon yok).
 *   Mach diski (güçlü aşırı genleşme, eğik şok çözümü yok): x ≈ 0,35·Ls, r ≈ 0,4·re — GÖSTERİM (lüle içinde ayrılma beklenir).
 *
 * Görüntü (gölgelendirici):
 *   sınır r(s)     rj çevresinde hücre fazıyla (geometrik kısalan hücreler) salınım; çıkışta re ve ilk eğim jetSinirAcisi
 *                  (genliğin eğim payı 0,55 ile kısılır: GÖSTERİM); salınım süpersonik çekirdek boyunca söner; karışım
 *                  tabakası s ile büyür (ortam basıncı yüksekse hızlı; katsayı GÖSTERİM).
 *   basınç alanı   Pack'in Fourier–Bessel çözümü (28 mod, plum-fizik packAlani) bir kez dokuya yazılır; yerel
 *                  ln(p/pa) = F·ln(pe/pa) → statik sıcaklık izantropik T = Tj·(p/pa)^((γ−1)/γ). Elmaslar bu alanın
 *                  sıcak eşkenar dörtgenleri olarak KENDİLİĞİNDEN çıkar (karakteristikler Mach açısında).
 *   sıcaklık       γ yakıtın etkin denge γ'sı (YAKIT_GAZ, RPL/CEA): Te/T0, Tj/T0 ondan; Mach diski arkası normal şok.
 *   ışınım         kurum (gri cisim): renk Planck × CIE 1931 (karaCisimTablosu), parlaklık görünür ışıklılığın 0,2 kuvveti
 *                  (GÖRÜNTÜ SIKIŞTIRMASI); gaz bantları / kemilüminesans: yakıt rengi × (T/T0)^3 (GÖSTERİM üssü);
 *                  yoğunluk çarpanı (p/p_deniz)^(1/γ) (mutlak basınç; irtifada çıkış yakını parlamaz). Kerolox'ta karışım tabakasında art yanma (yakıtça zengin CO/H₂ + hava),
 *                  ortam basıncıyla ölçekli, ~1 De sonra başlar (GÖSTERİM).
 *   türbülans      akışla taşınan iki katlı değer gürültüsü: zamanın sürekli fonksiyonu, kare kare titremez.
 *   analitik katman Mach diski (erf levha integrali), şok tabakaları (ışın–koni kesişimi) ve elmas düğümleri ışın üzerinde
 *                  kapalı biçimde eklenir; parlaklıkları aynı sıcaklık → ışınım eşlemesinden.
 *   güçlü eksik genleşme  fıçı biçimli sınır (dudaktan δ ile çıkar, ilk hücrenin ortasında en geniş, hücre sonunda daralır);
 *                  içinde ayrı bir yüzey olarak fıçı şoku (dudak → üçlü nokta, 8 kesik koni; orta şişkinlik GÖSTERİM);
 *                  ince düzlemsel Mach diski (xM, DM; çizim kalınlığı 0,03·Rd); disk önünde koyu, soğuk genleşen çekirdek;
 *                  disk arkasında ses altı sıcak cep (p ≈ pa, T ≈ T2; mercek biçimi GÖSTERİM); üçlü noktadan dışa yansıyan
 *                  şok (açı ~30°, GÖSTERİM) ve kayma çizgisi; sonraki hücreler q dizisiyle kısalır ve söner.
 *   kurum soğurması ön-arka birleştirme: kurumlu plüm arkasını örter ve dış kabukta koyu duman bırakır (ONE /
 *                  ONE_MINUS_SRC_ALPHA karışımı; kurumsuz yakıtta alfa ≈ 0, yani toplamsal). Katsayılar GÖSTERİM.
 *   tepe sıkıştırması renk tonunu koruyarak en büyük kanalı 1,1 üstünde logaritmik büyütür (doygun beyaz yerine kara cisim
 *                  turuncu-sarısı; görüntü işlemi).
 *   vakum          geniş, sönük yelpaze: yoğunluk ~ (re/r)², gaz genleştikçe soğur.
 * Renk tabloları fotoğraf gözlemine ve tayf bilgisine dayalı GÖSTERİMDİR (ölçülmüş tayf değil). Işın adımı ≤ 64.
 *
 * Geriye uyum: plumKur(THREE, { re, uzunluk, yakit, parlak, adim, uzunlukMaks? }) → { mesh, uniforms, yakit(ad), guncelle(durum, { zaman, gaz }) };
 *   uCekirdek / uKenar uniformları dışarıdan değiştirilebilir (Falcon TEA-TEB yeşili): varsayılana oranları renk tonu olur.
 *   plumDurumu alanları korunur; yeni alanlar: fizik (plumYapisi), pc, g, MeEtkin, peEtkin.
 *
 * Eksen sözleşmesi: çıkış düzlemi yerel y = 0, akış −Y yönünde (motor dik dururken aşağı). */
import { alanOrani, basincOrani, machAlandan, ayrilmaliCF, sicaklikOrani } from '../roket_motor_ortak/fizik.mjs';
import { jetHucresi, jetSinirAcisi } from '../roket_motor_ortak/lule.mjs';
import { plumYapisi, packAlani, karaCisimTablosu, YAKIT_GAZ, ASHKENAS_SHERMAN, ADDY } from './plum-fizik.mjs';

export { ASHKENAS_SHERMAN };
const PA_DENIZ = 101325;

/** Yakıt görünüm tabloları (gösterim). cekirdek/kenar/disk: eski alanlar (roket_ileri_motor_3b/plum-ileri.mjs kullanır).
 *  Yeni: gaz (gaz bandı / kemilüminesans rengi, soğuk çekirdek), sok (şok arkası sıcak gaz), kurumIsima (gri cisim kurum
 *  payı 0–1), art (art yanma gücü). Tayf gerekçesi: kerolox kurum sürekli tayfı; metalox CH* 431 nm ve C₂ Swan bantları
 *  (mavi), şokta kızıl-pembe; hidrolox görünürde zayıf (OH 306 nm morötesi, H₂O kızılötesi) → neredeyse saydam mavi-mor. */
export const PLUM_YAKIT = Object.freeze({
  kerolox: { ad: 'LOX / RP-1', cekirdek: [1.0, 0.82, 0.5], kenar: [1.0, 0.42, 0.12], disk: [1.0, 0.95, 0.85], yogunluk: 1.0, kurum: 0.55,
    gaz: [1.0, 0.55, 0.25], sok: [1.0, 0.8, 0.55], kurumIsima: 0.9, art: 1.0 },
  metalox: { ad: 'LOX / CH₄', cekirdek: [0.55, 0.62, 1.0], kenar: [0.95, 0.5, 0.35], disk: [0.95, 0.85, 1.0], yogunluk: 0.7, kurum: 0.08,
    gaz: [0.28, 0.42, 1.0], sok: [1.0, 0.42, 0.72], kurumIsima: 0.1, art: 0.2 },
  hidrolox: { ad: 'LOX / LH₂', cekirdek: [0.62, 0.55, 1.0], kenar: [0.85, 0.5, 0.9], disk: [1.0, 0.72, 0.62], yogunluk: 0.35, kurum: 0.0,
    gaz: [0.42, 0.38, 1.0], sok: [0.7, 0.5, 1.0], kurumIsima: 0.0, art: 0.06 },
  kati: { ad: 'APCP katı', cekirdek: [1.0, 0.95, 0.85], kenar: [1.0, 0.72, 0.4], disk: [1.0, 1.0, 0.95], yogunluk: 1.4, kurum: 0.3,
    gaz: [1.0, 0.85, 0.6], sok: [1.0, 0.95, 0.85], kurumIsima: 0.85, art: 0.5 },
  hipergolik: { ad: 'N₂O₄ / UDMH', cekirdek: [1.0, 0.62, 0.45], kenar: [0.95, 0.4, 0.35], disk: [1.0, 0.85, 0.75], yogunluk: 0.6, kurum: 0.05,
    gaz: [1.0, 0.5, 0.4], sok: [1.0, 0.7, 0.6], kurumIsima: 0.2, art: 0.3 },
});

/**
 * Plüm durumu (saf). g: özgül ısı oranı, eps: alan oranı, pc, pa: Pa, re: çıkış yarıçapı (m).
 * Döner: { tur: 'vakum'|'az'|'uyumlu'|'asiri'|'ayrik', Me, pe, peOran(pe/pa), Mj, rj, Ls, sinirAci, machDiski|null, ayrilma|null,
 *          reEtkin, pa, machYansimasi|null, fizik, pc, g, MeEtkin, peEtkin }
 */
export function plumDurumu({ g = 1.2, eps, pc, pa, re }) {
  const Me = machAlandan(eps, g, 'ust'), pe = pc * basincOrani(Me, g);
  const rt = re / Math.sqrt(eps);
  if (!(pa > 0)) {
    const s = jetSinirAcisi(Me, g, pe / pc, 0);
    return { tur: 'vakum', Me, pe, peOran: Infinity, Mj: null, rj: re * 3, Ls: null, sinirAci: s.aci, machDiski: null, ayrilma: null, reEtkin: re, pa: 0, machYansimasi: null,
      fizik: plumYapisi({ g, eps, pc, pa: 0, re }), pc, g, MeEtkin: Me, peEtkin: pe };
  }
  const ayr = ayrilmaliCF(g, eps, pc, pa);
  const epsEtkin = ayr.ayrik ? Math.max(1.0001, ayr.epsAyrilma) : eps;
  const MeE = ayr.ayrik ? machAlandan(epsEtkin, g, 'ust') : Me;
  const peE = ayr.ayrik ? pc * basincOrani(MeE, g) : pe;
  const reE = ayr.ayrik ? rt * Math.sqrt(epsEtkin) : re;     // ayrılan akış, ayrılma kesitinin yarıçapında bir jet gibi çıkar
  const jet = jetHucresi(MeE, g, pa / pc, reE);
  const sinir = jetSinirAcisi(MeE, g, peE / pc, pa / pc);
  const peOran = pe / pa;
  let tur = Math.abs(peE / pa - 1) < 0.03 ? 'uyumlu' : peE > pa ? 'az' : 'asiri';
  if (ayr.ayrik) tur = 'ayrik';
  const fizik = plumYapisi({ g, eps: epsEtkin, pc, pa, re: reE, Me: MeE, peE, reE });
  fizik.reBogaz = rt;
  let machDiski = null;
  if (peE / pa > 2.0) {
    const N = pc / pa, Ds = 2 * rt, d = fizik.disk;
    machDiski = { x: ASHKENAS_SHERMAN * Ds * Math.sqrt(N), r: 0.5 * ADDY.a * Ds * Math.sqrt(Math.max(0, N - ADDY.b)), M1: d?.M1 ?? null, T2T0: d?.T2T0 ?? null,
      kaynak: 'xM Ashkenas & Sherman 1966, DM Addy 1981 (ses hızlı lüle bağıntıları; süpersonik çıkışta yaklaşık)' };
  } else if (sinir.tur === 'mach-diski' && jet) machDiski = { x: 0.35 * jet.Ls, r: 0.4 * reE, kaynak: 'gösterim' };
  let machYansimasi = null;
  if (!machDiski && jet && (tur === 'asiri' || tur === 'ayrik')) {
    const d = fizik.dudak;
    machYansimasi = d?.cozum
      ? { x: d.machDiski.x, r: d.machDiski.r, beta: d.beta, theta: d.theta, xEksen: d.xEksen, T2T0: d.machDiski.T2T0, yansima: d.yansima, kaynak: 'konum türetilmiş (dudak şoku β, düz şok); yarıçap gösterim (eksenel simetride düzgün yansıma yok)' }
      : { x: 0.4 * jet.Ls, r: 0.3 * reE, kaynak: 'gösterim' };
  }
  return {
    tur, Me, pe, peOran, Mj: jet?.Mj ?? null, rj: jet ? jet.Dj / 2 : reE, Ls: jet?.Ls ?? reE * 4, sinirAci: sinir.aci, machDiski,
    ayrilma: ayr.ayrik ? { epsAyrilma: ayr.epsAyrilma, rAyrilma: reE, peTam: ayr.peTam } : null, reEtkin: reE, pa, machYansimasi,
    fizik, pc, g, MeEtkin: MeE, peEtkin: peE,
  };
}

/** Hücre sayısı ve elmas genliği (gösterim kuralı): genlik ∝ |ln(pe/pa)|, en çok 1. */
export function elmasGenligi(durum) {
  if (durum.tur === 'vakum') return 0;
  const r = durum.tur === 'ayrik' ? 0.6 : Math.abs(Math.log(Math.max(1e-6, durum.peOran)));
  return Math.min(1, r / 1.2);
}

/** Hücre fazı k(s) (plum-fizik hucreFaz ile aynı; gölgelendiricinin ikizi). */
const faz = (s, L1, q) => (q >= 0.99999 ? s / L1 : Math.log(Math.max(0.02, 1 - s * (1 - q) / L1)) / Math.log(q));

/** Gölgelendiricideki sınır yarıçapının JS ikizi (vekil silindirin yarıçapını sıkı tutmak için).
 *  u: { vakum, re, rj, Ls, sinir, paOran, L1?, q?, Lc? } — L1/q/Lc verilmezse eski davranış (Ls periyodu, 2,2·Ls sönüm). */
export function sinirYaricapi(s, u) {
  if (u.vakum) return u.re + s * Math.tan(Math.min(1.3, Math.max(0.05, u.sinir)) * 0.6);
  const L1 = u.L1 ?? u.Ls, q = u.q ?? 1, Lc = u.Lc ?? (2.2 * u.Ls / 1.2);
  const k = faz(s, L1, q), ph = 2 * Math.PI * k, D = Math.exp(-s / (1.2 * Lc)), Lk = L1 * q ** k;
  const r = u.rj + (u.re - u.rj) * Math.cos(ph) * D + 0.55 * Math.tan(u.sinir) * Lk / (2 * Math.PI) * Math.sin(ph) * D;
  return Math.max(0.18 * u.re, r + s * (0.02 + 0.05 * u.paOran));
}

const V = /* glsl */`
  varying vec3 vPos;
  void main(){ vPos = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;

const F = /* glsl */`
  precision highp float;
  varying vec3 vPos;
  uniform vec3 uKamera;            // kamera, yerel uzayda
  uniform float uR, uL, uSon;      // ışın sınırı: silindir yarıçapı ve boyu; uSon: plümün sönüm boyu (0,36·görünen boy)
  uniform vec4 uYans;              // güçlü Mach diski: x,y = yansıyan şokun sınıra vardığı (s, r); z = kayma çizgisi sonu s; w = fıçı orta şişkinliği
  uniform float uRe, uRj, uL1, uQ, uLc, uSinir, uTur, uVakum, uZaman, uParlak, uYogun, uPaOran, uAdim;
  uniform float uLnP, uLnP1, uGk, uGi, uTj, uTe, uT0K, uDiskT, uDiskYog, uOdak, uKurumI, uArt, uKurum, uLnD;
  uniform float uZarf, uZarfTan, uZarfSog;   // zarf kipi (secenek.zarf); uZarf = 0 iken eski yol, çıktı değişmez
  uniform vec3 uGaz, uSok, uKenarG, uTint;
  uniform vec3 uDisk;              // x: konum s, y: yarıçap, z: 1 güçlü Mach diski, 2 Mach yansıması (küçük), 0 yok
  uniform sampler2D uPack;         // Pack basınç alanı F(k/8, r/R), RGBA8: F = 4·R − 2
  uniform vec4 uBB[16];            // kara cisim: doğrusal sRGB rengi + sıkıştırılmış ışıklılık, T = 800…4000 K

  float h13(vec3 p){ p = fract(p * 0.1031); p += dot(p, p.zyx + 31.32); return fract((p.x + p.y) * p.z); }
  float gurultu(vec3 p){ vec3 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(mix(h13(i), h13(i + vec3(1,0,0)), f.x), mix(h13(i + vec3(0,1,0)), h13(i + vec3(1,1,0)), f.x), f.y),
               mix(mix(h13(i + vec3(0,0,1)), h13(i + vec3(1,0,1)), f.x), mix(h13(i + vec3(0,1,1)), h13(i + vec3(1,1,1)), f.x), f.y), f.z); }

  /* ── analitik katmanlar: ışın üzerinde kapalı biçimli integraller (adım örneklemesi yok → gren yok) ── */
  float erfY(float x){   // Abramowitz–Stegun 7.1.26 (|hata| < 1,5e−7)
    float sg = sign(x); x = abs(x); float t = 1.0 / (1.0 + 0.3275911 * x);
    return sg * (1.0 - ((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * exp(-x * x));
  }
  float diskIntegral(vec3 o, vec3 d, float sD, float sig, float R){
    float a = dot(d.xz, d.xz), b = dot(o.xz, d.xz), c = dot(o.xz, o.xz) - R * R, ta, tb;
    if (a < 1e-10) { if (c >= 0.0) return 0.0; ta = 0.0; tb = 1e6; }
    else { float D = b * b - a * c; if (D <= 0.0) return 0.0; float q = sqrt(D); ta = (-b - q) / a; tb = (-b + q) / a; }
    ta = max(ta, 0.0);
    float k = -d.y, s0 = -o.y;
    if (abs(k) > 1e-6) { float t1 = (sD - 3.0 * sig - s0) / k, t2 = (sD + 3.0 * sig - s0) / k; ta = max(ta, min(t1, t2)); tb = min(tb, max(t1, t2)); }
    else if (abs(s0 - sD) > 3.0 * sig) return 0.0;
    if (tb <= ta) return 0.0;
    float ua = (s0 + k * ta - sD) / sig, ub = (s0 + k * tb - sD) / sig;
    if (abs(ub - ua) < 1e-3) return (tb - ta) * exp(-ua * ua);
    return sig * 0.8862269 / abs(k) * abs(erfY(ub) - erfY(ua));
  }
  /* kesik koni şok tabakası (s1, r1) → (s2, r2): teğet bakışta parlak ince çizgi, yüzden bakınca saydam */
  float koniTabaka(vec3 o, vec3 d, float s1, float r1, float s2, float r2, float e1, float e2){
    float T = (r2 - r1) / (s2 - s1), s0 = -o.y;
    float A0 = r1 + (s0 - s1) * T, A1 = -d.y * T;
    float a = dot(d.xz, d.xz) - A1 * A1, b = dot(o.xz, d.xz) - A0 * A1, c = dot(o.xz, o.xz) - A0 * A0;
    float D = b * b - a * c; if (abs(a) < 1e-8 || D < 0.0) return 0.0;
    float q = sqrt(D), top = 0.0;
    for (int i = 0; i < 2; i++) {
      float t = (-b + (i == 0 ? -q : q)) / a;
      vec3 p = o + d * t; float s = -p.y;
      if (t <= 0.0 || s < s1 || s > s2 || A0 + A1 * t < 0.0) continue;
      float r = max(length(p.xz), 1e-5);
      vec3 n = normalize(vec3(p.x / r, T, p.z / r));
      float g = 1.0 - abs(dot(n, d)); g *= g;
      top += mix(e1, e2, (s - s1) / (s2 - s1)) * 8.0 * g * g;
    }
    return top;
  }
  /* eksen üstünde anizotrop Gauss topak: ışının en yakın yaklaşım çarpanı (tepe 1) */
  float topak(vec3 o, vec3 d, float sC, float ls, float lr){
    vec3 p0 = o + vec3(0.0, sC, 0.0), Q = vec3(1.0 / (lr * lr), 1.0 / (ls * ls), 1.0 / (lr * lr));
    float a = dot(d * d, Q), b = dot(d * p0, Q), c = dot(p0 * p0, Q);
    if (-b / a < 0.0) return 0.0;
    return exp(-max(0.0, c - b * b / a));
  }

  /* hücre fazı: geometrik kısalan hücreler (L_k = L1·q^k); k = 1 birinci hücrenin sonu (JS ikizi: faz) */
  float hucreFaz(float s){ return uQ > 0.99999 ? s / uL1 : log(max(0.02, 1.0 - s * (1.0 - uQ) / uL1)) / log(uQ); }
  float hucreBas(float k){ return uQ > 0.99999 ? k * uL1 : uL1 * (1.0 - pow(uQ, k)) / (1.0 - uQ); }

  /* sınır yarıçapı (JS ikizi: sinirYaricapi) */
  float sinirR(float s){
    if (uVakum > 0.5) return uRe + s * tan(clamp(uSinir, 0.05, 1.3) * 0.6);
    float k = hucreFaz(s), ph = 6.2831853 * k, D = exp(-s / (1.2 * uLc)), Lk = uL1 * pow(uQ, k);
    float r = uRj + (uRe - uRj) * cos(ph) * D + 0.55 * tan(uSinir) * Lk / 6.2831853 * sin(ph) * D;
    return max(0.18 * uRe, r + s * (0.02 + 0.05 * uPaOran));
  }

  /* Pack basınç alanı: F(k, ρ), ρ = r/R; 8 hücreden sonra ve sınır dışında 0 */
  float packF(float k, float rho){
    if (k > 7.95 || rho >= 1.0) return 0.0;
    return textureLod(uPack, vec2(k / 8.0, rho), 0.0).r * 4.0 - 2.0;   // döngüde türev yok: açık LOD
  }
  /* kara cisim tablosu: T/T0 → (renk, ışıklılık) */
  vec4 karaCisim(float T){
    float t = clamp((T * uT0K - 800.0) / 3200.0, 0.0, 1.0) * 15.0; int i = int(min(floor(t), 14.0));
    return mix(uBB[i], uBB[i + 1], t - float(i));
  }
  /* birim yoğunlukta ışınım: kurum gri cismi (Planck rengi) + gaz bantları (yakıt rengi × (T/T0)^4) */
  vec3 isinim(float T){
    vec4 b = karaCisim(T);
    vec3 gaz = mix(uGaz, uSok, smoothstep(0.5, 0.95, T)) * (T * T * T) * 5.0;
    return mix(gaz, b.rgb * b.a * 6.5, uKurumI) * uTint;
  }
  /* güçlü eksik genleşmede fıçı şokunun yarıçapı (t = s/sD) */
  float ficiR(float t, float R){ return min(0.94 * R, mix(uRe * 0.97, uDisk.y, t) + uYans.w * sin(3.14159 * t) * (1.0 - 0.25 * t)); }

  /* statik sıcaklık T/T0 ve ln(p/pa) */
  vec2 durum(float s, float r, float R){
    float k = hucreFaz(s), rho = r / R;
    float A = exp(-s / uLc);                                      // şok örüntüsü süpersonik çekirdekle söner
    float lnp = packF(k, rho) * uLnP * A, wCep = 0.0;
    if (uDisk.z > 0.5 && uDisk.z < 1.5) {                         // güçlü Mach diski: fıçının içi disk önüne dek genleşir
      float sD = uDisk.x;
      if (s < sD) { float t = s / sD; if (r < ficiR(t, R)) lnp = mix(uLnP, uLnP1, pow(t, 0.6)); }
      else {
        lnp *= 0.6;
        /* disk arkası ses altı cep: normal şoktan geçen gaz yavaşlar, p ≈ pa (Adamson–Nicholls), T ≈ T2 ≈ T0; mercek biçimi
           (boy 0,7·Rd, kayma çizgileriyle çevrili) GÖSTERİM */
        float u = (s - sD) / (0.7 * uDisk.y);
        if (u < 1.0) {
          float rp = uDisk.y * sqrt(max(0.0, 1.0 - u)) * 0.95;
          wCep = (1.0 - smoothstep(0.75, 1.0, r / max(rp, 1e-4))) * (1.0 - smoothstep(0.6, 1.0, u)) * 0.85;
        }
      }
    }
    return vec2(mix(clamp(uTj * exp(uGk * lnp), 0.08, 1.0), uDiskT, wCep), mix(lnp, 0.0, wCep));
  }

  /* ── ZARF KİPİ (secenek.zarf; uZarf = 0 iken hiç çağrılmaz) ── yakın çekim için karışım tabakası zarfı:
     dış kenar Ro = max(sınır, re + s·tan αo) — αo çağıranın VARSAYIMI; iç kenar (potansiyel çekirdek) Ri = re·(1 − s/Lc), Lc Lau
     çekirdek boyu (uLc). Radyal profil yumuşak (smoothstep), kenar akışla taşınan düşük frekanslı türbülansla oynar (uZaman'ın
     sürekli fonksiyonu: aynı t → aynı kare). Sıcaklık çekirdek T'sinden (Pack alanı) ortam 288 K'ya karışır; çekirdek sıcaklığı
     s/(uZarfSog·re) ile düşer (kurumun ışınımla soğuması, GÖSTERİM). Art yanma karışım tabakasının ortasında; kurum dış kabukta
     ışınımı söndürür ve koyu duman bırakır. Katsayılar GÖSTERİM. */
  vec3 isimaZarf(vec3 p, out float sog){
    sog = 0.0;
    float s = -p.y; if (s < 0.0 || s > uL) return vec3(0.0);
    float r = length(p.xz), Rs = sinirR(s);
    float Ro = max(Rs, uRe + s * uZarfTan), Ri = max(0.0, min(Rs, uRe) * (1.0 - s / uLc));
    if (r > Ro * 1.7) return vec3(0.0);
    vec3 q = vec3(p.x / uRe, s / uRe - uZaman * 2.4, p.z / uRe);
    float n1 = gurultu(q * vec3(1.3, 0.3, 1.3));
    float n2 = gurultu(q * vec3(3.2, 0.8, 3.2) + n1 * 1.6);
    float tb = n1 * 0.7 + n2 * 0.3;
    float w = max(Ro - Ri, 0.02 * uRe), x = (r - Ri) / w;
    x += (tb - 0.5) * 0.7 * clamp(x + 0.3, 0.0, 1.0);            // türbülanslı kenar: çekirdekte az, dışta çok
    float f = 1.0 - smoothstep(0.0, 1.15, x);                     // 1 çekirdek, 0 ortam
    vec2 st = durum(s, min(r, Rs * 0.999), Rs);
    float Ta = 288.0 / uT0K;
    float Tc = mix(Ta, st.x, 1.0 / (1.0 + s / (uZarfSog * uRe)));
    float T = mix(Ta, Tc, pow(f, 0.55));
    float yogP = (r < Rs ? exp(uGi * st.y) : 1.0) * pow(max(uPaOran, 1e-6), uGi);   // mutlak basınca göre (isima'daki not)
    vec3 c = isinim(T) * yogP * f * f * (0.72 + 0.56 * tb);       // kurumlu türbülans dokusu (GÖSTERİM genliği)
    float kab = 4.0 * f * (1.0 - f), artBas = smoothstep(0.8 * uRe, 4.0 * uRe, s);
    vec4 ab = karaCisim(2350.0 / uT0K);
    c += (ab.rgb * ab.a * 2.4 * uKurumI + uKenarG * (1.0 - uKurumI) * 0.35) * kab * (0.25 + 1.5 * tb * tb) * uArt * artBas * uTint * 0.5;
    c *= mix(1.0, 0.45, uKurum * (1.0 - f));
    float yog = min(1.0, (uRe * uRe) / (Ro * Ro) * 1.7);
    float bas = smoothstep(0.0, 0.05 * uRe, s), sonum = exp(-s / uSon);
    float dumanW = mix(0.2, 1.0, 1.0 - f) * mix(0.35, 1.0, smoothstep(0.1 * uL, 0.6 * uL, s));
    sog = uKurum * 0.7 / uRe * dumanW * (1.0 - smoothstep(0.9, 1.4 + 0.3 * tb, r / Ro)) * yog * bas * exp(-s / (2.2 * uSon));
    return c * bas * sonum * yog * uYogun;
  }

  vec3 isima(vec3 p, out float sog){
    sog = 0.0;
    float s = -p.y; if (s < 0.0 || s > uL) return vec3(0.0);
    float r = length(p.xz), R = sinirR(s), rho = r / R;
    if (rho > 1.75) return vec3(0.0);
    float bas = smoothstep(0.0, 0.05 * uRe, s), sonum = exp(-s / uSon);
    /* kesme tabakası türbülansı: akışla taşınır, akış yönünde uzatılmış iki kat (zamanın sürekli fonksiyonu) */
    vec3 q = vec3(p.x / uRe, s / uRe - uZaman * 3.2, p.z / uRe);
    float n1 = gurultu(q * vec3(2.4, 0.55, 2.4));
    float n2 = gurultu(q * vec3(6.0, 1.5, 6.0) + n1 * 1.8);
    float tb = n1 * 0.62 + n2 * 0.38;
    float kalin = uVakum > 0.5 ? 0.6 : 0.08 + 0.42 * (1.0 - exp(-s / (1.5 * uLc)));
    float ic = 1.0 - smoothstep(1.0 - kalin, 1.0 + kalin * (0.5 + 0.9 * tb), rho);   // jet içi (karışım tabakası yumuşak kenar)
    vec3 c;
    if (uVakum > 0.5) {
      float T = uTe * pow(uRe / R, 0.45);
      c = isinim(T) * exp(-pow(rho / 0.75, 2.0) * 1.6) * 1.6;
    } else {
      vec2 st = durum(s, min(r, R * 0.999), R);
      /* yoğunluk: izantropik ρ ∝ p^(1/γ), MUTLAK basınca göre (p/p_deniz)^(1/γ) = (p/pa)^(1/γ)·(pa/p_deniz)^(1/γ). Yalnız
         (p/pa) kullanılınca irtifada çıkış yakını (p ≈ pe, irtifadan bağımsız) pe/pa kat parlıyordu: 45 km'de ×170, beş plüm
         opak bir topa dönüyordu. Deniz düzeyinde çarpan 1 (eski görünüm aynen); genleşmiş dış bölge p → pa ile söner. */
      float yogP = exp(uGi * st.y) * pow(max(uPaOran, 1e-6), uGi);
      c = isinim(st.x) * yogP * ic;
      /* çekirdek sonrası: karışmış sıcak gaz, sıcaklık çekirdek sonunda Tj'den düşer */
      c *= mix(1.0, 0.55, smoothstep(0.6 * uLc, 1.4 * uLc, s));
    }
    /* karışım tabakası ve art yanma: yakıtça zengin egzoz (CO, H₂) ortam havasıyla yanar — kerolox'ta belirgin */
    float kabuk = exp(-pow((rho - 0.95) / 0.3, 2.0)) * (1.0 - smoothstep(1.0, 1.0 + kalin * (0.6 + 0.9 * tb), rho) * 0.7);
    float artBas = smoothstep(0.8 * uRe, 4.0 * uRe, s);
    vec4 ab = karaCisim(2350.0 / uT0K);
    c += (ab.rgb * ab.a * 2.4 * uKurumI + uKenarG * (1.0 - uKurumI) * 0.35) * kabuk * (0.2 + 1.7 * tb * tb * tb) * uArt * artBas * uTint;
    c += uKenarG * kabuk * 0.04 * (0.4 + tb) * uTint;
    /* kurum: dış kabukta ışınımı söndürür (duman), çekirdeği örtmez */
    c *= mix(1.0, 0.5, uKurum * smoothstep(0.65, 1.15, rho));
    /* kütle korunumu: kesit genişledikçe yoğunluk ~ (re/R)² */
    float yog = min(1.0, (uRe * uRe) / (R * R) * (uVakum > 0.5 ? 1.6 : 1.7));
    /* kurum soğurması (gri cisim, optik kalınlık ~ kurum yükü × yoğunluk): kurumlu plüm arkasını örter, dış kabukta duman
       koyu iz bırakır; ışınım ön-arka birleştirmeyle söner. Sıcak çekirdekte zayıf (kurum orada ışır), dış kabukta ve akış
       aşağıda soğuyan dumanda güçlü. Katsayı 0,7/re ve ağırlıklar GÖSTERİM */
    float dumanW = mix(0.15, 1.0, smoothstep(0.75, 1.2, rho)) * mix(0.35, 1.0, smoothstep(0.1 * uL, 0.6 * uL, s));
    sog = uKurum * 0.7 / uRe * dumanW * (1.0 - smoothstep(1.05, 1.6 + 0.5 * tb, rho)) * yog * bas * exp(-s / (2.2 * uSon)) * (uVakum > 0.5 ? 0.15 : 1.0);
    return c * bas * sonum * yog * uYogun;
  }

  /* Şok yapısı (analitik): Mach diski (levha) + arkasındaki sıcak cep, üçlü noktadan yansıyan şok kolu, gelen şok (fıçı ya
     da dudak şoku); elmaslar: her hücrede karakteristik konileri (X) ve sıcaklık tepesinde düğüm. Parlaklık isinim(T)'den. */
  vec3 sokYapisi(vec3 o, vec3 d){
    vec3 c = vec3(0.0);
    float sD = uDisk.x, Rd = uDisk.y, sonL = uSon;
    bool disk = uDisk.z > 0.5 && sD < uL && uVakum < 0.5;
    if (disk) {
      vec3 sicak = isinim(uDiskT);
      float guc = exp(-sD / sonL);
      bool guclu = uDisk.z < 1.5;
      /* disk: ince düzlemsel normal şok (kalınlık birkaç serbest yol; burada 0,03·Rd çizim kalınlığı). Eksende şok en
         güçlü (M1 en büyük): merkez ağırlıklı iki halka, üçlü noktaya doğru söner */
      float sig = guclu ? min(0.012 * uL1, 0.03 * Rd) : min(0.02 * uL1, 0.15 * Rd);
      float dI = (0.35 * diskIntegral(o, d, sD, sig, Rd) + 0.65 * diskIntegral(o, d, sD, sig, Rd * 0.6)) / (sig * 1.7724539);
      c += sicak * dI * (guclu ? 1.25 : 1.1) * uDiskYog * guc;
      if (!guclu) c += sicak * topak(o, d, sD + 0.18 * Rd, 0.22 * Rd, 0.85 * Rd) * 0.6 * uDiskYog * guc;   // yansımada küçük sıcak cep
      if (guclu) {
        /* yansıyan şok: üçlü noktadan dışa, sınıra (uYans.xy); kayma çizgisi: üçlü noktadan akış aşağı (uYans.z) */
        c += mix(sicak, isinim(uTj), 0.4) * koniTabaka(o, d, sD, Rd, uYans.x, uYans.y, 1.0, 0.3) * 0.32 * guc;
        c += sicak * koniTabaka(o, d, sD, Rd, uYans.z, Rd * 0.82, 0.5, 0.0) * 0.07 * guc;
        /* fıçı şoku: dudaktan üçlü noktaya eğri yüzey (8 kesik koni); sınırın içinde ayrı bir zarf */
        float rP = uRe * 0.97;
        for (int i = 1; i <= 8; i++) {
          float t = float(i) / 8.0, sY = t * sD, rY = ficiR(t, sinirR(sY));
          c += isinim(mix(uTe, uDiskT, 0.55)) * koniTabaka(o, d, sY - sD / 8.0, rP, sY, rY, 0.15 + 0.3 * t, 0.15 + 0.3 * t + 0.0375) * 0.2 * guc;
          rP = rY;
        }
        /* jet sınırı (temas yüzeyi): ilk hücre boyunca sönük kenar çizgisi */
        float sP = 0.0, rB = uRe;
        for (int i = 1; i <= 8; i++) {
          float sY = float(i) / 8.0 * uL1, rY = sinirR(sY);
          c += uKenarG * uTint * koniTabaka(o, d, sP, rB, sY, rY, 0.05, 0.05) * 0.5 * guc;
          sP = sY; rB = rY;
        }
      } else {
        float sK = min(uL, sD + (1.0 - uOdak) * uL1);
        c += mix(sicak, isinim(uTj), 0.5) * koniTabaka(o, d, sD, Rd, sK, 0.96 * sinirR(sK), 1.0, 0.1) * 0.25 * guc;   // yansıyan şok
        c += isinim(mix(uTe, uDiskT, 0.45)) * koniTabaka(o, d, 0.0, uRe * 0.97, sD, Rd, 0.25, 1.0) * 0.3 * guc;   // dudak şoku
      }
    }
    /* hücre gücü: basınç uyumsuzluğu |ln(pe/pa)| ile çıkış akışının ıraksama açısından gelen eşdeğer pay uLnD'nin büyüğü
       (uyumlu basınçta da çan lülesinin ıraksak çıkış akışı eksene dönerken hücre dizisi oluşur; guncelle'deki not) */
    float lnG = max(abs(uLnP), uLnD);
    if (uVakum < 0.5 && lnG > 0.02) {
      float genlik = min(1.0, lnG / 1.2);
      for (int n = 0; n < 7; n++) {
        float k = float(n), s0 = hucreBas(k), s1 = hucreBas(k + 1.0), Lk = s1 - s0;
        if (s0 > uL) break;
        float sF = s0 + uOdak * Lk;                                // karakteristiklerin eksende buluştuğu yer
        float sT = uTur < -0.5 ? s1 : sF;                          // sıcaklık tepesi: eksikte hücre sonu, aşırıda odak
        if (disk && sD > s0 - 0.2 * Lk && sD < s1) continue;       // bu hücreyi Mach diski ve kolları çizer
        float A = exp(-sT / uLc) * genlik * exp(-sT / (uSon * 1.6667));
        float Tt = clamp(uTj * exp(uGk * lnG * exp(-sT / uLc) * 1.1), 0.08, 1.0);
        vec3 renk = isinim(Tt);
        c += renk * (koniTabaka(o, d, s0, 0.95 * sinirR(s0), sF, 0.0, 0.05, 1.0) + koniTabaka(o, d, sF, 0.0, min(s1, sF + (sF - s0)), 0.95 * sinirR(min(s1, sF + (sF - s0))), 1.0, 0.05)) * 0.12 * A;
        c += renk * topak(o, d, sT, 0.08 * Lk, 0.16 * sinirR(sT)) * 3.0 * A;
      }
    }
    return c;
  }

  void main(){
    vec3 o = uKamera, d = normalize(vPos - uKamera);
    /* silindir x²+z² = R², y ∈ [−L, 0] */
    float a = dot(d.xz, d.xz), b = 2.0 * dot(o.xz, d.xz), c = dot(o.xz, o.xz) - uR * uR;
    float disk = b * b - 4.0 * a * c; if (disk < 0.0 || a < 1e-8) discard;
    float sq = sqrt(disk), t0 = (-b - sq) / (2.0 * a), t1 = (-b + sq) / (2.0 * a);
    float ty0 = (0.0 - o.y) / d.y, ty1 = (-uL - o.y) / d.y; float tyMin = min(ty0, ty1), tyMax = max(ty0, ty1);
    t0 = max(max(t0, tyMin), 0.0); t1 = min(t1, tyMax); if (t1 <= t0) discard;
    /* adım titreşimi: zamandan bağımsız aralıklı gradyan gürültüsü (kare kare kaynayan gren yok) */
    float dt = (t1 - t0) / uAdim, j = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
    vec3 top = vec3(0.0); float gec = 1.0;      // gec: kameraya dek geçirgenlik (ön-arka birleştirme)
    for (int i = 0; i < 64; i++){
      if (float(i) >= uAdim) break;
      vec3 p = o + d * (t0 + (float(i) + j) * dt);
      float sg; vec3 e;
      if (uZarf > 0.5 && uVakum < 0.5) e = isimaZarf(p, sg); else e = isima(p, sg);   // zarf kipi (varsayılan kapalı)
      top += e * dt * gec;
      gec *= exp(-sg * dt);
    }
    top += sokYapisi(o, d) * uRe * uYogun;
    top *= uParlak / uRe;
    /* renk tonunu koruyan tepe sıkıştırması: kanal oranları sabit, en büyük kanal 1,1 üstünde logaritmik büyür. Aşırı parlak
       kurumlu plüm ACES ve bloom'da beyaza doymaz, kara cisim turuncu-sarısı kalır (GÖRÜNTÜ işlemi, fizik değil) */
    float mx = max(top.r, max(top.g, top.b));
    if (mx > 1.1) top *= (1.1 + 0.55 * log(mx / 1.1)) / mx;
    gl_FragColor = vec4(top, 1.0 - gec);        // ön çarpılmış: renk = ışınım, alfa = örtme (ONE, ONE_MINUS_SRC_ALPHA)
  }`;

/* ── paylaşılan dokular ve tablolar (THREE başına bir kez) ── */
const ORTAK = new WeakMap();
let BB = null;
function ortakVeri(THREE) {
  if (ORTAK.has(THREE)) return ORTAK.get(THREE);
  const A = packAlani({ hucre: 8, nx: 64, nr: 48, modlar: 28 });
  const veri = new Uint8Array(A.W * A.nr * 4);
  for (let i = 0; i < A.W * A.nr; i++) { const v = Math.round(Math.min(1, Math.max(0, (A.F[i] + 2) / 4)) * 255); veri.set([v, v, v, 255], i * 4); }
  const doku = new THREE.DataTexture(veri, A.W, A.nr, THREE.RGBAFormat, THREE.UnsignedByteType);
  doku.minFilter = doku.magFilter = THREE.LinearFilter; doku.wrapS = doku.wrapT = THREE.ClampToEdgeWrapping; doku.needsUpdate = true;
  doku.userData.source = 'Pack (1950) doğrusal jet basınç alanı, 28 Fourier–Bessel modu (plum-fizik packAlani)';
  BB = BB ?? karaCisimTablosu({ n: 16, T0: 800, T1: 4000, Tref: 3500 }).tablo.map((e) => new THREE.Vector4(e.rgb[0], e.rgb[1], e.rgb[2], Math.pow(e.Y, 0.2)));
  const o = { doku, bb: BB };
  ORTAK.set(THREE, o);
  return o;
}

/** Sıcaklık düzeyleri yakıtın denge γ'sıyla (geometri ve rejim çağıranın g'siyle kalır). */
function termo(durum, yakitAd) {
  const gf = (YAKIT_GAZ[yakitAd] ?? YAKIT_GAZ.kerolox).gDenge, g = durum.g ?? 1.2;
  const Me = durum.MeEtkin ?? durum.Me ?? 3;
  const eps = Math.max(1.0001, alanOrani(Math.max(1.0001, Me), g));
  const MeF = machAlandan(eps, gf, 'ust'), TeT0 = sicaklikOrani(MeF, gf);
  const peE = durum.peEtkin ?? durum.pe, pa = durum.pa ?? 0;
  const oran = pa > 0 && peE > 0 ? peE / pa : 1;
  const gk = (gf - 1) / gf;
  return { gf, gk, TeT0, TjT0: Math.min(1, TeT0 * Math.pow(1 / oran, gk)), lnP: pa > 0 ? Math.log(Math.max(1e-6, oran)) : 0 };
}

/**
 * Plüm örgüsü. secenek: re (m), uzunluk (m, varsayılan 14·re), yakit (PLUM_YAKIT anahtarı), parlak (HDR çarpanı), adim (ışın adımı ≤ 64),
 *   uzunlukMaks (m, varsayılan = uzunluk): verilirse görünen boy en az 3 şok hücresini (L1·(1 + q + q²)) kapsayacak biçimde
 *   bu sınıra dek uzar (sönüm boyu da birlikte).
 *   zarf (varsayılan null = eski görünüm): { aci: dış zarf yarı açısı °, 6; soguma: çekirdek soğuma ölçeği / re, 14 } — yakın çekimde
 *   karışım tabakası zarfı (yumuşak radyal düşüş, yayılan zarf, akış yönünde soğuma, t'ye bağlı türbülans). Açı ve ölçek GÖSTERİM.
 * Döner: { mesh, uniforms, yakit(ad), guncelle(durum, { zaman, gaz }) } — gaz ∈ [0,1]: kısma (parlaklık ve boy).
 */
export function plumKur(THREE, { re = 0.5, uzunluk = null, yakit = 'kerolox', parlak = 0.16, adim = 48, uzunlukMaks = null, zarf = null, cikisAci = 8 } = {}) {
  const L = uzunluk ?? re * 14, LM = Math.max(L, uzunlukMaks ?? L), RMAX = re * 8;
  let yakitAd = PLUM_YAKIT[yakit] ? yakit : 'kerolox', Y = PLUM_YAKIT[yakitAd];
  const ort = ortakVeri(THREE);
  const geo = new THREE.CylinderGeometry(RMAX, RMAX, LM, 48, 1, false); geo.translate(0, -LM / 2, 0);
  const v3 = (a) => new THREE.Vector3(...a);
  const u = {
    uKamera: { value: new THREE.Vector3() }, uR: { value: re * 4.2 }, uL: { value: L }, uSon: { value: L * 0.36 }, uYans: { value: new THREE.Vector4(0, 0, 0, 0) }, uRe: { value: re }, uRj: { value: re }, uL1: { value: re * 4 }, uQ: { value: 1 }, uLc: { value: re * 8 },
    uSinir: { value: 0 }, uTur: { value: 0 }, uVakum: { value: 0 }, uZaman: { value: 0 }, uParlak: { value: parlak },
    uYogun: { value: Y.yogunluk }, uAdim: { value: Math.min(64, adim) }, uPaOran: { value: 1 },
    uZarf: { value: zarf ? 1 : 0 }, uZarfTan: { value: Math.tan(((zarf?.aci ?? 6) * Math.PI) / 180) }, uZarfSog: { value: zarf?.soguma ?? 14 },
    uLnP: { value: 0 }, uLnD: { value: 0 }, uLnP1: { value: 0 }, uGk: { value: 0.12 }, uGi: { value: 0.88 }, uTj: { value: 0.45 }, uTe: { value: 0.45 }, uT0K: { value: (YAKIT_GAZ[yakitAd] ?? YAKIT_GAZ.kerolox).Tc },
    uDiskT: { value: 0.98 }, uDiskYog: { value: 1 }, uOdak: { value: 0.383 }, uKurumI: { value: Y.kurumIsima }, uArt: { value: 0 }, uKurum: { value: Y.kurum },
    uGaz: { value: v3(Y.gaz) }, uSok: { value: v3(Y.sok) }, uKenarG: { value: v3(Y.kenar) }, uTint: { value: new THREE.Vector3(1, 1, 1) },
    /* eski adlar: dışarıdan yazılabilir (Falcon TEA-TEB yeşili); varsayılana oranı renk tonu olarak uygulanır */
    uCekirdek: { value: v3(Y.cekirdek) }, uKenar: { value: v3(Y.kenar) }, uDiskRenk: { value: v3(Y.disk) },
    uDisk: { value: new THREE.Vector3(0, 0, 0) },
    uPack: { value: ort.doku }, uBB: { value: ort.bb },
  };
  const malz = new THREE.ShaderMaterial({ uniforms: u, vertexShader: V, fragmentShader: F, side: THREE.BackSide, transparent: true, depthWrite: false, toneMapped: false,
    blending: THREE.CustomBlending, blendEquation: THREE.AddEquation, blendSrc: THREE.OneFactor, blendDst: THREE.OneMinusSrcAlphaFactor,
    blendSrcAlpha: THREE.ZeroFactor, blendDstAlpha: THREE.OneFactor });
  const mesh = new THREE.Mesh(geo, malz); mesh.frustumCulled = false; mesh.renderOrder = 10;
  mesh.userData.source = 'egzoz plümü: hacimsel ışınım (emisif gaz; ışık kaynağı değil) — Pack basınç alanı, izantropik sıcaklık, kara cisim rengi';
  const tmp = new THREE.Vector3();
  let sonDurum = null, sonTermo = null;
  /* renk tonu: dışarıdan değişen uCekirdek / uKenar varsayılana oranlanır (kanal başına, 0,05 … 4) */
  const tonGuncelle = () => {
    const c0 = Y.cekirdek, c = u.uCekirdek.value, k0 = Y.kenar, k = u.uKenar.value;
    const o = (a, b, x, y) => Math.min(4, Math.max(0.05, 0.5 * (a / Math.max(0.05, b) + x / Math.max(0.05, y))));
    u.uTint.value.set(o(c.x, c0[0], k.x, k0[0]), o(c.y, c0[1], k.y, k0[1]), o(c.z, c0[2], k.z, k0[2]));
  };
  mesh.onBeforeRender = (_r, _s, kamera) => { u.uKamera.value.copy(mesh.worldToLocal(tmp.copy(kamera.position))); tonGuncelle(); };
  return {
    mesh, uniforms: u,
    yakit(ad) {
      yakitAd = PLUM_YAKIT[ad] ? ad : 'kerolox'; Y = PLUM_YAKIT[yakitAd];
      u.uCekirdek.value.set(...Y.cekirdek); u.uKenar.value.set(...Y.kenar); u.uDiskRenk.value.set(...Y.disk);
      u.uGaz.value.set(...Y.gaz); u.uSok.value.set(...Y.sok); u.uKenarG.value.set(...Y.kenar);
      u.uKurumI.value = Y.kurumIsima; u.uKurum.value = Y.kurum; u.uYogun.value = Y.yogunluk;
      u.uT0K.value = (YAKIT_GAZ[yakitAd] ?? YAKIT_GAZ.kerolox).Tc; sonDurum = null;
    },
    guncelle(durum, { zaman = 0, gaz = 1 } = {}) {
      u.uZaman.value = zaman;
      const reE = durum.reEtkin ?? re;
      const F2 = durum.fizik ?? null, H = F2?.hucre ?? null;
      const Ls = Math.max(0.2 * re, H?.L1 ?? durum.Ls ?? re * 4);
      u.uRe.value = reE; u.uRj.value = durum.rj ?? reE; u.uL1.value = Ls;
      u.uQ.value = H?.q ?? 1; u.uLc.value = Math.max(Ls, H?.Lc ?? 2.2 * Ls / 1.2);
      u.uSinir.value = durum.sinirAci ?? 0;
      u.uTur.value = durum.tur === 'az' ? -1 : durum.tur === 'asiri' || durum.tur === 'ayrik' ? 1 : 0;
      u.uVakum.value = durum.tur === 'vakum' ? 1 : 0;
      u.uPaOran.value = Math.min(1, Math.max(0, (durum.pa ?? PA_DENIZ) / PA_DENIZ));
      if (durum !== sonDurum) { sonDurum = durum; sonTermo = termo(durum, yakitAd); }
      const T = sonTermo;
      u.uGk.value = T.gk; u.uGi.value = 1 / T.gf; u.uTe.value = T.TeT0; u.uTj.value = T.TjT0;
      u.uLnP.value = durum.tur === 'vakum' ? 0 : T.lnP;
      /* IRAKSAMA PAYI: çan (Rao / TOP) lülesinin çıkışında akış eksene paralel değildir, dudakta θe kadar dışa açılır (%80 boylu
         çanlarda θe ≈ 7–9°; Huzel & Huang çizelgesi, genel bilgi; varsayılan 8°, cikisAci ile değişir). Uyumlu basınçta
         (pe = pa) bile ıraksak akışın eksene dönmesi sıkıştırma dalgaları ve hücre dizisi doğurur: Raptor deniz seviyesi
         sınamalarında pe ≈ pa iken belirgin elmaslar görülür (fotoğraf gözlemi; kaynak okunmadı). Eşdeğer basınç oranı doğrusal sıkıştırma bağıntısıyla
         Δp/p ≈ γ·M²·θ/√(M² − 1); θ olarak çıkış kesiti ortalaması θe/2 alınır (eksende 0, dudakta θe). Yalnız elmas düğümü
         genliği ve sıcaklığına girer (Pack basınç alanı ve sınır uLnP ile kalır). */
      { const Me = durum.MeEtkin ?? durum.Me ?? 0, gD = durum.g ?? 1.2, th = (cikisAci * Math.PI / 180) / 2;
        u.uLnD.value = durum.tur !== 'vakum' && Me > 1.05 ? Math.log(1 + gD * Me * Me * th / Math.sqrt(Me * Me - 1)) : 0; }
      /* görünen boy: uzunlukMaks verilmişse en az üç hücre (geometrik kısalan dizi) + çeyrek hücre */
      const Lg = LM > L && durum.tur !== 'vakum' ? Math.min(LM, Math.max(L, Ls * (1 + u.uQ.value + u.uQ.value ** 2 + 0.25))) : L;
      u.uL.value = Lg; u.uSon.value = 0.36 * Lg;
      const su = { vakum: durum.tur === 'vakum', re: reE, rj: u.uRj.value, Ls, L1: Ls, q: u.uQ.value, Lc: u.uLc.value, sinir: u.uSinir.value, paOran: u.uPaOran.value };
      const md = durum.machDiski ?? durum.machYansimasi ?? null;
      if (md) {
        /* disk çapı fıçının içinde kalır (Addy ses hızlı lüle bağıntısı süpersonik çıkışta fıçıyı aşabilir) */
        const Rd = Math.min(md.r, 0.85 * sinirYaricapi(md.x, su));
        u.uDisk.value.set(md.x, Rd, durum.machDiski ? 1 : 2);
        if (durum.machDiski) {
          /* yansıyan şok: üçlü noktadan dışa ~30° (GÖSTERİM açısı) sınıra varana dek; kayma çizgisi ~1,8·xM'ye dek */
          const tn = Math.tan(30 * Math.PI / 180); let sK = md.x, rK = Rd;
          for (let i = 1; i <= 60; i++) { const ss = md.x + i * 0.05 * Ls; const rr = Rd + (ss - md.x) * tn; if (rr >= 0.95 * sinirYaricapi(ss, su) || i === 60) { sK = ss; rK = Math.min(rr, 0.95 * sinirYaricapi(ss, su)); break; } }
          /* fıçı orta şişkinliği: sınırın orta noktası ile dudak–üçlü nokta doğrusu arasındaki farkın 0,7'si */
          const sm = 0.5 * md.x, sis = Math.max(0, 0.7 * (sinirYaricapi(sm, su) - 0.5 * (reE + Rd)));
          u.uYans.value.set(sK, rK, Math.min(Lg, md.x + Math.max(0.8 * md.x, 0.5 * Ls)), sis);
        }
      } else u.uDisk.value.set(0, 0, 0);
      const pa = durum.pa ?? 0;
      u.uDiskT.value = Math.min(1, md?.T2T0 ?? 0.97);
      /* disk arkası yoğunluk / (pa, Tj) referansı: güçlü diskte p2 ≈ pa (Adamson–Nicholls); yansımada çekirdek (pe, Me) normal şoktan geçer */
      { const gD = durum.g ?? 1.2, MeE = durum.MeEtkin ?? durum.Me ?? 3, p21 = 1 + 2 * gD / (gD + 1) * (MeE * MeE - 1), pe2 = durum.peEtkin ?? durum.pe;
        const p2pa = durum.machDiski ? 1 : (pa > 0 && pe2 ? pe2 / pa * p21 : 1);
        /* disk arkası p ≈ pa: mutlak yoğunluk pa ile düşer (isima'daki (pa/p_deniz)^(1/γ) çarpanı) */
        u.uDiskYog.value = Math.min(6, Math.max(0.05, p2pa * T.TjT0 / u.uDiskT.value)) * Math.pow(Math.max(u.uPaOran.value, 1e-6), 1 / T.gf); }
      const p1 = F2?.disk?.p1;
      u.uLnP1.value = durum.machDiski && p1 && pa > 0 ? Math.log(p1 / pa) : T.lnP - 2.5;
      const dd = F2?.dudak;
      u.uOdak.value = dd?.cozum && H ? Math.min(0.6, Math.max(0.2, dd.xEksen / H.L1)) : 0.383;
      u.uArt.value = Y.art * u.uPaOran.value;
      /* vekil silindir: sınırın en geniş yerine sıkı otur (boş piksel yürütülmesin) */
      let rMax = reE; for (let i = 0; i <= 48; i++) rMax = Math.max(rMax, sinirYaricapi(Lg * i / 48, su));
      if (zarf && durum.tur !== 'vakum') rMax = Math.max(rMax, reE + Lg * u.uZarfTan.value) * 1.1;   // zarf kipi: Ro·1,7 kapsansın
      u.uR.value = Math.min(RMAX, rMax * 1.55 + 0.05 * re);
      u.uParlak.value = parlak * gaz; mesh.scale.y = 0.35 + 0.65 * gaz;
    },
  };
}
