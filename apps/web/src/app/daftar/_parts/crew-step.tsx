"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { CompanySelect } from "@/components/company-select";
import { TextInput } from "@/components/inputs";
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
}

function RoleCompany({ role, setRole, company, setCompany, fitting }: RoleCompanyProps) {
  const t = useTranslations("register");
  return (
    <div className="row">
      <select
        name="role"
        autoComplete="off"
        aria-label={t("role")}
        value={role}
        onChange={(e) => setRole(e.target.value as Role)}
      >
        <option value="AMT">{t("roleAmt")}</option>
        <option value="DRIVER">{t("roleDriver")}</option>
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

/** The form's state and its save: the face token goes with the crew's data. */
function useCrewForm({ companies, onSaved, onError }: Omit<CrewStepProps, "draft">) {
  const [name, setName] = useState("");
  const [role, setRole] = useState<Role>("AMT");
  const [companyCode, setCompanyCode] = useState("");
  const { saving, submit } = useSubmit(onError);
  const fitting = fittingCompanies(companies, role);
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
  return { name, setName, role, setRole, company, setCompanyCode, fitting, saving, save };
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
          />
          <button
            type="submit"
            className="primary"
            disabled={f.name.trim().length < NAME_MIN || !f.company}
          >
            {f.saving ? t("saving") : t("save")}
          </button>
        </fieldset>
      </form>
    </section>
  );
}
