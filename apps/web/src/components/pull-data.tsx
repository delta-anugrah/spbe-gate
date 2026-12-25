"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { edge, type Me } from "@/lib/api";
import { pulledKey } from "@/lib/pulled";
import { useReasonText } from "@/lib/reasons";

import { Notice, type NoticeText, ok } from "./notice";
import { mayOpen } from "./may-open";

/** "Tarik data" under the lights: agen-lokasi pulls SPA/LO and the masters now; shown to whoever may open Dokumen (the API's own rule). */
export function PullData({ staff, onPulled }: { staff: Me | null; onPulled: () => Promise<void> }) {
  const t = useTranslations("shell");
  const { errorNotice } = useReasonText();
  const [pulling, setPulling] = useState(false);
  const [notice, setNotice] = useState<NoticeText>(null);
  if (staff === null || !mayOpen(staff, { feature: "dokumen" })) return null;

  async function pull() {
    setPulling(true);
    setNotice(null);
    try {
      const answer = await edge.pullData();
      setNotice(ok(t(`pulled.${pulledKey(answer)}`)));
      await onPulled(); // the Cloud light's "tarik terakhir"
    } catch (e) {
      setNotice(errorNotice(e));
    } finally {
      setPulling(false);
    }
  }

  return (
    <div className="side-pull">
      <button
        type="button"
        className="pull-data"
        disabled={pulling}
        onClick={() => void pull()}
        title={t("pullDataHint")}
      >
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M7 18a4.5 4.5 0 0 1-.5-9 6 6 0 0 1 11.5 1.5A3.75 3.75 0 0 1 17.5 18" />
          <path d="M12 11v9M9 17l3 3 3-3" />
        </svg>
        <span className="pull-name">{pulling ? t("pullingData") : t("pullData")}</span>
      </button>
      <Notice text={notice} />
    </div>
  );
}
