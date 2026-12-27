/** The practice page's Daftar Baru: an agent, its truck with a tag, its driver with a face and an LO, kept until the page closes. */

import type { Company, Crew, FaceDraft, Vehicle } from "../api";
import type { Document, DocumentInput } from "../documents";
import type { CaptureProgress } from "../face-guide";
import type { ReaderLive, RfidSetup, SeenTag, TagSide } from "../rfid";
import { companies, crews, document, NEW_TAG, TRUCK, TRUCK_NO_TAG } from "./data";

type NewCompany = Pick<Company, "name" | "kind">;
type NewVehicle = Pick<Vehicle, "plate" | "type" | "company_code" | "capacity">;
type NewCrew = Pick<Crew, "name" | "role" | "company_code">;

const PHOTO_MS = 700; // one photo, or one turn of the head
const PHOTOS = 3;
const TURNS = ["LEFT", "RIGHT"] as const;
const READER = "RFID-001";
const CODE_DIGITS = 3;

const code = (prefix: string, count: number): string =>
  `${prefix}-${String(count + 1).padStart(CODE_DIGITS, "0")}`;

/** "d8456lpg" as the edge stores it: "D 8456 LPG". */
const spaced = (plate: string): string =>
  plate
    .replaceAll(/\s+/g, "")
    .toUpperCase()
    .replace(/^([A-Z]+)(\d+)([A-Z]*)$/, "$1 $2 $3")
    .trim();

const setup: RfidSetup = {
  readers: [
    {
      id: "latihan-reader",
      code: READER,
      name: "Reader latihan",
      driver: "sim",
      host: "",
      port: 0,
      enabled: true,
      antennas: [],
      power_dbm: 30,
      beep: false,
      freq_min_ch: 0,
      freq_max_ch: 11,
      scan_time: 3,
      strength_window_s: 2,
    },
  ],
  lanes: [],
};

export class PracticeRegistry {
  readonly setup = setup;
  companies = companies();
  crews = crews();
  vehicles: Vehicle[] = [structuredClone(TRUCK), structuredClone(TRUCK_NO_TAG)];
  documents: Document[];
  capture: CaptureProgress | null = null;
  tagHeld = false; // the new tag lies in front of the reader
  private timers: ReturnType<typeof setTimeout>[] = [];

  constructor(private readonly now: () => Date) {
    this.documents = [document(now())];
  }

  stop(): void {
    this.timers.forEach(clearTimeout);
    this.timers = [];
  }

  addCompany({ name, kind }: NewCompany): Company {
    const prefix = kind === "AGENT" ? "AGT" : "TRP";
    const company: Company = {
      id: `latihan-pt-${this.companies.length + 1}`,
      code: code(prefix, this.companies.length),
      name: name.trim(),
      kind,
      created_at: this.now().toISOString(),
      vehicles: 0,
      crews: 0,
      documents: 0,
    };
    this.companies = [...this.companies, company];
    return company;
  }

  addVehicle(input: NewVehicle): Vehicle {
    const plate = spaced(input.plate);
    const vehicle: Vehicle = {
      ...TRUCK_NO_TAG,
      ...input,
      id: `latihan-truk-${this.vehicles.length + 1}`,
      plate,
      plate_key: plate.replaceAll(" ", ""),
      company_name: this.companyName(input.company_code),
      tags: [],
      created_at: this.now().toISOString(),
    };
    this.vehicles = [...this.vehicles, vehicle];
    return vehicle;
  }

  setTag(id: string, epc: string, side: TagSide): Vehicle | undefined {
    const vehicle = this.vehicles.find((v) => v.id === id);
    if (!vehicle) return undefined;
    const tagged = { ...vehicle, tags: [{ epc, status: "ACTIVE", side }, ...vehicle.tags] };
    this.vehicles = this.vehicles.map((v) => (v.id === id ? tagged : v));
    this.tagHeld = false;
    return tagged;
  }

  addCrew(input: NewCrew): Crew {
    const crew: Crew = {
      ...input,
      id: `latihan-awak-${this.crews.length + 1}`,
      code: code("DRV", this.crews.length),
      name: input.name.trim(),
      company_name: this.companyName(input.company_code),
      consent: true,
      templates: 5,
      created_at: this.now().toISOString(),
    };
    this.crews = [...this.crews, crew];
    return crew;
  }

  addDocument(input: DocumentInput): Document {
    const made = document(this.now(), {
      ...input,
      id: `latihan-dok-${this.documents.length + 1}`,
      company_name: this.companyName(input.company_code ?? ""),
      vehicle_plate: input.vehicle_plate ?? null,
      source: "GATE",
      created_at: this.now().toISOString(),
    });
    this.documents = [made, ...this.documents];
    return made;
  }

  /** The guided capture: the frontal photos, then a turn each way, as the edge reports it. */
  takeFace(): Promise<FaceDraft> {
    const steps: CaptureProgress[] = [
      ...Array.from({ length: PHOTOS }, (_, photos) => ({ photos, step: "FRONT" as const })),
      ...TURNS.map((step) => ({ photos: PHOTOS, step })),
    ].map((s) => ({ turns: [...TURNS], needed: PHOTOS, hint: null, ...s }));
    return new Promise((resolve) => {
      const next = (at: number): void => {
        this.capture = steps[at] ?? null;
        if (this.capture === null) resolve({ token: "latihan", templates: PHOTOS + TURNS.length });
        else this.timers.push(setTimeout(() => next(at + 1), PHOTO_MS));
      };
      next(0);
    });
  }

  readers(): ReaderLive[] {
    const at = this.now().toISOString();
    const tag: SeenTag = {
      epc: NEW_TAG,
      antenna: 1,
      strength: 92,
      rssi: null,
      count: 12,
      first: at,
      last: at,
    };
    const reads = this.tagHeld ? [tag] : [];
    return [{ code: READER, connected: true, error: null, reads, firmware: null, power_dbm: null }];
  }

  private companyName(of: string): string {
    return this.companies.find((c) => c.code === of)?.name ?? "";
  }
}
