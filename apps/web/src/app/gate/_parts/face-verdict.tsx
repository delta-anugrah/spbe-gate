"use client";

import { useTranslations } from "next-intl";

import type { Lane } from "@/lib/api";
import { failHint } from "@/lib/face-guide";
import { useReasonText } from "@/lib/reasons";

/** Over the face camera: what the crew must do while the check has no result yet. */
export function FaceVerdict({ lane }: { lane: Lane }) {
  const t = useTranslations("gate");
  if (lane.state === "FACE_CHECK") return <span className="glass">{t("matching")}</span>;
  if (!lane.face) return <span className="glass">{t("lookAtCamera")}</span>;
  return null;
}

/** Under the face camera, not over it (a small tile was covered, Abel 2026-12-23): the face check's result. */
export function FaceResult({ lane }: { lane: Lane }) {
  const t = useTranslations("gate");
  const { reason, cause } = useReasonText();
  const f = lane.face;
  if (lane.state === "FACE_CHECK" || !f) return null;
  const crew = lane.crew;
  const why = cause(failHint(f.hint, crew !== null));
  return (
    <div className={`verdict ${crew ? "ok" : "bad"}`} role="status">
      <strong>{crew ? t("match", { name: crew.name }) : reason(f.reason)}</strong>
      {crew && <span>{crew.code}</span>}
      {why && <span>{why}</span>}
    </div>
  );
}
