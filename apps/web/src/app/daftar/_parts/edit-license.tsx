"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { FormDialog } from "@/components/form-dialog";
import { TextInput } from "@/components/inputs";
import { type Crew, type CrewLicense, edge } from "@/lib/api";
import { useSubmit } from "@/lib/use-submit";

interface EditLicenseProps {
  crew: Crew;
  license: CrewLicense | undefined;
  onSaved: (crew: Crew) => Promise<void>;
  onCancel: () => void;
  onError: (e: unknown) => void;
  notice: string | null;
}

/** The form's state, from the SIM as it is, and its save. */
function useLicenseForm({ crew, license, onSaved, onError }: EditLicenseProps) {
  const [no, setNo] = useState(license?.license_no ?? "");
  const [until, setUntil] = useState(license?.license_valid_until ?? "");
  const { saving, submit } = useSubmit(onError);
  const save = () =>
    submit(async () => {
      const body = { license_no: no.trim() || null, license_valid_until: until || null };
      await edge.setCrewLicense(crew.id, body);
      await onSaved(crew);
    });
  return { no, setNo, until, setUntil, saving, save };
}

/** A crew's driving licence (SIM): its number and the last valid day the gate checks. */
export function EditLicense(props: EditLicenseProps) {
  const t = useTranslations("register");
  const f = useLicenseForm(props);
  return (
    <FormDialog
      title={t("licenseTitle", { name: props.crew.name })}
      hint={t("licenseHint")}
      notice={props.notice}
      saving={f.saving}
      onSubmit={() => void f.save()}
      onClose={props.onCancel}
    >
      <label className="field">
        <span className="label">{t("licenseNo")}</span>
        <TextInput name="license_no" value={f.no} onValue={f.setNo} />
      </label>
      <label className="field">
        <span className="label">{t("licenseUntil")}</span>
        <input
          type="date"
          name="license_valid_until"
          autoComplete="off"
          value={f.until}
          onChange={(e) => f.setUntil(e.target.value)}
        />
      </label>
      <button type="submit" className="primary">
        {f.saving ? t("saving") : t("saveLicense")}
      </button>
    </FormDialog>
  );
}
