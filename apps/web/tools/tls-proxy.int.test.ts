import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync } from "node:fs";
import http from "node:http";
import https from "node:https";
import type { AddressInfo } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { afterAll, beforeAll, describe, expect, it } from "vitest";

import { start } from "./tls-proxy";

const TLS_SH = join(import.meta.dirname, "../../../deploy/pc-spbe/tls.sh");
const dir = join(mkdtempSync(join(tmpdir(), "tls-")), "tls");
type Answer = { status: number; headers: http.IncomingHttpHeaders; body: string };
let servers: http.Server[] = [];
let httpsPort = 0;
let caPort = 0;

const port = (s: http.Server) => (s.address() as AddressInfo).port;
const listening = (s: http.Server) => new Promise((ok) => s.once("listening", ok));

function get(url: string, headers: Record<string, string> = {}): Promise<Answer> {
  const lib = url.startsWith("https:") ? https : http;
  const ca = readFileSync(join(dir, "ca.crt"));
  return new Promise((ok, fail) => {
    lib
      .get(url, { ca, headers }, (res) => {
        let body = "";
        res.on("data", (c: Buffer) => (body += c.toString()));
        res.on("end", () => ok({ status: res.statusCode ?? 0, headers: res.headers, body }));
      })
      .on("error", fail);
  });
}

beforeAll(async () => {
  execFileSync("env", [`TLS_DIR=${dir}`, "TLS_IPS=127.0.0.1", "bash", TLS_SH]);
  // the web app stand-in: echoes what reached it
  const app = http.createServer((req, res) => {
    res.writeHead(200, { "content-type": "application/json" });
    res.end(JSON.stringify({ url: req.url, headers: req.headers }));
  });
  app.listen(0);
  await listening(app);
  const { secure, plain } = start({
    dir,
    target: `http://127.0.0.1:${port(app)}`,
    httpsPort: 0,
    caPort: 0,
  });
  await Promise.all([listening(secure), listening(plain)]);
  servers = [app, secure, plain];
  httpsPort = port(secure);
  caPort = port(plain);
});

afterAll(() => servers.forEach((s) => s.close()));

describe("the PC SPBE's HTTPS proxy", () => {
  it("serves the web app over HTTPS with a certificate the CA signed, scheme and client from this hop", async () => {
    const r = await get(`https://127.0.0.1:${httpsPort}/gate?x=1`, {
      "x-forwarded-for": "6.6.6.6",
      "x-forwarded-proto": "http",
    });
    const seen = JSON.parse(r.body) as { url: string; headers: Record<string, string> };

    expect(r.status).toBe(200);
    expect(seen.url).toBe("/gate?x=1");
    expect(seen.headers["x-forwarded-proto"]).toBe("https");
    expect(seen.headers["x-forwarded-for"]).toMatch(/127\.0\.0\.1$/);
    expect(seen.headers.host).toBe(`127.0.0.1:${httpsPort}`);
  });

  it("hands out the CA and the steps on plain HTTP, and nothing else", async () => {
    const ca = await get(`http://127.0.0.1:${caPort}/spbe-gate-ca.crt`);
    const steps = await get(`http://127.0.0.1:${caPort}/`, { host: "<script>" });
    const other = await get(`http://127.0.0.1:${caPort}/gate`);

    expect(ca.headers["content-type"]).toBe("application/x-x509-ca-cert");
    expect(ca.body).toBe(readFileSync(join(dir, "ca.crt"), "utf8"));
    expect(steps.body).toContain("Sertifikat CA");
    expect(steps.body).not.toContain("<script>");
    expect(other.status).toBe(404);
  });
});
