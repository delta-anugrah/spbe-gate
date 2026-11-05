"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { DataTable } from "@/components/data-table";
import { useModal } from "@/components/modal";
import { RowMenu } from "@/components/row-menu";
import { type Document, edge } from "@/lib/api";
import { browserClock } from "@/lib/clock";
import { DAY, INT } from "@/lib/format";
import { useReasonText } from "@/lib/reasons";

import { DOC_TONE, docState } from "./document-state";

const COLUMNS = ["type", "number", "company", "vehicle", "amount", "validity", "status"] as const;

interface RowProps {
  d: Document;
  nowMs: number;
  busy: boolean;
  onCancel: (d: Document) => void;
}

function DocumentRow({ d, nowMs, busy, onCancel }: RowProps) {
  const t = useTranslations("documents");
  const products = useTranslations("product");
  const units = useTranslations("unit");
  const state = docState(d, nowMs);
  const amount = {
    qty: INT.format(d.qty),
    unit: units(d.uom),
    product: products.has(d.product) ? products(d.product) : d.product,
  };
  const validity = {
    from: DAY.format(new Date(d.valid_from)),
    to: DAY.format(new Date(d.valid_to)),
  };
  return (
    <tr>
      <td>
        <span className="tag">{d.type}</span>
      </td>
      <td className="nowrap">
        <strong>{d.number}</strong>
      </td>
      <td>{d.company_name}</td>
      <td className="nowrap">{d.vehicle_plate ?? t("allTrucks")}</td>
      <td>{t("amountLine", amount)}</td>
      <td className="nowrap">{t("validityLine", validity)}</td>
      <td>
        <span className={`tag ${DOC_TONE[state]}`}>{t(`state.${state}`)}</span>
      </td>
      <td className="actions">
        {d.status === "OPEN" && (
          <RowMenu
            name={`${d.type} ${d.number}`}
            disabled={busy}
            items={[{ label: t("cancel"), danger: true, onSelect: () => onCancel(d) }]}
          />
        )}
      </td>
    </tr>
  );
}

interface DocumentListProps {
  documents: Document[];
  reload: () => Promise<void>;
  onNotice: (text: string | null) => void;
  onAdd: () => void;
}

/** Every document with where it stands; an open one can be cancelled (entered wrong, order cancelled). */
export function DocumentList({ documents, reload, onNotice, onAdd }: DocumentListProps) {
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
    <>
      <DataTable
        title={t("listTitle")}
        count={t("count", { count: documents.length })}
        columns={COLUMNS.map((c) => t(`col.${c}`))}
        empty={documents.length === 0 ? t("empty") : null}
        add={{ label: t("addTitle"), onClick: onAdd }}
      >
        {documents.map((d) => (
          <DocumentRow
            key={d.id}
            d={d}
            nowMs={nowMs}
            busy={busy !== null}
            onCancel={(x) => void cancel(x)}
          />
        ))}
      </DataTable>
      {modal}
    </>
  );
}
