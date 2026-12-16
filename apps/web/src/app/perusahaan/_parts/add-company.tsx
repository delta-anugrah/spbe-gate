"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { FormDialog } from "@/components/form-dialog";
import { Select, TextInput } from "@/components/inputs";
import { type Company, edge } from "@/lib/api";
import { useSubmit } from "@/lib/use-submit";

import { NAME_MIN } from "./company-actions";
import type { NoticeText } from "@/components/notice";

type Kind = Company["kind"];

interface AddCompanyProps {
  onSaved: (c: Company) => Promise<void>;
  onError: (e: unknown) => void;
  notice: NoticeText;
  onClose: () => void;
  kind?: Kind; // the kind to start on, from a form that needs one of that kind
}

/** The form's state and its save. */
function useCompanyForm({ onSaved, onError, kind: start }: AddCompanyProps) {
  const [name, setName] = useState("");
  const [kind, setKind] = useState<Kind>(start ?? "TRANSPORTER");
  const { saving, submit } = useSubmit(onError);
  const save = () =>
    submit(async () => {
      const company = await edge.createCompany({ name, kind });
      await onSaved(company);
    });
  return { name, setName, kind, setKind, saving, save };
}

/** A new transporter or agent; the edge gives it the next code of its kind. */
export function AddCompany(props: AddCompanyProps) {
  const t = useTranslations("companies");
  const kinds = useTranslations("companyKind");
  const f = useCompanyForm(props);
  return (
    <FormDialog
      title={t("addTitle")}
      hint={t("addHint")}
      notice={props.notice}
      saving={f.saving}
      submitLabel={f.saving ? t("saving") : t("save")}
      canSubmit={f.name.trim().length >= NAME_MIN}
      onSubmit={() => void f.save()}
      onClose={props.onClose}
    >
      <TextInput
        name="name"
        placeholder={t("namePlaceholder")}
        aria-label={t("name")}
        value={f.name}
        onValue={f.setName}
        required
      />
      <Select
        name="kind"
        aria-label={t("kind")}
        value={f.kind}
        onValue={(v) => f.setKind(v as Kind)}
      >
        <option value="TRANSPORTER">{kinds("TRANSPORTER")}</option>
        <option value="AGENT">{kinds("AGENT")}</option>
      </Select>
    </FormDialog>
  );
}
