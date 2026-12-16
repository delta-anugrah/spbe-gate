"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { DataTable } from "@/components/data-table";
import { useModal } from "@/components/modal";
import { type MenuItem, RowMenu } from "@/components/row-menu";
import { type Document, edge } from "@/lib/api";
import { browserClock } from "@/lib/clock";
import { amountText, DAY } from "@/lib/format";
import { useReasonText } from "@/lib/reasons";
import { useTable } from "@/lib/use-table";

import { REASON_MIN } from "./document-form";
import { DOC_TONE, docState } from "./document-state";
import { type NoticeText, ok } from "@/components/notice";

const COLUMNS = [
  "type",
  "number",
  "company",
  "vehicle",
  "amount",
  "validity",
  "status",
  "source",
  "createdBy",
  "reason",
  "check",
] as const;

const VALUE: Record<(typeof COLUMNS)[number], (d: Document) => string | number> = {
  type: (d) => d.type,
  number: (d) => d.number,
  company: (d) => d.company_name,
  vehicle: (d) => d.vehicle_plate ?? "",
  amount: (d) => d.qty,
  validity: (d) => d.valid_from,
  status: (d) => d.status,
  source: (d) => d.source,
  createdBy: (d) => d.created_by_name ?? "",
  reason: (d) => d.reason ?? "",
  check: (d) => `${d.source}-${String(d.cloud_checked)}`, // CLOUD rows apart, then GATE unchecked first
};

const TEXT = (d: Document) =>
  [
    d.type,
    d.number,
    d.company_name,
    d.vehicle_plate ?? "",
    d.product,
    d.created_by_name ?? "",
  ].join(" ");

/** What a row may offer, each by the role's actions (role_actions). */
export type DocActions = { ubah: boolean; batal: boolean };

interface RowProps {
  d: Document;
  nowMs: number;
  busy: boolean;
  can: DocActions;
  onCancel: (d: Document) => void;
  onEdit: (d: Document) => void;
  onHistory: (d: Document) => void;
}

function StatusCell({ d, nowMs }: { d: Document; nowMs: number }) {
  const t = useTranslations("documents");
  const state = docState(d, nowMs);
  return (
    <td className="tags">
      <span className={`tag ${DOC_TONE[state]}`}>{t(`state.${state}`)}</span>
      {d.conflict && <span className="tag bad">{t("conflict")}</span>}
      {d.gate_edited && <span className="tag warn">{t("gateEdited")}</span>}
    </td>
  );
}

/** The row's menu: Riwayat always; Ubah on an open document, Batalkan on an open one made here (the cloud cancels its own). */
function useRowItems({ d, can, onCancel, onEdit, onHistory }: RowProps): MenuItem[] {
  const t = useTranslations("documents");
  const open = d.status === "OPEN";
  const items: MenuItem[] = [{ label: t("history"), onSelect: () => onHistory(d) }];
  if (open && can.ubah) items.unshift({ label: t("edit"), onSelect: () => onEdit(d) });
  if (open && can.batal && d.source === "GATE")
    items.push({ label: t("cancel"), danger: true, onSelect: () => onCancel(d) });
  return items;
}

function DocumentRow(props: RowProps) {
  const { d, nowMs, busy } = props;
  const t = useTranslations("documents");
  const products = useTranslations("product");
  const units = useTranslations("unit");
  const items = useRowItems(props);
  const amount = {
    amount: amountText(d.qty, units(d.uom), units("none")),
    product: products.has(d.product) ? products(d.product) : "-",
  };
  const validity = {
    from: DAY.format(new Date(d.valid_from)),
    to: DAY.format(new Date(d.valid_to)),
  };
  const check = d.source === "CLOUD" ? "-" : t(d.cloud_checked ? "checked" : "notChecked");
  return (
    <tr>
      <td>
        <span className={`tag ${d.type === "SPA" ? "info" : "alt"}`}>
          {t(`typeShort.${d.type}`)}
        </span>
      </td>
      <td className="nowrap">
        <strong>{d.number}</strong>
      </td>
      <td>{d.company_name}</td>
      <td className="nowrap">{d.vehicle_plate ?? t("allTrucks")}</td>
      <td>{t("amountLine", amount)}</td>
      <td className="nowrap">{t("validityLine", validity)}</td>
      <StatusCell d={d} nowMs={nowMs} />
      <td>{t(`source.${d.source}`)}</td>
      <td>{d.created_by_name ?? "-"}</td>
      <td>{d.reason ?? "-"}</td>
      <td>{check}</td>
      <td className="actions">
        <RowMenu name={`${d.type} ${d.number}`} disabled={busy} items={items} />
      </td>
    </tr>
  );
}

interface DocumentListProps {
  documents: Document[];
  can: DocActions & { buat: boolean };
  reload: () => Promise<void>;
  onNotice: (text: NoticeText) => void;
  onAdd: () => void;
  onEdit: (d: Document) => void;
  onHistory: (d: Document) => void;
}

/** Cancel an open document after the app's confirmation; `busy` while it goes. */
function useCancel(reload: () => Promise<void>, onNotice: (text: NoticeText) => void) {
  const t = useTranslations("documents");
  const { errorText } = useReasonText();
  const [busy, setBusy] = useState<string | null>(null);
  const { prompt, modal } = useModal();

  async function cancel(d: Document) {
    const what = { type: d.type, number: d.number };
    const reason = await prompt({
      title: t("confirmCancel", what),
      message: t("cancelHint"),
      confirmLabel: t("cancelConfirm"),
      danger: true,
      input: {
        label: t("cancelReason"),
        placeholder: t("reasonPlaceholder", { min: REASON_MIN }),
        minLength: REASON_MIN,
      },
    });
    if (reason === null) return;
    setBusy(d.id);
    onNotice(null);
    try {
      await edge.cancelDocument(d.id, reason.trim());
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

/** Every document with where it stands and where it came from; an open one can be changed or cancelled by a role holding that action. */
export function DocumentList({ documents, can, reload, onNotice, ...props }: DocumentListProps) {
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
        wide
        empty={documents.length === 0 ? t("empty") : null}
        add={can.buat ? { label: t("addTitle"), onClick: props.onAdd } : undefined}
      >
        {table.rows.map((d) => (
          <DocumentRow
            key={d.id}
            d={d}
            nowMs={nowMs}
            busy={busy !== null}
            can={can}
            onCancel={(x) => void cancel(x)}
            onEdit={props.onEdit}
            onHistory={props.onHistory}
          />
        ))}
      </DataTable>
      {modal}
    </>
  );
}
