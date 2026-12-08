"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { FormDialog } from "@/components/form-dialog";
import { NumberInput } from "@/components/inputs";
import { edge, type Vehicle } from "@/lib/api";
import { useSubmit } from "@/lib/use-submit";

/** A vehicle's capacity unit: kg for a skid tank, cylinders for an agent truck. */
export const unitOf = (v: Vehicle) => (v.type === "SKID_TANK" ? "KG" : "CYL");

interface EditVehicleProps {
  vehicle: Vehicle;
  kir: boolean; // the KIR switch (Setelan Gate): off hides the field, the stored date stays
  onSaved: (v: Vehicle) => Promise<void>;
  onCancel: () => void;
  onError: (e: unknown) => void;
  notice: string | null;
}

/** The form's state, from the vehicle as it is, and its save. */
function useDetailsForm({ vehicle, onSaved, onError }: EditVehicleProps) {
  const [status, setStatus] = useState(vehicle.status);
  const [kir, setKir] = useState(vehicle.kir_valid_until ?? "");
  const [capacity, setCapacity] = useState(vehicle.capacity?.toString() ?? "");
  const { saving, submit } = useSubmit(onError);
  const save = () =>
    submit(async () => {
      const details = {
        status,
        kir_valid_until: kir || null,
        capacity: capacity.trim() ? Number(capacity) : null,
      };
      await onSaved(await edge.setVehicleDetails(vehicle.id, details));
    });
  return { status, setStatus, kir, setKir, capacity, setCapacity, saving, save };
}

type DetailsForm = ReturnType<typeof useDetailsForm>;

function DetailFields({ f, vehicle, kir }: { f: DetailsForm; vehicle: Vehicle; kir: boolean }) {
  const t = useTranslations("vehicles");
  const units = useTranslations("unit");
  return (
    <>
      <label className="field">
        <span className="label">{t("status")}</span>
        <select
          name="status"
          autoComplete="off"
          value={f.status}
          onChange={(e) => f.setStatus(e.target.value as Vehicle["status"])}
        >
          <option value="ACTIVE">{t("statusActive")}</option>
          <option value="BLOCKED">{t("blocked")}</option>
        </select>
      </label>
      {kir && (
        <label className="field">
          <span className="label">{t("kir")}</span>
          <input
            type="date"
            name="kir_valid_until"
            autoComplete="off"
            value={f.kir}
            onChange={(e) => f.setKir(e.target.value)}
          />
        </label>
      )}
      <label className="field">
        <span className="label">{t("capacity", { unit: units(unitOf(vehicle)) })}</span>
        <NumberInput name="capacity" min="0" value={f.capacity} onValue={f.setCapacity} />
      </label>
    </>
  );
}

/** Blocked or not (the gate holds a blocked vehicle), the KIR's last valid day and the capacity. */
export function EditVehicle(props: EditVehicleProps) {
  const t = useTranslations("vehicles");
  const f = useDetailsForm(props);
  return (
    <FormDialog
      title={t("editTitle", { plate: props.vehicle.plate })}
      hint={props.kir ? `${t("editHint")} ${t("kirHint")}` : t("editHint")}
      notice={props.notice}
      saving={f.saving}
      onSubmit={() => void f.save()}
      onClose={props.onCancel}
    >
      <DetailFields f={f} vehicle={props.vehicle} kir={props.kir} />
      <button type="submit" className="primary">
        {f.saving ? t("saving") : t("saveDetails")}
      </button>
    </FormDialog>
  );
}
