"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { Notice, type NoticeText, ok } from "@/components/notice";
import { Shell } from "@/components/shell";
import { Tabs } from "@/components/tabs";
import { type Company, edge, type Vehicle } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";
import { TagPanel } from "@/app/tag-rfid/_parts/tag-panel";

import { AddVehicle } from "./_parts/add-vehicle";
import { EditVehicle } from "./_parts/edit-vehicle";
import { TagDialog } from "./_parts/tag-dialog";
import { VehicleList } from "./_parts/vehicle-list";

// the open modal: a new vehicle, this vehicle's details, or a tag for it
type Form = "add" | Vehicle | { tag: Vehicle };

/** The vehicles and the companies they can belong to; `onError` must be stable (it runs the load). */
function useVehiclesData(onError: (e: unknown) => void) {
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [kir, setKir] = useState(false); // the KIR switch (Setelan Gate); hidden until known
  const reload = useCallback(async () => setVehicles(await edge.vehicles()), []);

  useEffect(() => {
    Promise.all([edge.companies(), edge.vehicles(), edge.me()])
      .then(([companyList, vehicleList, me]) => {
        setCompanies(companyList);
        setVehicles(vehicleList);
        setKir(me.switches.kir_check);
      })
      .catch(onError);
  }, [onError]);

  return { vehicles, companies, kir, reload };
}

interface VehicleFormProps {
  form: Form;
  companies: Company[];
  kir: boolean;
  notice: NoticeText;
  onError: (e: unknown) => void;
  onDone: (text: string) => Promise<void>;
  onClose: () => void;
}

/** The open modal; `onDone` gets what to tell the user once it saved. */
function VehicleForm({ form, companies, kir, notice, onError, onDone, onClose }: VehicleFormProps) {
  const t = useTranslations("vehicles");
  if (form === "add")
    return (
      <AddVehicle
        companies={companies}
        notice={notice}
        onSaved={(v) => onDone(t("savedNoTag", { plate: v.plate }))}
        onError={onError}
        onClose={onClose}
      />
    );
  if ("tag" in form)
    return (
      <TagDialog
        vehicle={form.tag}
        notice={notice}
        onSaved={(v) => onDone(t("tagSaved", { plate: v.plate }))}
        onError={onError}
        onClose={onClose}
      />
    );
  return (
    <EditVehicle
      vehicle={form}
      kir={kir}
      notice={notice}
      onSaved={(v) => onDone(t("detailsSaved", { plate: v.plate }))}
      onCancel={onClose}
      onError={onError}
    />
  );
}

/** Kendaraan's tab Kendaraan: the plate (ANPR) and the RFID tag the gate knows a vehicle by. */
function VehiclesPanel() {
  const { errorText } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const [form, setForm] = useState<Form | null>(null);
  const onError = useCallback((e: unknown) => setNotice(errorText(e)), [errorText]);
  const { vehicles, companies, kir, reload } = useVehiclesData(onError);

  function open(f: Form) {
    setNotice(null); // from here the notice is the form's own: why its save failed
    setForm(f);
  }

  async function done(text: string) {
    setForm(null);
    setNotice(ok(text));
    await reload();
  }

  return (
    <>
      <Notice text={notice} />
      <VehicleList
        vehicles={vehicles}
        kir={kir}
        reload={reload}
        onNotice={setNotice}
        onAdd={() => open("add")}
        onEdit={open}
        onTag={(v) => open({ tag: v })}
      />
      {form && (
        <VehicleForm
          form={form}
          companies={companies}
          kir={kir}
          notice={notice}
          onError={onError}
          onDone={done}
          onClose={() => setForm(null)}
        />
      )}
    </>
  );
}

/** Kendaraan: tab Kendaraan (the list) and tab Tag RFID (check a tag, register one from the desk reader; /tag-rfid redirects here). */
export default function VehiclesPage() {
  const t = useTranslations("vehicles");
  return (
    <Shell view="vehicles" title={t("title")} subtitle={t("subtitle")}>
      <Tabs
        label={t("title")}
        tabs={[
          {
            id: "kendaraan",
            label: t("tabs.list"),
            feature: "kendaraan",
            content: <VehiclesPanel />,
          },
          { id: "tag", label: t("tabs.tag"), feature: "tag-rfid", content: <TagPanel /> },
        ]}
      />
    </Shell>
  );
}
