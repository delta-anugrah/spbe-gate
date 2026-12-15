"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { Notice, type NoticeText, ok } from "@/components/notice";
import { Shell } from "@/components/shell";
import { edge, type RoleInfo, type RoleRow } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";

import { AddRole } from "./_parts/add-role";
import { RoleList } from "./_parts/role-list";

/** Peran (Developer only): the roles accounts can hold, and the prefix of their staff codes. */
export default function RolesPage() {
  const t = useTranslations("rolesPage");
  const { errorText } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const [adding, setAdding] = useState(false);
  const [roles, setRoles] = useState<RoleRow[]>([]);

  const reload = useCallback(async () => setRoles(await edge.roles()), []);

  useEffect(() => {
    edge
      .roles()
      .then(setRoles)
      .catch((e: unknown) => setNotice(errorText(e)));
  }, [errorText]);

  async function saved(r: RoleInfo) {
    setAdding(false);
    setNotice(ok(t("saved", { name: r.name })));
    await reload();
  }

  return (
    <Shell view="devRoles" title={t("title")} subtitle={t("subtitle")}>
      <Notice text={notice} />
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
          onError={(e) => setNotice(errorText(e))}
          onClose={() => setAdding(false)}
        />
      )}
    </Shell>
  );
}
