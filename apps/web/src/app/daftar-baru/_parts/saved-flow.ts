import type { Company, Crew, Document, FaceDraft, Vehicle } from "../../../lib/api";
import { practising } from "../../../lib/practice/switch";

/** A new driver being filled in: the face was taken at `faceAt` (ms), before the name was saved. */
export interface DriverDraft {
  adding: boolean;
  name: string;
  consent: boolean;
  face: FaceDraft | null;
  faceAt: number;
}

export const NO_DRIVER: DriverDraft = {
  adding: false,
  name: "",
  consent: false,
  face: null,
  faceAt: 0,
};

/** Daftar Baru as far as it was filled in. */
export interface SavedFlow {
  step: string;
  company: Company | null;
  vehicle: Vehicle | null;
  crew: Crew | null;
  docs: Document[];
  driver: DriverDraft;
  plate: string; // the vehicle held at the gate it was opened for, "" when none
}

/** Nothing filled in yet. */
export const NEW_FLOW: SavedFlow = {
  step: "company",
  company: null,
  vehicle: null,
  crew: null,
  docs: [],
  driver: NO_DRIVER,
  plate: "",
};

const KEY = "daftar-baru:1"; // a new shape takes a new number
const FACE_MS = 540_000; // 9 minutes: the PC forgets a face not saved after 10

/** Whether anything was filled in yet. */
export const started = (f: Pick<SavedFlow, "company" | "driver">): boolean =>
  f.company !== null || f.driver.adding;

/** What this tab last held, null when nothing, or when the gate now sends another vehicle; a face too old to save, and the consent given for it, are dropped. */
export function loadFlow(store: Storage, plate: string, nowMs: number): SavedFlow | null {
  const text = practising() ? null : store.getItem(KEY);
  if (text === null) return null;
  try {
    const flow = JSON.parse(text) as SavedFlow;
    if (plate !== "" && plate !== flow.plate) return null;
    if (flow.driver.face === null || nowMs - flow.driver.faceAt < FACE_MS) return flow;
    return { ...flow, driver: { ...flow.driver, face: null, consent: false } };
  } catch {
    return null;
  }
}

/** Kept in this tab only, until it closes or somebody signs in; never what the practice page fills in. */
export function saveFlow(store: Storage, flow: SavedFlow): void {
  if (practising()) return;
  if (started(flow)) store.setItem(KEY, JSON.stringify(flow));
  else store.removeItem(KEY);
}

export const forgetFlow = (store: Storage): void => store.removeItem(KEY);
