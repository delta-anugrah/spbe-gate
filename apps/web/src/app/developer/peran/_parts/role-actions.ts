"use client";

import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { useModal } from "@/components/modal";
import { edge, type RoleRow } from "@/lib/api";
import { useBusy } from "@/lib/use-busy";
import type { NoticeText } from "@/components/notice";

export const NAME_MIN = 3; // the server's rule too (server/roles.ts)

export interface RoleActions {
  busy: string | null;
  modal: ReactNode;
  rename: (r: RoleRow) => Promise<void>;
  remove: (r: RoleRow) => Promise<void>;
}

/** Rename a role, or delete a made one no account holds (the server refuses it otherwise and says why). */
export function useRoleActions(
  reload: () => Promise<void>,
  onNotice: (text: NoticeText) => void,
): RoleActions {
  const t = useTranslations("rolesPage");
  const { confirm, prompt, modal } = useModal();
  const { busy, act } = useBusy(reload, onNotice);

  return {
    busy,
    modal,
    async rename(r) {
      const name = await prompt({
        title: t("renameTitle", { name: r.name }),
        input: { label: t("name"), placeholder: r.name, minLength: NAME_MIN },
        confirmLabel: t("saveName"),
      });
      if (name)
        await act(r.code, () => edge.renameRole(r.code, name), t("renamed", { name: name.trim() }));
    },
    async remove(r) {
      const ok = await confirm({
        title: t("confirmRemove", { name: r.name }),
        message: t("removeHint"),
        confirmLabel: t("remove"),
        danger: true,
      });
      if (ok) await act(r.code, () => edge.deleteRole(r.code), t("removed", { name: r.name }));
    },
  };
}
