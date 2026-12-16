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
import { useTable } from "@/lib/use-table";

import { DOC_TONE, docState } from "./document-state";
import { type NoticeText, ok } from "@/components/notice";

const COLUMNS = ["type", "number", "company", "vehicle", "amount", "validity", "status"] as const;

const VALUE: Record<(typeof COLUMNS)[number], (d: Document) => string | number> = {
  type: (d) => d.type,
  number: (d) => d.number,
  company: (d) => d.company_name,
  vehicle: (d) => d.vehicle_plate ?? "",
  amount: (d) => d.qty,
  validity: (d) => d.valid_from,
  status: (d) => d.status,
};

const TEXT = (d: Document) =>
  [d.type, d.number, d.company_name, d.vehicle_plate ?? "", d.product].join(" ");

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
        <span className={`tag ${d.type === "SPA" ? "info" : "alt"}`}>{d.type}</span>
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
  onNotice: (text: NoticeText) => void;
  onAdd: () => void;
}

/** Cancel an open document after the app's confirmation; `busy` while it goes. */
function useCancel(reload: () => Promise<void>, onNotice: (text: NoticeText) => void) {
  const t = useTranslations("documents");
  const { errorText } = useReasonText();
  const [busy, setBusy] = useState<string | null>(null);
  const { confirm, modal } = useModal();

  async function cancel(d: Document) {
    const what = { type: d.type, number: d.number };
    const sure = await confirm({
      title: t("confirmCancel", what),
      message: t("cancelHint"),
      confirmLabel: t("cancelConfirm"),
      danger: true,
    });
    if (!sure) return;
    setBusy(d.id);
    onNotice(null);
    try {
      await edge.cancelDocument(d.id);
      onNotice(ok(t("cancelled", what)));
      await reload();
    } catch (e) {
      onNotice(errorText(e));
    } finally {
      setBusy(null);
    }
  }

  return { busy, cancel, modal };
}

/** Every document with where it stands; an open one can be cancelled (entered wrong, order cancelled). */
export function DocumentList({ documents, reload, onNotice, onAdd }: DocumentListProps) {
  const t = useTranslations("documents");
  const { busy, cancel, modal } = useCancel(reload, onNotice);
  const nowMs = browserClock.now().getTime();
  const table = useTable(documents, {
    columns: COLUMNS,
    label: (c) => t(`col.${c}`),
    value: VALUE,
    text: TEXT,
  });

  return (
    <>
      <DataTable
        title={t("listTitle")}
        count={t("count", { count: documents.length })}
        table={table}
        empty={documents.length === 0 ? t("empty") : null}
        add={{ label: t("addTitle"), onClick: onAdd }}
      >
        {table.rows.map((d) => (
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
