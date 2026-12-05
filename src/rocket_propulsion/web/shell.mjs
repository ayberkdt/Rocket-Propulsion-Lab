/* Application shell: view routing, sub-calculator and chart tabs, theme,
   solver status and re-solve on field change. Calculation and drawing stay in
   app.js; this module only arranges the presentation and resubmits forms.

   Sunumatik presets (vendor/sunumatik, provenance: PROVENANCE.json):
     · pano-odak.mjs — click/keyboard behaviour of role=tab tabs (odakKur)
     · palettes.json + palette-library.css — theme picker
   3D figures (figure[data-scene]) are mounted by scenes/host.mjs, the 3D Library by scenes/library.mjs. */

import { odakKur } from "/vendor/sunumatik/pano-odak.mjs";
import { mountScenes } from "/scenes/host.mjs";
import { mountLibrary } from "/scenes/library.mjs";

const STORAGE = { palette: "rplab.palette", view: "rplab.view" };
const DEFAULT_VIEW = "genel-bakis";
const AUTO_PALETTES = { light: "cerulean-vermilion", dark: "midnight-tangerine" };
// Live palettes with six data series that pass datawiz palet_denetimi with 0 errors.
const RECOMMENDED = [
  "cerulean-vermilion", "midnight-tangerine",
  "royal-saffron", "heliograph",
  "wada-salvia-indigo", "wada-salvia-indigo-dark",
];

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
  panels.forEach((panel, index) => {
    panel.id ||= nextId("panel");
    panel.setAttribute("role", "tabpanel");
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

function viewFor(hash) {
  const id = decodeURIComponent(hash.replace(/^#/, ""));
  if (!id || id === "top") return null;
  const target = document.getElementById(id);
  return target ? target.closest("main > .view") : null;
}

function showView(view, { focus = false } = {}) {
  for (const candidate of views) candidate.hidden = candidate !== view;
  window.rplSolveView?.(view);   // app.js: solve this view's forms first
  for (const link of navLinks) {
    if (link.getAttribute("href") === `#${view.id}`) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
  const heading = view.querySelector("h2");
  document.title = view.id === DEFAULT_VIEW
    ? "Rocket Propulsion Lab"
    : `${heading?.textContent.trim()} · Rocket Propulsion Lab`;
  storage.set(STORAGE.view, view.id);
  window.scrollTo({ top: 0 });
  if (focus && heading) {
    heading.tabIndex = -1;
    heading.focus({ preventScroll: true });
  }
}

function route({ focus = true } = {}) {
  const view = viewFor(location.hash)
    || (!location.hash && viewFor(`#${storage.get(STORAGE.view) || ""}`))
    || document.getElementById(DEFAULT_VIEW);
  showView(view, { focus });
  closeNav();
}

function closeNav() {
  sideNav.dataset.open = "false";
  navToggle.setAttribute("aria-expanded", "false");
}

navToggle.addEventListener("click", () => {
  const open = sideNav.dataset.open !== "true";
  sideNav.dataset.open = String(open);
  navToggle.setAttribute("aria-expanded", String(open));
});

/* ── tema ──────────────────────────────────────────────────────────── */

const themeSelect = document.getElementById("theme-select");
const systemDark = window.matchMedia("(prefers-color-scheme: dark)");
let paletteModes = new Map();

function applyPalette(choice) {
  const id = choice === "auto" || !choice
    ? AUTO_PALETTES[systemDark.matches ? "dark" : "light"]
    : choice;
  const dark = paletteModes.has(id) ? paletteModes.get(id) : id.endsWith("-dark");
  document.documentElement.dataset.palette = id;
  document.documentElement.dataset.mode = dark ? "dark" : "light";
}

function option(value, label) {
  const element = document.createElement("option");
  element.value = value;
  element.textContent = label;
  return element;
}

function group(label, items) {
  const element = document.createElement("optgroup");
  element.label = label;
  element.append(...items);
  return element;
}

async function buildThemePicker() {
// ?palette=<id> (same contract as the Sunumatik page shell) applies without changing the saved preference.
  const stored = new URLSearchParams(location.search).get("palette") || storage.get(STORAGE.palette) || "auto";
  themeSelect.append(option("auto", "Match system"));
  try {
    const response = await fetch("/vendor/sunumatik/palettes.json");
    const { palettes } = await response.json();
    paletteModes = new Map(palettes.map((palette) => [palette.id, palette.dark]));
    const byId = new Map(palettes.map((palette) => [palette.id, palette]));
    const label = (palette) => `${palette.name}${palette.dark && !/dark/i.test(palette.name) ? " — dark" : ""}`;
    const recommended = RECOMMENDED.filter((id) => byId.has(id)).map((id) => option(id, label(byId.get(id))));
    const rest = palettes.filter((palette) => !RECOMMENDED.includes(palette.id))
      .sort((a, b) => a.name.localeCompare(b.name, "en"));
    themeSelect.append(
      group("Recommended", recommended),
      group("Light palettes", rest.filter((palette) => !palette.dark).map((palette) => option(palette.id, label(palette)))),
      group("Dark palettes", rest.filter((palette) => palette.dark).map((palette) => option(palette.id, label(palette)))),
    );
  } catch {
/* the automatic theme still works if the palette list fails to load */
  }
// The requested palette is applied even if the list fails to load (the CSS carries every palette).
  if (stored !== "auto" && ![...themeSelect.options].some((item) => item.value === stored)) {
    themeSelect.append(option(stored, stored));
  }
  themeSelect.value = stored;
  applyPalette(themeSelect.value);
}

themeSelect.addEventListener("change", () => {
  storage.set(STORAGE.palette, themeSelect.value);
  applyPalette(themeSelect.value);
});
systemDark.addEventListener("change", () => {
  if (themeSelect.value === "auto") applyPalette("auto");
});

/* ── hesap motoru durumu ───────────────────────────────────────────── */

const status = document.getElementById("engine-status");

async function checkEngine(retry = true) {
  const label = status.querySelector("span");
  try {
    const response = await fetch("/api/v1/health", { cache: "no-store" });
    const body = await response.json();
    if (!response.ok || body.status !== "ok") throw new Error("health");
    status.dataset.state = "ok";
    label.textContent = `Solver ready · v${body.version}`;
  } catch {
// During the start-up burst one connection may be refused: try once more.
    if (retry) { setTimeout(() => checkEngine(false), 1500); return; }
    status.dataset.state = "bad";
    label.textContent = "Server unreachable — restart with app.cmd";
  }
}

/* ── re-solve on field change ─────────────────────────────────────── */

const AUTO_FORMS = "form.control-panel, form.catalog-controls";
const timers = new WeakMap();

function resultPanelsOf(form) {
  return [...form.parentElement.querySelectorAll(":scope > .results-panel")];
}

function scheduleRecalculation(form) {
  clearTimeout(timers.get(form));
  timers.set(form, setTimeout(() => {
    const button = form.querySelector("button[type='submit']");
// Do not submit while a request is in flight: out-of-order replies must not overwrite a newer result.
    if (button?.disabled) { scheduleRecalculation(form); return; }
    if (form.checkValidity()) form.requestSubmit();
  }, 250));
}

document.addEventListener("input", (event) => {
  const form = event.target.closest?.(AUTO_FORMS);
  if (form) for (const panel of resultPanelsOf(form)) panel.dataset.stale = "true";
});
document.addEventListener("change", (event) => {
  const form = event.target.closest?.(AUTO_FORMS);
  if (form && event.target.type !== "file") scheduleRecalculation(form);
});

// app.js sets the form message to a bare "form-message" when solving starts and adds success/error
// when done. Heavy solves (off-design nozzle, O/F sweep, contour) take 0.4–2 s: meanwhile
// results are dimmed and aria-busy, then valid again (Doherty indicator).
new MutationObserver((records) => {
  for (const record of records) {
    const message = record.target;
    if (!message.classList.contains("form-message")) continue;
    const form = message.closest(AUTO_FORMS);
    if (!form) continue;
    const done = /\b(success|error)\b/.test(message.className);
    for (const panel of resultPanelsOf(form)) {
      panel.dataset.stale = String(!done);
      panel.setAttribute("aria-busy", String(!done));
    }
  }
}).observe(document.querySelector("main"), { subtree: true, attributes: true, attributeFilter: ["class"] });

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
mountScenes();
mountLibrary();
buildThemePicker();
checkEngine();
setInterval(checkEngine, 30000);
window.addEventListener("hashchange", () => route());
route({ focus: false });
