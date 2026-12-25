"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { CompanySelect } from "@/components/company-select";
import { Select, TextInput } from "@/components/inputs";
import { type Company, type Crew, edge, type FaceDraft, type Role } from "@/lib/api";
import { useSubmit } from "@/lib/use-submit";

const NAME_MIN = 3;

interface CrewStepProps {
  companies: Company[];
  draft: FaceDraft | null;
  onSaved: (crew: Crew) => Promise<void>;
  onError: (e: unknown) => void;
}

/** The companies a role can work for: an AMT drives for a transporter, a driver for an agent. */
function fittingCompanies(companies: Company[], role: Role): Company[] {
  return companies.filter((c) => c.kind === (role === "AMT" ? "TRANSPORTER" : "AGENT"));
}

interface RoleCompanyProps {
  role: Role;
  setRole: (role: Role) => void;
  company: string;
  setCompany: (code: string) => void;
  fitting: Company[];
  onCreated: (c: Company) => void;
}

function RoleCompany(props: RoleCompanyProps) {
  const { role, setRole, company, setCompany, fitting } = props;
  const t = useTranslations("register");
  return (
    <div className="row">
      <Select name="role" aria-label={t("role")} value={role} onValue={(v) => setRole(v as Role)}>
        <option value="AMT">{t("roleAmt")}</option>
        <option value="DRIVER">{t("roleDriver")}</option>
      </Select>
      <CompanySelect
        label={t("company")}
        company={company}
        setCompany={setCompany}
        companies={fitting}
        kind={role === "AMT" ? "TRANSPORTER" : "AGENT"}
        onCreated={props.onCreated}
      />
    </div>
  );
}

/** The form's state and its save: the face token goes with the crew's data. */
function useCrewForm({ companies, onSaved, onError }: Omit<CrewStepProps, "draft">) {
  const [name, setName] = useState("");
  const [role, setRole] = useState<Role>("AMT");
  const [companyCode, setCompanyCode] = useState("");
  const [made, setMade] = useState<Company[]>([]); // made here from the empty dropdown (T-67)
  const { saving, submit } = useSubmit(onError);
  const fitting = fittingCompanies([...companies, ...made], role);
  const addMade = (c: Company) => setMade((m) => [...m, c]);
  const company = fitting.some((c) => c.code === companyCode)
    ? companyCode
    : (fitting[0]?.code ?? "");
  const save = (token: string) =>
    submit(async () => {
      const crew = await edge.createCrew({
        name,
        role,
        company_code: company,
        consent: true,
        face_token: token,
      });
      setName("");
      await onSaved(crew);
    });
  return { name, setName, role, setRole, company, setCompanyCode, fitting, addMade, saving, save };
}

/** Step 2: the crew's data, saved with the face taken in step 1. */
export function CrewStep(props: CrewStepProps) {
  const t = useTranslations("register");
  const f = useCrewForm(props);
  const draft = props.draft;
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{t("crewStep")}</h2>
      </div>
      {!draft && <p className="hint">{t("crewStepHint")}</p>}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (draft) void f.save(draft.token);
        }}
      >
        <fieldset disabled={!draft || f.saving}>
          <TextInput
            name="name"
            placeholder={t("namePlaceholder")}
            aria-label={t("name")}
            value={f.name}
            onValue={f.setName}
            required
            minLength={NAME_MIN}
          />
          <RoleCompany
            role={f.role}
            setRole={f.setRole}
            company={f.company}
            setCompany={f.setCompanyCode}
            fitting={f.fitting}
            onCreated={f.addMade}
          />
          <button
            type="submit"
            className="primary"
            disabled={f.name.trim().length < NAME_MIN || !f.company}
          >
            <ButtonIcon name="check" />
            {f.saving ? t("saving") : t("save")}
          </button>
        </fieldset>
      </form>
    </section>
  );
}
