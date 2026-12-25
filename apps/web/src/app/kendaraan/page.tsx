"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { Notice, type NoticeText, ok } from "@/components/notice";
import { Shell } from "@/components/shell";
import { Tabs } from "@/components/tabs";
import { type Company, edge, type Vehicle } from "@/lib/api";
import { mayOpen } from "@/components/may-open";
import { useReasonText } from "@/lib/reasons";
import { useMe } from "@/lib/use-switches";
import { RegisterTagPanel } from "@/app/daftar-rfid/_parts/register-tag-panel";
import { TagPanel } from "@/app/tag-rfid/_parts/tag-panel";

import { plateAsked } from "@/app/daftar-baru/_parts/flow";

import { AddVehicle } from "./_parts/add-vehicle";
import { EditVehicle } from "./_parts/edit-vehicle";
import { TagDialog } from "./_parts/tag-dialog";
import { VehicleList } from "./_parts/vehicle-list";

// the open modal: a new vehicle, this vehicle's details, or a tag for it (fresh: the one just added)
type Form = "add" | Vehicle | { tag: Vehicle; fresh?: boolean };

/** The vehicles, the companies they can belong to, and whether this staff may set tags; `onError` must be stable (it runs the load). */
function useVehiclesData(onError: (e: unknown) => void) {
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [kir, setKir] = useState(false); // the KIR switch (Setelan Gate); hidden until known
  const reload = useCallback(async () => setVehicles(await edge.vehicles()), []);
  const me = useMe();
  const tags = me !== null && mayOpen(me, { feature: "tag-rfid" }); // tags are the Developer's

  useEffect(() => {
    Promise.all([edge.companies(), edge.vehicles(), edge.me()])
      .then(([companyList, vehicleList, me]) => {
        setCompanies(companyList);
        setVehicles(vehicleList);
        setKir(me.switches.kir_check);
      })
      .catch(onError);
  }, [onError]);

  return { vehicles, companies, kir, tags, reload };
}

interface VehicleFormProps {
  form: Form;
  companies: Company[];
  kir: boolean;
  notice: NoticeText;
  onError: (e: unknown) => void;
  onDone: (text: string) => Promise<void>;
  onAdded: (v: Vehicle) => Promise<void>;
  onClose: () => void;
}

/** The open modal; `onDone` gets what to tell the user once it saved; a new vehicle goes on to its tag (`onAdded`). */
function VehicleForm(props: VehicleFormProps) {
  const { form, companies, kir, notice, onError, onDone, onClose } = props;
  const t = useTranslations("vehicles");
  if (form === "add")
    return (
      <AddVehicle
        companies={companies}
        plate={plateAsked()}
        notice={notice}
        onSaved={props.onAdded}
        onError={onError}
        onClose={onClose}
      />
    );
  if ("tag" in form) {
    const { tag: v, fresh } = form;
    return (
      <TagDialog
        vehicle={v}
        notice={notice}
        onSaved={(saved) => onDone(t("tagSaved", { plate: saved.plate }))}
        onError={onError}
        onClose={fresh ? () => void onDone(t("savedNoTag", { plate: v.plate })) : onClose}
        cancelLabel={fresh ? t("tagLater") : undefined}
      />
    );
  }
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
  const t = useTranslations("vehicles");
  const { errorNotice } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const [form, setForm] = useState<Form | null>(null);
  const onError = useCallback((e: unknown) => setNotice(errorNotice(e)), [errorNotice]);
  const { vehicles, companies, kir, tags, reload } = useVehiclesData(onError);

  function open(f: Form) {
    setNotice(null); // from here the notice is the form's own: why its save failed
    setForm(f);
  }

  async function done(text: string) {
    setForm(null);
    setNotice(ok(text));
    await reload();
  }

  // saved: straight on to its tag for whoever may set one, Nanti saja skips it
  async function added(v: Vehicle) {
    if (!tags) return done(t("savedNoTag", { plate: v.plate }));
    setForm({ tag: v, fresh: true });
    setNotice(ok(t("savedTagNext", { plate: v.plate })));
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
        onTag={tags ? (v) => open({ tag: v }) : undefined}
      />
      {form && (
        <VehicleForm
          form={form}
          companies={companies}
          kir={kir}
          notice={notice}
          onError={onError}
          onDone={done}
          onAdded={added}
          onClose={() => setForm(null)}
        />
      )}
    </>
  );
}

/** Kendaraan: tab Kendaraan (the list), tab Pasang Tag (a new tag at any reader; /daftar-rfid redirects here) and tab Cek Tag (Developer only: whose tag it is, older tags to the cloud; /tag-rfid redirects here). */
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
          {
            id: "pasang",
            label: t("tabs.pasang"),
            feature: "daftar-rfid",
            content: <RegisterTagPanel />,
          },
          { id: "tag", label: t("tabs.tag"), feature: "tag-rfid", content: <TagPanel /> },
        ]}
      />
    </Shell>
  );
}
