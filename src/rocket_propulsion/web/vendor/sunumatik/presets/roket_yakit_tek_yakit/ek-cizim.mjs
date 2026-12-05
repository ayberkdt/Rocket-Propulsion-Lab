/* ek-cizim.mjs — tek yakıt / hipergolik / nükleer termal sayfalarının ortak yardımcıları (kabuğun üstüne):
   kaydırıcı (URL ile eşlenen), liderli parça etiketleri (çakışmasız satır yerleşimi), kesit çizim ilkelleri.
   Kabuk: ../roket_yakit_atlas/ry-sayfa.mjs + ry-cizim.mjs (salt okunur içe aktarılır). */

import { R, MONO, YAZI, clamp, olc } from '../roket_yakit_atlas/ry-cizim.mjs';

/** URL'deki sayısal parametre (yoksa varsayılan), [min, max] içine kırpılır. */
export function urlSayi(B, anahtar, varsayilan, min = -Infinity, max = Infinity) {
  if (!B.q.has(anahtar)) return varsayilan;
  const v = Number(String(B.q.get(anahtar)).replace(',', '.'));
  return Number.isFinite(v) ? clamp(v, min, max) : varsayilan;
}
export const urlSecim = (B, anahtar, varsayilan, izinli) => (izinli.includes(B.q.get(anahtar)) ? B.q.get(anahtar) : varsayilan);
/** Durumu adres çubuğuna yazar (paylaşılabilir bağlantı; sayfa yeniden yüklenmez). */
export function urlYaz(anahtar, deger) {
  const u = new URL(location.href); u.searchParams.set(anahtar, String(deger)); history.replaceState(null, '', u);
}

/** Kaydırıcı: <label><span><span>ad</span><output>…</output></span><input type=range></label>. Tek eylem sayılır.
 *  o: { anahtar, min, max, adim, deger, bicim(v) → metin, katla }. Dönen: { input, yaz(v) }. */
export function kaydirici(kap, ad, o, degisti) {
  const l = document.createElement('label');
  if (o.katla) l.dataset.katla = '1';
  l.innerHTML = `<span><span>${ad}</span><output></output></span><input type="range" min="${o.min}" max="${o.max}" step="${o.adim}" value="${o.deger}" aria-label="${ad}">`;
  const inp = l.querySelector('input'), out = l.querySelector('output');
  const yaz = (v) => { out.textContent = o.bicim ? o.bicim(v) : String(v); };
  yaz(Number(o.deger));
  inp.addEventListener('input', () => { const v = Number(inp.value); yaz(v); if (o.anahtar) urlYaz(o.anahtar, v); degisti(v); });
  kap.append(l);
  return { input: inp, yaz(v) { inp.value = v; yaz(v); } };
}

/** Liderli parça etiketleri. liste: [{ metin, capa: [x, y], renk? }]; etiketler çizimin üstünde (yon = −1) ya da altında
 *  (yon = +1) satırlara dizilir: kutular birbirine ve başka etiketlerin lider çizgisine binmez. Dönen: kutular (engel). */
export function etiketSirasi(c, liste, { y, yon = -1, x0, x1, satir = 20, boy = 12, maxSatir = 4 } = {}) {
  const s = [...liste].sort((a, b) => a.capa[0] - b.capa[0]);
  const kutular = [];
  const kes = (a, b) => a.x < b.x + b.w + 6 && a.x + a.w + 6 > b.x;
  for (const e of s) {
    const w = olc(c, e.metin, { boy, mono: true, kalin: 500 }) + 10;
    const x = clamp(e.capa[0] - w / 2, x0, Math.max(x0, x1 - w));
    const lx = clamp(e.capa[0], x + 5, x + w - 5);
    let r = 0;
    for (; r < maxSatir - 1; r++) {
      const kutu = { x, w };
      const ayniSatir = kutular.some((k) => k.r === r && kes(kutu, k));
      const yakinKutu = kutular.some((k) => k.r < r && lx > k.x - 5 && lx < k.x + k.w + 5);           // liderim yakın satırdaki kutudan geçer mi
      const uzakLider = kutular.some((k) => k.r > r && k.lx > x - 5 && k.lx < x + w + 5);              // uzak satırın lideri kutumdan geçer mi
      if (!ayniSatir && !yakinKutu && !uzakLider) break;
    }
    kutular.push({ x, w, r, lx, e });
  }
  c.save();
  for (const k of kutular) {
    const yy = y + yon * (k.r * satir);                       // kutunun çizime bakan kenarı
    const ust = yon < 0 ? yy - 16 : yy;
    c.strokeStyle = 'rgba(236,231,220,.55)'; c.lineWidth = 1;
    c.beginPath(); c.moveTo(k.lx, yon < 0 ? yy : yy); c.lineTo(k.e.capa[0], k.e.capa[1]); c.stroke();
    c.fillStyle = k.e.renk ?? R.murekkep; c.beginPath(); c.arc(k.e.capa[0], k.e.capa[1], 2.2, 0, 2 * Math.PI); c.fill();
    c.fillStyle = 'rgba(11,13,17,.9)'; c.fillRect(k.x, ust, k.w, 16);
    c.font = `500 ${boy}px ${MONO}`; c.textAlign = 'left'; c.textBaseline = 'middle'; c.fillStyle = k.e.renk ?? R.murekkep;
    c.fillText(k.e.metin, k.x + 5, ust + 8.5);
    k.kutu = { x: k.x - 2, y: ust - 2, w: k.w + 4, h: 20 };
  }
  c.restore();
  return kutular.map((k) => k.kutu);
}

/** Tarama dolgusu (metal kesit): 45° çizgiler, kırpılmış yol üzerinde. yolFn(c) geçerli yolu kurar. */
export function taraliDolgu(c, yolFn, { zemin = '#2a2f38', cizgi = 'rgba(255,255,255,.10)', aralik = 6, kenar = '#5d6472' } = {}) {
  c.save(); c.beginPath(); yolFn(c); c.fillStyle = zemin; c.fill();
  c.save(); c.clip(); c.strokeStyle = cizgi; c.lineWidth = 1;
  const w = c.canvas.width, h = c.canvas.height; c.beginPath();
  for (let d = -h; d < w + h; d += aralik) { c.moveTo(d, 0); c.lineTo(d + h, h); }
  c.stroke(); c.restore();
  c.beginPath(); yolFn(c); c.strokeStyle = kenar; c.lineWidth = 1.2; c.stroke(); c.restore();
}
export const dikdortgen = (x, y, w, h) => (c) => c.rect(x, y, w, h);
export const cokgen = (pts) => (c) => { c.moveTo(pts[0][0], pts[0][1]); for (const p of pts.slice(1)) c.lineTo(p[0], p[1]); c.closePath(); };

/** Küçük başlık yazısı (sahne içi bölüm adı). */
export function altBaslik(c, metin, x, y, renk = R.soluk) {
  c.save(); c.font = `500 12px ${MONO}`; c.fillStyle = renk; c.textAlign = 'left'; c.textBaseline = 'alphabetic'; c.fillText(metin, x, y); c.restore();
}
/** Sıcaklık renk çubuğu (yatay), uçları etiketli. renkFn(T) → css. */
export function renkCubugu(c, x, y, w, T0, T1, renkFn, ad = 'gaz sıcaklığı (K)', { log = false } = {}) {
  c.save();
  for (let i = 0; i < w; i++) { const u = i / (w - 1), T = log ? T0 * (T1 / T0) ** u : T0 + (T1 - T0) * u; c.fillStyle = renkFn(T); c.fillRect(x + i, y, 1.5, 8); }
  c.font = `400 12px ${MONO}`; c.fillStyle = R.soluk; c.textBaseline = 'alphabetic';
  c.textAlign = 'left'; c.fillText(String(Math.round(T0)), x, y + 22); c.textAlign = 'right'; c.fillText(Math.round(T1).toLocaleString('tr-TR').replace(/\./g, ' '), x + w, y + 22);
  c.textAlign = 'center'; c.fillText(ad, x + w / 2, y - 6); c.restore();
}
export { YAZI };
