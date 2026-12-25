"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { DataTable } from "@/components/data-table";
import { FilterChips } from "@/components/filter-chips";
import { useModal } from "@/components/modal";
import { type NoticeText, ok } from "@/components/notice";
import { type MenuItem, RowMenu } from "@/components/row-menu";
import type { Document } from "@/lib/api";
import { edge } from "@/lib/api";
import { browserClock } from "@/lib/clock";
import { deletes } from "@/lib/deletes";
import { REASON_MIN } from "@/lib/reason-min";
import { useReasonText } from "@/lib/reasons";
import { rowOpen } from "@/lib/row-open";
import { useBusy } from "@/lib/use-busy";
import { useTable } from "@/lib/use-table";

import {
  type DocActions,
  DocumentDetail,
  StatusTags,
  TypeTag,
  useAmountLine,
  useVehicleLine,
} from "./document-detail";
import { DOC_STATES, docOffers, type DocState, docState } from "./document-state";

export type { DocActions } from "./document-detail";

// enough to tell the documents apart; the rest is in the detail a tap opens
const COLUMNS = ["type", "number", "company", "vehicle", "amount", "status"] as const;

const VALUE: Record<(typeof COLUMNS)[number], (d: Document) => string | number> = {
  type: (d) => d.type,
  number: (d) => d.number,
  company: (d) => d.company_name,
  vehicle: (d) => d.vehicle_plate ?? "",
  amount: (d) => d.qty,
  status: (d) => d.status,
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

interface RowProps {
  d: Document;
  nowMs: number;
  busy: boolean;
  can: DocActions;
  onOpen: (d: Document) => void;
  onCancel: (d: Document) => void;
  onEdit: (d: Document) => void;
  onHistory: (d: Document) => void;
  onRemove: (d: Document) => void;
}

/** The row's menu, the keyboard's way in: the detail, Ubah and Batalkan where offered, Riwayat always, Hapus for a Developer. */
function useRowItems({
  d,
  can,
  onOpen,
  onCancel,
  onEdit,
  onHistory,
  onRemove,
}: RowProps): MenuItem[] {
  const t = useTranslations("documents");
  const offers = docOffers(d, can);
  const items: MenuItem[] = [{ label: t("detail"), icon: "view", onSelect: () => onOpen(d) }];
  if (offers.edit) items.push({ label: t("edit"), icon: "edit", onSelect: () => onEdit(d) });
  items.push({ label: t("history"), icon: "history", onSelect: () => onHistory(d) });
  if (offers.cancel)
    items.push({ label: t("cancel"), icon: "close", danger: true, onSelect: () => onCancel(d) });
  if (can.hapus)
    items.push({ label: t("remove"), icon: "trash", danger: true, onSelect: () => onRemove(d) });
  return items;
}

function DocumentRow(props: RowProps) {
  const { d, nowMs, busy } = props;
  const amount = useAmountLine();
  const vehicle = useVehicleLine();
  const items = useRowItems(props);
  return (
    <tr {...rowOpen(() => props.onOpen(d))}>
      <td>
        <TypeTag d={d} />
      </td>
      <td className="nowrap">
        <strong>{d.number}</strong>
      </td>
      <td>{d.company_name}</td>
      <td>{vehicle(d)}</td>
      <td>{amount(d)}</td>
      <td>
        <div className="tags">
          <StatusTags d={d} nowMs={nowMs} />
        </div>
      </td>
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

/** Cancel an open document after the app's confirmation; `busy` while it goes, `onDone` once cancelled. */
function useCancel(
  reload: () => Promise<void>,
  onNotice: (text: NoticeText) => void,
  onDone: () => void,
) {
  const t = useTranslations("documents");
  const { errorNotice } = useReasonText();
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
      onDone();
      onNotice(ok(t("cancelled", what)));
      await reload();
    } catch (e) {
      onNotice(errorNotice(e));
    } finally {
      setBusy(null);
    }
  }

  return { busy, cancel, modal };
}

/** Delete a document after the app's confirmation, whatever its origin (a Developer's). */
function useRemove(reload: () => Promise<void>, onNotice: (text: NoticeText) => void) {
  const t = useTranslations("documents");
  const { confirm, modal } = useModal();
  const { busy, act } = useBusy(reload, onNotice);

  async function remove(d: Document) {
    const what = { type: d.type, number: d.number };
    const yes = await confirm({
      title: t("confirmRemove", what),
      message: t("removeHint"),
      confirmLabel: t("remove"),
      danger: true,
    });
    if (yes) await act(d.id, () => deletes.document(d.id), t("removed", what));
  }

  return { busy, remove, modal };
}

interface StateChipsProps {
  documents: Document[];
  nowMs: number;
  state: DocState | "";
  onState: (state: DocState | "") => void;
}

/** Semua, Aktif, Kedaluwarsa and the other states, each with its count. */
function StateChips({ documents, nowMs, state, onState }: StateChipsProps) {
  const t = useTranslations("documents");
  const states = documents.map((d) => docState(d, nowMs));
  return (
    <FilterChips
      label={t("filterLabel")}
      value={state}
      onValue={onState}
      options={[
        { id: "", label: t("filterAll"), count: documents.length },
        ...DOC_STATES.map((id) => ({
          id,
          label: t(`state.${id}`),
          count: states.filter((s) => s === id).length,
        })),
      ]}
    />
  );
}

/** The table of the documents in the picked state, and the chips that pick it. */
function useDocumentTable(documents: Document[], nowMs: number) {
  const t = useTranslations("documents");
  const [state, setState] = useState<DocState | "">("");
  const shown = documents.filter((d) => state === "" || docState(d, nowMs) === state);
  const table = useTable(shown, {
    columns: COLUMNS,
    label: (c) => t(`col.${c}`),
    value: VALUE,
    text: TEXT,
  });
  const onState = (next: DocState | "") => {
    setState(next);
    table.goTo(1);
  };
  return { table, filter: <StateChips {...{ documents, nowMs, state, onState }} /> };
}

/** Every document, one compact row each; a tap opens its detail, where an open one can be changed or cancelled by a role holding that action. */
export function DocumentList({ documents, can, reload, onNotice, ...props }: DocumentListProps) {
  const t = useTranslations("documents");
  const [opened, setOpened] = useState<Document | null>(null);
  const { busy, cancel, modal } = useCancel(reload, onNotice, () => setOpened(null));
  const removal = useRemove(reload, onNotice);
  const nowMs = browserClock.now().getTime();
  const { table, filter } = useDocumentTable(documents, nowMs);
  // what a row and the detail share
  const shared = {
    nowMs,
    can,
    busy: busy !== null || removal.busy !== null,
    onCancel: (d: Document) => void cancel(d),
    onEdit: (d: Document) => {
      setOpened(null); // the form takes its place
      props.onEdit(d);
    },
    onHistory: props.onHistory,
    onRemove: (d: Document) => {
      setOpened(null); // the confirmation takes its place
      void removal.remove(d);
    },
  };

  return (
    <>
      <DataTable
        title={t("listTitle")}
        count={t("count", { count: documents.length })}
        table={table}
        filter={filter}
        empty={documents.length === 0 ? t("empty") : null}
        add={can.buat ? { label: t("addTitle"), onClick: props.onAdd } : undefined}
      >
        {table.rows.map((d) => (
          <DocumentRow key={d.id} d={d} onOpen={setOpened} {...shared} />
        ))}
      </DataTable>
      {opened && <DocumentDetail d={opened} onClose={() => setOpened(null)} {...shared} />}
      {modal}
      {removal.modal}
    </>
  );
}
