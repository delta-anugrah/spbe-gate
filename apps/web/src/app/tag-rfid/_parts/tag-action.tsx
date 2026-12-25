"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { edge, type Vehicle } from "@/lib/api";
import { nextSide, ownerOf, type SeenTag } from "@/lib/rfid";
import { useSubmit } from "@/lib/use-submit";
import { EmptyHint } from "@/components/empty-hint";
import { Select } from "@/components/inputs";

interface TagActionProps {
  read: SeenTag;
  vehicles: Vehicle[];
  onRegistered: (vehicle: Vehicle, epc: string) => Promise<void>;
  onError: (e: unknown) => void;
}

/** The vehicle a tag is on: its plate, its type and its company. */
export function TagOwner({ vehicle }: { vehicle: Vehicle }) {
  const types = useTranslations("vehicleType");
  return (
    <span className="tag-owner">
      <span className="plate small">{vehicle.plate}</span>
      <span>
        {types(vehicle.type)} · {vehicle.company_name}
      </span>
    </span>
  );
}

/** The vehicle a tag is on, or a pick of one to register it to (its earlier tag stays; a third is refused, TAG_LIMIT). */
export function TagAction({ read, vehicles, onRegistered, onError }: TagActionProps) {
  const t = useTranslations("rfidTags");
  const [pick, setPick] = useState("");
  const { saving, submit } = useSubmit(onError);
  const owner = ownerOf(vehicles, read.epc);
  if (owner) return <TagOwner vehicle={owner} />;
  if (vehicles.length === 0)
    return <EmptyHint text={t("noVehicles")} href="/kendaraan" link={t("goVehicles")} />;
  const vehicle = vehicles.find((v) => v.id === pick);
  const register = (v: Vehicle) =>
    submit(async () => onRegistered(await edge.vehicleTag(v.id, read.epc, nextSide(v)), read.epc));
  return (
    <span className="row-tools">
      <Select aria-label={t("pick")} value={pick} onValue={setPick}>
        <option value="">{t("pick")}</option>
        {vehicles.map((v) => (
          <option key={v.id} value={v.id}>
            {v.plate}
          </option>
        ))}
      </Select>
      <button
        className="primary"
        disabled={!vehicle || saving}
        onClick={() => vehicle && void register(vehicle)}
      >
        <ButtonIcon name="tag" />
        {t("register")}
      </button>
    </span>
  );
}
