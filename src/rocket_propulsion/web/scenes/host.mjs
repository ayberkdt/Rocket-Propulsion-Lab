/* host.mjs — mounts the workbench's 3D scene pages (scenes/*.html) inside calculator figures.

   Markup: <figure data-scene="nozzle-flow" data-scene-form="nozzle-form">…<div class="scene-frame"></div></figure>
   or data-scene-params='{"area_ratio": 25, …}' for a fixed case (overview hero).
   data-scene-result: the scene draws the calculator's own result (stability modes, blowdown history,
   regen stations) instead of solving again; the host keeps the last solved case (the form fields at
   solve time plus the API result) and posts it as {params, result}.
     · lazy: the iframe (and three.js) loads only when the frame first becomes visible
     · live: every input in data-scene-form is posted to the scene (40 ms after the last keystroke),
       and the solver's regime verdict after every solve
     · paused while scrolled out or in a hidden view/tab (the scene draws nothing then)
     · no WebGL 2: no iframe; a [data-scene-fallback] sibling (2D view) stays and one line says why */

const SCENE_FIELDS = ["area_ratio", "gamma", "throat_area_m2", "chamber_pressure_pa", "chamber_temperature_k",
  "gas_constant_j_kg_k", "ambient_pressure_pa"];

const webgl2 = (() => {
  try { return Boolean(document.createElement("canvas").getContext("webgl2")); } catch { return false; }
})();

function paramsFromForm(form, all = false) {
  const params = {};
  if (all) {
    for (const [name, value] of new FormData(form)) if (typeof value === "string" && value.trim() !== "") params[name] = value.trim();
    return params;
  }
  for (const name of SCENE_FIELDS) {
    const field = form.elements.namedItem(name);
    if (field && field.value.trim() !== "") params[name] = field.value.trim();
  }
  return params;
}

/** Replaces the dark 3D frame with one plain line (no WebGL 2). */
function note(frame, text) {
  frame.replaceWith(Object.assign(document.createElement("p"), { className: "scene-note", textContent: text }));
}

function mount(figure) {
  const frame = figure.querySelector(".scene-frame");
  const fallback = figure.querySelector("[data-scene-fallback]");
  const form = figure.dataset.sceneForm ? document.getElementById(figure.dataset.sceneForm) : null;
  const fixed = figure.dataset.sceneParams ? JSON.parse(figure.dataset.sceneParams) : null;
  if (!frame) return;
  if (!webgl2) {
    fallback?.toggleAttribute("hidden", false);
    note(frame, figure.dataset.sceneNote
      || "The 3D view needs WebGL 2 (hardware acceleration). The 2D view shows the same contour.");
    return;
  }
  fallback?.toggleAttribute("hidden", true);
  let solverRegime = null;   // the calculator's own regime verdict, shown in the scene readout
  const fromResult = "sceneResult" in figure.dataset;
  let solved = null;      // {params, result} of the last solve (data-scene-result figures)
  let delivered = null;   // the solved case the scene has already received
  const sendSolved = () => {
    if (!solved || solved === delivered) return;
    delivered = solved;
    post({ type: "rpl-scene-params", params: solved.params, result: solved.result });
  };
  const params = () => ({
    ...(fixed ?? {}), ...(form ? paramsFromForm(form, fromResult) : {}),
    ...(solverRegime ? { solver_regime: solverRegime } : {}),
  });
  let iframe = null;
  let loaded = "";   // last case sent to the scene
  let ready = false;
  const post = (message) => iframe?.contentWindow?.postMessage(message, location.origin);

  const observer = new IntersectionObserver(([entry]) => {
    const visible = entry.isIntersecting;
    if (visible && !iframe) {
      iframe = document.createElement("iframe");
      iframe.title = figure.querySelector("figcaption")?.textContent.trim() || "3D view";
      loaded = JSON.stringify(params());
      iframe.src = `/scenes/${figure.dataset.scene}.html?${new URLSearchParams(params())}`;
      frame.replaceChildren(iframe);
    }
    post({ type: "rpl-scene-visible", visible });
  }, { threshold: 0.05 });
  observer.observe(frame);

  addEventListener("message", (event) => {
    if (event.source !== iframe?.contentWindow || event.origin !== location.origin) return;
    if (event.data?.type === "rpl-scene-ready") {
      ready = true;
      frame.removeAttribute("aria-busy");
      if (fromResult) { sendSolved(); return; }
      // a solve that finished while the scene was loading: send it now
      const current = JSON.stringify(params());
      if (current !== loaded) { loaded = current; post({ type: "rpl-scene-params", params: params() }); }
    }
    if (event.data?.type === "rpl-scene-error") {
      fallback?.toggleAttribute("hidden", false);
      frame.removeAttribute("aria-busy");
    }
  });
  const sendCurrent = () => {
    if (!ready) return;   // still loading: the ready handler sends the latest case
    const current = JSON.stringify(params());
    if (current === loaded) return;
    loaded = current;
    post({ type: "rpl-scene-params", params: params() });
  };
  // Live: the scene follows the inputs as they are typed (it computes the flow itself).
  let typing = 0;
  // A new input makes the last solver verdict stale until the next solve.
  if (form && !fromResult) form.addEventListener("input", () => {
    solverRegime = null;
    clearTimeout(typing);
    typing = setTimeout(sendCurrent, 40);
  });
  // After a solve: the solver's own regime verdict joins the case (no reload of three.js).
  form?.addEventListener("calculated", (event) => {
    if (fromResult) {
      solved = { params: paramsFromForm(form, true), result: event.detail };
      if (ready) sendSolved();   // still loading: the ready handler sends it
      return;
    }
    const regime = event.detail?.pressure_regime ?? event.detail?.regime;
    solverRegime = typeof regime === "string" ? regime : null;
    sendCurrent();
  });
}

export function mountScenes(root = document) {
  for (const figure of root.querySelectorAll("figure[data-scene]")) mount(figure);
}
