"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { FEATURES, REPLACED, SWITCHABLE, SWITCHED } from "@/lib/features";
import type { GateSwitches } from "@/lib/gate-settings";
import { pageSettings, type PagesOff } from "@/lib/page-settings";
import { useSubmit } from "@/lib/use-submit";

// each feature a Developer may switch off, and those that follow a gate switch (shown locked); a merged page's tabs each have a row
const PAGES = FEATURES.map((f) => f.code).filter(
  (code) => SWITCHABLE.includes(code) || SWITCHED[code] !== undefined,
);

type GateSwitchKey = (typeof SWITCHED)[string];

interface PageFormProps {
  saved: PagesOff;
  switches: GateSwitches; // the pages that follow a gate switch show it, locked
  onSaved: (fresh: PagesOff) => void;
  onError: (e: unknown) => void;
}

interface PageRowProps {
  feature: string;
  on: boolean;
  gate: GateSwitchKey | undefined; // set: locked, it follows that switch
  replaced: boolean; // locked too: shut while that switch is on
  onToggle: (on: boolean) => void;
}

function PageRow({ feature, on, gate, replaced, onToggle }: PageRowProps) {
  const t = useTranslations("gateSettingsPage");
  const names = useTranslations("features");
  // the note stays out of the label: the checkbox is named by its page alone
  return (
    <>
      <label className="check">
        <input
          type="checkbox"
          name={feature}
          checked={on}
          disabled={gate !== undefined}
          onChange={(e) => onToggle(e.target.checked)}
        />
        <strong>{names(feature)}</strong>
      </label>
      {gate !== undefined && (
        <p className="muted">
          {t(replaced ? "pages.replaced" : "pages.locked", { setting: t(`${gate}.label`) })}
        </p>
      )}
    </>
  );
}

/** One checkbox per page (on: open to the roles that hold it); saved all at once. */
export function PageForm({ saved, switches, onSaved, onError }: PageFormProps) {
  const t = useTranslations("gateSettingsPage");
  const [off, setOff] = useState(new Set(saved.disabled));
  const { saving, submit } = useSubmit(onError);
  const toggle = (feature: string, on: boolean): void => {
    const next = new Set(off);
    if (on) next.delete(feature);
    else next.add(feature);
    setOff(next);
  };
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{t("pages.title")}</h2>
      </div>
      <p className="hint">{t("pages.hint")}</p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void submit(async () => onSaved(await pageSettings.save({ disabled: [...off] })));
        }}
      >
        {PAGES.map((feature) => {
          const by = REPLACED[feature];
          const replaced = by !== undefined && switches[by];
          const gate = replaced ? by : SWITCHED[feature];
          const on = gate === undefined ? !off.has(feature) : switches[gate];
          return (
            <PageRow
              key={feature}
              feature={feature}
              on={on && !replaced}
              gate={gate}
              replaced={replaced}
              onToggle={(on) => toggle(feature, on)}
            />
          );
        })}
        <button type="submit" className="primary" disabled={saving}>
          <ButtonIcon name="check" />
          {saving ? t("saving") : t("pages.save")}
        </button>
      </form>
    </section>
  );
}
