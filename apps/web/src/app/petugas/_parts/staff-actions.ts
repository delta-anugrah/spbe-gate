"use client";

import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { useModal } from "@/components/modal";
import { edge, type Staff } from "@/lib/api";
import { useBusy } from "@/lib/use-busy";
import type { NoticeText } from "@/components/notice";

export const PIN_MIN = 4; // the edge's rule too (server/sign-in.ts)
export const DEVELOPER = "DEVELOPER"; // the role whose rights live in code (server/permissions.ts)

export interface StaffActions {
  busy: string | null;
  modal: ReactNode;
  changePin: (s: Staff) => Promise<void>;
  deactivate: (s: Staff) => Promise<void>;
}

/** Give a staff a new PIN, or switch it off (it can no longer sign in, at once). */
export function useStaffActions(
  reload: () => Promise<void>,
  onNotice: (text: NoticeText) => void,
): StaffActions {
  const t = useTranslations("staffPage");
  const { confirm, prompt, modal } = useModal();
  const { busy, act } = useBusy(reload, onNotice);

  return {
    busy,
    modal,
    async changePin(s) {
      const pin = await prompt({
        title: t("pinTitle", { name: s.name }),
        input: { label: t("pin"), minLength: PIN_MIN, secret: true },
        confirmLabel: t("savePin"),
      });
      if (pin) await act(s.id, () => edge.setStaffPin(s.id, pin), t("pinSaved", { name: s.name }));
    },
    async deactivate(s) {
      const ok = await confirm({
        title: t("confirmDeactivate", { name: s.name, code: s.code }),
        message: t("deactivateHint"),
        confirmLabel: t("deactivate"),
        danger: true,
      });
      if (ok) await act(s.id, () => edge.deactivateStaff(s.id), t("deactivated", { name: s.name }));
    },
  };
}
