"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { Notice, type NoticeText, ok } from "@/components/notice";
import { Shell } from "@/components/shell";
import { gateSettings, type GateSwitches } from "@/lib/gate-settings";
import { pageSettings, type PagesOff } from "@/lib/page-settings";
import { useReasonText } from "@/lib/reasons";

import { PageForm } from "./_parts/page-form";
import { SwitchForm } from "./_parts/switch-form";

/** Setelan Gate (Developer only): the optional checks beyond the gate itself, each behind a switch, then the pages switched off. */
export default function GateSettingsPage() {
  const t = useTranslations("gateSettingsPage");
  const { errorText } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const [saved, setSaved] = useState<GateSwitches | null>(null);
  const [pages, setPages] = useState<PagesOff | null>(null);

  useEffect(() => {
    Promise.all([gateSettings.get(), pageSettings.get()])
      .then(([switches, off]) => {
        setSaved(switches);
        setPages(off);
      })
      .catch((e: unknown) => setNotice(errorText(e)));
  }, [errorText]);

  const onError = (e: unknown) => setNotice(errorText(e));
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
      {saved && pages && (
        <PageForm
          saved={pages}
          switches={saved}
          onSaved={(fresh) => {
            setPages(fresh);
            setNotice(ok(t("pages.saved")));
          }}
          onError={onError}
        />
      )}
    </Shell>
  );
}
