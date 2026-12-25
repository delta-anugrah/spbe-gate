"use client";

import { useTranslations } from "next-intl";

import { DataTable } from "@/components/data-table";
import { useModal } from "@/components/modal";
import { ReaderState } from "@/components/rfid-reads";
import { RowMenu } from "@/components/row-menu";
import { type ReaderLive, type RfidReader, rfid } from "@/lib/rfid";
import { useBusy } from "@/lib/use-busy";
import { useTable } from "@/lib/use-table";
import type { NoticeText } from "@/components/notice";
import { rowOpen } from "@/lib/row-open";

const COLUMNS = ["code", "name", "address", "status", "antennas"] as const;
const address = (r: RfidReader) => `${r.host}:${r.port}`;
const VALUE: Record<(typeof COLUMNS)[number], (r: RfidReader) => string | number> = {
  code: (r) => r.code,
  name: (r) => r.name,
  address,
  status: (r) => (r.enabled ? 1 : 0),
  antennas: (r) => r.antennas.length,
};

/** The firmware and the power the reader itself reports, when it does (Electron). */
function ReaderReport({ live }: { live?: ReaderLive }) {
  const t = useTranslations("rfidReaders");
  const parts = [
    live?.firmware ? t("firmware", { v: live.firmware }) : null,
    typeof live?.power_dbm === "number" ? t("powerNow", { dbm: live.power_dbm }) : null,
  ].filter((p) => p !== null);
  return parts.length > 0 ? <small className="muted"> {parts.join(" · ")}</small> : null;
}

interface ReaderRowProps {
  r: RfidReader;
  live?: ReaderLive;
  busy: boolean;
  onEdit: () => void;
  onRemove: () => void;
}

/** A reader: where it is, how it is doing, which lane each antenna serves. */
function ReaderRow({ r, live, busy, onEdit, onRemove }: ReaderRowProps) {
  const t = useTranslations("rfidReaders");
  const antennas = r.antennas
    .map((a) => t("antennaTo", { n: a.antenna, to: a.lane_code ?? t("desk") }))
    .join(" · ");
  return (
    <tr {...rowOpen(onEdit)}>
      <td>
        <span className="epc">{r.code}</span>
      </td>
      <td>
        <strong>{r.name}</strong>
      </td>
      <td>
        {address(r)} · {t(`drivers.${r.driver}`)}
      </td>
      <td>
        <ReaderState enabled={r.enabled} live={live} />
        <ReaderReport live={live} />
      </td>
      <td>{antennas}</td>
      <td className="actions">
        <RowMenu
          name={r.name}
          disabled={busy}
          items={[
            { label: t("edit"), icon: "edit", onSelect: onEdit },
            { label: t("remove"), icon: "trash", danger: true, onSelect: onRemove },
          ]}
        />
      </td>
    </tr>
  );
}

interface ReaderListProps {
  readers: RfidReader[];
  live: ReaderLive[];
  reload: () => Promise<void>;
  onNotice: (text: NoticeText) => void;
  onAdd: () => void;
  onEdit: (reader: RfidReader) => void;
}

/** The readers set for this site; a deleted one the edge drops within seconds. */
export function ReaderList({ readers, live, reload, onNotice, onAdd, onEdit }: ReaderListProps) {
  const t = useTranslations("rfidReaders");
  const { confirm, modal } = useModal();
  const { busy, act } = useBusy(reload, onNotice);
  const table = useTable(readers, {
    columns: COLUMNS,
    label: (c) => t(`col.${c}`),
    value: VALUE,
    text: (r) => [r.code, r.name, address(r)].join(" "),
  });
  async function remove(r: RfidReader) {
    const title = t("confirmRemove", { code: r.code });
    const ok = await confirm({
      title,
      message: t("removeHint"),
      confirmLabel: t("remove"),
      danger: true,
    });
    if (ok) await act(r.id, () => rfid.remove(r.id), t("removed", { code: r.code }));
  }
  return (
    <>
      <DataTable
        title={t("listTitle")}
        count={t("count", { count: readers.length })}
        table={table}
        empty={readers.length === 0 ? t("empty") : null}
        add={{ label: t("addTitle"), onClick: onAdd }}
      >
        {table.rows.map((r) => (
          <ReaderRow
            key={r.id}
            r={r}
            live={live.find((l) => l.code === r.code)}
            busy={busy !== null}
            onEdit={() => onEdit(r)}
            onRemove={() => void remove(r)}
          />
        ))}
      </DataTable>
      {modal}
    </>
  );
}
