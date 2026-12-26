"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { Notice, type NoticeText, ok } from "@/components/notice";
import { Shell } from "@/components/shell";
import { Tabs } from "@/components/tabs";
import { barrierRules, type BarrierRules } from "@/lib/barrier-rules";
import { gateSettings, type GateSwitches } from "@/lib/gate-settings";
import { useReasonText } from "@/lib/reasons";

import { AudioForm } from "./_parts/audio-form";
import { BarrierForm } from "./_parts/barrier-form";
import { PagesPanel } from "./_parts/pages-panel";
import { SwitchForm } from "./_parts/switch-form";

/** Tab Gate: the optional checks beyond the gate itself, each behind a switch, which barrier opens per vehicle type and where the voice clips play. */
function GatePanel() {
  const t = useTranslations("gateSettingsPage");
  const { errorNotice } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const [saved, setSaved] = useState<GateSwitches | null>(null);
  const [rules, setRules] = useState<BarrierRules | null>(null);
  // stable: AudioForm loads its value in an effect that depends on it
  const onError = useCallback((e: unknown) => setNotice(errorNotice(e)), [errorNotice]);

  useEffect(() => {
    gateSettings.get().then(setSaved).catch(onError);
    barrierRules.get().then(setRules).catch(onError);
  }, [onError]);

  return (
    <>
      <Notice text={notice} />
      {saved && (
        <SwitchForm
          saved={saved}
          onSaved={(fresh) => {
            setSaved(fresh);
            setNotice(ok(t("saved")));
          }}
          onError={onError}
        />
      )}
      {rules && (
        <BarrierForm
          saved={rules}
          onSaved={(fresh) => {
            setRules(fresh);
            setNotice(ok(t("barriers.saved")));
          }}
          onError={onError}
        />
      )}
      <AudioForm
        onSaved={() => setNotice(ok(t("audio.saved")))}
        onError={onError}
        onNotice={setNotice}
      />
    </>
  );
}

/** Setelan Gate (Developer only): tab Gate and tab Halaman, the pages switched off for every other role. */
export default function GateSettingsPage() {
  const t = useTranslations("gateSettingsPage");
  return (
    <Shell view="devGateSettings" title={t("title")} subtitle={t("subtitle")}>
      <Tabs
        label={t("title")}
        tabs={[
          { id: "gate", label: t("tabs.gate"), content: <GatePanel /> },
          { id: "halaman", label: t("tabs.pages"), content: <PagesPanel /> },
        ]}
      />
    </Shell>
  );
}
