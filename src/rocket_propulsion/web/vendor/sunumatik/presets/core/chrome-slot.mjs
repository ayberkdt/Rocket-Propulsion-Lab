/* chrome-slot.mjs - the one place where the small page-level buttons dock: Labels, About this page, Code.
 *
 * Slot: the first [data-about-slot], else the first <header> in the body, else a fixed top-right corner cluster
 * (.sk-kume) that is translucent and icon-only until hovered, so it never turns into a bar over the scene.
 * Order inside a slot: Labels (10), About (20), Code (30). Modules load in any order; dock() inserts by order.
 * Hidden when exported (html[data-export="true"]) and in print.
 */
const CSS = `
.sk-kume { position: fixed; top: 12px; right: 12px; z-index: 60; width: max-content; display: flex; align-items: center; gap: 8px; pointer-events: none; }
.sk-kume > * { pointer-events: auto; margin-left: 0 !important; }
.sk-kume .pa-btn, .sk-kume .lc-btn, .sk-kume .kd-btn { background: rgba(10, 12, 18, .55); }
.sk-kume .pa-btn__yazi, .sk-kume .lc-btn__yazi { display: none; }
.sk-kume:hover .pa-btn__yazi, .sk-kume:focus-within .pa-btn__yazi, .sk-kume:hover .lc-btn__yazi, .sk-kume:focus-within .lc-btn__yazi { display: inline; }
.sk-kume .pa-btn, .sk-kume .lc-btn { padding: 0 12px; }
.sk-dock-compact .pa-btn__yazi, .sk-dock-compact .lc-btn__yazi { display: none; }
.sk-dock-compact .pa-btn, .sk-dock-compact .lc-btn { padding: 0; width: 44px; justify-content: center; }
@media print { .sk-kume { display: none !important; } }
html[data-export="true"] .sk-kume { display: none !important; }`;

/* ---- corner cluster placement: the first spot (corners, then sliding along the top and bottom edges) where nothing but the
   scene lies under it. Ported from the old code-chip corner picker: topmost element at 15 sample points must be scene
   (canvas, body, an empty container), and no text or control box may touch it. */
function bosMu(el, kume) {
  if (!el || kume.contains(el)) return true;
  if (el.tagName === 'CANVAS' || el === document.body || el === document.documentElement) return true;
  if (el.closest('button, a, input, select, textarea, label, summary, [role=button], [role=slider], [role=tab], [contenteditable]')) return false;
  if (el.tagName === 'svg' || el.closest('svg')) return !el.closest('svg')?.querySelector('text');
  const kendi = [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
  return !kendi && !/^(IMG|VIDEO|PICTURE)$/.test(el.tagName);
}
function engeller(kume) {
  const out = [];
  for (const el of document.body.querySelectorAll('*')) {
    if (el === kume || kume.contains(el) || el.contains(kume)) continue;
    const metinli = [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim());
    if (!metinli && !/^(BUTTON|INPUT|SELECT|TEXTAREA|A|SUMMARY)$/.test(el.tagName)) continue;
    if (el.checkVisibility && !el.checkVisibility({ opacityProperty: true, visibilityProperty: true })) continue;
    for (const r of el.getClientRects()) if (r.width > 1 && r.height > 1) out.push(r);
  }
  return out;
}
const degiyor = (b, x, y, w, h) => b.some((r) => Math.min(x + w + 4, r.right) - Math.max(x - 4, r.left) > 0 && Math.min(y + h + 4, r.bottom) - Math.max(y - 4, r.top) > 0);
function yerSec(kume) {
  const W = innerWidth, H = innerHeight, P = 12, w = kume.offsetWidth || 60, h = kume.offsetHeight || 44;
  const eski = kume.style.visibility; kume.style.visibility = 'hidden';
  const b = engeller(kume);
  const adaylar = [{ x: W - P - w, y: P }, { x: W - P - w, y: H - P - h }, { x: P, y: H - P - h }, { x: P, y: P }];
  for (let x = W - P - w - 32; x > P; x -= 32) adaylar.push({ x, y: P }, { x, y: H - P - h });
  let en = null;
  for (const k of adaylar) {
    let bos = 0, n = 0;
    for (let ix = 0; ix <= 4; ix++) for (let iy = 0; iy <= 2; iy++) {
      n++;
      const ust = document.elementsFromPoint(Math.min(W - 1, Math.max(0, k.x + (w * ix) / 4)), Math.min(H - 1, Math.max(0, k.y + (h * iy) / 2))).find((e) => e !== kume && !kume.contains(e));
      if (bosMu(ust, kume)) bos++;
    }
    k.puan = bos / n;
    if (k.puan >= 1 - 1e-9 && !degiyor(b, k.x, k.y, w, h)) { en = k; break; }
    if (!en || k.puan > en.puan + 1e-9) en = k;
  }
  kume.style.visibility = eski;
  kume.style.left = `${Math.round(en.x)}px`; kume.style.top = `${Math.round(en.y)}px`; kume.style.right = 'auto';
}
function koseKur(kume) {
  const yer = () => yerSec(kume);
  requestAnimationFrame(yer); setTimeout(yer, 1200); setTimeout(yer, 3000);
  addEventListener('resize', yer);
  new ResizeObserver(yer).observe(kume);
  setInterval(() => {
    if (document.hidden || !kume.offsetWidth) return;
    const r = kume.getBoundingClientRect();
    if (degiyor(engeller(kume), r.left, r.top, r.width, r.height)) yer();
  }, 2500);
}

let kume = null;
export function slotBul() {
  const slot = document.querySelector('[data-about-slot]') || document.querySelector('body > header, body > * > header');
  if (slot) return { host: slot, corner: false };
  if (!kume || !kume.isConnected) {
    if (!document.getElementById('sk-kume-css')) { const st = document.createElement('style'); st.id = 'sk-kume-css'; st.textContent = CSS; document.head.append(st); }
    kume = document.querySelector('.sk-kume') || document.createElement('div');
    kume.className = 'sk-kume'; kume.setAttribute('role', 'group'); kume.setAttribute('aria-label', 'Page tools');
    if (!kume.isConnected) { document.body.append(kume); koseKur(kume); }
  }
  return { host: kume, corner: true };
}

/* A header that wraps because of the three buttons gets them icon-only (names stay in aria-label and title). Measured, not
   guessed: if the text version makes the host taller than the compact one, compact wins. */
const fitted = new WeakSet();
function fit(host) {
  if (host.classList.contains('sk-kume') || !host.isConnected) return;
  host.classList.remove('sk-dock-compact');
  const tall = host.offsetHeight;
  host.classList.add('sk-dock-compact');
  if (tall <= host.offsetHeight + 2) host.classList.remove('sk-dock-compact');
}
function watch(host) {
  if (fitted.has(host)) return;
  fitted.add(host);
  const go = () => fit(host);
  addEventListener('resize', go);
  setTimeout(go, 300); setTimeout(go, 1500);
  if (document.fonts?.ready) document.fonts.ready.then(go);
}

/** Re-measure the host of a docked button (call after showing or hiding one). */
export function fitDock(el) { const h = el?.parentElement; if (h) fit(h); }

/** Put `el` into the slot at its place in the order. Returns { host, corner }. */
export function dock(el, order) {
  el.dataset.dockOrder = String(order);
  const r = slotBul();
  if (!document.getElementById('sk-kume-css')) { const st = document.createElement('style'); st.id = 'sk-kume-css'; st.textContent = CSS; document.head.append(st); }
  const sib = [...r.host.children].filter((c) => c !== el && c.dataset?.dockOrder);
  const next = sib.find((c) => Number(c.dataset.dockOrder) > order);
  if (next) r.host.insertBefore(el, next); else r.host.append(el);
  if (!r.corner) { fit(r.host); watch(r.host); }
  return r;
}
