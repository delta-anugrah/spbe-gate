"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { Notice, type NoticeText, ok } from "@/components/notice";
import { Shell } from "@/components/shell";
import { barrierRules, type BarrierRules } from "@/lib/barrier-rules";
import { gateSettings, type GateSwitches } from "@/lib/gate-settings";
import { useReasonText } from "@/lib/reasons";

import { BarrierForm } from "./_parts/barrier-form";
import { SwitchForm } from "./_parts/switch-form";

/** Setelan Gate (Developer only): the optional checks beyond the gate itself, each behind a switch, and which barrier opens per vehicle type (the pages switched off: Peran & Akses, Halaman). */
export default function GateSettingsPage() {
  const t = useTranslations("gateSettingsPage");
  const { errorText } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const [saved, setSaved] = useState<GateSwitches | null>(null);
  const [rules, setRules] = useState<BarrierRules | null>(null);
  const onError = (e: unknown) => setNotice(errorText(e));

  useEffect(() => {
    const fail = (e: unknown) => setNotice(errorText(e));
    gateSettings.get().then(setSaved).catch(fail);
    barrierRules.get().then(setRules).catch(fail);
  }, [errorText]);

  return (
    <Shell view="devGateSettings" title={t("title")} subtitle={t("subtitle")}>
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
    </Shell>
  );
}
