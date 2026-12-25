"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { Select } from "@/components/inputs";
import {
  BARRIER_CHOICES,
  type BarrierChoice,
  barrierRules,
  type BarrierRules,
} from "@/lib/barrier-rules";
import { useSubmit } from "@/lib/use-submit";

const TYPES = ["SKID_TANK", "AGENT_TRUCK"] as const;

interface BarrierFormProps {
  saved: BarrierRules;
  onSaved: (fresh: BarrierRules) => void;
  onError: (e: unknown) => void;
}

/** Which barrier of a two-barrier lane opens, per vehicle type; saved both at once. */
export function BarrierForm({ saved, onSaved, onError }: BarrierFormProps) {
  const t = useTranslations("gateSettingsPage");
  const types = useTranslations("vehicleType");
  const [draft, setDraft] = useState(saved);
  const { saving, submit } = useSubmit(onError);
  return (
    <section className="panel">
      <h2>{t("barriers.title")}</h2>
      <p className="muted">{t("barriers.hint")}</p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void submit(async () => onSaved(await barrierRules.save(draft)));
        }}
      >
        {TYPES.map((type) => (
          <div key={type}>
            <strong>{types(type)}</strong>
            <Select
              name={type}
              aria-label={types(type)}
              value={draft[type]}
              onValue={(v) => setDraft({ ...draft, [type]: v as BarrierChoice })}
            >
              {BARRIER_CHOICES.map((choice) => (
                <option key={choice} value={choice}>
                  {t(`barriers.${choice}`)}
                </option>
              ))}
            </Select>
          </div>
        ))}
        <button type="submit" className="primary" disabled={saving}>
          <ButtonIcon name="check" />
          {saving ? t("saving") : t("barriers.save")}
        </button>
      </form>
    </section>
  );
}
