"use client";

import { useTranslations } from "next-intl";

import { useModal } from "@/components/modal";
import type { NoticeText } from "@/components/notice";
import { deletes } from "@/lib/deletes";
import type { LogAttempt, LogVisit } from "@/lib/logbook";
import { useBusy } from "@/lib/use-busy";
import { useMe } from "@/lib/use-switches";

/** Hapus on a visit or a pass, after the app's confirmation; no handlers for anyone but a Developer (the server refuses them too). */
export function useLogDelete(reload: () => void, onNotice: (text: NoticeText) => void) {
  const t = useTranslations("logbook");
  const developer = useMe()?.role === "DEVELOPER";
  const { confirm, modal } = useModal();
  const { act } = useBusy(() => Promise.resolve(reload()), onNotice);

  async function remove(id: string, plate: string | null, run: () => Promise<void>) {
    const what = { plate: plate ?? t("unknownVehicle") };
    const yes = await confirm({
      title: t("confirmRemove", what),
      message: t("removeHint"),
      confirmLabel: t("remove"),
      danger: true,
    });
    if (yes) await act(id, run, t("removed", what));
  }

  const visit = (v: LogVisit) => void remove(v.id, v.plate, () => deletes.visit(v.id));
  const pass = (a: LogAttempt) => void remove(a.id, a.plate, () => deletes.pass(a.id));
  return developer ? { modal, visit, pass } : { modal };
}
