"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { gateSettings, type GateSwitches } from "@/lib/gate-settings";
import { useSubmit } from "@/lib/use-submit";

const KEYS = [
  "doc_check",
  "cargo_check",
  "exit_check",
  "kir_check",
  "tag_check",
  "exit_plate_check",
  "plate_from_rfid",
  "live_gate",
  "event_log",
] as const;
const VOICE_KEYS = [
  "voice_rfid",
  "voice_plate",
  "voice_doc",
  "voice_face",
  "voice_gate",
  "voice_apd",
  "voice_facility",
  "voice_plate_spell",
] as const;
// manager_hold is not offered: the gate keeper answers every HOLD since migration 0022
const SOP_KEYS = ["facility_check", "crew_check", "sop_exit", "gi_cloud"] as const;

interface SwitchFormProps {
  saved: GateSwitches;
  onSaved: (fresh: GateSwitches) => void;
  onError: (e: unknown) => void;
}

/** One checkbox per optional check, with what it does; saved all at once. */
export function SwitchForm({ saved, onSaved, onError }: SwitchFormProps) {
  const t = useTranslations("gateSettingsPage");
  const [draft, setDraft] = useState(saved);
  const { saving, submit } = useSubmit(onError);
  // tablet_register is the cloud's (Lokasi page on BPT Auto): shown, never saved from here
  const check = (key: keyof GateSwitches) => (
    <label key={key} className="check">
      <input
        type="checkbox"
        name={key}
        checked={draft[key]}
        disabled={key === "tablet_register"}
        onChange={(e) => setDraft({ ...draft, [key]: e.target.checked })}
      />
      <span>
        <strong>{t(`${key}.label`)}</strong>
        <br />
        <span className="muted">{t(`${key}.hint`)}</span>
      </span>
    </label>
  );
  return (
    <section className="panel">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void submit(async () => onSaved(await gateSettings.save(draft)));
        }}
      >
        {KEYS.map(check)}
        <h3>{t("voice.title")}</h3>
        <p className="muted">{t("voice.hint")}</p>
        {VOICE_KEYS.map(check)}
        <h3>{t("sop.title")}</h3>
        <p className="muted">{t("sop.hint")}</p>
        {SOP_KEYS.map(check)}
        <h3>{t("cloud.title")}</h3>
        {check("tablet_register")}
        <p className="muted">{t("note")}</p>
        <button type="submit" className="primary" disabled={saving}>
          <ButtonIcon name="check" />
          {saving ? t("saving") : t("save")}
        </button>
      </form>
    </section>
  );
}
