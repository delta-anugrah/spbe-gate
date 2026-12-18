// Test only: fake agen-lokasi and edge process, so e2e never reaches a dev edge on :8011.
import { mkdirSync, writeFileSync } from "node:fs";
import type { IncomingMessage } from "node:http";
import { createServer } from "node:http";
import { dirname } from "node:path";

import {
  AGEN_HOST,
  AGEN_PORT,
  AGEN_TOKEN,
  AGEN_TOKEN_FILE,
  AGEN_URL,
  GOOD_CODE,
} from "./fake-agent-config.ts";

const OK = 200;
const CREATED = 201;
const UNAUTHORIZED = 401;
const NOT_FOUND = 404;
const UNPROCESSABLE = 422;
const SERVER_ERROR = 500;
const BAD_GATEWAY = 502;
const TOKEN_FILE_MODE = 0o600;
const AGENT = "/v1/agent";

const REFUSAL =
  "Kode aktivasi tidak sah atau sudah tidak berlaku. Buat kode baru di halaman Bengkel.";
const PC = { name: "PL-00012", certificate_expires_at: "2027-02-16T00:00:00Z" };

type Answer = [number, unknown];

// the test drives this through POST /test/mode: reset (not activated, up) or down (every agent call but the document check fails)
const state = { active: false, down: false };

function status(): Answer {
  return [
    OK,
    {
      activated: state.active,
      name: state.active ? PC.name : null,
      kind: state.active ? "SPBE" : null,
      server: "mesin.pertapas.id",
      certificate_expires_at: state.active ? PC.certificate_expires_at : null,
      last_report_at: state.active ? new Date().toISOString() : null, // fresh: the gate's SPA/LO check skips the cloud on an old one
      queue_size: 0,
      alarms: [],
    },
  ];
}

function activate(code: unknown): Answer {
  if (typeof code !== "string" || code.replaceAll("-", "") !== GOOD_CODE.replaceAll("-", "")) {
    return [UNPROCESSABLE, { message: REFUSAL }];
  }
  state.active = true;
  return [CREATED, PC];
}

async function readJson(req: IncomingMessage): Promise<Record<string, unknown>> {
  const chunks: Buffer[] = [];
  for await (const chunk of req) chunks.push(chunk as Buffer);
  return JSON.parse(Buffer.concat(chunks).toString() || "{}") as Record<string, unknown>;
}

async function agentCall(req: IncomingMessage): Promise<Answer> {
  if (req.headers.authorization !== `Bearer ${AGEN_TOKEN}`) return [UNAUTHORIZED, {}];
  // the cloud's SPA/LO register, before `down`: that mode is aktivasi-pc's, and dokumen-gate runs beside it
  if (req.url === `${AGENT}/dokumen/cek` && req.method === "POST") {
    return [OK, { online: true, ada: false, di_spbe_ini: false, status: null, spbe_nama: null }];
  }
  if (req.url === `${AGENT}/dokumen/tarik` && req.method === "POST") {
    return [OK, { done: true, master: "ok" }]; // the sidebar's "Tarik data"
  }
  if (state.down) return [SERVER_ERROR, {}];
  if (req.url === `${AGENT}/status`) return status();
  if (req.url === `${AGENT}/activation` && req.method === "POST") {
    return activate((await readJson(req)).code);
  }
  return [NOT_FOUND, {}];
}

/** The edge: its typed-plate rules (the web app checked the pattern first), and down for everything else, as when absent. */
function edgeCall(req: IncomingMessage): Answer {
  const url = new URL(req.url ?? "/", AGEN_URL);
  if (url.pathname !== "/api/anpr/plate")
    return [BAD_GATEWAY, { detail: { reason: "PROCESS_DOWN" } }];
  const display = (url.searchParams.get("text") ?? "").trim().toUpperCase().replace(/\s+/g, " ");
  return [OK, { display, key: display.replaceAll(" ", "") }];
}

async function answer(req: IncomingMessage): Promise<Answer> {
  if (req.url === "/ready") return [OK, {}];
  if (req.url?.startsWith("/api/")) return edgeCall(req);
  if (req.url === "/test/mode" && req.method === "POST") {
    state.down = (await readJson(req)).mode === "down";
    state.active = false;
    return [OK, {}];
  }
  return req.url?.startsWith(`${AGENT}/`) ? agentCall(req) : [NOT_FOUND, {}];
}

mkdirSync(dirname(AGEN_TOKEN_FILE), { recursive: true });
writeFileSync(AGEN_TOKEN_FILE, AGEN_TOKEN, { mode: TOKEN_FILE_MODE });

createServer((req, res) => {
  void answer(req).then(([code, body]) => {
    res.writeHead(code, { "Content-Type": "application/json" }).end(JSON.stringify(body));
  });
}).listen(AGEN_PORT, AGEN_HOST);
