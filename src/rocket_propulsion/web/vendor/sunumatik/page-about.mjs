/* page-about.mjs — "About this page" panel shared by scene pages.
 *
 * Sunumatik is a visual / animation library: the scene is the product, the
 * physics behind it is reference. Long explanations (model, assumptions,
 * method, derivations, sources, scope notes) therefore do not sit on the
 * stage. A page marks them with [data-about]; this module moves those nodes,
 * unchanged, into a modal dialog and puts one "About this page" button in the
 * page header.
 *
 *   <section data-about><h3>…</h3><p>…</p></section>
 *   <details data-about><summary>Method and sources</summary>…</details>
 *   <script type="module" src="../core/page-about.mjs"></script>
 *
 * · Nodes are MOVED, not copied: ids, MutationObservers and code that keeps
 *   writing into them (live captions) keep working, and core/dil.js still
 *   translates them. Code that finds them with a CONTAINER-scoped query
 *   (figure.querySelector) loses them — use document/id lookups.
 * · Nodes marked later (built by a module after load, or given the attribute
 *   later) are picked up too: a MutationObserver watches the body.
 * · <details data-about> is shown open; its <summary> becomes the section
 *   heading.
 * · Order in the dialog = order of discovery (document order at load).
 *
 * Button slot (shared with the Labels control and the code chip, see chrome-slot.mjs): the first
 * [data-about-slot], else the first <header> in the body, else the fixed top-right cluster
 * (translucent, icon-only until hovered). Order: Labels, About, Code. Labels follow <html lang>
 * (dil.js sets it to "en" before modules run).
 */

import { dock, fitDock } from './chrome-slot.mjs';

const SEC = '[data-about]';
let kur = null;

function mount() {
  if (kur) return kur;
  const en = (document.documentElement.lang || 'tr').toLowerCase().startsWith('en');
  const T = en
    ? { open: 'About this page', close: 'Close' }
    : { open: 'Bu sayfa hakkında', close: 'Kapat' };

  const css = document.createElement('style');
  css.textContent = `
.pa-btn { flex: none; display: inline-flex; align-items: center; gap: 8px; width: max-content; min-height: 44px; padding: 0 12px; margin-left: 8px;
  pointer-events: auto;
  border: 1px solid var(--color-line, #2a303c); border-radius: 8px; background: transparent; color: var(--color-muted, #9aa2b1);
  font: 600 12px/1 var(--font-body, system-ui, sans-serif); letter-spacing: .02em; cursor: pointer; white-space: nowrap; }
.pa-btn:hover { color: var(--color-ink, #f1f3f7); border-color: var(--color-muted, #9aa2b1); }
.pa-btn:focus-visible, .pa-x:focus-visible { outline: 2px solid var(--color-accent, #c9a35c); outline-offset: 2px; }
.pa-btn svg { width: 16px; height: 16px; fill: none; stroke: currentColor; stroke-width: 1.4; }
.pa-dialog { width: min(640px, calc(100vw - 32px)); max-height: min(80vh, 720px); padding: 0; border: 1px solid var(--color-line, #2a303c);
  border-radius: 12px; background: var(--color-surface, #0b0e14); color: var(--color-ink, #dfe3ea); box-shadow: 0 16px 48px rgba(0,0,0,.5); }
.pa-dialog::backdrop { background: rgba(0,0,0,.55); }
.pa-dialog[open] { display: flex; flex-direction: column; }
.pa-bas { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding: 8px 8px 8px 20px;
  border-bottom: 1px solid var(--color-line, #2a303c); }
.pa-bas h2 { margin: 0; font: 600 15px/1.3 var(--font-display, system-ui, sans-serif); color: var(--color-ink, #f1f3f7); }
.pa-x { display: inline-grid; place-items: center; width: 44px; height: 44px; border: 0; border-radius: 8px; background: transparent;
  color: var(--color-muted, #9aa2b1); font-size: 20px; cursor: pointer; }
.pa-x:hover { background: rgba(255,255,255,.06); color: var(--color-ink, #f1f3f7); }
.pa-govde { overflow-y: auto; padding: 16px 20px 20px; font: 14px/1.6 var(--font-body, system-ui, sans-serif); color: var(--color-ink, #dfe3ea); }
.pa-govde > * + * { margin-top: 16px; }
.pa-govde h2, .pa-govde h3, .pa-govde details[data-about] > summary { display: block; margin: 0 0 4px; padding: 0; list-style: none; cursor: default; pointer-events: none;
  font: 600 14px/1.4 var(--font-display, system-ui, sans-serif); color: var(--color-ink, #f1f3f7); }
.pa-govde details[data-about] > summary { min-height: 0 !important; height: auto !important; }   /* sahnede dokunma hedefi (44 px), pencerede tıklanmaz başlık */
.pa-govde details[data-about] > summary::-webkit-details-marker { display: none; }
.pa-govde details[data-about] > summary::before, .pa-govde details[data-about] > summary::after { content: none !important; }
.pa-govde p { margin: 0; max-width: 62ch; }
.pa-govde p + p { margin-top: 8px; }
.pa-govde [data-about]:not([hidden]), .pa-govde [data-about] p { position: static !important; max-height: none !important; overflow: visible !important;
  -webkit-line-clamp: unset !important; white-space: normal !important; }
.pa-govde [data-about]:not([hidden]):not(details) { display: block !important; }
@media (max-width: 640px) { .pa-btn__yazi { display: none; } .pa-btn { padding: 0; width: 44px; justify-content: center; } }
@media print { .pa-btn { display: none; } }
html[data-export="true"] .pa-btn { display: none; }`;
  document.head.append(css);

  const dialog = document.createElement('dialog');
  dialog.className = 'pa-dialog';
  dialog.setAttribute('aria-labelledby', 'paBaslik');
  dialog.innerHTML = `<div class="pa-bas"><h2 id="paBaslik"></h2><button type="button" class="pa-x" data-pa-kapat><span aria-hidden="true">×</span></button></div><div class="pa-govde"></div>`;
  dialog.querySelector('h2').textContent = T.open;
  dialog.querySelector('.pa-x').setAttribute('aria-label', T.close);
  const govde = dialog.querySelector('.pa-govde');
  document.body.append(dialog);

  const btn = document.createElement('button');
  btn.type = 'button';
  btn.className = 'pa-btn';
  btn.setAttribute('aria-haspopup', 'dialog');
  btn.innerHTML = `<svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6.25"/><path d="M8 7.2v4M8 4.9v.2"/></svg><span class="pa-btn__yazi"></span>`;
  btn.querySelector('.pa-btn__yazi').textContent = T.open;
  btn.setAttribute('aria-label', T.open);
  dock(btn, 20);

  btn.addEventListener('click', () => dialog.showModal());
  dialog.querySelector('[data-pa-kapat]').addEventListener('click', () => dialog.close());
  /* backdrop click closes (the click lands on the <dialog> itself, outside its box) */
  dialog.addEventListener('click', (e) => {
    if (e.target !== dialog) return;
    const r = dialog.getBoundingClientRect();
    if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) dialog.close();
  });
  dialog.addEventListener('close', () => btn.focus());
  kur = { dialog, govde, btn };
  return kur;
}

/* Each moved node leaves a hidden marker where it stood. When the page throws that part of its DOM away
   (a slide / step / tab rebuilt with innerHTML), the marker goes with it and the moved copy is removed
   from the dialog too — moved notes never pile up. */
const yerler = new Map();   // işaret → taşınan düğüm

function tasi(n) {
  const { govde } = mount();
  if (govde.contains(n)) return;
  if (n.tagName === 'DETAILS') {
    n.open = true;
    n.addEventListener('toggle', () => { if (!n.open) n.open = true; });
  }
  const isaret = document.createElement('template');
  isaret.setAttribute('data-about-yer', '');
  n.replaceWith(isaret);
  yerler.set(isaret, n);
  govde.append(n);
}

function temizle() {
  for (const [isaret, n] of yerler) if (!isaret.isConnected) { n.remove(); yerler.delete(isaret); }
  if (kur) { const h = !kur.govde.children.length; if (kur.btn.hidden !== h) { kur.btn.hidden = h; fitDock(kur.btn); } }
}

function topla(kok = document) {
  const bul = kok.matches?.(SEC) ? [kok] : [];
  for (const n of kok.querySelectorAll?.(SEC) ?? []) bul.push(n);
  for (const n of bul) if (!n.closest('.pa-govde')) tasi(n);
}

/** Pages / shells may call this after building their DOM; importing the module is enough otherwise. */
export function aboutTopla(kok) { topla(kok); temizle(); }

topla();
new MutationObserver((kayitlar) => {
  let silindi = false;
  for (const k of kayitlar) {
    if (k.type === 'attributes') { if (k.target.matches(SEC)) topla(k.target); continue; }
    if (k.removedNodes.length) silindi = true;
    for (const n of k.addedNodes) if (n.nodeType === 1 && !n.closest?.('.pa-govde')) topla(n);
  }
  if (silindi && yerler.size) temizle();
}).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['data-about'] });
