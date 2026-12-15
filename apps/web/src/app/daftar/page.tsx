"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { useFaceCamera } from "@/components/face-camera";
import { Notice, type NoticeText, ok } from "@/components/notice";
import { Shell } from "@/components/shell";
import { ApiError, type Company, type Crew, edge, type FaceDraft } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";

import { CrewList } from "./_parts/crew-list";
import { CrewStep } from "./_parts/crew-step";
import { FaceStep } from "./_parts/face-step";

/** The crews, and the companies a new crew can belong to; `onError` must be stable (it runs the load). The SIM is hidden (Abel 2026-12-15). */
function useCrewData(onError: (e: unknown) => void) {
  const [crews, setCrews] = useState<Crew[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);
  const reload = useCallback(async () => setCrews(await edge.crews()), []);

  useEffect(() => {
    Promise.all([edge.companies(), edge.crews()])
      .then(([companyList, crewList]) => {
        setCompanies(companyList);
        setCrews(crewList);
      })
      .catch(onError);
  }, [onError]);

  return { crews, companies, reload };
}

/** A new crew's steps: the consent and the face draft, reset once the crew is saved. */
function useRegistration(reload: () => Promise<void>, setNotice: (text: NoticeText) => void) {
  const t = useTranslations("register");
  const { errorText } = useReasonText();
  const [consent, setConsent] = useState(false);
  const [draft, setDraft] = useState<FaceDraft | null>(null);

  async function saved(crew: Crew) {
    setNotice(ok(t("saved", { name: crew.name, code: crew.code, count: crew.templates })));
    setDraft(null);
    setConsent(false); // the next crew is asked again
    await reload();
  }

  function failed(e: unknown) {
    setNotice(errorText(e));
    if (e instanceof ApiError && e.reason === "FACE_DRAFT_GONE") setDraft(null);
  }

  return { consent, setConsent, draft, setDraft, saved, failed };
}

/** Daftar Face ID Driver: the face first (with the crew's consent), then the crew's data. */
export default function RegisterPage() {
  const t = useTranslations("register");
  const { errorText } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const face = useFaceCamera(setNotice);
  const { camera } = face;
  const onError = useCallback((e: unknown) => setNotice(errorText(e)), [errorText]);
  const { crews, companies, reload } = useCrewData(onError);
  const r = useRegistration(reload, setNotice);
  const lane = camera?.on ? camera.lane : null; // taking a face needs the camera on

  return (
    <Shell view="register" title={t("title")} subtitle={t("subtitle")}>
      <Notice text={notice} />
      <div className="columns">
        <FaceStep
          {...face}
          lane={lane}
          consent={r.consent}
          setConsent={r.setConsent}
          draft={r.draft}
          setDraft={r.setDraft}
          onNotice={setNotice}
        />
        <CrewStep companies={companies} draft={r.draft} onSaved={r.saved} onError={r.failed} />
      </div>
      <CrewList crews={crews} lane={lane} reload={reload} onNotice={setNotice} />
    </Shell>
  );
}
