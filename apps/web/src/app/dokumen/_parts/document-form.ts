"use client";

import { useState } from "react";

import type { Company, DocumentType, Vehicle } from "@/lib/api";
import { browserClock } from "@/lib/clock";
import { localDate, wholeDays } from "@/lib/days";
import { isClearReason } from "@/lib/reason-min";
import { useSiteZone } from "@/lib/use-switches";

const CYLINDERS = ["LPG_3KG", "LPG_5_5KG", "LPG_12KG", "LPG_50KG"];

/** What the form offers, in this order: an agent truck's LO, a skid tank's LO, a skid tank's SPA (Abel 2026-12-25). */
export const KINDS = ["LO", "LO_SKID", "SPA"] as const;
export type DocKind = (typeof KINDS)[number];
const typeOf = (kind: DocKind): DocumentType => (kind === "SPA" ? "SPA" : "LO");

interface Picked {
  kind: DocKind;
  companyCode: string;
  plate: string;
  product: string;
}

/** What the form can offer for the kind chosen: a skid tank's SPA or LO names it and carries bulk LPG in kg, an agent's LO its company and filled cylinders. */
export function choices(picked: Picked, companies: Company[], vehicles: Vehicle[]) {
  const skid = picked.kind !== "LO";
  const fittingCompanies = companies.filter((c) => c.kind === "AGENT");
  const company = fittingCompanies.some((c) => c.code === picked.companyCode)
    ? picked.companyCode
    : (fittingCompanies[0]?.code ?? "");
  const active = vehicles.filter((v) => v.status === "ACTIVE");
  const fittingVehicles = skid
    ? active.filter((v) => v.type === "SKID_TANK")
    : active.filter((v) => v.type === "AGENT_TRUCK" && v.company_code === company);
  const vehicle =
    fittingVehicles.find((v) => v.plate === picked.plate) ??
    (skid ? fittingVehicles[0] : undefined);
  const productList = skid ? ["LPG_BULK"] : CYLINDERS;
  const product = productList.includes(picked.product)
    ? picked.product
    : (productList[0] ?? "LPG_BULK");
  return { skid, fittingCompanies, company, fittingVehicles, vehicle, productList, product };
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

/** Every other field filled as the server will take it; the note may stay blank (the server then writes where it was made). */
function filled(f: { number: string; qty: string; reason: string }) {
  const reasonOk = isClearReason(f.reason) || f.reason.trim() === "";
  return f.number.trim() !== "" && qtyOk(f.qty) && reasonOk;
}

/** The form's state; the dates start at today on the site's clock; `initial` prefills it (the gate's truck and typed number). */
export function useDocumentForm(
  companies: Company[],
  vehicles: Vehicle[],
  initial: FormInitial = {},
) {
  const start = { kind: "LO" as DocKind, number: "", companyCode: "", plate: "", ...initial };
  const [kind, setKind] = useState<DocKind>(start.kind);
  const [number, setNumber] = useState(start.number);
  const [companyCode, setCompanyCode] = useState(start.companyCode);
  const [plate, setPlate] = useState(start.plate);
  const [product, setProduct] = useState("LPG_3KG");
  const [qty, setQty] = useState("");
  const days = useSiteDays(); // today on the site's clock
  const [reason, setReason] = useState("");
  const c = choices({ kind, companyCode, plate, product }, companies, vehicles);
  const owned = c.skid ? c.vehicle !== undefined : c.company !== "";
  const ready = filled({ number, qty, reason }) && days.valid && owned;
  const [validFrom, validTo] = days.span();
  const body = () => ({
    type: typeOf(kind),
    number,
    ...(c.skid ? {} : { company_code: c.company }),
    ...(c.vehicle ? { vehicle_plate: c.vehicle.plate } : {}),
    qty: Number(qty), // empty: 0
    product: c.product,
    valid_from: validFrom, // whole days on the site's clock
    valid_to: validTo,
    reason: reason.trim(),
  });
  return {
    kind,
    setKind,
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
