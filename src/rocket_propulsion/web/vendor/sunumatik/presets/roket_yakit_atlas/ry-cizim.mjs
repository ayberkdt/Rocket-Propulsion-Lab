/* ry-cizim.mjs — roket_yakit_* sahnelerinin ortak 2B tuval yardımcıları ve renk sözleşmesi.

   Renk sözleşmesi (bütün roket_yakit_* sayfalarında aynı varlık = aynı renk; datawiz "akademik" temasının koyu
   modu, CVD en kötü ΔE00 ilk 6 renkte ≥ 11 — datawiz.paletler.tema('akademik', koyu=True) olcum):
     LOX/LH₂ mavi #48a7fe · LOX/RP-1 vermilyon #fd9e6f · LOX/CH₄ yeşil #40dbaa · NTO/MMH eflatun #e371b5
     N₂O/HTPB hardal #fec829 · katı ve tek yakıtlılar camgöbeği #55dcfe · bağlam gri #8c919b
   Renk tek ipucu değildir: her eğri ve nokta doğrudan etiketlidir (datawiz Kapı 3, lejant merdiveni).
   Tuval yazısı ≥ 12 px; punto kademesi kabuğunkiyle aynı (12 mono · 13 · 15). */

export const R = {
  zemin: '#0B0D11', murekkep: '#ECE7DC', soluk: '#9097A4', silik: '#5D6472', cizgi: '#323845', izgara: 'rgba(255,255,255,.07)',
  vurgu: '#D8B36A', baglam: '#8c919b',
  k1: '#48a7fe', k2: '#fd9e6f', k3: '#40dbaa', k4: '#e371b5', k5: '#fec829', k6: '#55dcfe',
};
export const YAZI = 'Inter, "Segoe UI", system-ui, sans-serif';
export const MONO = '"JetBrains Mono", Consolas, monospace';
export const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
export const lerp = (a, b, u) => a + (b - a) * u;
export const smooth = (u) => { const x = clamp(u, 0, 1); return x * x * (3 - 2 * x); };
export const sayi = (v, b = 2) => (Number.isFinite(v) ? v.toFixed(b).replace('-', '−').replace('.', ',') : '—');
export const binlik = (v) => (Number.isFinite(v) ? Math.round(v).toLocaleString('tr-TR').replace(/\./g, '\u00a0') : '—');   // bölünmez boşluk: "4 500" satır sonunda ikiye ayrılmasın
export const link = (u, ad) => `<a href="${u}" target="_blank" rel="noopener">${ad ?? u.replace(/^https?:\/\/(www\.)?/, '')}</a>`;
export const bekle = (ms) => new Promise((r) => setTimeout(r, ms));

/** Sahne tuvali: DPR dönüşümü kurulmuş 2B bağlam. */
export function tuval(B) { const c = B.el.duzlem.getContext('2d'); const { w, h, dpr } = B.boyutlar; c.setTransform(dpr, 0, 0, dpr, 0, 0); c.clearRect(0, 0, w, h); return { c, w, h, dpr }; }

/** Sahne alanı: lejantın (açıksa) altından başlayan, alttan `alt` px boşluklu dikdörtgen. */
export function alan(B, { alt = 52, sol = 24, sag = 24, ek = 10 } = {}) {
  const { w, h } = B.boyutlar, r0 = B.el.sahne.getBoundingClientRect();
  let ust = 30;                                         // grafik y adı (K.y − 10) sahne üst kenarında kesilmesin
  const e = B.el.lejant; if (e.childElementCount && !e.hidden) { const r = e.getBoundingClientRect(); if (r.height && r.bottom - r0.top < h * 0.5) ust = Math.max(ust, r.bottom - r0.top + ek); }
  return { x: sol, y: ust, w: Math.max(10, w - sol - sag), h: Math.max(10, h - ust - alt) };
}

/** Faz 0…1: ?t sabit kareyi belirler; azaltılmış hareket / dışa aktarım (t yok) anlamlı bir kare (varsayılan). */
export const faz = (B, t, sure, varsayilan = 0.6) => ((B.azalt || B.disa) && !B.q.has('t') ? varsayilan : (t % sure) / sure);

export function yaz(ctx, metin, x, y, { boy = 13, renk = R.murekkep, hiza = 'left', kalin = 400, mono = false, taban = 'alphabetic', hale = true } = {}) {
  ctx.save(); ctx.font = `${kalin} ${boy}px ${mono ? MONO : YAZI}`; ctx.textAlign = hiza; ctx.textBaseline = taban;
  if (hale) { ctx.lineWidth = 4; ctx.lineJoin = 'round'; ctx.strokeStyle = 'rgba(11,13,17,.92)'; ctx.strokeText(metin, x, y); }
  ctx.fillStyle = renk; ctx.fillText(metin, x, y); const w = ctx.measureText(metin).width; ctx.restore(); return w;
}
export function olc(ctx, metin, { boy = 13, kalin = 400, mono = false } = {}) { ctx.save(); ctx.font = `${kalin} ${boy}px ${mono ? MONO : YAZI}`; const w = ctx.measureText(metin).width; ctx.restore(); return w; }

/** Mat zeminli bilgi kutusu: satırlar [[etiket, değer, renk?]] (mono 12). Dönen: dikdörtgen. */
export function kutu(ctx, satirlar, x, y, { sag = false, gen = null, baslik = null } = {}) {
  ctx.save(); ctx.font = `500 12px ${MONO}`;
  const bw = baslik ? ctx.measureText(baslik).width + 24 : 0;
  const w = gen ?? Math.max(bw, ...satirlar.map(([a, b]) => ctx.measureText(`${a}  ${b}`).width + 24));
  const ust = baslik ? 20 : 0, h = satirlar.length * 18 + 14 + ust;
  const X = sag ? x - w : x;
  ctx.fillStyle = 'rgba(10,12,15,.86)'; ctx.beginPath(); ctx.roundRect(X, y, w, h, 6); ctx.fill();
  if (baslik) { ctx.textBaseline = 'middle'; ctx.textAlign = 'left'; ctx.fillStyle = R.murekkep; ctx.fillText(baslik, X + 12, y + 16); }
  satirlar.forEach(([a, b, renk], i) => {
    ctx.textBaseline = 'middle'; ctx.textAlign = 'left'; ctx.fillStyle = R.soluk; ctx.fillText(a, X + 12, y + 16 + ust + i * 18);
    ctx.textAlign = 'right'; ctx.fillStyle = renk ?? R.murekkep; ctx.fillText(b, X + w - 12, y + 16 + ust + i * 18);
  });
  ctx.restore(); return { x: X, y, w, h };
}

/** Eksenli grafik çerçevesi. K: iç alan; o: {x0,x1,y0,y1,logX,logY,xTik:[[v,ad]],yTik:[[v,ad]],xAd,yAd}. Dönen {X, Y}. */
export function grafik(c, K, o) {
  const lx = (v) => (o.logX ? Math.log10(v) : v), ly = (v) => (o.logY ? Math.log10(v) : v);
  const X = (v) => K.x + (lx(v) - lx(o.x0)) / (lx(o.x1) - lx(o.x0)) * K.w, Y = (v) => K.y + K.h - (ly(v) - ly(o.y0)) / (ly(o.y1) - ly(o.y0)) * K.h;
  c.save(); c.lineWidth = 1; c.strokeStyle = R.izgara;
  for (const [v] of o.yTik ?? []) { const y = Math.round(Y(v)) + .5; c.beginPath(); c.moveTo(K.x, y); c.lineTo(K.x + K.w, y); c.stroke(); }
  if (o.xIzgara) for (const [v] of o.xTik ?? []) { const x = Math.round(X(v)) + .5; c.beginPath(); c.moveTo(x, K.y); c.lineTo(x, K.y + K.h); c.stroke(); }
  c.strokeStyle = R.cizgi; c.beginPath(); c.moveTo(K.x + .5, K.y); c.lineTo(K.x + .5, K.y + K.h + .5); c.lineTo(K.x + K.w, K.y + K.h + .5); c.stroke();
  c.restore();
  for (const [v, ad] of o.yTik ?? []) yaz(c, ad ?? String(v), K.x - 6, Y(v) + 4, { boy: 12, mono: true, renk: R.soluk, hiza: 'right', hale: false });
  for (const [v, ad] of o.xTik ?? []) yaz(c, ad ?? String(v), X(v), K.y + K.h + 16, { boy: 12, mono: true, renk: R.soluk, hiza: 'center', hale: false });
  if (o.xAd) yaz(c, o.xAd, K.x + K.w, K.y + K.h + 32, { boy: 12, mono: true, renk: R.soluk, hiza: 'right', hale: false });
  if (o.yAd) yaz(c, o.yAd, K.x, K.y - 10, { boy: 12, mono: true, renk: o.yRenk ?? R.soluk, kalin: 500, hale: false });
  return { X, Y };
}
/** Düzgün tik listesi (adım h) — Türkçe virgüllü ad. */
export function tikler(a, b, h, bas = null) { const out = []; for (let v = Math.ceil(a / h - 1e-9) * h; v <= b + 1e-9; v += h) out.push([+v.toFixed(6), sayi(v, bas ?? (h < 1 ? (h < 0.1 ? 2 : 1) : 0))]); return out; }

export function egri(c, pts, { renk = R.murekkep, kalin = 2, kesik = null, alfa = 1 } = {}) {
  if (pts.length < 2) return;
  c.save(); c.globalAlpha = alfa; c.strokeStyle = renk; c.lineWidth = kalin; c.lineJoin = 'round'; c.lineCap = 'round'; if (kesik) c.setLineDash(kesik);
  c.beginPath(); c.moveTo(pts[0][0], pts[0][1]); for (let i = 1; i < pts.length; i++) c.lineTo(pts[i][0], pts[i][1]); c.stroke(); c.restore();
}
export function bant(c, ust, alt, renk, alfa = 0.18) {
  if (ust.length < 2) return;
  c.save(); c.globalAlpha = alfa; c.fillStyle = renk; c.beginPath(); c.moveTo(ust[0][0], ust[0][1]);
  for (const p of ust.slice(1)) c.lineTo(p[0], p[1]); for (const p of [...alt].reverse()) c.lineTo(p[0], p[1]); c.closePath(); c.fill(); c.restore();
}
export function nokta(c, x, y, r, renk, { kontur = R.zemin, kenar = 2 } = {}) { c.save(); c.fillStyle = renk; c.strokeStyle = kontur; c.lineWidth = kenar; c.beginPath(); c.arc(x, y, r, 0, 2 * Math.PI); c.fill(); c.stroke(); c.restore(); }
export function imlec(c, x, y0, y1, renk = R.vurgu) { c.save(); c.strokeStyle = renk; c.lineWidth = 1.5; c.globalAlpha = .9; c.beginPath(); c.moveTo(x, y0); c.lineTo(x, y1); c.stroke(); c.restore(); }
export function cubuk(c, x, y, w, h, p, renk, { zemin = 'rgba(255,255,255,.06)' } = {}) {
  c.save(); c.fillStyle = zemin; c.beginPath(); c.roundRect(x, y, w, h, 3); c.fill();
  if (p > 0) { c.fillStyle = renk; c.beginPath(); c.roundRect(x, y, Math.max(2, w * clamp(p, 0, 1)), h, 3); c.fill(); }
  c.restore();
}
/** Doğrudan etiketler: [{x, y, metin, renk}] dikey çakışmayı iterek çözer (sağ kenar etiketleri). */
export function etiketleriDiz(c, liste, { boy = 13, aralik = 16, ymin = -Infinity, ymax = Infinity, kalin = 500 } = {}) {
  const s = [...liste].sort((a, b) => a.y - b.y);
  for (let i = 1; i < s.length; i++) if (s[i].y - s[i - 1].y < aralik) s[i].y = s[i - 1].y + aralik;
  if (s.length && s[s.length - 1].y > ymax) s[s.length - 1].y = ymax;   // hata düzeltmesi: son etiket alt sınırı aşınca son iki etiket üst üste biniyordu
  for (let i = s.length - 2; i >= 0; i--) if (s[i].y > Math.min(ymax, s[i + 1].y - aralik)) s[i].y = Math.min(ymax, s[i + 1].y - aralik);
  for (const e of s) { e.y = clamp(e.y, ymin, ymax); yaz(c, e.metin, e.x, e.y + 4, { boy, renk: e.renk, kalin, hiza: e.hiza ?? 'left' }); }
  return s;
}

/* ───── renk haritası (sıcaklık): koyu → kırmızı → sarı → beyaz (inferno benzeri, tekdüze parlaklık) ───── */
const INFERNO = [[0, 0, 4], [40, 11, 84], [101, 21, 110], [159, 42, 99], [212, 72, 66], [245, 125, 21], [250, 193, 39], [252, 255, 164]];
export function inferno(u) {
  const x = clamp(u, 0, 1) * (INFERNO.length - 1), i = Math.min(INFERNO.length - 2, Math.floor(x)), f = x - i;
  const a = INFERNO[i], b = INFERNO[i + 1];
  return [a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f];
}
export const rgb = (a, al = 1) => `rgba(${a[0] | 0},${a[1] | 0},${a[2] | 0},${al})`;
export const hexRgb = (h) => { const s = h.replace('#', ''); return [parseInt(s.slice(0, 2), 16), parseInt(s.slice(2, 4), 16), parseInt(s.slice(4, 6), 16)]; };

/* ───── panel denetimleri (ml-studyo kabuğu sınıfları; ry.css .ry-grup / .ry-hazir) ───── */
/** Düğme grubu (aria-pressed): secenekler [[deger, ad]]. Dönen: { sec(deger) }. */
export function dugmeGrubu(kap, baslik, secenekler, secili, degisti) {
  const g = document.createElement('div'); g.className = 'ry-grup';
  g.innerHTML = `<span>${baslik}</span><div class="ry-hazir${secenekler.length === 2 ? ' iki' : ''}" role="group" aria-label="${baslik}">${secenekler.map(([v, ad]) => `<button type="button" class="mls-dugme" data-v="${v}" aria-pressed="${String(v) === String(secili)}">${ad}</button>`).join('')}</div>`;
  const api = { sec(v) { for (const b of g.querySelectorAll('button')) b.setAttribute('aria-pressed', String(b.dataset.v === String(v))); } };
  for (const b of g.querySelectorAll('button')) b.addEventListener('click', () => { api.sec(b.dataset.v); degisti(b.dataset.v); });
  kap.append(g); return api;
}
/** Açılır seçim (tek eylem sayılır): secenekler [[deger, ad]]. */
export function secimKutusu(kap, baslik, secenekler, secili, degisti) {
  const l = document.createElement('label');
  l.innerHTML = `<span>${baslik}</span><select>${secenekler.map(([v, ad]) => `<option value="${v}"${String(v) === String(secili) ? ' selected' : ''}>${ad}</option>`).join('')}</select>`;
  l.querySelector('select').addEventListener('change', (e) => degisti(e.target.value));
  kap.append(l); return l.querySelector('select');
}

/** "Güzel" tik adımı (1, 2, 2,5, 5 × 10^k) ile [lo, hi] aralığında yaklaşık n tik. Dönen: { lo, hi, tik: [[v, ad]] }. */
export function guzelTikler(lo, hi, n = 4) {
  const ham = (hi - lo) / Math.max(1, n), us = 10 ** Math.floor(Math.log10(ham));
  const adim = [1, 2, 2.5, 5, 10].map((k) => k * us).find((s) => s >= ham) ?? 10 * us;
  const a = Math.floor(lo / adim) * adim, b = Math.ceil(hi / adim) * adim;
  let bas = 0; while (bas < 4 && Math.abs(adim * 10 ** bas - Math.round(adim * 10 ** bas)) > 1e-9) bas++;   // adımın ondalık basamağı (2,5 → 1)
  const tik = []; for (let v = a; v <= b + adim * 1e-6; v += adim) tik.push([+v.toFixed(6), adim >= 1000 || Math.abs(v) >= 1000 ? binlik(v) : sayi(v, bas)]);
  return { lo: a, hi: b, tik };
}

/* ───── dar ekran (telefon) düzeni — 2026-11 eklendi; var olan dışa aktarımlar değişmedi ───── */
/** Sahne dar mı (tek sütun düzeni gerekir)? */
export const darMi = (B) => B.boyutlar.w < 620;
/** Dar ekranda sahne satırının yüksekliğini (px) sabitler ki alt alta dizilen bloklar okunur kalsın; geniş ekranda
    ve dışa aktarımda kabuğun kendi ızgarası geçerlidir. Sahnenin boyut() kancasından çağrılır. */
export function sahneBoy(B, px) {
  const dar = !B.disa && innerWidth < 620 && px > 0;
  /* core/mobile.css dar ekranda `body > #sahne { height: 62vh !important }` koyar; onu yalnız satır içi !important aşar */
  const st = B.el.sahne.style, hedef = dar ? `${Math.round(px)}px` : '';
  if (st.getPropertyValue('height') !== hedef) { if (hedef) st.setProperty('height', hedef, 'important'); else st.removeProperty('height'); }
}
/** İki blok: geniş ekranda yan yana (oran = sol payı, ara = boşluk), dar ekranda alt alta (darOran = üst payı).
    Dönen [a, b]: { x, y, w, h }. */
export function ikiBlok(K, B, { oran = 0.5, ara = 40, darOran = 0.5, darAra = 40 } = {}) {
  if (darMi(B)) { const h1 = (K.h - darAra) * darOran; return [{ x: K.x, y: K.y, w: K.w, h: h1 }, { x: K.x, y: K.y + h1 + darAra, w: K.w, h: K.h - h1 - darAra }]; }
  const w1 = (K.w - ara) * oran; return [{ x: K.x, y: K.y, w: w1, h: K.h }, { x: K.x + w1 + ara, y: K.y, w: K.w - w1 - ara, h: K.h }];
}
/** Metni en çok `gen` px olacak biçimde sözcük sınırından satırlara böler ve yazar. Dönen: satır sayısı. */
export function yazSar(ctx, metin, x, y, gen, { satir = 16, ...o } = {}) {
  const soz = String(metin).split(' '); const out = []; let s = '';
  for (const k of soz) { const d = s ? `${s} ${k}` : k; if (s && olc(ctx, d, o) > gen) { out.push(s); s = k; } else s = d; }
  if (s) out.push(s);
  out.forEach((t, i) => yaz(ctx, t, x, y + i * satir, o));
  return out.length;
}
/** Zeminli küçük etiket (eğri/çizgi üstüne gelebilecek yazılar için: zemin çizgiyi örter, yazı kesilmez). Dönen: kutu. */
export function etiket(ctx, metin, x, y, { boy = 12, renk = R.murekkep, mono = false, kalin = 500, hiza = 'left', zemin = 'rgba(10,12,15,.92)', dolgu = 5 } = {}) {
  const w = olc(ctx, metin, { boy, kalin, mono }) + 2 * dolgu, h = boy + 8;
  const X = hiza === 'right' ? x - w : hiza === 'center' ? x - w / 2 : x;
  ctx.save(); ctx.fillStyle = zemin; ctx.beginPath(); ctx.roundRect(X, y - h / 2, w, h, 4); ctx.fill(); ctx.restore();
  yaz(ctx, metin, X + dolgu, y + 0.5, { boy, renk, mono, kalin, taban: 'middle', hale: false });
  return { x: X, y: y - h / 2, w, h };
}
