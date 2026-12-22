"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { Notice, type NoticeText, ok } from "@/components/notice";
import { gateSettings, type GateSwitches } from "@/lib/gate-settings";
import { pageSettings, type PagesOff } from "@/lib/page-settings";
import { useReasonText } from "@/lib/reasons";

import { PageForm } from "./page-form";

/** Peran & Akses's tab Halaman (Developer only): the pages switched off for every other role. */
export function PagesPanel() {
  const t = useTranslations("gateSettingsPage");
  const { errorNotice } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const [switches, setSwitches] = useState<GateSwitches | null>(null); // the pages that follow one show it
  const [pages, setPages] = useState<PagesOff | null>(null);

  useEffect(() => {
    Promise.all([gateSettings.get(), pageSettings.get()])
      .then(([gate, off]) => {
        setSwitches(gate);
        setPages(off);
      })
      .catch((e: unknown) => setNotice(errorNotice(e)));
  }, [errorNotice]);

  return (
    <>
      <Notice text={notice} />
      {switches && pages && (
        <PageForm
          saved={pages}
          switches={switches}
          onSaved={(fresh) => {
            setPages(fresh);
            setNotice(ok(t("pages.saved")));
          }}
          onError={(e) => setNotice(errorNotice(e))}
        />
      )}
    </>
  );
}
