"use client";

import { useTranslations } from "next-intl";

import { ButtonIcon } from "@/components/button-icon";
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

/** "Bacakan" per read: the plate now spelled aloud (null: none) and the press. */
export type Speak = { playing: string | null; onSpeak: (plate: string) => void };

/** The plates read since the page opened, newest first; with `speak`, each plate has a "Bacakan" button. */
export function ReadList({ reads, speak }: { reads: PlateCapture[]; speak?: Speak }) {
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
      buttons={speak !== undefined}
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
          {speak ? (
            <td className="actions">
              <button
                type="button"
                aria-pressed={speak.playing === c.plate}
                onClick={() => speak.onSpeak(c.plate)}
              >
                <ButtonIcon name={speak.playing === c.plate ? "stop" : "sound"} />
                {speak.playing === c.plate ? t("speakStop") : t("speak")}
              </button>
            </td>
          ) : null}
        </tr>
      ))}
    </DataTable>
  );
}
