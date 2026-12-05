/* tane-sahneler.mjs — Katı yakıt tanesi sayfasının 2B tuval sahneleri. Hesap tane-model.mjs (saf; validate-roket-yakit
   sınar), ağır kısım (EDT + yürüyen kareler) tane-isci.mjs Web Worker'da. Görsel dil ry-cizim.mjs (atlas ile ortak). */

import { TANELER, MOTOR, R_GOVDE, balistik, sinif, denge, aKatsayi, batesAlan } from './tane-model.mjs';
import { R, clamp, lerp, smooth, sayi, binlik, link, tuval, alan, faz, yaz, olc, kutu, grafik, guzelTikler, egri, nokta, imlec, dugmeGrubu, secimKutusu, hexRgb, rgb, darMi, sahneBoy, ikiBlok, etiket } from '../roket_yakit_atlas/ry-cizim.mjs';

const N = 256, NWEB = 72;
const S = MOTOR.R / R_GOVDE;                 // m / birim
const GALERI = ['yildiz', 'tekerlek', 'finocyl', 'bates', 'cyuva', 'uc'];
const SIRALI = ['#232d34', '#284358', '#2e5a7e', '#3871a4', '#4789ca', '#5da1ec', '#84bafe', '#b5d3fd', '#e0ecff'].map(hexRgb);   // datawiz akademik koyu sıralı
const sirali = (u) => { const x = clamp(u, 0, 1) * (SIRALI.length - 1), i = Math.min(SIRALI.length - 2, Math.floor(x)), f = x - i; return SIRALI[i].map((v, k) => v + (SIRALI[i + 1][k] - v) * f); };
const KAYNAK = `Yüzey gerilemesi: Piobert ilkesi (yüzey normali boyunca eşit hız) → kanaldan işaretli uzaklık alanının eş-düzey eğrileri; uzaklık Felzenszwalb & Huttenlocher (2012) kesin Öklid uzaklık dönüşümü (eikonal |∇d| = 1'in kesin çözümü, hızlı yürüme yönteminin hedeflediği alan). İç balistik: Saint-Robert yasası r = a·pcⁿ, kütle dengesi ρp·r·Ab = pc·At/c*, F = CF·pc·At (Sutton & Biblarz, Rocket Propulsion Elements, katı motor bölümleri). Yoğunluk 1 813 kg/m³: Kibbey, ${link('https://ntrs.nasa.gov/citations/20240015535', 'NTRS 20240015535')} Tablo 1. a, n, c*, CF örnek değerlerdir (doğrulanmadı).`;

/* ───────── işçi ve önbellek ───────── */
const ONBELLEK = new Map();
/* işçi havuzu: taneler paralel hesaplanır (en çok 4 işçi; tek işçide altı tane sırayla) */
const HAVUZ = [], HAVUZ_N = Math.max(1, Math.min(4, (navigator.hardwareConcurrency || 2) - 1));
let sira = 0;
function isciAl() {
  if (HAVUZ.length < HAVUZ_N) HAVUZ.push(new Worker(new URL('./tane-isci.mjs', import.meta.url), { type: 'module' }));
  return HAVUZ[(sira++) % HAVUZ.length];
}
function hesapla(tur) {
  if (ONBELLEK.has(tur)) return ONBELLEK.get(tur);
  const isci = isciAl();
  const s = new Promise((coz, red) => {
    const dinle = (e) => { if (e.data.tur !== tur) return; isci.removeEventListener('message', dinle); if (e.data.hata) red(new Error(e.data.hata)); else coz(kur(e.data)); };
    isci.addEventListener('message', dinle);
    isci.postMessage({ tur, N, nWeb: NWEB });
  });
  ONBELLEK.set(tur, s);
  return s;
}
/** Ham gerilemeden fiziksel Ab(w) (m²) ve balistik. */
function kur(g, motor = MOTOR) {
  const p = TANELER[g.tur];
  let webM, Ab;
  if (g.uc) {
    webM = Array.from({ length: 41 }, (_, i) => motor.L * i / 40);
    Ab = webM.map(() => Math.PI * motor.R ** 2);
  } else if (g.tur === 'bates') {
    const Lb = p.Lb * motor.R, Acase = Math.PI * R_GOVDE ** 2;
    webM = g.web.map((w) => w * S);
    Ab = g.web.map((w, i) => { const wm = w * S, Lw = Lb - 2 * wm; if (Lw <= 0 || g.P[i] <= 0) return 0; return p.bolum * (g.P[i] * S * Lw + 2 * (Acase - g.A[i]) * S * S); });
  } else if (g.tur === 'finocyl') {
    webM = g.web.map((w) => w * S);
    Ab = g.web.map((w, i) => g.P[i] * S * motor.L * p.Lkanat + (g.Pt?.[i] ?? 0) * S * motor.L * (1 - p.Lkanat));
  } else {
    webM = g.web.map((w) => w * S);
    Ab = g.P.map((P) => P * S * motor.L);
  }
  const bal = balistik(webM, Ab, motor);
  /* ana evre: kanal tanelerinde cephenin gövdeye ilk değdiği web (sonrası sönen dilimler) */
  let son = null;
  if (!g.uc && g.wDuvar && g.wDuvar > 0.5 * g.wmax) son = g.web.findIndex((w) => w > g.wDuvar);   // yuva/kanat ucu gövdeye erken değiyorsa (C-yuva, finocyl) ilk %90
  return { ...g, webM, Ab, bal, sinif: sinif(Ab, son > 0 ? son : null), p };
}
/** Uzaklık alanından görüntü: yanmış = koyu, yanmamış = yanma zamanı renk haritası, ön = parlak. */
function kesitResmi(g, wBirim, tYanma) {
  const img = new ImageData(g.N, g.N), dpx = wBirim * g.N / 2, wmaxPx = g.wmax * g.N / 2;
  for (let i = 0; i < g.N * g.N; i++) {
    const o = i * 4, m = g.m[i], d = g.d[i];
    if (m === 2) { img.data[o + 3] = 0; continue; }
    if (d <= dpx) { img.data[o] = 18; img.data[o + 1] = 20; img.data[o + 2] = 26; img.data[o + 3] = 255; continue; }
    const c = sirali(1 - tYanma(d / wmaxPx));
    const on = Math.exp(-(((d - dpx) / 1.6) ** 2));
    img.data[o] = c[0] + (255 - c[0]) * on; img.data[o + 1] = c[1] + (170 - c[1]) * on; img.data[o + 2] = c[2] + (90 - c[2]) * on; img.data[o + 3] = 255;
  }
  return img;
}
const tuvaller = new Map();
function resimTuvali(anahtar, img) {
  let c = tuvaller.get(anahtar); if (!c) { c = document.createElement('canvas'); tuvaller.set(anahtar, c); }
  if (c.width !== img.width) { c.width = img.width; c.height = img.height; }
  c.getContext('2d').putImageData(img, 0, 0); return c;
}
/** Kesiti (cx, cy) merkezli, yarıçap rp ile çiz; gövde halkası. */
function kesitCiz(c, g, cx, cy, rp, u, anahtar) {
  if (g.uc) {
    c.fillStyle = rgb(sirali(0.65)); c.beginPath(); c.arc(cx, cy, rp, 0, 2 * Math.PI); c.fill();
    c.fillStyle = 'rgba(255,170,90,.75)'; c.beginPath(); c.arc(cx, cy, rp, 0, 2 * Math.PI); c.globalAlpha = 0.35 + 0.15 * Math.sin(u * 40); c.fill(); c.globalAlpha = 1;
  } else {
    const tY = (x) => x;                              // renk: göreli web (0 = ilk yanan, 1 = son)
    const kare = resimTuvali(anahtar, kesitResmi(g, u * g.wmax, tY));
    const yar = rp / R_GOVDE;                          // [-1,1] → ekran
    c.save(); c.imageSmoothingEnabled = true; c.drawImage(kare, cx - yar, cy - yar, 2 * yar, 2 * yar); c.restore();
  }
  c.strokeStyle = '#5d6472'; c.lineWidth = 3; c.beginPath(); c.arc(cx, cy, rp + 1.5, 0, 2 * Math.PI); c.stroke();
}
const tAdi = (k) => TANELER[k].ad;

export async function sahneYap(id, B) {
  const s = await SAHNELER[id](B);
  s.boyut ??= () => sahneBoy(B, s.darBoy ?? 780);      // telefon: bloklar alt alta, sahne satırı sabit yükseklik
  return s;
}

const SAHNELER = {
  /* ═════════════ 1 · Galeri ═════════════ */
  async galeri(B) {
    B.hazirlik('Uzaklık alanları hesaplanıyor (EDT, işçi iş parçacığı)…');
    const G = {}; const hepsi = await Promise.all(GALERI.map(hesapla)); GALERI.forEach((k, i) => { G[k] = hepsi[i]; });
    const prog = GALERI.filter((k) => G[k].sinif.ad.startsWith('artan')).map((k) => TANELER[k].kisa);
    const reg = GALERI.filter((k) => G[k].sinif.ad.startsWith('azalan')).map((k) => TANELER[k].kisa);
    const notr = GALERI.filter((k) => G[k].sinif.ad === 'nötr').map((k) => TANELER[k].kisa);
    return {
      /* hangi kesitin nötr / artan / azalan olduğu ölçü satırlarında (B.olc, aşağıda); başlıkta yinelenmez */
      anaFikir: 'Kanal şekli itki eğrisini belirler: yüzey her yerde normali boyunca eşit hızla geriler.',
      ozet: 'Altı tane kesiti aynı anda yanıyor: renk, yakıtın o noktasına yanma cephesinin varış sırası (koyu mavi önce, açık en son); turuncu çizgi anlık cephe. Altta yanma alanı Ab(w), kendi ortalamasına bölünmüş.',
      buyukAd: 'Yanan web oranı',
      olculer: [['notr', 'Nötr', true], ['artan', 'Artan (progresif)'], ['azalan', 'Azalan (regresif)']],
      isaretler: [
        { no: 1, baslik: 'Cephe = eş uzaklık eğrisi', metin: 'Piobert ilkesi: her yüzey öğesi kendi normali boyunca aynı hızla ilerler. Bu yüzden cephe, ilk kanaldan eşit uzaklıktaki noktalardır; köşeler yuvarlanır, oyuklar dolar.' },
        { no: 2, baslik: 'Sönen dilimler (sliver)', metin: 'Cephe gövde duvarına değdiğinde o bölüm söner; yıldız ve tekerlekte kollar arasında kalan yakıt artık olarak yanar, eğri sonda düşer.' },
        { no: 3, baslik: 'Uçtan yanan', metin: 'Yalnız arka yüz yanar: Ab = πR² sabit, ama yanma süresi tane boyuyla uzar ve itki düşüktür.' },
      ],
      yontem: `Izgara ${N} × ${N}; işaretli uzaklık alanı iki EDT farkı. Çevre: d = w eş-düzeyinin yürüyen kareler uzunluğu, gövde içinde. Ab: kanal taneleri P·L; finocyl kanatlı bölüm (boyun %${TANELER.finocyl.Lkanat * 100}'i) + silindirik bölüm; BATES ${TANELER.bates.bolum} bölüm, iç kanal + iki uç yüzü (dış yüzey kaplı); uçtan yanan πR². Gövde iç yarıçapı ${MOTOR.R * 1000} mm, tane boyu ${MOTOR.L} m.`,
      kaynak: KAYNAK,
      sec() { B.hazirlik(null); },
      darBoy: 1290,
      ciz(t) {
        const dar = darMi(B);
        const { c } = tuval(B), K = alan(B, dar ? { alt: 16, sol: 16, sag: 16 } : { alt: 26, sol: 24, sag: 24 });
        const kol = dar ? 1 : 3, sat = GALERI.length / kol, hw = K.w / kol, hh = K.h / sat;
        const u = (B.azalt || B.disa) && !B.q.has('t') ? 0.45 : smooth(clamp(((t % 10) - 0.8) / 7.5, 0, 1));
        GALERI.forEach((k, i) => {
          const g = G[k], x0 = K.x + (i % kol) * hw, y0 = K.y + Math.floor(i / kol) * hh;
          /* panel: başlık satırı (üst) · kesit (sol) + Ab grafiği (sağ) · sınıf ve yanma süresi satırı (alt, panel genişliğinde) */
          const rp = Math.max(8, Math.min(hw * 0.28, (hh - 78) / 2)), cx = x0 + rp + 12, cy = y0 + 38 + rp;   // en az 8 px: dar ekranda sahne yüksekliği kurulmadan gelen ilk karede eksi yarıçap (arc istisnası) olmasın
          kesitCiz(c, g, cx, cy, rp, u, `g-${k}`);
          yaz(c, tAdi(k), x0 + 12, y0 + 18, { boy: 15, kalin: 600 });
          /* Ab(w)/ort kıvılcım */
          const P = { x: cx + rp + 36, y: y0 + 54, w: hw - (rp * 2 + 48) - 20, h: Math.max(40, 2 * rp - 54) };
          const ort = g.bal.ort, ys = g.Ab.map((a) => a / ort);
          const Gk = grafik(c, P, { x0: 0, x1: 1, y0: 0, y1: 2, yTik: [[0, '0'], [1, '1'], [2, '2']], xTik: [[0, '0'], [1, '1']], xAd: 'w / w_maks', yAd: 'Ab / ort' });
          const n = ys.length;
          egri(c, ys.map((v, j) => [Gk.X(j / (n - 1)), Gk.Y(Math.min(2, v))]), { renk: R.vurgu, kalin: 2 });
          const j = Math.min(n - 1, Math.round(u * (n - 1)));
          imlec(c, Gk.X(u), P.y, P.y + P.h); nokta(c, Gk.X(u), Gk.Y(Math.min(2, ys[j])), 4.5, R.vurgu);
          const sw = yaz(c, g.sinif.ad, x0 + 12, cy + rp + 26, { boy: 13, kalin: 500, renk: R.murekkep });
          yaz(c, `t_b ${sayi(g.bal.t[g.bal.t.length - 1], 1)} s · ${binlik(g.bal.Itop / 1000)} kN·s`, x0 + 12 + sw + 12, cy + rp + 26, { boy: 12, mono: true, renk: R.soluk });
        });
        B.buyuk(`%${sayi(u * 100, 0)}`);
        B.olc('notr', notr.join(', ') || '—'); B.olc('artan', prog.join(', ') || '—'); B.olc('azalan', reg.join(', ') || '—');
        /* işaretler panelin BAŞLIK satırında, başlığın sağında durur (başlığı, eksen adını ve sınıf satırını örtmez);
           ok kesitteki öğeye iner. Dar ekranda yalnız numara. */
        const rp0 = Math.max(8, Math.min(hw * 0.28, (hh - 78) / 2));
        const pan = (i) => [K.x + (i % kol) * hw, K.y + Math.floor(i / kol) * hh];
        const im = (no, metin, i, ox, oy, bw) => {
          const [x0, y0] = pan(i), cx = x0 + rp0 + 12, cy = y0 + 38 + rp0, capa = [cx + ox * rp0, cy + oy * rp0];
          const ex = dar ? x0 + 12 + olc(c, tAdi(GALERI[i]), { boy: 15, kalin: 600 }) + 34 : Math.min(x0 + hw - bw / 2 - 8, Math.max(x0 + olc(c, tAdi(GALERI[i]), { boy: 15, kalin: 600 }) + 30 + bw / 2, capa[0] + 30));
          return { no, metin: dar ? '' : metin, capa, yer: [ex - capa[0], y0 + 13 - capa[1]] };
        };
        B.isaret([
          im(1, 'yanma cephesi', 0, 0.45, -0.1, 140),
          im(2, 'sönen dilim', 1, 0.7, 0.45, 124),
          im(3, 'yalnız uç yüz', 5, 0.5, 0.5, 130),
        ]);
      },
    };
  },

  /* ═════════════ 2 · Tek tane: Ab → pc → F ═════════════ */
  async yanma(B) {
    let tur = 'yildiz', n = MOTOR.n;
    B.hazirlik('Uzaklık alanı hesaplanıyor…');
    const temel = { yildiz: await hesapla('yildiz') };          // diğerleri seçilince (işçide) hesaplanır
    const motor = () => ({ ...MOTOR, n });
    const g = () => kur(temel[tur], motor());
    let cur = g();
    const yukle = async (k) => { if (!temel[k]) { B.hazirlik('Uzaklık alanı hesaplanıyor…'); temel[k] = await hesapla(k); B.hazirlik(null); } tur = k; cur = g(); B.yenidenCiz(); };
    return {
      anaFikir: `Yıldız tanede yanma alanı önce artar sonra kollar söndükçe düşer; basınç Saint-Robert yasası yüzünden alandan daha keskin izler: pc ∝ Ab^(1/(1−n)), n = ${sayi(MOTOR.n, 2)} için üs ${sayi(1 / (1 - MOTOR.n), 2)}.`,
      ozet: 'Solda yanan kesit (gövde silindiri eğik izdüşümde): renk yanma sırası, turuncu çizgi cephe. Sağda aynı zaman ekseninde yanma alanı Ab, oda basıncı pc ve itki F. İmleç anlık durumu gösterir.',
      buyukAd: 'Anlık itki',
      olculer: [['t', 'Zaman / yanma süresi', true], ['pc', 'pc (anlık · en yüksek)'], ['kn', 'Kn = Ab/At'], ['it', 'Toplam itki'], ['mp', 'Yakıt kütlesi (∫ṁ dt)'], ['at', 'Boğaz çapı']],
      isaretler: [
        { no: 1, baslik: 'Yanma alanı Ab', metin: 'Ab(w) = cephe uzunluğu × tane boyu. Kolların kenarları önce uzar (Ab artar), cephe gövdeye değince kısalır.' },
        { no: 2, baslik: 'Basınç Ab\'den keskin', metin: 'pc = (ρp·a·c*·Ab/At)^(1/(1−n)). n büyüdükçe küçük alan değişimi büyük basınç değişimine dönüşür; n → 1 kararsızlıktır (3. bölüm).' },
        { no: 3, baslik: 'İtki = CF·pc·At', metin: 'Lüle değişmediği için itki basıncı aynen izler; kuyruk, sönen dilimlerin yanmasıdır.' },
      ],
      yontem: 'web adımları arası dt = Δw·½(1/r₁ + 1/r₂), r = a·pcⁿ; At, ortalama Ab\'de pc = 6 MPa verecek biçimde seçildi (her tane için ayrı); ṁ = pc·At/c* tümlevi kütle denetimidir (ρp·V_yanan ile karşılaştırılır, scripts/validate-roket-yakit.mjs).',
      kaynak: KAYNAK,
      denetim(kap) {
        secimKutusu(kap, 'Tane', GALERI.map((k) => [k, tAdi(k)]), tur, (v) => { yukle(v); });
        secimKutusu(kap, 'Basınç üssü n', [[0.3, 'n = 0,30'], [0.35, 'n = 0,35 (varsayılan)'], [0.5, 'n = 0,50'], [0.7, 'n = 0,70']], n, (v) => { n = Number(v); cur = g(); B.yenidenCiz(); });
      },
      sec() { B.hazirlik(null); },
      darBoy: 940,
      ciz(t) {
        const dar = darMi(B);
        const { c } = tuval(B), K = alan(B, dar ? { alt: 40, sol: 16, sag: 16 } : { alt: 40, sol: 24, sag: 24 });
        const [Lb, Rb] = ikiBlok(K, B, { oran: 0.44, ara: 50, darOran: 0.3, darAra: 24 });
        const T = cur.bal.t, tb = T[T.length - 1];
        const sure = 10, u = (B.azalt || B.disa) && !B.q.has('t') ? 0.5 : clamp(((t % (sure + 1.5)) - 0.5) / sure, 0, 1);
        const tNow = u * tb;
        let j = 0; while (j < T.length - 2 && T[j + 1] < tNow) j++;
        const f = (tNow - T[j]) / Math.max(1e-9, T[j + 1] - T[j]);
        const wNow = lerp(cur.web[j] ?? 0, cur.web[j + 1] ?? 0, f);
        /* sol: eğik silindir + kesit */
        const rp = dar ? Math.min(Lb.w * 0.28, (Lb.h - 40) / 2) : Math.min(Lb.w * 0.33, K.h * 0.34), cx = dar ? Lb.x + Lb.w / 2 - rp * 0.28 : Lb.x + rp + 30, cy = dar ? Lb.y + 30 + rp : K.y + K.h * 0.52;
        const dx = rp * 0.55, dy = -rp * 0.32;
        const gr = c.createLinearGradient(cx, cy - rp, cx, cy + rp); gr.addColorStop(0, '#3a404b'); gr.addColorStop(0.5, '#262b33'); gr.addColorStop(1, '#16191f');
        c.fillStyle = gr; c.beginPath(); c.moveTo(cx, cy - rp); c.lineTo(cx + dx, cy - rp + dy); c.arc(cx + dx, cy + dy, rp, -Math.PI / 2, Math.PI / 2); c.lineTo(cx, cy + rp); c.closePath(); c.fill();
        c.strokeStyle = '#4a515d'; c.lineWidth = 1; c.beginPath(); c.arc(cx + dx, cy + dy, rp, -Math.PI / 2, Math.PI / 2); c.stroke();
        kesitCiz(c, cur.uc ? cur : cur, cx, cy, rp, cur.uc ? u : wNow / cur.wmax, `y-${tur}`);
        if (cur.uc) yaz(c, `kalan boy ${sayi((1 - u) * MOTOR.L * 1000, 0)} mm`, cx, cy + rp + 28, { boy: 13, mono: true, hiza: 'center' });
        yaz(c, tAdi(tur), K.x, K.y + 4, { boy: 15, kalin: 600 });
        /* sağ: Ab, pc, F */
        const gx = Rb.x + (dar ? 46 : 0), gw = Rb.w - (dar ? 52 : 10), gh = (Rb.h - 70) / 3;
        const seriler = [['Ab', cur.Ab, 'Ab (m²)', 1, (v) => sayi(v, 2)], ['pc', cur.bal.pc, 'pc (MPa)', 1e-6, (v) => sayi(v, 1)], ['F', cur.bal.F, 'F (kN)', 1e-3, (v) => sayi(v, 0)]];
        const capa = {};
        seriler.forEach(([ad, ys, yad, k], i) => {
          const P = { x: gx, y: Rb.y + 16 + i * (gh + 22), w: gw, h: gh - 20 };
          const vs = ys.map((v) => v * k), gt = guzelTikler(0, Math.max(...vs) * 1.05, 3);
          const G = grafik(c, P, { x0: 0, x1: tb, y0: 0, y1: gt.hi, yTik: gt.tik, xTik: i === 2 ? guzelTikler(0, tb, 5).tik.filter(([v]) => v <= tb) : [], yAd: yad, xAd: i === 2 ? 'zaman (s)' : '' });
          egri(c, T.map((tt, q) => [G.X(tt), G.Y(vs[q])]), { renk: i === 0 ? R.k6 : i === 1 ? R.k2 : R.vurgu, kalin: 2.2 });
          const v = lerp(vs[j], vs[j + 1] ?? vs[j], f);
          imlec(c, G.X(tNow), P.y, P.y + P.h); nokta(c, G.X(tNow), G.Y(v), 5, R.vurgu);
          capa[ad] = [G.X(T[Math.floor(T.length * 0.3)]), G.Y(vs[Math.floor(T.length * 0.3)])];
        });
        const pcNow = lerp(cur.bal.pc[j], cur.bal.pc[j + 1] ?? cur.bal.pc[j], f), Fnow = lerp(cur.bal.F[j], cur.bal.F[j + 1] ?? cur.bal.F[j], f);
        const AbNow = lerp(cur.Ab[j], cur.Ab[j + 1] ?? cur.Ab[j], f);
        const Vb = cur.Ab.reduce((s, A, q) => (q ? s + 0.5 * (A + cur.Ab[q - 1]) * (cur.webM[q] - cur.webM[q - 1]) : s), 0);
        B.buyuk(`${sayi(Fnow / 1000, 1)} kN`);
        B.olc('t', `${sayi(tNow, 2)} / ${sayi(tb, 2)} s`); B.olc('pc', `${sayi(pcNow / 1e6, 2)} · ${sayi(Math.max(...cur.bal.pc) / 1e6, 2)} MPa`); B.olc('kn', binlik(AbNow / cur.bal.At));
        B.olc('it', `${binlik(cur.bal.Itop / 1000)} kN·s`); B.olc('mp', `${sayi(cur.bal.mAkis, 1)} kg (ρV ${sayi(MOTOR.rho * Vb, 1)} kg)`); B.olc('at', `${sayi(2 * Math.sqrt(cur.bal.At / Math.PI) * 1000, 1)} mm`);
        B.isaret([
          { no: 1, metin: 'Ab', capa: capa.Ab, yer: [30, -36] },
          { no: 2, metin: `pc ∝ Ab^${sayi(1 / (1 - n), 2)}`, capa: capa.pc, yer: [dar ? 110 : 40, -36] },
          { no: 3, metin: dar ? 'itki kuyruğu' : 'itki kuyruğu: sönen dilimler', capa: [gx + gw * 0.93, Rb.y + 16 + 2 * (gh + 22) + gh - 30], yer: dar ? [-70, -44] : [-120, -40] },
        ]);
      },
    };
  },

  /* ═════════════ 3 · Saint-Robert ve kararlılık ═════════════ */
  'saint-robert'(B) {
    let n = 0.35;
    return {
      anaFikir: 'Denge basıncı, yakıtın ürettiği gaz (ρp·a·pcⁿ·Ab) ile lülenin boşalttığı gazın (pc·At/c*) kesiştiği yerdir; n < 1 olduğu sürece basınç sapınca kendini geri getirir.',
      ozet: 'Sol: üretim ve boşaltım debisi pc\'ye göre (log–log). Üretim eğimi n, boşaltım eğimi 1; kesişim denge noktası. Ab ±%10 salınınca kesişim kayar. Sağ: pc/pc₀ ile Ab/Ab₀ — duyarlılık üssü 1/(1 − n).',
      buyukAd: 'Basınç duyarlılığı 1/(1 − n)',
      olculer: [['pc', 'Denge pc', true], ['ab', 'Ab / Ab₀'], ['dp', 'pc / pc₀']],
      isaretler: [
        { no: 1, baslik: 'Kararlı kesişim', metin: 'pc biraz artarsa boşaltım (eğim 1) üretimden (eğim n) hızlı artar, fazla gaz boşalır ve basınç geri iner. n > 1 olsaydı tersi olur, basınç kaçardı.' },
        { no: 2, baslik: 'Ab değişince', metin: 'Üretim eğrisi Ab ile yukarı-aşağı kayar; kesişim pc ∝ Ab^(1/(1−n)) kadar yer değiştirir.' },
        { no: 3, baslik: 'Duyarlılık', metin: 'n = 0,7\'de Ab\'deki %10 artış basıncı %37 artırır; n = 0,3\'te %15. Tane çatlağı ya da beklenmeyen yüzey, yüksek n\'li yakıtta gövdeyi patlatabilir.' },
      ],
      yontem: 'ṁ_üretim = ρp·a·pcⁿ·Ab, ṁ_lüle = pc·At/c*; MOTOR değerleri (ρp 1 813 kg/m³, c* 1 550 m/s, r = 7 mm/s @ 6,9 MPa), Ab₀ = 1 m², At pc₀ = 6 MPa verecek biçimde. Sağ grafik kapalı biçim (Ab/Ab₀)^(1/(1−n)).',
      kaynak: KAYNAK,
      denetim(kap) { dugmeGrubu(kap, 'Basınç üssü n', [[0.3, '0,30'], [0.5, '0,50'], [0.7, '0,70']], 0.3, (v) => { n = Number(v); B.yenidenCiz(); }); n = 0.3; },
      darBoy: 880,
      ciz(t) {
        const dar = darMi(B);
        const { c } = tuval(B), K = alan(B, dar ? { alt: 46, sol: 50, sag: 14 } : { alt: 46, sol: 70, sag: 30 });
        const [Lk, Rk] = ikiBlok({ x: K.x, y: K.y + 10, w: K.w, h: K.h - 20 }, B, { oran: 0.58, ara: K.w * 0.1, darOran: 0.5, darAra: 76 });
        const m = { ...MOTOR, n }, a = aKatsayi(m), Ab0 = 1;
        const At = m.rho * a * m.cstar * Ab0 / m.pHedef ** (1 - n);
        const s = (B.azalt || B.disa) && !B.q.has('t') ? 0.6 : Math.sin(2 * Math.PI * t / 6);
        const Ab = Ab0 * (1 + 0.1 * s), pc = denge(Ab, At, m);
        const L = Lk;
        const G = grafik(c, L, { x0: 1e6, x1: 2e7, y0: 1, y1: 200, logX: true, logY: true, xTik: [[1e6, '1'], [2e6, '2'], [5e6, '5'], [1e7, '10'], [2e7, '20']], yTik: [[1, '1'], [10, '10'], [100, '100']], xAd: 'pc (MPa)', yAd: 'kütle debisi (kg/s)' });
        const ur = [], ur0 = [], bo = [];
        for (let p = 1e6; p <= 2e7; p *= 1.05) { ur.push([G.X(p), G.Y(m.rho * a * p ** n * Ab)]); ur0.push([G.X(p), G.Y(m.rho * a * p ** n * Ab0)]); bo.push([G.X(p), G.Y(p * At / m.cstar)]); }
        egri(c, ur0, { renk: R.k2, kalin: 1.2, kesik: [4, 4], alfa: 0.6 });
        egri(c, ur, { renk: R.k2, kalin: 2.4 }); egri(c, bo, { renk: R.k1, kalin: 2.4 });
        /* doğrudan etiketler eğrilerin boş yanında: üretim solda eğrinin üstünde, boşaltım sağ uçta çizginin üstünde;
           imleç yalnız denge noktasından eksene iner (etiketleri kesmez) */
        const md = pc * At / m.cstar;
        imlec(c, G.X(pc), G.Y(md), L.y + L.h); nokta(c, G.X(pc), G.Y(md), 7, R.vurgu);
        etiket(c, dar ? `üretim (eğim n = ${sayi(n, 2)})` : `üretim ρp·a·pcⁿ·Ab (eğim n = ${sayi(n, 2)})`, ur[2][0] + 4, Math.min(ur[2][1], ur0[2][1]) - 44, { boy: 13, renk: R.k2 });
        etiket(c, dar ? 'boşaltım (eğim 1)' : 'boşaltım pc·At/c* (eğim 1)', bo[bo.length - 1][0] - 2, bo[bo.length - 1][1] - 24, { boy: 13, renk: R.k1, hiza: 'right' });
        /* sağ: duyarlılık */
        const Rr = { x: Rk.x, y: Rk.y, w: Rk.w - 58, h: Rk.h };            // sağda eğri uçlarının etiketleri için 58 px
        const G2 = grafik(c, Rr, { x0: 0.8, x1: 1.2, y0: 0.4, y1: 1.9, xTik: [[0.8, '0,8'], [0.9, '0,9'], [1, '1,0'], [1.1, '1,1'], [1.2, '1,2']], yTik: [[0.5, '0,5'], [1, '1,0'], [1.5, '1,5']], xAd: 'Ab / Ab₀', yAd: 'pc / pc₀' });
        for (const nn of [0.3, 0.5, 0.7]) {
          const pts = []; for (let x = 0.8; x <= 1.2001; x += 0.01) pts.push([G2.X(x), G2.Y(x ** (1 / (1 - nn)))]);
          egri(c, pts, { renk: nn === n ? R.vurgu : R.silik, kalin: nn === n ? 2.6 : 1.4 });
          yaz(c, `n = ${sayi(nn, 1)}`, pts[pts.length - 1][0] + 7, pts[pts.length - 1][1] + 4, { boy: 12, mono: true, renk: nn === n ? R.vurgu : R.soluk, hale: false });
        }
        nokta(c, G2.X(Ab / Ab0), G2.Y(pc / m.pHedef), 6, R.vurgu);
        B.buyuk(sayi(1 / (1 - n), 2));
        B.olc('pc', `${sayi(pc / 1e6, 2)} MPa`); B.olc('ab', sayi(Ab / Ab0, 3)); B.olc('dp', sayi(pc / m.pHedef, 3));
        B.isaret([
          { no: 1, metin: 'kararlı denge', capa: [G.X(pc), G.Y(md) - 8], yer: [dar ? -40 : -70, -70] },
          { no: 2, metin: 'Ab ±%10', capa: ur0[Math.floor(ur0.length * 0.3)], yer: [40, 60] },
          { no: 3, metin: `%10 Ab → %${sayi((1.1 ** (1 / (1 - n)) - 1) * 100, 0)} pc`, capa: [G2.X(1.1), G2.Y(1.1 ** (1 / (1 - n)))], yer: [dar ? -80 : -70, -64] },
        ]);
      },
    };
  },

  /* ═════════════ 4 · BATES doğrulaması ═════════════ */
  async bates(B) {
    let Lb = 3.0;
    B.hazirlik('Uzaklık alanı hesaplanıyor…');
    const g = await hesapla('bates');
    const p = TANELER.bates;
    const egriler = (lb) => {
      const Acase = Math.PI * R_GOVDE ** 2, Lbm = lb * MOTOR.R;
      const say = g.web.map((w, i) => { const wm = w * S, Lw = Lbm - 2 * wm; if (Lw <= 0 || g.P[i] <= 0) return 0; return p.bolum * (g.P[i] * S * Lw + 2 * (Acase - g.A[i]) * S * S); });
      const ana = g.web.map((w) => batesAlan(p.r0 * S, Lbm, p.bolum, w * S, R_GOVDE * S));
      return { say, ana };
    };
    const hata = (lb) => { const { say, ana } = egriler(lb); let mx = 0; say.forEach((v, i) => { if (ana[i] > 0 && i > 1 && (p.r0 + g.web[i]) < R_GOVDE - 0.03) mx = Math.max(mx, Math.abs(v - ana[i]) / ana[i]); }); return mx; };
    return {
      anaFikir: (() => {
        const sap = (lb) => { const a = egriler(lb).ana.filter((v) => v > 0), o = a.reduce((x, v) => x + v, 0) / a.length; return (Math.max(...a) - Math.min(...a)) / o; };
        const en = [1.6, 3.0, 4.5].sort((a, b) => sap(a) - sap(b))[0];
        return `BATES'te sayısal gerileme kapalı biçimle örtüşür (en büyük sapma %${sayi(hata(3.0) * 100, 1)}); iç kanal büyürken uç yüzleri küçülür, üç bölüm boyundan en nötr eğriyi L = ${sayi(en, 1)} R verir.`;
      })(),
      ozet: 'Üstte dört bölümün boyuna kesiti: kanal yarıçapı r = r₀ + w büyür, her bölümün iki ucu w kadar geri çekilir. Altta Ab(w): kapalı biçim (çizgi) ve uzaklık alanından ölçülen (nokta).',
      buyukAd: 'Sayısal ↔ analitik en büyük sapma',
      olculer: [['sinif', 'Eğri sınıfı', true], ['ab', 'Ab (anlık)'], ['lb', 'Bölüm boyu L/R']],
      isaretler: [
        { no: 1, baslik: 'Kapalı biçim', metin: 'Ab = N·[2π(r₀ + w)(L − 2w) + 2π(R² − (r₀ + w)²)]: ilk terim iç kanal, ikincisi iki uç yüzü. Dış yüzey kaplı (inhibitörlü).' },
        { no: 2, baslik: 'Sayısal ölçüm', metin: 'Aynı şey kesitin uzaklık alanından: çevre (yürüyen kareler) × kalan boy + uç halkası alanı (hücre sayımı). Sapma ızgara çözünürlüğünden (256²).' },
        { no: 3, baslik: 'Nötrlük', metin: 'Bölüm kısa olunca uç yüzleri baskın, eğri azalan; uzun olunca kanal baskın, artan. Arada nötre yakın bir boy vardır.' },
      ],
      yontem: `r₀ = ${p.r0}·R (birimsiz ${p.r0}), ${p.bolum} bölüm. Sayısal Ab, aynı uzaklık alanından P(w) ve kanal alanı A(w) ile; analitik Ab tane-model.mjs batesAlan(). En büyük bağıl sapma, ilk iki web adımı ve gövdeye 0,03 R kalan bölge dışında ölçülür (ilk adımda merdiven sınır etkisi).`,
      kaynak: KAYNAK,
      denetim(kap) { dugmeGrubu(kap, 'Bölüm boyu L', [[1.6, '1,6 R'], [3.0, '3,0 R'], [4.5, '4,5 R']], Lb, (v) => { Lb = Number(v); B.yenidenCiz(); }); },
      sec() { B.hazirlik(null); },
      darBoy: 720,
      ciz(t) {
        const dar = darMi(B);
        const { c } = tuval(B), K = alan(B, dar ? { alt: 46, sol: 50, sag: 14 } : { alt: 46, sol: 70, sag: 30 });
        const { say, ana } = egriler(Lb);
        const n = g.web.length, u = (B.azalt || B.disa) && !B.q.has('t') ? 0.4 : smooth(clamp(((t % 10) - 0.6) / 8, 0, 1));
        const j = Math.min(n - 1, Math.round(u * (n - 1))), w = g.web[j];
        /* boyuna kesit */
        const ustH = K.h * (dar ? 0.3 : 0.42), Ltop = p.bolum * Lb + (p.bolum - 1) * 0.15, sx = Math.min((K.w - 20) / Ltop, ustH / 2.3);
        const ya = K.y + ustH / 2 + 6;
        let x = K.x + 10;
        for (let b = 0; b < p.bolum; b++) {
          const x0 = x + w * sx, x1 = x + (Lb - w) * sx, r = p.r0 + w;
          if (x1 > x0 && r < R_GOVDE) {
            c.fillStyle = rgb(sirali(0.55)); c.fillRect(x0, ya - R_GOVDE * sx, x1 - x0, (R_GOVDE - r) * sx); c.fillRect(x0, ya + r * sx, x1 - x0, (R_GOVDE - r) * sx);
            c.fillStyle = 'rgba(255,170,90,.9)'; c.fillRect(x0, ya - R_GOVDE * sx, 2, (R_GOVDE - r) * sx); c.fillRect(x1 - 2, ya - R_GOVDE * sx, 2, (R_GOVDE - r) * sx);
            c.fillRect(x0, ya + r * sx, 2, (R_GOVDE - r) * sx); c.fillRect(x1 - 2, ya + r * sx, 2, (R_GOVDE - r) * sx);
            c.fillRect(x0, ya - r * sx - 1, x1 - x0, 2); c.fillRect(x0, ya + r * sx - 1, x1 - x0, 2);
          }
          c.strokeStyle = '#5d6472'; c.lineWidth = 2; c.strokeRect(x, ya - R_GOVDE * sx, Lb * sx, 2 * R_GOVDE * sx);
          x += (Lb + 0.15) * sx;
        }
        c.save(); c.setLineDash([6, 6]); c.strokeStyle = R.silik; c.beginPath(); c.moveTo(K.x, ya); c.lineTo(K.x + K.w, ya); c.stroke(); c.restore();
        /* Ab grafiği */
        const P = { x: K.x, y: K.y + ustH + 40, w: K.w, h: K.h - ustH - 60 };
        const ymax = Math.max(...ana, ...say) * 1.1, gt = guzelTikler(0, ymax, 4);
        const G = grafik(c, P, { x0: 0, x1: g.wmax * S * 1000, y0: 0, y1: gt.hi, xTik: guzelTikler(0, g.wmax * S * 1000, 6).tik, yTik: gt.tik, xAd: 'yanan web w (mm)', yAd: 'Ab (m²)' });
        egri(c, g.web.map((ww, i) => [G.X(ww * S * 1000), G.Y(ana[i])]), { renk: R.k6, kalin: 2.4 });
        g.web.forEach((ww, i) => { if (i % 3 === 0 && say[i] > 0) { c.fillStyle = R.vurgu; c.beginPath(); c.arc(G.X(ww * S * 1000), G.Y(say[i]), 3, 0, 2 * Math.PI); c.fill(); } });
        /* eğri ve noktalar ①② işaretleriyle doğrudan adlandırılır (ikinci kez yazılan etiketler imleç ve eğriyle kesişiyordu) */
        imlec(c, G.X(w * S * 1000), P.y, P.y + P.h);
        const sn = sinif(ana.filter((v) => v > 0), ana.filter((v) => v > 0).length);
        B.buyuk(`%${sayi(hata(Lb) * 100, 2)}`);
        B.olc('sinif', sn.ad); B.olc('ab', `${sayi(ana[j], 3)} m²`); B.olc('lb', sayi(Lb, 1));
        B.isaret([
          { no: 1, metin: 'kapalı biçim (çizgi)', capa: [G.X(g.wmax * S * 1000 * 0.3), G.Y(ana[Math.floor(n * 0.3)])], yer: dar ? [40, 60] : [-40, -50] },
          { no: 2, metin: dar ? 'sayısal (nokta)' : 'sayısal: uzaklık alanından (nokta)', capa: [G.X(g.web[Math.floor(n * 0.45)] * S * 1000), G.Y(say[Math.floor(n * 0.45)])], yer: dar ? [50, 100] : [40, 50] },
          { no: 3, metin: 'uç yüzü geri çekilir', capa: [K.x + 10 + w * sx, ya - R_GOVDE * sx * 0.6], yer: [80, -(R_GOVDE * sx * 0.4 + 34)] },
        ]);
      },
    };
  },
};
