"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { Notice, type NoticeText, ok } from "@/components/notice";
import { Shell } from "@/components/shell";
import { edge, type Matrix } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";

import { GrantTable } from "./_parts/grant-table";

/** Hak Akses (Developer only): what each role may open, feature by feature, saved all at once. */
export default function GrantsPage() {
  const t = useTranslations("grantsPage");
  const { errorText } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const [matrix, setMatrix] = useState<Matrix | null>(null);

  useEffect(() => {
    edge
      .matrix()
      .then(setMatrix)
      .catch((e: unknown) => setNotice(errorText(e)));
  }, [errorText]);

  return (
    <Shell view="devGrants" title={t("title")} subtitle={t("subtitle")}>
      <Notice text={notice} />
      {matrix && (
        <GrantTable
          matrix={matrix}
          onSaved={(fresh) => {
            setMatrix(fresh);
            setNotice(ok(t("saved")));
          }}
          onError={(e) => setNotice(errorText(e))}
        />
      )}
    </Shell>
  );
}
