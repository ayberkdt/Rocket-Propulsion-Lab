/* scene-shell.mjs — shared runtime of the result-driven scene pages (stability-modes, blowdown-tank,
   regen-wall). Each page draws the calculator's own result with vendored Sunumatik parts; this module
   owns what they have in common:
     · renderer from roket_3b_ortak/sahne.mjs kurSahne (WebGL 2 check, orbit, resize)
     · the case: inside the workbench the host (scenes/host.mjs, data-scene-result) posts
       {type: "rpl-scene-params", params, result} after every solve; the page says "rpl-scene-ready"
       as soon as it can listen. Opened on its own (no parent page), it solves the URL's case itself.
     · pause: the button, a hidden frame ({type: "rpl-scene-visible"}), a hidden tab and reduced motion
       all stop the clock; a frame is then drawn only when something changed.
     · ?export=1&t=<s> draws one deterministic still (media capture). */
import { THREE, ortam, kurSahne, derleEszamansiz } from "../vendor/sunumatik/presets/roket_3b_ortak/sahne.mjs";

export { THREE };
export const O = ortam();
export const $ = (id) => document.getElementById(id);
const host = () => $("scene");

/** Fixed-precision number with thousands grouped (the workbench's en-US format). */
export const fmt = (value, digits = 0) =>
  Number(value).toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });

export function fail(message) {
  host().removeAttribute("aria-busy");
  host().querySelectorAll(".scene-card, .scene-button").forEach((node) => { node.hidden = true; });
  const note = document.createElement("p");
  note.className = "scene-error";
  note.setAttribute("role", "alert");
  note.textContent = message;
  host().append(note);
  if (parent !== window) parent.postMessage({ type: "rpl-scene-error", message }, location.origin);
}

/** POST to a workbench route; returns body.data or throws the route's message. */
export async function postJson(url, payload) {
  const response = await fetch(url, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
  });
  const body = await response.json();
  if (!response.ok) throw new Error(body?.error?.message || body?.error || "The calculation failed.");
  return body.data;
}

/** Renderer with the workbench scene defaults; null (and a plain message) without WebGL 2. */
export function makeRenderer(options = {}) {
  try {
    const S = kurSahne(host(), { DISA: O.DISA, ...options });
    host().querySelectorAll(".r3-hata").forEach((node) => node.remove());
    return S;
  } catch {
    fail("The 3D view needs WebGL 2. Turn on hardware acceleration in the browser; the charts beside it show the same result.");
    return null;
  }
}

/** Places the camera so the object fills the frame from direction dir (the legend card sits top
    left, so the object is shifted right by shift × its size). */
export function frameBox(S, object, dir, { margin = 1.25, shift = 0.08 } = {}) {
  object.updateMatrixWorld(true);
  let top = object; while (top.parent) top = top.parent;
  top.updateMatrixWorld(true);   // Box3.setFromObject does not update the parents' rotation
  const box = new THREE.Box3().setFromObject(object);
  const size = box.getSize(new THREE.Vector3()), centre = box.getCenter(new THREE.Vector3());
  const direction = new THREE.Vector3(...dir).normalize();
  const radius = 0.5 * size.length();
  const half = THREE.MathUtils.degToRad(S.kamera.fov / 2);
  const fit = Math.max(radius / Math.tan(half), radius / (Math.tan(half) * S.kamera.aspect));
  const right = new THREE.Vector3().crossVectors(new THREE.Vector3(0, 1, 0), direction).normalize();
  const target = centre.clone().addScaledVector(right, -shift * size.length());
  S.kamera.position.copy(target).addScaledVector(direction, margin * fit);
  S.kamera.near = Math.max(1e-3, 0.01 * fit); S.kamera.far = 100 * fit; S.kamera.updateProjectionMatrix();
  S.kontrol.target.copy(target);
  S.kontrol.minDistance = 0.3 * fit; S.kontrol.maxDistance = 6 * fit;
  S.kontrol.update();
  S.golgeKutusu?.(centre.toArray(), radius * 1.5);
}

/**
 * Runs a scene page.
 *   build(params, result)  builds the scene for one solved case (may be async); returns nothing
 *   solve(params)          standalone only: {params, result} for the URL's case (calls the workbench route);
 *                          params are the ones it solved with (URL over the page defaults), passed to build
 *   step(time)             advances the animation to scene time `time` (s)
 *   reframe()              re-fits the camera after a resize (while the user has not orbited)
 *   motionLabel            the pause button's noun ("Pause modes" / "Resume modes")
 */
export function runScene({ S, root, build, solve, step, reframe, motionLabel = "motion" }) {
  let time = O.t ?? 0, userPaused = false, visible = true, needsFrame = true, built = false, userOrbited = false;
  const draw = () => { if (!built) return; step(time); S.kontrol.update(); S.ciz(); };

  async function rebuild(params, result) {
    host().setAttribute("aria-busy", "true");
    if (built) $("readout").textContent = "Updating…";   // say so at once (Doherty)
    await build(params, result);
    await derleEszamansiz(S, root);
    built = true;
    needsFrame = true;
    host().removeAttribute("aria-busy");
    document.documentElement.dataset.sceneReady = "1";
    if (O.DISA) draw();
  }
  const report = (error) => { $("readout").textContent = error.message; host().removeAttribute("aria-busy"); };

  addEventListener("message", (event) => {
    if (event.origin !== location.origin || !event.data) return;
    if (event.data.type === "rpl-scene-visible") { visible = Boolean(event.data.visible); needsFrame = true; }
    if (event.data.type === "rpl-scene-params" && event.data.result) {
      rebuild(event.data.params ?? {}, event.data.result).catch(report);
    }
  });

  S.kontrol.addEventListener("change", () => { needsFrame = true; });
  S.kontrol.addEventListener("start", () => { userOrbited = true; });
  new ResizeObserver(() => {
    needsFrame = true;
    if (built && !userOrbited) requestAnimationFrame(() => { reframe(); if (O.DISA) draw(); });
  }).observe(host());

  const pause = $("pause");
  const label = () => { pause.textContent = `${userPaused ? "Resume" : "Pause"} ${motionLabel}`; };
  label();
  if (O.azHareket) pause.hidden = true;
  pause.addEventListener("click", () => {
    userPaused = !userPaused;
    pause.setAttribute("aria-pressed", String(userPaused));
    label();
  });

  const isRunning = () => built && visible && !document.hidden && !userPaused && !O.azHareket;
  let last = performance.now();
  function tick(now) {
    const dt = Math.min(0.05, Math.max(0, (now - last) / 1000));
    last = now;
    const running = isRunning();
    if (running) time += dt;
    if (running || needsFrame) { draw(); needsFrame = false; }
    requestAnimationFrame(tick);
  }
  if (!O.DISA) requestAnimationFrame(tick);

  const params = Object.fromEntries(O.q);
  if (parent !== window) {
    $("readout").textContent = "Waiting for the calculator's result…";
    parent.postMessage({ type: "rpl-scene-ready" }, location.origin);
  } else {
    $("readout").textContent = "Solving this case…";
    solve(params)
      .then((solved) => rebuild(solved.params ?? params, solved.result))
      .catch((error) => fail(`The view could not be built: ${error.message}`));
  }
  return {
    redraw() { needsFrame = true; if (O.DISA) draw(); },
    still(t) { time = t; draw(); },
    /** The clock's state, for checks: the scene draws only while `running`. */
    status: () => ({ built, visible, userPaused, hiddenDocument: document.hidden, reducedMotion: O.azHareket, running: isRunning(), time }),
  };
}
