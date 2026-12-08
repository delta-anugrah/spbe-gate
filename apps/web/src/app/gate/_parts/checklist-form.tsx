"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { TextInput } from "@/components/inputs";
import { useModal } from "@/components/modal";
import { edge, type Lane } from "@/lib/api";

import { useAmount } from "./amount";
import type { Run } from "./run";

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

/** The checklist's state and its save; anything not ticked rejects the vehicle, after a confirmation. */
function useChecklist(lane: Lane, laneId: string, run: Run) {
  const t = useTranslations("gate");
  const { confirm, modal } = useModal();
  const [apd, setApd] = useState(false);
  const [second, setSecond] = useState(false);
  const [notes, setNotes] = useState("");
  const receiving = lane.flow === "RECEIVING";
  const ok = apd && (second || !lane.cargo_check);

  async function save() {
    const rejectOk = () =>
      confirm({
        title: t("notOk"),
        message: t("notOkMessage"),
        confirmLabel: t("rejectVehicle"),
        danger: true,
      });
    if (!ok && !(await rejectOk())) return;
    const cargo = receiving ? { seal_ok: second } : { qty_ok: second };
    const what = lane.cargo_check ? cargo : {};
    await run(() =>
      edge.laneChecklist(laneId, { apd_ok: apd, ...what, ...(notes.trim() ? { notes } : {}) }),
    );
  }

  return { apd, setApd, second, setSecond, notes, setNotes, receiving, ok, save, modal };
}

/** The gate keeper's checklist: APD always; with the cargo check on, the seal for a skid tank or the LO's cylinder count for an agent truck. */
export function ChecklistForm({ lane, laneId, run }: { lane: Lane; laneId: string; run: Run }) {
  const t = useTranslations("gate");
  const amount = useAmount();
  const c = useChecklist(lane, laneId, run);
  const d = lane.document;
  const cylinders = d ? t("cylindersLo", { amount: amount(d.qty, d.uom) }) : t("cylinders");
  return (
    <>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void c.save();
        }}
      >
        <Check name="apd_ok" checked={c.apd} onChange={c.setApd} label={t("apd")} />
        {lane.cargo_check && (
          <Check
            name={c.receiving ? "seal_ok" : "qty_ok"}
            checked={c.second}
            onChange={c.setSecond}
            label={c.receiving ? t("seal") : cylinders}
          />
        )}
        <TextInput
          name="notes"
          placeholder={t("notesPlaceholder")}
          aria-label={t("notes")}
          value={c.notes}
          onValue={c.setNotes}
        />
        <button type="submit" className="primary">
          {c.ok ? t("openBarrier") : t("saveChecklist")}
        </button>
      </form>
      {c.modal}
    </>
  );
}
