/* ml-studyo.mjs — ML sayfalarının ortak çizim ve sayfa yardımcıları.

   Kabuk: ml-studyo.css (.mls). Renkler: ml-renk.mjs. Sayılar: ml-hesap.mjs.
   Buradaki her çizici tuvalin CSS pikseliyle çalışır (DPR içeride çözülür).

   Öne çıkan parça: tensorBlok — gerçek değerlerini ön yüzünde taşıyan eğik izdüşümlü
   blok. Üst yüz ilk satırın, yan yüz son sütunun değerleriyle boyanır; blok "boyanmış
   kutu" değil, verinin kendisidir. Ucuz düz renkli kutu yerine bunu kullanın. */

import { renk, renkCss, pikseller, normalle } from './ml-renk.mjs';

export { renk, renkCss };

/* ───────────── tuval ───────────── */

/**
 * Kabın içine DPR'ye duyarlı bir tuval kurar; boyut değişince `ciz()` yeniden çağrılır.
 * Dönen: { canvas, ctx, get w, get h, ciz() }.
 */
export function tuvalKur(kap, ciz) {
  const canvas = kap.tagName === 'CANVAS' ? kap : kap.appendChild(document.createElement('canvas'));
  const ctx = canvas.getContext('2d');
  const durum = { canvas, ctx, w: 1, h: 1 };
  const boyutla = () => {
    const r = canvas.getBoundingClientRect();
    const dpr = Math.min(2.5, window.devicePixelRatio || 1);
    durum.w = Math.max(1, r.width); durum.h = Math.max(1, r.height);
    canvas.width = Math.round(durum.w * dpr); canvas.height = Math.round(durum.h * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    durum.ciz();
  };
  durum.ciz = () => { ctx.save(); ctx.setTransform(ctx.getTransform()); ctx.clearRect(0, 0, durum.w, durum.h); ciz?.(ctx, durum.w, durum.h); ctx.restore(); };
  new ResizeObserver(boyutla).observe(canvas);
  boyutla();
  return durum;
}

/* ───────────── zaman ───────────── */

/**
 * Animasyon saati: ?t=<sn> sabitler (dışa aktarım, ekran görüntüsü), azaltılmış hareket
 * ve duraklatma saygı görür. ciz(t, dt) her karede; ilk kare eşzamanlı çizilir.
 */
export function zamanlayici(ciz, { q = new URLSearchParams(location.search) } = {}) {
  const sabit = q.has('t') ? Math.max(0, Number(q.get('t')) || 0) : null;
  const azalt = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let t = sabit ?? 0, durdu = sabit !== null || azalt, son = null;
  const kare = (ms) => {
    let dt = 0;
    if (son !== null && !durdu) { dt = Math.min(0.05, (ms - son) / 1000); t += dt; }
    son = ms;
    ciz(t, dt);
    requestAnimationFrame(kare);
  };
  ciz(t, 0);
  requestAnimationFrame(kare);
  return {
    get t() { return t; },
    set t(v) { t = v; },
    get durdu() { return durdu; },
    sabitMi: sabit !== null,
    azaltilmis: azalt,
    durdur() { durdu = true; },
    devam() { if (sabit === null) durdu = false; },
    degistir() { if (durdu) this.devam(); else this.durdur(); return durdu; },
  };
}

/* ───────────── yazı ───────────── */

const ROLLER = {
  etiket: { f: '400 13px', renk: '--mls-murekkep' },
  soluk: { f: '400 13px', renk: '--mls-soluk' },
  mono: { f: '400 12px', aile: 'mono', renk: '--mls-soluk' },
  ust: { f: '500 12px', aile: 'mono', renk: '--mls-soluk', ayrik: 0.14 },
  baslik: { f: '600 20px', renk: '--mls-murekkep' },
  sayi: { f: '500 15px', aile: 'mono', renk: '--mls-murekkep' },
  vurgu: { f: '500 13px', renk: '--mls-vurgu' },
};
/* jetonlar sayfa ömrü boyunca sabit: her çizim çağrısında getComputedStyle yapmamak için önbellek */
const jetonOnbellek = new Map();
const cssDegisken = (ad, yedek = '#ECE7DC') => {
  if (!jetonOnbellek.has(ad)) jetonOnbellek.set(ad, getComputedStyle(document.documentElement).getPropertyValue(ad).trim());
  return jetonOnbellek.get(ad) || yedek;
};
let aileler = null;
const aile = (tur) => {
  if (!aileler) aileler = { yazi: cssDegisken('--mls-yazi', 'system-ui, sans-serif'), mono: cssDegisken('--mls-mono', 'ui-monospace, monospace') };
  return tur === 'mono' ? aileler.mono : aileler.yazi;
};
/* jeton bir kap dışında (ör. deste) çağrılırsa CSS değişkeni yoktur: kabuğun değerlerine düş */
const VARSAYILAN = { zemin: '#0A0C0F', yuzey: '#101318', 'yuzey-2': '#161A20', cizgi: '#222730', 'cizgi-guclu': '#323845', murekkep: '#ECE7DC', soluk: '#9097A4', silik: '#5D6472', vurgu: '#D8B36A', 'veri-1': '#6FA8DC', 'veri-2': '#E08A5B', 'veri-3': '#7CC5A1', 'veri-4': '#B49AE6', 'veri-5': '#E6C86E', 'veri-6': '#D46A78' };
export const jeton = (ad) => { const k = ad.replace(/^--(mls-)?/, ''); return cssDegisken(`--mls-${k}`, VARSAYILAN[k] || '#ECE7DC'); };

/** Tuvale rol tabanlı yazı: rol ∈ etiket|soluk|mono|ust|baslik|sayi|vurgu. */
export function yazi(ctx, metin, x, y, { rol = 'etiket', hiza = 'left', taban = 'alphabetic', renk: r = null, kontur = false, buyuk = false } = {}) {
  const R = ROLLER[rol] || ROLLER.etiket;
  ctx.save();
  ctx.font = `${R.f} ${aile(R.aile)}`;
  ctx.textAlign = hiza; ctx.textBaseline = taban;
  if (R.ayrik && 'letterSpacing' in ctx) ctx.letterSpacing = `${R.ayrik}em`;
  const s = buyuk || rol === 'ust' ? String(metin).toLocaleUpperCase('tr-TR') : String(metin);
  if (kontur) { ctx.lineWidth = 5; ctx.lineJoin = 'round'; ctx.strokeStyle = jeton('zemin'); ctx.strokeText(s, x, y); }
  ctx.fillStyle = r || jeton(R.renk);
  ctx.fillText(s, x, y);
  const gen = ctx.measureText(s).width;
  ctx.restore();
  return gen;
}

/* ───────────── ısı haritası ───────────── */

const ofis = typeof OffscreenCanvas !== 'undefined' ? (w, h) => new OffscreenCanvas(w, h) : (w, h) => Object.assign(document.createElement('canvas'), { width: w, height: h });
const gecici = new Map();
function piksTuval(nx, ny) {
  const k = `${nx}x${ny}`;
  if (!gecici.has(k)) gecici.set(k, ofis(nx, ny));
  return gecici.get(k);
}

/**
 * Değer ızgarasını (ny satır × nx sütun, satır öncelikli) dikdörtgene çizer.
 * yumusak=false → hücreler keskin (ağırlık, piksel); true → çift doğrusal (alan, yüzey).
 */
export function isiHaritasi(ctx, { degerler, nx, ny, x, y, w, h, harita = 'magma', lo = null, hi = null, yumusak = false, alfa = 1 }) {
  if (lo === null || hi === null) {
    let a = Infinity, b = -Infinity;
    for (const v of degerler) { if (v < a) a = v; if (v > b) b = v; }
    lo ??= a; hi ??= b;
  }
  const c = piksTuval(nx, ny);
  const cx = c.getContext('2d');
  cx.putImageData(new ImageData(pikseller(harita, degerler, lo, hi), nx, ny), 0, 0);
  ctx.save();
  ctx.globalAlpha *= alfa;
  ctx.imageSmoothingEnabled = yumusak;
  if (yumusak) ctx.imageSmoothingQuality = 'high';
  ctx.drawImage(c, x, y, w, h);
  ctx.restore();
}

/* ───────────── tensör bloğu ───────────── */

const karis = ([r, g, b], k, hedef = [0, 0, 0]) => [r + (hedef[0] - r) * k, g + (hedef[1] - g) * k, b + (hedef[2] - b) * k];
const css = ([r, g, b], a = 1) => `rgba(${r | 0},${g | 0},${b | 0},${a})`;
const hexRgb = (h) => { const s = h.replace('#', ''); return [parseInt(s.slice(0, 2), 16), parseInt(s.slice(2, 4), 16), parseInt(s.slice(4, 6), 16)]; };

/**
 * Eğik izdüşümlü tensör bloğu.
 *   x, y, w, h : ön yüz (CSS px)          derinlik : arka yüze uzaklık (px)
 *   aci        : derinlik ekseninin yatayla açısı (derece, varsayılan 32)
 *   veri       : { degerler, nx, ny, harita, lo, hi } → ön yüz veridir; yoksa `ton` düz rengi
 *   ton        : '#rrggbb' (veri yoksa yüz rengi)
 *   izgara     : hücre ayraçları (hücre ≥ 7 px ise otomatik)
 *   vurgu      : etkin blok — vurgu tonunda 1.5 px kontur
 *   saydam     : 0–1, solgun (henüz hesaplanmamış) bloklar için
 * Dönen: { on: {x,y,w,h}, arka: {x,y}, ust: [noktalar], sag: [noktalar] } — oklar/etiketler için.
 */
export function tensorBlok(ctx, { x, y, w, h, derinlik = 18, aci = 32, veri = null, ton = '#2A3140', izgara = null, vurgu = false, saydam = 1, yansima = true }) {
  const a = (aci * Math.PI) / 180;
  const dx = Math.cos(a) * derinlik, dy = -Math.sin(a) * derinlik;
  const ustP = [[x, y], [x + w, y], [x + w + dx, y + dy], [x + dx, y + dy]];
  const sagP = [[x + w, y], [x + w + dx, y + dy], [x + w + dx, y + h + dy], [x + w, y + h]];
  ctx.save();
  ctx.globalAlpha *= saydam;

  // zemin gölgesi: bloğun altına yumuşak, kısa
  if (yansima) {
    ctx.save();
    ctx.globalAlpha *= 0.35;
    const g = ctx.createLinearGradient(0, y + h, 0, y + h + 14);
    g.addColorStop(0, 'rgba(0,0,0,0.55)'); g.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = g;
    ctx.beginPath(); ctx.moveTo(x, y + h); ctx.lineTo(x + w, y + h); ctx.lineTo(x + w + dx * 0.6, y + h + 12); ctx.lineTo(x + dx * 0.2, y + h + 12); ctx.closePath(); ctx.fill();
    ctx.restore();
  }

  const yol = (P) => { ctx.beginPath(); ctx.moveTo(P[0][0], P[0][1]); for (let i = 1; i < P.length; i++) ctx.lineTo(P[i][0], P[i][1]); ctx.closePath(); };

  if (veri) {
    const { degerler, nx, ny, harita = 'magma' } = veri;
    let { lo = null, hi = null } = veri;
    if (lo === null || hi === null) { let p = Infinity, q = -Infinity; for (const v of degerler) { if (v < p) p = v; if (v > q) q = v; } lo ??= p; hi ??= q; }
    const hucreR = (i, j) => renk(harita, normalle(harita, degerler[j * nx + i], lo, hi));
    // üst yüz: ilk satırın hücreleri derinlik boyunca uzar, açık ton
    const cw = w / nx, ch = h / ny;
    for (let i = 0; i < nx; i++) {
      const c = karis(hucreR(i, 0), 0.18, [255, 255, 255]);
      ctx.fillStyle = css(c);
      ctx.beginPath();
      ctx.moveTo(x + i * cw, y); ctx.lineTo(x + (i + 1) * cw + 0.4, y); ctx.lineTo(x + (i + 1) * cw + dx + 0.4, y + dy); ctx.lineTo(x + i * cw + dx, y + dy); ctx.closePath(); ctx.fill();
    }
    // yan yüz: son sütun, koyu ton
    for (let j = 0; j < ny; j++) {
      const c = karis(hucreR(nx - 1, j), 0.45);
      ctx.fillStyle = css(c);
      ctx.beginPath();
      ctx.moveTo(x + w, y + j * ch); ctx.lineTo(x + w + dx, y + j * ch + dy); ctx.lineTo(x + w + dx, y + (j + 1) * ch + dy + 0.4); ctx.lineTo(x + w, y + (j + 1) * ch + 0.4); ctx.closePath(); ctx.fill();
    }
    isiHaritasi(ctx, { degerler, nx, ny, x, y, w, h, harita, lo, hi });
    const izg = izgara ?? (cw >= 7 && ch >= 7);
    if (izg) {
      ctx.strokeStyle = 'rgba(10,12,15,0.55)'; ctx.lineWidth = 1;
      ctx.beginPath();
      for (let i = 1; i < nx; i++) { const px = Math.round(x + i * cw) + 0.5; ctx.moveTo(px, y); ctx.lineTo(px, y + h); }
      for (let j = 1; j < ny; j++) { const py = Math.round(y + j * ch) + 0.5; ctx.moveTo(x, py); ctx.lineTo(x + w, py); }
      ctx.stroke();
    }
  } else {
    const t = hexRgb(ton);
    ctx.fillStyle = css(karis(t, 0.16, [255, 255, 255])); yol(ustP); ctx.fill();
    ctx.fillStyle = css(karis(t, 0.42)); yol(sagP); ctx.fill();
    const g = ctx.createLinearGradient(x, y, x, y + h);
    g.addColorStop(0, css(karis(t, 0.05, [255, 255, 255]))); g.addColorStop(1, css(karis(t, 0.12)));
    ctx.fillStyle = g; ctx.fillRect(x, y, w, h);
  }

  // kenarlar: ön yüz kıl çizgisi, üst ön kenarda ince ışık
  ctx.lineJoin = 'round';
  ctx.strokeStyle = 'rgba(255,255,255,0.10)'; ctx.lineWidth = 1;
  yol(ustP); ctx.stroke(); yol(sagP); ctx.stroke();
  ctx.strokeRect(x + 0.5, y + 0.5, w - 1, h - 1);
  ctx.strokeStyle = 'rgba(255,255,255,0.28)';
  ctx.beginPath(); ctx.moveTo(x, y + 0.5); ctx.lineTo(x + w, y + 0.5); ctx.lineTo(x + w + dx, y + dy + 0.5); ctx.stroke();
  if (vurgu) {
    ctx.strokeStyle = jeton('vurgu'); ctx.lineWidth = 1.5;
    ctx.beginPath(); ctx.moveTo(x, y + h); ctx.lineTo(x, y); ctx.lineTo(x + dx, y + dy); ctx.lineTo(x + w + dx, y + dy); ctx.lineTo(x + w + dx, y + h + dy); ctx.lineTo(x + w, y + h); ctx.closePath(); ctx.stroke();
  }
  ctx.restore();
  return { on: { x, y, w, h }, arka: { x: x + dx, y: y + dy }, ust: ustP, sag: sagP, dx, dy };
}

/**
 * Kanal yığını (öznitelik haritaları): arkadan öne çizilen `kanallar.length` blok.
 * aralik: ardışık kanallar arası derinlik ofseti (px). En öndeki kanal en sonda çizilir.
 */
export function tensorYigin(ctx, { x, y, w, h, kanallar, aralik = 10, kalinlik = 3, aci = 32, harita = 'magma', lo = null, hi = null, nx, ny, vurgu = false, saydam = 1 }) {
  const a = (aci * Math.PI) / 180;
  const n = kanallar.length;
  let son = null;
  for (let k = n - 1; k >= 0; k--) {
    const ofs = k * aralik;
    son = tensorBlok(ctx, {
      x: x + Math.cos(a) * ofs, y: y - Math.sin(a) * ofs, w, h, derinlik: kalinlik, aci,
      veri: { degerler: kanallar[k], nx, ny, harita, lo, hi }, vurgu: vurgu && k === 0, saydam: saydam * (k === 0 ? 1 : 0.92), yansima: k === n - 1,
    });
  }
  return { on: { x, y, w, h }, arka: { x: x + Math.cos(a) * (n - 1) * aralik, y: y - Math.sin(a) * (n - 1) * aralik }, son };
}

/** Vektörü dikey hücre sütunu olarak çizer (gizli durum, kod, logit). */
export function vektorSutun(ctx, { x, y, w, h, degerler, harita = 'buzAtes', lo = null, hi = null, derinlik = 8, vurgu = false, saydam = 1 }) {
  return tensorBlok(ctx, { x, y, w, h, derinlik, veri: { degerler, nx: 1, ny: degerler.length, harita, lo, hi }, izgara: h / degerler.length >= 6, vurgu, saydam });
}

/* ───────────── bağlantılar ───────────── */

/** Yumuşak S eğrisi (iki blok arası akış). k: 0–1 akış ilerlemesi (parçacık için). */
export function akisEgrisi(ctx, x0, y0, x1, y1, { renk: r = 'rgba(236,231,220,0.22)', kalinlik = 1.2, kesikli = null } = {}) {
  const mx = (x0 + x1) / 2;
  ctx.save();
  ctx.strokeStyle = r; ctx.lineWidth = kalinlik;
  if (kesikli) ctx.setLineDash(kesikli);
  ctx.beginPath(); ctx.moveTo(x0, y0); ctx.bezierCurveTo(mx, y0, mx, y1, x1, y1); ctx.stroke();
  ctx.restore();
}

/** S eğrisi üzerinde u ∈ [0,1] noktası (akış parçacıkları için). */
export function egriNoktasi(x0, y0, x1, y1, u) {
  const mx = (x0 + x1) / 2, v = 1 - u;
  const x = v * v * v * x0 + 3 * v * v * u * mx + 3 * v * u * u * mx + u * u * u * x1;
  const y = v * v * v * y0 + 3 * v * v * u * y0 + 3 * v * u * u * y1 + u * u * u * y1;
  return [x, y];
}

/** Işıklı akış noktası (veri paketi) — tek parlak çekirdek + yumuşak hale. */
export function akisNoktasi(ctx, x, y, { r = 2.4, renk: c = '#ECE7DC', hale = 7, alfa = 1 } = {}) {
  ctx.save();
  ctx.globalAlpha *= alfa;
  const g = ctx.createRadialGradient(x, y, 0, x, y, hale);
  g.addColorStop(0, c.startsWith('#') ? css(hexRgb(c), 0.45) : c); g.addColorStop(1, 'rgba(0,0,0,0)');
  ctx.fillStyle = g; ctx.beginPath(); ctx.arc(x, y, hale, 0, Math.PI * 2); ctx.fill();
  ctx.fillStyle = c; ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill();
  ctx.restore();
}

/* ───────────── grafik ───────────── */

/**
 * Sade çizgi grafiği alanı: kıl çizgisi eksen, az sayıda işaret, mono etiket.
 * Dönen: { px(x), py(y) } dönüşümleri — üzerine egri() ile çizin.
 */
export function grafikAlani(ctx, { x, y, w, h, xr, yr, xIsaret = 4, yIsaret = 4, xAd = '', yAd = '', bicim = (v) => trSayiKisa(v), izgara = true }) {
  const px = (v) => x + ((v - xr[0]) / (xr[1] - xr[0])) * w;
  const py = (v) => y + h - ((v - yr[0]) / (yr[1] - yr[0])) * h;
  ctx.save();
  ctx.strokeStyle = jeton('cizgi'); ctx.lineWidth = 1;
  if (izgara) {
    ctx.beginPath();
    for (let i = 0; i <= yIsaret; i++) { const yy = Math.round(y + (h * i) / yIsaret) + 0.5; ctx.moveTo(x, yy); ctx.lineTo(x + w, yy); }
    ctx.stroke();
  }
  ctx.strokeStyle = jeton('cizgi-guclu');
  ctx.beginPath(); ctx.moveTo(x + 0.5, y); ctx.lineTo(x + 0.5, y + h + 0.5); ctx.lineTo(x + w, y + h + 0.5); ctx.stroke();
  ctx.restore();
  for (let i = 0; i <= xIsaret; i++) { const v = xr[0] + ((xr[1] - xr[0]) * i) / xIsaret; yazi(ctx, bicim(v), px(v), y + h + 16, { rol: 'mono', hiza: 'center' }); }
  for (let i = 0; i <= yIsaret; i++) { const v = yr[0] + ((yr[1] - yr[0]) * i) / yIsaret; yazi(ctx, bicim(v), x - 8, py(v) + 4, { rol: 'mono', hiza: 'right' }); }
  if (xAd) yazi(ctx, xAd, x + w, y + h + 34, { rol: 'mono', hiza: 'right' });
  if (yAd) yazi(ctx, yAd, x, y - 10, { rol: 'mono' });
  return { px, py };
}

/** Çizgi çizer; dolgu=true ise altını aynı renkte silik doldurur. */
export function egri(ctx, xs, ys, { px, py, renk: r = jeton('veri-1'), kalinlik = 2, dolgu = false, kesikli = null, alfa = 1 }) {
  ctx.save();
  ctx.globalAlpha *= alfa;
  ctx.lineJoin = 'round'; ctx.lineCap = 'round';
  ctx.beginPath();
  for (let i = 0; i < xs.length; i++) { const X = px(xs[i]), Y = py(ys[i]); if (i) ctx.lineTo(X, Y); else ctx.moveTo(X, Y); }
  if (dolgu) {
    ctx.save();
    const taban = py(Math.max(0, Math.min(...ys)) === 0 ? 0 : Math.min(...ys));
    ctx.lineTo(px(xs[xs.length - 1]), taban); ctx.lineTo(px(xs[0]), taban); ctx.closePath();
    const yr = r.startsWith('#') ? hexRgb(r) : [200, 200, 200];
    const g = ctx.createLinearGradient(0, Math.min(...ys.map(py)), 0, taban);
    g.addColorStop(0, css(yr, 0.22)); g.addColorStop(1, css(yr, 0));
    ctx.fillStyle = g; ctx.fill();
    ctx.restore();
    ctx.beginPath();
    for (let i = 0; i < xs.length; i++) { const X = px(xs[i]), Y = py(ys[i]); if (i) ctx.lineTo(X, Y); else ctx.moveTo(X, Y); }
  }
  if (kesikli) ctx.setLineDash(kesikli);
  ctx.strokeStyle = r; ctx.lineWidth = kalinlik; ctx.stroke();
  ctx.restore();
}

/** Kısa sayı biçimi (Türkçe virgül): 0,25 · 12,5 · 1,2e−3. */
export function trSayiKisa(v, basamak = 2) {
  if (!Number.isFinite(v)) return '—';
  const a = Math.abs(v);
  let s;
  if (a !== 0 && (a < 1e-3 || a >= 1e5)) s = v.toExponential(1).replace('e-', 'e−').replace('e+', 'e');
  else if (Number.isInteger(v)) s = String(v);
  else s = (+v.toFixed(basamak)).toString();
  return s.replace('-', '−').replace('.', ',');
}

/** Renk ölçeği lejantını bir <canvas>'a çizer. */
export function olcekCiz(canvas, harita = 'magma') {
  const w = 256;
  canvas.width = w; canvas.height = 1;
  const cx = canvas.getContext('2d');
  const d = new Float64Array(w).map((_, i) => i / (w - 1));
  cx.putImageData(new ImageData(pikseller(harita, d, 0, 1), w, 1), 0, 0);
}

/* ───────────── sahne şeridi ───────────── */

/**
 * Alt şeritte sahne seçicisi kurar (role=tablist, ←/→ ile gezinme, ?sahne= parametresi).
 * sahneler: [{ id, ad }]. degisti(id) seçimde çağrılır. Dönen: { sec(id), get aktif }.
 */
export function sahneSeridi(kap, sahneler, degisti, { q = new URLSearchParams(location.search) } = {}) {
  kap.setAttribute('role', 'tablist');
  kap.innerHTML = '';
  let aktif = sahneler.some((s) => s.id === q.get('sahne')) ? q.get('sahne') : sahneler[0].id;
  const dugmeler = sahneler.map((s, i) => {
    const b = document.createElement('button');
    b.type = 'button'; b.setAttribute('role', 'tab'); b.dataset.sahne = s.id;
    const no = document.createElement('i'); no.textContent = String(i + 1).padStart(2, '0');
    b.append(no, document.createTextNode(s.ad));
    b.addEventListener('click', () => api.sec(s.id));
    kap.appendChild(b);
    return b;
  });
  kap.addEventListener('keydown', (e) => {
    if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return;
    const i = sahneler.findIndex((s) => s.id === aktif);
    const j = (i + (e.key === 'ArrowRight' ? 1 : -1) + sahneler.length) % sahneler.length;
    api.sec(sahneler[j].id); dugmeler[j].focus(); e.preventDefault();
  });
  const api = {
    get aktif() { return aktif; },
    sec(id) {
      aktif = id;
      dugmeler.forEach((b) => { const s = b.dataset.sahne === id; b.setAttribute('aria-selected', String(s)); b.tabIndex = s ? 0 : -1; });
      const u = new URL(location.href); u.searchParams.set('sahne', id); history.replaceState(null, '', u);
      degisti(id);
    },
  };
  api.sec(aktif);
  return api;
}
