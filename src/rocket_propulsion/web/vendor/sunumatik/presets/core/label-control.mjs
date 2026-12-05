/* label-control.mjs - one "Labels" control for every scene page that draws labels.
 *
 * Labels and annotations can hide the animation they explain. This module gives the viewer three ways to get the
 * scene back, without any edit to the page:
 *
 *   All · Key only · Off          (button "Labels" in the header slot, next to "About this page")
 *   Click a label to hide it      (toggle; hidden labels leave a tiny dot, "Show hidden (n)" brings them back)
 *   L cycles All -> Key -> Off, Shift+L shows the hidden ones again
 *
 * State
 *   html[data-labels="all|key|off"]     URL ?labels=all|key|off  (old ?etiket=0 means off)
 *   html[data-etiket="0"]               kept in step with "off" for the CAD pages' stylesheet
 *   hidden-by-click ids                 sessionStorage "sk-labels:<path>" (per page)
 *   change event                        document 'labelschange' { mode, hidden }
 *   <html data-labels-default="off">    a page whose labels start hidden (still switchable)
 *
 * Which elements are labels (so pages work unedited): [data-label] (preferred) plus the known per-page classes in
 * LABEL_SELECTOR. A page can add data-label-priority="1|2|3" (1 = key) and data-label-id="..." (stable id for
 * click-hide). Key mode = priority 1; with none declared, the 4 largest labels. label-layout.mjs stamps priorities
 * for projected labels.
 *
 * Protocol: this module puts data-label-off ("mode" | "click") on a label it hides; the CSS below hides it, and
 * label-layout / exploded-view skip it (no space, no leader). Not drawn in export frames or print.
 */
import { dock, fitDock } from './chrome-slot.mjs';

export const LABEL_SELECTOR = [
  '[data-label]',
  '[class*="__label"]:not([class*="__labels"])',
  '.xv-label', '.cad-etiket', '.sn-etiket', '.cr-etiket', '.dc-etiket', '.pk-etiket', '.rc-etiket', '.ay-etiket',
  '#etiketler > :not(svg)', '.etiketler > :not(svg)', '[class*="-etiketler"] > :not(svg)',
].join(', ');
const LEADERS = '.xv-leaders, [data-label-leaders]';
export const MODES = ['all', 'key', 'off'];

const T = { label: 'Labels', all: 'All', key: 'Key only', off: 'Off', pick: 'Click a label to hide it', restore: 'Show hidden', hint: 'L cycles modes. Shift+L shows hidden labels.', group: 'Label display' };

const CSS = `
[data-label-off] { display: none !important; }
html[data-labels="off"] :is(${LABEL_SELECTOR}) { display: none !important; }
html[data-labels="key"] :is(${LABEL_SELECTOR}):not([data-label-priority="1"]):not([data-label-key]) { display: none !important; }
html[data-labels="off"] :is(${LEADERS}) { display: none !important; }
html[data-label-pick="1"] :is(${LABEL_SELECTOR}) { pointer-events: auto !important; cursor: pointer; outline: 1px dashed transparent; outline-offset: 2px; }
html[data-label-pick="1"] :is(${LABEL_SELECTOR}):hover { outline-color: var(--color-accent, #c9a35c); }
html[data-label-pick="1"] :is(${LABEL_SELECTOR}):focus-visible { outline: 2px solid var(--color-accent, #c9a35c); }
.lc-btn { flex: none; display: inline-flex; align-items: center; gap: 8px; width: max-content; min-height: 44px; padding: 0 12px; margin-left: 8px;
  pointer-events: auto; border: 1px solid var(--color-line, #2a303c); border-radius: 8px; background: transparent; color: var(--color-muted, #9aa2b1);
  font: 600 12px/1 var(--font-body, system-ui, sans-serif); letter-spacing: .02em; cursor: pointer; white-space: nowrap; }
.lc-btn:hover, .lc-btn[aria-expanded="true"] { color: var(--color-ink, #f1f3f7); border-color: var(--color-muted, #9aa2b1); }
.lc-btn[data-pick="1"] { border-color: var(--color-accent, #c9a35c); color: var(--color-ink, #f1f3f7); }
.lc-btn:focus-visible, .lc-pop button:focus-visible { outline: 2px solid var(--color-accent, #c9a35c); outline-offset: 2px; }
.lc-btn[hidden] { display: none; }
.lc-btn svg { width: 16px; height: 16px; fill: none; stroke: currentColor; stroke-width: 1.4; }
.lc-btn[data-mode="off"] svg { opacity: .55; }
.lc-btn .lc-slash { display: none; }
.lc-btn[data-mode="off"] .lc-slash { display: inline; }
.lc-btn__n { min-width: 16px; padding: 2px 5px; border-radius: 9px; background: rgba(201, 163, 92, .22); color: var(--color-ink, #f1f3f7); font-size: 11px; text-align: center; }
.lc-btn__n[hidden] { display: none; }
.lc-pop { position: fixed; z-index: 2147483001; box-sizing: border-box; width: min(264px, calc(100vw - 16px)); padding: 10px; border-radius: 10px;
  border: 1px solid var(--color-line, #2a303c); background: var(--color-surface, #0b0e14); color: var(--color-ink, #dfe3ea);
  box-shadow: 0 12px 36px rgba(0, 0, 0, .5); font: 12px/1.4 var(--font-body, system-ui, sans-serif); }
.lc-pop[hidden] { display: none; }
.lc-seg { display: grid; grid-template-columns: repeat(3, 1fr); border: 1px solid var(--color-line, #2a303c); border-radius: 8px; overflow: hidden; }
.lc-pop button { box-sizing: border-box; min-height: 44px; padding: 0 10px; border: 0; background: transparent; color: var(--color-muted, #9aa2b1);
  font: 600 12px/1.2 var(--font-body, system-ui, sans-serif); cursor: pointer; }
.lc-seg button + button { border-left: 1px solid var(--color-line, #2a303c); }
.lc-seg button[aria-checked="true"] { background: rgba(201, 163, 92, .18); color: var(--color-ink, #f1f3f7); }
.lc-pop button:hover:not(:disabled) { color: var(--color-ink, #f1f3f7); background: rgba(255, 255, 255, .06); }
.lc-pop button:disabled { opacity: .45; cursor: default; }
.lc-row { display: flex; align-items: center; justify-content: space-between; gap: 10px; width: 100%; margin-top: 6px; text-align: left; border-radius: 8px !important; }
.lc-row i { flex: none; width: 30px; height: 18px; border-radius: 9px; border: 1px solid var(--color-muted, #9aa2b1); position: relative; }
.lc-row i::after { content: ""; position: absolute; top: 2px; left: 2px; width: 12px; height: 12px; border-radius: 50%; background: var(--color-muted, #9aa2b1); }
.lc-row[aria-checked="true"] i { border-color: var(--color-accent, #c9a35c); background: rgba(201, 163, 92, .25); }
.lc-row[aria-checked="true"] i::after { left: 14px; background: var(--color-accent, #c9a35c); }
.lc-hint { margin: 8px 2px 0; font-size: 11px; color: var(--color-muted, #9aa2b1); }
.lc-live { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
@media (max-width: 640px) { .lc-btn__yazi { display: none; } .lc-btn { padding: 0; width: 44px; justify-content: center; } .lc-btn__n { position: absolute; transform: translate(12px, -12px); } }
@media print { .lc-btn, .lc-pop { display: none !important; } }
html[data-export="true"] .lc-btn, html[data-export="true"] .lc-pop { display: none !important; }`;

const doc = typeof document !== 'undefined' ? document.documentElement : null;
const storeKey = typeof location !== 'undefined' ? `sk-labels:${location.pathname}` : 'sk-labels';
const ls = { get() { try { return JSON.parse(sessionStorage.getItem(storeKey) || '{}'); } catch { return {}; } }, set(v) { try { sessionStorage.setItem(storeKey, JSON.stringify(v)); } catch { /* private mode */ } } };

export function labelId(el) {
  return el.getAttribute('data-label-id') || (el.getAttribute('data-label') || '') || (el.textContent || '').replace(/\s+/g, ' ').trim().slice(0, 80) || el.className;
}
export function nextMode(m) { return MODES[(MODES.indexOf(m) + 1) % MODES.length]; }

let api = null;

function init() {
  if (api || !doc) return api;
  const q = new URLSearchParams(location.search);
  const exported = q.get('export') === '1' || doc.dataset.export === 'true';
  const saved = ls.get();
  const fromUrl = MODES.includes(q.get('labels')) ? q.get('labels') : q.get('etiket') === '0' ? 'off' : q.get('etiket') === '1' ? 'all' : null;
  let mode = fromUrl || (MODES.includes(saved.mode) ? saved.mode : null) || (MODES.includes(doc.dataset.labelsDefault) ? doc.dataset.labelsDefault : 'all');
  const hidden = new Set(exported ? [] : saved.hidden || []);
  let pick = false;
  const autoKey = new Set();

  const st = document.createElement('style'); st.textContent = CSS; document.head.append(st);
  const apply = () => { doc.dataset.labels = mode; if (mode === 'off') doc.dataset.etiket = '0'; else if (doc.dataset.etiket === '0') delete doc.dataset.etiket; };
  apply();

  const area = (el) => { const a = (el.__lblW || el.offsetWidth || 0) * (el.__lblH || el.offsetHeight || 0); if (a > 0) el.__lcArea = a; return el.__lcArea || 0; };
  const labels = () => [...document.querySelectorAll(LABEL_SELECTOR)];
  const declared = (el) => el.getAttribute('data-label-priority') === '1';

  let ui = null;
  function scan() {
    pending = 0;
    const all = labels();
    const anyP1 = all.some(declared);
    /* key mode without declared priorities: the 4 largest labels (areas remembered from when they were visible) */
    if (!anyP1) {
      for (const el of [...autoKey]) if (!el.isConnected) autoKey.delete(el);
      if (mode === 'key' && autoKey.size < Math.min(4, all.length)) {
        autoKey.clear();
        const ranked = all.map((el, i) => ({ el, a: area(el), i })).sort((x, y) => y.a - x.a || x.i - y.i);
        for (const r of ranked.slice(0, 4)) autoKey.add(r.el);
      } else if (mode !== 'key') for (const el of all) area(el);
    } else autoKey.clear();
    for (const el of all) {
      const key = autoKey.has(el);
      if (key !== el.hasAttribute('data-label-key')) el.toggleAttribute('data-label-key', key);
      const why = hidden.has(labelId(el)) ? 'click' : mode === 'off' ? 'mode' : mode === 'key' && !declared(el) && !key ? 'mode' : null;
      const cur = el.getAttribute('data-label-off');
      if (why === null) { if (cur !== null) el.removeAttribute('data-label-off'); } else if (cur !== why) el.setAttribute('data-label-off', why);
    }
    if (ui) {
      { const h = all.length === 0; if (ui.btn.hidden !== h) { ui.btn.hidden = h; fitDock(ui.btn); } }
      if (all.length === 0 && !ui.pop.hidden) closePop(false);
      ui.restore.disabled = hidden.size === 0;
      ui.restoreN.textContent = `${T.restore} (${hidden.size})`;
      ui.badge.hidden = hidden.size === 0; ui.badge.textContent = String(hidden.size);
    }
  }
  let pending = 0;
  const later = () => { if (!pending) pending = setTimeout(scan, 200); };

  function save() { ls.set({ mode, hidden: [...hidden] }); }
  function announce(msg) { if (ui) { ui.live.textContent = ''; setTimeout(() => { ui.live.textContent = msg; }, 30); } }
  function sync() {
    if (ui) {
      ui.btn.dataset.mode = mode;
      for (const b of ui.seg) b.setAttribute('aria-checked', String(b.dataset.mode === mode));
      ui.seg.forEach((b) => { b.tabIndex = b.dataset.mode === mode ? 0 : -1; });
      ui.pickBtn.setAttribute('aria-checked', String(pick));
      ui.btn.dataset.pick = pick ? '1' : '0';
    }
    if (pick) doc.dataset.labelPick = '1'; else delete doc.dataset.labelPick;
    document.dispatchEvent(new CustomEvent('labelschange', { detail: { mode, hidden: hidden.size, pick } }));
  }
  function setMode(m, say = true) {
    if (!MODES.includes(m)) return;
    /* key without declared priorities: rank by area NOW, while the labels are still on screen */
    if (m === 'key') {
      const all = labels();
      if (!all.some(declared)) {
        if (mode !== 'all') { doc.dataset.labels = 'all'; for (const el of all) if (el.getAttribute('data-label-off') === 'mode') el.removeAttribute('data-label-off'); }
        autoKey.clear();
        const ranked = all.map((el, i) => ({ el, a: area(el), i })).sort((x, y) => y.a - x.a || x.i - y.i);
        for (const r of ranked.slice(0, 4)) autoKey.add(r.el);
      }
    }
    mode = m; apply(); scan(); sync(); save();
    if (say) announce(`${T.label}: ${T[m]}`);
  }
  function setPick(on) { pick = !!on; sync(); if (pick) announce(T.pick); }
  function hideLabel(el) { hidden.add(labelId(el)); scan(); sync(); save(); announce(`${T.label}: ${hidden.size} hidden`); }
  function restore() { if (!hidden.size) return; hidden.clear(); scan(); sync(); save(); announce(`${T.label}: all hidden labels shown`); }

  /* ---- UI (not in export frames) ---- */
  function closePop(focus = true) { if (!ui || ui.pop.hidden) return; ui.pop.hidden = true; ui.btn.setAttribute('aria-expanded', 'false'); if (focus) ui.btn.focus({ preventScroll: true }); }
  function openPop() {
    ui.pop.hidden = false; ui.btn.setAttribute('aria-expanded', 'true');
    const r = ui.btn.getBoundingClientRect(), w = ui.pop.offsetWidth, h = ui.pop.offsetHeight;
    const below = r.bottom + 6 + h <= innerHeight || r.top - h - 6 < 8;
    ui.pop.style.top = `${Math.round(below ? Math.min(r.bottom + 6, innerHeight - h - 8) : r.top - h - 6)}px`;
    ui.pop.style.left = `${Math.round(Math.max(8, Math.min(innerWidth - w - 8, r.right - w)))}px`;
    (ui.seg.find((b) => b.dataset.mode === mode) || ui.seg[0]).focus({ preventScroll: true });
  }
  if (!exported) {
    const btn = document.createElement('button'); btn.type = 'button'; btn.className = 'lc-btn'; btn.hidden = true;
    btn.setAttribute('aria-haspopup', 'true'); btn.setAttribute('aria-expanded', 'false'); btn.setAttribute('aria-label', T.label);
    btn.title = `${T.label} (L)`;
    btn.innerHTML = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2.5 2.5h5.2l6 6-5.2 5.2-6-6z"/><circle cx="5.4" cy="5.4" r=".9"/><path class="lc-slash" d="M2 14 14 2"/></svg><span class="lc-btn__yazi"></span><span class="lc-btn__n" hidden></span>';
    btn.querySelector('.lc-btn__yazi').textContent = T.label;
    const pop = document.createElement('div'); pop.className = 'lc-pop'; pop.hidden = true; pop.setAttribute('role', 'group'); pop.setAttribute('aria-label', T.group);
    const seg = document.createElement('div'); seg.className = 'lc-seg'; seg.setAttribute('role', 'radiogroup'); seg.setAttribute('aria-label', T.label);
    const segBtns = MODES.map((m) => { const b = document.createElement('button'); b.type = 'button'; b.setAttribute('role', 'radio'); b.dataset.mode = m; b.textContent = T[m]; b.addEventListener('click', () => setMode(m)); seg.append(b); return b; });
    seg.addEventListener('keydown', (e) => {
      if (!/^Arrow(Left|Right|Up|Down)$/.test(e.key)) return;
      e.preventDefault();
      const i = segBtns.findIndex((b) => b.dataset.mode === mode), d = /Left|Up/.test(e.key) ? -1 : 1;
      const m = MODES[(i + d + 3) % 3]; setMode(m); segBtns.find((b) => b.dataset.mode === m).focus();
    });
    const pickBtn = document.createElement('button'); pickBtn.type = 'button'; pickBtn.className = 'lc-row'; pickBtn.setAttribute('role', 'switch');
    pickBtn.innerHTML = '<span></span><i aria-hidden="true"></i>'; pickBtn.firstChild.textContent = T.pick;
    pickBtn.addEventListener('click', () => setPick(!pick));
    const restoreBtn = document.createElement('button'); restoreBtn.type = 'button'; restoreBtn.className = 'lc-row';
    restoreBtn.innerHTML = '<span></span>';
    restoreBtn.addEventListener('click', restore);
    const hint = document.createElement('p'); hint.className = 'lc-hint'; hint.textContent = T.hint;
    pop.append(seg, pickBtn, restoreBtn, hint);
    const live = document.createElement('div'); live.className = 'lc-live'; live.setAttribute('aria-live', 'polite');
    document.body.append(pop, live);
    const badge = btn.querySelector('.lc-btn__n');
    const restoreN = restoreBtn.firstChild;
    ui = { btn, pop, seg: segBtns, pickBtn, restore: restoreBtn, restoreN, badge, live };
    dock(btn, 10);
    btn.addEventListener('click', () => (pop.hidden ? openPop() : closePop()));
    addEventListener('pointerdown', (e) => { if (!pop.hidden && !pop.contains(e.target) && !btn.contains(e.target)) closePop(false); });
    addEventListener('resize', () => closePop(false));
    pop.addEventListener('keydown', (e) => { if (e.key === 'Escape') { e.stopPropagation(); closePop(); } });
  }

  /* ---- click-to-hide (capture, so the page's own handlers do not also act on the label) ---- */
  addEventListener('click', (e) => {
    if (!pick || !(e.target instanceof Element)) return;
    const el = e.target.closest(LABEL_SELECTOR);
    if (!el) return;
    e.preventDefault(); e.stopPropagation();
    hideLabel(el);
  }, true);
  addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && pick && (!ui || ui.pop.hidden)) { setPick(false); return; }
    if (e.key !== 'l' && e.key !== 'L') return;
    if (e.ctrlKey || e.metaKey || e.altKey || e.defaultPrevented || exported) return;
    if (e.target instanceof Element && e.target.closest('input, textarea, select, [contenteditable="true"]')) return;
    e.preventDefault();
    if (e.shiftKey) restore(); else setMode(nextMode(mode));
  });

  sync(); scan();
  new MutationObserver(later).observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ['data-label-priority', 'data-label'] });
  setInterval(() => { if (!document.hidden) scan(); }, 2500);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) scan(); });
  api = {
    get mode() { return mode; }, get hidden() { return hidden.size; }, get pick() { return pick; },
    setMode, setPick, restore, refresh: scan, labels,
  };
  window.__labelControl = api;
  return api;
}

if (typeof document !== 'undefined' && typeof location !== 'undefined') {
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', () => init(), { once: true });
  else init();
}
export const labelControl = () => init();
