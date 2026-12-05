/* regen-wall.mjs — the regen section of the vendored roket_motor_3b scene, fed this case:
     · contour and channel geometry   ← /api/v1/regen-chamber stations (radius, channel width and
                                        height, hot-wall thickness) and the solved channel count
     · gas-face colour                ← the stations' hot-wall temperature (scenes/regen-adapter.mjs)
     · liner, lands, jacket, coolant  ← roket_3b_ortak/parca/yanma.mjs kurKanalDilimi (vendored)
   Colour: roket_motor_ortak/renk.mjs sicaklikRengi, the log-T scale centred on 300 K of the vendored
   regen page (datawiz palette check repeated for this view). */
import { THREE, $, O, fmt, makeRenderer, frameBox, runScene, postJson } from "./scene-shell.mjs";
import { malzemeler } from "../vendor/sunumatik/presets/roket_3b_ortak/malzeme.mjs";
import { kurKanalDilimi } from "../vendor/sunumatik/presets/roket_3b_ortak/parca/yanma.mjs";
import { AKIS_RENK } from "../vendor/sunumatik/presets/roket_3b_ortak/parca/temel.mjs";
import { sicaklikRengi, sicaklikDegradesi } from "../vendor/sunumatik/presets/roket_motor_ortak/renk.mjs";
import { wallFromResult, hotWallAt, sliceAngle } from "./regen-adapter.mjs";

const LAYER_SCALE = 3;   // kurKanalDilimi's radial exaggeration (buyut), said in the legend
const DEFAULTS = { propellant_pair: "LOX_CH4", coolant: "methane", chamber_pressure_pa: "7000000", channel_count: "100", wall_material: "grcop-84" };
const COOLANT_COLOUR = { methane: AKIS_RENK.ch4, parahydrogen: AKIS_RENK.lh2 };
// vertex colours are linear: convert the sRGB scale (as the vendored regen section does)
const linear = (c) => (c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4);

/* colour scale: same map and log range (20–3600 K) as the gas face */
$("scale-bar").style.background = sicaklikDegradesi();
const logPosition = (T) => (Math.log(T) - Math.log(20)) / (Math.log(3600) - Math.log(20));
for (const T of [100, 300, 1000, 3000]) {
  const tick = document.createElement("span");
  tick.style.left = `${logPosition(T) * 100}%`;
  tick.textContent = T.toLocaleString("en-US");
  $("scale-ticks").append(tick);
}

const S = makeRenderer({ arkaPlan: "studyo", pozlama: 1.05, ortamGuc: 2.0, bloom: { guc: 0.3, esik: 1.5, diz: 0.4 } });
if (!S) throw new Error("WebGL unavailable");
const materials = malzemeler(THREE);
const root = new THREE.Group();
root.rotation.z = -Math.PI / 2;   // axis horizontal, injector left, nozzle right; camera above the gas face, so the liner and jacket edge show too
S.scene.add(root);

let slice = null, wall = null;

function dispose() {
  if (!slice) return;
  root.remove(slice);
  slice.traverse((node) => node.geometry?.dispose?.());
  slice = null;
}

function frameCamera() { if (slice) frameBox(S, slice, [0.2, 0.75, -0.65], { margin: 0.9, shift: 0.08 }); }

function build(params, result) {
  wall = wallFromResult(result, params.channel_count);
  dispose();
  slice = kurKanalDilimi(THREE, materials, {
    ic: wall.contour, tur: "kanal", N: wall.N, w: wall.width, h: wall.height, t: wall.wall,
    akisRenk: COOLANT_COLOUR[params.coolant] ?? AKIS_RENK.ch4, detay: "yuksek", aci: sliceAngle(wall.N), buyut: LAYER_SCALE,
  });
  slice.userData.kesit?.(true);   // cut faces drawn, as the vendored regen section does
  slice.userData.parcalar.yuzeyRenk((y) => sicaklikRengi(hotWallAt(wall, y), true).map((v) => linear(v / 255)));
  root.add(slice);
  frameCamera();
  const mm = (x) => fmt(x * 1000, 1);
  const hottestX = wall.xs[wall.hottest] * 1000, peakQ = wall.flux[wall.peakFlux];
  $("readout").textContent = `Hot wall max ${fmt(wall.maximum)} K at x ${fmt(hottestX)} mm · limit ${fmt(wall.limit)} K · q peak ${fmt(peakQ / 1e6, 1)} MW/m²`;
  $("detail").textContent = `${wall.N} channels ${mm(wall.width)} × ${mm(wall.height)} mm · hot wall ${mm(wall.wall)} mm${wall.uniformChannels ? "" : " (throat values)"} · coolant ${fmt(wall.coolant[wall.coolant.length - 1])} → ${fmt(wall.coolant[0])} K`;
  $("scene").setAttribute("aria-label", `Cooled wall slice: hottest gas face ${fmt(wall.maximum)} K at x = ${fmt(hottestX)} mm, against a ${fmt(wall.limit)} K material limit; ${wall.N} channels.`);
}

const shell = runScene({
  S, root, build, reframe: frameCamera, motionLabel: "coolant",
  solve: async (url) => { const params = { ...DEFAULTS, ...url }; return { params, result: await postJson("/api/v1/regen-chamber", params) }; },
  step: (time) => slice?.userData.ayarla({ t: O.DISA ? (O.t ?? 0) : time, akis: 1 }),
});
// Handle for checks and media capture.
window.__regenWall = { S, root, wall: () => wall, still: shell.still, status: shell.status };
