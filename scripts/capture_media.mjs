/* capture_media.mjs — README screenshots and animation frames from the running workbench.

   Drives a headless Chromium-family browser (Edge or Chrome) over the DevTools protocol and
   waits on page state (scene ready, results filled) instead of fixed delays, so the shots are
   repeatable. WebGL runs on SwiftShader, so no GPU is needed.

     rocket-propulsion --port 8877            # or app.cmd; the workbench must be running
     node scripts/capture_media.mjs [--base http://127.0.0.1:8877] [--out docs/media] [--only name,…]

   Animation frames go to <out>/_frames/<name>/NNN.png; scripts/assemble_media.py turns them into
   animated WebP and removes the frames. Browser: $BROWSER, else the usual Edge/Chrome paths. */
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";

const args = Object.fromEntries(process.argv.slice(2).reduce((pairs, value, index, all) => {
  if (value.startsWith("--")) pairs.push([value.slice(2), all[index + 1]]);
  return pairs;
}, []));
const BASE = args.base ?? "http://127.0.0.1:8877";
const OUT = resolve(args.out ?? "docs/media");
const ONLY = args.only ? new Set(args.only.split(",")) : null;
const sleep = (ms) => new Promise((done) => setTimeout(done, ms));

function browserPath() {
  const candidates = [
    process.env.BROWSER,
    "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    "C:/Program Files/Microsoft/Edge/Application/msedge.exe",
    "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/microsoft-edge",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  ];
  const found = candidates.find((path) => path && existsSync(path));
  if (!found) throw new Error("No Edge or Chrome found; set BROWSER to its executable.");
  return found;
}

async function launch() {
  const profile = mkdtempSync(join(tmpdir(), "rpl-capture-"));
  const child = spawn(browserPath(), [
    "--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "--hide-scrollbars",
    "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--no-first-run", "--no-default-browser-check",
    "--window-size=1440,900", "about:blank",
  ], { stdio: "ignore" });
  const portFile = join(profile, "DevToolsActivePort");
  for (let i = 0; i < 100 && !existsSync(portFile); i++) await sleep(100);
  const port = readFileSync(portFile, "utf8").split("\n")[0].trim();
  const target = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
  const socket = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((done, fail) => { socket.onopen = done; socket.onerror = fail; });
  let serial = 0;
  const pending = new Map();
  socket.onmessage = (event) => {
    const message = JSON.parse(event.data);
    if (message.id && pending.has(message.id)) {
      const { done, fail } = pending.get(message.id);
      pending.delete(message.id);
      if (message.error) fail(new Error(`${message.error.message}`)); else done(message.result);
    }
  };
  const send = (method, params = {}) => new Promise((done, fail) => {
    const id = ++serial;
    pending.set(id, { done, fail });
    socket.send(JSON.stringify({ id, method, params }));
  });
  // The browser keeps its profile locked until it has exited; deleting right after kill()
  // fails and leaves hundreds of MB per run in the temp folder. Wait for the exit, then retry.
  const close = async () => {
    socket.close();
    const exited = new Promise((done) => child.once("exit", done));
    child.kill();
    await Promise.race([exited, sleep(5000)]);
    for (let attempt = 0; attempt < 10; attempt++) {
      try { rmSync(profile, { recursive: true, force: true }); return; } catch { await sleep(500); }
    }
    console.warn(`could not remove the browser profile ${profile}`);
  };
  return { send, close };
}

function page(send) {
  const evaluate = async (expression) => {
    const result = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (result.exceptionDetails) throw new Error(result.exceptionDetails.exception?.description ?? expression);
    return result.result.value;
  };
  return {
    evaluate,
    async open(url, width, height) {
      await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
      await send("Page.navigate", { url: BASE + url });
      await this.until("document.readyState === 'complete'", 30000);
    },
    async until(expression, timeout = 60000) {
      const start = Date.now();
      while (Date.now() - start < timeout) {
        if (await evaluate(`(() => { try { return Boolean(${expression}); } catch { return false; } })()`)) return;
        await sleep(250);
      }
      throw new Error(`timed out waiting for: ${expression}`);
    },
    async shot(file) {
      const { data } = await send("Page.captureScreenshot", { format: "png" });
      writeFileSync(file, Buffer.from(data, "base64"));
      console.log(`wrote ${file}`);
    },
  };
}

// Ready and not rebuilding (a solve that lands while the scene loads triggers one rebuild).
const sceneReady = (selector) => `(() => { const d = document.querySelector(${JSON.stringify(selector)})?.contentDocument;
  return d?.documentElement.dataset.sceneReady === '1' && !d.getElementById('scene').hasAttribute('aria-busy'); })()`;
const SCENE = "/scenes/nozzle-flow.html?export=1&t=2";

const SHOTS = {
  "workbench-overview": async (P) => {
    await P.open("/#genel-bakis", 1440, 900);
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
const P = page(send);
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
