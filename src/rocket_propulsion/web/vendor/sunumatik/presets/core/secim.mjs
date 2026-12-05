/* secim.mjs — ortak açılır liste (dropdown) iyileştirmesi.
 *
 * Her tek seçimli <select> (multiple / size>1 hariç) için, işletim sisteminin gri yerel listesi yerine sayfanın
 * paletine uyan özel bir liste açar. Yerel <select> olduğu yerde, görünür ve DOM'da kalır: değer kaynağı odur,
 * etiket ilişkisi, odak, form, ekran okuyucu rolü ve sayfanın kendi `value` / `selectedIndex` / `options`
 * kodu değişmeden çalışır. Kapalı kutu yeniden kurulmaz (yerleşim bozulmaz); yalnız açma davranışı ele alınır:
 *
 *   · fare/dokunma/Enter/Space/ArrowDown/ArrowUp/Alt+ArrowDown/F4 → yerel liste yerine özel liste açılır
 *   · seçim select.selectedIndex'i değiştirir ve kabarcıklanan 'input' + 'change' olaylarını gönderir
 *   · select üstünde aria-haspopup="listbox", aria-expanded, aria-controls, aria-activedescendant
 *   · liste: role=listbox, seçenekler role=option (aria-selected, aria-disabled), optgroup başlıkları, devre dışı seçenekler
 *   · klavye: oklar, Home/End, PageUp/PageDown, yazarak arama, Enter/Space seçer, Esc kapatır (odak select'te kalır), Tab kapatır
 *   · konum: tercihen altta; yer yoksa üste çevrilir; görünüm alanı içinde kalır; en çok 320 px sonra kaydırma
 *   · açılış/kapanış 160/140 ms yalnız opaklık + transform; prefers-reduced-motion'da animasyon yok
 *   · ?export=1, html[data-export="true"] ve baskıda hiçbir şey açılmaz (statik kapalı kutu)
 *   · yan olarak: data-secim="off" ile tek tek vazgeçilir; sonradan eklenen select'ler de kapsanır
 *
 * Node'da yalnız saf işlevler kullanılır (eslesen, gezin, yerlesim, secenekleriOku); DOM'a yalnız tarayıcıda dokunur.
 */

/* ───────────────────────── saf işlevler ───────────────────────── */

/** Karşılaştırma için sadeleştir: küçük harf, aksan işareti yok. */
export const sade = (s) => String(s ?? '').trim().toLocaleLowerCase('en').normalize('NFD').replace(/[̀-ͯ]/g, '');

/** Yazarak arama. items: [{ label, disabled }]; cur: etkin dizin; tampon: o ana kadar yazılanlar.
 *  Aynı harf art arda yazılırsa ( "aaa" ) o harfle başlayanlar arasında döner; yoksa tamponla başlayan ilk seçenek
 *  (tek harfte etkin olandan sonraki, çoklu harfte etkin olandan başlayarak). Bulunamazsa -1. */
export function eslesen(items, cur, tampon) {
  const t = sade(tampon);
  if (!t || !items.length) return -1;
  const n = items.length;
  const hepsiAyni = t.length > 1 && [...t].every((c) => c === t[0]);
  const aranan = hepsiAyni ? t[0] : t;
  const basla = hepsiAyni || t.length === 1 ? cur + 1 : Math.max(cur, 0);
  for (let k = 0; k < n; k++) {
    const i = ((basla + k) % n + n) % n;
    if (!items[i].disabled && sade(items[i].label).startsWith(aranan)) return i;
  }
  return -1;
}

/** Klavye ile etkin dizini taşı. items: [{ disabled }]; devre dışı seçenekler atlanır; uçlarda sarmaz.
 *  tus: ArrowDown | ArrowUp | Home | End | PageDown | PageUp. Taşınamıyorsa cur döner. */
export function gezin(items, cur, tus, sayfa = 8) {
  const n = items.length;
  const acik = (i) => i >= 0 && i < n && !items[i].disabled;
  const ileri = (i) => { for (let k = i; k < n; k++) if (acik(k)) return k; return -1; };
  const geri = (i) => { for (let k = i; k >= 0; k--) if (acik(k)) return k; return -1; };
  let r;
  switch (tus) {
    case 'ArrowDown': r = ileri(cur + 1); break;
    case 'ArrowUp': r = geri(cur - 1); break;
    case 'Home': r = ileri(0); break;
    case 'End': r = geri(n - 1); break;
    case 'PageDown': { const h = Math.min(n - 1, cur + sayfa); r = ileri(h); if (r < 0) r = geri(h); break; }
    case 'PageUp': { const h = Math.max(0, cur - sayfa); r = geri(h); if (r < 0) r = ileri(h); break; }
    default: return cur;
  }
  return r < 0 ? cur : r;
}

/** Liste konumu. anchor: {top,bottom,left,right}; kutu: {w,h} (içeriğin doğal boyu); vw/vh görünüm alanı.
 *  Önce altta açılır; altta yer yoksa ve üstte daha çok yer varsa üste çevrilir. Sonuç görünüm alanında kalır.
 *  → { top, left, width, maxHeight, yukari } */
export function yerlesim({ anchor, kutu, vw, vh, kenar = 8, aralik = 4, enCokYukseklik = 320, enAzGenislik = 0 }) {
  const asagi = vh - anchor.bottom - aralik - kenar;
  const yukariYer = anchor.top - aralik - kenar;
  const istenen = Math.min(kutu.h, enCokYukseklik);
  const yukari = asagi < istenen && yukariYer > asagi;
  const yer = Math.max(0, yukari ? yukariYer : asagi);
  const maxHeight = Math.max(Math.min(enCokYukseklik, yer), Math.min(istenen, 96));
  const yukseklik = Math.min(istenen, maxHeight);
  const aw = anchor.right - anchor.left;
  const width = Math.min(vw - 2 * kenar, Math.max(aw, enAzGenislik, Math.min(kutu.w, 420)));
  const left = Math.round(Math.max(kenar, Math.min(vw - width - kenar, anchor.left)));
  const top = Math.round(yukari ? anchor.top - aralik - yukseklik : anchor.bottom + aralik);
  return { top: Math.max(kenar, Math.min(vh - kenar - yukseklik, top)), left, width: Math.round(width), maxHeight: Math.round(maxHeight), yukari };
}

/** <select> (ya da sahte benzeri) → düz satır listesi: { tur:'group', label } | { tur:'secenek', index, label, disabled, selected }. */
export function secenekleriOku(sel) {
  const satirlar = [];
  const secenek = (o, grupKapali) => satirlar.push({ tur: 'secenek', index: o.index, label: o.label || o.textContent || '', disabled: !!(o.disabled || grupKapali), selected: !!o.selected });
  for (const c of sel.children) {
    if (c.tagName === 'OPTGROUP') {
      satirlar.push({ tur: 'group', label: c.label || '' });
      for (const o of c.children) if (o.tagName === 'OPTION') secenek(o, c.disabled);
    } else if (c.tagName === 'OPTION') secenek(c, false);
  }
  return satirlar;
}

/** Bu select özel listeyle açılmalı mı? */
export function kapsamdaMi(sel) {
  return !!sel && sel.tagName === 'SELECT' && !sel.multiple && !(sel.size > 1) && sel.dataset?.secim !== 'off';
}

/* ───────────────────────── tarayıcı ───────────────────────── */

const CSS = `
.sk-secim { position: fixed; z-index: 2147483200; box-sizing: border-box; margin: 0; padding: 4px; inset: auto;
  overflow-x: hidden; overflow-y: auto; overscroll-behavior: contain; border-radius: 8px; border: 1px solid var(--sk-line);
  background: var(--sk-bg); color: var(--sk-fg); font: var(--sk-font); letter-spacing: normal; text-transform: none; text-align: left;
  box-shadow: 0 1px 2px rgba(0,0,0,.28), 0 12px 32px rgba(0,0,0,.38); scrollbar-width: thin; scrollbar-color: var(--sk-line) transparent;
  opacity: 0; transform: translateY(-4px) scale(.985); transform-origin: top center; transition: opacity 160ms ease, transform 160ms ease; pointer-events: auto; }
.sk-secim.sk-yukari { transform: translateY(4px) scale(.985); transform-origin: bottom center; }
.sk-secim.sk-ac { opacity: 1; transform: none; }
.sk-secim.sk-kapan { opacity: 0; transition-duration: 140ms; }
.sk-secim-s { display: flex; align-items: center; gap: 8px; min-height: 36px; padding: 6px 10px 6px 8px; border-radius: 6px; cursor: pointer;
  line-height: 1.3; user-select: none; -webkit-user-select: none; overflow-wrap: anywhere; }
@media (pointer: coarse) { .sk-secim-s { min-height: 44px; } }
.sk-secim-s[data-aktif] { background: var(--sk-hover); }
.sk-secim-s:active { background: var(--sk-bas); }
.sk-secim-s[aria-selected="true"] { color: var(--sk-vurgu); font-weight: 600; }
.sk-secim-s[aria-disabled="true"] { opacity: .42; cursor: default; }
.sk-secim-s[aria-disabled="true"][data-aktif] { background: transparent; }
.sk-secim-t { flex: none; width: 16px; height: 16px; fill: none; stroke: currentColor; stroke-width: 2; stroke-linecap: round; stroke-linejoin: round; visibility: hidden; }
.sk-secim-s[aria-selected="true"] .sk-secim-t { visibility: visible; }
.sk-secim-y { flex: 1 1 auto; min-width: 0; }
.sk-secim-g { padding: 10px 10px 4px 32px; font-size: .78em; font-weight: 600; letter-spacing: .06em; text-transform: uppercase; color: var(--sk-sessiz); cursor: default; }
.sk-secim-g:first-child { padding-top: 6px; }
@media (prefers-reduced-motion: reduce) { .sk-secim, .sk-secim.sk-kapan { transition: none; transform: none; } }
@media print { .sk-secim { display: none !important; } }
select[data-secim] { cursor: pointer; transition: border-color 140ms ease, box-shadow 140ms ease; }
select[data-secim]:disabled { cursor: not-allowed; }
select[data-secim]:not(:disabled):hover { border-color: var(--sk-kutu-vurgu, currentColor); }
select[data-secim][aria-expanded="true"] { border-color: var(--sk-kutu-vurgu, currentColor); box-shadow: 0 0 0 3px color-mix(in srgb, var(--sk-kutu-vurgu, currentColor) 22%, transparent); }
select[data-secim]:focus-visible { outline: 2px solid var(--sk-kutu-vurgu, currentColor); outline-offset: 2px; }
`;

const TIK = '<svg class="sk-secim-t" viewBox="0 0 16 16" aria-hidden="true"><path d="M3.2 8.4l3.2 3.1 6.4-6.8"/></svg>';
const AYRILAN = 'secim.mjs';

function tarayici() {
  if (window.__secim) return window.__secim;

  const durum = { sel: null, panel: null, satirlar: [], optler: [], aktif: -1, tampon: '', tamponZaman: 0, kapatZaman: 0, gozlem: null, sayac: 0, yedek: false };
  const disaAktarim = () => {
    const q = new URLSearchParams(location.search);
    return q.get('export') === '1' || document.documentElement.dataset.export === 'true';
  };
  const azalt = () => typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
  const desteklenir = typeof HTMLElement !== 'undefined' && 'popover' in HTMLElement.prototype;

  const stil = document.createElement('style');
  stil.id = 'sk-secim-css'; stil.textContent = CSS;
  (document.head || document.documentElement).appendChild(stil);

  /* ── renkler: select'in kendi hesaplanmış stilinden ── */
  const rgb = (s) => { const m = /rgba?\(\s*([\d.]+)[ ,]+([\d.]+)[ ,]+([\d.]+)(?:[ ,/]+([\d.%]+))?/.exec(s || ''); return m ? { r: +m[1], g: +m[2], b: +m[3], a: m[4] === undefined ? 1 : (m[4].endsWith('%') ? parseFloat(m[4]) / 100 : +m[4]) } : null; };
  const parlak = (c) => (0.2126 * c.r + 0.7152 * c.g + 0.0722 * c.b) / 255;
  function zeminRengi(el) {
    for (let e = el; e && e.nodeType === 1; e = e.parentElement) {
      const c = rgb(getComputedStyle(e).backgroundColor);
      if (c && c.a > 0.85) return c;
    }
    const metin = rgb(getComputedStyle(el).color);
    return metin && parlak(metin) < 0.5 ? { r: 250, g: 251, b: 253 } : { r: 14, g: 17, b: 24 };
  }
  function boya(sel, panel) {
    /* saydam yerleşim select'i (opacity 0, başka bir başlığın üstüne bindirilmiş): görünen kutu atasıdır, renkleri ondan al */
    const ref = parseFloat(getComputedStyle(sel).opacity) < 0.1 && sel.parentElement ? sel.parentElement : sel;
    const cs = getComputedStyle(ref), zemin = zeminRengi(ref);
    let yazi = rgb(cs.color);
    if (!yazi || Math.abs(parlak(yazi) - parlak(zemin)) < 0.3) yazi = parlak(zemin) < 0.5 ? { r: 232, g: 236, b: 243 } : { r: 18, g: 22, b: 30 };
    const koyu = parlak(zemin) < 0.5;
    const karis = (a, b, k) => `rgb(${Math.round(a.r * (1 - k) + b.r * k)}, ${Math.round(a.g * (1 - k) + b.g * k)}, ${Math.round(a.b * (1 - k) + b.b * k)})`;
    const s = panel.style;
    let vurgu = ''; for (const ad of ['--color-accent', '--accent', '--vurgu', '--altin']) { vurgu = cs.getPropertyValue(ad).trim(); if (vurgu) break; }
    if (!vurgu) vurgu = koyu ? '#d6b36a' : '#8a5a00';
    s.setProperty('--sk-bg', karis(zemin, yazi, koyu ? 0.06 : 0.0));
    s.setProperty('--sk-fg', `rgb(${yazi.r}, ${yazi.g}, ${yazi.b})`);
    s.setProperty('--sk-line', karis(zemin, yazi, 0.22));
    s.setProperty('--sk-hover', karis(zemin, yazi, koyu ? 0.15 : 0.08));
    s.setProperty('--sk-bas', karis(zemin, yazi, koyu ? 0.22 : 0.14));
    s.setProperty('--sk-sessiz', karis(zemin, yazi, 0.6));
    s.setProperty('--sk-vurgu', vurgu);
    s.setProperty('--sk-font', `${cs.fontStyle === 'italic' ? 'italic ' : ''}${cs.fontWeight === '700' ? '500' : '400'} ${Math.max(13, parseFloat(cs.fontSize) || 14)}px/1.3 ${cs.fontFamily}`);
    sel.style.setProperty('--sk-kutu-vurgu', vurgu);
  }

  /* ── erişilebilir ad ── */
  function adOf(sel) {
    const lb = sel.getAttribute('aria-labelledby');
    if (lb) { const t = lb.split(/\s+/).map((i) => document.getElementById(i)?.textContent?.trim()).filter(Boolean).join(' '); if (t) return t; }
    const al = sel.getAttribute('aria-label'); if (al) return al;
    const l = sel.labels && sel.labels[0]; if (!l) return '';
    const k = l.cloneNode(true); for (const x of k.querySelectorAll('select, option, script, style')) x.remove();   // sarmalayan <label> seçenek metnini de içerir
    return (k.textContent || '').replace(/\s+/g, ' ').trim();
  }

  /* ── açma / kapama ── */
  const seceneklerDizi = () => durum.satirlar.filter((s) => s.tur === 'secenek');

  function ciz() {
    const p = durum.panel, sel = durum.sel;
    p.textContent = '';
    durum.optler = [];
    durum.satirlar = secenekleriOku(sel);
    const idOn = p.id + '-o';
    for (const s of durum.satirlar) {
      const d = document.createElement('div');
      if (s.tur === 'group') { d.className = 'sk-secim-g'; d.setAttribute('role', 'presentation'); d.textContent = s.label; p.appendChild(d); continue; }
      d.className = 'sk-secim-s'; d.setAttribute('role', 'option'); d.id = `${idOn}${s.index}`;
      d.setAttribute('aria-selected', String(s.selected));
      if (s.disabled) d.setAttribute('aria-disabled', 'true');
      d.innerHTML = TIK; const y = document.createElement('span'); y.className = 'sk-secim-y'; y.textContent = s.label; d.appendChild(y);
      d.dataset.i = String(durum.optler.length);
      durum.optler.push(d);
      p.appendChild(d);
    }
    const seciliSira = seceneklerDizi().findIndex((s) => s.selected);
    etkin(seciliSira >= 0 ? seciliSira : gezin(seceneklerDizi(), -1, 'ArrowDown'), false);
  }

  function etkin(i, kaydir = true) {
    const sel = durum.sel; if (!sel) return;
    const eski = durum.optler[durum.aktif]; if (eski) eski.removeAttribute('data-aktif');
    durum.aktif = i;
    const yeni = durum.optler[i];
    if (!yeni) { sel.removeAttribute('aria-activedescendant'); return; }
    yeni.setAttribute('data-aktif', '');
    sel.setAttribute('aria-activedescendant', yeni.id);
    if (kaydir) gorunur(yeni);
  }
  function gorunur(el) {
    const p = durum.panel, t = el.offsetTop, b = t + el.offsetHeight;
    if (t < p.scrollTop + 4) p.scrollTop = Math.max(0, t - 4);
    else if (b > p.scrollTop + p.clientHeight - 4) p.scrollTop = b - p.clientHeight + 4;
  }
  function ortala(el) { const p = durum.panel; p.scrollTop = Math.max(0, el.offsetTop - (p.clientHeight - el.offsetHeight) / 2); }

  function konumla() {
    const p = durum.panel, sel = durum.sel; if (!p || !sel) return;
    const r = sel.getBoundingClientRect();
    p.style.maxHeight = ''; p.style.width = 'max-content'; p.style.minWidth = '0';
    const kutu = { w: p.scrollWidth + 2, h: p.scrollHeight + 2 };
    const y = yerlesim({ anchor: r, kutu, vw: document.documentElement.clientWidth || innerWidth, vh: innerHeight, enAzGenislik: Math.min(180, r.width) });
    p.style.width = `${y.width}px`; p.style.maxHeight = `${y.maxHeight}px`;
    p.style.top = `${y.top}px`; p.style.left = `${y.left}px`;
    p.classList.toggle('sk-yukari', y.yukari);
  }

  function ac(sel) {
    if (durum.sel === sel) return;
    if (durum.sel) kapat(false, true);
    clearTimeout(durum.kapatZaman);
    const p = document.createElement('div');
    p.className = 'sk-secim'; p.id = `sk-secim-${++durum.sayac}`;
    p.setAttribute('role', 'listbox');
    const ad = adOf(sel); if (ad) p.setAttribute('aria-label', ad);
    if (desteklenir) p.setAttribute('popover', 'manual'); else p.setAttribute('data-sk-yedek', '');
    durum.panel = p; durum.sel = sel; durum.tampon = '';
    boya(sel, p);
    document.body.appendChild(p);
    ciz();
    if (desteklenir) { try { p.showPopover(); } catch { p.setAttribute('data-sk-yedek', ''); } }
    konumla();
    const akt = durum.optler[durum.aktif]; if (akt) ortala(akt);
    sel.setAttribute('aria-expanded', 'true'); sel.setAttribute('aria-controls', p.id);
    if (azalt()) p.classList.add('sk-ac'); else requestAnimationFrame(() => requestAnimationFrame(() => p.classList.add('sk-ac')));
    /* sayfa seçenekleri ya da değeri sonradan değiştirirse liste güncel kalsın */
    durum.gozlem = new MutationObserver(() => { if (durum.sel === sel) { ciz(); konumla(); } });
    durum.gozlem.observe(sel, { childList: true, subtree: true, attributes: true, attributeFilter: ['disabled', 'label', 'selected'] });
    p.addEventListener('mousedown', (e) => e.preventDefault());   // odak select'te kalsın
    p.addEventListener('pointermove', (e) => { const o = e.target.closest('.sk-secim-s'); if (o && o.getAttribute('aria-disabled') !== 'true' && +o.dataset.i !== durum.aktif) etkin(+o.dataset.i, false); });
    p.addEventListener('click', (e) => { const o = e.target.closest('.sk-secim-s'); if (!o || o.getAttribute('aria-disabled') === 'true') return; e.stopPropagation(); sec(+o.dataset.i); });
  }

  function kapat(odak = false, hemen = false) {
    const p = durum.panel, sel = durum.sel; if (!p) return;
    durum.gozlem?.disconnect(); durum.gozlem = null;
    durum.panel = null; durum.sel = null; durum.aktif = -1; durum.tampon = '';
    if (sel) { sel.setAttribute('aria-expanded', 'false'); sel.removeAttribute('aria-controls'); sel.removeAttribute('aria-activedescendant'); if (odak) sel.focus({ preventScroll: true }); }
    const bitir = () => { try { if (p.matches(':popover-open')) p.hidePopover(); } catch { /* */ } p.remove(); };
    if (hemen || azalt()) bitir();
    else { p.classList.remove('sk-ac'); p.classList.add('sk-kapan'); durum.kapatZaman = setTimeout(bitir, 150); }
  }

  function sec(i) {
    const sel = durum.sel, satir = seceneklerDizi()[i];
    if (!sel || !satir || satir.disabled) return;
    const degisti = sel.selectedIndex !== satir.index;
    sel.selectedIndex = satir.index;
    kapat(true);
    if (degisti) {
      sel.dispatchEvent(new Event('input', { bubbles: true }));
      sel.dispatchEvent(new Event('change', { bubbles: true }));
    }
  }

  /* ── olaylar (belge düzeyinde, yakalama aşamasında: sonradan eklenen select'ler de kapsanır) ── */
  const hedefSel = (e) => { const t = e.target; return t && t.nodeType === 1 && t.tagName === 'SELECT' && kapsamdaMi(t) && !t.disabled && !disaAktarim() ? t : null; };

  document.addEventListener('mousedown', (e) => {
    const sel = hedefSel(e);
    if (durum.panel && !durum.panel.contains(e.target) && sel !== durum.sel) kapat(false);
    if (!sel || e.button !== 0) return;
    e.preventDefault();                       // yerel listeyi açma
    sel.focus({ preventScroll: true });
    if (durum.sel === sel) kapat(false); else ac(sel);
  }, true);
  document.addEventListener('pointerdown', (e) => { if (durum.panel && !durum.panel.contains(e.target) && e.target !== durum.sel) kapat(false); }, true);
  document.addEventListener('click', (e) => { if (hedefSel(e)) e.preventDefault(); }, true);

  const ACMA = new Set(['Enter', ' ', 'ArrowDown', 'ArrowUp', 'F4']);
  document.addEventListener('keydown', (e) => {
    if (e.ctrlKey || e.metaKey) return;
    const acik = durum.sel && e.target === durum.sel;
    if (!acik) {
      const sel = hedefSel(e);
      if (!sel || e.altKey && e.key !== 'ArrowDown' && e.key !== 'ArrowUp' || !ACMA.has(e.key)) return;
      e.preventDefault(); e.stopImmediatePropagation(); ac(sel);
      return;
    }
    const oge = seceneklerDizi();
    const durdur = () => { e.preventDefault(); e.stopImmediatePropagation(); };
    switch (e.key) {
      case 'Escape': durdur(); kapat(true); return;
      case 'Tab': kapat(false, true); return;
      case 'Enter': durdur(); sec(durum.aktif); return;
      case 'ArrowDown': case 'ArrowUp': case 'Home': case 'End': case 'PageDown': case 'PageUp': {
        durdur();
        if (e.altKey && e.key !== 'Home') { sec(durum.aktif); return; }
        const sayfa = Math.max(1, Math.floor(durum.panel.clientHeight / (durum.optler[0]?.offsetHeight || 36)) - 1);
        etkin(gezin(oge, durum.aktif, e.key, sayfa)); return;
      }
      case 'F4': durdur(); kapat(true); return;
      case ' ':
        if (!durum.tampon) { durdur(); sec(durum.aktif); return; }
        break;
      default: break;
    }
    if (e.key.length === 1 && !e.altKey) {
      durdur();
      durum.tampon += e.key; clearTimeout(durum.tamponZaman);
      durum.tamponZaman = setTimeout(() => { durum.tampon = ''; }, 700);
      const i = eslesen(oge, durum.aktif, durum.tampon);
      if (i >= 0) etkin(i);
      return;
    }
    /* odaktaki select açıkken sayfanın kısayolları (deste okları, F gibi) araya girmesin */
    if (e.key.startsWith('Arrow')) durdur();
  }, true);

  addEventListener('blur', () => kapat(false, true));
  document.addEventListener('focusout', (e) => { if (durum.sel && e.target === durum.sel) kapat(false); }, true);
  addEventListener('resize', () => kapat(false, true));
  document.addEventListener('scroll', (e) => { if (durum.panel && !durum.panel.contains(e.target)) kapat(false, true); }, true);
  addEventListener('pagehide', () => kapat(false, true));

  /* ── işaretleme: kapsamdaki select'e data-secim + ARIA; sonradan eklenenler de ── */
  function isaretle(kok) {
    const liste = kok.tagName === 'SELECT' ? [kok] : (kok.querySelectorAll ? [...kok.querySelectorAll('select')] : []);
    for (const s of liste) {
      if (s.dataset.secim === 'off' || s.multiple || s.size > 1) continue;
      if (s.dataset.secim !== '1') {
        s.dataset.secim = '1';
        s.setAttribute('aria-haspopup', 'listbox');
        if (!s.hasAttribute('aria-expanded')) s.setAttribute('aria-expanded', 'false');
      }
    }
  }
  isaretle(document.documentElement);
  new MutationObserver((kayitlar) => {
    for (const k of kayitlar) {
      for (const n of k.addedNodes) if (n.nodeType === 1) isaretle(n);
      if (k.type === 'attributes' && k.target.tagName === 'SELECT') isaretle(k.target);
    }
  }).observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ['multiple', 'size'] });

  const api = {
    get acik() { return !!durum.sel; },
    ac: (sel) => { if (kapsamdaMi(sel)) ac(sel); },
    kapat: () => kapat(false, true),
    say: () => {
      const hepsi = [...document.querySelectorAll('select')];
      return { toplam: hepsi.length, kapsamda: hepsi.filter(kapsamdaMi).length, islenmis: hepsi.filter((s) => s.dataset.secim === '1').length };
    },
  };
  window.__secim = api;
  return api;
}

if (typeof document !== 'undefined' && typeof window !== 'undefined') {
  const baslat = () => { try { tarayici(); } catch (err) { console.warn(`${AYRILAN}:`, err); } };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', baslat, { once: true });
  else baslat();
}
