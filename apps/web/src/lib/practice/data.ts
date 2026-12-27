/** The made-up site of the practice page: its people, trucks and papers. */

import type { Company, Crew, Vehicle } from "../api";
import type { Document } from "../documents";

const MADE_AT = "2026-12-01T02:00:00Z";
const DAY_MS = 86_400_000;

const truck = (id: string, plate: string, epc: string | null): Vehicle => ({
  id,
  plate,
  plate_key: plate.replaceAll(" ", ""),
  type: "AGENT_TRUCK",
  company_code: "AGT-001",
  company_name: "PT Contoh Gas Jaya",
  status: "ACTIVE",
  kir_valid_until: null,
  capacity: 560,
  created_at: MADE_AT,
  tags: epc === null ? [] : [{ epc, status: "ACTIVE", side: "SOPIR" }],
});

export const TRUCK = truck("latihan-truk-1", "B 9123 KXA", "E28011700000020A1B2C3D01");
export const TRUCK_NO_TAG = truck("latihan-truk-2", "D 8456 LPG", null);
export const NEW_TAG = "E28011700000020A9F8E7D06";
export const STRANGER = "F 7788 ZZ"; // a plate no list has
export const DRIVER = { code: "DRV-001", name: "Budi Santoso" };

export const companies = (): Company[] => [
  {
    id: "latihan-pt-1",
    code: "AGT-001",
    name: "PT Contoh Gas Jaya",
    kind: "AGENT",
    created_at: MADE_AT,
    vehicles: 2,
    crews: 1,
    documents: 1,
  },
];

export const crews = (): Crew[] => [
  {
    id: "latihan-awak-1",
    ...DRIVER,
    role: "DRIVER",
    company_code: "AGT-001",
    company_name: "PT Contoh Gas Jaya",
    consent: true,
    templates: 5,
    created_at: MADE_AT,
  },
];

const days = (now: Date, count: number): string =>
  new Date(now.getTime() + count * DAY_MS).toISOString();

export function document(now: Date, over: Partial<Document> = {}): Document {
  return {
    id: "latihan-dok-1",
    type: "LO",
    number: "LO-CONTOH-001",
    company_code: "AGT-001",
    company_name: "PT Contoh Gas Jaya",
    vehicle_plate: null,
    vehicle_type: null,
    qty: 560,
    uom: "CYL",
    product: "LPG_3KG",
    valid_from: days(now, -1),
    valid_to: days(now, 1),
    status: "OPEN",
    source: "CLOUD",
    created_at: days(now, -1),
    created_by_name: null,
    reason: null,
    cloud_checked: true,
    conflict: false,
    edited_by_name: null,
    edit_reason: null,
    edited_at: null,
    gate_edited: false,
    ...over,
  };
}
