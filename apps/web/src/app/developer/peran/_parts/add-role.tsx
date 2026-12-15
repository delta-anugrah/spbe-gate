"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { FormDialog } from "@/components/form-dialog";
import { TextInput } from "@/components/inputs";
import { edge, type RoleInfo, type RoleRow } from "@/lib/api";
import { useSubmit } from "@/lib/use-submit";

import { NAME_MIN } from "./role-actions";
import type { NoticeText } from "@/components/notice";

const PREFIX = /^[A-Za-z]{2,4}$/; // the server's rule too (server/roles.ts)
const PREFIX_MAX = 4;
const DEVELOPER = "DEVELOPER"; // its rights live in code: nothing to copy

interface AddRoleProps {
  roles: RoleRow[];
  onSaved: (r: RoleInfo) => Promise<void>;
  onError: (e: unknown) => void;
  notice: NoticeText;
  onClose: () => void;
}

/** The form's state and its save. */
function useRoleForm({ onSaved, onError }: AddRoleProps) {
  const [name, setName] = useState("");
  const [codePrefix, setPrefix] = useState("");
  const [copyFrom, setCopyFrom] = useState("");
  const { saving, submit } = useSubmit(onError);
  const save = () =>
    submit(async () => {
      const role = await edge.createRole({
        name,
        codePrefix,
        ...(copyFrom ? { copyFrom } : {}),
      });
      await onSaved(role);
    });
  return { name, setName, codePrefix, setPrefix, copyFrom, setCopyFrom, saving, save };
}

interface CopyFromProps {
  roles: RoleRow[];
  value: string;
  onValue: (code: string) => void;
}

/** Whose permissions the new role starts with: none, or another role's (never the Developer's). */
function CopyFrom({ roles, value, onValue }: CopyFromProps) {
  const t = useTranslations("rolesPage");
  return (
    <select
      name="copyFrom"
      autoComplete="off"
      aria-label={t("copyFrom")}
      value={value}
      onChange={(e) => onValue(e.target.value)}
    >
      <option value="">{t("noCopy")}</option>
      {roles
        .filter((r) => r.code !== DEVELOPER)
        .map((r) => (
          <option key={r.code} value={r.code}>
            {t("copyFromRole", { name: r.name })}
          </option>
        ))}
    </select>
  );
}

/** The role's name and the prefix of its staff codes, typed in capitals. */
function NameAndPrefix({ form }: { form: ReturnType<typeof useRoleForm> }) {
  const t = useTranslations("rolesPage");
  return (
    <>
      <TextInput
        name="name"
        placeholder={t("namePlaceholder")}
        aria-label={t("name")}
        value={form.name}
        onValue={form.setName}
        required
      />
      <TextInput
        name="prefix"
        placeholder={t("prefixPlaceholder")}
        aria-label={t("prefix")}
        value={form.codePrefix}
        onValue={(v) => form.setPrefix(v.toUpperCase())}
        maxLength={PREFIX_MAX}
        required
      />
    </>
  );
}

/** A new role, with no permissions or another role's; the server makes its code from the name. */
export function AddRole(props: AddRoleProps) {
  const t = useTranslations("rolesPage");
  const f = useRoleForm(props);
  const ready = f.name.trim().length >= NAME_MIN && PREFIX.test(f.codePrefix.trim());
  return (
    <FormDialog
      title={t("addTitle")}
      hint={t("formHint")}
      notice={props.notice}
      saving={f.saving}
      submitLabel={f.saving ? t("saving") : t("save")}
      canSubmit={ready}
      onSubmit={() => void f.save()}
      onClose={props.onClose}
    >
      <NameAndPrefix form={f} />
      <CopyFrom roles={props.roles} value={f.copyFrom} onValue={f.setCopyFrom} />
    </FormDialog>
  );
}
