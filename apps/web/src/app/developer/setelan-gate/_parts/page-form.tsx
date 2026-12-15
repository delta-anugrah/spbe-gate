"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { VIEWS } from "@/components/views";
import { FEATURES, SWITCHED } from "@/lib/features";
import type { GateSwitches } from "@/lib/gate-settings";
import { pageSettings, type PagesOff } from "@/lib/page-settings";
import { useSubmit } from "@/lib/use-submit";

// every page another role may hold, named as in the sidebar (shell.nav.<view id>)
const PAGES = VIEWS.filter(
  (v) => FEATURES.find((f) => f.code === v.feature)?.developerOnly !== true,
);

type GateSwitchKey = (typeof SWITCHED)[string];

interface PageFormProps {
  saved: PagesOff;
  switches: GateSwitches; // the three pages that follow a gate switch show it, locked
  onSaved: (fresh: PagesOff) => void;
  onError: (e: unknown) => void;
}

interface PageRowProps {
  page: (typeof PAGES)[number];
  on: boolean;
  gate: GateSwitchKey | undefined; // set: locked, it follows that switch
  onToggle: (on: boolean) => void;
}

function PageRow({ page, on, gate, onToggle }: PageRowProps) {
  const t = useTranslations("gateSettingsPage");
  const nav = useTranslations("shell.nav");
  // the note stays out of the label: the checkbox is named by its page alone
  return (
    <>
      <label className="check">
        <input
          type="checkbox"
          name={page.feature}
          checked={on}
          disabled={gate !== undefined}
          onChange={(e) => onToggle(e.target.checked)}
        />
        <strong>{nav(page.id)}</strong>
      </label>
      {gate !== undefined && (
        <p className="muted">{t("pages.locked", { setting: t(`${gate}.label`) })}</p>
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
      <h2>{t("pages.title")}</h2>
      <p className="muted">{t("pages.hint")}</p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void submit(async () => onSaved(await pageSettings.save({ disabled: [...off] })));
        }}
      >
        {PAGES.map((v) => {
          const gate = SWITCHED[v.feature];
          return (
            <PageRow
              key={v.id}
              page={v}
              on={gate === undefined ? !off.has(v.feature) : switches[gate]}
              gate={gate}
              onToggle={(on) => toggle(v.feature, on)}
            />
          );
        })}
        <button type="submit" className="primary" disabled={saving}>
          {saving ? t("saving") : t("pages.save")}
        </button>
      </form>
    </section>
  );
}
