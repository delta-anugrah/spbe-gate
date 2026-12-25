"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { CompanySelect } from "@/components/company-select";
import { FormDialog } from "@/components/form-dialog";
import { Select } from "@/components/inputs";
import { PlateInput } from "@/components/plate-input";
import { type Company, edge, type Vehicle, type VehicleType } from "@/lib/api";
import { plateOk } from "@/lib/plate";
import { useSubmit } from "@/lib/use-submit";
import type { NoticeText } from "@/components/notice";

import { CapacityField, capacityOf } from "./edit-vehicle";

const TYPES: readonly VehicleType[] = ["SKID_TANK", "AGENT_TRUCK", "OWNER"];
// a Truk BPT (OWNER) may be any company's
const fits = (type: VehicleType, c: Company): boolean =>
  type === "OWNER" || c.kind === (type === "SKID_TANK" ? "TRANSPORTER" : "AGENT");

interface AddVehicleProps {
  companies: Company[];
  onSaved: (v: Vehicle) => Promise<void>;
  onError: (e: unknown) => void;
  notice: NoticeText;
  onClose: () => void;
  type?: VehicleType; // the type to start on (Daftar Baru: the one fitting its company)
  plate?: string; // the plate to start with (an unknown vehicle held at the gate)
}

interface TypeCompanyProps {
  types: readonly VehicleType[];
  type: VehicleType;
  setType: (type: VehicleType) => void;
  company: string;
  setCompany: (code: string) => void;
  fitting: Company[];
  onCreated: (c: Company) => void;
}

function TypeCompany(props: TypeCompanyProps) {
  const { type, setType, company, setCompany, fitting } = props;
  const t = useTranslations("vehicles");
  const names = useTranslations("vehicleType");
  return (
    <div className="row">
      <Select
        name="type"
        aria-label={t("type")}
        value={type}
        onValue={(v) => setType(v as VehicleType)}
      >
        {props.types.map((id) => (
          <option key={id} value={id}>
            {names(id)}
          </option>
        ))}
      </Select>
      <CompanySelect
        label={t("company")}
        company={company}
        setCompany={setCompany}
        companies={fitting}
        kind={type === "AGENT_TRUCK" ? "AGENT" : "TRANSPORTER"}
        onCreated={props.onCreated}
      />
    </div>
  );
}

/** The form's state and its save. */
function useVehicleForm({
  companies,
  onSaved,
  onError,
  type: start,
  plate: seen,
}: AddVehicleProps) {
  const [plate, setPlate] = useState(seen ?? "");
  const [type, setType] = useState<VehicleType>(start ?? "SKID_TANK");
  const [companyCode, setCompanyCode] = useState("");
  const [capacity, setCapacity] = useState("");
  const [made, setMade] = useState<Company[]>([]); // made here from the empty dropdown (T-67)
  const { saving, submit } = useSubmit(onError);
  // Daftar Baru's company is fixed: only its own types, or the vehicle would go to another company
  const types = start ? TYPES.filter((k) => companies.some((c) => fits(k, c))) : TYPES;
  const fitting = [...companies, ...made].filter((c) => fits(type, c));
  const addMade = (c: Company) => setMade((m) => [...m, c]);
  const company = fitting.some((c) => c.code === companyCode)
    ? companyCode
    : (fitting[0]?.code ?? "");
  const save = () =>
    submit(async () => {
      const v = await edge.createVehicle({
        plate,
        type,
        company_code: company,
        capacity: capacityOf(capacity),
      });
      await onSaved(v);
    });
  return {
    plate,
    setPlate,
    types,
    type,
    setType,
    company,
    setCompanyCode,
    capacity,
    setCapacity,
    fitting,
    addMade,
    saving,
    save,
  };
}

/** A new vehicle: its plate, its type with a company of the fitting kind, and its capacity; its RFID tag comes next (the page opens Pasang tag on save). */
export function AddVehicle(props: AddVehicleProps) {
  const t = useTranslations("vehicles");
  const f = useVehicleForm(props);
  return (
    <FormDialog
      title={t("addTitle")}
      hint={t("addHint")}
      notice={props.notice}
      saving={f.saving}
      submitLabel={f.saving ? t("saving") : t("save")}
      canSubmit={plateOk(f.plate) && f.company !== ""}
      onSubmit={() => void f.save()}
      onClose={props.onClose}
    >
      <PlateInput
        name="plate"
        placeholder={t("platePlaceholder")}
        aria-label={t("plate")}
        value={f.plate}
        onValue={f.setPlate}
        required
      />
      <TypeCompany
        types={f.types}
        type={f.type}
        setType={f.setType}
        company={f.company}
        setCompany={f.setCompanyCode}
        fitting={f.fitting}
        onCreated={f.addMade}
      />
      <CapacityField type={f.type} value={f.capacity} onValue={f.setCapacity} />
    </FormDialog>
  );
}
