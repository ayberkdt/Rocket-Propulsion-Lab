// Solves every form of the workbench with its default values in a real browser.
//
//     PYTHONPATH=src node scripts/verify_web_forms.mjs [verification/browser_forms.json]
//
// A form counts as solved when its request was answered without an error and its message shows a
// result. Forms that need a file from the user are listed as such. The optional argument stores
// the record from which scripts/evidence.py takes the numbers. Exit code 1 if a form fails.

import { writeFileSync } from "node:fs";
import { launch, page, sleep } from "./chromium.mjs";
import { startServer } from "./web_server.mjs";

function watchRequests() {
  const original = window.fetch.bind(window);
  window.formCheck = { requests: [], errors: [] };
  window.addEventListener("error", (event) => window.formCheck.errors.push(event.message));
  window.addEventListener("unhandledrejection", (event) => window.formCheck.errors.push(String(event.reason)));
  window.fetch = async (input, options) => {
    const path = new URL(input.url ?? input, location.href).pathname;
    const entry = { path, method: options?.method ?? "GET", status: null };
    window.formCheck.requests.push(entry);
    try {
      const response = await original(input, options);
      entry.status = response.status;
      return response;
    } catch (error) {
      entry.status = 0;
      throw error;
    }
  };
}

const { server, base } = await startServer();
const browser = await launch();
const { send } = browser;
const P = page(send, base);
const evaluate = (func, ...args) => P.evaluate(`(${func})(...${JSON.stringify(args)})`);
const rows = [];
try {
  await send("Page.enable");
  await send("Page.addScriptToEvaluateOnNewDocument", { source: `(${watchRequests})()` });
  await P.open("/", 1440, 900);
  await P.until("document.documentElement.dataset.shellReady === 'true'");
  const forms = await evaluate(() => [...document.querySelectorAll("main form")].map((form) => ({
    id: form.id, view: form.closest(".view.module")?.id ?? "",
    needsFile: Boolean(form.querySelector("input[type=file][required]")),
  })));
  for (const { id, view, needsFile } of forms) {
    const start = Date.now();
    await evaluate((hash) => { location.hash = hash; }, view);
    await P.until(`!document.getElementById(${JSON.stringify(view)}).hidden`, 15000);
    if (needsFile) {
      rows.push({ form: id, view, state: "needs a file from the user", routes: [] });
      continue;
    }
    // The first solve starts by itself when a view is opened; the check waits for it and solves again.
    await P.until(`!document.querySelector('#${id} button[type=submit]').disabled`, 120000).catch(() => {});
    const count = await evaluate((name) => {
      const known = window.formCheck.requests.length;
      document.getElementById(name).requestSubmit();
      return known;
    }, id);
    await sleep(50);
    await P.until(`!document.querySelector('#${id} button[type=submit]').disabled
      && window.formCheck.requests.slice(${count}).every((entry) => entry.status !== null)`, 180000).catch(() => {});
    const found = await evaluate((name, known) => {
      const form = document.getElementById(name);
      const message = form.querySelector(".form-message") ?? form.closest(".module").querySelector(".form-message, [role=status]");
      const made = window.formCheck.requests.slice(known).filter((entry) => entry.path.startsWith("/api/v1/"));
      return {
        message: message?.textContent.trim() ?? "", tone: message?.dataset.tone ?? message?.className ?? "",
        invalid: [...form.elements].filter((field) => field.willValidate && !field.checkValidity()).map((field) => field.name),
        requests: made, errors: window.formCheck.errors.splice(0),
      };
    }, id, count);
    const failed = found.errors.length > 0 || found.invalid.length > 0 || /error/.test(found.tone)
      || found.requests.some((entry) => entry.status !== 200);
    rows.push({
      form: id, view, state: failed ? "failed" : "solved",
      routes: [...new Set(found.requests.map((entry) => entry.path))], message: found.message,
      ...(failed ? { detail: found } : {}),
    });
    console.log(`${failed ? "FAILED" : "solved"}  ${id}  ${Date.now() - start} ms  ${found.message.slice(0, 90)}`);
  }
  const version = await send("Browser.getVersion");
  const counted = (state) => rows.filter((row) => row.state === state).length;
  const record = {
    date: new Date().toISOString().slice(0, 10), browser: version.product, forms: rows.length,
    solved: counted("solved"), failed: counted("failed"), need_a_file: counted("needs a file from the user"),
    rows: rows.map(({ form, view, state, routes }) => ({ form, view, state, routes })),
  };
  console.log(JSON.stringify({ ...record, rows: undefined }));
  if (process.argv[2]) writeFileSync(process.argv[2], JSON.stringify(record, null, 1) + "\n");
  process.exitCode = Number(record.failed > 0);
} finally {
  await browser.close();
  server.kill();
}
