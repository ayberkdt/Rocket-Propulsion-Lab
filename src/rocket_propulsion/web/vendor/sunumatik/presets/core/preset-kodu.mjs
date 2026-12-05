/* preset-kodu.mjs — PRESET KODU: bir presetin "renk kodu".
 *
 * Sunum hazırlarken bir sahneyi beğenen kişi (ya da yapay zekâ becerisi) onu
 * TEK SATIRLA çağırabilmeli; "ay sayfasındaki şu görünüm" demek yerine:
 *
 *     sunumatik:moon_advanced?sahne=yuzey&faz=0.42
 *
 * Biçim:  sunumatik:<preset-kimliği>[?<ayar>=<değer>&…]
 *   · preset-kimliği  presets/ altındaki klasör yolu (moon_advanced,
 *                     charts_icons/chart-preset) — catalog.json'daki `id`
 *   · ayarlar         sayfanın o anki URL sorgusu; geçici olanlar (export,
 *                     t, kod, dil) koda girmez
 * Çözüm:  kodCoz(kod) → { id, ayarlar, href: 'presets/<id>/index.html?…' }
 *
 * Sayfada: her preset sayfasında küçük bir "</>" düğmesi (en az 44 px; scripts/apply-preset-kodu.mjs
 * bütün sayfalara bağlar). Düğme sahnenin üstüne binmez: sayfa başlığındaki düğme kümesine (Labels, About,
 * Code; core/chrome-slot.mjs) yanaşır, başlık yoksa sağ üstteki yarı saydam kümeye. Tıklayınca (köşe
 * kümesinde üzerine gelince ya da odaklanınca da) kod, Kopyala, odak ve çatı düğmeleri küçük bir panelde açılır;
 * Esc ya da dışarı tıklama kapatır. Sayfa bir yuva verirse ([data-preset-kodu]) çip eskisi gibi orada satır içi
 * durur. Kapak karesinde (?export=1), bir sunum çerçevesinin içinde (iframe) ve baskıda görünmez.
 *
 * ODAK: çipteki ⛶ düğmesi (ya da F) sayfanın ANA SAHNESİNİ tam ekrana alır: en büyük görünür tuval/svg/görüntünün,
 * üstündeki katmanları (etiket, lejant) da kapsayan en yakın kabı. Başlık, yan panel, ayar ve menüler dışarıda kalır.
 * Tam ekranda küçük bir çubuk: "Yazılar" (sahne üstündeki etiket ve lejantları gizler/gösterir) ve "Çık" (Esc de çıkar).
 * Odak CSS ile kurulur (sahne kabı pencereyi kaplar: çerçeve içinde ve tam ekranın yasak olduğu yerde de çalışır); gerçek tam
 * ekran ayrıca istenir, reddedilirse sessizce geçilir. Kendi tam ekran denetimi olan sayfada F tuşu sayfanındır; düğme yine çalışır.
 *
 * Node'da yalnız biçim/çözüm fonksiyonları kullanılır (DOM yok).
 */

import { catiBul } from './catilar.mjs';   // çatı düğmesi (saf veri; Node'da da yüklenir)
import './secim.mjs';                   // ortak açılır liste: her tek seçimli <select> için özel liste (DOM'a yalnız tarayıcıda dokunur)
import { dock } from './chrome-slot.mjs';   // Labels / About / Code düğme kümesi (DOM'a yalnız çağrılınca dokunur)

export const KOD_ON = 'sunumatik:';
/** Koda girmeyen, yalnız o anki gösterime ait sorgu anahtarları. */
export const GECICI = Object.freeze(['export', 't', 'kod', 'dil', 'lang', 'hazir', 'azalt', 'debug', 'labels', 'labellayout']);

/** id + ayarlar → kod. ayarlar: URLSearchParams | [k, v][] | {k: v} */
export function kodYap(id, ayarlar = []) {
  const q = new URLSearchParams();
  const ciftler = ayarlar instanceof URLSearchParams ? [...ayarlar]
    : Array.isArray(ayarlar) ? ayarlar : Object.entries(ayarlar);
  for (const [k, v] of ciftler) if (!GECICI.includes(k)) q.append(k, String(v));
  const s = q.toString();
  return `${KOD_ON}${id}${s ? '?' + s : ''}`;
}

/** kod → { id, ayarlar, href } | null. Hoşgörülü: baştaki/sondaki boşluk, büyük harf ön ek. */
export function kodCoz(kod) {
  const m = /^\s*sunumatik:\s*([a-z0-9_]+(?:\/[a-z0-9_-]+)?)(?:\?([^\s#]*))?\s*$/i.exec(String(kod || ''));
  if (!m) return null;
  const id = m[1];
  const ayarlar = new URLSearchParams(m[2] || '');
  for (const k of GECICI) ayarlar.delete(k);
  const s = ayarlar.toString();
  return { id, ayarlar: Object.fromEntries(ayarlar), href: `presets/${id}/index.html${s ? '?' + s : ''}` };
}

/** Adres yolundan preset kimliği: …/presets/<id>/index.html → <id> */
export function yoldanKimlik(yol) {
  const m = /\/presets\/(.+?)\/(?:index\.html)?$/.exec(yol || '');
  return m ? m[1] : null;
}

/* ───────────────────────── sayfa çipi ───────────────────────── */
const METIN = {
  tr: { kopyala: 'Kodu kopyala', oldu: 'Kopyalandı', olmadi: 'Kopyalanamadı', etiket: 'Preset kodu', odak: 'Odak: yalnız sahne, tam ekran (F)', yazilar: 'Yazılar', cik: 'Çık', cati: 'Bu çatının sayfaları' },
  en: { kopyala: 'Copy code', oldu: 'Copied', olmadi: 'Copy failed', etiket: 'Preset code', odak: 'Focus: scene only, full screen (F)', yazilar: 'Labels', cik: 'Exit', cati: 'Pages under this roof' },
};

const CSS = `
.sk-kod { position: fixed; z-index: 2147483000; display: flex; align-items: center; gap: 8px;
  height: 52px; padding: 0 4px 0 12px; border-radius: 10px; box-sizing: border-box;
  background: rgba(10, 12, 18, .92); border: 1px solid #2b303d; color: #dfe3ea;
  font: 12px/1 "Cascadia Mono", "Consolas", ui-monospace, monospace; max-width: min(460px, calc(100vw - 24px)); }
.sk-kod[hidden] { display: none; }
.sk-kod.sk-kod--yuva { position: static; max-width: 100%; margin-top: 16px; }
/* yuvasız çip: düğmenin açtığı panel (konumu düğmeden hesaplanır) */
.sk-kod.sk-kod--pop { z-index: 2147483001; box-shadow: 0 12px 36px rgba(0, 0, 0, .5); }
.kd-btn { flex: none; display: inline-grid; place-items: center; min-width: 44px; min-height: 44px; margin-left: 8px; padding: 0 8px; box-sizing: border-box;
  pointer-events: auto; border: 1px solid var(--color-line, #2a303c); border-radius: 8px; background: transparent; color: var(--color-muted, #9aa2b1);
  font: 600 12px/1 "Cascadia Mono", "Consolas", ui-monospace, monospace; letter-spacing: -.02em; cursor: pointer; }
.kd-btn:hover, .kd-btn[aria-expanded="true"] { color: var(--color-ink, #f1f3f7); border-color: var(--color-muted, #9aa2b1); }
.kd-btn:focus-visible { outline: 2px solid var(--color-accent, #c9a35c); outline-offset: 2px; }
html.sk-odak-acik .kd-btn { display: none !important; }
html[data-export="true"] .kd-btn { display: none; }
.sk-kod code { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; color: #f0e2c4; font: inherit; }
.sk-kod code b { color: #8b93a3; font-weight: 400; }
.sk-kod button { flex: none; height: 44px; padding: 0 14px; border-radius: 7px; cursor: pointer;
  font: 600 12px "Segoe UI", system-ui, sans-serif; color: #f0e2c4;
  background: rgba(201, 163, 92, .16); border: 1px solid #c9a35c; }
.sk-kod button:hover { background: rgba(201, 163, 92, .26); }
.sk-kod button:focus-visible { outline: 2px solid #c9a35c; outline-offset: 2px; }
.sk-kod[data-durum="oldu"] button { color: #9fe0a8; border-color: #5f9e68; background: rgba(95, 158, 104, .16); }
.sk-kod .sk-odak { width: 44px; padding: 0; display: inline-grid; place-items: center; }
.sk-kod .sk-odak svg { width: 16px; height: 16px; fill: none; stroke: currentColor; stroke-width: 1.6; }
.sk-odak-kok { position: fixed !important; inset: 0 !important; z-index: 2147482000 !important; width: 100vw !important; height: 100vh !important;
  max-width: none !important; max-height: none !important; margin: 0 !important; border-radius: 0 !important; background: #07090d; }
html.sk-odak-acik, html.sk-odak-acik body { overflow: hidden !important; }
.sk-odak-cubuk { position: absolute; z-index: 2147483001; right: 16px; top: 16px; display: flex; gap: 8px; padding: 4px;
  border-radius: 10px; background: rgba(10, 12, 18, .88); border: 1px solid #2b303d; }
.sk-odak-cubuk button { min-height: 44px; padding: 0 14px; border-radius: 7px; cursor: pointer; font: 600 13px "Segoe UI", system-ui, sans-serif;
  color: #dfe3ea; background: transparent; border: 1px solid #2b303d; }
.sk-odak-cubuk button[aria-pressed="true"] { border-color: #c9a35c; background: rgba(201, 163, 92, .16); color: #f0e2c4; }
.sk-odak-cubuk button:focus-visible { outline: 2px solid #c9a35c; outline-offset: 2px; }
/* yazılar kapalı: sahne kabındaki her şey gizlenir, görsel (tuval, svg şekli, görüntü) ve odak çubuğu kalır */
.sk-odak-sade * { visibility: hidden !important; }
.sk-odak-sade canvas, .sk-odak-sade svg, .sk-odak-sade svg *, .sk-odak-sade img, .sk-odak-sade video,
.sk-odak-sade .sk-odak-cubuk, .sk-odak-sade .sk-odak-cubuk * { visibility: visible !important; }
.sk-odak-sade svg text, .sk-odak-sade svg foreignObject, .sk-odak-sade canvas.sk-odak-ek { visibility: hidden !important; }
html.sk-odak-acik .sk-kod { display: none !important; }
/* çatı (core/catilar.mjs): çipte "2/5" düğmesi, açılınca çatının sayfaları; yerleşime ve tuvale dokunmaz */
.sk-kod .sk-cati { display: inline-flex; align-items: center; gap: 6px; padding: 0 12px; font-variant-numeric: tabular-nums; }
.sk-kod .sk-cati svg { width: 14px; height: 14px; fill: none; stroke: currentColor; stroke-width: 1.6; }
.sk-cati-liste { position: fixed; z-index: 2147483001; box-sizing: border-box; min-width: 240px; max-width: min(360px, calc(100vw - 24px));
  padding: 8px; border-radius: 10px; background: rgba(10, 12, 18, .96); border: 1px solid #2b303d; color: #dfe3ea;
  font: 13px/1.3 "Segoe UI", system-ui, sans-serif; }
.sk-cati-liste[hidden] { display: none; }
.sk-cati-liste p { margin: 4px 10px 8px; font-size: 12px; font-weight: 600; color: #8b93a3; }
.sk-cati-liste ol { list-style: none; margin: 0; padding: 0; display: grid; gap: 2px; }
.sk-cati-liste a { display: flex; align-items: center; gap: 10px; min-height: 44px; padding: 0 10px; border-radius: 7px; border: 1px solid transparent;
  color: #dfe3ea; text-decoration: none; }
.sk-cati-liste a:hover { background: rgba(201, 163, 92, .12); }
.sk-cati-liste a:focus-visible { outline: 2px solid #c9a35c; outline-offset: 2px; }
.sk-cati-liste a[aria-current="page"] { color: #f0e2c4; background: rgba(201, 163, 92, .16); border-color: #c9a35c; }
.sk-cati-liste a i { flex: none; width: 14px; font: 12px "Cascadia Mono", "Consolas", ui-monospace, monospace; font-style: normal; color: #8b93a3; }
html.sk-odak-acik .sk-cati-liste { display: none !important; }
@media print { .sk-kod, .kd-btn, .sk-odak-cubuk, .sk-cati-liste { display: none !important; } }
`;

/* ───────────────────────── odak (yalnız sahne, tam ekran) ───────────────────────── */
const alanOf = (el) => { const r = el.getBoundingClientRect(); return Math.max(0, Math.min(r.right, innerWidth) - Math.max(r.left, 0)) * Math.max(0, Math.min(r.bottom, innerHeight) - Math.max(r.top, 0)); };
/** Ana sahne kabı: en büyük görünür tuval/svg/görüntü; onu ve üstüne binen katmanları kapsayan, alanı görselin
    1,6 katını aşmayan en geniş ata (yan panel ve başlık dışarıda kalsın). Görsel yoksa <main> ya da belge. */
export function sahneKabi(doc = document) {
  const gorseller = [...doc.querySelectorAll('canvas, svg, img, video')].filter((e) => !e.closest('.sk-kod, .sk-odak-cubuk') && !(e.tagName === 'svg' && e.closest('button, a')) && alanOf(e) > 40000);
  if (!gorseller.length) return doc.querySelector('main') || doc.documentElement;
  const ana = gorseller.reduce((a, b) => (alanOf(b) > alanOf(a) ? b : a)), A = alanOf(ana);
  let kap = ana.parentElement;
  for (let a = kap; a && a !== doc.body && a !== doc.documentElement; a = a.parentElement) { if (alanOf(a) <= A * 1.6) kap = a; else break; }
  return kap === doc.body ? ana : kap;
}
function odakKur(M, dugme) {
  let kok = null, cubuk = null;
  const boyutla = () => requestAnimationFrame(() => dispatchEvent(new Event('resize')));   // pencere boyunu dinleyen sayfalar için
  const ac = () => {
    kok = sahneKabi(); if (!kok || kok === document.documentElement) { kok = null; return; }
    kok.classList.add('sk-odak-kok'); document.documentElement.classList.add('sk-odak-acik');
    cubuk = document.createElement('div'); cubuk.className = 'sk-odak-cubuk'; cubuk.setAttribute('role', 'group'); cubuk.setAttribute('aria-label', M.odak);
    const yazi = document.createElement('button'); yazi.type = 'button'; yazi.textContent = M.yazilar; yazi.setAttribute('aria-pressed', 'true');
    const cik = document.createElement('button'); cik.type = 'button'; cik.textContent = M.cik;
    /* yazı tuvali: ana görselin (en büyük tuval) üstünü ≥ %80 kaplayan öteki tuvaller (2B etiket çizimi) ve ondan çok küçük tuvaller (lejant ölçeği) */
    const ana = [...kok.querySelectorAll('canvas')].reduce((a, b) => (!a || alanOf(b) > alanOf(a) ? b : a), null);
    if (ana) { const A = ana.getBoundingClientRect(); for (const c of kok.querySelectorAll('canvas')) { if (c === ana) continue; const r = c.getBoundingClientRect();
      const k = Math.max(0, Math.min(r.right, A.right) - Math.max(r.left, A.left)) * Math.max(0, Math.min(r.bottom, A.bottom) - Math.max(r.top, A.top)); if (k >= 0.8 * A.width * A.height || r.width * r.height < 0.05 * A.width * A.height) c.classList.add('sk-odak-ek'); } }   // + lejant renk ölçeği gibi küçük tuvaller
    yazi.addEventListener('click', () => { const acik = yazi.getAttribute('aria-pressed') !== 'true'; yazi.setAttribute('aria-pressed', String(acik)); kok.classList.toggle('sk-odak-sade', !acik); });
    cik.addEventListener('click', kapat);
    cubuk.append(yazi, cik); kok.appendChild(cubuk); cik.focus({ preventScroll: true });
    document.documentElement.requestFullscreen?.().catch(() => { /* çerçeve ya da izin yok: CSS odağı yeter */ });
    boyutla();
  };
  const kapat = () => {
    if (!kok) return; kok.classList.remove('sk-odak-kok', 'sk-odak-sade'); for (const c of kok.querySelectorAll('canvas.sk-odak-ek')) c.classList.remove('sk-odak-ek'); document.documentElement.classList.remove('sk-odak-acik'); cubuk?.remove();
    kok = null; cubuk = null; if (document.fullscreenElement) document.exitFullscreen?.().catch(() => {});
    boyutla(); dugme.focus({ preventScroll: true });
  };
  document.addEventListener('fullscreenchange', () => { if (!document.fullscreenElement && kok) kapat(); });
  const degistir = () => (kok ? kapat() : ac());
  dugme.addEventListener('click', degistir);
  /* sayfanın kendi tam ekran denetimi varsa F onundur */
  const sayfaninki = () => document.querySelector('[data-action="fullscreen"], #tamEkran, #tam, #fs, [data-tam-ekran]');
  addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && kok) { e.preventDefault(); kapat(); return; }
    if ((e.key !== 'f' && e.key !== 'F') || e.ctrlKey || e.metaKey || e.altKey || e.defaultPrevented) return;
    if (e.target.closest?.('input, textarea, select, [contenteditable]') || (!kok && sayfaninki())) return;
    e.preventDefault(); degistir();
  });
  window.__odak = { ac, kapat, get acik() { return !!kok; }, sahneKabi };
}

/* Çatı düğmesi: sayfa bir çatıdaysa (core/catilar.mjs) çipe "sıra/toplam" düğmesi ve açılır sayfa listesi ekler.
   Liste düğmenin üstünde ya da altında, ekrana sığan tarafta açılır; Esc, dışarı tıklama ya da seçim kapatır. */
function catiKur(cip, id, dil, M) {
  const c = catiBul(id);
  if (!c) return;
  const sira = c.uyeler.findIndex(([d]) => d === id) + 1, ad = c.ad[dil] || c.ad.en;
  const btn = document.createElement('button'); btn.type = 'button'; btn.className = 'sk-cati';
  btn.setAttribute('aria-haspopup', 'true'); btn.setAttribute('aria-expanded', 'false'); btn.title = `${ad} · ${M.cati}`;
  btn.setAttribute('aria-label', `${ad}: ${sira}/${c.uyeler.length}`);
  btn.innerHTML = `<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2 4h12M2 8h12M2 12h12"/></svg><span>${sira}/${c.uyeler.length}</span>`;
  cip.insertBefore(btn, cip.firstChild?.nextSibling ?? null);
  const dilQ = new URLSearchParams(location.search).get('dil');
  const liste = document.createElement('nav'); liste.className = 'sk-cati-liste'; liste.hidden = true; liste.setAttribute('aria-label', ad);
  const baslik = document.createElement('p'); baslik.textContent = ad;
  const ol = document.createElement('ol');
  c.uyeler.forEach(([d, tr, en], i) => {
    const li = document.createElement('li'), a = document.createElement('a');
    a.href = new URL(`../${d}/index.html${dilQ ? `?dil=${encodeURIComponent(dilQ)}` : ''}`, new URL('.', location.href)).href;
    if (d === id) a.setAttribute('aria-current', 'page');
    const no = document.createElement('i'); no.textContent = String(i + 1);
    a.append(no, document.createTextNode(dil === 'tr' ? tr : en)); li.appendChild(a); ol.appendChild(li);
  });
  liste.append(baslik, ol); document.body.appendChild(liste);
  const kapat = () => { liste.hidden = true; btn.setAttribute('aria-expanded', 'false'); };
  const ac = () => {
    liste.hidden = false; btn.setAttribute('aria-expanded', 'true');
    const r = btn.getBoundingClientRect(), w = liste.offsetWidth, h = liste.offsetHeight;
    const ust = r.top - h - 8 >= 8 && (r.bottom + h + 8 > innerHeight || r.top > innerHeight / 2);
    liste.style.top = `${Math.round(ust ? r.top - h - 8 : Math.min(innerHeight - h - 8, r.bottom + 8))}px`;
    liste.style.left = `${Math.round(Math.max(8, Math.min(innerWidth - w - 8, r.right - w)))}px`;
    (liste.querySelector('[aria-current="page"]') || liste.querySelector('a'))?.focus();
  };
  btn.addEventListener('click', () => (liste.hidden ? ac() : kapat()));
  addEventListener('keydown', (e) => { if (e.key === 'Escape' && !liste.hidden) { kapat(); btn.focus(); } });
  addEventListener('pointerdown', (e) => { if (!liste.hidden && !liste.contains(e.target) && !btn.contains(e.target)) kapat(); });
  addEventListener('resize', kapat);
}

/* Panoya kopyalar; 81631da (2026-10-10) köşe yerleşimini eklerken bu fonksiyonu yanlışlıkla silmişti ve
   "Copy code" düğmesi her sayfada ReferenceError atıyordu. */
async function panoya(metin) {
  try { await navigator.clipboard.writeText(metin); return true; } catch { /* izin yok ya da güvensiz köken */ }
  try {
    const t = document.createElement('textarea');
    t.value = metin; t.setAttribute('readonly', ''); t.style.cssText = 'position:fixed;left:-9999px;top:0';
    document.body.appendChild(t); t.select();
    const ok = document.execCommand('copy'); t.remove(); return ok;
  } catch { return false; }
}

export function cipKur({ host = document.body } = {}) {
  const q = new URLSearchParams(location.search);
  const disa = q.get('export') === '1' || document.documentElement.dataset.export === 'true';
  const cerceve = (() => { try { return window.self !== window.top; } catch { return true; } })();
  if (disa || (cerceve && q.get('kod') !== '1')) return null;
  const id = yoldanKimlik(location.pathname);
  if (!id) return null;
  const dil = (document.documentElement.lang || 'en').startsWith('tr') ? 'tr' : 'en';
  const M = METIN[dil];

  const stil = document.createElement('style'); stil.textContent = CSS; document.head.appendChild(stil);
  const cip = document.createElement('div');
  cip.className = 'sk-kod'; cip.setAttribute('role', 'group'); cip.setAttribute('aria-label', M.etiket);
  const kodEl = document.createElement('code');
  const dugme = document.createElement('button'); dugme.type = 'button'; dugme.textContent = M.kopyala;
  const canli = document.createElement('span'); canli.setAttribute('aria-live', 'polite');
  canli.style.cssText = 'position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)';
  const odak = document.createElement('button'); odak.type = 'button'; odak.className = 'sk-odak'; odak.title = M.odak; odak.setAttribute('aria-label', M.odak);
  odak.innerHTML = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2 6V2h4M10 2h4v4M14 10v4h-4M6 14H2v-4"/></svg>';
  cip.append(kodEl, dugme, odak, canli);
  odakKur(M, odak);
  catiKur(cip, id, dil, M);
  /* Sayfa bir YUVA veriyorsa ([data-preset-kodu]) çip oraya satır içi oturur (tam çip, eskisi gibi).
     Yuva yoksa çip sahnenin üstüne konmaz: "</>" düğmesi başlıktaki küçük düğme kümesine (core/chrome-slot.mjs)
     yanaşır, tıklayınca kod paneli açılır. */
  const yuva = document.querySelector('[data-preset-kodu]');
  let toggle = null, kose = false;
  const panelAc = (odakVer) => {
    cip.hidden = false; toggle.setAttribute('aria-expanded', 'true');
    const r = toggle.getBoundingClientRect(), w = cip.offsetWidth, h = cip.offsetHeight;
    const alta = r.bottom + 6 + h <= innerHeight || r.top - h - 6 < 8;
    cip.style.top = `${Math.round(alta ? Math.min(r.bottom + 6, innerHeight - h - 8) : r.top - h - 6)}px`;
    cip.style.left = `${Math.round(Math.max(8, Math.min(innerWidth - w - 8, r.right - w)))}px`;
    if (odakVer) dugme.focus({ preventScroll: true });
  };
  const panelKapat = (odakVer = false) => { if (!toggle || cip.hidden) return; cip.hidden = true; toggle.setAttribute('aria-expanded', 'false'); if (odakVer) toggle.focus({ preventScroll: true }); };
  if (yuva) { cip.classList.add('sk-kod--yuva'); yuva.appendChild(cip); }
  else {
    cip.classList.add('sk-kod--pop'); cip.hidden = true; cip.style.left = '0px'; cip.style.top = '0px';
    document.body.appendChild(cip);
    toggle = document.createElement('button'); toggle.type = 'button'; toggle.className = 'kd-btn'; toggle.textContent = '</>';
    toggle.setAttribute('aria-haspopup', 'true'); toggle.setAttribute('aria-expanded', 'false'); toggle.setAttribute('aria-label', M.etiket); toggle.title = `${M.etiket} · sunumatik:${id}`;
    kose = dock(toggle, 30).corner;
    let sabit = false, kapatZaman = 0;
    toggle.addEventListener('click', () => { if (!cip.hidden && sabit) { sabit = false; panelKapat(true); } else { sabit = true; yaz(); panelAc(false); } });
    /* köşe kümesinde: üzerine gelince / odaklanınca da açılır, ayrılınca kapanır (tıklayıp sabitlenmedikçe) */
    if (kose) {
      const ac = () => { clearTimeout(kapatZaman); if (cip.hidden) { yaz(); panelAc(false); } };
      const kapat = () => { if (sabit) return; clearTimeout(kapatZaman); kapatZaman = setTimeout(() => { if (!cip.matches(':hover') && !toggle.matches(':hover') && !cip.contains(document.activeElement) && document.activeElement !== toggle) panelKapat(); }, 300); };
      for (const el of [toggle, cip]) { el.addEventListener('pointerenter', ac); el.addEventListener('pointerleave', kapat); el.addEventListener('focusin', ac); el.addEventListener('focusout', kapat); }
    }
    addEventListener('keydown', (e) => { if (e.key === 'Escape' && !cip.hidden && !document.documentElement.classList.contains('sk-odak-acik')) { sabit = false; panelKapat(true); } });
    addEventListener('pointerdown', (e) => { if (!cip.hidden && !cip.contains(e.target) && !toggle.contains(e.target) && !e.target.closest?.('.sk-cati-liste')) { sabit = false; panelKapat(); } });
    addEventListener('resize', () => { sabit = false; panelKapat(); });
  }

  /* Kod, sayfanın O ANKİ sorgusundan: sayfa sahne değiştirince history.replaceState
     ile adresi günceller; kopyalama anında yeniden okunur. */
  const guncel = () => kodYap(id, new URLSearchParams(location.search));
  const yaz = () => {
    const k = guncel();
    kodEl.innerHTML = '';
    const on = document.createElement('b'); on.textContent = KOD_ON;
    kodEl.append(on, document.createTextNode(k.slice(KOD_ON.length)));
    kodEl.title = k;
  };
  yaz();
  let zaman = 0;
  dugme.addEventListener('click', async () => {
    yaz();
    const ok = await panoya(guncel());
    cip.dataset.durum = ok ? 'oldu' : 'olmadi';
    dugme.textContent = ok ? `${M.oldu} ✓` : M.olmadi;
    canli.textContent = ok ? `${M.oldu}: ${guncel()}` : M.olmadi;
    clearTimeout(zaman);
    zaman = setTimeout(() => { delete cip.dataset.durum; dugme.textContent = M.kopyala; }, 1600);
  });

  /* katalog adı (başlık ipucu): catalog.json'dan, dil sayfanın dili */
  fetch(new URL('../catalog.json', import.meta.url)).then(r => r.ok ? r.json() : null).then(c => {
    const o = c?.items?.find(x => x.id === id || x.href === `presets/${id}/index.html`);
    if (o?.title) cip.title = `${o.title[dil] || o.title.en || ''} · ${guncel()}`;
  }).catch(() => {});

  addEventListener('popstate', yaz);
  window.__presetKodu = { get kod() { return guncel(); }, cip, toggle, ac: () => toggle && panelAc(false), kapat: () => panelKapat() };
  return cip;
}

/* Sayfaya modül olarak bağlandığında kendiliğinden kurulur. */
if (typeof document !== 'undefined' && typeof location !== 'undefined' && /\/presets\//.test(location.pathname)) {
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => cipKur(), { once: true });
  else cipKur();
}
