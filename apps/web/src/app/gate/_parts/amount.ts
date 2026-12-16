"use client";

import { useTranslations } from "next-intl";

import { amountText } from "@/lib/format";

/** A document's quantity with its unit: kg of bulk LPG or cylinders; "Tanpa jumlah" for qty 0. */
export function useAmount(): (qty: number, uom: string) => string {
  const units = useTranslations("unit");
  return (qty, uom) => amountText(qty, units.has(uom) ? units(uom) : uom, units("none"));
}

/** The document's quantity to check against; null without a document or with qty 0 ("tanpa jumlah"). */
export function useDocAmount(d: { qty: number; uom: string } | null): string | null {
  const amount = useAmount();
  return d && d.qty > 0 ? amount(d.qty, d.uom) : null;
}
