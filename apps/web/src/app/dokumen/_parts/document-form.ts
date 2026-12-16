"use client";

import { useState } from "react";

import type { Company, DocumentType, Vehicle } from "@/lib/api";
import { browserClock } from "@/lib/clock";
import { localDate, wholeDays } from "@/lib/days";
import { useSiteZone } from "@/lib/use-switches";

const CYLINDERS = ["LPG_3KG", "LPG_5_5KG", "LPG_12KG", "LPG_50KG"];

/** The products a document type can carry: an SPA bulk LPG in kg, an LO filled cylinders. */
function products(type: DocumentType): string[] {
  if (type === "SPA") return ["LPG_BULK"];
  if (type === "LO") return CYLINDERS;
  return ["LPG_BULK", ...CYLINDERS];
}

interface Picked {
  type: DocumentType;
  companyCode: string;
  plate: string;
  product: string;
}

/** What the form can offer for the type chosen: an SPA names its skid tank, the rest a company (an LO an agent). */
export function choices(picked: Picked, companies: Company[], vehicles: Vehicle[]) {
  const spa = picked.type === "SPA";
  const fittingCompanies =
    picked.type === "LO" ? companies.filter((c) => c.kind === "AGENT") : companies;
  const company = fittingCompanies.some((c) => c.code === picked.companyCode)
    ? picked.companyCode
    : (fittingCompanies[0]?.code ?? "");
  const active = vehicles.filter((v) => v.status === "ACTIVE");
  const fittingVehicles = spa
    ? active.filter((v) => v.type === "SKID_TANK")
    : active.filter((v) => v.company_code === company);
  const vehicle =
    fittingVehicles.find((v) => v.plate === picked.plate) ?? (spa ? fittingVehicles[0] : undefined);
  const productList = products(picked.type);
  const product = productList.includes(picked.product)
    ? picked.product
    : (productList[0] ?? "LPG_BULK");
  return { spa, fittingCompanies, company, fittingVehicles, vehicle, productList, product };
}

export const REASON_MIN = 10; // as the server and the cloud ask (alasan_jelas)

/** A reason the server will take: 10 characters or more, not one character repeated. */
export function clearReason(text: string): boolean {
  const r = text.trim();
  return [...r].length >= REASON_MIN && new Set(r.toLowerCase()).size > 1; // code points, as the server
}

export type FormInitial = Partial<Omit<Picked, "product"> & { number: string }>;

/** Two date fields in the site's time zone, from the days of `start`/`end` (today when none) until typed; `span` gives them as instants once valid. */
export function useSiteDays(start?: string, end?: string) {
  const zone = useSiteZone();
  const dayOf = (iso?: string) =>
    zone ? localDate(iso ? new Date(iso) : browserClock.now(), zone) : "";
  const stored = { from: dayOf(start), to: dayOf(end) };
  const [fromSet, setFrom] = useState<string | null>(null); // null: not typed yet
  const [toSet, setTo] = useState<string | null>(null);
  const from = fromSet ?? stored.from;
  const to = toSet ?? stored.to;
  const valid = zone !== null && from !== "" && to >= from;
  const span = (): [string, string] => (valid && zone ? wholeDays(from, to, zone) : ["", ""]);
  return { from, to, setFrom, setTo, stored, valid, span };
}

/** A typed quantity the server takes: empty (0, "tanpa jumlah") or a number of 0 or more. */
export function qtyOk(qty: string): boolean {
  return Number(qty) >= 0;
}

/** Every other field filled as the server will take it. */
function filled(f: { number: string; qty: string; reason: string }) {
  return f.number.trim() !== "" && qtyOk(f.qty) && clearReason(f.reason);
}

/** The form's state; the dates start at today on the site's clock; `initial` prefills it (the gate's truck and typed number). */
export function useDocumentForm(
  companies: Company[],
  vehicles: Vehicle[],
  initial: FormInitial = {},
) {
  const start = { type: "SPA" as DocumentType, number: "", companyCode: "", plate: "", ...initial };
  const [type, setType] = useState<DocumentType>(start.type);
  const [number, setNumber] = useState(start.number);
  const [companyCode, setCompanyCode] = useState(start.companyCode);
  const [plate, setPlate] = useState(start.plate);
  const [product, setProduct] = useState("LPG_BULK");
  const [qty, setQty] = useState("");
  const days = useSiteDays(); // today on the site's clock
  const [reason, setReason] = useState("");
  const c = choices({ type, companyCode, plate, product }, companies, vehicles);
  const owned = c.spa ? c.vehicle !== undefined : c.company !== "";
  const ready = days.valid && owned && filled({ number, qty, reason });
  const [validFrom, validTo] = days.span();
  const body = () => ({
    type,
    number,
    ...(c.spa ? {} : { company_code: c.company }),
    ...(c.vehicle ? { vehicle_plate: c.vehicle.plate } : {}),
    qty: Number(qty), // empty: 0
    product: c.product,
    valid_from: validFrom, // whole days on the site's clock
    valid_to: validTo,
    reason: reason.trim(),
  });
  return {
    type,
    setType,
    number,
    setNumber,
    setCompanyCode,
    setPlate,
    setProduct,
    qty,
    setQty,
    from: days.from,
    setFrom: days.setFrom,
    to: days.to,
    setTo: days.setTo,
    reason,
    setReason,
    ...c,
    ready,
    body,
  };
}

export type DocumentForm = ReturnType<typeof useDocumentForm>;
