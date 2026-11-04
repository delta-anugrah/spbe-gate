"use client";

import { useTranslations } from "next-intl";

import type { Vehicle } from "@/lib/api";

import { type VehicleActions, useVehicleActions } from "./vehicle-actions";

function VehicleCard({ v, actions }: { v: Vehicle; actions: VehicleActions }) {
  const t = useTranslations("vehicles");
  const types = useTranslations("vehicleType");
  const tag = v.tags.find((x) => x.status === "ACTIVE");
  const idle = actions.busy === null;
  return (
    <div className="vehicle">
      <span className="plate small">{v.plate}</span>
      <div className="who">
        <strong>{types(v.type)}</strong>
        <span>{v.company_name}</span>
        <div className="tags">
          {tag ? (
            <span className="tag ok">
              {t("rfid")} <span className="epc">{tag.epc}</span>
            </span>
          ) : (
            <span className="tag warn">{t("noTag")}</span>
          )}
          {v.status !== "ACTIVE" && <span className="tag bad">{t("blocked")}</span>}
        </div>
      </div>
      <div className="acts">
        <button disabled={!idle} onClick={() => void actions.changeTag(v, tag !== undefined)}>
          {tag ? t("changeTag") : t("setTag")}
        </button>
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
}

/** The registered vehicles with their active RFID tag. */
export function VehicleList({ vehicles, reload, onNotice }: VehicleListProps) {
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
          <VehicleCard key={v.id} v={v} actions={actions} />
        ))}
      </div>
      {actions.modal}
    </section>
  );
}
