/* library.mjs — the 3D Library view: one vendored Sunumatik scene page at a time in a viewer.

   · one renderer: picking a card replaces the viewer's page
   · lazy: nothing loads until the viewer is on screen
   · no cost while away: leaving the view unloads the page (about:blank), returning reloads it
   · no WebGL 2: the viewer says why; the "Open full page" link stays */

const PAGE = (slug) => `/vendor/sunumatik/presets/${slug}/index.html`;

export function mountLibrary(view = document.getElementById("library")) {
  if (!view) return;
  const frame = view.querySelector(".library-frame");
  const caption = view.querySelector("#library-caption");
  const open = view.querySelector("#library-open");
  const cards = [...view.querySelectorAll(".library-card")];
  if (!frame || !cards.length) return;

  const webgl2 = (() => {
    try { return Boolean(document.createElement("canvas").getContext("webgl2")); } catch { return false; }
  })();
  if (!webgl2) {
    frame.removeAttribute("aria-busy");
    frame.replaceChildren(Object.assign(document.createElement("p"), {
      className: "scene-note",
      textContent: "These scenes need WebGL 2 (hardware acceleration in the browser settings).",
    }));
  }

  let selected = cards[0];
  let onScreen = false;
  let iframe = null;

  function unload() {
    if (!iframe) return;
    iframe.src = "about:blank";
    iframe.remove();
    iframe = null;
    frame.setAttribute("aria-busy", "true");
  }

  function load() {
    if (!webgl2 || view.hidden || !onScreen) return;
    const src = PAGE(selected.dataset.scenePage);
    if (iframe?.getAttribute("src") === src) return;
    unload();
    iframe = document.createElement("iframe");
    iframe.title = `3D scene: ${selected.querySelector("strong").textContent}`;
    iframe.addEventListener("load", () => frame.removeAttribute("aria-busy"), { once: true });
    iframe.src = src;
    frame.append(iframe);
  }

  function select(card) {
    selected = card;
    for (const other of cards) other.setAttribute("aria-pressed", String(other === card));
    const name = card.querySelector("strong").textContent;
    caption.textContent = name;
    open.href = PAGE(card.dataset.scenePage);
    load();
  }

  for (const card of cards) {
    card.addEventListener("click", () => {
      select(card);
      const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
      view.querySelector("#library-viewer").scrollIntoView({ block: "nearest", behavior: still ? "auto" : "smooth" });
    });
  }
  new IntersectionObserver(([entry]) => { onScreen = entry.isIntersecting; load(); }, { threshold: 0.05 })
    .observe(frame);
  // The shell toggles [hidden] on views: unload when the library is left.
  new MutationObserver(() => { if (view.hidden) unload(); else load(); })
    .observe(view, { attributes: true, attributeFilter: ["hidden"] });
  select(selected);
}
