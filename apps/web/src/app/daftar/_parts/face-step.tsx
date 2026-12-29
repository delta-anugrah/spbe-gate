"use client";

import { useTranslations } from "next-intl";
import { useEffect, useMemo, useRef, useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { CameraSwitch } from "@/components/face-camera";
import { edge, type FaceCamera, type FaceDraft } from "@/lib/api";
import { type CaptureProgress, captureProgress } from "@/lib/face-guide";
import { useReasonText } from "@/lib/reasons";
import { usePoll } from "@/lib/use-poll";

import { FaceGuide } from "./face-guide";
import { type NoticeText, info, ok } from "@/components/notice";

const IDLE_POLL_MS = 1000; // a capture started from the crew list shows here too
const CAPTURE_POLL_MS = 250;

interface FaceStepProps {
  camera: FaceCamera | null;
  toggle: () => Promise<void>;
  flip: () => void; // the tablet's own camera: front or back
  lane: string | null;
  consent: boolean;
  setConsent: (consent: boolean) => void;
  draft: FaceDraft | null;
  setDraft: (draft: FaceDraft | null) => void;
  onNotice: (text: NoticeText) => void;
}

/** The face taken by the edge (photos looking straight at the camera), kept only as an embedding until the crew is saved. */
function useCapture({
  consent,
  setDraft,
  onNotice,
}: Pick<FaceStepProps, "consent" | "setDraft" | "onNotice">) {
  const t = useTranslations("register");
  const { errorNotice } = useReasonText();
  const [capturing, setCapturing] = useState(false);

  async function capture(lane: string) {
    setCapturing(true);
    onNotice(info(t("look")));
    try {
      setDraft(await edge.captureFace(lane, consent));
      onNotice(ok(t("faceReady")));
    } catch (e) {
      onNotice(errorNotice(e));
    } finally {
      setCapturing(false);
    }
  }

  return { capturing, capture };
}

/** The guided capture running on the lane, as the edge reports it; polled faster while one runs. */
function useCaptureProgress(lane: string | null, capturing: boolean): CaptureProgress | null {
  const [running, setRunning] = useState(false);
  const load = useMemo(
    () =>
      lane
        ? async () => {
            const progress = await captureProgress(lane);
            setRunning(progress !== null);
            return progress;
          }
        : null,
    [lane],
  );
  return usePoll(load, capturing || running ? CAPTURE_POLL_MS : IDLE_POLL_MS)[0];
}

/** Step 1: the crew's consent (UU PDP), then the face, guided like a phone's face ID. */
export function FaceStep(props: FaceStepProps) {
  const { camera, toggle, flip, lane, consent, setConsent, draft, setDraft } = props;
  const t = useTranslations("register");
  const { capturing, capture } = useCapture(props);
  const progress = useCaptureProgress(lane, capturing);
  const active = progress !== null;
  const busy = capturing || active;
  const ref = useRef<HTMLElement>(null);
  // a capture started from the crew list further down: the guide and the line above it naming the AMT must show
  useEffect(() => {
    if (active) ref.current?.scrollIntoView({ block: "start" });
  }, [active]);
  return (
    <section className="panel face-step" ref={ref}>
      <div className="panel-head">
        <h2>{t("faceStep")}</h2>
        <CameraSwitch camera={camera} onClick={() => void toggle()} onFlip={flip} disabled={busy} />
      </div>
      <FaceGuide
        camera={camera}
        progress={progress}
        ready={draft?.templates ?? null}
        scanning={busy}
      />
      <label className="check">
        <input
          type="checkbox"
          checked={consent}
          disabled={busy || draft !== null}
          onChange={(e) => setConsent(e.target.checked)}
        />
        <span>{t("consent")}</span>
      </label>
      {draft ? (
        <button className="wide" onClick={() => setDraft(null)} disabled={busy}>
          <ButtonIcon name="refresh" />
          {t("retake")}
        </button>
      ) : (
        <button
          className="primary wide"
          onClick={() => lane && void capture(lane)}
          disabled={!consent || !lane || busy}
        >
          <ButtonIcon name="face" />
          {busy ? t("capturing") : t("capture")}
        </button>
      )}
    </section>
  );
}
