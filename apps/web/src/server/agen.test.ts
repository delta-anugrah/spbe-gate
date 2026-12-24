import { mkdtemp, rm, writeFile } from "node:fs/promises";
import { createServer, type IncomingMessage, type Server, type ServerResponse } from "node:http";
import type { AddressInfo } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  AGEN_TIMEOUT_MS,
  agenAktivasi,
  agenDaftarTag,
  agenStatus,
  agenTarikDokumen,
  CEK_TIMEOUT_MS,
  cekDokumen,
} from "./agen";
import { HTTP, Problem } from "./http";

const warn = vi.hoisted(() => vi.fn());
vi.mock("../platform/frontend-log", () => ({ frontendLogger: () => ({ warn }) }));

type Handler = (req: IncomingMessage, res: ServerResponse, body: string) => void;

const STATUS = {
  activated: true,
  name: "PL-00012",
  kind: "SPBE",
  server: "https://mesin.example.test",
  certificate_expires_at: "2027-02-16T00:00:00Z",
  last_report_at: "2026-11-18T07:02:00Z",
  queue_size: 3,
  alarms: ["Sertifikat hampir habis."],
};

let server: Server;
let dir: string;
let tokenFile: string;
let handler: Handler;
let seen: { method?: string; url?: string; auth?: string; body: string };

const send = (res: ServerResponse, status: number, json: unknown): void => {
  res.writeHead(status, { "Content-Type": "application/json" }).end(JSON.stringify(json));
};

const failure = async (work: Promise<unknown>): Promise<Problem> => {
  const error = await work.then(
    () => undefined,
    (e: unknown) => e,
  );
  expect(error).toBeInstanceOf(Problem);
  return error as Problem;
};

beforeEach(async () => {
  warn.mockClear();
  dir = await mkdtemp(join(tmpdir(), "agen-test-"));
  tokenFile = join(dir, "serah-token");
  await writeFile(tokenFile, "tok-123\n");
  seen = { body: "" };
  handler = (_req, res) => send(res, HTTP.OK, STATUS);
  server = createServer((req, res) => {
    let body = "";
    req.on("data", (chunk: Buffer) => void (body += chunk.toString()));
    req.on("end", () => {
      seen = { method: req.method, url: req.url, auth: req.headers.authorization, body };
      handler(req, res, body);
    });
  });
  await new Promise<void>((done) => server.listen(0, "127.0.0.1", done));
  vi.stubEnv("APP_ENV", "test");
  vi.stubEnv("AGEN_URL", `http://127.0.0.1:${(server.address() as AddressInfo).port}`);
  vi.stubEnv("AGEN_TOKEN_FILE", tokenFile);
});

afterEach(async () => {
  vi.unstubAllEnvs();
  server.closeAllConnections();
  await new Promise((done) => server.close(done));
  await rm(dir, { recursive: true });
});

describe("agenStatus", () => {
  it("asks the agent with the trimmed token and returns its answer in camelCase", async () => {
    expect(await agenStatus()).toEqual({
      activated: true,
      name: "PL-00012",
      kind: "SPBE",
      server: "https://mesin.example.test",
      certificateExpiresAt: "2027-02-16T00:00:00Z",
      lastReportAt: "2026-11-18T07:02:00Z",
      lastDocumentsPullAt: null, // an older agent without the pull times
      lastMasterPullAt: null,
      queueSize: 3,
      alarms: ["Sertifikat hampir habis."],
    });
    expect(seen).toMatchObject({ method: "GET", url: "/v1/agent/status", auth: "Bearer tok-123" });
  });

  it("reads the SPA/LO and master pull times of a newer agent", async () => {
    handler = (_req, res) =>
      send(res, HTTP.OK, {
        ...STATUS,
        last_documents_pull_at: "2026-11-18T07:01:00Z",
        last_master_pull_at: null,
      });
    expect(await agenStatus()).toMatchObject({
      lastDocumentsPullAt: "2026-11-18T07:01:00Z",
      lastMasterPullAt: null,
    });
  });

  it("accepts an agent that is not active yet", async () => {
    const idle = { ...STATUS, activated: false, name: null, kind: null };
    handler = (_req, res) =>
      send(res, HTTP.OK, { ...idle, certificate_expires_at: null, last_report_at: null });
    expect(await agenStatus()).toMatchObject({
      activated: false,
      name: null,
      certificateExpiresAt: null,
    });
  });

  it("reads the token file again on every call", async () => {
    await agenStatus();
    await writeFile(tokenFile, "tok-456");
    await agenStatus();
    expect(seen.auth).toBe("Bearer tok-456");
  });

  it("is AGEN_DOWN when the agent is not listening", async () => {
    await new Promise((done) => server.close(done));
    expect((await failure(agenStatus())).reason).toBe("AGEN_DOWN");
    server = createServer(); // so afterEach has something to close
  });

  it.each([
    ["a non-JSON answer", (res: ServerResponse) => res.writeHead(HTTP.OK).end("<html>")],
    ["a wrong shape", (res: ServerResponse) => send(res, HTTP.OK, { activated: "ya" })],
    ["a bad token (401)", (res: ServerResponse) => res.writeHead(HTTP.UNAUTHORIZED).end()],
    ["an agent error (500)", (res: ServerResponse) => send(res, 500, {})],
  ])("is AGEN_DOWN on %s", async (_name, answer) => {
    handler = (_req, res) => answer(res);
    const problem = await failure(agenStatus());
    expect([problem.status, problem.reason]).toEqual([HTTP.BAD_GATEWAY, "AGEN_DOWN"]);
  });

  it("logs only the errno when the token file cannot be read", async () => {
    await rm(tokenFile);
    await failure(agenStatus());
    expect(warn).toHaveBeenCalledWith({ code: "ENOENT" }, expect.any(String));
    expect(JSON.stringify(warn.mock.calls)).not.toContain(tokenFile);
  });

  it("is AGEN_DOWN when the token file is missing, empty or not configured", async () => {
    await rm(tokenFile);
    expect((await failure(agenStatus())).reason).toBe("AGEN_DOWN");
    await writeFile(tokenFile, " \n");
    expect((await failure(agenStatus())).reason).toBe("AGEN_DOWN");
    vi.stubEnv("AGEN_TOKEN_FILE", "");
    expect((await failure(agenStatus())).reason).toBe("AGEN_DOWN");
    expect(seen.method).toBeUndefined(); // the agent was never asked
  });

  it("is AGEN_DOWN when the agent does not answer in time", async () => {
    handler = () => undefined; // never answers
    expect((await failure(agenStatus(50))).reason).toBe("AGEN_DOWN");
  });

  it("gives the agent 45 seconds for an activation", () => {
    expect(AGEN_TIMEOUT_MS).toBe(45_000);
  });
});

describe("agenAktivasi", () => {
  it("sends the code and returns the name and certificate end", async () => {
    handler = (_req, res) =>
      send(res, HTTP.CREATED, { name: "PL-00012", certificate_expires_at: "2027-02-16T00:00:00Z" });
    expect(await agenAktivasi("ABCD-EFGH-IJKL")).toEqual({
      name: "PL-00012",
      certificateExpiresAt: "2027-02-16T00:00:00Z",
    });
    expect(seen).toMatchObject({
      method: "POST",
      url: "/v1/agent/activation",
      auth: "Bearer tok-123",
    });
    expect(JSON.parse(seen.body)).toEqual({ code: "ABCD-EFGH-IJKL" });
  });

  it("is ACTIVATION_FAILED with the agent's text on 422", async () => {
    handler = (_req, res) => send(res, HTTP.UNPROCESSABLE, { message: "Kode tidak sah." });
    const problem = await failure(agenAktivasi("X"));
    expect([problem.status, problem.reason, problem.extra]).toEqual([
      HTTP.UNPROCESSABLE,
      "ACTIVATION_FAILED",
      { message: "Kode tidak sah." },
    ]);
  });

  it("is AGEN_DOWN when the 422 text is not a short string", async () => {
    handler = (_req, res) => send(res, HTTP.UNPROCESSABLE, { message: "x".repeat(1000) });
    expect((await failure(agenAktivasi("X"))).reason).toBe("AGEN_DOWN");
    handler = (_req, res) => send(res, HTTP.UNPROCESSABLE, { message: 7 });
    expect((await failure(agenAktivasi("X"))).reason).toBe("AGEN_DOWN");
  });

  it.each([HTTP.CONFLICT, HTTP.TOO_MANY])(
    "is ACTIVATION_BUSY on %i, with the agent's text",
    async (status) => {
      handler = (_req, res) => send(res, status, { message: "Aktivasi sedang berjalan." });
      const problem = await failure(agenAktivasi("X"));
      expect([problem.status, problem.reason, problem.extra]).toEqual([
        HTTP.CONFLICT,
        "ACTIVATION_BUSY",
        { message: "Aktivasi sedang berjalan." },
      ]);
    },
  );

  it("is ACTIVATION_BUSY_RETRY, with no text of its own, when the agent gave none", async () => {
    handler = (_req, res) => res.writeHead(HTTP.TOO_MANY).end();
    const problem = await failure(agenAktivasi("X"));
    expect([problem.status, problem.reason, problem.extra]).toEqual([
      HTTP.CONFLICT,
      "ACTIVATION_BUSY_RETRY",
      {},
    ]);
  });

  it.each([
    ["a bad token (401)", HTTP.UNAUTHORIZED, ""],
    ["an agent error (500)", 500, "{}"],
    ["a non-JSON 422", HTTP.UNPROCESSABLE, "oops"],
    ["a wrong 200", HTTP.OK, '{"nama":1}'],
  ])("is AGEN_DOWN on %s", async (_name, status, text) => {
    handler = (_req, res) => res.writeHead(status).end(text);
    expect((await failure(agenAktivasi("X"))).reason).toBe("AGEN_DOWN");
  });

  it("is AGEN_DOWN when the agent does not answer in time", async () => {
    handler = () => undefined;
    expect((await failure(agenAktivasi("X", 50))).reason).toBe("AGEN_DOWN");
  });
});

describe("cekDokumen", () => {
  const TAKEN = { ada: true, di_spbe_ini: false, status: "OPEN", spbe_nama: "SPBE Cianjur" };
  const DRAFT = { ...TAKEN, belum_lengkap: true }; // bpt 0.0.134's extra key passes through

  it("asks the agent for one number and returns the cloud's answer", async () => {
    handler = (_req, res) => send(res, HTTP.OK, { ...DRAFT, online: true, extra: 1 });
    expect(await cekDokumen("LO", "LO/9/1")).toEqual({ ...DRAFT, online: true });
    expect(seen).toMatchObject({ method: "POST", url: "/v1/agent/documents/lookup" });
    expect(JSON.parse(seen.body)).toEqual({ type: "LO", number: "LO/9/1" });
  });

  it("passes on the agent's own offline answer", async () => {
    handler = (_req, res) => send(res, HTTP.OK, { online: false });
    expect(await cekDokumen("SPA", "SPA-1")).toEqual({ online: false });
  });

  it.each([
    ["a wrong shape", (res: ServerResponse) => send(res, HTTP.OK, { online: true, ada: "ya" })],
    ["an agent error (500)", (res: ServerResponse) => send(res, 500, {})],
    ["a bad token (401)", (res: ServerResponse) => res.writeHead(HTTP.UNAUTHORIZED).end()],
  ])("counts %s as offline", async (_name, answer) => {
    handler = (_req, res) => answer(res);
    expect(await cekDokumen("LO", "LO/1")).toEqual({ online: false });
  });

  it("counts a missing agent or token as offline", async () => {
    await rm(tokenFile);
    expect(await cekDokumen("LO", "LO/1")).toEqual({ online: false });
  });

  it("counts an agent slower than its limit as offline", async () => {
    handler = () => undefined;
    expect(await cekDokumen("LO", "LO/1", 50)).toEqual({ online: false });
    expect(CEK_TIMEOUT_MS).toBe(3_500);
  });
});

describe("agenDaftarTag", () => {
  const TAG = { vehicle_id: "0193f000-0000-7000-8000-000000000001", epc: "E2801170AABB" };
  it("sends the vehicle and the EPC (no TID), passes the cloud on, else AGEN_DOWN", async () => {
    const baru = { online: true, hasil: "baru", id: "0193f000-0000-7000-8000-0000000000aa" };
    const tolak = { online: true, hasil: "tolak", alasan: "tag-ada" };
    for (const answer of [baru, tolak, { online: false }]) {
      handler = (_req, res) => send(res, HTTP.OK, answer);
      expect(await agenDaftarTag(TAG)).toEqual(answer);
    }
    expect([seen.url, JSON.parse(seen.body)]).toEqual(["/v1/agent/rfid-tags", TAG]);
    handler = (_req, res) => send(res, HTTP.OK, { ...baru, id: undefined }); // baru without its id
    expect((await failure(agenDaftarTag(TAG))).reason).toBe("AGEN_DOWN");
    handler = (_req, res) => send(res, HTTP.OK, { ...tolak, alasan: "lain" });
    expect((await failure(agenDaftarTag(TAG))).reason).toBe("AGEN_DOWN");
  });
});

describe("agenTarikDokumen", () => {
  it("asks the agent to pull now, under the old name on its 404, and returns whether that round finished", async () => {
    handler = (_req, res) => send(res, HTTP.OK, { done: true });
    expect(await agenTarikDokumen()).toEqual({ done: true });
    expect(seen).toMatchObject({ method: "POST", url: "/v1/agent/documents/sync" });
    expect(seen.auth).toBe("Bearer tok-123");
    // an agent from before the English names
    handler = (req, res) =>
      send(res, req.url === "/v1/agent/dokumen/tarik" ? HTTP.OK : HTTP.NOT_FOUND, { done: true });
    expect(await agenTarikDokumen()).toEqual({ done: true });
  });

  it("passes the masters' outcome on", async () => {
    handler = (_req, res) => send(res, HTTP.OK, { done: true, master: "failed" });
    expect(await agenTarikDokumen()).toEqual({ done: true, master: "failed" });
    handler = (_req, res) => send(res, HTTP.OK, { done: false, master: null });
    expect(await agenTarikDokumen()).toEqual({ done: false, master: null });
  });

  it.each([HTTP.CONFLICT, HTTP.TOO_MANY])("passes the agent's %s text on", async (status) => {
    handler = (_req, res) => send(res, status, { message: "Baru saja ditarik." });
    const problem = await failure(agenTarikDokumen());
    expect([problem.status, problem.reason, problem.extra]).toEqual([
      status,
      "PULL_REFUSED",
      { message: "Baru saja ditarik." },
    ]);
  });

  it.each([
    ["a 500", 500, {}],
    ["an answer outside the contract", HTTP.OK, { done: "ya" }],
    ["an unknown masters' outcome", HTTP.OK, { done: true, master: "maybe" }],
    ["a 429 without its text", HTTP.TOO_MANY, {}],
  ])("is AGEN_DOWN on %s", async (_name, status, json) => {
    handler = (_req, res) => send(res, status, json);
    expect((await failure(agenTarikDokumen())).reason).toBe("AGEN_DOWN");
  });
});
