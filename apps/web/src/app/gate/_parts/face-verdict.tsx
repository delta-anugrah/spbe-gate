"use client";

import { useTranslations } from "next-intl";

import type { Lane } from "@/lib/api";
import { failHint } from "@/lib/face-guide";
import { useReasonText } from "@/lib/reasons";

/** Over the face camera: what the crew must do, then the face check's result. */
export function FaceVerdict({ lane }: { lane: Lane }) {
  const t = useTranslations("gate");
  const { reason, cause } = useReasonText();
  if (lane.state === "FACE_CHECK") return <span className="glass">{t("matching")}</span>;
  const f = lane.face;
  if (!f) return <span className="glass">{t("lookAtCamera")}</span>;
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
