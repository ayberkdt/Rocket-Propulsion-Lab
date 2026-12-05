/* lule-model.mjs — LÜLE AKIŞI 3B: saf model (THREE yok, DOM yok; Node'da denetim.mjs ile sınanır).
 *
 * Fizik yeniden yazılmaz; bütün bağıntılar ../roket_motor_ortak/{fizik,lule}.mjs ve ../roket_3b_ortak/plum.mjs'ten gelir:
 *   kontur      yakinsakKontur (oda + 30° koni + 1,5 rt yay) + raoKontur (%80 çan, θN/θe Sutton grafiği)   [fizik.mjs]
 *   M(x)        izantropik alan–Mach bağıntısı, boğazdan önce sesaltı dal, sonra süpersonik dal            [fizik.mjs]
 *   ṁ           ṁ = pc·At / c*, c* = cYildiz(γ, R, T0)                                                    [fizik.mjs]
 *   CF          itkiKatsayisi (bağlı), ayrilmaliCF (Summerfield pw ≤ 0,4 pa), schmuckerMach                [fizik.mjs]
 *   pa(h)       ABD Standart Atmosferi 1976 (ortamBasinci)                                                  [lule.mjs]
 *   jet, Ls     jetHucresi (Prandtl–Pack), jetSinirAcisi, egikSokDonme                                     [lule.mjs]
 *   plüm        plumDurumu: rejim (vakum / az / uyumlu / aşırı / ayrık), Mj, rj, Ls, Mach diski            [plum.mjs]
 *   γ, T0, M    yakıtın kayan denge gaz özellikleri (YAKIT_GAZ, RPL/CEA; kaynaklı)                         [plum-fizik.mjs]
 *   plüm yapısı dudak şoku β–θ–M, Prandtl–Meyer δ, hücre L1 (Pack) / ortalama (Norum & Seiner), çekirdek (Lau),
 *               Mach diski xM (Ashkenas & Sherman, D* ile), DM (Addy), M1 (Adamson & Nicholls)                [plum-fizik.mjs]
 *
 * Bu dosyada yeni olan yalnız GÖSTERİM modelleridir ve öyle adlandırılır:
 *   · radyal Mach profili: boğaz çevresinde ses çizgisi eğriliği, x kaydırması s(η) = κ·rt·(1 − 2η²)·w(x);
 *     biçim Sauer (1947) transonik çözümünün yapısından (eksende ses noktası boğazın akış aşağısında, duvarda yukarısında);
 *     κ = (γ+1)·α·rt / 8, α·rt = √(2 / ((γ+1)·Rc/rt)), Rc = 1,5 rt. Katsayı bu oturumda kaynaktan doğrulanmadı → gösterim.
 *   · parçacık zaman ölçeği: görünen hız ∝ (u/a0)^0,6 (oda ile çan arasındaki ~11 kat hız farkı ekranda sıkıştırılır);
 *     renk ve paneldeki sayılar gerçek M(x)'ten.
 *   · ayrılma sonrası çekirdek jet: ayrılma kesitinden duvar açısı − ayrılma şoku dönmesi ile ilerler (egikSokDonme,
 *     basınç oranı 1/0,4); geri akış halkası ve yan yük salınımı gösterimdir. */
import { machAlandan, basincOrani, sicaklikOrani, alanOrani, machBasinctan, cYildiz, itkiKatsayisi, ayrilmaliCF, schmuckerMach,
  yakinsakKontur, raoKontur, konturR, SUMMERFIELD } from '../roket_motor_ortak/fizik.mjs';
import { ortamBasinci, egikSokDonme } from '../roket_motor_ortak/lule.mjs';
import { plumDurumu } from '../roket_3b_ortak/plum.mjs';
import { YAKIT_GAZ, ayrilmaBandi, SUMMERFIELD_BANT } from '../roket_3b_ortak/plum-fizik.mjs';

const D2R = Math.PI / 180;
const RU = 8.314462618;                 // evrensel gaz sabiti J/(mol·K) (CODATA 2018 tam değer)

/** Tasarım noktası. γ, pc, rt: lule.mjs TASARIM ile aynı (Rocket Propulsion Lab nozzle.py örnek durumu, gösterim).
 *  εc = 3, β = 30°: yakinsakKontur varsayılanı (gösterim). %80 çan: Rao yaklaşık eniyileme (Seitzman AE6450 s. 15–17). */
export const TASARIM = Object.freeze({ g: 1.2, pc: 7e6, rt: 0.1, ec: 3, betaDeg: 30, boy: 0.8, eps: 25, epsMin: 8, epsMax: 50 });

/** Yakıt gaz özellikleri (2026-12-05: varsayımdan KAYNAKLIYA geçti). T0 = Tc, mol kütlesi ve γ: roket_3b_ortak/plum-fizik.mjs
 *  YAKIT_GAZ — Rocket Propulsion Lab kayan denge çözücüsü, pc = 6,895 MPa, CEA 3.3.4 kapılı (roket_yakit_atlas/veri).
 *  g: etkin denge γ (boğaz basınç oranından); bu γ ile ideal lüle ε = 40 kayan denge vakum Isp'sini %2 içinde verir
 *  (denetim.mjs). Sayfa M(x), pe, Te, CF ve plümü yakıtın γ'sıyla hesaplar; kontur (geometri) γ'dan bağımsızdır. */
const yk = (ad, uzun, k) => { const Y = YAKIT_GAZ[k]; return { ad, uzun, T0: Y.Tc, molKutle: Y.M, g: Y.gDenge, gDonmus: Y.gDonmus, OF: Y.OF, plum: k, kaynak: Y.kaynak }; };
export const YAKITLAR = Object.freeze({
  kerolox: yk('Kerolox', 'LOX / RP-1', 'kerolox'),
  metalox: yk('Metalox', 'LOX / CH₄', 'metalox'),
  hidrolox: yk('Hidrolox', 'LOX / LH₂', 'hidrolox'),
});
/** Yakıtın etkin denge γ'sı (sayfanın bütün akış hesabı bununla). */
export const gYakit = (yakit) => (YAKITLAR[yakit] ?? YAKITLAR.kerolox).g;

/** Ses çizgisi kaydırma katsayısı κ (gösterim; biçim Sauer 1947). RcOran: boğaz önü yay yarıçapı / rt. */
export const sesKappa = (g, RcOran = 1.5) => (g + 1) * Math.sqrt(2 / ((g + 1) * RcOran)) / 8;

/** Geometri: birleşik kontur [[x, r]] (x boğazdan akış yönünde, m). Oda + yakınsak + Rao çanı. */
export function geometri(eps = TASARIM.eps, { rt = TASARIM.rt, ec = TASARIM.ec, betaDeg = TASARIM.betaDeg, boy = TASARIM.boy } = {}) {
  const yak = yakinsakKontur({ rt, ec, betaDeg });
  const rao = raoKontur({ rt, eps, boy });
  const kontur = [...yak.pts.slice(0, -1), ...rao.pts];
  const re = rao.re, L = rao.L;
  /** Iraksak bölümde alan oranı e'nin x'i (ikiye bölme; e ≤ 1 → 0, e ≥ ε → L). */
  const xAlan = (e) => {
    if (!(e > 1)) return 0; if (e >= eps) return L;
    let a = 0, b = L;
    for (let i = 0; i < 60; i++) { const m = 0.5 * (a + b); if ((konturR(kontur, m) / rt) ** 2 < e) a = m; else b = m; }
    return 0.5 * (a + b);
  };
  /** Duvar eğimi (radyan) x'te — merkezî fark. */
  const egim = (x) => { const h = 1e-3 * rt; return Math.atan2(konturR(kontur, x + h) - konturR(kontur, x - h), 2 * h); };
  return { eps, rt, rc: yak.rc, re, L, xEnj: yak.xEnjektor, kontur, At: Math.PI * rt * rt, thetaN: rao.thetaN, thetaE: rao.thetaE,
    raoGecerli: rao.gecerli, raoDisarida: rao.disarida, xAlan, egim, R: (x) => konturR(kontur, x) };
}

/** Kontur boyunca istasyonlar (tek boyutlu izantropik). n eşit aralıklı x. */
export function istasyonlar(geo, { g = TASARIM.g, n = 241 } = {}) {
  const out = [];
  for (let i = 0; i < n; i++) {
    const x = geo.xEnj + (geo.L - geo.xEnj) * i / (n - 1), r = geo.R(x), alan = Math.max(1, (r / geo.rt) ** 2);
    const M = alan <= 1 + 1e-12 ? 1 : machAlandan(alan, g, x < 0 ? 'alt' : 'ust');
    const TOran = sicaklikOrani(M, g), pOran = basincOrani(M, g), rhoOran = TOran ** (1 / (g - 1));
    out.push({ x, r, alan, M, pOran, TOran, rhoOran, uOran: M * Math.sqrt(TOran) });
  }
  return out;
}

/** Kütle akısı ρuA, boğazdaki kritik değere bölünmüş (izantropik akışta her istasyonda 1 olmalı). */
export function kutleAkisiOrani(ist, g = TASARIM.g) {
  const kritik = (2 / (g + 1)) ** ((g + 1) / (2 * (g - 1)));
  return ist.map((s) => s.rhoOran * s.uOran * s.alan / kritik);
}

/** Radyal profilli yerel Mach (gösterim): M(x − s(η)·w(x)), w = exp(−(x / 1,5 rt)²). */
export function machXR(geo, x, eta, { g = TASARIM.g } = {}) {
  const k = sesKappa(g), w = Math.exp(-((x / (1.5 * geo.rt)) ** 2));
  const xe = x - k * geo.rt * (1 - 2 * eta * eta) * w;
  const alan = Math.max(1, (geo.R(xe) / geo.rt) ** 2);
  return alan <= 1 + 1e-12 ? 1 : machAlandan(alan, g, xe < 0 ? 'alt' : 'ust');
}

/** Ses çizgisi (M = 1) noktaları [x, r]: x = s(η)·w(x) sabit nokta yinelemesi. */
export function sesCizgisi(geo, { g = TASARIM.g, n = 24 } = {}) {
  const k = sesKappa(g), pts = [];
  for (let i = 0; i <= n; i++) {
    const eta = i / n; let x = 0;
    for (let j = 0; j < 30; j++) x = k * geo.rt * (1 - 2 * eta * eta) * Math.exp(-((x / (1.5 * geo.rt)) ** 2));
    pts.push([x, eta * geo.R(x)]);
  }
  return pts;
}

/** Uyumlu genleşme irtifası: pe = pa (US76, ikiye bölme, 0–86 km). pe 0 km basıncından büyükse 0. */
export function uyumIrtifasi(geo, { g = TASARIM.g, pc = TASARIM.pc } = {}) {
  const pe = pc * basincOrani(machAlandan(geo.eps, g, 'ust'), g);
  if (pe >= ortamBasinci(0)) return 0;
  let a = 0, b = 86;
  for (let i = 0; i < 60; i++) { const m = 0.5 * (a + b); if (ortamBasinci(m) > pe) a = m; else b = m; }
  return 0.5 * (a + b);
}

/** Rejim adı (panel ve denetim): plumDurumu.tur → Türkçe. */
/** Panel satırı için kısa ad (tek satıra sığar; uzun ad başlıkta ve metinde). */
export const REJIM_KISA = Object.freeze({ vakum: 'vakum (pa = 0)', az: 'eksik (pe > pa)', uyumlu: 'uyumlu (pe ≈ pa)', asiri: 'aşırı (pe < pa)', ayrik: 'ayrık (pe < 0,4 pa)' });
export const REJIM_ADI = Object.freeze({ vakum: 'vakum (pa = 0)', az: 'eksik genleşme (pe > pa)', uyumlu: 'uyumlu genleşme (pe ≈ pa)', asiri: 'aşırı genleşme (pe < pa)', ayrik: 'akış ayrılmış (pe < 0,4 pa)' });
/** pe/pa ve ayrılmadan rejim (plumDurumu ile aynı eşikler: |pe/pa − 1| < 0,03 uyumlu; Summerfield 0,4). */
export function rejimSinifla(peOran, ayrik = peOran <= SUMMERFIELD) {
  if (!Number.isFinite(peOran)) return 'vakum';
  if (ayrik) return 'ayrik';
  return Math.abs(peOran - 1) < 0.03 ? 'uyumlu' : peOran > 1 ? 'az' : 'asiri';
}

/** Bir irtifadaki bütün durum: panel sayıları, plüm, ayrılma, GPU için açılar. */
export function durum(geo, { h = 0, yakit = 'kerolox', g = null, pc = TASARIM.pc } = {}) {
  const Y = YAKITLAR[yakit] ?? YAKITLAR.kerolox;
  g = g ?? Y.g;
  const pa = ortamBasinci(h);
  const plum = plumDurumu({ g, eps: geo.eps, pc, pa, re: geo.re });
  const bagli = itkiKatsayisi(g, geo.eps, pc, pa);
  const ayr = ayrilmaliCF(g, geo.eps, pc, pa);
  const Me = bagli.Me, pe = bagli.pe;
  const R = RU / Y.molKutle, cs = cYildiz(g, R, Y.T0), mdot = pc * geo.At / cs;
  const Msch = schmuckerMach(g, pc, pa, Me);
  const sch = Msch ? { M: Msch, eps: alanOrani(Msch, g), x: geo.xAlan(alanOrani(Msch, g)) } : null;
  let ayrilma = null;
  if (ayr.ayrik) {
    const x = geo.xAlan(ayr.epsAyrilma), Ms = machAlandan(ayr.epsAyrilma, g, 'ust');
    const don = egikSokDonme(Ms, g, 1 / SUMMERFIELD);                   // ayrılma şoku: p2/p1 = pa / (0,4 pa)
    const duvar = geo.egim(x);
    const bant = ayrilmaBandi({ g, eps: geo.eps, pc, pa }).bant;            // pw/pa = 0,25 … 0,4
    ayrilma = { eps: ayr.epsAyrilma, x, r: geo.R(x), M: Ms, duvarAci: duvar, sokDonme: don, jetAci: duvar - (don ?? duvar), bant, bantOran: SUMMERFIELD_BANT, kaynak: 'Summerfield pw ≤ 0,4 pa (NASA SP-8120 s. 17); bant 0,25–0,4' };
  }
  /* plüm yapısı (plum-fizik): dudak şoku β/θ, yelpaze δ, hücre L1/ortalama/çekirdek, Mach diski */
  const fz = plum.fizik ?? {}, hc = fz.hucre, dd = fz.dudak?.cozum ? fz.dudak : null;
  const yapi = {
    beta: dd?.beta ?? null, theta: dd?.theta ?? null, xEksen: dd?.xEksen ?? null, yansima: dd?.yansima ?? null,
    delta: fz.yelpaze?.sinirAci ?? null, L1: hc?.L1 ?? null, Lort: hc?.Lort ?? null, Lc: hc?.Lc ?? null, q: hc?.q ?? null,
    xM: plum.machDiski?.x ?? null, DM: plum.machDiski ? 2 * plum.machDiski.r : null, M1: plum.machDiski?.M1 ?? null,
    xY: plum.machYansimasi?.x ?? null, TeT0: sicaklikOrani(Me, g), Te: sicaklikOrani(Me, g) * Y.T0,
  };
  const tur = plum.tur;
  return {
    h, pa, pe, peOran: pa > 0 ? pe / pa : Infinity, Me, tur, rejim: REJIM_ADI[tur],
    Mj: plum.Mj, rj: plum.rj, Ls: tur === 'vakum' ? null : plum.Ls, sinirAci: plum.sinirAci, machDiski: plum.machDiski,
    CF: ayr.CF, CFbagli: bagli.CF, ayrik: ayr.ayrik, ayrilma, schmucker: sch,
    cYildiz: cs, mdot, F: ayr.CF * pc * geo.At, T0: Y.T0, Rgaz: R, ue: Me * Math.sqrt(g * R * Y.T0 * sicaklikOrani(Me, g)),
    plum, yapi, g,
  };
}

/** CF – irtifa eğrisi (grafik): ayrılmalı ve ayrılma yok sayılan bağlı akış. */
export function cfEgrisi(geo, { g = TASARIM.g, pc = TASARIM.pc, h0 = 0, h1 = 80, n = 161 } = {}) {
  const out = [];
  for (let i = 0; i < n; i++) {
    const h = h0 + (h1 - h0) * i / (n - 1), pa = ortamBasinci(h);
    const a = ayrilmaliCF(g, geo.eps, pc, pa), b = itkiKatsayisi(g, geo.eps, pc, pa);
    out.push({ h, CF: a.CF, CFbagli: b.CF, ayrik: a.ayrik });
  }
  return out;
}

/**
 * GPU tabloları (Float32, n öğe). Alan tablosu x ∈ [x0, x1] eşit aralıklı: [R(x), dR/dx, M1B(x), uGor(x)].
 * x1 = L + uzanti (çıkıştan sonra kısa bir serbest jet bölümü; orada R = re, M = Me: açı ve Mj gölgelendiricide).
 * Zaman tablosu: eşit aralıklı uçuş zamanı τ ∈ [0, 1] → x (normalize). uGor = (u/a0)^üs (gösterim zaman sıkıştırması).
 */
export function akisTablolari(geo, { g = TASARIM.g, n = 512, uzanti = null, us = 0.6 } = {}) {
  const x0 = geo.xEnj, x1 = geo.L + (uzanti ?? 1.4 * geo.re);
  const alanT = new Float32Array(n * 4), xs = new Float64Array(n), uG = new Float64Array(n);
  const Me = machAlandan(geo.eps, g, 'ust'), uMe = Me * Math.sqrt(sicaklikOrani(Me, g));
  for (let i = 0; i < n; i++) {
    const x = x0 + (x1 - x0) * i / (n - 1); xs[i] = x;
    const ic = x <= geo.L, r = ic ? geo.R(x) : geo.re;
    const h = 0.5 * (x1 - x0) / (n - 1);
    const dr = ic ? (geo.R(Math.min(geo.L, x + h)) - geo.R(Math.max(x0, x - h))) / (Math.min(geo.L, x + h) - Math.max(x0, x - h)) : 0;
    const alan = Math.max(1, (r / geo.rt) ** 2);
    const M = !ic ? Me : alan <= 1 + 1e-12 ? 1 : machAlandan(alan, g, x < 0 ? 'alt' : 'ust');
    const u = ic ? M * Math.sqrt(sicaklikOrani(M, g)) : uMe;
    uG[i] = Math.max(1e-3, u) ** us;
    alanT.set([r, dr, M, uG[i]], i * 4);
  }
  /* τ(x) = ∫ dx / uGor ; ters tablo */
  const tau = new Float64Array(n);
  for (let i = 1; i < n; i++) tau[i] = tau[i - 1] + (xs[i] - xs[i - 1]) * 0.5 * (1 / uG[i] + 1 / uG[i - 1]);
  const T = tau[n - 1], zamanT = new Float32Array(n * 4);
  let j = 0;
  for (let k = 0; k < n; k++) {
    const hedef = T * k / (n - 1);
    while (j < n - 2 && tau[j + 1] < hedef) j++;
    const u = (hedef - tau[j]) / Math.max(1e-12, tau[j + 1] - tau[j]);
    const x = xs[j] + (xs[j + 1] - xs[j]) * Math.min(1, Math.max(0, u));
    zamanT.set([(x - x0) / (x1 - x0), 0, 0, 0], k * 4);
  }
  /* bölge payları (denetim ve README: parçacıkların ne kadarı nerede) */
  const pay = (a, b) => { const ta = tauAt(a), tb = tauAt(b); return (tb - ta) / T; };
  function tauAt(x) { const u = (x - x0) / (x1 - x0) * (n - 1), i = Math.min(n - 2, Math.max(0, Math.floor(u))); return tau[i] + (tau[i + 1] - tau[i]) * (u - i); }
  return { n, x0, x1, alan: alanT, zaman: zamanT, T, us, paylar: { oda: pay(x0, 0), iraksak: pay(0, geo.L), disari: pay(geo.L, x1) } };
}
