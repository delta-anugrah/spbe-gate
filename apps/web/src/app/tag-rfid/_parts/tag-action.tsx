"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { edge, type Vehicle } from "@/lib/api";
import { onlySide, ownerOf, type SeenTag, type TagSide } from "@/lib/rfid";
import { useSubmit } from "@/lib/use-submit";
import { EmptyHint } from "@/components/empty-hint";
import { Select } from "@/components/inputs";
import { SidePick } from "@/components/tag-side";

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
  const [side, setSide] = useState<TagSide | "">("");
  const { saving, submit } = useSubmit(onError);
  const owner = ownerOf(vehicles, read.epc);
  if (owner) return <TagOwner vehicle={owner} />;
  if (vehicles.length === 0)
    return <EmptyHint text={t("noVehicles")} href="/kendaraan" link={t("goVehicles")} />;
  const vehicle = vehicles.find((v) => v.id === pick);
  const choose = (id: string) => {
    setPick(id);
    const v = vehicles.find((x) => x.id === id);
    setSide(v ? onlySide(v) : "");
  };
  const register = (s: TagSide) =>
    submit(async () => onRegistered(await edge.vehicleTag(pick, read.epc, s), read.epc));
  return (
    <span className="row-tools">
      <Select aria-label={t("pick")} value={pick} onValue={choose}>
        <option value="">{t("pick")}</option>
        {vehicles.map((v) => (
          <option key={v.id} value={v.id}>
            {v.plate}
          </option>
        ))}
      </Select>
      {vehicle && <SidePick vehicle={vehicle} value={side} onValue={setSide} />}
      <button
        className="primary"
        disabled={!pick || !side || saving}
        onClick={() => side && void register(side)}
      >
        <ButtonIcon name="tag" />
        {t("register")}
      </button>
    </span>
  );
}
