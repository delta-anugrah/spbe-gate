"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { Notice } from "@/components/notice";
import { Shell } from "@/components/shell";
import { type Company, edge, type Vehicle } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";

import { AddVehicle } from "./_parts/add-vehicle";
import { EditVehicle } from "./_parts/edit-vehicle";
import { VehicleList } from "./_parts/vehicle-list";

/** The vehicles and the companies they can belong to; `onError` must be stable (it runs the load). */
function useVehiclesData(onError: (e: unknown) => void) {
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);
  const reload = useCallback(async () => setVehicles(await edge.vehicles()), []);

  useEffect(() => {
    Promise.all([edge.companies(), edge.vehicles()])
      .then(([companyList, vehicleList]) => {
        setCompanies(companyList);
        setVehicles(vehicleList);
      })
      .catch(onError);
  }, [onError]);

  return { vehicles, companies, reload };
}

/** Kendaraan: the plate (ANPR) and the RFID tag the gate knows a vehicle by. */
export default function VehiclesPage() {
  const t = useTranslations("vehicles");
  const { errorText } = useReasonText();
  const [notice, setNotice] = useState<string | null>(null);
  const [editing, setEditing] = useState<Vehicle | null>(null);
  const onError = useCallback((e: unknown) => setNotice(errorText(e)), [errorText]);
  const { vehicles, companies, reload } = useVehiclesData(onError);

  async function saved(v: Vehicle) {
    const tag = v.tags.find((x) => x.status === "ACTIVE");
    setNotice(
      tag
        ? t("savedWithTag", { plate: v.plate, epc: tag.epc })
        : t("savedNoTag", { plate: v.plate }),
    );
    await reload();
  }

  async function detailsSaved(v: Vehicle) {
    setEditing(null);
    setNotice(t("detailsSaved", { plate: v.plate }));
    await reload();
  }

  return (
    <Shell view="vehicles" title={t("title")} subtitle={t("subtitle")}>
      <Notice text={notice} />
      <div className="columns">
        {editing ? (
          <EditVehicle
            key={editing.id}
            vehicle={editing}
            onSaved={detailsSaved}
            onCancel={() => setEditing(null)}
            onError={onError}
          />
        ) : (
          <AddVehicle companies={companies} onSaved={saved} onError={onError} />
        )}
        <VehicleList vehicles={vehicles} reload={reload} onNotice={setNotice} onEdit={setEditing} />
      </div>
    </Shell>
  );
}
