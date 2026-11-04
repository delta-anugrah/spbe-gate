"use client";

import { useState } from "react";

import type { Company, DocumentType, Vehicle } from "@/lib/api";
import { todayWib } from "@/lib/clock";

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

/** The form's state; the dates start at today, WIB. */
export function useDocumentForm(companies: Company[], vehicles: Vehicle[]) {
  const [type, setType] = useState<DocumentType>("SPA");
  const [number, setNumber] = useState("");
  const [companyCode, setCompanyCode] = useState("");
  const [plate, setPlate] = useState("");
  const [product, setProduct] = useState("LPG_BULK");
  const [qty, setQty] = useState("");
  const [from, setFrom] = useState(() => todayWib());
  const [to, setTo] = useState(() => todayWib());
  const c = choices({ type, companyCode, plate, product }, companies, vehicles);
  const owned = c.spa ? c.vehicle !== undefined : c.company !== "";
  const ready = number.trim() !== "" && Number(qty) > 0 && owned && from !== "" && to >= from;
  const body = () => ({
    type,
    number,
    ...(c.spa ? {} : { company_code: c.company }),
    ...(c.vehicle ? { vehicle_plate: c.vehicle.plate } : {}),
    qty: Number(qty),
    product: c.product,
    valid_from: `${from}T00:00:00+07:00`, // whole days, WIB
    valid_to: `${to}T23:59:59+07:00`,
  });
  const clear = () => {
    setNumber("");
    setQty("");
  };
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
    from,
    setFrom,
    to,
    setTo,
    ...c,
    ready,
    body,
    clear,
  };
}

export type DocumentForm = ReturnType<typeof useDocumentForm>;
