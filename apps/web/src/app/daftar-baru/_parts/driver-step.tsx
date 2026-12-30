"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { useFaceCamera } from "@/components/face-camera";
import { TextInput } from "@/components/inputs";
import { Notice, type NoticeText, info } from "@/components/notice";
import { ApiError, type Company, type Crew, edge, type FaceDraft, type Role } from "@/lib/api";
import { browserClock } from "@/lib/clock";
import { useSubmit } from "@/lib/use-submit";
import { FaceStep } from "@/app/daftar/_parts/face-step";

import { PickList } from "./pick-list";
import { sameName } from "./same-name";
import { type DriverDraft, NO_DRIVER } from "./saved-flow";

const NAME_MIN = 3; // as AMT's Daftar Wajah asks

interface NewDriverProps {
  driver: DriverDraft; // what was filled in, kept by the page
  setDriver: (change: Partial<DriverDraft>) => void;
  company: Company;
  crews: Crew[];
  onSaved: (crew: Crew) => Promise<void>;
  onError: (e: unknown) => void;
}

interface NamePanelProps extends NewDriverProps {
  notice: NoticeText;
}

/** The driver's name, a warning when the company already has a driver of that name, and Simpan once the face is in. */
function NamePanel(props: NamePanelProps) {
  const { company, crews, driver, setDriver, onSaved, onError, notice } = props;
  const { name, face: draft } = driver;
  const t = useTranslations("registerFlow");
  const { saving, submit } = useSubmit(onError);
  const twin = sameName(crews, company.code, name)[0];
  const save = (token: string) =>
    submit(async () => {
      const role: Role = company.kind === "TRANSPORTER" ? "AMT" : "DRIVER";
      const body = { name, role, company_code: company.code, consent: true, face_token: token };
      await onSaved(await edge.createCrew(body));
    });
  const ready = draft !== null && !saving && name.trim().length >= NAME_MIN;
  return (
    <section className="panel flow-name">
      <Notice text={notice} />
      <TextInput
        name="name"
        placeholder={t("driverName")}
        aria-label={t("driverName")}
        value={name}
        onValue={(typed) => setDriver({ name: typed })}
        minLength={NAME_MIN}
        required
      />
      {twin && <Notice text={info(t("sameName", { name: twin.name, code: twin.code }))} />}
      {!draft && <p className="hint">{t("faceFirst")}</p>}
      <button
        type="button"
        className="primary"
        disabled={!ready}
        onClick={() => draft && void save(draft.token)}
      >
        <ButtonIcon name="check" />
        {saving ? t("saving") : t("saveDriver")}
      </button>
    </section>
  );
}

/** A new driver: consent and face first (the face stays on this PC, a failed scan's photo also goes to the cloud), then the name. */
function NewDriver(props: NewDriverProps) {
  const [notice, setNotice] = useState<NoticeText>(null);
  const face = useFaceCamera(setNotice);
  const { driver, setDriver } = props;
  const setDraft = (taken: FaceDraft | null) =>
    setDriver({ face: taken, faceAt: browserClock.now().getTime() });
  return (
    <div className="columns">
      <FaceStep
        {...face}
        lane={face.camera?.on ? face.camera.lane : null}
        consent={driver.consent}
        setConsent={(consent) => setDriver({ consent })}
        draft={driver.face}
        setDraft={setDraft}
        onNotice={setNotice}
      />
      <NamePanel
        {...props}
        notice={notice}
        onError={(e) => {
          if (e instanceof ApiError && e.reason === "FACE_DRAFT_GONE") setDraft(null); // take the face again
          props.onError(e);
        }}
      />
    </div>
  );
}

interface DriverStepProps extends NewDriverProps {
  picked: Crew | null;
  onPick: (crew: Crew) => void;
}

/** Step 3: a driver of the company picked, or a new one with Face ID. */
export function DriverStep(props: DriverStepProps) {
  const t = useTranslations("registerFlow");
  const own = props.crews.filter((c) => c.company_code === props.company.code);
  if (props.driver.adding)
    return (
      <>
        <NewDriver
          {...props}
          onSaved={async (crew) => {
            props.setDriver(NO_DRIVER);
            await props.onSaved(crew);
          }}
        />
        <button type="button" className="wide" onClick={() => props.setDriver(NO_DRIVER)}>
          <ButtonIcon name="back" />
          {t("backToList")}
        </button>
      </>
    );
  return (
    <PickList
      items={own.map((c) => ({ id: c.id, title: c.name, detail: c.code }))}
      picked={props.picked?.id ?? null}
      onPick={(id) => {
        const crew = own.find((c) => c.id === id);
        if (crew) props.onPick(crew);
      }}
      onAdd={() => props.setDriver({ adding: true })}
      addLabel={t("addDriver")}
    />
  );
}
