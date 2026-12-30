/** The practice page's two lanes: what the edge would answer, moved on by the lesson (`play`) and by the gate keeper's own presses. */

import type { Lane, LaneInfo } from "../api";
import type { PcContext } from "../pc";
import { document, DRIVER, STRANGER, TRUCK, TRUCK_NO_TAG } from "./data";

export type LaneId = "IN-1" | "OUT-1";
/** What happens at the gate next; a lesson's step starts one. */
export type Scene =
  | "clear" // both lanes empty
  | "truckIn"
  | "checkIn" // the truck is known: on to its document or the driver's face
  | "leaveIn"
  | "truckOut"
  | "checkOut"
  | "leaveOut"
  | "failedFace"
  | "failedTag"
  | "heldStranger";

export const LANES: LaneInfo[] = [
  { id: "IN-1", direction: "IN", purpose: "MIXED", face_required: true },
  { id: "OUT-1", direction: "OUT", purpose: "MIXED", face_required: false },
];

// how long each read takes: slow enough to be seen, short enough not to bore
export const READ_MS = { rfid: 1200, plate: 2600, face: 2600, visit: 1600 };

const MATCH = { reason: "MATCH", score: 0.82, live: 0.97 };
const NO_MATCH = { reason: "NO_MATCH", score: 0.21, live: 0.96 };
const VISIT = "latihan-kunjungan-1";

type Switches = PcContext["switches"];
type Patch = Partial<Lane>;

function idleLane(id: LaneId, switches: Switches): Lane {
  return {
    ...switches,
    lane: id,
    direction: id === "IN-1" ? "IN" : "OUT",
    state: "IDLE",
    since: null,
    attempt_id: null,
    flow: null,
    vehicle: null,
    rfid_epc: null,
    plate: null,
    document: null,
    crew: null,
    face: null,
    hold: null,
    can_allow: false,
    flags: [],
    barrier: "closed",
    visit_id: null,
    loop_sensor: true,
    sop: false, // shortcut: SOP-OPS-002's steps are not practised, add them once a site switches them on
    manager_hold: false,
    facility_ready: true,
    checklist: [],
    inside: null,
    plate_reread: false,
    face_rescan: false,
    mode: "AUTO",
    scan_left_s: null,
  };
}

const vehicleOf = (v: typeof TRUCK) => ({ id: v.id, plate: v.plate, type: v.type });

/** The gate as the lesson works it. `now` stamps a pass. */
export class PracticeGate {
  private lanes: Record<LaneId, Lane>;
  private timers: Record<LaneId, ReturnType<typeof setTimeout>[]> = { "IN-1": [], "OUT-1": [] };
  private passes = 0;

  constructor(
    private readonly switches: Switches,
    private readonly now: () => Date,
  ) {
    this.lanes = {
      "IN-1": idleLane("IN-1", switches),
      "OUT-1": idleLane("OUT-1", switches),
    };
  }

  lane(id: LaneId): Lane {
    return structuredClone(this.lanes[id]);
  }

  stop(): void {
    for (const id of ["IN-1", "OUT-1"] as const) this.still(id);
  }

  /** The lesson's cue; one already past (its press made early) changes nothing. */
  play(scene: Scene): void {
    if (scene === "clear") {
      this.empty("IN-1");
      this.empty("OUT-1");
    } else if (scene === "leaveIn") this.empty("IN-1");
    else if (scene === "leaveOut") this.empty("OUT-1");
    else if (scene === "truckIn") this.arrive("IN-1");
    else if (scene === "truckOut") this.arrive("OUT-1");
    else if (scene === "checkIn") this.checkIn();
    else if (scene === "checkOut") this.checkOut();
    else this.failed(scene);
  }

  /** A press on the lane's panel: its new state, or undefined for one the practice does not know. */
  act(id: LaneId, action: string): Lane | undefined {
    const does: Record<string, () => void> = {
      reset: () => this.empty(id),
      leave: () => this.empty(id),
      ppe: () => undefined,
      recheck: () => undefined,
      "reread-plate": () => undefined,
      document: () => this.takeDocument(id),
      "retry-face": () => this.checkFace(id),
      checklist: () => this.open(id),
      "exit-qty": () => this.open(id),
      override: () => this.set(id, { state: "REJECTED", hold: null }), // only an unknown truck is held
    };
    const run = does[action];
    if (!run) return undefined;
    run();
    return this.lane(id);
  }

  private still(id: LaneId): void {
    this.timers[id].forEach(clearTimeout);
    this.timers[id] = [];
  }

  private set(id: LaneId, patch: Patch): void {
    this.lanes[id] = { ...this.lanes[id], ...patch };
  }

  private later(id: LaneId, ms: number, run: () => void): void {
    this.timers[id].push(setTimeout(run, ms));
  }

  private empty(id: LaneId): void {
    this.still(id);
    this.lanes[id] = idleLane(id, this.switches);
  }

  private begin(id: LaneId, patch: Patch): void {
    this.empty(id);
    this.passes += 1;
    this.set(id, {
      state: "IDENTIFYING",
      since: this.now().toISOString(),
      attempt_id: `latihan-${this.passes}`,
      flow: "DISPATCH",
      ...patch,
    });
  }

  /** A truck stops at the lane: its tag is read, then its plate (lane OUT only while the exit reads plates). */
  private arrive(id: LaneId): void {
    this.begin(id, {});
    const vehicle = vehicleOf(TRUCK);
    this.later(id, READ_MS.rfid, () =>
      this.set(id, {
        rfid_epc: TRUCK.tags[0]?.epc ?? null,
        vehicle,
        plate_by_tag: id === "IN-1", // as a site with "Plat dari RFID" on, the default
      }),
    );
    if (id === "OUT-1" && !this.switches.exit_plate_check) return;
    this.later(id, READ_MS.plate, () => this.set(id, { plate: TRUCK.plate }));
  }

  private checkIn(): void {
    if (this.lanes["IN-1"].state !== "IDENTIFYING") return;
    if (this.switches.doc_check) this.set("IN-1", { state: "DOC_CHECK" });
    else this.checkFace("IN-1");
  }

  private takeDocument(id: LaneId): void {
    const { type, number, qty, uom } = document(this.now());
    this.set(id, { document: { type, number, qty, uom } });
    this.checkFace(id);
  }

  private checkFace(id: LaneId): void {
    this.still(id);
    this.set(id, { state: "FACE_CHECK", flags: [], face_rescan: false });
    this.later(id, READ_MS.face, () =>
      this.set(id, { state: "CHECKLIST", face: MATCH, crew: DRIVER }),
    );
  }

  private checkOut(): void {
    if (this.lanes["OUT-1"].state !== "IDENTIFYING") return;
    this.set("OUT-1", { state: "VISIT_CHECK" });
    this.later("OUT-1", READ_MS.visit, () => {
      const { type, number, qty, uom } = document(this.now());
      const paper = this.switches.doc_check ? { type, number, qty, uom } : null;
      this.set("OUT-1", { visit_id: VISIT, document: paper });
      if (this.switches.exit_check) this.set("OUT-1", { state: "EXIT_CHECK" });
      else this.open("OUT-1");
    });
  }

  private open(id: LaneId): void {
    this.set(id, { state: "PASSING", barrier: "open" });
  }

  /** A failed check as `enforcement: warn` leaves it: on to the checklist, flagged; only an unknown truck is held. */
  private failed(scene: "failedFace" | "failedTag" | "heldStranger"): void {
    const patches: Record<typeof scene, Patch> = {
      failedFace: {
        state: "CHECKLIST",
        rfid_epc: TRUCK.tags[0]?.epc ?? null,
        plate: TRUCK.plate,
        vehicle: vehicleOf(TRUCK),
        flags: ["FACE_MISMATCH"],
        face: NO_MATCH,
        face_rescan: true,
      },
      failedTag: {
        state: "CHECKLIST",
        plate: TRUCK_NO_TAG.plate,
        vehicle: vehicleOf(TRUCK_NO_TAG),
        flags: ["RFID_MISSING"],
        face: MATCH,
        crew: DRIVER,
      },
      heldStranger: { state: "HOLD", plate: STRANGER, flow: null, hold: "VEHICLE_UNKNOWN" },
    };
    this.begin("IN-1", patches[scene]);
  }
}
