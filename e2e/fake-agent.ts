// Test only: fake agen-lokasi and edge process, so e2e never reaches a dev edge on :8011.
import { randomUUID } from "node:crypto";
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
  TAG_OFFLINE,
  TAG_TAKEN,
} from "./fake-agent-config.ts";

const OK = 200;
const CREATED = 201;
const NO_CONTENT = 204;
const BAD_REQUEST = 400;
const UNAUTHORIZED = 401;
const NOT_FOUND = 404;
const CONFLICT = 409;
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

/** The cloud's tag registration, chosen by the EPC's first characters (TAG_OFFLINE, TAG_TAKEN); any other is new. */
function daftarTag(epc: unknown): Answer {
  if (typeof epc !== "string") return [BAD_REQUEST, { message: "Badan tidak sah." }];
  if (epc.startsWith(TAG_OFFLINE)) return [OK, { online: false }];
  if (epc.startsWith(TAG_TAKEN)) {
    return [OK, { online: true, hasil: "tolak", alasan: "tag-dipakai" }];
  }
  return [OK, { online: true, hasil: "baru", id: randomUUID() }];
}

async function readJson(req: IncomingMessage): Promise<Record<string, unknown>> {
  const chunks: Buffer[] = [];
  for await (const chunk of req) chunks.push(chunk as Buffer);
  return JSON.parse(Buffer.concat(chunks).toString() || "{}") as Record<string, unknown>;
}

// the cloud's relays (POST), answered before `down`: that mode is aktivasi-pc's, and dokumen-gate runs beside it
const RELAYS: Record<string, (req: IncomingMessage) => Answer | Promise<Answer>> = {
  [`${AGENT}/documents/lookup`]: () => [
    OK,
    { online: true, ada: false, di_spbe_ini: false, status: null, spbe_nama: null },
  ],
  [`${AGENT}/documents/sync`]: () => [OK, { done: true, master: "ok" }], // the sidebar's "Tarik data"
  [`${AGENT}/rfid-tags`]: async (req) => daftarTag((await readJson(req)).epc),
  [`${AGENT}/master-data/lookup`]: () => [OK, { online: false }], // the web app does not look tags up yet
};

async function agentCall(req: IncomingMessage): Promise<Answer> {
  if (req.headers.authorization !== `Bearer ${AGEN_TOKEN}`) return [UNAUTHORIZED, {}];
  const relay = req.method === "POST" ? RELAYS[req.url ?? ""] : undefined;
  if (relay) return relay(req);
  if (state.down) return [SERVER_ERROR, {}];
  if (req.url === `${AGENT}/status`) return status();
  if (req.url === `${AGENT}/activation` && req.method === "POST") {
    return activate((await readJson(req)).code);
  }
  return [NOT_FOUND, {}];
}

// "Cek pembaruan": the first press writes the request, a second within 2 min is the same one
const update: { asked: string | null } = { asked: null };

/** The updater's status.json as the edge shows it: waiting for empty lanes, the cloud's target 0.1.7. */
function pcUpdate(): Answer {
  return [
    OK,
    {
      tersedia: true,
      versi_app: "0.1.6",
      diminta: update.asked,
      terpasang: "0.1.6",
      tujuan: "0.1.7",
      langkah: "tunggu-lajur",
      hasil: "berjalan",
      kode: "tujuan-berubah",
      pemicu: "tablet",
      jeda: false,
      diperiksa: "2026-12-20T02:00:00Z",
      waktu: "2026-12-20T02:01:00Z",
      pesan: null,
    },
  ];
}

// Palang Darurat's portal: Gate 1 shared by IN-1 and OUT-1, a truck on its loop, so every Turun is refused
const portal: { since: string | null } = { since: null };
const EMERGENCY = /^\/api\/v1\/io\/barriers\/(IN|OUT)-1\/emergency$/;

function barriers(): Answer {
  const lane = (id: string) => ({
    lane: id,
    module: "relay-wifi",
    driver: "esp32_http",
    coils: [1, 3],
    close_coils: [2, 4],
    ok: true,
    relays: "0000",
    emergency: { held: portal.since !== null, since: portal.since },
    holdable: true, // it has lowering relays
  });
  return [OK, [lane("IN-1"), lane("OUT-1")]];
}

function loops(): Answer {
  const loop = (id: string, state: string) => ({
    lane: id,
    module: "relay-wifi",
    loop_input: 1,
    sensor: true,
    state,
    unreadable: false,
    since: "2026-12-22T01:00:00Z",
  });
  return [OK, [loop("IN-1", "occupied"), loop("OUT-1", "clear")]];
}

/** The edge's emergency press: a raise holds the portal, Selesai darurat ends the hold, a lowering meets the truck. */
async function emergency(req: IncomingMessage): Promise<Answer> {
  const { action } = await readJson(req);
  if (action !== "open" && action !== "close" && action !== "end_hold")
    return [UNPROCESSABLE, { detail: { reason: "BAD_ACTION" } }];
  if (action === "close") return [CONFLICT, { detail: { reason: "LOOP_OCCUPIED" } }];
  portal.since = action === "open" ? new Date().toISOString() : null;
  return [NO_CONTENT, null];
}

// Palang Darurat's routes: method, path, answer
const IO: [string, RegExp, (req: IncomingMessage) => Answer | Promise<Answer>][] = [
  ["GET", /^\/api\/v1\/io\/barriers$/, barriers],
  ["GET", /^\/api\/v1\/io\/loops$/, loops],
  ["POST", EMERGENCY, emergency],
];

/** The edge: its typed-plate rules (the web app checked the pattern first), the update card, Palang Darurat, and down for everything else, as when absent. */
async function edgeCall(req: IncomingMessage): Promise<Answer> {
  const url = new URL(req.url ?? "/", AGEN_URL);
  const io = IO.find(([method, path]) => method === req.method && path.test(url.pathname));
  if (io) return io[2](req);
  if (url.pathname === "/api/v1/updates" && req.method === "GET") return pcUpdate();
  if (url.pathname === "/api/v1/updates/checks" && req.method === "POST") {
    const first = update.asked === null;
    update.asked ??= new Date().toISOString();
    return [OK, { diminta: first, sudah: !first }];
  }
  if (url.pathname !== "/api/v1/anpr/plate")
    return [BAD_GATEWAY, { detail: { reason: "PROCESS_DOWN" } }];
  const display = (url.searchParams.get("text") ?? "").trim().toUpperCase().replace(/\s+/g, " ");
  return [OK, { display, key: display.replaceAll(" ", "") }];
}

async function answer(req: IncomingMessage): Promise<Answer> {
  if (req.url === "/ready") return [OK, {}];
  if (req.url?.startsWith("/api/v1/")) return edgeCall(req);
  if (req.url === "/test/mode" && req.method === "POST") {
    state.down = (await readJson(req)).mode === "down";
    state.active = false;
    return [OK, {}];
  }
  if (req.url === "/test/barriers" && req.method === "POST") {
    portal.since = null; // palang-darurat's start: no hold left by an earlier run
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
