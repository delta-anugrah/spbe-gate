"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { edge, type Vehicle } from "@/lib/api";
import { ownerOf, type SeenTag } from "@/lib/rfid";
import { useSubmit } from "@/lib/use-submit";

interface TagActionProps {
  read: SeenTag;
  vehicles: Vehicle[];
  onRegistered: (vehicle: Vehicle, epc: string) => Promise<void>;
  onError: (e: unknown) => void;
}

/** The vehicle a tag is on, or a pick of one to register it to (its earlier tag is revoked). */
export function TagAction({ read, vehicles, onRegistered, onError }: TagActionProps) {
  const t = useTranslations("rfidTags");
  const [pick, setPick] = useState("");
  const { saving, submit } = useSubmit(onError);
  const owner = ownerOf(vehicles, read.epc);
  if (owner) return <span className="tag ok">{t("owner", { plate: owner.plate })}</span>;
  const register = () =>
    submit(async () => onRegistered(await edge.setVehicleTag(pick, read.epc), read.epc));
  return (
    <span className="row-tools">
      <select aria-label={t("pick")} value={pick} onChange={(e) => setPick(e.target.value)}>
        <option value="">{t("pick")}</option>
        {vehicles.map((v) => (
          <option key={v.id} value={v.id}>
            {v.plate}
          </option>
        ))}
      </select>
      <button className="primary" disabled={!pick || saving} onClick={() => void register()}>
        {t("register")}
      </button>
    </span>
  );
}
