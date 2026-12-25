"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import { createPortal } from "react-dom";

import { AddCompany } from "@/app/perusahaan/_parts/add-company";
import type { Company } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";

import { ButtonIcon } from "./button-icon";
import { Select } from "./inputs";
import type { NoticeText } from "./notice";

interface CompanySelectProps {
  label: string;
  company: string;
  setCompany: (code: string) => void;
  companies: Company[];
  kind: Company["kind"]; // the kind that fits, for a new one made here
  onCreated: (company: Company) => void;
}

/** No company of the fitting kind yet: make one in a modal here, without leaving the form (Abel 2026-12-16, T-67). */
function NewCompany({ kind, onCreated }: Pick<CompanySelectProps, "kind" | "onCreated">) {
  const t = useTranslations("companies");
  const kinds = useTranslations("companyKind");
  const { errorNotice } = useReasonText();
  const [open, setOpen] = useState(false);
  const [notice, setNotice] = useState<NoticeText>(null);
  return (
    <span className="empty-hint">
      {t("noneOfKind", { kind: kinds(kind) })}
      <button type="button" onClick={() => setOpen(true)}>
        <ButtonIcon name="plus" />
        {t("addNew")}
      </button>
      {open &&
        createPortal(
          // out of the vehicle or crew <form>: no form inside a form
          <AddCompany
            kind={kind}
            notice={notice}
            onSaved={(c) => {
              onCreated(c);
              setOpen(false);
              return Promise.resolve();
            }}
            onError={(e) => setNotice(errorNotice(e))}
            onClose={() => setOpen(false)}
          />,
          document.body,
        )}
    </span>
  );
}

/** The companies a vehicle or crew can belong to (already filtered to the fitting kind); none yet offers to make one. */
export function CompanySelect(props: CompanySelectProps) {
  const { label, company, setCompany, companies } = props;
  if (companies.length === 0) return <NewCompany kind={props.kind} onCreated={props.onCreated} />;
  return (
    <Select name="company" aria-label={label} value={company} onValue={(v) => setCompany(v)}>
      {companies.map((c) => (
        <option key={c.code} value={c.code}>
          {c.name}
        </option>
      ))}
    </Select>
  );
}
