"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { useModal } from "@/components/modal";
import { type Document, edge } from "@/lib/api";
import { browserClock } from "@/lib/clock";
import { DAY, INT } from "@/lib/format";
import { useReasonText } from "@/lib/reasons";

import { DOC_TONE, docState } from "./document-state";

function DocumentCard({
  d,
  nowMs,
  busy,
  onCancel,
}: {
  d: Document;
  nowMs: number;
  busy: boolean;
  onCancel: (d: Document) => void;
}) {
  const t = useTranslations("documents");
  const products = useTranslations("product");
  const units = useTranslations("unit");
  const state = docState(d, nowMs);
  const amount = {
    qty: INT.format(d.qty),
    unit: units(d.uom),
    product: products.has(d.product) ? products(d.product) : d.product,
    from: DAY.format(new Date(d.valid_from)),
    to: DAY.format(new Date(d.valid_to)),
  };
  return (
    <div className="crew">
      <span className="avatar">{d.type}</span>
      <div className="who">
        <strong>{d.number}</strong>
        <div className="meta">
          {t("ownerLine", { company: d.company_name, vehicle: d.vehicle_plate ?? t("allTrucks") })}
        </div>
        <div className="meta">{t("amountLine", amount)}</div>
        <div className="tags">
          <span className={`tag ${DOC_TONE[state]}`}>{t(`state.${state}`)}</span>
        </div>
      </div>
      {d.status === "OPEN" && (
        <div className="acts">
          <button className="danger" disabled={busy} onClick={() => onCancel(d)}>
            {t("cancel")}
          </button>
        </div>
      )}
    </div>
  );
}

interface DocumentListProps {
  documents: Document[];
  reload: () => Promise<void>;
  onNotice: (text: string | null) => void;
}

/** Every document with where it stands; an open one can be cancelled (entered wrong, order cancelled). */
export function DocumentList({ documents, reload, onNotice }: DocumentListProps) {
  const t = useTranslations("documents");
  const { errorText } = useReasonText();
  const [busy, setBusy] = useState<string | null>(null);
  const { confirm, modal } = useModal();
  const nowMs = browserClock.now().getTime();

  async function cancel(d: Document) {
    const what = { type: d.type, number: d.number };
    const ok = await confirm({
      title: t("confirmCancel", what),
      message: t("cancelHint"),
      confirmLabel: t("cancelConfirm"),
      danger: true,
    });
    if (!ok) return;
    setBusy(d.id);
    onNotice(null);
    try {
      await edge.cancelDocument(d.id);
      onNotice(t("cancelled", what));
      await reload();
    } catch (e) {
      onNotice(errorText(e));
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{t("listTitle")}</h2>
        <span className="muted">{t("count", { count: documents.length })}</span>
      </div>
      {documents.length === 0 && <p className="muted">{t("empty")}</p>}
      <div className="crews">
        {documents.map((d) => (
          <DocumentCard
            key={d.id}
            d={d}
            nowMs={nowMs}
            busy={busy !== null}
            onCancel={(x) => void cancel(x)}
          />
        ))}
      </div>
      {modal}
    </section>
  );
}
