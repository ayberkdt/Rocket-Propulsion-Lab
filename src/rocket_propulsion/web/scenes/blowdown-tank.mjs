/* blowdown-tank.mjs — the blowdown section of the vendored roket_tank_3b scene, fed this burn:
     · tank volume and blowdown ratio  ← the API inputs (initial ullage, propellant mass and density)
     · fill state over time            ← the API history (ullage volume, remaining mass, p, F)
       through scenes/blowdown-adapter.mjs
     · tank, diaphragm, ports, mounts  ← roket_3b_ortak/parca/tank.mjs kurBlowdownTanki (vendored)
   The vendored part is built at its own 0.25 m radius (its ports and brackets are sized for it) and
   scaled to the sphere of the computed volume; its fill state is dimensionless (f, B). */
import { THREE, $, fmt, makeRenderer, frameBox, runScene, postJson } from "./scene-shell.mjs";
import { malzemeler } from "../vendor/sunumatik/presets/roket_3b_ortak/malzeme.mjs";
import { kurBlowdownTanki } from "../vendor/sunumatik/presets/roket_3b_ortak/parca/tank.mjs";
import { tankFromResult, stateAt, burnTime } from "./blowdown-adapter.mjs";

const VENDORED_RADIUS = 0.25;   // kurBlowdownTanki's default inner radius
const DEFAULTS = { initial_pressure_pa: "2000000", minimum_supply_pressure_pa: "1000000", initial_propellant_mass_kg: "10",
  initial_ullage_volume_m3: "0.01", delivered_thrust_n: "100" };
const CUTOFF = { minimum_supply_pressure: "lowest feed pressure", propellant_reserve: "propellant reserve",
  tank_reserve: "tank reserve", maximum_duration: "maximum duration", target_reached: "target reached" };

const S = makeRenderer({ arkaPlan: "studyo", pozlama: 1.05, ortamGuc: 2.4, bloom: { guc: 0.3, esik: 1.5, diz: 0.4 } });
if (!S) throw new Error("WebGL unavailable");
const materials = malzemeler(THREE);
const root = new THREE.Group();
S.scene.add(root);

let tankPart = null, tank = null, lastShown = -1;
const vendoredPart = () => {
  if (!tankPart) {
    tankPart = kurBlowdownTanki(THREE, materials, { ri: VENDORED_RADIUS, tur: "diyafram" });
    tankPart.userData.kesit(true);   // half section: diaphragm, gas and liquid visible
    root.add(tankPart);
  }
  return tankPart;
};

function frameCamera() { if (tankPart) frameBox(S, tankPart, [0.55, 0.25, 1], { margin: 0.8, shift: 0.1 }); }

function show(state) {
  const percent = (100 * state.time) / tank.duration;
  $("readout").textContent = `t ${fmt(state.time, 1)} s of ${fmt(tank.duration, 1)} s · p ${fmt(state.pressure / 1e6, 3)} MPa · F ${fmt(state.thrust, 1)} N`;
  $("detail").textContent = `${fmt(state.mass, 2)} kg left · gas ${fmt(state.gas * 1000, 1)} L of ${fmt(tank.volume * 1000, 1)} L · ${Math.round(percent)} % of the burn`;
}

function build(params, result) {
  tank = tankFromResult(result);
  const part = vendoredPart();
  root.scale.setScalar(tank.radius / VENDORED_RADIUS);
  part.userData.ayarla({ f: 0, B: tank.ratio, t: 0 });
  frameCamera();
  const cutoff = CUTOFF[tank.cutoff] ?? tank.cutoff ?? "end of history";
  $("scene").setAttribute("aria-label", `Spherical tank of ${fmt(tank.volume * 1000, 1)} L, diameter ${fmt(2 * tank.radius * 1000)} mm; the burn lasts ${fmt(tank.duration, 1)} s and stops at the ${cutoff}.`);
  lastShown = -1;
  step(0);
}

function step(displayTime) {
  if (!tank) return;
  const state = stateAt(tank, burnTime(tank, displayTime));
  tankPart.userData.ayarla({ f: state.drained, B: tank.ratio, t: displayTime });
  const now = performance.now();
  if (now - lastShown > 150 || state.time === tank.duration) { show(state); lastShown = now; }   // text at ~7 Hz, not every frame
}

const shell = runScene({
  S, root, build, step, reframe: frameCamera, motionLabel: "burn",
  solve: async (url) => { const params = { ...DEFAULTS, ...url }; return { params, result: await postJson("/api/v1/transient/blowdown", params) }; },
});
// Handle for checks and media capture.
window.__blowdownTank = { S, root, tank: () => tank, stateAt: (t) => tank && stateAt(tank, t), still: shell.still, status: shell.status };
