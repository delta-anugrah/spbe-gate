"use client";

import { useTranslations } from "next-intl";
import { useId, useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { TextInput } from "@/components/inputs";
import { useModal } from "@/components/modal";
import { edge, type Lane } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";

import { useDocAmount } from "./amount";
import type { Run } from "./run";
import { failedChecks, notesMissing } from "./steps";

interface CheckProps {
  name: string;
  checked: boolean;
  onChange: (checked: boolean) => void;
  label: string;
}

function Check({ name, checked, onChange, label }: CheckProps) {
  return (
    <label className="check">
      <input
        type="checkbox"
        name={name}
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
      />
      <span>{label}</span>
    </label>
  );
}

interface ChecklistFormProps {
  lane: Lane;
  laneId: string;
  run: Run;
  apd: boolean; // held by the lane panel, so the SOP checklist row ticks with the box
  onApd: (apd: boolean) => void;
}

/** The checklist's state and its save; anything not ticked rejects the vehicle, after a confirmation, and a pass with failed checks opens only with a note and after one. */
function useChecklist({ lane, laneId, run, apd }: ChecklistFormProps) {
  const t = useTranslations("gate");
  const { hold: holdText } = useReasonText();
  const { confirm, modal } = useModal();
  const [second, setSecond] = useState(false);
  const [notes, setNotes] = useState("");
  const receiving = lane.flow === "RECEIVING";
  const ok = apd && (second || !lane.cargo_check);
  const missing = notesMissing(lane, ok, notes);

  async function save() {
    if (missing) return;
    const rejectOk = () =>
      confirm({
        title: t("notOk"),
        message: t("notOkMessage"),
        confirmLabel: t("rejectVehicle"),
        danger: true,
      });
    const failed = failedChecks(lane);
    const openAnyway = () =>
      confirm({
        title: t("failedTitle"),
        message: t("failedMessage", { notes: notes.trim() }),
        items: failed.map(holdText),
        confirmLabel: t("openAnyway"),
      });
    if (!ok && !(await rejectOk())) return;
    if (ok && failed.length > 0 && !(await openAnyway())) return;
    const cargo = receiving ? { seal_ok: second } : { qty_ok: second };
    const what = lane.cargo_check ? cargo : {};
    await run(() =>
      edge.laneChecklist(laneId, { apd_ok: apd, ...what, ...(notes.trim() ? { notes } : {}) }),
    );
  }

  return { second, setSecond, notes, setNotes, receiving, ok, missing, save, modal };
}

/** The gate keeper's note: optional, but `needed` (red once left empty) when the barrier opens with failed checks. */
function Notes({
  needed,
  value,
  onValue,
}: {
  needed: boolean;
  value: string;
  onValue: (value: string) => void;
}) {
  const t = useTranslations("gate");
  const hintId = useId();
  const [left, setLeft] = useState(false);
  const bad = left && needed && value.trim() === "";
  return (
    <>
      <TextInput
        name="notes"
        placeholder={t(needed ? "notesRequiredPlaceholder" : "notesPlaceholder")}
        aria-label={t("notes")}
        aria-required={needed}
        aria-invalid={bad || undefined}
        aria-describedby={needed ? hintId : undefined}
        value={value}
        onValue={onValue}
        onBlur={() => setLeft(true)}
      />
      {needed && (
        <span id={hintId} className={bad ? "field-note bad" : "field-note"}>
          {t("notesRequired")}
        </span>
      )}
    </>
  );
}

/** The gate keeper's checklist: APD always; with the cargo check on, the seal for a skid tank or the LO's cylinder count for an agent truck. */
export function ChecklistForm(props: ChecklistFormProps) {
  const { lane, apd, onApd } = props;
  const t = useTranslations("gate");
  const c = useChecklist(props);
  const docAmount = useDocAmount(lane.document);
  const cylinders = docAmount ? t("cylindersLo", { amount: docAmount }) : t("cylinders");
  return (
    <>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void c.save();
        }}
      >
        <Check name="apd_ok" checked={apd} onChange={onApd} label={t("apd")} />
        {lane.cargo_check && (
          <Check
            name={c.receiving ? "seal_ok" : "qty_ok"}
            checked={c.second}
            onChange={c.setSecond}
            label={c.receiving ? t("seal") : cylinders}
          />
        )}
        <Notes
          needed={c.ok && failedChecks(lane).length > 0}
          value={c.notes}
          onValue={c.setNotes}
        />
        <button type="submit" className="primary" disabled={c.missing}>
          <ButtonIcon name={c.ok ? "barrierUp" : "check"} />
          {c.ok ? t("openBarrier") : t("saveChecklist")}
        </button>
      </form>
      {c.modal}
    </>
  );
}
