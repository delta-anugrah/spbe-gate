"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { Notice, type NoticeText, ok } from "@/components/notice";
import { Shell } from "@/components/shell";
import { gateSettings, type GateSwitches } from "@/lib/gate-settings";
import { useReasonText } from "@/lib/reasons";

import { SwitchForm } from "./_parts/switch-form";

/** Setelan Gate (Developer only): the optional checks beyond the gate itself, each behind a switch (the pages switched off: Peran & Akses, Halaman). */
export default function GateSettingsPage() {
  const t = useTranslations("gateSettingsPage");
  const { errorText } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const [saved, setSaved] = useState<GateSwitches | null>(null);

  useEffect(() => {
    gateSettings
      .get()
      .then(setSaved)
      .catch((e: unknown) => setNotice(errorText(e)));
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
          onError={(e) => setNotice(errorText(e))}
        />
      )}
    </Shell>
  );
}
