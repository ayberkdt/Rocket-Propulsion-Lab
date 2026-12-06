import { spawn } from "node:child_process";
import { existsSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

export const sleep = (ms) => new Promise((done) => setTimeout(done, ms));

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

export async function launch() {
  const profile = mkdtempSync(join(tmpdir(), "rpl-chromium-"));
  const child = spawn(browserPath(), [
    "--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "--hide-scrollbars",
    "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--no-first-run", "--no-default-browser-check",
    "--disable-background-networking", "--window-size=1440,900", "about:blank",
  ], { stdio: "ignore", windowsHide: true });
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
    const exited = child.exitCode === null
      ? new Promise((done) => child.once("exit", done))
      : Promise.resolve();
    await Promise.race([send("Browser.close").catch(() => {}), exited, sleep(1500)]);
    await Promise.race([exited, sleep(3000)]);
    if (child.exitCode === null) child.kill();
    socket.close();
    await Promise.race([exited, sleep(3000)]);
    for (let attempt = 0; attempt < 10; attempt++) {
      try { rmSync(profile, { recursive: true, force: true }); return; } catch { await sleep(500); }
    }
    console.warn(`could not remove the browser profile ${profile}`);
  };
  return { send, close };
}

export function page(send, base) {
  const evaluate = async (expression) => {
    const result = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (result.exceptionDetails) throw new Error(result.exceptionDetails.exception?.description ?? expression);
    return result.result.value;
  };
  return {
    evaluate,
    async open(url, width, height) {
      await send("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: 1, mobile: false });
      await send("Page.navigate", { url: base + url });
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
