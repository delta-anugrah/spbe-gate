"use client";

import { useTranslations } from "next-intl";
import { useEffect, useId, useState } from "react";

import { Dialog } from "@/components/dialog";
import { EvidencePhoto, lanePhotoUrl } from "@/components/evidence-photo";
import { edge } from "@/lib/api";
import { SECONDS } from "@/lib/format";
import type { LogStep } from "@/lib/logbook";
import { useReasonText } from "@/lib/reasons";

import { useStepText } from "./step-text";
import type { NoticeText } from "@/components/notice";

/** One pass to show: its heading (Masuk IN-1) and its attempt. */
export type Pass = { label: string; attempt: string; lane: string | null };

/** What the dialog shows: the vehicle, and its passes in order. */
export type Shown = { title: string; passes: Pass[] };

function Steps({ steps }: { steps: LogStep[] }) {
  const t = useTranslations("logbook");
  const stepText = useStepText();
  if (steps.length === 0) return <p className="muted">{t("noSteps")}</p>;
  return (
    <ol className="log-steps">
      {steps.map((s, k) => (
        <li key={k}>
          <span className="muted">{SECONDS.format(new Date(s.ts))}</span> {stepText(s)}
        </li>
      ))}
    </ol>
  );
}

/** The pass's evidence photos, plate and face, as the edge kept them (none after evidence.retention_days). */
function PassPhotos({ lane, attempt }: { lane: string; attempt: string }) {
  const t = useTranslations("logbook");
  return (
    <div className="evidence-photos">
      <EvidencePhoto src={lanePhotoUrl(lane, attempt, "plate")} caption={t("photoPlate")} />
      <EvidencePhoto src={lanePhotoUrl(lane, attempt, "face")} caption={t("photoFace")} />
    </div>
  );
}

/** The steps of a visit's passes (in, then out) or of one pass, as the edge recorded them (gate_events). */
export function StepsDialog({
  shown: { title, passes },
  onNotice,
  onClose,
}: {
  shown: Shown;
  onNotice: (text: NoticeText) => void;
  onClose: () => void;
}) {
  const t = useTranslations("logbook");
  const { errorText } = useReasonText();
  const titleId = useId();
  const [steps, setSteps] = useState<LogStep[][] | null>(null);

  useEffect(() => {
    let active = true;
    Promise.all(passes.map((p) => edge.logbookSteps(p.attempt)))
      .then((all) => active && setSteps(all))
      .catch((e: unknown) => {
        if (!active) return;
        onNotice(errorText(e));
        onClose();
      });
    return () => {
      active = false;
    };
  }, [passes, onNotice, onClose, errorText]);

  return (
    <Dialog titleId={titleId} onClose={onClose}>
      <div className="modal-body">
        <h2 id={titleId}>{title}</h2>
        {steps &&
          passes.map((p, k) => (
            <section key={p.attempt}>
              <h3>{p.label}</h3>
              {p.lane && <PassPhotos lane={p.lane} attempt={p.attempt} />}
              <Steps steps={steps[k] ?? []} />
            </section>
          ))}
        <div className="modal-actions">
          <button type="button" onClick={onClose}>
            {t("close")}
          </button>
        </div>
      </div>
    </Dialog>
  );
}
