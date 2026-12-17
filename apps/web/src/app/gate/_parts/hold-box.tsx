"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { useModal } from "@/components/modal";
import { edge, type Lane } from "@/lib/api";
import { REASON_MIN } from "@/lib/reason-min";
import { useReasonText } from "@/lib/reasons";
import { sop } from "@/lib/sop";

import type { Run } from "./run";
import { ActorDialog } from "./sop-card";
import { canRetryFace, VISIT_HOLDS } from "./steps";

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
      {canRetryFace(hold) && (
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
  const [manager, setManager] = useState<{ action: "allow" | "reject"; reason: string } | null>(
    null,
  );

  async function decide(action: "allow" | "reject") {
    const reason = await prompt({
      title: action === "allow" ? t("allowTitle") : t("rejectTitle"),
      message: t("decideMessage", { hold: holdText(hold) }),
      input: { label: t("reason"), placeholder: t("reasonPlaceholder"), minLength: REASON_MIN },
      confirmLabel: action === "allow" ? t("allow") : t("reject"),
      danger: action === "reject",
    });
    if (!reason) return;
    // SOP-OPS-002: the gate keeper reports, the Manager SPBE decides with its own code and PIN
    if (lane.manager_hold) setManager({ action, reason });
    else await run(() => edge.laneOverride(laneId, action, reason));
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
      {manager && (
        <ActorDialog
          role="SITE_SUPERVISOR"
          title={manager.action === "allow" ? t("allowTitle") : t("rejectTitle")}
          message={t("managerMessage")}
          confirmLabel={manager.action === "allow" ? t("allow") : t("reject")}
          onSubmit={(actor) => run(() => sop.decide(laneId, { ...actor, ...manager }))}
          onClose={() => setManager(null)}
        />
      )}
    </div>
  );
}
