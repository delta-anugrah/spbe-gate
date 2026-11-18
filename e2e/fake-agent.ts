// Test only: stands in for the location agent (agen-lokasi) that /api/pc talks to; started by playwright.config.ts.
import { mkdirSync, writeFileSync } from "node:fs";
import type { IncomingMessage } from "node:http";
import { createServer } from "node:http";
import { dirname } from "node:path";

import {
  AGEN_HOST,
  AGEN_PORT,
  AGEN_TOKEN,
  AGEN_TOKEN_FILE,
  GOOD_CODE,
} from "./fake-agent-config.ts";

const OK = 200;
const UNAUTHORIZED = 401;
const NOT_FOUND = 404;
const UNPROCESSABLE = 422;
const SERVER_ERROR = 500;
const TOKEN_FILE_MODE = 0o600;
const AGENT = "/agen/v1";

const REFUSAL =
  "Kode aktivasi tidak sah atau sudah tidak berlaku. Buat kode baru di halaman Bengkel.";
const PC = { nama: "PL-00012", sertifikat_sampai: "2027-02-16T00:00:00Z" };

type Answer = [number, unknown];

// the test drives this through POST /test/mode: reset (not activated, up) or down (every agent call fails)
const state = { active: false, down: false };

function status(): Answer {
  return [
    OK,
    {
      aktif: state.active,
      nama: state.active ? PC.nama : null,
      jenis: state.active ? "SPBE" : null,
      server: "mesin.pertapas.id",
      sertifikat_sampai: state.active ? PC.sertifikat_sampai : null,
      lapor_terakhir: state.active ? "2026-11-18T07:02:00Z" : null,
      antrian: 0,
      alarm: [],
    },
  ];
}

function activate(code: unknown): Answer {
  if (typeof code !== "string" || code.replaceAll("-", "") !== GOOD_CODE.replaceAll("-", "")) {
    return [UNPROCESSABLE, { alasan: REFUSAL }];
  }
  state.active = true;
  return [OK, PC];
}

async function readJson(req: IncomingMessage): Promise<Record<string, unknown>> {
  const chunks: Buffer[] = [];
  for await (const chunk of req) chunks.push(chunk as Buffer);
  return JSON.parse(Buffer.concat(chunks).toString() || "{}") as Record<string, unknown>;
}

async function agentCall(req: IncomingMessage): Promise<Answer> {
  if (req.headers.authorization !== `Bearer ${AGEN_TOKEN}`) return [UNAUTHORIZED, {}];
  if (state.down) return [SERVER_ERROR, {}];
  if (req.url === `${AGENT}/status`) return status();
  if (req.url === `${AGENT}/aktivasi` && req.method === "POST") {
    return activate((await readJson(req)).kode);
  }
  return [NOT_FOUND, {}];
}

async function answer(req: IncomingMessage): Promise<Answer> {
  if (req.url === "/ready") return [OK, {}];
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
