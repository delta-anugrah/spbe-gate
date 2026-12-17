"use client";

import { useTranslations } from "next-intl";
import { type FormEvent, type ReactNode, useId, useState } from "react";

import { Dialog, DialogHead } from "@/components/dialog";
import { PinInput } from "@/components/pin-input";
import type { Lane } from "@/lib/api";
import { type Actor, type ActorRole, sop, type SopStep, type StepMark } from "@/lib/sop";

import { ActorPicker } from "./actor-picker";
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

interface ActorDialogProps {
  role: ActorRole; // who may act: its staff are offered as pills
  title: string;
  message: string;
  confirmLabel: string;
  ready?: boolean; // the extra fields are filled
  children?: ReactNode;
  onSubmit: (actor: Actor) => Promise<boolean>; // true: done, the dialog closes
  onClose: () => void;
}

interface ActorFieldsProps {
  role: ActorRole;
  code: string;
  pin: string;
  setCode: (v: string) => void;
  setPin: (v: string) => void;
}

function ActorFields({ role, code, pin, setCode, setPin }: ActorFieldsProps) {
  const t = useTranslations("sop");
  const pinId = useId();
  return (
    <>
      <ActorPicker
        role={role}
        code={code}
        onPick={(picked) => {
          setCode(picked);
          document.getElementById(pinId)?.focus(); // only the PIN is left to type
        }}
      />
      <label className="field">
        <span className="label">{t("code")}</span>
        <input
          name="code"
          autoComplete="off"
          autoCapitalize="characters"
          value={code}
          onChange={(e) => setCode(e.target.value)}
        />
      </label>
      <label className="field">
        <span className="label">{t("pin")}</span>
        <PinInput
          id={pinId}
          name="pin"
          autoComplete="new-password"
          value={pin}
          onChange={(e) => setPin(e.target.value)}
        />
      </label>
    </>
  );
}

/** A form that asks the code and PIN of the person acting now (Manager, Kepala Regu, Petugas Administrasi), above any extra fields; the PIN is never kept. */
export function ActorDialog(props: ActorDialogProps) {
  const titleId = useId();
  const [code, setCode] = useState("");
  const [pin, setPin] = useState("");
  const [busy, setBusy] = useState(false);
  const ok = code.trim() !== "" && /^\d{4,8}$/.test(pin) && (props.ready ?? true);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    const done = await props.onSubmit({ code: code.trim(), pin });
    setBusy(false);
    setPin("");
    if (done) props.onClose();
  }

  return (
    <Dialog titleId={titleId} onClose={props.onClose} form>
      <DialogHead
        titleId={titleId}
        title={props.title}
        sub={props.message}
        onClose={props.onClose}
      />
      <form onSubmit={(e) => void submit(e)}>
        {props.children}
        <ActorFields role={props.role} code={code} pin={pin} setCode={setCode} setPin={setPin} />
        <button type="submit" className="primary" disabled={!ok || busy}>
          {props.confirmLabel}
        </button>
      </form>
    </Dialog>
  );
}

/** A SOP record made on the web with its own PIN; the lane shown after it is the edge's, once it looked at the visit again. */
export type Act = (work: () => Promise<unknown>) => Promise<boolean>;

export function useAct(run: Run, laneId: string): Act {
  return (work) =>
    run(async () => {
      await work();
      return sop.refresh(laneId);
    });
}

/** Lane IN: whether the facility is ready for a skid tank; the Manager SPBE switches it with its PIN. */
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
        {ready ? t("facilityClose") : t("facilityOpen")}
      </button>
      {open && (
        <ActorDialog
          role="SITE_SUPERVISOR"
          title={ready ? t("facilityClose") : t("facilityOpen")}
          message={t("managerMessage")}
          confirmLabel={t("save")}
          onSubmit={(actor) => act(() => sop.setFacility({ ...actor, ready: !ready }))}
          onClose={() => setOpen(false)}
        />
      )}
    </div>
  );
}

/** Lane OUT: the bon (receipt) on screen, and printed on the PC's USB printer. */
export function BonBox({ visitId, act }: { visitId: string; act: Act }) {
  const t = useTranslations("sop");
  const titleId = useId();
  const [lines, setLines] = useState<string[] | null>(null);
  return (
    <div className="sop-bar">
      <button
        type="button"
        onClick={() => void act(async () => setLines((await sop.receipt(visitId)).lines))}
      >
        {t("bonPreview")}
      </button>
      <button type="button" onClick={() => void act(() => sop.print(visitId))}>
        {t("bonPrint")}
      </button>
      {lines && (
        <Dialog titleId={titleId} onClose={() => setLines(null)}>
          <DialogHead titleId={titleId} title={t("bonTitle")} onClose={() => setLines(null)} />
          <pre className="bon">{lines.join("\n")}</pre>
        </Dialog>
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
