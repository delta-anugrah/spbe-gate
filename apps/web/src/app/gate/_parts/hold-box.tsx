"use client";

import { useTranslations } from "next-intl";
import { ButtonIcon } from "@/components/button-icon";
import { useModal } from "@/components/modal";
import { edge, type Lane } from "@/lib/api";
import { REASON_MIN } from "@/lib/reason-min";
import { useReasonText } from "@/lib/reasons";

import type { Run } from "./run";
import { holdHint, VISIT_HOLDS } from "./steps";
import { TagChoices } from "./tag-notices";

interface HoldProps {
  lane: Lane;
  hold: string;
  laneId: string;
  run: Run;
}

/** The ways out of a HOLD besides allow and reject: check the visit or the count again, or go record what is missing ("Scan ulang Face ID" sits by the cameras). */
function SecondChances({ hold, laneId, run }: Omit<HoldProps, "lane">) {
  const t = useTranslations("gate");
  return (
    <>
      {VISIT_HOLDS.includes(hold) && (
        <button onClick={() => void run(() => edge.laneRecheck(laneId))}>
          <ButtonIcon name="refresh" />
          {t("recheck")}
        </button>
      )}
      {hold === "QTY_MISMATCH" && (
        <button onClick={() => void run(() => edge.laneRecheck(laneId))}>
          <ButtonIcon name="refresh" />
          {t("recount")}
        </button>
      )}
      {(hold === "UNLOADING_INCOMPLETE" || hold === "QC_MISSING") && (
        <a className="button" href="/proses">
          {t("openProcess")}
          <ButtonIcon name="next" />
        </a>
      )}
    </>
  );
}

/** A HOLD: the problem in words and the gate keeper's answer, allow or reject with a reason for the logbook. */
export function HoldBox({ lane, hold, laneId, run }: HoldProps) {
  const t = useTranslations("gate");
  const { hold: holdText, cause } = useReasonText();
  const { prompt, modal } = useModal();
  const why = cause(holdHint(lane, hold));

  async function decide(action: "allow" | "reject") {
    const reason = await prompt({
      title: action === "allow" ? t("allowTitle") : t("rejectTitle"),
      message: t("decideMessage", { hold: holdText(hold) }),
      input: { label: t("reason"), placeholder: t("reasonPlaceholder"), minLength: REASON_MIN },
      confirmLabel: action === "allow" ? t("allow") : t("reject"),
      danger: action === "reject",
    });
    if (!reason) return;
    await run(() => edge.laneOverride(laneId, action, reason));
  }

  return (
    <div className="hold">
      <strong>{holdText(hold)}</strong>
      {why && <span>{why}</span>}
      {lane.tag_choices && lane.tag_choices.length > 0 && (
        <TagChoices choices={lane.tag_choices} laneId={laneId} run={run} />
      )}
      <div className="acts">
        {lane.can_allow && (
          <button className="primary" onClick={() => void decide("allow")}>
            <ButtonIcon name="check" />
            {t("allow")}
          </button>
        )}
        <SecondChances hold={hold} laneId={laneId} run={run} />
        <button className="danger" onClick={() => void decide("reject")}>
          <ButtonIcon name="close" />
          {t("reject")}
        </button>
      </div>
      {modal}
    </div>
  );
}
