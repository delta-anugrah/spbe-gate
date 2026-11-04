"use client";

import { useTranslations } from "next-intl";

import type { Vehicle } from "@/lib/api";
import { todayWib } from "@/lib/clock";
import { DAY, NUM } from "@/lib/format";

import { unitOf } from "./edit-vehicle";
import { type VehicleActions, useVehicleActions } from "./vehicle-actions";

/** The KIR as the gate reads it: held once today (WIB) is past its last valid day. */
function KirTag({ until }: { until: string | null }) {
  const t = useTranslations("vehicles");
  if (until === null) return <span className="tag warn">{t("noKir")}</span>;
  const day = DAY.format(new Date(until));
  if (until < todayWib()) return <span className="tag bad">{t("kirExpired", { day })}</span>;
  return <span className="tag ok">{t("kirUntil", { day })}</span>;
}

function VehicleTags({ v }: { v: Vehicle }) {
  const t = useTranslations("vehicles");
  const tag = v.tags.find((x) => x.status === "ACTIVE");
  const lost = v.tags.some((x) => x.status === "LOST");
  return (
    <div className="tags">
      {tag ? (
        <span className="tag ok">
          {t("rfid")} <span className="epc">{tag.epc}</span>
        </span>
      ) : (
        <span className={`tag ${lost ? "bad" : "warn"}`}>
          {lost ? t("tagLostBadge") : t("noTag")}
        </span>
      )}
      <KirTag until={v.kir_valid_until} />
      {v.status !== "ACTIVE" && <span className="tag bad">{t("blocked")}</span>}
    </div>
  );
}

interface CardProps {
  v: Vehicle;
  actions: VehicleActions;
  onEdit: (v: Vehicle) => void;
}

function VehicleCard({ v, actions, onEdit }: CardProps) {
  const t = useTranslations("vehicles");
  const types = useTranslations("vehicleType");
  const units = useTranslations("unit");
  const tag = v.tags.some((x) => x.status === "ACTIVE");
  const idle = actions.busy === null;
  return (
    <div className="vehicle">
      <span className="plate small">{v.plate}</span>
      <div className="who">
        <strong>{types(v.type)}</strong>
        <span>{v.company_name}</span>
        {v.capacity !== null && (
          <span className="meta">
            {t("capacityLine", { capacity: NUM.format(v.capacity), unit: units(unitOf(v)) })}
          </span>
        )}
        <VehicleTags v={v} />
      </div>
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
    </div>
  );
}

interface VehicleListProps {
  vehicles: Vehicle[];
  reload: () => Promise<void>;
  onNotice: (text: string | null) => void;
  onEdit: (v: Vehicle) => void;
}

/** The registered vehicles with their active RFID tag, KIR and status. */
export function VehicleList({ vehicles, reload, onNotice, onEdit }: VehicleListProps) {
  const t = useTranslations("vehicles");
  const actions = useVehicleActions(reload, onNotice);
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{t("listTitle")}</h2>
        <span className="muted">{t("count", { count: vehicles.length })}</span>
      </div>
      {vehicles.length === 0 && <p className="muted">{t("empty")}</p>}
      <div className="crews">
        {vehicles.map((v) => (
          <VehicleCard key={v.id} v={v} actions={actions} onEdit={onEdit} />
        ))}
      </div>
      {actions.modal}
    </section>
  );
}
