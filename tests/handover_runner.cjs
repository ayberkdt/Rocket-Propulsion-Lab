/* Evaluates the steps of the browser for tests/test_chain.py: the declared ones of web/chain.js and the ones
 * written by hand before. Reads [{ form, inputs, data }] and writes one row per step and case. */
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");

const web = path.join(__dirname, "..", "src", "rocket_propulsion", "web");
const page = { module: {}, document: { getElementById: () => null, addEventListener: () => {}, querySelectorAll: () => [] } };
page.module.exports = {};
vm.createContext(page);
// One script, as const CHAIN is not a property of the page.
vm.runInContext(["chain.js", "handover.js"].map((name) => fs.readFileSync(path.join(web, name), "utf-8")).join("\n") + "\nmodule.steps = CHAIN.steps;", page);
const { exports: { filled }, steps } = page.module;
const byHand = require("./reference_data/handover_by_hand.cjs");

const rows = [];
for (const [index, { form, inputs, data }] of JSON.parse(fs.readFileSync(0, "utf-8")).entries()) {
  for (const [place, step] of steps.entries()) {
    if (step.from !== form) continue;
    const old = byHand.find(({ from, to, role, label }) => from === step.from && to === step.to && (role ?? null) === step.role && label === step.label);
    for (const linked of [false, true]) {
      rows.push({ case: index, step: place, linked, declared: filled(step, { inputs, data }, linked), written: old?.values(data, inputs, linked) ?? null });
    }
  }
}
process.stdout.write(JSON.stringify({ rows, byHand: byHand.length }, (_, value) => (value === undefined ? null : value)));
