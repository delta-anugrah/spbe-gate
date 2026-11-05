"use client";

import { useTranslations } from "next-intl";

import { DataTable } from "@/components/data-table";
import { ExpiryTag } from "@/components/expiry-tag";
import type { Vehicle } from "@/lib/api";
import { NUM } from "@/lib/format";

import { unitOf } from "./edit-vehicle";
import { type VehicleActions, useVehicleActions } from "./vehicle-actions";

const COLUMNS = ["plate", "type", "company", "tag", "kir", "capacity", "status"] as const;

function TagCell({ v }: { v: Vehicle }) {
  const t = useTranslations("vehicles");
  const tag = v.tags.find((x) => x.status === "ACTIVE");
  if (tag) return <span className="epc">{tag.epc}</span>;
  const lost = v.tags.some((x) => x.status === "LOST");
  return (
    <span className={`tag ${lost ? "bad" : "warn"}`}>{lost ? t("tagLostBadge") : t("noTag")}</span>
  );
}

interface RowProps {
  v: Vehicle;
  actions: VehicleActions;
  onEdit: (v: Vehicle) => void;
}

function RowActions({ v, actions, onEdit }: RowProps) {
  const t = useTranslations("vehicles");
  const tag = v.tags.some((x) => x.status === "ACTIVE");
  const idle = actions.busy === null;
  return (
    <div className="acts">
      <button disabled={!idle} onClick={() => onEdit(v)}>
        {t("edit")}
      </button>
      <button disabled={!idle} onClick={() => void actions.changeTag(v, tag)}>
        {tag ? t("changeTag") : t("setTag")}
      </button>
      {tag && (
        <button disabled={!idle} onClick={() => void actions.loseTag(v)}>
          {t("loseTag")}
        </button>
      )}
      <button className="danger" disabled={!idle} onClick={() => void actions.remove(v)}>
        {t("remove")}
      </button>
    </div>
  );
}

function VehicleRow(props: RowProps) {
  const { v } = props;
  const t = useTranslations("vehicles");
  const types = useTranslations("vehicleType");
  const units = useTranslations("unit");
  const blocked = v.status !== "ACTIVE";
  return (
    <tr>
      <td>
        <span className="plate small">{v.plate}</span>
      </td>
      <td>{types(v.type)}</td>
      <td>{v.company_name}</td>
      <td>
        <TagCell v={v} />
      </td>
      <td>
        <ExpiryTag
          until={v.kir_valid_until}
          missing={t("noKir")}
          valid={(day) => t("kirUntil", { day })}
          expired={(day) => t("kirExpired", { day })}
        />
      </td>
      <td className="nowrap">
        {v.capacity !== null &&
          t("capacityLine", { capacity: NUM.format(v.capacity), unit: units(unitOf(v)) })}
      </td>
      <td>
        <span className={`tag ${blocked ? "bad" : "ok"}`}>
          {blocked ? t("blocked") : t("statusActive")}
        </span>
      </td>
      <td>
        <RowActions {...props} />
      </td>
    </tr>
  );
}

interface VehicleListProps {
  vehicles: Vehicle[];
  reload: () => Promise<void>;
  onNotice: (text: string | null) => void;
  onEdit: (v: Vehicle) => void;
  onAdd: () => void;
}

/** The registered vehicles with their active RFID tag, KIR and status. */
export function VehicleList({ vehicles, reload, onNotice, onEdit, onAdd }: VehicleListProps) {
  const t = useTranslations("vehicles");
  const actions = useVehicleActions(reload, onNotice);
  return (
    <>
      <DataTable
        title={t("listTitle")}
        count={t("count", { count: vehicles.length })}
        columns={COLUMNS.map((c) => t(`col.${c}`))}
        empty={vehicles.length === 0 ? t("empty") : null}
        add={{ label: t("addTitle"), onClick: onAdd }}
      >
        {vehicles.map((v) => (
          <VehicleRow key={v.id} v={v} actions={actions} onEdit={onEdit} />
        ))}
      </DataTable>
      {actions.modal}
    </>
  );
}
