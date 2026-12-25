"use client";

import { useTranslations } from "next-intl";

import type { Vehicle } from "@/lib/api";
import { activeTags } from "@/lib/rfid";

/** The vehicle's active tags. */
export function ActiveTags({ vehicle }: { vehicle: Vehicle }) {
  const t = useTranslations("tagSide");
  const active = activeTags(vehicle);
  if (active.length === 0) return null;
  return (
    <ul className="modal-list" aria-label={t("active")}>
      {active.map((x) => (
        <li key={x.epc}>
          <span className="epc">{x.epc}</span>
        </li>
      ))}
    </ul>
  );
}
