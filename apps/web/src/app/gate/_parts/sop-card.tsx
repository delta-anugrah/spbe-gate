"use client";

import { useTranslations } from "next-intl";
import { type ReactNode, useRef, useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { InfoDialog } from "@/components/dialog";
import { FormDialog } from "@/components/form-dialog";
import type { Lane } from "@/lib/api";
import { sop, type SopStep, type StepMark } from "@/lib/sop";

import type { Run } from "./run";

// how a checklist row looks: Lolos green, Manual blue, Menunggu grey, Gagal red, Override orange
const TONE: Record<StepMark, string> = {
  ok: "ok",
  manual: "info",
  wait: "",
  fail: "bad",
  override: "warn",
};
const ICON: Record<StepMark, ReactNode> = {
  ok: <path d="M6 12.5l4 4 8-9" />,
  manual: <path d="M6 12.5l4 4 8-9" />,
  override: <path d="M6 12.5l4 4 8-9" />,
  fail: <path d="M7 7l10 10M17 7L7 17" />,
  wait: null,
};

/** The vehicle's SOP-OPS-002 checklist, one row per step in process order; the barrier opens once every row is ticked. */
export function ChecklistCard({ lane, apd }: { lane: Lane; apd: boolean }) {
  const t = useTranslations("sop");
  if (lane.checklist.length === 0) return null;
  // the APD box ticked on this tablet, not sent yet: its row ticks with it
  const markOf = (row: SopStep): StepMark =>
    row.key === "checklist" && row.mark === "wait" && apd && lane.state === "CHECKLIST"
      ? "ok"
      : row.mark;
  return (
    <ul className="sop-list" aria-label={t("checklist")}>
      {lane.checklist.map((row) => {
        const mark = markOf(row);
        return (
          <li key={row.key} className={TONE[mark]}>
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <circle cx="12" cy="12" r="10" />
              {ICON[mark]}
            </svg>
            <b>{t(`stepName.${row.key}`)}</b>
            <span className={`tag ${TONE[mark]}`}>
              {t(`mark.${mark}`)}
              {row.by && ` · ${row.by}`}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

interface StepDialogProps {
  title: string;
  message: string;
  confirmLabel: string;
  ready?: boolean; // the extra fields are filled
  children?: ReactNode;
  onSubmit: () => Promise<boolean>; // true: done, the dialog closes
  onClose: () => void;
}

/** A SOP step's form, recorded under the signed-in gate keeper (no second code and PIN since migration 0022). */
export function StepDialog(props: StepDialogProps) {
  const [busy, setBusy] = useState(false);
  const sending = useRef(false); // two quick taps land before the disabled button is drawn

  async function submit() {
    if (sending.current) return;
    sending.current = true;
    setBusy(true);
    try {
      if (await props.onSubmit()) props.onClose();
    } finally {
      sending.current = false;
      setBusy(false);
    }
  }

  // a refusal shows in the page's notice modal, above this one
  return (
    <FormDialog
      title={props.title}
      hint={props.message}
      saving={busy}
      submitLabel={props.confirmLabel}
      canSubmit={props.ready ?? true}
      notice={null}
      onSubmit={() => void submit()}
      onClose={props.onClose}
    >
      {props.children}
    </FormDialog>
  );
}

/** A SOP record made on the web; the lane shown after it is the edge's, once it looked at the visit again. */
export type Act = (work: () => Promise<unknown>) => Promise<boolean>;

export function useAct(run: Run, laneId: string): Act {
  return (work) =>
    run(async () => {
      await work();
      return sop.refresh(laneId);
    });
}

/** Lane IN: whether the facility is ready for a skid tank; the gate keeper switches it. */
export function FacilityBar({ lane, act }: { lane: Lane; act: Act }) {
  const t = useTranslations("sop");
  const [open, setOpen] = useState(false);
  const ready = lane.facility_ready;
  return (
    <div className="sop-bar">
      <span>{t("facility")}</span>
      <span className={`tag ${ready ? "ok" : "warn"}`}>
        {ready ? t("facilityReady") : t("facilityNotReady")}
      </span>
      <button type="button" onClick={() => setOpen(true)}>
        <ButtonIcon name={ready ? "close" : "check"} />
        {ready ? t("facilityClose") : t("facilityOpen")}
      </button>
      {open && (
        <StepDialog
          title={ready ? t("facilityClose") : t("facilityOpen")}
          message={t("facilityMessage")}
          confirmLabel={t("save")}
          onSubmit={() => act(() => sop.setFacility({ ready: !ready }))}
          onClose={() => setOpen(false)}
        />
      )}
    </div>
  );
}

/** Lane OUT: the bon (receipt) on screen, and printed on the PC's USB printer. */
export function BonBox({ visitId, act }: { visitId: string; act: Act }) {
  const t = useTranslations("sop");
  const [lines, setLines] = useState<string[] | null>(null);
  return (
    <div className="sop-bar">
      <button
        type="button"
        onClick={() => void act(async () => setLines((await sop.receipt(visitId)).lines))}
      >
        <ButtonIcon name="view" />
        {t("bonPreview")}
      </button>
      <button type="button" onClick={() => void act(() => sop.print(visitId))}>
        <ButtonIcon name="print" />
        {t("bonPrint")}
      </button>
      {lines && (
        <InfoDialog title={t("bonTitle")} onClose={() => setLines(null)}>
          <pre className="bon">{lines.join("\n")}</pre>
        </InfoDialog>
      )}
    </div>
  );
}

/** The facility switch while a skid tank waits for it at lane IN, the bon while a vehicle is at lane OUT. */
export function SopExtras({ lane, act }: { lane: Lane; act: Act }) {
  return (
    <>
      {lane.checklist.some((r) => r.key === "facility") && <FacilityBar lane={lane} act={act} />}
      {lane.sop && lane.direction === "OUT" && lane.visit_id && (
        <BonBox visitId={lane.visit_id} act={act} />
      )}
    </>
  );
}
