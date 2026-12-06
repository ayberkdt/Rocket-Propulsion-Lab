/* nozzle-flow.mjs — live 3D flow through the nozzle of the calculator's current inputs.

   The state comes from scenes/nozzle-live-model.mjs (the same isentropic model as /api/v1/nozzle,
   computed here so the view follows every keystroke); walls, flow tracers, Mach map, sonic surface
   and plume are the vendored Sunumatik layers (vendor/sunumatik, PROVENANCE.json).
     · p₀, T₀, R, pₐ change → new flow state only (regime, separation, plume): next frame
     · ε, A*, γ change      → contour and flow tables rebuilt (90 ms after the last change)
   Labels on the engine carry the chamber, throat and exit values and the plume features of the
   current regime (expansion fan, lip shock, shock cells, Mach disk, separation line).

   URL: ?area_ratio=&gamma=&throat_area_m2=&chamber_pressure_pa=&chamber_temperature_k=
        &gas_constant_j_kg_k=&ambient_pressure_pa=&view=nozzle|plume&t=<s>&export=1 (still frame).
   Messages from the host page: {type: "rpl-scene-params", params} and {type: "rpl-scene-visible", visible}. */
import { THREE, ortam, kurSahne, derleEszamansiz } from "../vendor/sunumatik/presets/roket_3b_ortak/sahne.mjs";
import { malzemeler } from "../vendor/sunumatik/presets/roket_3b_ortak/malzeme.mjs";
import { plumKur } from "../vendor/sunumatik/presets/roket_3b_ortak/plum.mjs";
import { sesCizgisi, sesKappa, akisTablolari } from "../vendor/sunumatik/presets/roket_lule_akis_3b/lule-model.mjs";
import { motorKur } from "../vendor/sunumatik/presets/roket_lule_akis_3b/lule-motor.mjs";
import { akisKur, MACH_HARITASI, machHaritaT } from "../vendor/sunumatik/presets/roket_lule_akis_3b/lule-akis-gpu.mjs";
import { etiketKatmani } from "../vendor/sunumatik/presets/roket_lule_akis_3b/lule-arayuz.mjs";
import { readCase, caseGeometry, caseState, regimeSummary, fixed, pressure } from "./nozzle-live-model.mjs";

const $ = (id) => document.getElementById(id);
const O = ortam();
const VISUAL_THROAT_RADIUS = 0.1;   // the vendored cameras and wall details are laid out for rt = 0.1 m
const PHI = 0.3;                    // centre of the open cutaway slice (camera side)
const GEOMETRY_KEYS = ["area_ratio", "throat_area_m2", "gamma"];
const SOLVER_NOTE = { "internal-normal-shock": "Inviscid solver: normal shock inside the nozzle" };

const view = O.q.get("view") === "plume" ? "plume" : "nozzle";
let current = readCase(O.q);
let solverRegime = O.q.get("solver_regime") || null;

function fail(message) {
  const host = $("scene");
  host.removeAttribute("aria-busy");
  host.querySelectorAll(".scene-card, .scene-actions, .scene-labels").forEach((node) => { node.hidden = true; });
  const note = document.createElement("p");
  note.className = "scene-error";
  note.setAttribute("role", "alert");
  note.textContent = message;
  host.append(note);
  if (parent !== window) parent.postMessage({ type: "rpl-scene-error", message }, location.origin);
}

/* ── colour scale (same map and log-symmetric range as the flow shaders) ── */
$("scale-bar").style.background = `linear-gradient(90deg, ${MACH_HARITASI.join(", ")})`;
for (const mach of [0.25, 0.5, 1, 2, 4]) {
  const tick = document.createElement("span");
  tick.style.left = `${machHaritaT(mach) * 100}%`;
  tick.textContent = mach === 1 ? "1 sonic" : String(mach);
  $("scale-ticks").append(tick);
}

/* ── renderer ── */
let S;
try {
  S = kurSahne($("scene"), { DISA: O.DISA, arkaPlan: "uzay", pozlama: 1.05, bloom: { guc: 0.85, esik: 1.0, diz: 0.55 } });
  $("scene").querySelectorAll(".r3-hata").forEach((node) => node.remove());
} catch {
  fail("The 3D view needs WebGL 2. Turn on hardware acceleration in the browser, or use the 2D Mach field.");
  throw new Error("WebGL unavailable");
}
const materials = malzemeler(THREE);
const root = new THREE.Group();
root.rotation.z = Math.PI / 2;     // engine axis horizontal: injector left, flow and plume to the right
S.scene.add(root);
S.yildizEkle({ n: 1800, r: 800, tohum: 11 });
S.kontrol.minDistance = 0.35;
S.kontrol.maxDistance = 30;
const placeLabels = etiketKatmani($("labels"), $("leaders"));

let built = null;     // { geo, motor, flow, plume, key }
let state = null;     // caseState() of the current inputs
let flowTime = O.t ?? 0;
let userPaused = false, visible = true, needsFrame = true, userOrbited = false;

function dispose() {
  if (!built) return;
  root.remove(built.motor.grup, built.flow.grup, built.plume.mesh);
  built.motor.dispose();
  built.flow.dispose();
  built.plume.mesh.geometry.dispose();
  built.plume.mesh.material.dispose();
  built = null;
}

/** Frames injector face to the near plume; the engine sits right of centre (regime card top left). */
function placeCamera(geo) {
  const scale = root.scale.x;
  const start = (geo.xEnj - 0.35 * geo.rc) * scale;
  const end = (geo.L + (view === "plume" ? 9 : 5.5) * geo.re) * scale;
  const width = end - start, height = 2.4 * Math.max(geo.rc, geo.re) * scale;
  const half = THREE.MathUtils.degToRad(S.kamera.fov / 2);
  const fitWidth = (0.5 * width) / (Math.tan(half) * S.kamera.aspect);
  const fitHeight = (0.5 * height) / Math.tan(half);
  const distance = 1.3 * Math.max(fitWidth, fitHeight);
  const centre = 0.5 * (start + end) - 0.06 * width;
  const direction = new THREE.Vector3(-0.1, 0.28, 0.95).normalize();
  S.kamera.position.set(centre + direction.x * distance, direction.y * distance, direction.z * distance);
  S.kontrol.target.set(centre, 0, 0);
  S.kontrol.update();
  S.golgeKutusu([centre, 0, 0], 0.7 * width);
}

const geometryKey = (c) => GEOMETRY_KEYS.map((key) => c[key]).join("|");

/** Contour, walls, tracers and plume for ε, A*, γ (synchronous: the vendored page does this on its ε slider). */
function rebuild(c) {
  const geo = caseGeometry(c);
  const g = c.gamma;
  const tables = akisTablolari(geo, { g });
  const previousScale = root.scale.x;
  dispose();
  root.scale.setScalar(VISUAL_THROAT_RADIUS / geo.rt);
  const motor = motorKur(THREE, materials, geo, { kesit: true, phiMerkez: PHI });
  const flow = akisKur(THREE, { tab: tables, geo, g, ses: sesCizgisi(geo, { g }), kappa: sesKappa(g), bas: motor.bas, aci: motor.aci });
  const plume = plumKur(THREE, { re: geo.re, uzunluk: geo.re * 24, uzunlukMaks: geo.re * 64, yakit: "kerolox", parlak: 0.17, adim: 64 });
  plume.mesh.position.y = -geo.L;
  root.add(motor.grup, flow.grup, plume.mesh);
  flow.gorunum({ iz: 1, harita: view === "plume" ? 0.35 : 0.8, ses: 0.6, ayrilma: 1 });
  built = { geo, motor, flow, plume, key: geometryKey(c) };
  if (!userOrbited || previousScale !== root.scale.x) placeCamera(geo);
}

/** New inputs: rebuild only if the geometry changed, then recompute the flow state. */
function apply(c) {
  current = c;
  if (!built || built.key !== geometryKey(c)) rebuild(c);
  state = caseState(built.geo, c);
  built.flow.durumAyarla(state);
  showRegime();
  needsFrame = true;
}

function showRegime() {
  const summary = regimeSummary(state);
  $("regime").dataset.tone = summary.tone;
  $("regime-title").textContent = summary.title;
  const notes = [summary.detail];
  if (solverRegime && SOLVER_NOTE[solverRegime]) notes.push(SOLVER_NOTE[solverRegime]);
  if (state.extrapolatedBell) notes.push(`bell angles extrapolated outside ε 8–50`);
  $("regime-detail").textContent = notes.filter(Boolean).join(" · ");
}

/* ── labels: anchors in the engine's local frame (y = −x along the axis), projected every frame ── */
const v3 = new THREE.Vector3();
const inside = (x, eta, phi = PHI) => {
  const geo = built.geo, r = eta * geo.R(Math.min(x, geo.L));
  return new THREE.Vector3(r * Math.sin(phi), -x, r * Math.cos(phi));
};
const inPlume = (s, r, phi = Math.PI / 2) => new THREE.Vector3(r * Math.sin(phi), -built.geo.L - s, r * Math.cos(phi));
const deg = (rad) => fixed((rad * 180) / Math.PI, 1);

function labelItems() {
  const geo = built.geo, s = state, c = current;
  const items = [
    { k: "chamber", p: inside(geo.xEnj * 0.55, 0.3), ad: "Chamber", alt: `p₀ ${pressure(c.chamber_pressure_pa)} · T₀ ${fixed(c.chamber_temperature_k, 0)} K`, dx: -30, dy: -80, oncelik: 1 },
    { k: "throat", p: inside(0, 0.25), ad: "Throat · M = 1", alt: `p* ${pressure(s.throat.p)} · T* ${fixed(s.throat.T, 0)} K · ṁ ${fixed(s.mdot, s.mdot < 10 ? 2 : 1)} kg/s`, dx: -20, dy: 92, oncelik: 1 },
    { k: "exit", p: inside(geo.L, 0.55), ad: `Exit · Mₑ ${fixed(s.Me, 2)}${s.regime === "ayrik" ? " if attached" : ""}`, alt: `pₑ ${pressure(s.pe)} · Tₑ ${fixed(s.exit.T, 0)} K · uₑ ${fixed(s.exit.u, 0)} m/s`, dx: 30, dy: -86, oncelik: 1 },
  ];
  const Ls = s.Ls ?? geo.re * 4;
  if (s.regime === "ayrik" && s.ayrilma) {
    items.push({ k: "separation", p: inside(s.ayrilma.x, 0.97, PHI + 0.55), ad: `Separation · ε ${fixed(s.ayrilma.eps, 1)}`, alt: "wall pressure 0.4 pₐ: the jet leaves the wall", dx: 40, dy: 96 });
    items.push({ k: "cell", p: inPlume(Ls, 0), ad: "Shock cell", alt: `L₁ ${fixed(Ls, 2)} m`, dx: 20, dy: 90 });
  } else if (s.regime === "asiri") {
    items.push({ k: "lip", p: inPlume(0.12 * Ls, geo.re * 0.9), ad: "Lip shock", alt: "turns the jet inward", dx: -30, dy: -80 });
    items.push({ k: "cell", p: inPlume(Ls, 0), ad: "Shock diamond", alt: `cell L₁ ${fixed(Ls, 2)} m`, dx: 20, dy: 90 });
  } else if (s.regime === "az") {
    items.push({ k: "fan", p: inPlume(0.25 * geo.re, geo.re * 1.12), ad: "Expansion fan", alt: `jet edge turns ${deg(s.sinirAci)}° outward`, dx: -20, dy: -84 });
    if (s.machDiski) items.push({ k: "disk", p: inPlume(s.machDiski.x, 0), ad: "Mach disk", alt: `x ${fixed(s.machDiski.x, 2)} m · Ø ${fixed(2 * s.machDiski.r, 2)} m`, dx: 20, dy: 96 });
    else items.push({ k: "cell", p: inPlume(Ls, 0), ad: "Shock diamond", alt: `cell L₁ ${fixed(Ls, 2)} m`, dx: 20, dy: 90 });
  } else if (s.regime === "uyumlu") {
    items.push({ k: "edge", p: inPlume(geo.re * 2.2, geo.re * 1.02), ad: "Jet edge parallel", alt: "pₑ ≈ pₐ: no pressure jump at the lip", dx: -10, dy: -84 });
  } else if (s.regime === "vakum") {
    items.push({ k: "fan", p: inPlume(0.25 * geo.re, geo.re * 1.12), ad: "Expansion fan", alt: `jet edge turns ${deg(s.sinirAci)}° outward`, dx: -20, dy: -84 });
  }
  return items;
}

function drawLabels() {
  const host = $("scene"), W = host.clientWidth, H = host.clientHeight, box = host.getBoundingClientRect();
  const obstacle = (selector) => {
    const node = document.querySelector(selector);
    if (!node || node.hidden) return null;
    const r = node.getBoundingClientRect();
    return r.width ? { x: r.left - box.left, y: r.top - box.top, w: r.width, h: r.height } : null;
  };
  const items = [];
  // Small frames: chamber, throat, exit and the main regime feature only. The vendored layout clamps a
  // label onto a card when it runs out of room; the regime card still names what else forms.
  const all = labelItems();
  for (const item of W < 520 ? all.slice(0, 4) : all) {
    v3.copy(item.p);
    root.localToWorld(v3);
    v3.project(S.kamera);
    if (v3.z > 1) continue;
    items.push({ ...item, x: (v3.x * 0.5 + 0.5) * W, y: (-v3.y * 0.5 + 0.5) * H });
  }
  const obstacles = ["#regime", ".scene-scale", ".scene-actions", "#sources"].map(obstacle).filter(Boolean);
  placeLabels(items, W, H, obstacles);
  // The vendored layout clamps a label onto a card when no free slot is left: hide such a label and
  // its leader (lule-arayuz appends each label's <li> with one polyline + circle pair, in order).
  const marks = $("leaders").children;
  [...$("labels").children].forEach((li, i) => {
    const r = li.getBoundingClientRect(), x = r.left - box.left, y = r.top - box.top;
    const hit = obstacles.some((o) => x < o.x + o.w && o.x < x + r.width && y < o.y + o.h && o.y < y + r.height);
    for (const node of [li, marks[2 * i], marks[2 * i + 1]]) if (node) node.style.visibility = hit ? "hidden" : "";
  });
}

function frame() {
  if (!built || !state) return;
  built.flow.zaman(flowTime);
  built.plume.guncelle(state.plum, { zaman: flowTime });
  S.kontrol.update();
  S.ciz();
  drawLabels();
}

/* Loop: time runs only when visible, not paused and motion is allowed; otherwise a frame is drawn
   only when something changed (input, orbit, resize). */
let last = performance.now();
S.kontrol.addEventListener("change", () => { needsFrame = true; });
S.kontrol.addEventListener("start", () => { userOrbited = true; });
new ResizeObserver(() => {
  needsFrame = true;
  if (built && !userOrbited) requestAnimationFrame(() => {
    placeCamera(built.geo);
    if (O.DISA) frame();   // export mode has no loop: redraw the still after the size settles
  });
}).observe($("scene"));
function tick(now) {
  const dt = Math.min(0.05, Math.max(0, (now - last) / 1000));
  last = now;
  const running = visible && !document.hidden && !userPaused && !O.azHareket;
  if (running) flowTime += dt;
  if (running || needsFrame) { frame(); needsFrame = false; }
  requestAnimationFrame(tick);
}

const pause = $("pause");
if (O.azHareket) pause.hidden = true;
pause.addEventListener("click", () => {
  userPaused = !userPaused;
  pause.setAttribute("aria-pressed", String(userPaused));
  pause.textContent = userPaused ? "Resume flow" : "Pause flow";
});
const model = $("model");
model.addEventListener("click", () => {
  const open = $("sources").hidden;
  $("sources").hidden = !open;
  model.setAttribute("aria-expanded", String(open));
  needsFrame = true;
});

/* Host messages: geometry changes wait for a pause in typing; state changes apply at once. */
let pending = null, timer = 0;
addEventListener("message", (event) => {
  if (event.origin !== location.origin || !event.data) return;
  if (event.data.type === "rpl-scene-visible") { visible = Boolean(event.data.visible); needsFrame = true; }
  if (event.data.type !== "rpl-scene-params") return;
  const params = event.data.params ?? {};
  solverRegime = params.solver_regime || null;   // absent after an input: the last verdict is stale
  const next = readCase(params);
  try {
    if (built && geometryKey(next) === built.key) { clearTimeout(timer); apply(next); return; }
    pending = next;
    clearTimeout(timer);
    timer = setTimeout(() => { const c = pending; pending = null; apply(c); }, 90);
  } catch (error) {
    $("regime-title").textContent = "This case cannot be drawn";
    $("regime-detail").textContent = error.message;
  }
});

try {
  apply(current);
  await derleEszamansiz(S, root);
  $("scene").removeAttribute("aria-busy");
  document.documentElement.dataset.sceneReady = "1";
  if (parent !== window) parent.postMessage({ type: "rpl-scene-ready" }, location.origin);
  if (O.DISA) frame(); else requestAnimationFrame(tick);
} catch (error) {
  fail(`The flow could not be built: ${error.message}`);
}
// Handle for checks and media capture: still(t) draws the flow at time t (deterministic frames).
window.__nozzleFlow = { S, root, state: () => state, built: () => built, still(t) { flowTime = t; needsFrame = false; frame(); } };
