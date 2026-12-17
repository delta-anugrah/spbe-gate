"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import type { Lane } from "@/lib/api";
import { browserClock } from "@/lib/clock";
import { type BastInput, sop } from "@/lib/sop";

import { ExitForm } from "./exit-form";
import type { Run } from "./run";
import { ActorDialog } from "./sop-card";

type Act = (work: () => Promise<unknown>) => Promise<boolean>;
const PHOTO_MAX_PX = 1600; // a BAST page stays readable; the JPEG stays well under the server's 2 MB
const JPEG_QUALITY = 0.8;
const MINUTES = 16; // "YYYY-MM-DDTHH:MM" of an ISO time
const MS_PER_MINUTE = 60_000;
const REASON_MIN = 10;

/** The tablet camera's picture as a JPEG data URL, at most 1600 px on its long side. */
async function toJpeg(file: File): Promise<string> {
  const bitmap = await createImageBitmap(file);
  const scale = Math.min(1, PHOTO_MAX_PX / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext("2d")?.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  return canvas.toDataURL("image/jpeg", JPEG_QUALITY);
}

/** Now, as a datetime-local input shows it (the tablet's own time). */
function localNow(): string {
  const now = browserClock.now();
  return new Date(now.getTime() - now.getTimezoneOffset() * MS_PER_MINUTE)
    .toISOString()
    .slice(0, MINUTES);
}

/** The BAST photo from the tablet's back camera; cleared: the manual form. */
function PhotoField({ onPhoto }: { onPhoto: (jpeg: string | undefined) => void }) {
  const t = useTranslations("sop");
  return (
    <label className="field">
      <span className="label">{t("bastField.photo")}</span>
      <input
        type="file"
        name="photo"
        accept="image/*"
        capture="environment"
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) void toJpeg(file).then(onPhoto);
          else onPhoto(undefined);
        }}
      />
    </label>
  );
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
      <PhotoField onPhoto={(photo_jpeg) => set({ photo_jpeg })} />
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

/** A skid tank's BAST by the Petugas Administrasi (its code and PIN). */
function BastButton({ visitId, act }: { visitId: string; act: Act }) {
  const t = useTranslations("sop");
  const [bast, setBast] = useState<BastInput | null>(null);
  return (
    <>
      <button
        type="button"
        className="primary"
        onClick={() => setBast({ number: "", finished_at: localNow(), kg: "" })}
      >
        {t("bast")}
      </button>
      {bast && (
        <ActorDialog
          role="PETUGAS_ADMINISTRASI"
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
          role="KEPALA_REGU"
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
      {waiting("bast") && <BastButton visitId={visitId} act={act} />}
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
