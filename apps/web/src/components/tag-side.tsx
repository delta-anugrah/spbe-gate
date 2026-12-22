"use client";

import { useTranslations } from "next-intl";

import { Select } from "@/components/inputs";
import type { Vehicle } from "@/lib/api";
import { activeTags, freeSides, type TagSide } from "@/lib/rfid";

/** A tag's side in words: Sisi Sopir, Sisi Kenek, or Sisi belum diisi for an older tag. */
export function useSideLabel() {
  const t = useTranslations("tagSide");
  return (side: TagSide | null) => (side ? t(side) : t("none"));
}

interface SidePickProps {
  vehicle: Vehicle;
  value: TagSide | "";
  onValue: (side: TagSide | "") => void;
  disabled?: boolean;
}

/** Which side of the truck the new tag goes on; only the sides no active tag holds are offered. */
export function SidePick({ vehicle, value, onValue, disabled }: SidePickProps) {
  const t = useTranslations("tagSide");
  return (
    <Select
      aria-label={t("pick")}
      value={value}
      onValue={(v) => onValue(v as TagSide | "")}
      disabled={disabled}
    >
      <option value="">{t("pick")}</option>
      {freeSides(vehicle).map((s) => (
        <option key={s} value={s}>
          {t(s)}
        </option>
      ))}
    </Select>
  );
}

/** The vehicle's active tags, each with its side. */
export function ActiveTags({ vehicle }: { vehicle: Vehicle }) {
  const t = useTranslations("tagSide");
  const side = useSideLabel();
  const active = activeTags(vehicle);
  if (active.length === 0) return null;
  return (
    <ul className="modal-list" aria-label={t("active")}>
      {active.map((x) => (
        <li key={x.epc}>
          <b>{side(x.side)}</b> · <span className="epc">{x.epc}</span>
        </li>
      ))}
    </ul>
  );
}
