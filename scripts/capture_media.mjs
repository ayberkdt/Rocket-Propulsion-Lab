/* capture_media.mjs — README screenshots and animation frames from the running workbench.

   Drives a headless Chromium-family browser (Edge or Chrome) over the DevTools protocol and
   waits on page state (scene ready, results filled) instead of fixed delays, so the shots are
   repeatable. WebGL runs on SwiftShader, so no GPU is needed.

     rocket-propulsion --port 8877            # or app.cmd; the workbench must be running
     node scripts/capture_media.mjs [--base http://127.0.0.1:8877] [--out docs/media] [--only name,…]

   Animation frames go to <out>/_frames/<name>/NNN.png; scripts/assemble_media.py turns them into
   animated WebP and removes the frames. Browser: $BROWSER, else the usual Edge/Chrome paths. */
import { mkdirSync } from "node:fs";
import { join, resolve } from "node:path";
import { launch, page, sleep } from "./chromium.mjs";

const args = Object.fromEntries(process.argv.slice(2).reduce((pairs, value, index, all) => {
  if (value.startsWith("--")) pairs.push([value.slice(2), all[index + 1]]);
  return pairs;
}, []));
const BASE = args.base ?? "http://127.0.0.1:8877";
const OUT = resolve(args.out ?? "docs/media");
const ONLY = args.only ? new Set(args.only.split(",")) : null;
// Ready and not rebuilding (a solve that lands while the scene loads triggers one rebuild).
const sceneReady = (selector) => `(() => { const d = document.querySelector(${JSON.stringify(selector)})?.contentDocument;
  return d?.documentElement.dataset.sceneReady === '1' && !d.getElementById('scene').hasAttribute('aria-busy'); })()`;
const SCENE = "/scenes/nozzle-flow.html?export=1&t=2";

const SHOTS = {
  "workbench-overview": async (P) => {
    await P.open("/#genel-bakis", 1440, 900);
    await P.until("document.documentElement.dataset.shellReady === 'true'");
    await P.evaluate("document.querySelector('.hero-panel').scrollIntoView({ block: 'center', behavior: 'instant' })");
    await P.until(`${sceneReady(".hero-figure iframe")} && document.getElementById('hero-thrust').textContent !== '—'`);
    // two frames before the capture, or it can mix stale tiles (the shell drawn twice)
    await P.evaluate("new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => done(true))))");
    await sleep(1500);
  },
  "workbench-nozzle-3d": async (P) => {
    await P.open("/#nozzle", 1440, 1000);
    await P.until(`${sceneReady('[data-scene-form="nozzle-form"] iframe')} && document.querySelector('#nozzle .results-panel')?.dataset.stale === 'false'`);
    await sleep(1500);
  },
  "workbench-off-design": async (P) => {
    await P.open("/#nozzle", 1440, 1000);
    await P.until(sceneReady('[data-scene-form="nozzle-form"] iframe'));
    await P.evaluate(`(() => {
      [...document.querySelectorAll('#nozzle .pane-tabs [role=tab]')].find((tab) => tab.textContent.includes('Off-design')).click();
      return true; })()`);
    await P.until(sceneReady('[data-scene-form="off-design-nozzle-form"] iframe'), 180000);
    await sleep(1500);
  },
  "workbench-sources": async (P) => {
    await P.open("/#nozzle", 1440, 1100);
    await P.until("document.querySelector('#nozzle-form > .model-sources')");
    await P.evaluate(`(() => {
      [...document.querySelectorAll('#nozzle .pane-tabs [role=tab]')].find((tab) => tab.textContent.includes('Off-design')).click();
      return true; })()`);
    await P.until("document.querySelector('#off-design-nozzle-form > .model-sources')");
    await P.evaluate(`(() => { const panel = document.querySelector('#off-design-nozzle-form > .model-sources');
      panel.open = true; panel.closest('form').scrollIntoView({ block: 'start' }); window.scrollBy(0, -16); return true; })()`);
    // two frames after the scroll, or the capture can mix stale tiles (the shell drawn twice)
    await P.evaluate("new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => done(true))))");
    await sleep(1500);
  },
  "scene-plume-0km": async (P) => {
    await P.open(`${SCENE}&view=plume&area_ratio=20&ambient_pressure_pa=101325`, 1200, 675);
    await P.until("document.documentElement.dataset.sceneReady === '1'");
    await sleep(500);
  },
  "scene-plume-10km": async (P) => {
    await P.open(`${SCENE}&view=plume&area_ratio=20&ambient_pressure_pa=26500`, 1200, 675);
    await P.until("document.documentElement.dataset.sceneReady === '1'");
    await sleep(500);
  },
  "scene-plume-vacuum": async (P) => {
    await P.open(`${SCENE}&view=plume&area_ratio=20&ambient_pressure_pa=0`, 1200, 675);
    await P.until("document.documentElement.dataset.sceneReady === '1'");
    await sleep(500);
  },
};

const ANIMATIONS = {
  // 36 frames, 1/18 s of flow time apart: a 2 s loop at 18 fps
  "anim-nozzle-flow": { url: `${SCENE}&area_ratio=20&ambient_pressure_pa=101325`, width: 960, height: 540, frames: 36, step: 1 / 18 },
};

const { send, close } = await launch();
const P = page(send, BASE);
mkdirSync(OUT, { recursive: true });
try {
  for (const [name, setup] of Object.entries(SHOTS)) {
    if (ONLY && !ONLY.has(name)) continue;
    await setup(P);
    await P.shot(join(OUT, `${name}.png`));
  }
  for (const [name, spec] of Object.entries(ANIMATIONS)) {
    if (ONLY && !ONLY.has(name)) continue;
    const folder = join(OUT, "_frames", name);
    mkdirSync(folder, { recursive: true });
    await P.open(spec.url, spec.width, spec.height);
    await P.until("document.documentElement.dataset.sceneReady === '1'");
    for (let k = 0; k < spec.frames; k++) {
      await P.evaluate(`window.__nozzleFlow.still(${k * spec.step})`);
      await sleep(60);
      await P.shot(join(folder, `${String(k).padStart(3, "0")}.png`));
    }
  }
} finally {
  await close();
}
