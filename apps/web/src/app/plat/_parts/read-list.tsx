"use client";

import { useTranslations } from "next-intl";

import { DataTable } from "@/components/data-table";
import type { PlateCapture } from "@/lib/api";
import { SECONDS } from "@/lib/format";
import { useTable } from "@/lib/use-table";

import { CONF_DIGITS, VehicleMatch } from "./capture-view";

const COLUMNS = ["time", "plate", "conf", "raw", "vehicle"] as const;

const VALUE: Record<(typeof COLUMNS)[number], (c: PlateCapture) => string | number> = {
  time: (c) => c.at,
  plate: (c) => c.plate,
  conf: (c) => c.conf,
  raw: (c) => c.raw_text,
  vehicle: (c) => c.vehicle?.company ?? "",
};

const TEXT = (c: PlateCapture) => [c.plate, c.raw_text, c.vehicle?.company ?? ""].join(" ");

/** The plates read since the page opened, newest first. */
export function ReadList({ reads }: { reads: PlateCapture[] }) {
  const t = useTranslations("plate");
  const table = useTable(reads, {
    columns: COLUMNS,
    label: (c) => t(`col.${c}`),
    value: VALUE,
    text: TEXT,
  });
  return (
    <DataTable
      title={t("readsTitle")}
      count={t("readsCount", { count: reads.length })}
      table={table}
      buttons={false}
      empty={reads.length === 0 ? t("readsEmpty") : null}
    >
      {table.rows.map((c) => (
        <tr key={c.at}>
          <td className="nowrap">{SECONDS.format(new Date(c.at))}</td>
          <td>
            <span className="plate small">{c.plate}</span>
          </td>
          <td className="nowrap">{c.conf.toFixed(CONF_DIGITS)}</td>
          <td className="nowrap">{c.raw_text}</td>
          <td>
            <VehicleMatch capture={c} />
          </td>
        </tr>
      ))}
    </DataTable>
  );
}
