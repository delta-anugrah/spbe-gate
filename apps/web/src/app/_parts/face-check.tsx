"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { CameraSwitch, FaceView, useFaceCamera } from "@/components/face-camera";
import { FaceTips } from "@/components/face-tips";
import { Notice, type NoticeText } from "@/components/notice";
import { edge, type VerifyResult } from "@/lib/api";
import { failHint } from "@/lib/face-guide";
import { showFaceScores } from "@/lib/gate-settings";
import { useReasonText } from "@/lib/reasons";
import { useMe } from "@/lib/use-switches";

const SCORE_DIGITS = 2;

const outcome = (r: VerifyResult | null) => r && (r.reason === "MATCH" ? "ok" : "bad");

/** Who the edge says the face is, over the camera: name and company, or why not. */
function Verdict({ result }: { result: VerifyResult }) {
  const t = useTranslations("check");
  const role = useTranslations("role");
  const { reason, cause } = useReasonText();
  const scoresShown = showFaceScores(useMe());
  const crew = result.reason === "MATCH" ? result.crew : null;
  const why = cause(failHint(result.hint, crew !== null));
  const scores = {
    score: result.score.toFixed(SCORE_DIGITS),
    live: result.live_score.toFixed(SCORE_DIGITS),
    frames: result.frames_used,
  };
  return (
    <div className={`verdict ${crew ? "ok" : "bad"}`} role="status">
      <strong>{crew ? t("match", { name: crew.name }) : reason(result.reason)}</strong>
      {crew && (
        <span>
          {t("crewLine", { code: crew.code, role: role(crew.role), company: crew.company_name })}
        </span>
      )}
      {why && <span>{why}</span>}
      {scoresShown && <span>{t("scores", scores)}</span>}
    </div>
  );
}

/** One check at a time: the edge says who looks at the lane's camera (1:N). */
function useCheck(onNotice: (text: NoticeText) => void) {
  const { errorNotice } = useReasonText();
  const [checking, setChecking] = useState(false);
  const [result, setResult] = useState<VerifyResult | null>(null);

  async function check(lane: string) {
    setChecking(true);
    setResult(null);
    onNotice(null);
    try {
      setResult(await edge.verify(lane));
    } catch (e) {
      onNotice(errorNotice(e));
    } finally {
      setChecking(false);
    }
  }

  return { checking, result, check, clear: () => setResult(null) };
}

/** AMT's tab Cek Wajah: a registered driver looks at the camera, the edge says who it is; a test of the face check. */
export function FaceCheck() {
  const t = useTranslations("check");
  const [notice, setNotice] = useState<NoticeText>(null);
  const { camera, toggle, flip } = useFaceCamera(setNotice);
  const { checking, result, check, clear } = useCheck(setNotice);

  return (
    <>
      <Notice text={notice} />
      <section className="panel">
        <div className="panel-head">
          <h2>{t("camera")}</h2>
          <CameraSwitch
            camera={camera}
            onFlip={flip}
            onClick={() => {
              clear();
              void toggle();
            }}
            disabled={checking}
          />
        </div>
        <FaceView camera={camera} big checking={checking} result={outcome(result)}>
          {result && <Verdict result={result} />}
        </FaceView>
        <button
          className="primary wide large"
          onClick={() => camera && void check(camera.lane)}
          disabled={!camera?.on || checking}
        >
          <ButtonIcon name="face" />
          {checking ? t("checking") : t("check")}
        </button>
        <FaceTips />
      </section>
    </>
  );
}
