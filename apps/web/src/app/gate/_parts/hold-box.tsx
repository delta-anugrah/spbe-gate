"use client";

import { useTranslations } from "next-intl";

import { useModal } from "@/components/modal";
import { edge, type Lane } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";

import type { Run } from "./run";
import { FACE_HOLDS, VISIT_HOLDS } from "./steps";

const REASON_MIN = 10;

interface HoldProps {
  lane: Lane;
  hold: string;
  laneId: string;
  run: Run;
}

/** The ways out of a HOLD besides allow and reject: check the face, the visit or the count again, or go record what is missing. */
function SecondChances({ hold, laneId, run }: Omit<HoldProps, "lane">) {
  const t = useTranslations("gate");
  return (
    <>
      {FACE_HOLDS.includes(hold) && (
        <button onClick={() => void run(() => edge.laneRetryFace(laneId))}>{t("retryFace")}</button>
      )}
      {VISIT_HOLDS.includes(hold) && (
        <button onClick={() => void run(() => edge.laneRecheck(laneId))}>{t("recheck")}</button>
      )}
      {hold === "QTY_MISMATCH" && (
        <button onClick={() => void run(() => edge.laneRecheck(laneId))}>{t("recount")}</button>
      )}
      {(hold === "UNLOADING_INCOMPLETE" || hold === "QC_MISSING") && (
        <a className="button" href="/proses">
          {t("openProcess")}
        </a>
      )}
    </>
  );
}

/** A HOLD: the problem in words and the gate keeper's answer, allow or reject with a reason for the logbook. */
export function HoldBox({ lane, hold, laneId, run }: HoldProps) {
  const t = useTranslations("gate");
  const { hold: holdText } = useReasonText();
  const { prompt, modal } = useModal();

  async function decide(action: "allow" | "reject") {
    const reason = await prompt({
      title: action === "allow" ? t("allowTitle") : t("rejectTitle"),
      message: t("decideMessage", { hold: holdText(hold) }),
      input: { label: t("reason"), placeholder: t("reasonPlaceholder"), minLength: REASON_MIN },
      confirmLabel: action === "allow" ? t("allow") : t("reject"),
      danger: action === "reject",
    });
    if (reason) await run(() => edge.laneOverride(laneId, action, reason));
  }

  return (
    <div className="hold">
      <strong>{holdText(hold)}</strong>
      <div className="acts">
        {lane.can_allow && (
          <button className="primary" onClick={() => void decide("allow")}>
            {t("allow")}
          </button>
        )}
        <SecondChances hold={hold} laneId={laneId} run={run} />
        <button className="danger" onClick={() => void decide("reject")}>
          {t("reject")}
        </button>
      </div>
      {modal}
    </div>
  );
}
