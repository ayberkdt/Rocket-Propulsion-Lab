// A local server of the workbench for the browser checks.

import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createInterface } from "node:readline";

export async function startServer() {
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
