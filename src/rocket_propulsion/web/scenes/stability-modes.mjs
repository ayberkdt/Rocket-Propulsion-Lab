/* stability-modes.mjs — the acoustic modes of this case's chamber in 3D, drawn the way the vendored
   roket_motor_kararsizlik scene draws them (field on the wall, the injector face and an axial cut;
   diverging colour, dark nodes) but fed the calculator's result instead of its fixed chamber:
     · radius and length  ← the solved form (chamber_radius_m, chamber_length_m)
     · modes, f, s_mn, a  ← /api/v1/combustion-stability (scenes/stability-adapter.mjs)
   The vendored page is one script with its chamber built in, so its parts are reused instead:
   besselJ (roket_motor_ortak/fizik.mjs), latheGeoY (core/geometry-axis.mjs), the renderer
   (roket_3b_ortak/sahne.mjs) and its diverging palette (datawiz gece "iraksak", checked again here). */
import { THREE, $, O, fmt, makeRenderer, frameBox, runScene, postJson } from "./scene-shell.mjs";
import { latheGeoY } from "../vendor/sunumatik/presets/core/geometry-axis.mjs";
import { modesFromResult, pressureField, describeNodes } from "./stability-adapter.mjs";

// Diverging scale of roket_motor_kararsizlik/kararsizlik.mjs (IRAKSAK): −1 blue · 0 dark grey (node) · +1 orange.
const DIVERGING = ["#badbff", "#67b7ff", "#3991d3", "#226d9e", "#1f4a65", "#292b2e", "#633927", "#995035", "#cc6c4e", "#f79077", "#fdcabf"];
const STOPS = DIVERGING.map((hex) => new THREE.Color(hex));
const VISUAL_HZ = 0.6;
// A standing transverse mode has no preferred angle (the cylinder is symmetric): it is drawn turned so
// that a pressure antinode lies in the axial cut plane (θ = ±π/2) instead of a node.
const ORIENTATION = Math.PI / 2;   // the vendored scene's slowed oscillation (real period is in the readout)
const DEFAULTS = { propellant_pair: "LOX_CH4", contraction_ratio: "3", chamber_radius_m: "0.1", chamber_length_m: "0.3",
  oxidizer_drop_fraction: "0.2", fuel_drop_fraction: "0.2", combustion_time_lag_s: "0.0008" };

function colour(value, target) {
  const u = (Math.max(-1, Math.min(1, value)) + 1) * 5, i = Math.min(9, Math.floor(u));
  return target.copy(STOPS[i]).lerp(STOPS[i + 1], u - i);
}
$("scale-bar").style.background = `linear-gradient(90deg, ${DIVERGING.join(", ")})`;

const S = makeRenderer({ arkaPlan: "uzay", pozlama: 1.0, bloom: { guc: 0.15, esik: 1.6, diz: 0.4 } });
if (!S) throw new Error("WebGL unavailable");
const root = new THREE.Group();
root.rotation.z = Math.PI / 2;   // engine axis horizontal: injector face left, nozzle right
S.scene.add(root);

const materials = {
  field: new THREE.MeshBasicMaterial({ vertexColors: true, side: THREE.DoubleSide, toneMapped: false }),
  shell: new THREE.MeshStandardMaterial({ color: 0xa9aeb8, metalness: 0.8, roughness: 0.35, transparent: true, opacity: 0.14, depthWrite: false, side: THREE.DoubleSide }),
  metal: new THREE.MeshStandardMaterial({ color: 0x8d939e, metalness: 0.8, roughness: 0.4 }),
};

/** Grid surface whose vertices carry (r/rc, θ, z/L) for the field. */
function grid(nu, nv, place) {
  const position = [], meta = [], index = [];
  for (let i = 0; i <= nu; i++) for (let j = 0; j <= nv; j++) {
    const k = place(i / nu, j / nv);
    position.push(k[0], k[1], k[2]); meta.push(k[3], k[4], k[5]);
  }
  for (let i = 0; i < nu; i++) for (let j = 0; j < nv; j++) {
    const a = i * (nv + 1) + j, b = a + 1, c = a + nv + 1, d = c + 1;
    index.push(a, c, b, b, c, d);
  }
  const g = new THREE.BufferGeometry();
  g.setAttribute("position", new THREE.Float32BufferAttribute(position, 3));
  g.setAttribute("color", new THREE.Float32BufferAttribute(new Float32Array(position.length), 3));
  g.setIndex(index);
  g.userData.meta = new Float32Array(meta);
  return g;
}

let current = null;   // {rc, L, surfaces, group, modes, mode, field, radialCache}

function dispose() {
  if (!current) return;
  root.remove(current.group);
  current.group.traverse((node) => node.geometry?.dispose());
  current = null;
}

function buildChamber(rc, L, contraction) {
  const group = new THREE.Group();
  const rt = rc / Math.sqrt(Math.max(1.05, contraction));   // throat radius from A_c/A* (nozzle entrance only)
  const nozzleLength = 1.1 * (rc - rt) + 0.4 * rc;
  /* wall: three quarters, open toward the camera (+z); injector face at y = 0, chamber along −y */
  const t0 = Math.PI / 4, span = Math.PI * 1.5;
  const wall = grid(160, 48, (u, v) => { const th = t0 + span * u, z = v * L; return [rc * Math.sin(th), -z, rc * Math.cos(th), 1, th, v]; });
  const face = grid(160, 28, (u, v) => { const th = u * 2 * Math.PI, r = v * rc; return [r * Math.sin(th), 0.0005 * rc, r * Math.cos(th), v, th, 0]; });
  const cut = grid(64, 48, (u, v) => { const x = (2 * u - 1) * rc; return [x, -v * L, 0, Math.abs(x) / rc, x >= 0 ? Math.PI / 2 : -Math.PI / 2, v]; });
  const surfaces = [wall, face, cut];
  for (const g of surfaces) group.add(new THREE.Mesh(g, materials.field));
  /* transparent shell and the converging entrance of the nozzle (schematic) */
  const gap = 0.06 * rc, profile = [[0, rc + gap], [L, rc + gap]];
  for (let i = 0; i <= 16; i++) { const u = i / 16; profile.push([L + u * nozzleLength, rc + gap - (rc - rt) * (1 - Math.cos(u * Math.PI)) / 2]); }
  group.add(new THREE.Mesh(latheGeoY(profile.map(([z, r]) => new THREE.Vector2(r, -z)), 96), materials.shell));
  const entrance = latheGeoY(Array.from({ length: 17 }, (_, i) => {
    const u = i / 16;
    return new THREE.Vector2(rc - (rc - rt) * (1 - Math.cos(u * Math.PI)) / 2 + 0.02 * rc, -(L + u * nozzleLength));
  }), 96, Math.PI / 4, Math.PI * 1.5);
  group.add(new THREE.Mesh(entrance, materials.metal));
  for (const y of [0, -L]) {
    const ring = new THREE.Mesh(new THREE.TorusGeometry(rc + gap, 0.02 * rc, 8, 128), materials.metal);
    ring.geometry.rotateX(Math.PI / 2); ring.position.y = y; group.add(ring);
  }
  root.add(group);
  return { group, surfaces, nozzleLength };
}

function paint(phase) {
  if (!current) return;
  const { surfaces, mode } = current, c = new THREE.Color();
  for (const g of surfaces) {
    const meta = g.userData.meta, out = g.attributes.color.array, n = meta.length / 3;
    const key = `${g.uuid}:${mode.name}`;
    let spatial = current.cache.get(key);
    if (!spatial) {   // the shape does not change with time: cache it per surface and mode
      spatial = new Float32Array(n);
      for (let i = 0; i < n; i++) spatial[i] = current.field(meta[i * 3], meta[i * 3 + 1] - ORIENTATION, meta[i * 3 + 2], 0);
      current.cache.set(key, spatial);
    }
    const scale = Math.cos(phase);
    for (let i = 0; i < n; i++) { colour(spatial[i] * scale, c); out[i * 3] = c.r; out[i * 3 + 1] = c.g; out[i * 3 + 2] = c.b; }
    g.attributes.color.needsUpdate = true;
  }
}

function frameCamera() {
  if (!current) return;
  frameBox(S, current.group, [-0.6, 0.45, 1], { margin: 1.05, shift: 0.06 });
}

function readout() {
  const { mode, modes, total, rc, L, sound } = current;
  $("readout").textContent = `${mode.name} · ${fmt(mode.frequency)} Hz · a ${fmt(sound)} m/s · rc ${fmt(rc * 100, 1)} cm · L ${fmt(L * 100, 1)} cm`;
  $("detail").textContent = `${describeNodes(mode, L)} · ${modes.length} lowest of ${total} modes`;
  $("scene").setAttribute("aria-label", `${mode.name} mode at ${fmt(mode.frequency)} Hz. Colour is the pressure fluctuation; dark bands are nodes.`);
}

function choose(name) {
  current.mode = current.modes.find((mode) => mode.name === name) ?? current.modes[0];
  current.field = pressureField(current.mode);
  for (const input of $("modes").querySelectorAll("input")) input.checked = input.defaultChecked = input.value === current.mode.name;
  readout();
  paint(0);
  shell.redraw();
}

function renderChoices() {
  const box = $("modes");
  box.querySelectorAll("label").forEach((node) => node.remove());
  for (const mode of current.modes) {
    const label = document.createElement("label");
    const input = Object.assign(document.createElement("input"), { type: "radio", name: "mode", value: mode.name });
    input.checked = input.defaultChecked = mode === current.mode;   // attribute too: the choice is visible in the DOM
    input.addEventListener("change", () => choose(mode.name));
    const text = document.createElement("span");
    text.textContent = `${mode.name} · ${fmt(mode.frequency)} Hz`;
    label.append(input, text);
    box.append(label);
  }
  box.hidden = false;
}

function build(params, result) {
  const rc = Number(params.chamber_radius_m), L = Number(params.chamber_length_m);
  if (!(rc > 0 && L > 0)) throw new Error("The chamber radius and length must be positive.");
  const modes = modesFromResult(result);
  const keep = current?.mode?.name;
  dispose();
  const chamber = buildChamber(rc, L, Number(params.contraction_ratio) || 3);
  current = { ...chamber, rc, L, modes, total: result.modes.length, sound: result.chamber.sound_speed_m_s, cache: new Map() };
  current.mode = modes.find((mode) => mode.name === keep) ?? modes[0];
  current.field = pressureField(current.mode);
  renderChoices();
  readout();
  frameCamera();
  paint(0);
}

const shell = runScene({
  S, root, build, reframe: frameCamera, motionLabel: "modes",
  solve: async (url) => { const params = { ...DEFAULTS, ...url }; return { params, result: await postJson("/api/v1/combustion-stability", params) }; },
  step: (time) => paint(2 * Math.PI * VISUAL_HZ * (O.DISA ? (O.t ?? 0.1) : time)),
});
// Handle for checks and media capture.
window.__stabilityModes = { S, root, state: () => current, choose, still: shell.still, status: shell.status };
