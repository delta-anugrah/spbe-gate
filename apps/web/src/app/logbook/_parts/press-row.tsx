"use client";

import { useTranslations } from "next-intl";

import { DataTable } from "@/components/data-table";
import { timeOf } from "@/lib/format";
import type { LogPress } from "@/lib/logbook";
import { useTable } from "@/lib/use-table";

import { PRESS_COLUMNS } from "./log-columns";
import { pressText } from "./press";
import { usePressSay } from "./step-text";

/** The day's barrier presses by hand (Palang Darurat, Perangkat), each in words with who pressed and why. */
export function PressTable({ presses }: { presses: LogPress[] }) {
  const t = useTranslations("logbook");
  const say = usePressSay();
  const text = (p: LogPress) => pressText(say, p.payload, p.staff);
  const table = useTable(presses, {
    columns: PRESS_COLUMNS,
    label: (c) => t(`col.${c}`),
    value: { time: (p) => p.ts, lane: (p) => p.lane, event: text },
    text: (p) => `${p.lane} ${text(p)}`,
  });
  return (
    <DataTable
      title={t("pressesTitle")}
      count={t("pressesCount", { count: presses.length })}
      table={table}
      empty={presses.length === 0 ? t("attemptsEmpty") : null}
    >
      {table.rows.map((p) => (
        <tr key={p.id}>
          <td className="nowrap">
            <b>{timeOf(p.ts)}</b>
          </td>
          <td className="nowrap">{p.lane}</td>
          <td>{text(p)}</td>
        </tr>
      ))}
    </DataTable>
  );
}
