"use client";

import { useTranslations } from "next-intl";

import { DataTable } from "@/components/data-table";
import type { PlateCapture } from "@/lib/api";
import { SECONDS } from "@/lib/format";

import { CONF_DIGITS, VehicleMatch } from "./capture-view";

const COLUMNS = ["time", "plate", "conf", "raw", "vehicle"] as const;

/** The plates read since the page opened, newest first. */
export function ReadList({ reads }: { reads: PlateCapture[] }) {
  const t = useTranslations("plate");
  return (
    <DataTable
      title={t("readsTitle")}
      count={t("readsCount", { count: reads.length })}
      columns={COLUMNS.map((c) => t(`col.${c}`))}
      buttons={false}
      empty={reads.length === 0 ? t("readsEmpty") : null}
    >
      {reads.map((c) => (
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
