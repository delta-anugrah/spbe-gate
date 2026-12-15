"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { CameraSwitch, FaceView, useFaceCamera } from "@/components/face-camera";
import { Notice, type NoticeText } from "@/components/notice";
import { Shell } from "@/components/shell";
import { edge, type VerifyResult } from "@/lib/api";
import { showFaceScores } from "@/lib/gate-settings";
import { useReasonText } from "@/lib/reasons";
import { useMe } from "@/lib/use-switches";

const SCORE_DIGITS = 2;

const outcome = (r: VerifyResult | null) => r && (r.reason === "MATCH" ? "ok" : "bad");

/** Who the edge says the face is, over the camera: name and company, or why not. */
function Verdict({ result }: { result: VerifyResult }) {
  const t = useTranslations("check");
  const role = useTranslations("role");
  const { reason } = useReasonText();
  const scoresShown = showFaceScores(useMe());
  const crew = result.reason === "MATCH" ? result.crew : null;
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
      {scoresShown && <span>{t("scores", scores)}</span>}
    </div>
  );
}

/** Uji Face ID: a registered driver looks at the camera, the edge says who it is (1:N); a test of the face check. */
export default function CheckPage() {
  const t = useTranslations("check");
  const { errorText } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const { camera, toggle, flip } = useFaceCamera(setNotice);
  const [checking, setChecking] = useState(false);
  const [result, setResult] = useState<VerifyResult | null>(null);

  async function check(lane: string) {
    setChecking(true);
    setResult(null);
    setNotice(null);
    try {
      setResult(await edge.verify(lane));
    } catch (e) {
      setNotice(errorText(e));
    } finally {
      setChecking(false);
    }
  }

  return (
    <Shell view="check" title={t("title")} subtitle={t("subtitle")}>
      <Notice text={notice} />
      <section className="panel">
        <div className="panel-head">
          <h2>{t("camera")}</h2>
          <CameraSwitch
            camera={camera}
            onFlip={flip}
            onClick={() => {
              setResult(null);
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
          {checking ? t("checking") : t("check")}
        </button>
      </section>
    </Shell>
  );
}
