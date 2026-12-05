/* plum-fizik.mjs — EGZOZ PLÜMÜ VE LÜLE AKIŞI FİZİĞİ, saf modül (THREE yok, DOM yok; Node'da sınanır:
 * presets/roket_lule_akis_3b/denetim.mjs). plum.mjs gölgelendiricisi ve roket_lule_akis_3b etiketleri sayıyı BURADAN alır.
 * İzantropik ilkel bağıntılar ../roket_motor_ortak/fizik.mjs'ten gelir (Sutton & Biblarz 9. bs.); burada yeniden yazılmaz.
 *
 * Bölümler, bağıntılar, geçerlilik ve kaynak (erişim 2026-12-05; "okunmadı" = birincil kaynak bu oturumda açılmadı):
 *
 *  1. Gaz özellikleri (YAKIT_GAZ). Tc, M, γ: Rocket Propulsion Lab yerel kayan denge çözücüsü, pc = 6,895 MPa (1000 psia),
 *     NASA CEA 3.3.4 kapı noktalarına %1 içinde bağlı (presets/roket_yakit_atlas/veri/yakit-verisi.json, commit ef00f3e).
 *       γ_donmus: oda bileşiminin cp/cv'si (donmuş akış, sabit γ) — Isp'yi ~%4–7 düşük verir (alt sınır).
 *       γ_denge : etkin izantropik γ, boğaz basınç oranından pt/pc = (2/(γ+1))^(γ/(γ−1)) kökü (uret_yakit_verisi.py gamma_s).
 *     Aynı tablodaki ε = 40 kayan denge Isp'si γ_denge ile ideal lüleden %2 içinde tekrar üretilir (denetim.mjs sınar):
 *     plüm ve lüle hesabında VARSAYILAN γ_denge'dir. 'kati' ve 'hipergolik' satırları: hipergolik NTO/MMH aynı tablodan
 *     (O/F 1,65); APCP katı için tablo yok → VARSAYIM (mertebe), öyle işaretli.
 *  2. İzantropik lüle (cikisDurumu): A/A* ↔ M (süpersonik kök, machAlandan), pe/p0, Te/T0, ue = √(2γ/(γ−1)·R·T0·(1 − (pe/p0)^((γ−1)/γ))).
 *  3. Şoklar. Normal şok ve eğik şok (θ–β–M): tan θ = 2 cot β·(M² sin² β − 1)/(M²(γ + cos 2β) + 2) [Anderson, Modern
 *     Compressible Flow, 3. bs., §4.3; genel bilgi, okunmadı]. Verilen basınç oranında β: M1n² = 1 + (γ+1)/(2γ)·(p2/p1 − 1).
 *     θmaks(M) altın oran aramasıyla; θ < θmaks için zayıf ve güçlü kök ikiye bölmeyle.
 *  4. Aşırı genleşme (dudakSoku): pa/pe basınç oranında dudak eğik şoku β, jet dönmesi θ, şok arkası M2, T2/T1.
 *     Düz şok eksene x = re/tan β'da varır (birinci mertebe; eksenel simetride şok eğrilir ve güçlenir).
 *     Yansıma türü: θ > θmaks(M2) ise düzgün yansıma kuramsal olarak da imkânsız (ayrılma ölçütü, Ben-Dor "Shock Wave
 *     Reflection Phenomena", okunmadı). Eksenel simetride eksende düzgün yansıma hiç olmaz: her durumda küçük bir Mach
 *     diski oluşur (Hadjadj, Kudryavtsev & Ivanov 2004, AIAA J. 42(3); okunmadı). Disk ÇAPI için bu modülde korelasyon YOK:
 *     r_M = GÖSTERİM (θ/θmaks ile büyüyen oran); konumu düz şok üzerinde r_M yarıçaplı üçlü noktadan TÜRETİLİR.
 *     Mach diski arkası: çekirdek akışı (M ≈ Me) normal şoktan geçer → T2/T0 = (T/T0)(Me)·(T2/T1)(Me).
 *  5. Eksik genleşme (genlesmeYelpazesi): dudakta merkezli Prandtl–Meyer yelpazesi, ν(M) = √((γ+1)/(γ−1))·atan√((γ−1)/(γ+1)·(M²−1))
 *     − atan√(M²−1); jet sınırının ilk açısı δ = ν(Mj) − ν(Me), Mj: pe → pa izantropik genleşme. Vakumda δ = νmaks − ν(Me).
 *  6. Şok hücreleri (hucreYapisi):
 *       Pack (1950) doğrusal girdap tabakası kuramı: L1 = (π/j01)·Dj·√(Mj² − 1), π/j01 = 1,3064 — ilk hücre [lule.mjs PACK].
 *       Ölçülen ORTALAMA aralık: Sc = 1,1·Dj·√(Mj² − 1) (Norum & Seiner 1982; aktaran arXiv:2102.07096, Exp. Fluids 2021,
 *       Denk. 1 — okundu). Hücreler akış aşağı kısalır (kesme tabakası kalınlaşır; arXiv:2012.04818, okunmadı ayrıntı):
 *       geometrik dizi L_k = L1·q^k, q ilk 6 hücrenin ortalaması 1,1/1,306 olacak biçimde çözülür (TÜRETİLMİŞ birleştirme).
 *       Kullanıcı notundaki "1,22" katsayısının kaynağı bulunamadı; 1,306 (kuram, ilk hücre) ile 1,1 (ölçüm, ortalama) onu kuşatır.
 *       Pack basınç alanı (packAlani): p'/pa = 2Δ·Σ J0(σn r/rj)/(σn J1(σn))·cos(σn x/(β rj)), σn J0'ın sıfırları — r < rj'de
 *       Fourier–Bessel açılımıyla x = 0'da p = pe, r = rj'de p = pa (Tam & Tanna 1982, J. Sound Vib. 81(3); okunmadı).
 *       Yüksek modların sönümü (kesme tabakası) ve Lanczos σ çarpanı GÖSTERİM.
 *     Süpersonik çekirdek boyu: xc/Dj = 4,2 + 1,1·Mj² (Lau, Morris & Fisher 1979, JFM 93(1) — özet okundu; geçerlilik
 *     Mj 0,3–1,4 soğuk jet: roket jetinde DIŞ DEĞERLENDİRME, sıcak jette çekirdek daha kısadır).
 *  7. Güçlü eksik genleşmede Mach diski (machDiskiEksik):
 *       konum xM = 0,67·D*·√(p0/pa) (Ashkenas & Sherman 1966, NASA CR-60423; Crist, Sherman & Glass 1966 AIAA J. 4(1)
 *       xM/D = √(p0/pa / 2,4) ile tutarlı — aktaran arXiv:2404.07329 Denk. 5.2, okundu). D* boğaz (ses) çapıdır; bağıntı
 *       ses hızlı lüle içindir, süpersonik çıkışta birinci mertebe yaklaşımdır. NOT: "xM/De" yazımı yanlıştır; çap D*'dır.
 *       çap DM/D* = 0,36·√(p0/pa − 3,9) (Addy 1981, AIAA J. 19(1); aktaran arXiv:2505.08470 — birincil okunmadı).
 *       disk önü Mach M1: diskin arkasındaki statik basınç ≈ pa (Adamson & Nicholls 1959 varsayımı; okunmadı).
 *  8. Ayrılma: Summerfield pw/pa ≈ 0,25–0,4 bandı (fizik.mjs SUMMERFIELD = 0,4 üst uç; NASA SP-8120 s. 17); Schmucker
 *     pi/pa = (1,88 Mi − 1)^(−0,64) [fizik.mjs schmuckerMach].
 *  9. Ortam: ABD Standart Atmosferi 1976 (lule.mjs ortamBasinci → core/astro-atmosphere.mjs).
 * 10. Kara cisim rengi (karaCisimTablosu): Planck yasası × CIE 1931 renk eşleme fonksiyonlarının Wyman, Sloan & Shirley
 *     (2013, JCGT 2(2)) çok loblu Gauss yaklaşımı (Listing 1 — okundu) → XYZ → doğrusal sRGB (IEC 61966-2-1 matrisi; genel
 *     bilgi). Kurum gri cisim varsayılır (yayınım dalga boyundan bağımsız): RENK fiziksel, PARLAKLIK sıkıştırması gösterim.
 *
 * Sınırlar: tek boyutlu izantropik lüle, mükemmel gaz, sabit γ; şok hücreleri doğrusal kuram + korelasyon; kimyasal
 * dengesizlik, iki fazlı akış (Al₂O₃), ışınım aktarımı modellenmez. */
import { alanOrani, basincOrani, sicaklikOrani, machAlandan, machBasinctan, prandtlMeyer, machPM, machAcisi,
  ayrilmaliCF, schmuckerMach, SUMMERFIELD, cYildiz, itkiKatsayisi } from '../roket_motor_ortak/fizik.mjs';
import { ortamBasinci, PACK } from '../roket_motor_ortak/lule.mjs';

export { alanOrani, basincOrani, sicaklikOrani, machAlandan, machBasinctan, prandtlMeyer, machPM, SUMMERFIELD, PACK };
export const RU = 8.314462618;                  // J/(mol·K), CODATA 2018 tam değer
export const G0 = 9.80665;
export const NORUM_SEINER = 1.1;
export const ASHKENAS_SHERMAN = 0.67;
export const ADDY = Object.freeze({ a: 0.36, b: 3.9 });
export const LAU = Object.freeze({ a: 4.2, b: 1.1 });
export const SUMMERFIELD_BANT = Object.freeze([0.25, 0.4]);
const YAKIT_KAYNAK = 'Rocket Propulsion Lab kayan denge çözücüsü, pc = 6,895 MPa (CEA 3.3.4 kapılı); roket_yakit_atlas/veri/yakit-verisi.json';

/** Yakıt gaz özellikleri. M kg/mol. isp40/Te40/pe40: aynı tablonun ε = 40 kayan denge vakum değerleri (sınama için). */
export const YAKIT_GAZ = Object.freeze({
  kerolox: { ad: 'LOX / RP-1', OF: 2.7, Tc: 3684.81, M: 0.0238222, gDonmus: 1.2093, gDenge: 1.1307, isp40: 357.61, Te40: 1914.2, pe40: 17661.7, pc: 6894757.29, tur: 'kaynaklı', kaynak: YAKIT_KAYNAK },
  metalox: { ad: 'LOX / CH₄', OF: 3.4, Tc: 3549.2, M: 0.0216657, gDonmus: 1.19711, gDenge: 1.12728, isp40: 368.55, Te40: 1821.8, pe40: 17608.4, pc: 6894757.29, tur: 'kaynaklı', kaynak: YAKIT_KAYNAK },
  hidrolox: { ad: 'LOX / LH₂', OF: 6.0, Tc: 3483.35, M: 0.0134581, gDonmus: 1.19551, gDenge: 1.14043, isp40: 451.67, Te40: 1441.0, pe40: 15019.5, pc: 6894757.29, tur: 'kaynaklı', kaynak: YAKIT_KAYNAK },
  hipergolik: { ad: 'NTO / MMH', OF: 1.6, Tc: 3148.6, M: 0.0204001, gDonmus: 1.22973, gDenge: 1.19616, isp40: 330.37, Te40: 956.3, pe40: 12153.7, pc: 6894757.29, tur: 'kaynaklı', kaynak: YAKIT_KAYNAK },
  kati: { ad: 'APCP katı', OF: null, Tc: 3400, M: 0.029, gDonmus: 1.2, gDenge: 1.17, isp40: null, Te40: null, pe40: null, pc: null, tur: 'varsayım', kaynak: 'VARSAYIM: AP/Al/HTPB mertebesi (tablo yok; iki fazlı akış modellenmez)' },
});

/** Yakıt için γ: 'denge' (varsayılan, etkin izantropik) ya da 'donmus'. */
export const yakitGamma = (yakit, tur = 'denge') => { const Y = YAKIT_GAZ[yakit] ?? YAKIT_GAZ.kerolox; return tur === 'donmus' ? Y.gDonmus : Y.gDenge; };

/* ── 2. izantropik lüle ── */
/** Çıkış durumu. eps, g, pc (Pa), T0 (K), M (kg/mol). */
export function cikisDurumu({ eps, g, pc = 7e6, T0 = 3500, M = 0.022 }) {
  const Me = machAlandan(eps, g, 'ust'), peOran = basincOrani(Me, g), TeOran = sicaklikOrani(Me, g), R = RU / M;
  const ue = Math.sqrt(2 * g / (g - 1) * R * T0 * (1 - peOran ** ((g - 1) / g)));
  const cs = cYildiz(g, R, T0), CFv = itkiKatsayisi(g, eps, pc, 0).CF;
  return { Me, peOran, pe: peOran * pc, TeOran, Te: TeOran * T0, ue, ae: Math.sqrt(g * R * TeOran * T0), cYildiz: cs, IspVak: CFv * cs / G0, R };
}

/* ── 3. şoklar ── */
/** θ(β) — eğik şokta akış dönmesi (radyan). β ≤ μ ise 0. */
export function thetaBeta(beta, M, g) {
  const s2 = Math.sin(beta) ** 2, n = M * M * s2 - 1;
  if (n <= 0) return 0;
  return Math.atan(2 / Math.tan(beta) * n / (M * M * (g + Math.cos(2 * beta)) + 2));
}
/** Verilen M için en büyük dönme açısı ve o andaki β (altın oran araması). */
export function thetaMaks(M, g) {
  let a = Math.asin(1 / M), b = Math.PI / 2; const r = (Math.sqrt(5) - 1) / 2;
  let c = b - r * (b - a), d = a + r * (b - a);
  for (let i = 0; i < 120; i++) { if (thetaBeta(c, M, g) > thetaBeta(d, M, g)) b = d; else a = c; c = b - r * (b - a); d = a + r * (b - a); }
  const beta = 0.5 * (a + b); return { theta: thetaBeta(beta, M, g), beta };
}
/** θ–β–M kökleri: { zayif, guclu } (radyan) ya da θ > θmaks ise null. */
export function betaKokleri(M, theta, g) {
  const tm = thetaMaks(M, g); if (theta > tm.theta) return null;
  const kok = (a, b, artan) => { for (let i = 0; i < 100; i++) { const m = 0.5 * (a + b); if ((thetaBeta(m, M, g) < theta) === artan) a = m; else b = m; } return 0.5 * (a + b); };
  return { zayif: kok(Math.asin(1 / M), tm.beta, true), guclu: kok(tm.beta, Math.PI / 2, false), betaMaks: tm.beta, thetaMaks: tm.theta };
}
/** Eğik şok arkası (β verildi): { M2, p21, T21, rho21, theta, p0Oran }. β = π/2 → normal şok. */
export function egikSokSonrasi(M1, beta, g) {
  const Mn = M1 * Math.sin(beta), Mn2 = Mn * Mn;
  const p21 = 1 + 2 * g / (g + 1) * (Mn2 - 1), rho21 = (g + 1) * Mn2 / ((g - 1) * Mn2 + 2), T21 = p21 / rho21;
  const M2n = Math.sqrt((1 + 0.5 * (g - 1) * Mn2) / (g * Mn2 - 0.5 * (g - 1)));
  const theta = thetaBeta(beta, M1, g), M2 = M2n / Math.sin(beta - theta);
  return { M2, p21, T21, rho21, theta, p0Oran: rho21 ** (g / (g - 1)) * (1 / p21) ** (1 / (g - 1)) };
}
export const normalSok = (M1, g) => egikSokSonrasi(M1, Math.PI / 2, g);
/** p2/p1 basınç oranı için β (radyan); normal şoktan güçlüyse null. */
export function betaBasinctan(M1, p21, g) {
  const Mn2 = 1 + (g + 1) / (2 * g) * (p21 - 1);
  if (Mn2 > M1 * M1 || Mn2 < 1) return null;
  return Math.asin(Math.sqrt(Mn2) / M1);
}

/* ── 4. aşırı genleşme: dudak şoku ve Mach yansıması ── */
/** peOran = pe/pa (< 1). re: çıkış yarıçapı. */
export function dudakSoku({ Me, g, peOran, re = 1 }) {
  const p21 = 1 / peOran, beta = betaBasinctan(Me, p21, g);
  if (beta == null) return { cozum: false, p21, kaynak: 'pa/pe normal şok basınç oranını aşıyor: dudakta dik şok (lüle içinde ayrılma beklenir)' };
  const s = egikSokSonrasi(Me, beta, g), tm2 = thetaMaks(s.M2, g);
  const xEksen = re / Math.tan(beta);
  const yansima = s.theta > tm2.theta || s.M2 <= 1 ? 'mach' : 'duzgun-kuramsal';
  /* Mach diski yarıçapı GÖSTERİM (korelasyon yok): θ/θmaks(M2) ile büyür; konum düz şok üzerindeki üçlü noktadan türetilir */
  const oran = Math.min(1.6, s.theta / Math.max(1e-6, tm2.theta));
  const rM = re * Math.min(0.55, 0.06 + 0.9 * oran * oran);
  const ns = normalSok(Me, g);
  return {
    cozum: true, beta, theta: s.theta, M2: s.M2, p21, T21: s.T21, thetaMaks2: tm2.theta, xEksen, yansima,
    machDiski: { x: (re - rM) / Math.tan(beta), r: rM, T2T0: sicaklikOrani(Me, g) * ns.T21, kaynak: 'konum türetilmiş (düz şok, üçlü nokta), yarıçap gösterim' },
  };
}

/* ── 5. eksik genleşme: Prandtl–Meyer yelpazesi ── */
export const nuMaks = (g) => (Math.PI / 2) * (Math.sqrt((g + 1) / (g - 1)) - 1);
/** peOran = pe/pa (> 1; Infinity = vakum). */
export function genlesmeYelpazesi({ Me, g, peOran }) {
  const nuE = prandtlMeyer(Me, g), muE = machAcisi(Me);
  if (!Number.isFinite(peOran)) return { Mj: Infinity, nuE, nuJ: nuMaks(g), sinirAci: nuMaks(g) - nuE, muE, muJ: 0, ilkDalga: muE, sonDalga: nuMaks(g) - nuE };
  const Mj = machBasinctan(basincOrani(Me, g) / peOran, g), nuJ = prandtlMeyer(Mj, g), d = nuJ - nuE, muJ = machAcisi(Mj);
  /* dalga açıları eksene göre: ilk dalga μe, son dalga μj − δ (akış δ kadar dışa dönmüştür) */
  return { Mj, nuE, nuJ, sinirAci: d, muE, muJ, ilkDalga: muE, sonDalga: muJ - d };
}

/* ── 6. şok hücreleri ── */
/** Tam genleşmiş jet: Mj, Dj (kütle sürekliliği). paOran = pa/p0. */
export function tamGenlesmisJet({ Me, g, paOran, re }) {
  if (!(paOran > 0) || !(paOran < 1)) return null;
  const Mj = machBasinctan(paOran, g); if (!(Mj > 1)) return null;
  return { Mj, Dj: 2 * re * Math.sqrt(alanOrani(Mj, g) / alanOrani(Me, g)) };
}
/** Geometrik kısalma oranı q: ilk n hücrenin ortalaması / L1 = hedef. */
export function hucreKisalma(hedef = NORUM_SEINER / PACK, n = 6) {
  let a = 0.5, b = 1;
  for (let i = 0; i < 80; i++) { const q = 0.5 * (a + b), ort = (1 - q ** n) / (n * (1 - q)); if (ort > hedef) b = q; else a = q; }
  return 0.5 * (a + b);
}
const Q_HUCRE = hucreKisalma();
/** Hücre yapısı: L1 (Pack), Lort (Norum–Seiner), q, Lc (Lau çekirdek), sinirlar [s0, s1, ...] (ilk n hücre). */
export function hucreYapisi({ Mj, Dj, n = 8 }) {
  const b = Math.sqrt(Mj * Mj - 1), L1 = PACK * Dj * b, Lort = NORUM_SEINER * Dj * b, q = Q_HUCRE;
  const sinirlar = [0]; for (let k = 1; k <= n; k++) sinirlar.push(L1 * (1 - q ** k) / (1 - q));
  return { L1, Lort, q, Lc: (LAU.a + LAU.b * Mj * Mj) * Dj, sinirlar, beta: b };
}
/** s mesafesindeki hücre fazı k(s) (k = 1 birinci hücrenin sonu) — gölgelendiricideki hucreFaz ile aynı. */
export function hucreFaz(s, L1, q) {
  if (q >= 0.99999) return s / L1;
  return Math.log(Math.max(0.02, 1 - s * (1 - q) / L1)) / Math.log(q);      // s ≥ 0,98·L1/(1 − q)'da doyar (≈ 20 L1)
}

/* ── Bessel (Bessel integrali, periyodik yamuk: üstel yakınsar) ve J0 sıfırları ── */
export function besselJn(n, x) {
  const N = Math.max(48, Math.ceil(Math.abs(x) * 1.5 + 40)); let t = 0;
  for (let i = 0; i < N; i++) { const tau = Math.PI * (i + 0.5) / N; t += Math.cos(n * tau - x * Math.sin(tau)); }
  return t / N;
}
/** J0'ın ilk n sıfırı (McMahon başlangıcı + Newton, J0' = −J1). */
export function j0Sifirlari(n) {
  const z = [];
  for (let k = 1; k <= n; k++) {
    const b = (k - 0.25) * Math.PI; let x = b + 1 / (8 * b);
    for (let i = 0; i < 8; i++) x += besselJn(0, x) / besselJn(1, x);
    z.push(x);
  }
  return z;
}
/** Pack basınç alanı F(x̂, ρ) = (ln p/pa)/(ln pe/pa) yaklaşığı (doğrusal kuramda p'/(pe − pa)): x̂ hücre fazı (1 = L1),
 *  ρ = r/rj. nx hücre başına örnek, hucre: hücre sayısı. sonum: mod sönümü (gösterim). Float32Array (nr × nx·hucre), satır ρ. */
export function packAlani({ hucre = 8, nx = 64, nr = 48, modlar = 28, sonum = 0.06 } = {}) {
  const s = j0Sifirlari(modlar), W = hucre * nx, F = new Float32Array(W * nr);
  const kat = s.map((sn, i) => 2 / (sn * besselJn(1, sn)) * (i === 0 ? 1 : Math.sin(Math.PI * i / modlar) / (Math.PI * i / modlar)));
  const J = []; for (let j = 0; j < nr; j++) { const rho = j / (nr - 1); J.push(s.map((sn) => besselJn(0, sn * rho))); }
  for (let i = 0; i < W; i++) {
    const x = i / nx, cs = s.map((sn, k) => Math.cos(2 * Math.PI * sn / s[0] * x) * Math.exp(-sonum * (sn / s[0]) * x));
    for (let j = 0; j < nr; j++) { let t = 0; for (let k = 0; k < modlar; k++) t += kat[k] * J[j][k] * cs[k]; F[j * W + i] = t; }
  }
  return { F, W, nr, hucre, nx, sifirlar: s };
}

/* ── 7. güçlü eksik genleşme: Mach diski ── */
/** pc = p0, pa, rt (boğaz yarıçapı). */
export function machDiskiEksik({ pc, pa, rt, g }) {
  const N = pc / pa, Ds = 2 * rt;
  /* Adamson–Nicholls: disk arkası p ≈ pa → p0·(p/p0)(M1)·(p2/p1)(M1) = pa, M1 > 1 */
  let a = 1.0001, b = 60;
  const f = (M) => pc * basincOrani(M, g) * (1 + 2 * g / (g + 1) * (M * M - 1)) - pa;
  if (f(a) < 0) b = a; else for (let i = 0; i < 100; i++) { const m = 0.5 * (a + b); if (f(m) > 0) a = m; else b = m; }
  const M1 = 0.5 * (a + b), ns = normalSok(M1, g);
  return {
    x: ASHKENAS_SHERMAN * Ds * Math.sqrt(N), r: 0.5 * ADDY.a * Ds * Math.sqrt(Math.max(0, N - ADDY.b)),
    M1, p1: pc * basincOrani(M1, g), T2T0: sicaklikOrani(M1, g) * ns.T21, N,
    kaynak: 'xM Ashkenas & Sherman 1966 · DM Addy 1981 · M1 Adamson & Nicholls 1959 (ses hızlı lüle bağıntıları; süpersonik çıkışta yaklaşık)',
  };
}

/* ── 8. ayrılma ── */
/** Summerfield bandı (pw/pa = 0,25 … 0,4) ve Schmucker. */
export function ayrilmaBandi({ g, eps, pc, pa }) {
  const sum = ayrilmaliCF(g, eps, pc, pa, SUMMERFIELD), Me = machAlandan(eps, g, 'ust');
  const epsAt = (k) => (pc * basincOrani(Me, g) > k * pa ? null : alanOrani(machBasinctan(Math.min(0.999999, k * pa / pc), g), g));
  const Msch = schmuckerMach(g, pc, pa, Me);
  return { ayrik: sum.ayrik, epsSummerfield: sum.ayrik ? sum.epsAyrilma : null, bant: SUMMERFIELD_BANT.map(epsAt), schmucker: Msch ? { M: Msch, eps: alanOrani(Msch, g) } : null };
}

/* ── 9. ortam ── */
export const paIrtifa = (hKm) => ortamBasinci(hKm);

/* ── tam plüm yapısı (gölgelendirici ve etiketler için) ── */
/** pe, pa (Pa), pc, g, eps, re. Döner: rejim, yelpaze/dudak şoku, hücreler, Mach diski ve sıcaklık oranları. */
export function plumYapisi({ g, eps, pc, pa, re, Me = null, peE = null, reE = null }) {
  Me = Me ?? machAlandan(eps, g, 'ust'); peE = peE ?? pc * basincOrani(Me, g); reE = reE ?? re;
  const rt = re / Math.sqrt(eps), TeT0 = sicaklikOrani(Me, g);
  if (!(pa > 0)) {
    const y = genlesmeYelpazesi({ Me, g, peOran: Infinity });
    return { tur: 'vakum', yelpaze: y, TeT0, TjT0: TeT0, hucre: null, disk: null, dudak: null };
  }
  const peOran = peE / pa, jet = tamGenlesmisJet({ Me, g, paOran: pa / pc, re: reE });
  const TjT0 = jet ? sicaklikOrani(jet.Mj, g) : TeT0;
  const hucre = jet ? hucreYapisi(jet) : null;
  const out = { peOran, jet, hucre, TeT0, TjT0, yelpaze: null, dudak: null, disk: null };
  if (peOran > 1) {
    out.yelpaze = genlesmeYelpazesi({ Me, g, peOran });
    if (peOran > 2) { const md = machDiskiEksik({ pc, pa, rt, g }); out.disk = { ...md, tur: 'guclu' }; }
  } else if (peOran < 1) {
    out.dudak = dudakSoku({ Me, g, peOran, re: reE });
    if (out.dudak.cozum) out.disk = { ...out.dudak.machDiski, tur: 'yansima' };
  }
  return out;
}

/* ── 10. kara cisim rengi ── */
const C2 = 1.438776877e-2;          // ikinci ışınım sabiti hc/k, m·K (CODATA 2018)
function cmf(l) {                    // Wyman, Sloan & Shirley 2013, Listing 1 (λ nm)
  const t = (m, a, b) => (l - m) * (l < m ? a : b);
  const t1 = t(442.0, 0.0624, 0.0374), t2 = t(599.8, 0.0264, 0.0323), t3 = t(501.1, 0.0490, 0.0382);
  const x = 0.362 * Math.exp(-0.5 * t1 * t1) + 1.056 * Math.exp(-0.5 * t2 * t2) - 0.065 * Math.exp(-0.5 * t3 * t3);
  const y1 = t(568.8, 0.0213, 0.0247), y2 = t(530.9, 0.0613, 0.0322);
  const y = 0.821 * Math.exp(-0.5 * y1 * y1) + 0.286 * Math.exp(-0.5 * y2 * y2);
  const z1 = t(437.0, 0.0845, 0.0278), z2 = t(459.0, 0.0385, 0.0725);
  const z = 1.217 * Math.exp(-0.5 * z1 * z1) + 0.681 * Math.exp(-0.5 * z2 * z2);
  return [x, y, z];
}
/** T (K) → { rgb: doğrusal sRGB (en büyük kanal 1), Y: görünür parlaklık (göreli birim) }. */
export function karaCisim(T) {
  let X = 0, Y = 0, Z = 0;
  for (let l = 380; l <= 780; l += 5) {
    const lm = l * 1e-9, B = 1 / (lm ** 5 * (Math.exp(C2 / (lm * T)) - 1)), [x, y, z] = cmf(l);
    X += B * x; Y += B * y; Z += B * z;
  }
  const r = 3.2406 * X - 1.5372 * Y - 0.4986 * Z, gg = -0.9689 * X + 1.8758 * Y + 0.0415 * Z, b = 0.0557 * X - 0.2040 * Y + 1.0570 * Z;
  const m = Math.max(r, gg, b); return { rgb: [Math.max(0, r) / m, Math.max(0, gg) / m, Math.max(0, b) / m], Y };
}
/** Gölgelendirici tablosu: T ∈ [T0, T1] eşit aralıklı n giriş; Y, Tref'teki değere bölünür. */
export function karaCisimTablosu({ n = 16, T0 = 800, T1 = 4000, Tref = 3500 } = {}) {
  const ref = karaCisim(Tref).Y, out = [];
  for (let i = 0; i < n; i++) { const T = T0 + (T1 - T0) * i / (n - 1), k = karaCisim(T); out.push({ T, rgb: k.rgb, Y: k.Y / ref }); }
  return { T0, T1, n, tablo: out };
}
