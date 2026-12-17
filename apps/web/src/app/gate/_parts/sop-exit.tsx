"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { PhotoCapture } from "@/components/photo-capture";
import type { Lane } from "@/lib/api";
import { browserClock } from "@/lib/clock";
import { type BastInput, sop } from "@/lib/sop";

import { ExitForm } from "./exit-form";
import type { Run } from "./run";
import { ActorDialog } from "./sop-card";

type Act = (work: () => Promise<unknown>) => Promise<boolean>;
const MINUTES = 16; // "YYYY-MM-DDTHH:MM" of an ISO time
const MS_PER_MINUTE = 60_000;
const REASON_MIN = 10;

/** Now, as a datetime-local input shows it (the tablet's own time). */
function localNow(): string {
  const now = browserClock.now();
  return new Date(now.getTime() - now.getTimezoneOffset() * MS_PER_MINUTE)
    .toISOString()
    .slice(0, MINUTES);
}

/** The BAST fields: its number, when unloading finished, the kg, then a photo or the manual form's signers and reason. */
function BastFields({ value, onChange }: { value: BastInput; onChange: (v: BastInput) => void }) {
  const t = useTranslations("sop");
  const set = (patch: Partial<BastInput>) => onChange({ ...value, ...patch });
  const text = (key: "number" | "kg" | "signers" | "reason", mode?: "decimal") => (
    <label className="field">
      <span className="label">{t(`bastField.${key}`)}</span>
      <input
        name={key}
        autoComplete="off"
        inputMode={mode}
        value={value[key] ?? ""}
        onChange={(e) => set({ [key]: e.target.value })}
      />
    </label>
  );
  return (
    <>
      {text("number")}
      <label className="field">
        <span className="label">{t("bastField.finished")}</span>
        <input
          type="datetime-local"
          name="finished"
          value={value.finished_at}
          onChange={(e) => set({ finished_at: e.target.value })}
        />
      </label>
      {text("kg", "decimal")}
      <PhotoCapture
        label={t("bastField.photo")}
        value={value.photo_jpeg}
        onChange={(photo_jpeg) => set({ photo_jpeg })}
      />
      {value.photo_jpeg === undefined && (
        <>
          <p className="muted">{t("bastManualHint")}</p>
          {text("signers")}
          {text("reason")}
        </>
      )}
    </>
  );
}

const filled = (b: BastInput): boolean =>
  b.number.trim() !== "" &&
  b.finished_at !== "" &&
  Number(b.kg) > 0 &&
  (b.photo_jpeg !== undefined ||
    ((b.signers ?? "").trim() !== "" && (b.reason ?? "").trim().length >= REASON_MIN));

const blankBast = (): BastInput => ({ number: "", finished_at: localNow(), kg: "" });
const bastOpened = new Set<string>(); // visits whose BAST form already opened by itself

/** A skid tank's BAST by the Petugas Administrasi (its code and PIN): the form opens by itself once per visit, the button opens it again. */
function BastButton({ visitId, act }: { visitId: string; act: Act }) {
  const t = useTranslations("sop");
  const [bast, setBast] = useState<BastInput | null>(() =>
    bastOpened.has(visitId) ? null : blankBast(),
  );
  useEffect(() => void bastOpened.add(visitId), [visitId]);
  return (
    <>
      <button type="button" className="primary" onClick={() => setBast(blankBast())}>
        {t("bast")}
      </button>
      {bast && (
        <ActorDialog
          title={t("bastTitle")}
          message={t("bastMessage")}
          confirmLabel={t("save")}
          ready={filled(bast)}
          onSubmit={(actor) =>
            act(() =>
              sop.bast(visitId, {
                ...actor,
                ...bast,
                finished_at: new Date(bast.finished_at).toISOString(),
                kg: bast.kg.trim().replace(",", "."),
              }),
            )
          }
          onClose={() => setBast(null)}
        >
          <BastFields value={bast} onChange={setBast} />
        </ActorDialog>
      )}
    </>
  );
}

/** The Kepala Regu verifies the agent truck's load (its code and PIN). */
function VerifyButton({ visitId, act }: { visitId: string; act: Act }) {
  const t = useTranslations("sop");
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="primary" onClick={() => setOpen(true)}>
        {t("verify")}
      </button>
      {open && (
        <ActorDialog
          title={t("verify")}
          message={t("verifyMessage")}
          confirmLabel={t("verifyConfirm")}
          onSubmit={(actor) => act(() => sop.verify(visitId, actor))}
          onClose={() => setOpen(false)}
        />
      )}
    </>
  );
}

interface SopExitProps {
  lane: Lane;
  laneId: string;
  run: Run;
  act: Act;
}

/** Lane OUT under SOP-OPS-002: what the vehicle still waits for, each with its button: the BAST, the Kepala Regu's verification, the count, the Good Issue. */
export function SopExit({ lane, laneId, run, act }: SopExitProps) {
  const t = useTranslations("sop");
  const visitId = lane.visit_id;
  if (visitId === null) return null;
  const waiting = (key: string) =>
    lane.checklist.some(
      (r) => r.key === key && r.mark !== "ok" && r.mark !== "manual" && r.mark !== "override",
    );
  return (
    <div className="acts">
      {waiting("bast") && <BastButton key={visitId} visitId={visitId} act={act} />}
      {waiting("verify") && <VerifyButton visitId={visitId} act={act} />}
      {!waiting("verify") && waiting("count") && (
        <ExitForm key={visitId} lane={lane} laneId={laneId} run={run} />
      )}
      {!waiting("count") && waiting("gi") && (
        <button type="button" className="primary" onClick={() => void act(() => sop.gi(visitId))}>
          {t("gi")}
        </button>
      )}
    </div>
  );
}
