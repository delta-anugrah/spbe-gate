/** Everything the practice page's screens ask the edge for, answered in the browser. */

import type { FaceCamera } from "../api";
import type { BarrierRelay, LoopView } from "../barrier";
import type { DocumentInput } from "../documents";
import type { FaceSeen } from "../face-seen";
import type { Health } from "../health";
import type { PcContext } from "../pc";
import type { TagSide } from "../rfid";
import { FACE_BOX, FACE_RATIO, facePicture, platePicture } from "./pictures";
import { type LaneId, LANES, PracticeGate, type Scene } from "./gate";
import { PracticeRegistry } from "./registry";
import type { Practice } from "./switch";

type Body = Record<string, unknown>;
type Answer = (match: string[], body: Body) => unknown;
type Route = [method: string, path: RegExp, answer: Answer];

/** The real screen a lesson works on. */
export type Screen = "gate" | "register";

/** A lesson's cue: a scene at the gate, or a new tag held to the reader. */
export type Cue = Scene | "tagHeld";

const PRESS_MS = 250; // a press shows its button busy for a moment, as on the real edge
const HEALTH: Health = {
  db: true,
  cameras: {},
  rfid: { "RFID-001": true },
  anpr: { "ANPR-001": true },
  outbox: { pending: 0, oldest_age_s: null },
  cloud_online: true,
};

const isLane = (id: string | undefined): id is LaneId => id === "IN-1" || id === "OUT-1";

const LOWER_RELAY = 2;

const portal = (lane: string): BarrierRelay => ({
  lane,
  module: "latihan",
  driver: "sim",
  coils: [1],
  close_coils: [LOWER_RELAY],
  ok: null,
  relays: null,
  emergency: { held: false, since: null },
  holdable: true,
});

const loop = (lane: string): LoopView => ({
  lane,
  module: "latihan",
  loop_input: 1,
  sensor: true,
  state: "clear",
  unreadable: false,
  since: null,
});

/** The lanes, their cameras and barriers. */
function gateRoutes(gate: PracticeGate, camera: FaceCamera, faceSeen: () => FaceSeen): Route[] {
  return [
    ["GET", /^\/lanes$/, () => LANES],
    ["GET", /^\/lanes\/([^/]+)$/, ([id]) => (isLane(id) ? gate.lane(id) : undefined)],
    [
      "POST",
      /^\/lanes\/([^/]+)\/([^/]+)$/,
      ([id, action], body) => (isLane(id) ? gate.act(id, action ?? "", body) : undefined),
    ],
    ["GET", /^\/io\/barriers$/, () => LANES.map((l) => portal(l.id))],
    ["GET", /^\/io\/loops$/, () => LANES.map((l) => loop(l.id))],
    ["GET", /^\/face\/cameras$/, () => [{ ...camera }]],
    [
      "PUT",
      /^\/face\/cameras\/[^/]+$/,
      (_, { on }) => {
        camera.on = on === true;
        return { ...camera };
      },
    ],
    ["GET", /^\/cameras\/[^/]+\/face$/, faceSeen],
  ];
}

/** Daftar Baru's lists and saves. */
function registryRoutes(r: PracticeRegistry): Route[] {
  return [
    ["GET", /^\/companies$/, () => r.companies],
    ["POST", /^\/companies$/, (_, b) => r.addCompany(b as never)],
    ["GET", /^\/vehicles$/, () => r.vehicles],
    ["POST", /^\/vehicles$/, (_, b) => r.addVehicle(b as never)],
    [
      "PUT",
      /^\/vehicles\/([^/]+)\/tag$/,
      ([id], b) => r.setTag(id ?? "", String(b.epc), b.side as TagSide),
    ],
    ["GET", /^\/crews$/, () => r.crews],
    ["POST", /^\/crews$/, (_, b) => r.addCrew(b as never)],
    ["GET", /^\/documents$/, () => r.documents],
    ["POST", /^\/documents$/, (_, b) => r.addDocument(b as DocumentInput)],
    ["GET", /^\/rfid-readers$/, () => r.setup],
    ["GET", /^\/rfid\/readers$/, () => r.readers()],
    ["GET", /^\/face\/cameras\/[^/]+\/capture$/, () => r.capture],
    ["POST", /^\/face\/drafts$/, () => r.takeFace()],
  ];
}

const bodyOf = (init: RequestInit): Body =>
  typeof init.body === "string" ? (JSON.parse(init.body) as Body) : {};

export interface Backend extends Practice {
  cue: (cue: Cue) => void;
  stop: () => void;
}

export interface Setup {
  switches: PcContext["switches"];
  screen: Screen;
  now: () => Date;
}

/** The practice's whole edge: its lanes and lists start afresh with every lesson. */
export function createBackend({ switches, screen, now }: Setup): Backend {
  const gate = new PracticeGate(switches, now);
  const registry = new PracticeRegistry(now);
  const camera: FaceCamera = { lane: "IN-1", on: true, tablet: false };
  // at the gate a driver is there while a truck is; Daftar Baru's sits there all along
  const someone = () => screen === "register" || gate.lane("IN-1").state !== "IDLE";
  const faceSeen = (): FaceSeen => ({
    box: someone() ? FACE_BOX : null,
    ratio: FACE_RATIO,
    ok: true,
    reason: null,
  });
  const routes = [
    ["GET", /^\/health$/, () => HEALTH] as Route,
    ...gateRoutes(gate, camera, faceSeen),
    ...registryRoutes(registry),
  ];

  async function answer(path: string, init: RequestInit): Promise<unknown> {
    const method = init.method ?? "GET";
    const plain = path.split("?")[0] ?? path;
    const route = routes.find(([m, rule]) => m === method && rule.test(plain));
    if (!route) throw new Error(`no practice answer for ${method} ${plain}`);
    const [, rule, reply] = route;
    if (method !== "GET") await new Promise((done) => setTimeout(done, PRESS_MS));
    const said = await reply((rule.exec(plain) ?? []).slice(1), bodyOf(init));
    if (said === undefined) throw new Error(`no practice answer for ${method} ${plain}`);
    return structuredClone(said);
  }

  return {
    answer,
    picture: (src) => {
      if (/\/face(\.mjpg|\.jpg)/.test(src)) return facePicture(someone());
      const lane = gate.lane(src.includes("OUT-1") ? "OUT-1" : "IN-1");
      const held = lane.state === "HOLD" || lane.state === "REJECTED";
      const at = lane.state === "IDLE" ? null : (lane.plate ?? (held ? null : "B 9123 KXA"));
      return platePicture(at);
    },
    cue: (cue) => {
      if (cue === "tagHeld") registry.tagHeld = true;
      else gate.play(cue);
    },
    stop: () => {
      gate.stop();
      registry.stop();
    },
  };
}
