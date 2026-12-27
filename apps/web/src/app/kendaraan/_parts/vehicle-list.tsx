"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { DataTable } from "@/components/data-table";
import { FilterChips } from "@/components/filter-chips";
import { ExpiryTag } from "@/components/expiry-tag";
import { type MenuItem, RowMenu } from "@/components/row-menu";
import type { Vehicle } from "@/lib/api";
import { dayTimeOf, NUM } from "@/lib/format";
import { activeTags, MAX_TAGS } from "@/lib/rfid";
import { useTable } from "@/lib/use-table";

import { unitOf } from "./edit-vehicle";
import { type VehicleActions, useVehicleActions } from "./vehicle-actions";
import type { NoticeText } from "@/components/notice";
import { rowOpen } from "@/lib/row-open";

const COLUMNS = [
  "plate",
  "type",
  "company",
  "tag",
  "kir",
  "capacity",
  "status",
  "created",
] as const;
const EPC_END = 6; // Tag hilang names each of two tags by its EPC's last characters
const NO_KIR = COLUMNS.filter((c) => c !== "kir"); // the KIR switch is off (Setelan Gate)

const VALUE: Record<(typeof COLUMNS)[number], (v: Vehicle) => string | number> = {
  plate: (v) => v.plate,
  type: (v) => v.type,
  company: (v) => v.company_name,
  tag: (v) => v.tags.find((x) => x.status === "ACTIVE")?.epc ?? "",
  kir: (v) => v.kir_valid_until ?? "",
  capacity: (v) => v.capacity ?? -1,
  status: (v) => v.status,
  created: (v) => v.created_at,
};

function TagCell({ v }: { v: Vehicle }) {
  const t = useTranslations("vehicles");
  const active = activeTags(v);
  if (active.length > 0)
    return (
      <span className="tags">
        {active.map((x) => (
          <span key={x.epc} className="epc long">
            {x.epc}
          </span>
        ))}
      </span>
    );
  const lost = v.tags.some((x) => x.status === "LOST");
  return (
    <span className={`tag ${lost ? "bad" : "warn"}`}>{lost ? t("tagLostBadge") : t("noTag")}</span>
  );
}

interface RowProps {
  v: Vehicle;
  kir: boolean;
  actions: VehicleActions;
  onEdit: (v: Vehicle) => void;
  onTag?: (v: Vehicle) => void; // absent: tags are not this staff's (Developer only)
}

function RowActions({ v, actions, onEdit, onTag }: RowProps) {
  const t = useTranslations("vehicles");
  const active = activeTags(v);
  const items: MenuItem[] = [{ label: t("edit"), icon: "edit", onSelect: () => onEdit(v) }];
  if (onTag) {
    if (active.length < MAX_TAGS)
      items.push({
        label: t(active.length ? "addTag" : "setTag"),
        icon: "tag",
        onSelect: () => onTag(v),
      });
    for (const { epc } of active) {
      const label = active.length > 1 ? t("loseTagOf", { end: epc.slice(-EPC_END) }) : t("loseTag");
      items.push({ label, icon: "tagOff", onSelect: () => void actions.loseTag(v, epc) });
    }
  }
  items.push({
    label: t("remove"),
    icon: "trash",
    danger: true,
    onSelect: () => void actions.remove(v),
  });
  return <RowMenu name={v.plate} items={items} disabled={actions.busy !== null} />;
}

function VehicleRow(props: RowProps) {
  const { v, kir } = props;
  const t = useTranslations("vehicles");
  const types = useTranslations("vehicleType");
  const units = useTranslations("unit");
  const blocked = v.status !== "ACTIVE";
  return (
    <tr {...rowOpen(() => props.onEdit(v))}>
      <td>
        <span className="plate small">{v.plate}</span>
      </td>
      <td>{types(v.type)}</td>
      <td>{v.company_name}</td>
      <td>
        <TagCell v={v} />
      </td>
      {kir && (
        <td>
          <ExpiryTag
            until={v.kir_valid_until}
            missing={t("noKir")}
            valid={(day) => t("kirUntil", { day })}
            expired={(day) => t("kirExpired", { day })}
          />
        </td>
      )}
      <td className="nowrap">
        {v.capacity !== null &&
          t("capacityLine", { capacity: NUM.format(v.capacity), unit: units(unitOf(v)) })}
      </td>
      <td>
        <span className={`tag ${blocked ? "bad" : "ok"}`}>
          {blocked ? t("blocked") : t("statusActive")}
        </span>
      </td>
      <td className="nowrap">{dayTimeOf(v.created_at)}</td>
      <td className="actions">
        <RowActions {...props} />
      </td>
    </tr>
  );
}

interface VehicleListProps {
  vehicles: Vehicle[];
  kir: boolean;
  reload: () => Promise<void>;
  onNotice: (text: NoticeText) => void;
  onEdit: (v: Vehicle) => void;
  onTag?: (v: Vehicle) => void;
  onAdd: () => void;
}

/** The registered vehicles with their active RFID tag, KIR and status. */
export function VehicleList(props: VehicleListProps) {
  const { vehicles, kir, reload, onNotice, onEdit, onTag, onAdd } = props;
  const t = useTranslations("vehicles");
  const types = useTranslations("vehicleType");
  const actions = useVehicleActions(reload, onNotice);
  const [tagged, setTagged] = useState<"" | "yes" | "no">("");
  const having = vehicles.filter((v) => activeTags(v).length > 0);
  const without = vehicles.filter((v) => activeTags(v).length === 0);
  const shown = tagged === "" ? vehicles : tagged === "yes" ? having : without;
  const table = useTable(shown, {
    columns: kir ? COLUMNS : NO_KIR,
    label: (c) => t(`col.${c}`),
    value: VALUE,
    text: (v) => [v.plate, types(v.type), v.company_name, ...v.tags.map((x) => x.epc)].join(" "),
  });
  return (
    <>
      <DataTable
        title={t("listTitle")}
        count={t("count", { count: vehicles.length })}
        table={table}
        filter={
          <FilterChips
            label={t("filter.label")}
            value={tagged}
            onValue={(v) => {
              setTagged(v);
              table.goTo(1);
            }}
            options={[
              { id: "", label: t("filter.all"), count: vehicles.length },
              { id: "yes", label: t("filter.tagged"), count: having.length },
              { id: "no", label: t("filter.untagged"), count: without.length },
            ]}
          />
        }
        empty={vehicles.length === 0 ? t("empty") : null}
        add={{ label: t("addTitle"), onClick: onAdd }}
      >
        {table.rows.map((v) => (
          <VehicleRow key={v.id} v={v} kir={kir} actions={actions} onEdit={onEdit} onTag={onTag} />
        ))}
      </DataTable>
      {actions.modal}
    </>
  );
}
