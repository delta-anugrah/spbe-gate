"use client";

import { useTranslations } from "next-intl";

import type { Lane } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";

const SCORE_DIGITS = 2;

/** Over the face camera: what the crew must do, then the face check's result. */
export function FaceVerdict({ lane }: { lane: Lane }) {
  const t = useTranslations("gate");
  const { reason } = useReasonText();
  if (lane.state === "FACE_CHECK") return <span className="glass">{t("matching")}</span>;
  const f = lane.face;
  if (!f) return <span className="glass">{t("lookAtCamera")}</span>;
  const crew = lane.crew;
  return (
    <div className={`verdict ${crew ? "ok" : "bad"}`} role="status">
      <strong>{crew ? t("match", { name: crew.name }) : reason(f.reason)}</strong>
      {crew && <span>{crew.code}</span>}
      {f.reason !== "NO_CANDIDATES" && (
        <span>
          {t("faceScores", {
            score: f.score.toFixed(SCORE_DIGITS),
            live: f.live.toFixed(SCORE_DIGITS),
          })}
        </span>
      )}
    </div>
  );
}
