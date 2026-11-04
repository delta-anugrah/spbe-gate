"use client";

import { useTranslations } from "next-intl";

import { INT } from "@/lib/format";

/** A document's quantity with its unit: kg of bulk LPG or cylinders. */
export function useAmount(): (qty: number, uom: string) => string {
  const units = useTranslations("unit");
  return (qty, uom) => `${INT.format(qty)} ${units.has(uom) ? units(uom) : uom}`;
}
