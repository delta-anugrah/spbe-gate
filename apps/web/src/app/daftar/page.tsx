"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { useFaceCamera } from "@/components/face-camera";
import { Notice } from "@/components/notice";
import { Shell } from "@/components/shell";
import { ApiError, type Company, type Crew, edge, type FaceDraft } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";

import { CrewList } from "./_parts/crew-list";
import { CrewStep } from "./_parts/crew-step";
import { FaceStep } from "./_parts/face-step";

/** Daftar Face ID: the face first (with the crew's consent), then the crew's data. */
export default function RegisterPage() {
  const t = useTranslations("register");
  const { errorText } = useReasonText();
  const [notice, setNotice] = useState<string | null>(null);
  const { camera, toggle } = useFaceCamera(setNotice);
  const [crews, setCrews] = useState<Crew[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [consent, setConsent] = useState(false);
  const [draft, setDraft] = useState<FaceDraft | null>(null);
  const lane = camera?.on ? camera.lane : null; // taking a face needs the camera on

  const reloadCrews = useCallback(async () => setCrews(await edge.crews()), []);

  useEffect(() => {
    Promise.all([edge.companies(), edge.crews()])
      .then(([companyList, crewList]) => {
        setCompanies(companyList);
        setCrews(crewList);
      })
      .catch((e: unknown) => setNotice(errorText(e)));
  }, [errorText]);

  async function saved(crew: Crew) {
    setNotice(t("saved", { name: crew.name, code: crew.code, count: crew.templates }));
    setDraft(null);
    setConsent(false); // the next crew is asked again
    await reloadCrews();
  }

  function failed(e: unknown) {
    setNotice(errorText(e));
    if (e instanceof ApiError && e.reason === "FACE_DRAFT_GONE") setDraft(null);
  }

  return (
    <Shell view="register" title={t("title")} subtitle={t("subtitle")}>
      <Notice text={notice} />
      <div className="columns">
        <FaceStep
          camera={camera}
          toggle={toggle}
          lane={lane}
          consent={consent}
          setConsent={setConsent}
          draft={draft}
          setDraft={setDraft}
          onNotice={setNotice}
        />
        <CrewStep companies={companies} draft={draft} onSaved={saved} onError={failed} />
      </div>
      <CrewList crews={crews} lane={lane} reload={reloadCrews} onNotice={setNotice} />
    </Shell>
  );
}
