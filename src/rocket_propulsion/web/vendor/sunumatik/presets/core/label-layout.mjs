/* label-layout.mjs - shared per-frame placement of PROJECTED labels (DOM labels that follow a 3D point).
 *
 * Before: each page wrote `left/top` from the projected point and let the label sit centred on it, so labels
 * piled onto each other and onto the subject. Now every page hands its labels to one solver:
 *
 *   import { createLabelLayout } from '../core/label-layout.mjs';
 *   const LL = createLabelLayout({ layer: labelLayer });
 *   // each frame, after projecting:  l.x, l.y (px in the layer), l.vis (in front of the camera), l.priority (1 key, 2, 3)
 *   LL.place(labels, w, h, { protect: [{ x0, y0, x1, y1 }] });
 *
 * Order of work (priority 1 first, then input order): try the previous slot (no flicker), then 8 slots around the
 * anchor (NE NW SE SW E W N S at `offset` px); a slot is taken when it clears every label already placed, every
 * protected rectangle (the subject, a safe zone) and the layer edge. No slot: push the label outward along a ring
 * to the nearest free place and draw a thin leader; still nothing: hide it (so the LOWEST priority goes first).
 *
 * Cost: sizes are measured only when a label's text or class changes (one batched layout read), positions are
 * written as translate3d (compositor), leaders only touch attributes that changed. 30 labels solve in < 0.5 ms.
 *
 * The solver (solveLabels) is pure: no DOM, tested by scripts/validate-label-control.mjs.
 *
 * Protocol with label-control.mjs: this module stamps data-label and data-label-priority on each label; the
 * control stamps data-label-off on a label it hides (value "click" for one the user hid by clicking). A label with
 * that attribute takes no space and its leader goes too.
 *
 * ?labellayout=0 switches the solver off (labels sit centred on the anchor as before): used to measure before/after.
 */

export const SLOTS = ['NE', 'NW', 'SE', 'SW', 'E', 'W', 'N', 'S'];
const LEADER_MIN = 18;        // px: a label further than this from its anchor gets a leader
const RING_STEP = 18, RING_DIRS = 16;

function slotBox(s, x, y, w, h, d, o) {
  switch (s) {
    case 0: o[0] = x + d; o[1] = y - d - h; break;          // NE
    case 1: o[0] = x - d - w; o[1] = y - d - h; break;      // NW
    case 2: o[0] = x + d; o[1] = y + d; break;              // SE
    case 3: o[0] = x - d - w; o[1] = y + d; break;          // SW
    case 4: o[0] = x + d; o[1] = y - h / 2; break;          // E
    case 5: o[0] = x - d - w; o[1] = y - h / 2; break;      // W
    case 6: o[0] = x - w / 2; o[1] = y - d - h; break;      // N
    default: o[0] = x - w / 2; o[1] = y + d; break;         // S
  }
}

let _buf = new Float64Array(256);
const _o = [0, 0];
const _order = [];

/** distance from point to the nearest point of a box */
export function distToBox(x, y, bx, by, w, h) {
  const dx = Math.max(bx - x, 0, x - (bx + w)), dy = Math.max(by - y, 0, y - (by + h));
  return Math.hypot(dx, dy);
}

/**
 * Pure solver. items: [{ x, y, w, h, priority, vis, noProtect, slot, pdx, pdy }] (anchor px, label size px).
 * Writes onto each item: shown, bx, by (top-left), slot (0-7, 8 = pushed out), lead (needs a leader), pdx, pdy.
 * opt: { protect: [{x0,y0,x1,y1}], margin = 3, offset = 12, maxPush = 160, edge = 8 }
 * edge: katman kenarına en az uzaklık (px). 2 px'te etiket kenara yapışık okunuyordu (conjunction 'linear 3σ ellipsoid' x = 2).
 */
export function solveLabels(items, W, H, opt = {}) {
  const margin = opt.margin ?? 3, d = opt.offset ?? 12, maxPush = opt.maxPush ?? 160, edge = opt.edge ?? 8;
  const protect = opt.protect || [];
  const n = items.length;
  if (_buf.length < n * 4) _buf = new Float64Array(n * 8);
  let np = 0;
  _order.length = 0;
  for (let i = 0; i < n; i++) {
    const it = items[i];
    it.shown = false; it.lead = false;
    if (it.vis === false || !(it.w > 0) || !(it.h > 0)) continue;
    _order.push(it);
    it._i = i;
  }
  /* priority first, then input order (insertion sort: stable, no allocation, n is small) */
  for (let i = 1; i < _order.length; i++) {
    const v = _order[i]; const pv = v.priority ?? 3; let j = i - 1;
    while (j >= 0 && (_order[j].priority ?? 3) > pv) { _order[j + 1] = _order[j]; j--; }
    _order[j + 1] = v;
  }

  for (let k = 0; k < _order.length; k++) {
    const it = _order[k], w = it.w, h = it.h, x = it.x, y = it.y;
    const free = (bx, by) => {
      if (bx < edge || by < edge || bx + w > W - edge || by + h > H - edge) return false;
      if (x > bx - 2 && x < bx + w + 2 && y > by - 2 && y < by + h + 2) return false;   // never over its own anchor
      if (!it.noProtect) for (let p = 0; p < protect.length; p++) {
        const r = protect[p];
        if (bx < r.x1 && bx + w > r.x0 && by < r.y1 && by + h > r.y0) return false;
      }
      for (let q = 0; q < np; q++) {
        const o = q * 4;
        if (bx < _buf[o + 2] + margin && bx + w + margin > _buf[o] && by < _buf[o + 3] + margin && by + h + margin > _buf[o + 1]) return false;
      }
      return true;
    };
    let got = false, slot = -1, bx = 0, by = 0;
    /* 1) previous compass slot: no flicker between frames */
    const ps = it.slot;
    if (ps >= 0 && ps < 8) { slotBox(ps, x, y, w, h, d, _o); if (free(_o[0], _o[1])) { got = true; slot = ps; bx = _o[0]; by = _o[1]; } }
    /* 2) the eight slots in order */
    for (let s = 0; s < 8 && !got; s++) { slotBox(s, x, y, w, h, d, _o); if (free(_o[0], _o[1])) { got = true; slot = s; bx = _o[0]; by = _o[1]; } }
    /* 3) previous pushed-out spot (relative to the anchor), if it still works */
    if (!got && ps === 8 && it.pdx !== undefined) { const tx = x + it.pdx, ty = y + it.pdy; if (free(tx, ty)) { got = true; slot = 8; bx = tx; by = ty; } }
    /* 4) ring search outward, 16 directions per radius, clamped into the layer */
    if (!got) {
      for (let r = d + RING_STEP; r <= maxPush && !got; r += RING_STEP) {
        for (let a = 0; a < RING_DIRS; a++) {
          const th = -Math.PI / 4 + (a * 2 * Math.PI) / RING_DIRS;   // start NE, go clockwise on screen
          const c = Math.cos(th), s = Math.sin(th);
          let tx = x + c * (r + w / 2) - w / 2, ty = y + s * (r + h / 2) - h / 2;
          tx = Math.min(Math.max(tx, edge), W - w - edge); ty = Math.min(Math.max(ty, edge), H - h - edge);
          if (distToBox(x, y, tx, ty, w, h) > maxPush + 4) continue;
          if (free(tx, ty)) { got = true; slot = 8; bx = tx; by = ty; break; }
        }
      }
    }
    if (!got) { it.slot = -1; continue; }
    const o = np * 4;
    _buf[o] = bx; _buf[o + 1] = by; _buf[o + 2] = bx + w; _buf[o + 3] = by + h; np++;
    it.shown = true; it.bx = bx; it.by = by; it.slot = slot; it.pdx = bx - x; it.pdy = by - y;
    it.lead = distToBox(x, y, bx, by, w, h) > LEADER_MIN;
  }
  return items;
}

/* ---------------------------------------------------------------- DOM side */
const NS = 'http://www.w3.org/2000/svg';
const CSS = `
.lbl-leaders { position: absolute; left: 0; top: 0; width: 100%; height: 100%; overflow: visible; pointer-events: none; }
.lbl-leader { stroke: var(--color-ink, #e9e4d8); stroke-opacity: .4; stroke-width: 1; fill: none; }
.lbl-dot { fill: var(--color-ink, #e9e4d8); fill-opacity: .4; }
[data-label][data-lbl-placed] { left: 0 !important; top: 0 !important; translate: none !important; will-change: transform; }
@media print { .lbl-leaders { display: none; } }
html[data-export="true"] .lbl-leaders { display: none; }`;
let cssIn = false;
const urlOff = typeof location !== 'undefined' && new URLSearchParams(location.search).get('labellayout') === '0';

/**
 * createLabelLayout({ layer, margin, offset, maxPush, leaders })
 * layer: the positioned element the labels live in (leaders are drawn inside it).
 * dots: also mark the anchor of every shown label with a small dot (for labels that NAME a point, such as joints).
 */
export function createLabelLayout({ layer, margin = 3, offset = 12, maxPush = 160, leaders = true, dots = false } = {}) {
  if (!cssIn && typeof document !== 'undefined') { const st = document.createElement('style'); st.textContent = CSS; document.head.append(st); cssIn = true; }
  const sizes = new WeakMap();       // el -> { w, h, key }
  const marks = new WeakMap();       // el -> { line, dot, last }
  const marked = new Set();          // elements that own a leader (to clean up after a page drops its labels)
  let svg = null;
  if (leaders && layer) {
    svg = document.createElementNS(NS, 'svg'); svg.setAttribute('class', 'lbl-leaders'); svg.setAttribute('aria-hidden', 'true'); svg.setAttribute('data-label-leaders', '');
    layer.prepend(svg);          // behind the labels
  }
  const stats = { n: 0, shown: 0, hidden: 0, moved: 0, ms: 0, overlaps: 0 };
  const work = [];
  const need = [];

  function mark(it) {
    let m = marks.get(it.el);
    if (!m) { m = { line: null, dot: null }; marks.set(it.el, m); marked.add(it.el); }
    return m;
  }
  function drawLeader(it, on) {
    if (!svg) return;
    const m = mark(it);
    if (!on) { if (m.line && m.line.style.display !== 'none') m.line.style.display = 'none'; if (m.dot && m.dot.style.display !== 'none') m.dot.style.display = 'none'; return; }
    if (!m.line) { m.line = document.createElementNS(NS, 'line'); m.line.setAttribute('class', 'lbl-leader'); m.dot = document.createElementNS(NS, 'circle'); m.dot.setAttribute('class', 'lbl-dot'); m.dot.setAttribute('r', '2'); svg.append(m.line, m.dot); }
    /* nearest point of the box to the anchor */
    const px = Math.min(Math.max(it.x, it.bx), it.bx + it.w), py = Math.min(Math.max(it.y, it.by), it.by + it.h);
    const key = `${Math.round(it.x)}|${Math.round(it.y)}|${Math.round(px)}|${Math.round(py)}`;
    if (m.last !== key) {
      m.last = key;
      m.line.setAttribute('x1', String(Math.round(it.x))); m.line.setAttribute('y1', String(Math.round(it.y)));
      m.line.setAttribute('x2', String(Math.round(px))); m.line.setAttribute('y2', String(Math.round(py)));
      m.dot.setAttribute('cx', String(Math.round(it.x))); m.dot.setAttribute('cy', String(Math.round(it.y)));
    }
    if (m.line.style.display) { m.line.style.display = ''; m.dot.style.display = ''; }
  }
  /** anchor dot only (no line) */
  function drawDot(it) {
    if (!svg) return;
    const m = mark(it);
    if (!m.line) { m.line = document.createElementNS(NS, 'line'); m.line.setAttribute('class', 'lbl-leader'); m.dot = document.createElementNS(NS, 'circle'); m.dot.setAttribute('class', 'lbl-dot'); m.dot.setAttribute('r', '2'); svg.append(m.line, m.dot); }
    if (m.line.style.display !== 'none') m.line.style.display = 'none';
    m.dot.setAttribute('cx', String(Math.round(it.x))); m.dot.setAttribute('cy', String(Math.round(it.y)));
    if (m.dot.style.display) m.dot.style.display = '';
    m.last = '';
  }
  /** a label the user hid by clicking leaves a tiny dot where it was anchored */
  function drawStub(it) {
    if (!svg) return;
    const m = mark(it);
    if (!m.line) { m.line = document.createElementNS(NS, 'line'); m.line.setAttribute('class', 'lbl-leader'); m.dot = document.createElementNS(NS, 'circle'); m.dot.setAttribute('class', 'lbl-dot'); m.dot.setAttribute('r', '2'); svg.append(m.line, m.dot); }
    if (m.line.style.display !== 'none') m.line.style.display = 'none';
    m.dot.setAttribute('cx', String(Math.round(it.x))); m.dot.setAttribute('cy', String(Math.round(it.y)));
    if (m.dot.style.display) m.dot.style.display = '';
  }

  /**
   * items: the page's label records: { el, x, y, vis, priority }. Fields written back: shown, bx, by, w, h.
   * W, H: layer size in px. opt.protect: rectangles to keep clear.
   */
  function place(items, W, H, opt = {}) {
    const t0 = performance.now();
    if (svg && !svg.isConnected && layer) layer.prepend(svg);   // a page that empties its layer must not lose the leaders
    work.length = 0; need.length = 0;
    /* pass 1 (reads): which labels take part, which need a size */
    const mode = document.documentElement.dataset.labels;
    for (let i = 0; i < items.length; i++) {
      const it = items[i], el = it.el;
      if (!el.hasAttribute('data-label')) el.setAttribute('data-label', '');
      const pr = String(it.priority ?? 3);
      if (el.getAttribute('data-label-priority') !== pr) el.setAttribute('data-label-priority', pr);
      if (it.noProtect === undefined) it.noProtect = (it.priority ?? 3) === 1;   // key labels are never pushed away by the subject
      const off = el.getAttribute('data-label-off');
      const byControl = off !== null || mode === 'off' || (mode === 'key' && (it.priority ?? 3) !== 1 && !el.hasAttribute('data-label-key'));
      const byPage = it.vis === false || (el.style.opacity !== '' && parseFloat(el.style.opacity) < 0.05);
      if (byControl || byPage) {
        /* the control hides through CSS (data-label-off / html[data-labels]); only the page's own hiding writes display */
        it.shown = false; it._off = true;
        if (byControl && off === 'click' && it.vis !== false) drawStub(it); else drawLeader(it, false);
        if (!byControl && el.style.display !== 'none') el.style.display = 'none';
        continue;
      }
      const key = `${el.className}|${el.textContent}`;
      let s = sizes.get(el);
      if (!s) { s = { w: 0, h: 0, key: '' }; sizes.set(el, s); }
      if (s.key !== key || !(s.w > 0)) need.push(it);
      it._s = s; it._key = key;
      work.push(it);
    }
    /* sizes: show everything that needs measuring, THEN read (one layout flush) */
    if (need.length) {
      for (const it of need) { const el = it.el; if (!el.hasAttribute('data-lbl-placed')) { el.setAttribute('data-lbl-placed', ''); } el.style.display = ''; el.style.transform = 'translate3d(0,0,0)'; it._tx = undefined; }
      for (const it of need) { const el = it.el; it._s.w = el.offsetWidth; it._s.h = el.offsetHeight; it._s.key = it._key; el.__lblW = it._s.w; el.__lblH = it._s.h; }
    }
    for (const it of work) { it.w = it._s.w; it.h = it._s.h; }

    if (urlOff) {
      /* baseline: anchor-centred like the old per-page code */
      for (const it of work) {
        const el = it.el; it.shown = true; it.bx = it.x - it.w / 2; it.by = it.y - it.h / 2;
        if (el.hasAttribute('data-lbl-placed')) { el.removeAttribute('data-lbl-placed'); el.style.transform = ''; }
        el.style.display = ''; el.style.left = `${it.x.toFixed(1)}px`; el.style.top = `${it.y.toFixed(1)}px`; drawLeader(it, false);
      }
    } else {
      solveLabels(work, W, H, { protect: opt.protect, margin: opt.margin ?? margin, offset: opt.offset ?? offset, maxPush: opt.maxPush ?? maxPush });
      /* pass 2 (writes) */
      for (const it of work) {
        const el = it.el;
        if (!it.shown) { if (el.style.display !== 'none') el.style.display = 'none'; drawLeader(it, false); continue; }
        if (!el.hasAttribute('data-lbl-placed')) el.setAttribute('data-lbl-placed', '');
        if (el.style.display === 'none') el.style.display = '';
        const tx = Math.round(it.bx), ty = Math.round(it.by);
        if (it._tx !== tx || it._ty !== ty) { it._tx = tx; it._ty = ty; el.style.transform = `translate3d(${tx}px,${ty}px,0)`; }
        if (dots && !it.lead) drawDot(it); else drawLeader(it, it.lead);
      }
    }
    /* stats (cheap): overlaps among shown labels, for the validators and the measurement script */
    let shown = 0, over = 0;
    for (let i = 0; i < work.length; i++) {
      if (!work[i].shown) continue; shown++;
      for (let j = i + 1; j < work.length; j++) {
        const a = work[i], b = work[j];
        if (b.shown && a.bx < b.bx + b.w && a.bx + a.w > b.bx && a.by < b.by + b.h && a.by + a.h > b.by) over++;
      }
    }
    for (const el of marked) if (!el.isConnected) { const m = marks.get(el); m?.line?.remove(); m?.dot?.remove(); marks.delete(el); marked.delete(el); }
    stats.n = work.length; stats.shown = shown; stats.hidden = work.length - shown; stats.overlaps = over;
    stats.ms = performance.now() - t0;
    return stats;
  }
  function destroy() { svg?.remove(); }
  const api = { place, stats, destroy };
  if (typeof window !== 'undefined') (window.__labelLayouts ||= []).push(api);
  return api;
}

/** Screen rectangle of a projected sphere (centre px + radius px), as a protect rect. */
export function discRect(cx, cy, r, pad = 0) { return { x0: cx - r - pad, y0: cy - r - pad, x1: cx + r + pad, y1: cy + r + pad }; }

/**
 * Fill `rect` ({x0,y0,x1,y1}) with the screen box of a sphere of world `radius` at `center` (THREE.Vector3), for a
 * perspective camera, in a layer of w x h px. `tmp` is a scratch THREE.Vector3 (no allocation per frame).
 * Returns rect, or null when the sphere is behind the camera or smaller than 3 px (nothing to protect).
 */
export function fillDiscRect(rect, camera, center, radius, w, h, pad, tmp) {
  tmp.copy(center).project(camera);
  if (tmp.z >= 1) return null;
  const dist = camera.position.distanceTo(center);
  const r = radius * (h / 2) / (Math.tan(camera.fov * Math.PI / 360) * Math.max(dist, 1e-9));
  if (!(r >= 3)) return null;
  const cx = (tmp.x + 1) / 2 * w, cy = (1 - tmp.y) / 2 * h;
  rect.x0 = cx - r - pad; rect.x1 = cx + r + pad; rect.y0 = cy - r - pad; rect.y1 = cy + r + pad;
  return rect;
}

/**
 * declutter(items, { margin }) - for labels that must stay AT their anchor (a name written beside a dot, a mare name on its
 * mare): nothing moves, the lower-priority label of two that overlap is hidden (el.hidden). items: [{ el, priority }].
 * Call it after the page has positioned and un-hidden its labels for the frame. Deterministic: priority, then list order.
 */
export function declutter(items, { margin = 3 } = {}) {
  const live = [];
  for (const it of items) {
    if (it.el.hidden || it.el.hasAttribute('data-label-off')) continue;
    const r = it.el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) continue;
    live.push({ it, r, p: Number(it.priority ?? it.el.getAttribute('data-label-priority') ?? 3) });
  }
  live.sort((a, b) => a.p - b.p);
  const kept = [];
  for (const c of live) {
    const hit = kept.some((k) => c.r.left < k.right + margin && c.r.right + margin > k.left && c.r.top < k.bottom + margin && c.r.bottom + margin > k.top);
    if (hit) c.it.el.hidden = true; else kept.push(c.r);
  }
}

/** Stamp a label element with the shared protocol attributes (priority 1 = key). */
export function tagLabel(el, priority = 2) {
  el.setAttribute('data-label', ''); el.setAttribute('data-label-priority', String(priority));
  return el;
}
/** True while the Labels control (mode or click-to-hide) hides this label: placers skip it, so it reserves no space. */
export const labelOff = (el) => !!el && el.hasAttribute('data-label-off');
