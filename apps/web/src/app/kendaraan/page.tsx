"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { Notice } from "@/components/notice";
import { Shell } from "@/components/shell";
import { type Company, edge, type Vehicle } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";

import { AddVehicle } from "./_parts/add-vehicle";
import { VehicleList } from "./_parts/vehicle-list";

/** Kendaraan: the plate (ANPR) and the RFID tag the gate knows a vehicle by. */
export default function VehiclesPage() {
  const t = useTranslations("vehicles");
  const { errorText } = useReasonText();
  const [notice, setNotice] = useState<string | null>(null);
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);

  const reload = useCallback(async () => setVehicles(await edge.vehicles()), []);

  useEffect(() => {
    Promise.all([edge.companies(), edge.vehicles()])
      .then(([companyList, vehicleList]) => {
        setCompanies(companyList);
        setVehicles(vehicleList);
      })
      .catch((e: unknown) => setNotice(errorText(e)));
  }, [errorText]);

  async function saved(v: Vehicle) {
    const tag = v.tags.find((x) => x.status === "ACTIVE");
    setNotice(
      tag
        ? t("savedWithTag", { plate: v.plate, epc: tag.epc })
        : t("savedNoTag", { plate: v.plate }),
    );
    await reload();
  }

  return (
    <Shell view="vehicles" title={t("title")} subtitle={t("subtitle")}>
      <Notice text={notice} />
      <div className="columns">
        <AddVehicle
          companies={companies}
          onSaved={saved}
          onError={(e) => setNotice(errorText(e))}
        />
        <VehicleList vehicles={vehicles} reload={reload} onNotice={setNotice} />
      </div>
    </Shell>
  );
}
