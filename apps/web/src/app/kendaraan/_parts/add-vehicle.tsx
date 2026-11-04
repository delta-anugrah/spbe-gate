"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { CompanySelect } from "@/components/company-select";
import { TextInput } from "@/components/inputs";
import { type Company, edge, type Vehicle, type VehicleType } from "@/lib/api";
import { useSubmit } from "@/lib/use-submit";

const PLATE_MIN = 3;
const COMPANY_KIND: Record<VehicleType, Company["kind"]> = {
  SKID_TANK: "TRANSPORTER",
  AGENT_TRUCK: "AGENT",
};

interface AddVehicleProps {
  companies: Company[];
  onSaved: (v: Vehicle) => Promise<void>;
  onError: (e: unknown) => void;
}

interface TypeCompanyProps {
  type: VehicleType;
  setType: (type: VehicleType) => void;
  company: string;
  setCompany: (code: string) => void;
  fitting: Company[];
}

function TypeCompany({ type, setType, company, setCompany, fitting }: TypeCompanyProps) {
  const t = useTranslations("vehicles");
  const types = useTranslations("vehicleType");
  return (
    <div className="row">
      <select
        name="type"
        autoComplete="off"
        aria-label={t("type")}
        value={type}
        onChange={(e) => setType(e.target.value as VehicleType)}
      >
        <option value="SKID_TANK">{types("SKID_TANK")}</option>
        <option value="AGENT_TRUCK">{types("AGENT_TRUCK")}</option>
      </select>
      <CompanySelect
        label={t("company")}
        company={company}
        setCompany={setCompany}
        companies={fitting}
      />
    </div>
  );
}

/** The form's state and its save. */
function useVehicleForm({ companies, onSaved, onError }: AddVehicleProps) {
  const [plate, setPlate] = useState("");
  const [type, setType] = useState<VehicleType>("SKID_TANK");
  const [companyCode, setCompanyCode] = useState("");
  const [epc, setEpc] = useState("");
  const { saving, submit } = useSubmit(onError);
  const fitting = companies.filter((c) => c.kind === COMPANY_KIND[type]);
  const company = fitting.some((c) => c.code === companyCode)
    ? companyCode
    : (fitting[0]?.code ?? "");
  const save = () =>
    submit(async () => {
      const v = await edge.createVehicle({
        plate,
        type,
        company_code: company,
        ...(epc.trim() ? { epc } : {}),
      });
      setPlate("");
      setEpc("");
      await onSaved(v);
    });
  return {
    plate,
    setPlate,
    type,
    setType,
    company,
    setCompanyCode,
    epc,
    setEpc,
    fitting,
    saving,
    save,
  };
}

/** A new vehicle: its plate, its type with a company of the fitting kind, and its RFID tag (may come later). */
export function AddVehicle(props: AddVehicleProps) {
  const t = useTranslations("vehicles");
  const f = useVehicleForm(props);
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{t("addTitle")}</h2>
      </div>
      <p className="hint">{t("addHint")}</p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void f.save();
        }}
      >
        <fieldset disabled={f.saving}>
          <TextInput
            name="plate"
            placeholder={t("platePlaceholder")}
            aria-label={t("plate")}
            value={f.plate}
            onValue={f.setPlate}
            required
          />
          <TypeCompany
            type={f.type}
            setType={f.setType}
            company={f.company}
            setCompany={f.setCompanyCode}
            fitting={f.fitting}
          />
          <TextInput
            name="epc"
            placeholder={t("epcPlaceholder")}
            aria-label={t("epc")}
            value={f.epc}
            onValue={f.setEpc}
          />
          <button
            type="submit"
            className="primary"
            disabled={f.plate.trim().length < PLATE_MIN || !f.company}
          >
            {f.saving ? t("saving") : t("save")}
          </button>
        </fieldset>
      </form>
    </section>
  );
}
