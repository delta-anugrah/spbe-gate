"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { Notice, type NoticeText, ok } from "@/components/notice";
import { Shell } from "@/components/shell";
import { edge, type RoleRow, type Staff, type StaffEntry, type StaffListed } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";

import { AddStaff } from "./_parts/add-staff";
import { ChangeRole } from "./_parts/change-role";
import { DEVELOPER } from "./_parts/staff-actions";
import { StaffList } from "./_parts/staff-list";

/** The staff, the roles the signed-in staff may hand out, and whether it is a Developer. */
function useStaffData(onError: (e: unknown) => void) {
  const [staff, setStaff] = useState<StaffEntry[]>([]);
  const [roles, setRoles] = useState<RoleRow[]>([]);
  const [isDeveloper, setDeveloper] = useState(false);
  const reload = useCallback(async () => setStaff(await edge.staff()), []);
  useEffect(() => {
    edge.staff().then(setStaff).catch(onError); // on its own: a failed roles or me call still shows the list
    Promise.all([edge.roles(), edge.me()])
      .then(([r, me]) => {
        setDeveloper(me.role === DEVELOPER);
        // only a Developer may hand out the Developer role (spec 5.3)
        setRoles(me.role === DEVELOPER ? r : r.filter((role) => role.code !== DEVELOPER));
      })
      .catch(onError);
  }, [onError]);
  return { staff, roles, isDeveloper, reload };
}

/** Petugas: who may sign in, with which role, and their PINs. */
export default function StaffPage() {
  const t = useTranslations("staffPage");
  const { errorNotice } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const [dialog, setDialog] = useState<"add" | StaffListed | null>(null); // a staff: its role change
  const showError = useCallback((e: unknown) => setNotice(errorNotice(e)), [errorNotice]);
  const { staff, roles, isDeveloper, reload } = useStaffData(showError);
  const open = (next: "add" | StaffListed) => {
    setNotice(null);
    setDialog(next);
  };
  const done = async (text: string) => {
    setDialog(null);
    setNotice(ok(text));
    await reload();
  };
  const roleName = (s: Staff) => roles.find((r) => r.code === s.role)?.name ?? s.role;
  const form = { roles, notice, onError: showError, onClose: () => setDialog(null) };

  return (
    <Shell view="staff" title={t("title")} subtitle={t("subtitle")}>
      <Notice text={notice} />
      <StaffList
        staff={staff}
        isDeveloper={isDeveloper}
        reload={reload}
        onNotice={setNotice}
        onChangeRole={open}
        onAdd={() => open("add")}
      />
      {dialog === "add" && (
        <AddStaff {...form} onSaved={(s) => done(t("saved", { name: s.name, code: s.code }))} />
      )}
      {dialog !== null && dialog !== "add" && (
        <ChangeRole
          {...form}
          staff={dialog}
          onSaved={(s) => done(t("roleSaved", { name: s.name, role: roleName(s) }))}
        />
      )}
    </Shell>
  );
}
