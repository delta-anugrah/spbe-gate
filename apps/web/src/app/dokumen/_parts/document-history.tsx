"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { DialogEmpty, InfoDialog } from "@/components/dialog";
import { Notice } from "@/components/notice";
import { type Document, type DocumentEdit, edge } from "@/lib/api";
import { DAY, timeOf } from "@/lib/format";
import { useReasonText } from "@/lib/reasons";

import { historyValue } from "./document-state";

/** One edit: who, when, from where, why, and each field's old and new value. */
function HistoryEntry({ e }: { e: DocumentEdit }) {
  const t = useTranslations("documents");
  const units = useTranslations("unit");
  const shown = (field: string, v: string) => historyValue(field, v, units("none"));
  return (
    <li>
      <p className="history-who">
        <strong>{e.by_name}</strong>
        <span className="muted">
          {DAY.format(new Date(e.at))} {timeOf(e.at)}
        </span>
        <span className={e.origin === "GATE" ? "tag warn" : "tag info"}>
          {t(`origin.${e.origin}`)}
        </span>
      </p>
      <p className="muted">{t("historyReason", { reason: e.reason })}</p>
      <ul>
        {e.changes.map((c) => (
          <li key={c.field}>
            {t("historyChange", {
              field: c.field,
              lama: shown(c.field, c.lama),
              baru: shown(c.field, c.baru),
            })}
          </li>
        ))}
      </ul>
    </li>
  );
}

/** A document's edits, newest first, from the cloud and from this gate. */
export function HistoryDialog({ d, onClose }: { d: Document; onClose: () => void }) {
  const t = useTranslations("documents");
  const { errorText } = useReasonText();
  const [entries, setEntries] = useState<DocumentEdit[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    edge
      .documentHistory(d.id)
      .then(setEntries)
      .catch((e: unknown) => setError(errorText(e)));
  }, [d.id, errorText]);
  return (
    <InfoDialog
      title={t("historyTitle", { type: d.type, number: d.number })}
      sub={d.company_name}
      onClose={onClose}
    >
      <Notice text={error} />
      {entries?.length === 0 && <DialogEmpty text={t("historyEmpty")} />}
      {entries && entries.length > 0 && (
        <ul className="history-list">
          {entries.map((e) => (
            <HistoryEntry key={e.id} e={e} />
          ))}
        </ul>
      )}
    </InfoDialog>
  );
}
