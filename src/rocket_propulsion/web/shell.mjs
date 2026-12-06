/* Application shell: view routing, sub-calculator and chart tabs,
   solver status and re-solve on field change. Calculation and drawing stay in
   app.js; this module only arranges the presentation and resubmits forms.

   Sunumatik presets (vendor/sunumatik, provenance: PROVENANCE.json):
     · pano-odak.mjs — click/keyboard behaviour of role=tab tabs (odakKur)
     · palette-library.css — the one theme (obsidian-champagne: black and gold), set on <html>
   3D figures (figure[data-scene]) are mounted by scenes/host.mjs. */

import { odakKur } from "/vendor/sunumatik/pano-odak.mjs";
import { mountScenes } from "/scenes/host.mjs";

const STORAGE = { view: "rplab.view" };
const DEFAULT_VIEW = "genel-bakis";

const storage = {
  get(key) { try { return localStorage.getItem(key); } catch { return null; } },
  set(key, value) { try { localStorage.setItem(key, value); } catch { /* private window */ } },
};

let tabSerial = 0;
const nextId = (prefix) => `${prefix}-${++tabSerial}`;

/* ── sekmeler ──────────────────────────────────────────────────────── */

function buildTabList(container, panels, labelOf, extraClass) {
  const list = document.createElement("div");
  list.className = `po-sekmeler ${extraClass}`;
  list.setAttribute("role", "tablist");
  list.setAttribute("aria-label", extraClass === "pane-tabs" ? "Calculators" : "Charts");
  panels.forEach((panel, index) => {
    panel.id ||= nextId("panel");
    panel.setAttribute("role", "tabpanel");
    panel.tabIndex = 0;
    const tab = document.createElement("button");
    tab.type = "button";
    tab.id = nextId("tab");
    tab.setAttribute("role", "tab");
    tab.setAttribute("aria-controls", panel.id);
    tab.setAttribute("aria-selected", String(index === 0));
    tab.textContent = labelOf(panel);
    panel.setAttribute("aria-labelledby", tab.id);
    list.append(tab);
  });
  container.prepend(list);
}

function buildPaneTabs() {
  for (const set of document.querySelectorAll(".panes")) {
    const panes = [...set.children].filter((child) => child.dataset.pane);
    if (panes.length > 1) buildTabList(set, panes, (pane) => pane.dataset.pane, "pane-tabs");
  }
}

function buildChartTabs() {
  for (const grid of document.querySelectorAll(".chart-grid")) {
    const figures = [...grid.querySelectorAll(":scope > .chart-figure")];
    if (figures.length < 2) continue;
    figures.forEach((figure) => figure.classList.add("po-panel"));
    grid.dataset.tabbed = "true";
    buildTabList(grid, figures,
      (figure) => figure.querySelector("figcaption")?.textContent.trim() || "Chart", "chart-tabs");
  }
}

/* ── view routing ─────────────────────────────────────────────────── */

const views = [...document.querySelectorAll("main > .view")];
const navLinks = [...document.querySelectorAll(".side-nav a[href^='#']")];
const sideNav = document.getElementById("side-nav");
const navToggle = document.querySelector(".nav-toggle");
const main = document.getElementById("main");
const topbar = document.querySelector(".topbar");
const mobile = matchMedia("(max-width: 860px)");

function viewFor(hash) {
  try {
    const target = document.getElementById(decodeURIComponent(hash.slice(1)));
    return target?.closest("main > .view");
  } catch {
    return null;
  }
}

function showView(view, { focus = false } = {}) {
  for (const candidate of views) candidate.hidden = candidate !== view;
  for (const link of navLinks) {
    if (link.getAttribute("href") === `#${view.id}`) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  const heading = view.querySelector("h2");
  document.title = view.id === DEFAULT_VIEW
    ? "Rocket Propulsion Lab"
    : `${heading?.textContent.trim()} · Rocket Propulsion Lab`;
  storage.set(STORAGE.view, view.id);
  window.scrollTo({ top: 0, behavior: "instant" });
  if (focus && heading) {
    heading.tabIndex = -1;
    heading.focus({ preventScroll: true });
  }
  solveView(view);
  view.dispatchEvent(new Event("rpl-view-shown"));
}

function route({ focus = true } = {}) {
  const view = viewFor(location.hash)
    || (!location.hash && viewFor(`#${storage.get(STORAGE.view) || ""}`))
    || document.getElementById(DEFAULT_VIEW);
  closeNav();
  showView(view, { focus });
}

function closeNav({ restoreFocus = false } = {}) {
  sideNav.dataset.open = "false";
  navToggle.setAttribute("aria-expanded", "false");
  main.inert = false;
  if (restoreFocus) navToggle.focus();
}

navToggle.addEventListener("click", () => {
  if (sideNav.dataset.open === "true") {
    closeNav({ restoreFocus: true });
    return;
  }
  sideNav.dataset.open = "true";
  navToggle.setAttribute("aria-expanded", "true");
  main.inert = true;
  const firstLink = sideNav.querySelector("[aria-current='page']") || sideNav.querySelector(".nav-link");
  firstLink?.focus({ preventScroll: true });
  sideNav.scrollTop = (sideNav.querySelector(":focus")?.offsetTop ?? 0) - sideNav.clientHeight / 3;
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && sideNav.dataset.open === "true") {
    event.preventDefault();
    closeNav({ restoreFocus: true });
  }
});
mobile.addEventListener("change", () => {
  const focusedLink = sideNav.contains(document.activeElement);
  closeNav({ restoreFocus: mobile.matches && focusedLink });
});

document.querySelector(".skip-link").addEventListener("click", (event) => {
  event.preventDefault();
  closeNav();
  main.focus({ preventScroll: true });
  window.scrollTo({ top: 0, behavior: "instant" });
});

// The active link still needs to close the drawer and move focus on a second click.
for (const link of [...navLinks, document.querySelector(".brand")]) {
  link.addEventListener("click", (event) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || link.hash !== location.hash) return;
    event.preventDefault();
    route();
  });
}
new ResizeObserver(() => {
  document.documentElement.style.setProperty("--topbar-height", `${topbar.offsetHeight}px`);
}).observe(topbar);

function observeCalculatorTabs() {
  for (const tabs of document.querySelectorAll(".pane-tabs")) {
    const solveActivePane = () => {
      const id = tabs.querySelector('[aria-selected="true"]')?.getAttribute("aria-controls");
      if (id) solveView(document.getElementById(id));
    };
    tabs.addEventListener("click", solveActivePane);
    tabs.addEventListener("keydown", solveActivePane);
  }
}

/* ── hesap motoru durumu ───────────────────────────────────────────── */

const status = document.getElementById("engine-status");

async function checkEngine(retry = true) {
  const label = status.querySelector("span");
  try {
    const response = await fetch("/api/v1/health", { cache: "no-store", signal: AbortSignal.timeout(5000) });
    const body = await response.json();
    if (!response.ok || body.status !== "ok") throw new Error("health");
    status.dataset.state = "ok";
    const ready = `Solver ready · v${body.version}`;
    if (label.textContent !== ready) label.textContent = ready;
  } catch {
    if (retry) { setTimeout(() => checkEngine(false), 1500); return; }
    status.dataset.state = "bad";
    const unavailable = "Server unreachable — restart with app.cmd";
    if (label.textContent !== unavailable) label.textContent = unavailable;
  }
}

/* ── re-solve on field change ─────────────────────────────────────── */

const AUTO_FORMS = "form.control-panel, form.catalog-controls";
const timers = new WeakMap();

function scheduleRecalculation(form, delay = 250) {
  clearTimeout(timers.get(form));
  timers.set(form, setTimeout(() => {
    const button = form.querySelector("button[type='submit']");
    if (button?.disabled) { scheduleRecalculation(form); return; }
    normalizeFormNumbers(form);
    if (form.checkValidity()) form.requestSubmit();
  }, delay));
}

document.addEventListener("input", (event) => {
  const form = event.target.closest?.(AUTO_FORMS);
  if (!form) return;
  event.target.removeAttribute("aria-invalid");
  markCalculationEdited(form);
  // live stage views (3D follows every key): the numbers follow too, once typing pauses
  if (form.parentElement.classList.contains("workbench--stage")) scheduleRecalculation(form, 350);
});
document.addEventListener("change", (event) => {
  const form = event.target.closest?.(AUTO_FORMS);
  if (!form) return;
  event.target.removeAttribute("aria-invalid");
  markCalculationEdited(form);
  if (event.target.type !== "file") scheduleRecalculation(form);
});

document.addEventListener("invalid", (event) => {
  const form = event.target.closest(AUTO_FORMS);
  if (!form) return;
  const firstInvalid = form.querySelector("input:invalid, select:invalid, textarea:invalid");
  if (firstInvalid === event.target) markCalculationInvalid(form, firstInvalid);
}, true);

// A manual submission supersedes an automatic submission still waiting for its timer.
document.addEventListener("submit", (event) => {
  clearTimeout(timers.get(event.target));
  normalizeFormNumbers(event.target);
}, true);

/* ── decimal-point number fields ──────────────────────────────────── */

// Chrome draws <input type="number"> in the browser locale (a Turkish browser shows 0,01)
// whatever <html lang> says. The fields become decimal text inputs: "," is accepted while
// typing and normalised to "." before the form is read, and min/max/integer step are checked
// here so form.checkValidity() still blocks an invalid solve. FormData already sent ".".
const NUMBER = /^[+-]?(\d+\.?\d*|\.\d+)(e[+-]?\d+)?$/i;

function checkNumberField(field, { normalize = true } = {}) {
  const text = field.value.trim().replace(",", ".");
  if (normalize && text !== field.value) field.value = text;
  let message = "";
  if (text !== "") {
    const value = Number(text);
    const { min, max, step } = field.dataset;
    if (!NUMBER.test(text) || !Number.isFinite(value)) message = "Enter a number, e.g. 0.25 or 3e6.";
    else if (min !== undefined && value < Number(min)) message = `Must be at least ${min}.`;
    else if (max !== undefined && value > Number(max)) message = `Must be at most ${max}.`;
    else if (step === "1" && !Number.isInteger(value)) message = "Must be a whole number.";
  }
  field.setCustomValidity(message);
}

function normalizeFormNumbers(form) {
  for (const field of form.querySelectorAll(".number-field")) checkNumberField(field);
}

function localizeNumberFields(root = document) {
  for (const field of root.querySelectorAll("input[type='number']")) {
    for (const name of ["min", "max", "step"]) {
      if (field.hasAttribute(name)) field.dataset[name] = field.getAttribute(name);
    }
    field.type = "text";
    field.inputMode = "decimal";
    field.autocomplete = "off";
    field.spellcheck = false;
    field.classList.add("number-field");
    checkNumberField(field);
  }
}

// Capture phase: runs before the re-solve listener below reads the form.
document.addEventListener("change", (event) => {
  if (event.target.classList?.contains("number-field")) checkNumberField(event.target);
}, true);
document.addEventListener("input", (event) => {
  if (event.target.classList?.contains("number-field")) checkNumberField(event.target, { normalize: false });
}, true);
// Fields that app.js adds later (KIT sector rows) are converted as they appear.
new MutationObserver((records) => {
  for (const record of records) {
    for (const node of record.addedNodes) {
      if (node.nodeType !== 1 || node instanceof SVGElement) continue;
      if (node.matches("input[type='number']") || node.querySelector("input[type='number']")) {
        localizeNumberFields(node.parentElement || node);
      }
    }
  }
}).observe(document.querySelector("main"), { childList: true, subtree: true });

/* ── start ────────────────────────────────────────────────────────── */

localizeNumberFields();
buildPaneTabs();
buildChartTabs();
odakKur();
observeCalculatorTabs();
mountScenes();
checkEngine();
setInterval(checkEngine, 30000);
window.addEventListener("hashchange", () => route());
document.documentElement.dataset.shellReady = "true";
route({ focus: false });
