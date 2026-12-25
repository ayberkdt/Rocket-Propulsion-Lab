/* Rocket Propulsion Lab — one engine through several calculators.
 *
 * "Carry on with" under a result fills the form of the next calculator. The filled fields stay linked:
 * when their source is solved again they follow, until one is edited by hand. A value that the source
 * does not know (the surface tension of a propellant, say) empties its field, so that nothing of
 * another fluid stays behind unseen.
 *
 * chain.js says what is handed on; it is written from rocket_propulsion/api/chain.py, which runs the same
 * chain in Python. This file does not calculate. Every value is an input or a result of the source, half of
 * one, the smaller of two, or their sum or ratio. Shared functions come from app.js. */

(() => {
  // Calculators of the chain, each after all that can fill it, and the steps between them.
  const { calculators, steps: STEPS } = CHAIN;
  const NAMES = Object.fromEntries(calculators.map(({ form, title }) => [form, title]));
  // These take independent sources: when one ends, the others still describe the same engine.
  const MERGES = new Set(["chamber-modes-form"]);

  /* ── values of a step ───────────────────────────────────────────── */

  // 1L, 2L, 3L … without a gap; absorbers that split a mode leave none of that name.
  function longitudinal(modes) {
    const series = [];
    for (let n = 1; ; n++) {
      const mode = modes.find((item) => item.name === `${n}L`);
      if (!mode) return series;
      series.push(mode);
    }
  }

  // Conversions with a name; api/chain.py has the same.
  const CONVERSIONS = {
    count_longitudinal: (modes) => longitudinal(modes).length,
    longitudinal_growth_rates: (modes) => longitudinal(modes).map((mode) => Number(mode.growth_rate_s.toPrecision(5))).join(", "),
    first_longitudinal_frequency: (modes) => longitudinal(modes)[0].frequency_hz,
  };
  const OPERATIONS = {
    half: (a) => 0.5 * a, smaller: (a, b) => Math.min(a, b), sum: (a, b) => a + b, ratio: (a, b) => (b ? a / b : null),
  };

  // Value of an expression for a finished calculation, null where the source does not know it.
  function valueOf(from, source) {
    if ("constant" in from) return from.constant;
    if ("input" in from) return source.inputs[from.input] ?? null;
    if ("result" in from) return from.result.split("/").reduce((found, name) => found?.[name], source.data) ?? null;
    if ("choice" in from) return from.cases[valueOf(from.choice, source)] ?? from.otherwise;
    if ("convert" in from) return CONVERSIONS[from.convert](valueOf(from.of, source));
    const [[operation, parts]] = Object.entries(from);
    const numbers = parts.map((part) => valueOf(part, source));
    return numbers.includes(null) ? null : OPERATIONS[operation](...numbers.map(Number));
  }

  const holds = (source) => ({ of, accept, refuse }) => (accept ? accept.includes(valueOf(of, source)) : !refuse.includes(valueOf(of, source)));

  // Fields that a step fills, or null when it does not apply. linked: an earlier step of the same chain
  // already supplies the fluid and the chamber.
  function filled(step, source, linked = false) {
    if (!step.when.every(holds(source))) return null;
    return Object.fromEntries(step.fields.filter(({ alone, when = [] }) => !(linked && alone) && when.every(holds(source)))
      .map(({ name, from }) => [name, valueOf(from, source)]));
  }

  /* ── links ──────────────────────────────────────────────────────── */

  const byId = (id) => document.getElementById(id);
  const results = new Map(); // form id → data and inputs of its last valid solve
  // Target form id → { applied: [{ item, linked }], fields: name → { from, text }, released: names, waiting }
  const links = new Map();

  const written = (value) => (value === null || value === undefined ? ""
    : typeof value === "string" && Number.isNaN(Number(value)) ? value : String(Number(Number(value).toPrecision(7))));
  const same = (a, b) => a === b || (a !== "" && b !== "" && Number(a) === Number(b));

  // The steps that fill the target of this one, farthest source first: what fills its source goes along.
  // The first one that applies supplies the fluid.
  function chainOf(last) {
    const before = [];
    for (const { item: source } of links.get(last.from)?.applied ?? []) {
      const onward = STEPS.find((item) => item.from === source.from && item.to === last.to
        && (!item.role || !source.role || item.role === source.role));
      if (onward && !before.includes(onward)) before.push(onward);
    }
    return [...before, last].filter((item) => valuesOf({ item })).map((item, index) => ({ item, linked: index > 0 }));
  }

  function valuesOf({ item, linked }) {
    const source = results.get(item.from);
    return source ? filled(item, source, linked) : null;
  }

  // Fields of the target with their source; steps that no longer apply add nothing.
  function collect(applied) {
    const fields = new Map();
    for (const step of applied) {
      for (const [name, value] of Object.entries(valuesOf(step) ?? {})) {
        fields.set(name, { from: NAMES[step.item.from], text: written(value) });
      }
    }
    return fields;
  }

  function mark(form, name, source) {
    const field = form.elements.namedItem(name);
    if (!field) return;
    field.placeholder = "";
    field.closest("label").toggleAttribute("data-linked", Boolean(source));
    if (source) {
      field.title = `From ${source}`;
      field.setAttribute("aria-description", field.title);
    } else {
      field.removeAttribute("title");
      field.removeAttribute("aria-description");
    }
  }

  function release(form, reason = "") {
    for (const name of links.get(form.id)?.fields.keys() ?? []) mark(form, name);
    links.delete(form.id);
    describe(form, reason);
  }

  function describe(form, reason = "") {
    let note = byId(`${form.id}-links`);
    if (!note) {
      note = Object.assign(document.createElement("div"), { id: `${form.id}-links`, className: "handover-note" });
      const text = Object.assign(document.createElement("p"), { id: `${form.id}-links-text`, className: "form-note" });
      text.setAttribute("role", "status");
      const button = Object.assign(document.createElement("button"), { type: "button", className: "btn-secondary", textContent: "Unlink" });
      button.addEventListener("click", () => release(form));
      note.append(text, button);
      form.prepend(note);
    }
    const link = links.get(form.id);
    const sources = [...new Set([...(link?.fields.values() ?? [])].map(({ from }) => from))];
    note.hidden = !link && !reason;
    note.lastChild.hidden = !link;
    note.firstChild.textContent = !link ? reason : link.waiting
      ? `Waiting for a new result of ${link.waiting}.`
      : `The marked values follow ${sources.join(" and ")} until you edit them.`;
  }

  // Writes the values and solves again if one of them is new.
  function write(form, fields) {
    const link = links.get(form.id);
    let changed = false;
    for (const name of link.fields.keys()) {
      if (fields.has(name)) continue;
      link.fields.delete(name);
      mark(form, name);
    }
    for (const [name, entry] of fields) {
      const field = form.elements.namedItem(name);
      if (!field || link.released.has(name)) continue;
      if (!same(field.value, entry.text)) {
        field.value = entry.text;
        field.removeAttribute("aria-invalid");
        changed = true;
      }
      link.fields.set(name, entry);
      mark(form, name, entry.text && entry.from);
      if (!entry.text) field.placeholder = "not known here";
    }
    link.waiting = "";
    describe(form);
    // The form itself is the target: conditions update, and shell.mjs solves again after its delay.
    if (changed) form.dispatchEvent(new Event("change", { bubbles: true }));
    return changed;
  }

  function carryOn(item) {
    const form = byId(item.to);
    const chain = chainOf(item);
    const fresh = collect(chain);
    // Links from other sources stay while they agree: a flame length beside an injector, but not two injectors.
    const kept = (links.get(form.id)?.applied ?? []).filter((old) => valuesOf(old) && !chain.some(({ item: next }) => next === old.item)
      && [...collect([old])].every(([name, { text }]) => !fresh.has(name) || same(text, fresh.get(name).text)));
    release(form);
    const applied = [...kept, ...chain];
    links.set(form.id, { applied, fields: new Map(), released: new Set(), waiting: "" });
    if (write(form, collect(applied))) initialSolves.delete(form);
    const view = form.closest("main > .view");
    const tab = byId(form.closest("[role='tabpanel'][data-pane]")?.getAttribute("aria-labelledby"));
    tab?.click();
    if (location.hash === `#${view.id}`) {
      window.scrollTo({ top: 0, behavior: "instant" });
      tab?.focus({ preventScroll: true });
    } else {
      location.hash = `#${view.id}`;
    }
  }

  // A new result: the linked forms follow, in the order of NAMES. A form that also depends on one that is
  // about to be solved again waits for it, so that it never mixes old and new values. A form that has
  // lost its own source no longer passes anything on.
  function follow(sourceId) {
    const pending = new Set();
    const lost = new Set();
    for (const targetId of Object.keys(NAMES)) {
      const link = links.get(targetId);
      const sources = link?.applied.map(({ item }) => item.from) ?? [];
      if (!sources.some((id) => id === sourceId || pending.has(id) || lost.has(id))) continue;
      const form = byId(targetId);
      const upstream = sources.find((id) => pending.has(id));
      if (upstream) {
        link.waiting = NAMES[upstream];
        pending.add(targetId);
        describe(form);
        continue;
      }
      const ended = link.applied.filter((step) => lost.has(step.item.from) || !valuesOf(step));
      link.applied = link.applied.filter((step) => !ended.includes(step));
      if (ended.length && !MERGES.has(targetId)) lost.add(targetId);
      if (!link.applied.length || lost.has(targetId)) {
        release(form, `No longer linked: ${NAMES[ended[0].item.from]} does not supply these values any more.`);
      } else if (write(form, collect(link.applied))) {
        pending.add(targetId);
      }
    }
  }

  function showSteps(form) {
    for (const button of document.querySelectorAll(`[data-handover-from="${form.id}"]`)) {
      button.hidden = !filled(STEPS[button.dataset.step], results.get(form.id));
    }
  }

  document.addEventListener("calculated", (event) => {
    const form = event.target;
    if (!(form.id in NAMES)) return;
    // A field that was left empty counts with the default that the model used.
    const stated = Object.entries(formPayload(form)).filter(([, value]) => value !== "");
    results.set(form.id, { data: event.detail, inputs: { ...solvedCalculations.get(form.id)?.record.defaults, ...Object.fromEntries(stated) } });
    showSteps(form);
    follow(form.id);
  });

  // An edit by hand ends the link of that field.
  function edited(event) {
    const { form, name, value } = event.target;
    const link = form && links.get(form.id);
    if (!link?.fields.has(name) || same(value.trim().replace(",", "."), link.fields.get(name).text)) return;
    link.fields.delete(name);
    link.released.add(name);
    mark(form, name);
    if (link.fields.size) describe(form);
    else release(form);
  }
  document.addEventListener("input", edited);
  document.addEventListener("change", edited);

  for (const [index, item] of STEPS.entries()) {
    if (!item.label) continue;
    const panel = byId(item.from)?.closest("[data-module]")?.querySelector(".results-panel");
    if (!panel || !byId(item.to)) continue;
    let group = panel.querySelector(":scope > .handover");
    if (!group) {
      group = Object.assign(document.createElement("div"), { className: "result-group handover" });
      group.append(Object.assign(document.createElement("h3"), { textContent: "Carry on with" }),
        Object.assign(document.createElement("div"), { className: "handover-actions" }));
      panel.append(group);
    }
    const button = Object.assign(document.createElement("button"), {
      type: "button", className: "btn-secondary", textContent: item.label, disabled: true, hidden: true,
    });
    Object.assign(button.dataset, { currentResult: "", handoverFrom: item.from, step: index });
    button.addEventListener("click", () => carryOn(item));
    group.lastChild.append(button);
  }

  if (typeof module === "object") module.exports = { filled }; // for tests/test_chain.py
})();
