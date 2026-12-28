"use client";

import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { useModal } from "@/components/modal";
import { type Crew, edge } from "@/lib/api";
import { useBusy } from "@/lib/use-busy";
import type { NoticeText } from "@/components/notice";

export interface CrewActions {
  busy: string | null;
  modal: ReactNode;
  enroll: (crew: Crew, lane: string) => Promise<void>;
  removeFace: (crew: Crew) => Promise<void>;
  toggleConsent: (crew: Crew) => Promise<void>;
  removeCrew: (crew: Crew) => Promise<void>;
}

/** Two crews of different companies can share a name, so every message names the company too. */
const named = (crew: Crew) => ({
  name: crew.name,
  code: crew.code,
  company: crew.company_name,
});

/** What can be done to a registered crew, each confirmed in the app's modal when it deletes something. */
export function useCrewActions(
  reload: () => Promise<void>,
  onNotice: (text: NoticeText) => void,
): CrewActions {
  const t = useTranslations("register");
  const { confirm, modal } = useModal();
  const { busy, act } = useBusy(reload, onNotice);
  const ask = (title: string, confirmLabel: string, message?: string) =>
    confirm({ title, message, confirmLabel, danger: true });

  return {
    busy,
    modal,
    enroll: (crew, lane) =>
      act(
        crew.id,
        () => edge.enroll(crew.id, lane),
        t("enrolled", named(crew)),
        t("enrollLook", named(crew)),
      ),
    async removeFace(crew) {
      if (!(await ask(t("confirmRemoveFace", named(crew)), t("removeFace")))) return;
      await act(crew.id, () => edge.deleteFace(crew.id), t("faceRemoved", named(crew)));
    },
    async toggleConsent(crew) {
      const alsoFace = crew.templates > 0 ? t("revokeAlsoFace") : undefined;
      // giving consent needs no confirmation; revoking deletes the face
      if (crew.consent && !(await ask(t("confirmRevoke", named(crew)), t("revoke"), alsoFace)))
        return;
      const done = crew.consent ? t("revoked", named(crew)) : t("granted", named(crew));
      await act(crew.id, () => edge.setConsent(crew.id, !crew.consent), done);
    },
    async removeCrew(crew) {
      if (
        !(await ask(t("confirmRemoveCrew", named(crew)), t("removeCrew"), t("removeCrewAlsoFace")))
      )
        return;
      await act(crew.id, () => edge.deleteCrew(crew.id), t("crewRemoved", named(crew)));
    },
  };
}
