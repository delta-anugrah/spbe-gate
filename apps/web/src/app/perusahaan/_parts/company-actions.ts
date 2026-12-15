"use client";

import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { useModal } from "@/components/modal";
import { type Company, edge } from "@/lib/api";
import { useBusy } from "@/lib/use-busy";
import type { NoticeText } from "@/components/notice";

export const NAME_MIN = 3; // the edge's rule too (server/companies.ts)

export interface CompanyActions {
  busy: string | null;
  modal: ReactNode;
  rename: (c: Company) => Promise<void>;
  remove: (c: Company) => Promise<void>;
}

/** Rename a company, or delete one that nothing belongs to any more (the edge refuses it otherwise). */
export function useCompanyActions(
  reload: () => Promise<void>,
  onNotice: (text: NoticeText) => void,
): CompanyActions {
  const t = useTranslations("companies");
  const { confirm, prompt, modal } = useModal();
  const { busy, act } = useBusy(reload, onNotice);

  return {
    busy,
    modal,
    async rename(c) {
      const name = await prompt({
        title: t("renameTitle", { name: c.name }),
        input: { label: t("name"), placeholder: c.name, minLength: NAME_MIN },
        confirmLabel: t("saveName"),
      });
      if (name)
        await act(c.id, () => edge.renameCompany(c.id, name), t("renamed", { name: name.trim() }));
    },
    async remove(c) {
      const ok = await confirm({
        title: t("confirmRemove", { name: c.name }),
        message: t("removeHint"),
        confirmLabel: t("remove"),
        danger: true,
      });
      if (ok) await act(c.id, () => edge.deleteCompany(c.id), t("removed", { name: c.name }));
    },
  };
}
