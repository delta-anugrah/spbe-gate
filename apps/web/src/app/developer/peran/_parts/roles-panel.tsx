"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { Notice, type NoticeText, ok } from "@/components/notice";
import { edge, type RoleInfo, type RoleRow } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";

import { AddRole } from "./add-role";
import { RoleList } from "./role-list";

/** Peran & Akses's tab Peran (Developer only): the roles accounts can hold, and the prefix of their staff codes. */
export function RolesPanel() {
  const t = useTranslations("rolesPage");
  const { errorNotice } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const [adding, setAdding] = useState(false);
  const [roles, setRoles] = useState<RoleRow[]>([]);

  const reload = useCallback(async () => setRoles(await edge.roles()), []);

  useEffect(() => {
    edge
      .roles()
      .then(setRoles)
      .catch((e: unknown) => setNotice(errorNotice(e)));
  }, [errorNotice]);

  async function saved(r: RoleInfo) {
    setAdding(false);
    setNotice(ok(t("saved", { name: r.name })));
    await reload();
  }

  return (
    <>
      <Notice text={notice} />
      <p className="muted">{t("subtitle")}</p>
      <RoleList
        roles={roles}
        reload={reload}
        onNotice={setNotice}
        onAdd={() => {
          setNotice(null);
          setAdding(true);
        }}
      />
      {adding && (
        <AddRole
          roles={roles}
          notice={notice}
          onSaved={saved}
          onError={(e) => setNotice(errorNotice(e))}
          onClose={() => setAdding(false)}
        />
      )}
    </>
  );
}
