/* nozzle-flow.mjs — 3D flow through the nozzle of the current case, built from this workbench's
   own results and drawn with the vendored Sunumatik layers (vendor/sunumatik, PROVENANCE.json):
     · geometry and GPU tables  ← /api/v1/nozzle-contour stations (scenes/nozzle-adapter.mjs)
     · regime, jet and plume    ← lule-model.mjs durum() with this case's γ, p_c and p_a
     · walls, flow tracers, Mach map, sonic surface, plume ← lule-motor.mjs, lule-akis-gpu.mjs, plum.mjs
   URL: ?area_ratio=&gamma=&throat_area_m2=&chamber_pressure_pa=&ambient_pressure_pa=&view=nozzle|plume
        &t=<s>&export=1 (deterministic still frame). The parent page may post
   {type: "rpl-scene-params", params} to rebuild and {type: "rpl-scene-visible", visible} to pause. */
import { THREE, ortam, kurSahne, derleEszamansiz } from "../vendor/sunumatik/presets/roket_3b_ortak/sahne.mjs";
import { malzemeler } from "../vendor/sunumatik/presets/roket_3b_ortak/malzeme.mjs";
import { plumKur } from "../vendor/sunumatik/presets/roket_3b_ortak/plum.mjs";
import { ortamBasinci } from "../vendor/sunumatik/presets/roket_motor_ortak/lule.mjs";
import { durum, sesCizgisi, sesKappa } from "../vendor/sunumatik/presets/roket_lule_akis_3b/lule-model.mjs";
import { motorKur } from "../vendor/sunumatik/presets/roket_lule_akis_3b/lule-motor.mjs";
import { akisKur, MACH_HARITASI, machHaritaT } from "../vendor/sunumatik/presets/roket_lule_akis_3b/lule-akis-gpu.mjs";
import { geometryFromContour, flowTables } from "./nozzle-adapter.mjs";

const $ = (id) => document.getElementById(id);
const O = ortam();
const query = O.q;
const REGIME = { vakum: "vacuum", az: "underexpanded", uyumlu: "ideally expanded", asiri: "overexpanded",
  ayrik: "overexpanded, flow separates (Summerfield)" };
// Regime verdicts of the workbench solvers (/api/v1/nozzle pressure_regime, nozzle-off-design regime).
const SOLVER_REGIME = { underexpanded: "underexpanded", overexpanded: "overexpanded", adapted: "ideally expanded",
  "ideally-expanded": "ideally expanded", "internal-normal-shock": "normal shock inside the nozzle (not drawn here)" };
const DEFAULTS = { area_ratio: 25, gamma: 1.22, throat_area_m2: 0.01, chamber_pressure_pa: 7e6, ambient_pressure_pa: 0 };
const VISUAL_THROAT_RADIUS = 0.1;   // the vendored cameras and wall details are laid out for rt = 0.1 m

function readParams(source) {
  const params = {};
  for (const [key, fallback] of Object.entries(DEFAULTS)) {
    const raw = source.get ? source.get(key) : source[key];
    const value = raw === null || raw === undefined || raw === "" ? NaN : Number(raw);
    params[key] = Number.isFinite(value) ? value : fallback;
  }
  params.view = (source.get ? source.get("view") : source.view) === "plume" ? "plume" : "nozzle";
  const regime = source.get ? source.get("solver_regime") : source.solver_regime;
  params.solverRegime = typeof regime === "string" && regime ? regime : null;
  return params;
}

/** Altitude (km) whose US 1976 pressure equals p_a; the vendored plume model is indexed by altitude. */
function altitudeFor(pressure) {
  if (!(pressure > 0)) return 86;
  if (pressure >= ortamBasinci(0)) return 0;
  let low = 0, high = 86;
  for (let i = 0; i < 50; i++) { const mid = 0.5 * (low + high); if (ortamBasinci(mid) > pressure) low = mid; else high = mid; }
  return 0.5 * (low + high);
}

async function fetchContour(params) {
  const response = await fetch("/api/v1/nozzle-contour", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      contour: "rao", throat_area_m2: params.throat_area_m2, area_ratio: params.area_ratio, gamma: params.gamma,
      half_angle_deg: 15, chamber_radius_ratio: 2.5, bell_length_fraction: 0.8, characteristic_count: 20,
      throat_angle_deg: 30, exit_angle_deg: 8, station_count: 161, axisymmetric_correction: true,
      include_exports: false, include_comparison: false, angular_segments: 32,
    }),
  });
  const body = await response.json();
  if (!response.ok) throw new Error(body?.error?.message || "The contour could not be computed.");
  return body.data;
}

function fail(message) {
  const host = $("scene");
  host.removeAttribute("aria-busy");
  host.querySelectorAll(".scene-card, .scene-button").forEach((node) => { node.hidden = true; });
  const note = document.createElement("p");
  note.className = "scene-error";
  note.setAttribute("role", "alert");
  note.textContent = message;
  host.append(note);
  parent.postMessage({ type: "rpl-scene-error", message }, location.origin);
}

/* ── colour scale (same map and log-symmetric range as the flow shaders) ── */
$("scale-bar").style.background = `linear-gradient(90deg, ${MACH_HARITASI.join(", ")})`;
for (const mach of [0.25, 0.5, 1, 2, 4]) {
  const tick = document.createElement("span");
  tick.style.left = `${machHaritaT(mach) * 100}%`;
  tick.textContent = mach === 1 ? "1 (sonic)" : String(mach);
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

let built = null;
let flowTime = O.t ?? 0;
let userPaused = false, visible = true, needsFrame = true;

function dispose() {
  if (!built) return;
  root.remove(built.motor.grup, built.flow.grup, built.plume.mesh);
  built.motor.dispose();
  built.flow.dispose();
  built.plume.mesh.geometry.dispose();
  built.plume.mesh.material.dispose();
  built = null;
}

/** Frames the flow path: injector face to exit plane (or into the near plume), height from the
    larger of chamber and exit radius; the schematic feed plumbing may spill out of frame. The
    engine sits right of centre so the legend card does not cover the throat. */
let userOrbited = false;
function placeCamera(geo, view) {
  const scale = root.scale.x;
  const start = (geo.xEnj - 0.35 * geo.rc) * scale;
  const end = (geo.L + (view === "plume" ? 7 : 0.5) * geo.re) * scale;
  const width = end - start, height = 2.6 * Math.max(geo.rc, geo.re) * scale;
  const half = THREE.MathUtils.degToRad(S.kamera.fov / 2);
  const fitWidth = (0.5 * width) / (Math.tan(half) * S.kamera.aspect);
  const fitHeight = (0.5 * height) / Math.tan(half);
  const distance = 1.9 * Math.max(fitWidth, fitHeight);   // perspective and the legend card: leave room around the engine
  const centre = 0.5 * (start + end) - 0.1 * width;
  const direction = new THREE.Vector3(-0.1, 0.3, 0.95).normalize();
  S.kamera.position.set(centre + direction.x * distance, direction.y * distance, direction.z * distance);
  S.kontrol.target.set(centre, 0, 0);
  S.kontrol.update();
  S.golgeKutusu([centre, 0, 0], 0.7 * width);
}

async function build(params) {
  if (built) {   // a rebuild takes about a second: say so at once (Doherty)
    $("readout").textContent = "Updating the flow…";
    $("scene").setAttribute("aria-busy", "true");
  }
  const data = await fetchContour(params);
  const geo = geometryFromContour(data);
  const g = params.gamma;
  const tables = flowTables(geo, data);
  dispose();
  root.scale.setScalar(VISUAL_THROAT_RADIUS / geo.rt);
  const motor = motorKur(THREE, materials, geo, { kesit: true, phiMerkez: 0.3 });
  const flow = akisKur(THREE, { tab: tables, geo, g, ses: sesCizgisi(geo, { g }), kappa: sesKappa(g), bas: motor.bas, aci: motor.aci });
  const plume = plumKur(THREE, { re: geo.re, uzunluk: geo.re * 24, uzunlukMaks: geo.re * 64, yakit: "kerolox", parlak: 0.17, adim: 64 });
  plume.mesh.position.y = -geo.L;
  root.add(motor.grup, flow.grup, plume.mesh);
  const state = durum(geo, { h: altitudeFor(params.ambient_pressure_pa), g, pc: params.chamber_pressure_pa });
  flow.durumAyarla(state);
  flow.gorunum({ iz: 1, harita: params.view === "plume" ? 0 : 0.8, ses: 0.6, ayrilma: 1 });
  built = { geo, motor, flow, plume, state, data, view: params.view };
  placeCamera(geo, params.view);
  const exitMach = data.stations[data.stations.length - 1].mach;
  // p_a = 0 is drawn at 86 km (top of US 1976), the closest state the vendored plume model takes
  // The calculator's verdict wins when it sent one; otherwise the scene model's (Summerfield) regime.
  const verdict = params.solverRegime
    ? `solver: ${SOLVER_REGIME[params.solverRegime] ?? params.solverRegime.replaceAll("-", " ")}`
    : REGIME[state.tur] ?? state.tur;
  // Design exit pressure from the API stations (isentropic p/p0 at the exit plane); the scene model
  // is indexed by altitude and clamps p_a above 1 atm to sea level, so its own ratio is not shown.
  const exitPressure = data.stations[data.stations.length - 1].pressure_total_ratio * params.chamber_pressure_pa;
  const regime = params.ambient_pressure_pa > 0
    ? `pₑ/pₐ ${Number((exitPressure / params.ambient_pressure_pa).toPrecision(3))} · ${verdict}`
    : "vacuum (pₐ = 0)";
  $("readout").textContent = `ε ${geo.eps.toFixed(1)} · Mₑ ${exitMach.toFixed(2)} · ${regime}`;
  await derleEszamansiz(S, root);
  needsFrame = true;
  $("scene").removeAttribute("aria-busy");
  document.documentElement.dataset.sceneReady = "1";
  parent.postMessage({ type: "rpl-scene-ready" }, location.origin);
}

function frame() {
  if (!built) return;
  built.flow.zaman(flowTime);
  built.plume.guncelle(built.state.plum, { zaman: flowTime });
  S.kontrol.update();
  S.ciz();
}

/* Loop: time runs only when visible, not paused by the user and motion is allowed; otherwise a
   frame is drawn only when something changed (orbit, resize, rebuild). */
let last = performance.now();
S.kontrol.addEventListener("change", () => { needsFrame = true; });
S.kontrol.addEventListener("start", () => { userOrbited = true; });
new ResizeObserver(() => {
  needsFrame = true;
  // keep the framing while the user has not moved the camera (kurSahne updates the aspect first)
  if (built && !userOrbited) requestAnimationFrame(() => {
    placeCamera(built.geo, built.view);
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
if (O.azHareket) { pause.hidden = true; }
pause.addEventListener("click", () => {
  userPaused = !userPaused;
  pause.setAttribute("aria-pressed", String(userPaused));
  pause.textContent = userPaused ? "Resume flow" : "Pause flow";
});

addEventListener("message", (event) => {
  if (event.origin !== location.origin || !event.data) return;
  if (event.data.type === "rpl-scene-visible") { visible = Boolean(event.data.visible); needsFrame = true; }
  if (event.data.type === "rpl-scene-params") {
    build(readParams(event.data.params)).catch((error) => {
      $("readout").textContent = error.message;
      $("scene").removeAttribute("aria-busy");
    });
  }
});

build(readParams(query))
  .then(() => {
    if (O.DISA) { frame(); return; }
    requestAnimationFrame(tick);
  })
  .catch((error) => fail(`The flow could not be built: ${error.message}`));
// Handle for checks and media capture: still(t) draws the flow at time t (deterministic frames).
window.__nozzleFlow = { S, root, state: () => built, still(t) { flowTime = t; needsFrame = false; frame(); } };
