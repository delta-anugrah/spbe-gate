"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { PhotoCapture } from "@/components/photo-capture";
import type { Lane } from "@/lib/api";
import { DateTimeInput } from "@/components/inputs";
import { localMinute } from "@/lib/clock";
import { REASON_MIN } from "@/lib/reason-min";
import { BAST_PHOTOS_MAX, type BastInput, sop } from "@/lib/sop";

import { ExitForm } from "./exit-form";
import type { Run } from "./run";
import { StepDialog } from "./sop-card";

type Act = (work: () => Promise<unknown>) => Promise<boolean>;

/** The BAST fields: its number, when unloading finished, the kg, then its photos (one per page) or the manual form's signers and reason. */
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
        <DateTimeInput
          name="finished"
          value={value.finished_at}
          onValue={(finished_at) => set({ finished_at })}
        />
      </label>
      {text("kg", "decimal")}
      <PhotoCapture
        label={t("bastField.photo")}
        value={value.photos_jpeg}
        max={BAST_PHOTOS_MAX}
        onChange={(photos_jpeg) => set({ photos_jpeg })}
      />
      {value.photos_jpeg.length === 0 && (
        <>
          <p className="muted photo-hint">{t("bastManualHint")}</p>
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
  Number(b.kg.trim().replace(",", ".")) > 0 &&
  (b.photos_jpeg.length > 0 ||
    ((b.signers ?? "").trim() !== "" && (b.reason ?? "").trim().length >= REASON_MIN));

const blankBast = (): BastInput => ({
  number: "",
  finished_at: localMinute(),
  kg: "",
  photos_jpeg: [],
});
const bastOpened = new Set<string>(); // visits whose BAST form already opened by itself

/** A skid tank's BAST by the gate keeper: the form opens by itself once per visit, the button opens it again. */
function BastButton({ visitId, act }: { visitId: string; act: Act }) {
  const t = useTranslations("sop");
  const [bast, setBast] = useState<BastInput | null>(() =>
    bastOpened.has(visitId) ? null : blankBast(),
  );
  useEffect(() => void bastOpened.add(visitId), [visitId]);
  return (
    <>
      <button type="button" className="primary" onClick={() => setBast(blankBast())}>
        <ButtonIcon name="document" />
        {t("bast")}
      </button>
      {bast && (
        <StepDialog
          title={t("bastTitle")}
          message={t("bastMessage")}
          confirmLabel={t("save")}
          ready={filled(bast)}
          onSubmit={() =>
            act(() =>
              sop.bast(visitId, {
                ...bast,
                finished_at: new Date(bast.finished_at).toISOString(),
                kg: bast.kg.trim().replace(",", "."),
              }),
            )
          }
          onClose={() => setBast(null)}
        >
          <BastFields value={bast} onChange={setBast} />
        </StepDialog>
      )}
    </>
  );
}

/** The gate keeper verifies the agent truck's load. */
function VerifyButton({ visitId, act }: { visitId: string; act: Act }) {
  const t = useTranslations("sop");
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="primary" onClick={() => setOpen(true)}>
        <ButtonIcon name="check" />
        {t("verify")}
      </button>
      {open && (
        <StepDialog
          title={t("verify")}
          message={t("verifyMessage")}
          confirmLabel={t("verifyConfirm")}
          onSubmit={() => act(() => sop.verify(visitId))}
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

/** Lane OUT under SOP-OPS-002: what the vehicle still waits for, each with its button: the BAST, the load check, the count, the Good Issue. */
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
          <ButtonIcon name="document" />
          {t("gi")}
        </button>
      )}
    </div>
  );
}
