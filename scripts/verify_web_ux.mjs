import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createInterface } from "node:readline";
import { test } from "node:test";
import { launch, page, sleep } from "./chromium.mjs";

function instrumentFetch() {
  const original = window.fetch.bind(window);
  const requests = [];
  const failures = new Set();
  const sweepPaths = new Set();
  const sweepFailures = new Set();
  const sweepFixtures = new Map();
  const holds = new Map();
  const finished = new Set();
  const errors = [];
  window.webUx = { requests, failures, sweepPaths, sweepFailures, holds, finished, errors };
  window.addEventListener("error", (event) => errors.push(event.message));
  window.addEventListener("unhandledrejection", (event) => errors.push(String(event.reason)));
  window.fetch = async (input, options) => {
    const path = new URL(input.url ?? input, location.href).pathname;
    if (!path.startsWith("/api/v1/")) return original(input, options);
    const index = requests.push({ path, method: options?.method ?? "GET" }) - 1;
    const sweep = sweepPaths.has(path) && typeof JSON.parse(options?.body ?? "{}").mach === "number";
    if (failures.delete(path) || (sweep && sweepFailures.delete(path))) {
      finished.add(index);
      return new Response(JSON.stringify({ error: { message: "Test service unavailable." } }), { status: 503 });
    }
    const response = sweep && sweepFixtures.has(path) ? sweepFixtures.get(path).clone() : await original(input, options);
    if (!sweep && response.ok && sweepPaths.has(path)) sweepFixtures.set(path, response.clone());
    if (holds.has(path)) await new Promise((release) => holds.set(path, release));
    finished.add(index);
    return response;
  };
}

async function startServer() {
  const source = [
    "from http.server import ThreadingHTTPServer",
    "from rocket_propulsion.api.server import RocketPropulsionHandler",
    "server = ThreadingHTTPServer(('127.0.0.1', 0), RocketPropulsionHandler)",
    "print(server.server_port, flush=True)",
    "server.serve_forever()",
  ].join("\n");
  const server = spawn(process.env.PYTHON ?? "python", ["-c", source], {
    stdio: ["ignore", "pipe", "inherit"], windowsHide: true,
  });
  try {
    const lines = createInterface({ input: server.stdout });
    const { value } = await lines[Symbol.asyncIterator]().next();
    lines.close();
    assert.match(value ?? "", /^\d+$/, "local Python server did not start");
    return { server, base: "http://127.0.0.1:" + value };
  } catch (error) {
    server.kill();
    throw error;
  }
}

test("Workbench navigation, loading and result lifecycle", { timeout: 180_000 }, async (suite) => {
  const { server, base } = await startServer();
  suite.after(() => server.kill());
  const browser = await launch();
  suite.after(browser.close);
  const { send } = browser;
  const P = page(send, base);
  const evaluate = (func, ...args) => P.evaluate("(" + func + ")(..." + JSON.stringify(args) + ")");
  const paths = () => evaluate(() => webUx.requests.filter((request) => request.method === "POST").map(({ path }) => path));
  const open = async (route, width = 1440) => {
    await send("Page.navigate", { url: "about:blank" });
    await P.open("/#" + route, width, 844);
    await P.until("document.documentElement.dataset.shellReady === 'true'");
  };
  const key = async (key, code, windowsVirtualKeyCode) => {
    const event = { key, code, windowsVirtualKeyCode };
    await send("Input.dispatchKeyEvent", { ...event, type: "rawKeyDown" });
    await send("Input.dispatchKeyEvent", { ...event, type: "keyUp" });
  };
  const setField = (value, commit = true) => evaluate((value, commit) => {
    const field = document.querySelector("#isentropic-form [name=value]");
    field.value = value;
    field.dispatchEvent(new Event("input", { bubbles: true }));
    if (commit) field.dispatchEvent(new Event("change", { bubbles: true }));
  }, value, commit);
  const result = () => evaluate(() => {
    const panel = document.querySelector("#isentropic .results-panel");
    return {
      value: panel.querySelector("[data-key=mach]").textContent,
      phase: panel.dataset.resultState,
      busy: panel.getAttribute("aria-busy"),
      note: panel.querySelector(".result-status").textContent,
      message: document.querySelector("#isentropic-form .form-message").textContent,
    };
  });
  await send("Page.enable");
  const injection = await send("Page.addScriptToEvaluateOnNewDocument", { source: "(" + instrumentFetch.toString() + ")()" });
  suite.afterEach(async () => assert.deepEqual(await evaluate(() => webUx.errors), []));

  await suite.test("overview directory and lazy startup", async () => {
    await open("genel-bakis");
    await P.until("document.getElementById('hero-exit-mach').textContent !== '—'");
    await P.until("document.getElementById('engine-status').dataset.state === 'ok'");
    const directory = await evaluate(() => {
      const links = (root) => [...document.querySelectorAll(root)].map((item) => [item.closest("[data-group]").dataset.group, item.hash]);
      return {
        directory: links(".overview-grid a"),
        navigation: links("#side-nav a"),
        groups: document.querySelectorAll(".overview-grid .group-card").length,
        views: [...document.querySelectorAll("main > .view.module")].map((item) => "#" + item.id),
      };
    });
    assert.deepEqual(directory.directory, directory.navigation);
    assert.equal(directory.groups, 7);
    assert.equal(new Set(directory.directory.map(([, hash]) => hash)).size, directory.views.length);
    assert.deepEqual(directory.directory.map(([, hash]) => hash).sort(), directory.views.sort());
    await sleep(1800);
    assert.deepEqual((await paths()).sort(), ["/api/v1/nozzle", "/api/v1/nozzle-contour"]);
  });

  await suite.test("validation, server error, in-flight edit and recovery", async () => {
    await open("isentropic");
    await P.until("document.querySelector('#isentropic .results-panel').dataset.resultState === 'current'");
    await P.until("document.querySelector('#isentropic-ratios-chart').childElementCount > 0");
    assert.equal((await result()).value, "2");
    assert.deepEqual((await paths()).sort(), ["/api/v1/isentropic", "/api/v1/isentropic-sweep"]);
    await setField("3");
    await P.until("document.querySelector('#isentropic [data-key=mach]').textContent === '3'");
    await setField("-1");
    await P.until("document.querySelector('#isentropic .results-panel').dataset.resultState === 'failed'");
    const failure = await result();
    assert.equal(failure.value, "3");
    assert.equal(failure.busy, "false");
    assert.match(failure.note, /previous result/i);
    assert.match(failure.message, /greater than 0/);
    const count = (await paths()).length;
    await setField("invalid");
    await P.until("document.querySelector('#isentropic .results-panel').dataset.resultState === 'invalid'");
    assert.equal(await evaluate(() => document.querySelector("#isentropic-form [name=value]").getAttribute("aria-invalid")), "true");
    assert.equal(await evaluate(() => {
      const field = document.querySelector("#isentropic-form [name=value]");
      return document.getElementById(field.getAttribute("aria-errormessage")).getAttribute("role");
    }), "status");
    assert.equal((await paths()).length, count);
    await evaluate(() => webUx.holds.set("/api/v1/isentropic", null));
    await setField("4");
    await P.until("typeof webUx.holds.get('/api/v1/isentropic') === 'function'");
    assert.equal((await result()).busy, "true");
    await setField("5", false);
    await evaluate(() => {
      const release = webUx.holds.get("/api/v1/isentropic");
      webUx.holds.delete("/api/v1/isentropic");
      release();
    });
    await P.until("!document.querySelector('#isentropic-form [type=submit]').disabled");
    assert.deepEqual(await result(), {
      value: "3", phase: "stale", busy: "false",
      note: "Previous result · inputs are not yet verified.",
      message: "Inputs changed. Results need recalculation.",
    });
    await evaluate(() => { document.getElementById("isentropic-form").requestSubmit(); });
    await P.until("document.querySelector('#isentropic [data-key=mach]').textContent === '5'");
    assert.equal((await result()).phase, "current");
    await setField("2,5", false);
    await evaluate(() => { document.getElementById("isentropic-form").requestSubmit(); });
    await P.until("document.querySelector('#isentropic [data-key=mach]').textContent === '2.5'");
    assert.equal(await evaluate(() => document.querySelector("#isentropic-form [name=value]").value), "2.5");
  });

  await suite.test("resource failure is visible and can be retried", async () => {
    await send("Page.removeScriptToEvaluateOnNewDocument", { identifier: injection.identifier });
    await send("Page.addScriptToEvaluateOnNewDocument", {
      source: "(" + instrumentFetch.toString() + ")(); webUx.failures.add('/api/v1/isentropic-sweep');",
    });
    await open("isentropic");
    await P.until("document.getElementById('isentropic-charts-status').textContent.includes('Could not load')");
    await evaluate(() => {
      const retry = document.getElementById("isentropic-charts-status").nextElementSibling;
      retry.focus();
      retry.click();
    });
    await P.until("document.querySelector('#isentropic-ratios-chart').childElementCount > 0");
    assert.equal(await evaluate(() => document.getElementById("isentropic-charts-status").nextElementSibling.hidden), true);
    assert.equal(await evaluate(() => document.activeElement.id), "isentropic-charts-status");
  });

  await suite.test("a missing sweep sample fails the chart without invalidating the result", async (scenario) => {
    const setup = await send("Page.addScriptToEvaluateOnNewDocument", {
      source: "webUx.sweepPaths.add('/api/v1/duct-flow'); webUx.sweepFailures.add('/api/v1/duct-flow');",
    });
    scenario.after(() => send("Page.removeScriptToEvaluateOnNewDocument", { identifier: setup.identifier }));
    await open("duct-flow");
    await P.until("document.querySelector('#duct-flow-chart').closest('figure').dataset.chartState === 'failed'");
    const state = await evaluate(() => [
      document.querySelector("#duct-flow .results-panel").dataset.resultState,
      document.querySelector("#duct-flow-chart").closest("figure").querySelector(".chart-status").textContent,
      getComputedStyle(document.getElementById("duct-flow-chart")).display,
    ]);
    assert.deepEqual(state, ["current", "Chart could not be drawn. Solve again to retry.", "none"]);
    await evaluate(() => { document.getElementById("duct-flow-form").requestSubmit(); });
    await P.until("document.getElementById('duct-flow-chart').childElementCount > 0 && !document.getElementById('duct-flow-chart').closest('figure').hasAttribute('data-chart-state')");
  });

  await suite.test("a solved cutoff is reportable and exports lock after an edit", async () => {
    await open("burn");
    await P.until("document.querySelector('#burn .results-panel').dataset.resultState === 'current'");
    assert.equal(await evaluate(() => document.getElementById("burn-json").disabled), false);
    await evaluate(() => {
      const field = document.querySelector("#burn-form [name=target_value]");
      field.value = "2000";
      field.dispatchEvent(new Event("input", { bubbles: true }));
    });
    assert.equal(await evaluate(() => document.getElementById("burn-json").disabled), true);
    await evaluate(() => { document.getElementById("burn-form").requestSubmit(); });
    await P.until("document.querySelector('#burn-form .form-message').textContent.includes('Target not reached')");
    const result = await evaluate(() => [
      document.querySelector("#burn .results-panel").dataset.resultState,
      document.querySelector("#burn-form .form-message").classList.contains("warning"),
      document.getElementById("burn-json").disabled,
    ]);
    assert.deepEqual(result, ["current", true, false]);
  });

  await suite.test("injector and acoustics modules show the fields of the chosen options and solve", async () => {
    await open("injectors");
    await P.until("document.querySelector('#injector-holes-form .form-message').textContent.startsWith('Solved')");
    assert.deepEqual(await paths(), ["/api/v1/design/injector-orifice"]);
    await evaluate(() => document.querySelectorAll("#injectors .pane-tabs [role=tab]")[1].click());
    await P.until("document.querySelector('#plain-orifice-form .form-message').textContent.startsWith('Solved')");
    assert.equal(await evaluate(() => document.querySelector("#injectors [data-key=regime]").textContent), "flipped");
    await open("acoustics");
    await P.until("document.querySelector('#chamber-modes-form .form-message').textContent.startsWith('Solved')");
    await P.until("document.getElementById('chamber-neutral-chart').childElementCount > 0");
    assert.deepEqual(await paths(), ["/api/v1/acoustics/chamber-modes", "/api/v1/acoustics/neutral-curve"]);
    const fields = () => evaluate(() => Object.fromEntries(["absorber_count", "absorber_orifice_length_m", "interaction_index",
      "injection_time_lag_s"]
      .map((name) => {
        const field = document.getElementById("chamber-modes-form").elements.namedItem(name);
        return [name, !field.disabled && field.offsetParent !== null];
      })));
    assert.deepEqual(await fields(), { absorber_count: false, absorber_orifice_length_m: false, interaction_index: false, injection_time_lag_s: false });
    await evaluate(() => {
      const form = document.getElementById("chamber-modes-form");
      form.elements.namedItem("absorber_type").value = "quarter_wave";
      form.elements.namedItem("response_model").value = "time_lag";
      form.dispatchEvent(new Event("change", { bubbles: true }));
      form.requestSubmit();
    });
    assert.deepEqual(await fields(), { absorber_count: true, absorber_orifice_length_m: false, interaction_index: true, injection_time_lag_s: false });
    await P.until("document.querySelector('#chamber-modes-form .form-message').textContent.startsWith('Solved')");
    const state = await evaluate(() => ({
      modes: document.querySelectorAll("#chamber-modes-body tr").length,
      verdict: document.querySelector("#acoustics [data-key=verdict]").textContent,
      bars: document.querySelectorAll("#chamber-budget-chart .series-4").length > 0,
    }));
    assert.ok(state.modes >= 4);
    assert.match(state.verdict, /decays|grows/);
    assert.ok(state.bars, "absorber losses are missing from the budget chart");
    // Tables are read as rows of numbers; a broken row is refused before anything is sent.
    const choose = (name, value) => evaluate((name, value) => {
      const form = document.getElementById("chamber-modes-form");
      form.elements.namedItem(name).value = value;
      form.dispatchEvent(new Event("change", { bubbles: true }));
      form.requestSubmit();
    }, name, value);
    await choose("response_model", "table");
    await P.until("document.getElementById('chamber-modes-warning').textContent.includes('misses the table by')");
    const rates = await evaluate(() => [...document.querySelectorAll("#chamber-modes-body tr")].map((row) => row.cells[2].textContent));
    assert.ok(rates.length && rates.every((rate) => /^-?[\d.,]+ ± [\d.,]+$/.test(rate)), `no error in ${rates}`);
    await choose("gas_profile", "table");
    await P.until("document.querySelector('#chamber-modes-form > .form-message').textContent.startsWith('Solved')");
    await choose("gas_table", "0, 0, 70\n0.1, 1");
    await P.until("document.querySelector('#chamber-modes-form > .form-message').textContent.startsWith('Each row')");
  });

  await suite.test("one engine from thrust to stability without a value entered twice", async () => {
    const text = (id) => evaluate((id) => document.querySelector(`#${id} > .form-message`).textContent, id);
    const solved = (id) => P.until(`document.querySelector('#${id} > .form-message').textContent.startsWith('Solved')
      && !document.querySelector('#${id} [type=submit]').disabled`);
    const fields = (id, ...names) => evaluate((id, names) => names.map((name) => {
      const field = document.getElementById(id).elements.namedItem(name);
      return [field.value, field.title];
    }), id, names);
    const result = (module, key) => evaluate((module, key) => Number(document.querySelector(`[data-module="${module}"] [data-key="${key}"]`)
      .textContent.replaceAll(",", "")), module, key);
    const near = (text, value) => assert.ok(Math.abs(Number(text) / value - 1) < 1e-5, `${text} is not ${value}`);
    const carryOn = async (id, label, next) => {
      await evaluate((id, label) => {
        const button = [...document.querySelectorAll(`[data-handover-from="${id}"]`)].find((item) => item.textContent === label);
        if (!button || button.hidden || button.disabled) throw new Error(`${label} is not offered`);
        button.click();
      }, id, label);
      await P.until(`document.getElementById('${next}').offsetParent !== null`);
      await sleep(350);
    };
    const edit = (id, name, value) => evaluate((id, name, value) => {
      const field = document.getElementById(id).elements.namedItem(name);
      field.value = value;
      for (const type of ["input", "change"]) field.dispatchEvent(new Event(type, { bubbles: true }));
    }, id, name, value);
    const note = (id) => evaluate((id) => document.getElementById(`${id}-links-text`).textContent, id);

    await open("thrust-chamber");
    await solved("thrust-chamber-form");
    await carryOn("thrust-chamber-form", "Oxidizer holes", "injector-holes-form");
    await solved("injector-holes-form");
    near((await fields("injector-holes-form", "mass_flow_kg_s"))[0][0], await result("thrust-chamber", "oxidizer_flow_kg_s"));
    await carryOn("injector-holes-form", "Passage acoustics", "injector-passage-form");
    await solved("injector-passage-form");
    near((await fields("injector-passage-form", "passage_diameter_m"))[0][0], await result("injector-holes", "hole_diameter_m"));
    await carryOn("injector-passage-form", "Chamber acoustics", "chamber-modes-form");
    await solved("chamber-modes-form");
    const [radius, passage, response] = await fields("chamber-modes-form", "chamber_radius_m", "passage_diameter_m", "response_model");
    near(radius[0], await result("thrust-chamber", "chamber_radius_m"));
    near(passage[0], await result("injector-holes", "hole_diameter_m"));
    assert.deepEqual([radius[1], passage[1], response], ["From Thrust chamber", "From Passage acoustics", ["injection", "From Passage acoustics"]]);
    assert.match(await evaluate(() => document.querySelector("#acoustics [data-key=verdict]").textContent), /decays|grows/);

    // A new thrust runs through the chain; a value edited by hand stays.
    await edit("chamber-modes-form", "contraction_ratio", "4");
    await solved("chamber-modes-form");
    await evaluate(() => { location.hash = "#thrust-chamber"; });
    await edit("thrust-chamber-form", "vacuum_thrust_n", "200000");
    await P.until(`Number(document.getElementById('chamber-modes-form').elements.namedItem('passage_diameter_m').value) > ${1.3 * Number(passage[0])}`);
    await solved("chamber-modes-form");
    near((await fields("chamber-modes-form", "mass_flow_kg_s"))[0][0], await result("thrust-chamber", "mass_flow_kg_s"));
    assert.deepEqual((await fields("chamber-modes-form", "contraction_ratio"))[0], ["4", ""]);

    // Gaseous oxygen has no liquid passages: their link ends, and with it what they passed on.
    await edit("thrust-chamber-form", "oxidizer_temperature_k", "700");
    await P.until("document.getElementById('injector-passage-form-links-text').textContent.startsWith('No longer linked')");
    assert.equal(await note("chamber-modes-form"), "The marked values follow Thrust chamber until you edit them.");
    await solved("thrust-chamber-form");
    await carryOn("thrust-chamber-form", "Oxidizer gas posts", "gas-post-form");
    await solved("gas-post-form");
    await carryOn("gas-post-form", "Chamber acoustics", "chamber-modes-form");
    await solved("chamber-modes-form");
    assert.deepEqual(await fields("chamber-modes-form", "response_model", "oxidizer_state"),
      [["gas_post", "From Gas posts"], ["gas", "From Gas posts"]]);

    // What is not known is asked for: no property of another fluid stays behind.
    await evaluate(() => { location.hash = "#thrust-chamber"; });
    await edit("thrust-chamber-form", "propellant_pair", "LOX_RP1");
    await P.until("document.querySelector('[data-module=thrust-chamber] [data-key=fuel_density]').textContent === '—'");
    await solved("thrust-chamber-form");
    await carryOn("thrust-chamber-form", "Fuel holes", "injector-holes-form");
    await P.until("document.querySelector('#injector-holes-form > .form-message').classList.contains('error')");
    assert.match(await text("injector-holes-form"), /^Density/);
  });

  await suite.test("keyboard selects and calculates only the active sub-calculator", async () => {
    await open("total-state");
    await P.until("webUx.finished.size >= 2");
    assert.deepEqual(await paths(), ["/api/v1/stagnation"]);
    await evaluate(() => document.querySelector("#total-state .pane-tabs [aria-selected=true]").focus());
    await key("ArrowRight", "ArrowRight", 39);
    await P.until("webUx.requests.some(({ path }) => path === '/api/v1/thermo-process')");
    assert.deepEqual(await paths(), ["/api/v1/stagnation", "/api/v1/thermo-process"]);
    const tabs = await evaluate(() => {
      const tab = document.activeElement;
      return [
        tab.getAttribute("aria-selected"),
        tab.parentElement.getAttribute("aria-label"),
        document.getElementById(tab.getAttribute("aria-controls")).hidden,
      ];
    });
    assert.deepEqual(tabs, ["true", "Calculators", false]);
    await key("Home", "Home", 36);
    assert.equal((await paths()).length, 2, "returning to an already solved tab must not submit again");
  });

  await suite.test("pure-water equilibrium accepts phase constraints and marks stale results", async () => {
    await open("real-fluids", 390);
    await evaluate(() => {
      const tab = [...document.querySelectorAll("#real-fluids [role=tab]")]
        .find((item) => item.textContent === "Water phase equilibrium");
      tab.click();
    });
    const panel = `document.querySelector('[data-module="water-equilibrium"] .results-panel')`;
    await P.until(`${panel}.dataset.resultState === 'current'`, 15000);
    assert.equal(await P.evaluate(`${panel}.querySelector('[data-key=mixture_vapor_mass_fraction]').textContent`), "0.5");
    const set = (id, value) => evaluate((id, value) => {
      const control = document.getElementById(id);
      control.value = value;
      control.dispatchEvent(new Event("change", { bubbles: true }));
    }, id, value);
    await set("water-equilibrium-condition", "pressure_pa");
    await set("water-equilibrium-mixture", "specific_enthalpy_j_kg");
    await P.until(`${panel}.dataset.resultState === 'current' &&
      ${panel}.querySelector('[data-key=pressure_pa]').textContent === '101,325' &&
      ${panel}.querySelector('[data-key=mixture_vapor_mass_fraction]').textContent === '0.479041'`, 15000);
    await set("water-equilibrium-mixture", "specific_entropy_j_kg_k");
    await P.until(`${panel}.dataset.resultState === 'current' &&
      ${panel}.querySelector('[data-key=mixture_vapor_mass_fraction]').textContent === '0.445321'`, 15000);
    assert.deepEqual(await evaluate(() => {
      const fields = new FormData(document.getElementById("water-equilibrium-form"));
      return [fields.get("specific_entropy_j_kg_k"), fields.has("specific_enthalpy_j_kg"),
        document.querySelector('[data-key=mixture_entropy_j_kg_k]').textContent,
        document.documentElement.scrollWidth];
    }), ["4000", false, "4,000", 390]);
    await evaluate(() => {
      const field = document.querySelector("#water-equilibrium-form [name=specific_entropy_j_kg_k]");
      field.value = "4000000";
      field.dispatchEvent(new Event("input", { bubbles: true }));
      field.dispatchEvent(new Event("change", { bubbles: true }));
    });
    await P.until(`${panel}.dataset.resultState === 'failed'`, 15000);
    assert.match(await P.evaluate(`${panel}.querySelector('.result-status').textContent`), /previous result/i);
    await set("water-equilibrium-mixture", "specific_volume_m3_kg");
    await P.until(`${panel}.dataset.resultState === 'current' &&
      ${panel}.querySelector('[data-key=mixture_vapor_mass_fraction]').textContent === '0.298391'`, 15000);
    assert.deepEqual(await evaluate(() => {
      const fields = new FormData(document.getElementById("water-equilibrium-form"));
      return [fields.get("specific_volume_m3_kg"), fields.has("specific_entropy_j_kg_k"),
        document.querySelector('[data-key=mixture_volume_m3_kg]').textContent,
        document.querySelector('[data-key=mixture_density_kg_m3]').textContent];
    }), ["0.5", false, "0.5", "2"]);
    await set("water-equilibrium-mixture", "");
    await P.until(`${panel}.dataset.resultState === 'current' &&
      document.getElementById('water-equilibrium-mixture-results').hidden`, 15000);
    await set("water-equilibrium-condition", "volume_energy");
    await P.until(`${panel}.dataset.resultState === 'current' &&
      ${panel}.querySelector('[data-key=mixture_vapor_mass_fraction]').textContent === '0.365079'`, 15000);
    assert.deepEqual(await evaluate(() => {
      const fields = new FormData(document.getElementById("water-equilibrium-form"));
      return [
        [...fields],
        document.getElementById("water-equilibrium-mixture").disabled,
        document.querySelector('[data-key=mixture_internal_energy_j_kg]').textContent,
        document.documentElement.scrollWidth,
      ];
    }), [[["specific_volume_m3_kg", "0.5"], ["specific_internal_energy_j_kg", "1200000"]], true, "1,200,000", 390]);
    await evaluate(() => {
      const form = document.getElementById("water-equilibrium-form");
      form.elements.specific_volume_m3_kg.value = String(1 / 996.556);
      form.elements.specific_internal_energy_j_kg.value = "112553.396818363";
      form.elements.specific_internal_energy_j_kg.dispatchEvent(new Event("change", { bubbles: true }));
    });
    await P.until(`${panel}.dataset.resultState === 'current' &&
      ${panel}.querySelector('[data-key=water_phase]').textContent === 'Liquid'`, 15000);
    assert.deepEqual(await evaluate(() => {
      const hidden = (id) => getComputedStyle(document.getElementById(`water-equilibrium-${id}`)).display === "none";
      return [
        hidden("saturated-liquid"), hidden("saturated-vapor"), hidden("latent-row"), hidden("quality-row"),
        hidden("phase-row"), hidden("mixture-results"),
        document.getElementById("water-equilibrium-pressure-label").textContent,
        document.getElementById("water-equilibrium-properties-title").textContent,
        document.documentElement.scrollWidth,
      ];
    }), [true, true, true, true, false, false, "Pressure (Pa)", "Fluid properties", 390]);

    await set("water-equilibrium-condition", "pressure_enthalpy");
    const setEnthalpy = (enthalpy) => evaluate((enthalpy) => {
      const field = document.getElementById("water-equilibrium-form").elements.specific_enthalpy_j_kg;
      field.value = enthalpy;
      field.dispatchEvent(new Event("change", { bubbles: true }));
    }, enthalpy);
    await setEnthalpy("84010");
    await P.until(`${panel}.dataset.resultState === 'current' &&
      ${panel}.querySelector('[data-key=water_phase]').textContent === 'Liquid' &&
      ${panel}.querySelector('[data-key=pressure_pa]').textContent === '101,325'`, 15000);
    assert.deepEqual(await evaluate(() => {
      const fields = new FormData(document.getElementById("water-equilibrium-form"));
      return [[...fields], document.getElementById("water-equilibrium-mixture").disabled];
    }), [[["pressure_pa", "101325"], ["specific_enthalpy_j_kg", "84010"]], true]);
    await setEnthalpy("1500000");
    await P.until(`${panel}.dataset.resultState === 'current' &&
      ${panel}.querySelector('[data-key=mixture_vapor_mass_fraction]').textContent === '0.479041' &&
      !document.getElementById('water-equilibrium-quality-row').hidden`, 15000);

    await set("water-equilibrium-condition", "pressure_entropy");
    const setEntropy = (entropy) => evaluate((entropy) => {
      const field = document.getElementById("water-equilibrium-form").elements.specific_entropy_j_kg_k;
      field.value = entropy;
      field.dispatchEvent(new Event("change", { bubbles: true }));
    }, entropy);
    await setEntropy("296.46");
    await P.until(`${panel}.dataset.resultState === 'current' &&
      ${panel}.querySelector('[data-key=water_phase]').textContent === 'Liquid' &&
      ${panel}.querySelector('[data-key=pressure_pa]').textContent === '101,325' &&
      ${panel}.querySelector('[data-key=mixture_entropy_j_kg_k]').textContent === '296.46'`, 15000);
    assert.deepEqual(await evaluate(() => {
      const fields = new FormData(document.getElementById("water-equilibrium-form"));
      return [[...fields], document.getElementById("water-equilibrium-mixture").disabled];
    }), [[["pressure_pa", "101325"], ["specific_entropy_j_kg_k", "296.46"]], true]);
    await setEntropy("4000");
    await P.until(`${panel}.dataset.resultState === 'current' &&
      ${panel}.querySelector('[data-key=mixture_vapor_mass_fraction]').textContent === '0.445321' &&
      !document.getElementById('water-equilibrium-quality-row').hidden`, 15000);

    await set("water-equilibrium-condition", "pressure_pa");
    await P.until(`${panel}.dataset.resultState === 'current' &&
      ${panel}.querySelector('[data-key=pressure_pa]').textContent === '101,325' &&
      document.getElementById('water-equilibrium-mixture-results').hidden`, 15000);
  });

  await suite.test("workspace pairs each saved result with the inputs used for that solve", async () => {
    await open("studies");
    for (const [id, name] of [
      ["engine-cycle", "chamber_mass_flow_kg_s"],
      ["uncertainty", "sample_count"],
    ]) {
      await evaluate((id) => {
        const pane = document.getElementById(id + "-form").closest("[role=tabpanel]");
        document.querySelector('[role=tab][aria-controls="' + pane.id + '"]').click();
      }, id);
      await P.until('document.querySelector(\'[data-module="' + id + '"] .results-panel\').dataset.resultState === "current"');
      const { before, draft, saved } = await evaluate((id, name) => {
        const field = document.getElementById(id + "-form").elements[name];
        const before = field.value;
        field.value = String(Number(before) + 1);
        field.dispatchEvent(new Event("input", { bubbles: true }));
        return {
          before,
          draft: field.value,
          saved: analysisWorkspace().cases.find((item) => item.case_id === id).inputs[name],
        };
      }, id, name);
      assert.notEqual(draft, before);
      assert.equal(saved, before);
    }
  });

  await suite.test("cavity page imports DXF and round-trips a STEP square", async () => {
    await send("Page.navigate", { url: "about:blank" });
    await P.open("/cavity.html", 390, 844);
    assert.equal(await evaluate(() => getComputedStyle(document.getElementById("cavity-dxf-unit-control")).display), "none");
    assert.equal(await evaluate(() => document.getElementById("cavity-dxf-layer-control").hidden), true);
    const segments = [
      [1275, -575, 1350, -675], [1175, -650, 1250, -750],
      [1175, -650, 1275, -575], [1250, -750, 1350, -675],
    ];
    const square = [
      0, "SECTION", 2, "HEADER", 9, "$INSUNITS", 70, 4, 0, "ENDSEC",
      0, "SECTION", 2, "ENTITIES",
      ...segments.flatMap(([x0, y0, x1, y1]) => [0, "LINE", 10, x0, 20, y0, 11, x1, 21, y1]),
      0, "ENDSEC", 0, "EOF",
    ].join("\n") + "\n";
    const upload = (text, filename = "outline.dxf") => evaluate((source, filename) => {
      const form = document.getElementById("cavity-form");
      const file = new DataTransfer();
      file.items.add(new File([source], filename));
      form.elements.drawing.files = file.files;
      form.elements.drawing.dispatchEvent(new Event("change", { bubbles: true }));
      form.elements.nodes.value = "33";
      form.requestSubmit();
    }, text, filename);
    const layered = square.replaceAll("0\nLINE\n", "0\nLINE\n8\nCavity\n")
      .replace("0\nENDSEC\n0\nEOF\n", "0\nLINE\n8\nConstruction\n10\n0\n20\n0\n11\n1\n21\n0\n0\nENDSEC\n0\nEOF\n");
    await upload(layered);
    await P.until("document.getElementById('cavity-message').classList.contains('error')");
    assert.equal(await evaluate(() => document.getElementById("cavity-results").hidden), true);
    await evaluate(() => {
      const form = document.getElementById("cavity-form");
      form.elements.dxf_layer.value = "cavity";
      form.elements.dxf_layer.dispatchEvent(new Event("input", { bubbles: true }));
      form.requestSubmit();
    });
    await P.until("document.getElementById('cavity-message').textContent.includes('Newton iterations')");
    const solved = await evaluate(() => [
      document.getElementById("cavity-field").width,
      document.getElementById("cavity-field-note").textContent,
      document.querySelectorAll("#cavity-centerline tr").length,
      [...document.querySelectorAll("#cavity-results [data-export]")].filter(button => !button.closest("[hidden]")).length,
      document.documentElement.scrollWidth,
    ]);
    assert.equal(solved[0], 33);
    assert.match(solved[1], /0\.125000 m/);
    assert.match(solved[1], /36\.87°/);
    assert.deepEqual(solved.slice(2), [33, 6, 390]);
    await evaluate(() => {
      const form = document.getElementById("cavity-form");
      form.elements.reynolds.value = "400";
      form.elements.reynolds.dispatchEvent(new Event("input", { bubbles: true }));
      form.requestSubmit();
    });
    await P.until("!document.getElementById('cavity-results').hidden && document.getElementById('cavity-reference').textContent === 'u 0.0569 · v 0.0827'");
    const inspectDownload = (extension) => evaluate(async (extension) => {
      const savedCreate = URL.createObjectURL;
      const savedClick = HTMLAnchorElement.prototype.click;
      let blob, filename;
      try {
        URL.createObjectURL = (file) => { blob = file; return savedCreate.call(URL, file); };
        HTMLAnchorElement.prototype.click = function () { filename = this.download; };
        document.querySelector(`#cavity-results [data-export="${extension}"]`).click();
        const contents = await blob.text();
        if (["step", "step_face", "msh"].includes(extension)) {
          return { filename, type: blob.type, contents };
        }
        const xml = new DOMParser().parseFromString(contents, "application/xml");
        if (extension === "boundary_vtp") {
          return {
            filename,
            type: xml.documentElement.getAttribute("type"),
            compressor: xml.documentElement.getAttribute("compressor"),
            lines: Number(xml.querySelector("Piece").getAttribute("NumberOfLines")),
            vectors: xml.querySelector("CellData").getAttribute("Vectors"),
          };
        }
        if (extension === "vtp") {
          const numbers = (name) => xml.querySelector(`DataArray[Name="${name}"]`).textContent.trim().split(/\s+/).map(Number);
          return {
            filename,
            type: xml.documentElement.getAttribute("type"),
            verts: Number(xml.querySelector("Piece").getAttribute("NumberOfVerts")),
            local: numbers("local_position_over_side"),
            coordinates: xml.querySelector("Points DataArray").textContent.trim().split(/\s+/).map(Number),
            reynolds: numbers("reynolds")[0],
          };
        }
        if (extension === "extrapolated_vts") {
          return {
            filename,
            type: xml.documentElement.getAttribute("type"),
            compressor: xml.documentElement.getAttribute("compressor"),
            extent: xml.querySelector("StructuredGrid").getAttribute("WholeExtent"),
            pressureEncoding: xml.querySelector("PointData DataArray").getAttribute("format"),
            sourceNodes: ["coarse", "medium", "fine"].map(level => Number(xml.querySelector(`FieldData DataArray[Name="source_${level}_nodes"]`).textContent)),
            correctionOrder: Number(xml.querySelector('FieldData DataArray[Name="correction_order"]').textContent),
          };
        }
        return {
          filename,
          type: xml.documentElement.getAttribute("type"),
          compressor: xml.documentElement.getAttribute("compressor"),
          encoding: xml.querySelector("PointData DataArray").getAttribute("format"),
          components: xml.querySelector("Points DataArray")?.getAttribute("NumberOfComponents") ?? null,
          pressureMask: xml.querySelector('PointData DataArray[Name="pressure_defined"]') !== null,
          reynolds: Number(xml.querySelector('FieldData DataArray[Name="reynolds"]').textContent),
          lidTuples: xml.querySelector('FieldData DataArray[Name="moving_lid_m"]').getAttribute("NumberOfTuples"),
        };
      } finally {
        URL.createObjectURL = savedCreate;
        HTMLAnchorElement.prototype.click = savedClick;
      }
    }, extension);
    const step = await inspectDownload("step");
    assert.equal(step.filename, "square-cavity.step");
    assert.equal(step.type, "model/step");
    assert.match(step.contents, /^ISO-10303-21;\n/);
    assert.match(step.contents, /EDGE_BASED_WIREFRAME_SHAPE_REPRESENTATION/);
    const stepFace = await inspectDownload("step_face");
    assert.equal(stepFace.filename, "square-cavity-surface.step");
    assert.equal(stepFace.type, "model/step");
    assert.match(stepFace.contents, /MANIFOLD_SURFACE_SHAPE_REPRESENTATION/);
    assert.deepEqual(await inspectDownload("vti"), {
      filename: "square-cavity.vti", type: "ImageData", compressor: "vtkZLibDataCompressor",
      encoding: "binary", components: null, pressureMask: false, reynolds: 400, lidTuples: "2",
    });
    assert.deepEqual(await inspectDownload("boundary_vtp"), {
      filename: "square-cavity-boundaries.vtp", type: "PolyData",
      compressor: "vtkZLibDataCompressor", lines: 128, vectors: "wall_velocity_over_lid_speed",
    });
    const vortices = await inspectDownload("vtp");
    assert.equal(vortices.filename, "square-cavity-vortices.vtp");
    assert.equal(vortices.type, "PolyData");
    assert.equal(vortices.reynolds, 400);
    assert.ok(vortices.verts > 0 && vortices.verts <= 3);
    assert.equal(vortices.coordinates.length, vortices.verts * 3);
    for (let index = 0; index < vortices.verts; index++) {
      const [x, y] = vortices.local.slice(index * 2, index * 2 + 2);
      const [drawingX, drawingY, drawingZ] = vortices.coordinates.slice(index * 3, index * 3 + 3);
      assert.ok(Math.abs(drawingX - (1.25 + 0.1 * x - 0.075 * y)) < 1e-12);
      assert.ok(Math.abs(drawingY - (-0.75 + 0.075 * x + 0.1 * y)) < 1e-12);
      assert.equal(drawingZ, 0);
    }
    assert.equal(await evaluate(() => document.getElementById("cavity-grid-study").hidden), true);
    await evaluate(() => {
      const form = document.getElementById("cavity-form");
      form.elements.field_export.value = "msh";
      form.elements.field_export.dispatchEvent(new Event("input", { bubbles: true }));
    });
    assert.equal(await evaluate(() => document.getElementById("cavity-results").hidden), true);
    await evaluate(() => document.getElementById("cavity-form").requestSubmit());
    await P.until(`!document.getElementById('cavity-results').hidden &&
      document.getElementById('cavity-field-download').textContent === 'Solved field (MSH)'`);
    const msh = await inspectDownload("msh");
    assert.equal(msh.filename, "square-cavity.msh");
    assert.equal(msh.type, "application/octet-stream");
    assert.match(msh.contents, /^\$MeshFormat\n4\.1 0 8\n/);
    assert.match(msh.contents, /^1 3 "moving_lid"$/m);
    assert.match(msh.contents, /^2 1 3 1024$/m);
    assert.match(msh.contents, /^"velocity_over_lid_speed"$/m);
    assert.doesNotMatch(msh.contents, /^"pressure_defined"$/m);
    await evaluate(() => {
      const form = document.getElementById("cavity-form");
      form.elements.reynolds.value = "100";
      form.elements.include_grid_study.click();
      form.elements.include_pressure.click();
      form.elements.field_export.value = "vts";
      form.elements.field_export.dispatchEvent(new Event("input", { bubbles: true }));
    });
    await upload(square);
    await P.until(`!document.getElementById('cavity-grid-study').hidden &&
      !document.getElementById('cavity-results').hidden`);
    assert.equal(await evaluate(() => document.getElementById("cavity-form").elements.dxf_layer.value), "");
    const study = await evaluate(() => ({
      estimates: document.getElementById("cavity-grid-estimates").textContent,
      rows: document.querySelectorAll("#cavity-grid-samples tr").length,
      ghiaVisible: getComputedStyle(document.getElementById("cavity-grid-ghia")).display === "table-row-group",
      ghiaErrors: [...document.querySelectorAll("#cavity-grid-ghia td")].map(cell => Number(cell.textContent)),
      pressureRow: document.querySelector("#cavity-grid-samples tr:last-child th").textContent,
      pressureNote: document.getElementById("cavity-grid-pressure-note").textContent,
      pressureNoteVisible: !document.getElementById("cavity-grid-pressure-note").hidden,
      fieldWidth: document.getElementById("cavity-field").width,
      pageWidth: document.documentElement.scrollWidth,
      pressureVisible: !document.getElementById("cavity-pressure").hidden,
      spectralPressureHidden: ["cavity-pressure-reference", "cavity-grid-spectral-pressure"]
        .every((id) => getComputedStyle(document.getElementById(id)).display === "none"),
      pressureWidth: document.getElementById("cavity-pressure-field").width,
      pressureRange: document.getElementById("cavity-pressure-range").textContent,
    }));
    assert.match(study.estimates, /0\.276%/);
    assert.match(study.estimates, /0\.314%/);
    assert.match(study.estimates, /0\.714%/);
    assert.deepEqual([study.rows, study.fieldWidth, study.pageWidth], [4, 33, 390]);
    assert.equal(study.ghiaVisible, true);
    assert.equal(study.ghiaErrors.length, 6);
    assert.ok(study.ghiaErrors[0] > study.ghiaErrors[2] && study.ghiaErrors[3] > study.ghiaErrors[5]);
    assert.equal(study.pressureRow, "Δp / (ρ U²)");
    assert.equal(study.pressureNoteVisible, true);
    assert.match(study.pressureNote, /Pressure at \(0\.5, 0\.75\) minus pressure at \(0\.5, 0\.25\)/);
    assert.deepEqual([study.pressureVisible, study.pressureWidth], [true, 31]);
    assert.equal(study.spectralPressureHidden, true);
    assert.match(study.pressureRange, /^-0\.[0-9]+ to 0\.[0-9]+$/);
    assert.deepEqual(await inspectDownload("vts"), {
      filename: "square-cavity.vts", type: "StructuredGrid", compressor: "vtkZLibDataCompressor",
      encoding: "binary", components: "3", pressureMask: true, reynolds: 100, lidTuples: "2",
    });
    assert.equal(await evaluate(() => getComputedStyle(document.getElementById("cavity-extrapolated-export")).display === "none"), false);
    const requestsBeforeExport = (await paths()).length;
    assert.deepEqual(await inspectDownload("extrapolated_vts"), {
      filename: "square-cavity-extrapolated-pressure.vts", type: "StructuredGrid",
      compressor: "vtkZLibDataCompressor", extent: "1 63 1 63 0 0", pressureEncoding: "binary", sourceNodes: [33, 65, 129], correctionOrder: 4,
    });
    assert.equal((await paths()).length, requestsBeforeExport);
    await evaluate(() => {
      const form = document.getElementById("cavity-form");
      form.elements.include_grid_study.click();
      form.elements.include_pressure.click();
      form.elements.method.value = "pseudo-time";
      form.elements.method.dispatchEvent(new Event("input", { bubbles: true }));
      form.elements.wall_closure.value = "jensen";
      form.elements.wall_closure.dispatchEvent(new Event("input", { bubbles: true }));
    });
    assert.equal(await evaluate(() => document.getElementById("cavity-results").hidden), true);
    await upload(square);
    await P.until("document.getElementById('cavity-message').textContent.includes('pseudo-time steps')");
    assert.equal(await evaluate(() => document.getElementById("cavity-grid-study").hidden), true);
    assert.match(await evaluate(() => document.getElementById("cavity-field-note").textContent), /Wall vorticity: Jensen/);
    await upload(square.replace("$INSUNITS\n70\n4", "$INSUNITS\n70\n0"));
    await P.until("document.getElementById('cavity-message').classList.contains('error')");
    assert.equal(await evaluate(() => document.getElementById("cavity-results").hidden), true);
    const legacy = [
      0, "SECTION", 2, "HEADER", 9, "$ACADVER", 1, "AC1009", 0, "ENDSEC",
      0, "SECTION", 2, "ENTITIES", 0, "POLYLINE", 66, 1, 70, 1, 10, 0, 20, 0, 30, 0,
      ...[[1250, -750], [1350, -675], [1275, -575], [1175, -650]]
        .flatMap(([x, y]) => [0, "VERTEX", 10, x, 20, y, 30, 0, 70, 0]),
      0, "SEQEND", 0, "ENDSEC", 0, "EOF",
    ].join("\n") + "\n";
    await upload(legacy);
    await P.until("document.getElementById('cavity-message').textContent.includes('no drawing units')");
    assert.equal(await evaluate(() => document.getElementById("cavity-dxf-unit-control").hidden), false);
    await evaluate(() => {
      const form = document.getElementById("cavity-form");
      form.elements.dxf_units.value = "mm";
      form.elements.dxf_units.dispatchEvent(new Event("input", { bubbles: true }));
      form.requestSubmit();
    });
    await P.until("document.getElementById('cavity-message').textContent.includes('pseudo-time steps')");
    const imported = await evaluate(() => document.getElementById("cavity-field-note").textContent);
    assert.match(imported, /0\.125000 m/);
    assert.match(imported, /36\.87°/);
    await upload(legacy);
    await P.until("document.getElementById('cavity-message').textContent.includes('no drawing units')");
    assert.equal(await evaluate(() => document.getElementById("cavity-form").elements.dxf_units.value), "");
    await upload(step.contents, "outline.STP");
    await P.until("Boolean(document.querySelector('#cavity-message.success, #cavity-message.error'))");
    const stepImport = await evaluate(() => [
      document.getElementById("cavity-results").hidden,
      getComputedStyle(document.getElementById("cavity-dxf-unit-control")).display,
      getComputedStyle(document.getElementById("cavity-dxf-layer-control")).display,
      document.getElementById("cavity-message").textContent,
      document.getElementById("cavity-field-note").textContent,
    ]);
    assert.deepEqual(stepImport.slice(1, 3), ["none", "none"]);
    if (stepImport[0]) {
      assert.match(stepImport[3], /STEP import requires the cavity-cad package extra/);
    } else {
      assert.match(stepImport[4], /0\.125000 m/);
      assert.match(stepImport[4], /36\.87°/);
      await upload(stepFace.contents, "surface.step");
      await P.until("Boolean(document.querySelector('#cavity-message.success, #cavity-message.error'))");
      const faceImport = await evaluate(() => [
        document.getElementById("cavity-results").hidden,
        document.getElementById("cavity-message").textContent,
        document.getElementById("cavity-field-note").textContent,
      ]);
      assert.equal(faceImport[0], false, faceImport[1]);
      assert.match(faceImport[2], /0\.125000 m/);
      assert.match(faceImport[2], /36\.87°/);
    }
  });

  await suite.test("fine cavity grid compares Re 1000 on the three finer levels", async () => {
    await send("Page.navigate", { url: "about:blank" });
    await P.open("/cavity.html", 390, 844);
    const validity = await evaluate(() => {
      const form = document.getElementById("cavity-form");
      form.elements.reynolds.value = "1000";
      form.elements.nodes.value = "257";
      form.elements.method.value = "pseudo-time";
      form.elements.method.dispatchEvent(new Event("input", { bubbles: true }));
      return [form.elements.nodes.value, form.checkValidity(), form.elements.nodes.validationMessage,
        form.elements.reynolds.validity.valid];
    });
    assert.deepEqual(validity, ["257", false, "The 257-node grid requires Steady Newton.", true]);
    await evaluate(() => {
      const form = document.getElementById("cavity-form");
      form.elements.method.value = "steady-newton";
      form.elements.method.dispatchEvent(new Event("input", { bubbles: true }));
      form.elements.include_grid_study.click();
      form.elements.include_pressure.click();
      form.requestSubmit();
    });
    await P.until("!document.getElementById('cavity-results').hidden && !document.getElementById('cavity-grid-study').hidden", 85000);
    const result = await evaluate(() => ({
      width: document.getElementById("cavity-field").width,
      pressureWidth: document.getElementById("cavity-pressure-field").width,
      columns: [...document.querySelectorAll("#cavity-grid-columns th")].slice(1).map(th => th.textContent),
      pressureSamples: document.querySelector("#cavity-grid-samples tr:last-child").cells.length - 1,
      ghiaHidden: getComputedStyle(document.getElementById("cavity-grid-ghia")).display === "none",
      ghiaSummary: document.getElementById("cavity-reference").textContent,
      pageWidth: document.documentElement.scrollWidth,
    }));
    assert.deepEqual(result, { width: 257, pressureWidth: 255, columns: ["65", "129", "257"], pressureSamples: 3, ghiaHidden: false, ghiaSummary: "u 0.0012 · v 0.0037", pageWidth: 390 });
    const pressure = await evaluate(() => {
      const panel = document.getElementById("cavity-pressure-reference");
      panel.open = true;
      const study = document.getElementById("cavity-grid-spectral-pressure");
      const cells = (row) => [...row.cells].slice(1).map((cell) => Number(cell.textContent));
      return {
        hidden: panel.hidden || getComputedStyle(study).display === "none",
        comparison: [...document.querySelectorAll("#cavity-pressure-reference-rows tr")].map(cells),
        nearLidLabel: document.querySelector("#cavity-pressure-reference-rows tr:last-child th").textContent,
        levels: [...study.rows].slice(1).map(cells),
        counts: [...study.rows].slice(1).map((row) => row.cells[0].textContent),
        pageWidth: document.documentElement.scrollWidth,
      };
    });
    assert.equal(pressure.hidden, false);
    assert.equal(pressure.pageWidth, 390);
    assert.equal(pressure.comparison.length, 3);
    assert.equal(pressure.nearLidLabel, "Near lid (4)");
    assert.equal(pressure.levels.length, 2);
    assert.deepEqual(pressure.counts, ["Vertical (15)", "Horizontal (15)"]);
    for (const [index, [rms, maximum]] of pressure.comparison.slice(0, 2).entries()) {
      const [coarse, medium, fine] = pressure.levels[index];
      assert.ok(coarse > medium && medium > fine && fine > 0);
      assert.equal(fine, rms);
      assert.ok(rms < maximum && maximum < 0.0018);
    }
    assert.ok(pressure.comparison[2][0] < 0.00046 && pressure.comparison[2][1] < 0.00055);
    const requestsBeforeMapChange = (await paths()).length;
    const map = await evaluate(() => {
      const select = document.getElementById("cavity-pressure-view");
      select.value = "extrapolated";
      select.dispatchEvent(new Event("change", { bubbles: true }));
      return {
        width: document.getElementById("cavity-pressure-field").width,
        fitHidden: getComputedStyle(document.getElementById("cavity-pressure-fit-row")).display === "none",
        note: document.getElementById("cavity-pressure-note").textContent,
        rms: [...document.querySelectorAll("#cavity-pressure-reference-rows tr")].map(row => Number(row.cells[1].textContent)),
        pageWidth: document.documentElement.scrollWidth,
      };
    });
    assert.equal(map.width, 127);
    assert.equal(map.fitHidden, true);
    assert.match(map.note, /33, 65, 129, and 257 grids/);
    assert.ok(map.rms[0] < 0.000010118 && map.rms[1] < 0.00000994);
    assert.ok(map.rms[2] < 0.00000433);
    assert.equal(map.pageWidth, 390);
    assert.equal((await paths()).length, requestsBeforeMapChange);
    const velocity = await evaluate(async () => {
      const panel = document.getElementById("cavity-velocity-estimate");
      panel.open = true;
      const savedCreate = URL.createObjectURL;
      const savedClick = HTMLAnchorElement.prototype.click;
      let blob, filename;
      try {
        URL.createObjectURL = (file) => { blob = file; return savedCreate.call(URL, file); };
        HTMLAnchorElement.prototype.click = function () { filename = this.download; };
        panel.querySelector("[data-export]").click();
        const xml = new DOMParser().parseFromString(await blob.text(), "application/xml");
        return {
          width: panel.querySelector("canvas").width,
          errors: document.getElementById("cavity-velocity-estimate-errors").textContent,
          divergence: document.getElementById("cavity-velocity-estimate-divergence").textContent.split(" → ").map(Number),
          filename,
          extent: xml.querySelector("StructuredGrid").getAttribute("WholeExtent"),
          vectors: xml.querySelector("PointData").getAttribute("Vectors"),
        };
      } finally {
        URL.createObjectURL = savedCreate;
        HTMLAnchorElement.prototype.click = savedClick;
      }
    });
    assert.equal(velocity.width, 129);
    assert.match(velocity.errors, /u \S+ → \S+ · v \S+ → \S+/);
    assert.ok(velocity.divergence[0] > 1 && velocity.divergence[1] < 1e-12);
    assert.equal(velocity.filename, "square-cavity-extrapolated-velocity.vts");
    assert.equal(velocity.extent, "0 128 0 128 0 0");
    assert.equal(velocity.vectors, "extrapolated_velocity_over_lid_speed");
    const vortices = await evaluate(() => {
      document.getElementById("cavity-vortices").open = true;
      const nodes = [...document.querySelectorAll(".cavity-vortex-marker")];
      const locations = nodes.map((node) => [parseFloat(node.style.left), parseFloat(node.style.top)]);
      return {
        markers: nodes.map((node) => node.textContent),
        locations,
        positions: [...document.querySelectorAll("#cavity-vortex-rows tr")].map((row) => row.cells[1].textContent),
        errors: [...document.querySelectorAll("#cavity-vortex-rows tr")].map((row) => Number(row.cells[3].textContent)),
        referenceHidden: document.getElementById("cavity-vortex-reference").hidden,
        pageWidth: document.documentElement.scrollWidth,
      };
    });
    assert.deepEqual(vortices.markers, ["P", "L", "R"]);
    assert.deepEqual(vortices.positions, ["(0.5311, 0.5656)", "(0.0832, 0.0778)", "(0.8640, 0.1121)"]);
    assert.ok(vortices.errors.every((value) => value > 0 && value < 0.0005));
    assert.ok(vortices.locations[1][0] < vortices.locations[0][0] && vortices.locations[0][0] < vortices.locations[2][0]);
    assert.ok(vortices.locations.slice(1).every(([, top]) => vortices.locations[0][1] < top));
    assert.equal(vortices.referenceHidden, false);
    assert.equal(vortices.pageWidth, 390);
  });

  await suite.test("mobile drawer works after scrolling and restores focus", async () => {
    await open("genel-bakis", 390);
    await evaluate(() => window.scrollTo(0, 500));
    await P.until("scrollY >= 490");
    await evaluate(() => document.querySelector(".nav-toggle").click());
    const nav = await evaluate(() => {
      const element = document.getElementById("side-nav");
      const bounds = element.getBoundingClientRect();
      return {
        top: Math.round(bounds.top),
        bar: Math.round(document.querySelector(".topbar").getBoundingClientRect().bottom),
        bottom: Math.round(bounds.bottom),
        viewport: innerHeight,
        scrollable: element.scrollHeight > element.clientHeight,
        scrollY,
        focused: element.contains(document.activeElement),
        inert: document.querySelector("main").inert,
        open: element.dataset.open,
        display: getComputedStyle(element).display,
        position: getComputedStyle(element).position,
        cssTop: getComputedStyle(element).top,
      };
    });
    assert.ok(nav.scrollY >= 490 && nav.scrollY <= 510);
    assert.equal(nav.top, nav.bar, JSON.stringify(nav));
    assert.equal(nav.bottom, nav.viewport);
    assert.ok(nav.scrollable && nav.focused && nav.inert);
    await key("Escape", "Escape", 27);
    assert.equal(await evaluate(() => document.activeElement.className), "nav-toggle");
    assert.equal(await evaluate(() => document.querySelector("main").inert), false);
    await evaluate(() => document.querySelector(".nav-toggle").click());
    await evaluate(() => document.querySelector('#side-nav a[href="#thermo"]').click());
    await P.until("document.activeElement.id === 'h-thermo'");
    assert.equal(await evaluate(() => document.querySelector(".nav-toggle").getAttribute("aria-expanded")), "false");
    await evaluate(() => document.querySelector(".nav-toggle").click());
    await evaluate(() => document.querySelector('#side-nav a[href="#thermo"]').click());
    assert.equal(await evaluate(() => document.activeElement.id), "h-thermo", "current link also closes the drawer");
    await evaluate(() => document.querySelector(".skip-link").click());
    assert.equal(await evaluate(() => document.activeElement.id), "main");
    assert.equal(await evaluate(() => location.hash), "#thermo");
    await send("Emulation.setDeviceMetricsOverride", { width: 320, height: 844, deviceScaleFactor: 1, mobile: true });
    await evaluate(() => { location.hash = "#%"; });
    await P.until("document.querySelector('main > .view:not([hidden])').id === 'genel-bakis'");
    assert.equal(await evaluate(() => document.documentElement.scrollWidth), 320);
  });
});
