"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { Notice, type NoticeText } from "@/components/notice";
import { Shell } from "@/components/shell";
import { edge, type Me } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";

import { PinForm } from "./_parts/pin-form";
import { ThemeChoice } from "./_parts/theme-choice";

/** Akun: who is signed in, how the app looks on this device, and the staff's own PIN. */
export default function AccountPage() {
  const t = useTranslations("account");
  const { errorNotice } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const [staff, setStaff] = useState<Me | null>(null);

  useEffect(() => {
    edge
      .me()
      .then(setStaff)
      .catch((e: unknown) => setNotice(errorNotice(e)));
  }, [errorNotice]);

  return (
    <Shell view="account" title={t("title")} subtitle={t("subtitle")}>
      <Notice text={notice} />
      <div className="columns">
        <section className="panel">
          <div className="panel-head">
            <h2>{t("profile")}</h2>
          </div>
          {staff && (
            <dl className="kv">
              <dt>{t("code")}</dt>
              <dd className="epc">{staff.code}</dd>
              <dt>{t("name")}</dt>
              <dd>{staff.name}</dd>
              <dt>{t("role")}</dt>
              <dd>{staff.roleName}</dd>
            </dl>
          )}
          <ThemeChoice />
        </section>
        <PinForm onNotice={setNotice} />
      </div>
    </Shell>
  );
}
