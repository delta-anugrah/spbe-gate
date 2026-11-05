"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { CameraSwitch, FaceView } from "@/components/face-camera";
import { edge, type FaceCamera, type FaceDraft } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";

interface FaceStepProps {
  camera: FaceCamera | null;
  toggle: () => Promise<void>;
  lane: string | null;
  consent: boolean;
  setConsent: (consent: boolean) => void;
  draft: FaceDraft | null;
  setDraft: (draft: FaceDraft | null) => void;
  onNotice: (text: string | null) => void;
}

/** Five good photos taken by the edge, kept only as an embedding until the crew is saved. */
function useCapture({
  consent,
  setDraft,
  onNotice,
}: Pick<FaceStepProps, "consent" | "setDraft" | "onNotice">) {
  const t = useTranslations("register");
  const { errorText } = useReasonText();
  const [capturing, setCapturing] = useState(false);

  async function capture(lane: string) {
    setCapturing(true);
    onNotice(t("look"));
    try {
      setDraft(await edge.captureFace(lane, consent));
      onNotice(t("faceReady"));
    } catch (e) {
      onNotice(errorText(e));
    } finally {
      setCapturing(false);
    }
  }

  return { capturing, capture };
}

/** Step 1: the crew's consent (UU PDP), then the face. */
export function FaceStep(props: FaceStepProps) {
  const { camera, toggle, lane, consent, setConsent, draft, setDraft } = props;
  const t = useTranslations("register");
  const { capturing, capture } = useCapture(props);
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{t("faceStep")}</h2>
        <CameraSwitch camera={camera} onClick={() => void toggle()} disabled={capturing} />
      </div>
      <FaceView camera={camera}>
        {draft && (
          <span className="glass ok">{t("faceReadyChip", { count: draft.templates })}</span>
        )}
      </FaceView>
      <label className="check">
        <input
          type="checkbox"
          checked={consent}
          disabled={capturing || draft !== null}
          onChange={(e) => setConsent(e.target.checked)}
        />
        <span>{t("consent")}</span>
      </label>
      {draft ? (
        <button className="wide" onClick={() => setDraft(null)}>
          {t("retake")}
        </button>
      ) : (
        <button
          className="primary wide"
          onClick={() => lane && void capture(lane)}
          disabled={!consent || !lane || capturing}
        >
          {capturing ? t("capturing") : t("capture")}
        </button>
      )}
    </section>
  );
}
