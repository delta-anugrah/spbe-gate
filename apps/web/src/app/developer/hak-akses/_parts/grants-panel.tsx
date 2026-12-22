"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { Notice, type NoticeText, ok } from "@/components/notice";
import { edge, type Matrix } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";

import { GrantTable } from "./grant-table";

/** Peran & Akses's tab Hak Akses (Developer only): what each role may open, feature by feature, saved all at once. */
export function GrantsPanel() {
  const t = useTranslations("grantsPage");
  const { errorNotice } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const [matrix, setMatrix] = useState<Matrix | null>(null);

  useEffect(() => {
    edge
      .matrix()
      .then(setMatrix)
      .catch((e: unknown) => setNotice(errorNotice(e)));
  }, [errorNotice]);

  return (
    <>
      <Notice text={notice} />
      <p className="muted">{t("subtitle")}</p>
      {matrix && (
        <GrantTable
          matrix={matrix}
          onSaved={(fresh) => {
            setMatrix(fresh);
            setNotice(ok(t("saved")));
          }}
          onError={(e) => setNotice(errorNotice(e))}
        />
      )}
    </>
  );
}
