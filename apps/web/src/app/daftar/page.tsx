"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { useFaceCamera } from "@/components/face-camera";
import { Notice } from "@/components/notice";
import { Shell } from "@/components/shell";
import {
  ApiError,
  type Company,
  type Crew,
  type CrewLicense,
  edge,
  type FaceDraft,
} from "@/lib/api";
import { useReasonText } from "@/lib/reasons";

import { CrewList } from "./_parts/crew-list";
import { CrewStep } from "./_parts/crew-step";
import { EditLicense } from "./_parts/edit-license";
import { FaceStep } from "./_parts/face-step";

/** The crews with their SIM, and the companies a new crew can belong to; `onError` must be stable (it runs the load). */
function useCrewData(onError: (e: unknown) => void) {
  const [crews, setCrews] = useState<Crew[]>([]);
  const [licenses, setLicenses] = useState<CrewLicense[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);
  const reload = useCallback(async () => {
    const [crewList, licenseList] = await Promise.all([edge.crews(), edge.crewLicenses()]);
    setCrews(crewList);
    setLicenses(licenseList);
  }, []);

  useEffect(() => {
    Promise.all([edge.companies(), edge.crews(), edge.crewLicenses()])
      .then(([companyList, crewList, licenseList]) => {
        setCompanies(companyList);
        setCrews(crewList);
        setLicenses(licenseList);
      })
      .catch(onError);
  }, [onError]);

  return { crews, licenses, companies, reload };
}

/** A new crew's steps: the consent and the face draft, reset once the crew is saved. */
function useRegistration(reload: () => Promise<void>, setNotice: (text: string) => void) {
  const t = useTranslations("register");
  const { errorText } = useReasonText();
  const [consent, setConsent] = useState(false);
  const [draft, setDraft] = useState<FaceDraft | null>(null);

  async function saved(crew: Crew) {
    setNotice(t("saved", { name: crew.name, code: crew.code, count: crew.templates }));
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

/** The crew whose SIM is being edited, and its save. */
function useLicenseEdit(reload: () => Promise<void>, setNotice: (text: string) => void) {
  const t = useTranslations("register");
  const [editing, setEditing] = useState<Crew | null>(null);

  async function licenseSaved(crew: Crew) {
    setEditing(null);
    setNotice(t("licenseSaved", { name: crew.name }));
    await reload();
  }

  return { editing, setEditing, licenseSaved };
}

/** Daftar Face ID Driver: the face first (with the crew's consent), then the crew's data. */
export default function RegisterPage() {
  const t = useTranslations("register");
  const { errorText } = useReasonText();
  const [notice, setNotice] = useState<string | null>(null);
  const { camera, toggle } = useFaceCamera(setNotice);
  const onError = useCallback((e: unknown) => setNotice(errorText(e)), [errorText]);
  const { crews, licenses, companies, reload } = useCrewData(onError);
  const r = useRegistration(reload, setNotice);
  const { editing, setEditing, licenseSaved } = useLicenseEdit(reload, setNotice);
  const lane = camera?.on ? camera.lane : null; // taking a face needs the camera on

  return (
    <Shell view="register" title={t("title")} subtitle={t("subtitle")}>
      <Notice text={notice} />
      <div className="columns">
        <FaceStep
          camera={camera}
          toggle={toggle}
          lane={lane}
          consent={r.consent}
          setConsent={r.setConsent}
          draft={r.draft}
          setDraft={r.setDraft}
          onNotice={setNotice}
        />
        <CrewStep companies={companies} draft={r.draft} onSaved={r.saved} onError={r.failed} />
      </div>
      <CrewList
        crews={crews}
        licenses={licenses}
        lane={lane}
        reload={reload}
        onNotice={setNotice}
        onEditLicense={(crew) => {
          setNotice(null); // from here the notice is the modal's own: why its save failed
          setEditing(crew);
        }}
      />
      {editing && (
        <EditLicense
          crew={editing}
          license={licenses.find((l) => l.id === editing.id)}
          notice={notice}
          onSaved={licenseSaved}
          onCancel={() => setEditing(null)}
          onError={onError}
        />
      )}
    </Shell>
  );
}
