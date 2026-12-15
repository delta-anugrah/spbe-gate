"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { FormDialog } from "@/components/form-dialog";
import { DateInput, NumberInput } from "@/components/inputs";
import { edge, type Vehicle } from "@/lib/api";
import { useSubmit } from "@/lib/use-submit";
import type { NoticeText } from "@/components/notice";

/** A vehicle's capacity unit: kg for a skid tank, cylinders for an agent truck. */
export const unitOf = (v: Pick<Vehicle, "type">) => (v.type === "SKID_TANK" ? "KG" : "CYL");

interface CapacityFieldProps {
  type: Vehicle["type"];
  value: string;
  onValue: (value: string) => void;
}

/** The capacity in the vehicle type's unit; empty for none. */
export function CapacityField({ type, value, onValue }: CapacityFieldProps) {
  const t = useTranslations("vehicles");
  const units = useTranslations("unit");
  return (
    <label className="field">
      <span className="label">{t("capacity", { unit: units(unitOf({ type })) })}</span>
      <NumberInput name="capacity" min="0" value={value} onValue={onValue} />
    </label>
  );
}

/** The field's text as the API takes it: a number, or null when empty. */
export const capacityOf = (text: string): number | null => (text.trim() ? Number(text) : null);

interface EditVehicleProps {
  vehicle: Vehicle;
  kir: boolean; // the KIR switch (Setelan Gate): off hides the field, the stored date stays
  onSaved: (v: Vehicle) => Promise<void>;
  onCancel: () => void;
  onError: (e: unknown) => void;
  notice: NoticeText;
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
        capacity: capacityOf(capacity),
      };
      await onSaved(await edge.setVehicleDetails(vehicle.id, details));
    });
  return { status, setStatus, kir, setKir, capacity, setCapacity, saving, save };
}

type DetailsForm = ReturnType<typeof useDetailsForm>;

function DetailFields({ f, vehicle, kir }: { f: DetailsForm; vehicle: Vehicle; kir: boolean }) {
  const t = useTranslations("vehicles");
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
          <DateInput name="kir_valid_until" value={f.kir} onValue={f.setKir} />
        </label>
      )}
      <CapacityField type={vehicle.type} value={f.capacity} onValue={f.setCapacity} />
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
      submitLabel={f.saving ? t("saving") : t("saveDetails")}
      onSubmit={() => void f.save()}
      onClose={props.onCancel}
    >
      <DetailFields f={f} vehicle={props.vehicle} kir={props.kir} />
    </FormDialog>
  );
}
