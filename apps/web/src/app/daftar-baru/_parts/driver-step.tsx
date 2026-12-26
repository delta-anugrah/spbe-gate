"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { useFaceCamera } from "@/components/face-camera";
import { TextInput } from "@/components/inputs";
import { Notice, type NoticeText, info } from "@/components/notice";
import { ApiError, type Company, type Crew, edge, type FaceDraft, type Role } from "@/lib/api";
import { useSubmit } from "@/lib/use-submit";
import { FaceStep } from "@/app/daftar/_parts/face-step";

import { PickList } from "./pick-list";
import { sameName } from "./same-name";

const NAME_MIN = 3; // as AMT's Daftar Wajah asks

interface NewDriverProps {
  company: Company;
  crews: Crew[];
  onSaved: (crew: Crew) => Promise<void>;
  onError: (e: unknown) => void;
}

interface NamePanelProps extends NewDriverProps {
  notice: NoticeText;
  draft: FaceDraft | null;
}

/** The driver's name, a warning when the company already has a driver of that name, and Simpan once the face is in. */
function NamePanel({ company, crews, onSaved, onError, notice, draft }: NamePanelProps) {
  const t = useTranslations("registerFlow");
  const [name, setName] = useState("");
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
        onValue={setName}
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

/** A new driver: consent and face first (kept on this PC only), then the name. */
function NewDriver(props: NewDriverProps) {
  const [notice, setNotice] = useState<NoticeText>(null);
  const face = useFaceCamera(setNotice);
  const [consent, setConsent] = useState(false);
  const [draft, setDraft] = useState<FaceDraft | null>(null);
  return (
    <div className="columns">
      <FaceStep
        {...face}
        lane={face.camera?.on ? face.camera.lane : null}
        consent={consent}
        setConsent={setConsent}
        draft={draft}
        setDraft={setDraft}
        onNotice={setNotice}
      />
      <NamePanel
        {...props}
        notice={notice}
        draft={draft}
        onError={(e) => {
          if (e instanceof ApiError && e.reason === "FACE_DRAFT_GONE") setDraft(null); // take the face again
          props.onError(e);
        }}
      />
    </div>
  );
}

interface DriverStepProps {
  company: Company;
  crews: Crew[];
  picked: Crew | null;
  onPick: (crew: Crew) => void;
  onSaved: (crew: Crew) => Promise<void>;
  onError: (e: unknown) => void;
}

/** Step 3: a driver of the company picked, or a new one with Face ID. */
export function DriverStep(props: DriverStepProps) {
  const t = useTranslations("registerFlow");
  const [adding, setAdding] = useState(false);
  const own = props.crews.filter((c) => c.company_code === props.company.code);
  if (adding)
    return (
      <>
        <NewDriver
          company={props.company}
          crews={props.crews}
          onSaved={async (crew) => {
            setAdding(false);
            await props.onSaved(crew);
          }}
          onError={props.onError}
        />
        <button type="button" className="wide" onClick={() => setAdding(false)}>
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
      onAdd={() => setAdding(true)}
      addLabel={t("addDriver")}
    />
  );
}
