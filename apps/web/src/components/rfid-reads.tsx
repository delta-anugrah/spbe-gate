"use client";

import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { DataTable } from "@/components/data-table";
import { browserClock } from "@/lib/clock";
import { useReasonText } from "@/lib/reasons";
import {
  type ReaderLive,
  rfid,
  rssiText,
  type SeenTag,
  secondsAgo,
  type StrengthLevel,
  strengthLevel,
} from "@/lib/rfid";
import { usePoll } from "@/lib/use-poll";
import { useTable } from "@/lib/use-table";
import { Select } from "./inputs";

const LIVE_POLL_MS = 1000;
const WITH_PLATE = ["epc", "plate", "antenna", "strength", "count", "last"] as const;
const COLUMNS = WITH_PLATE.filter((c) => c !== "plate");
type Column = (typeof WITH_PLATE)[number];
const VALUE: Record<Exclude<Column, "plate">, (r: SeenTag) => string | number> = {
  epc: (r) => r.epc,
  antenna: (r) => r.antenna,
  strength: (r) => r.strength,
  count: (r) => r.count,
  last: (r) => r.last,
};
const TONE: Record<StrengthLevel, string> = { weak: "bad", medium: "warn", strong: "ok" };

/** How strongly a tag is read: Lemah, Sedang or Kuat with its %, and the dBm when the reader sends one. */
export function StrengthBadge({ strength, rssi }: { strength: number; rssi: number | null }) {
  const t = useTranslations("rfidReads");
  const level = strengthLevel(strength);
  const dbm = rssiText(rssi);
  return (
    <span>
      <span className={`tag ${TONE[level]}`} title={t("strength")}>
        {t(`level.${level}`)} {Math.round(strength)}%
      </span>
      {dbm && <small className="muted"> {dbm}</small>}
    </span>
  );
}

const loadLive = async () => ({ readers: await rfid.live(), at: browserClock.now().getTime() });

/** The running readers as the edge sees them, every second, and when that was asked. */
export function useRfidLive(): { readers: ReaderLive[]; at: number } | null {
  return usePoll(loadLive, LIVE_POLL_MS)[0];
}

/** How a reader is doing: off (disabled), connecting (not running yet), connected, or why not. */
export function ReaderState({ enabled, live }: { enabled: boolean; live?: ReaderLive }) {
  const t = useTranslations("rfidReaders");
  const { fault } = useReasonText();
  if (!enabled) return <span className="tag">{t("status.off")}</span>;
  if (live?.connected) return <span className="tag ok">{t("status.connected")}</span>;
  if (live?.error) return <span className="tag bad">{fault("rfid", live.error)}</span>;
  return <span className="tag warn">{t("status.starting")}</span>;
}

interface ReaderPickProps {
  readers: { code: string; name: string; enabled: boolean }[];
  code: string | null;
  onCode: (code: string) => void;
  live?: ReaderLive;
}

/** Which reader's tags to show, and how it is doing. */
export function ReaderPick({ readers, code, onCode, live }: ReaderPickProps) {
  const t = useTranslations("rfidReaders");
  const picked = readers.find((r) => r.code === code);
  return (
    <span className="row-tools">
      <Select aria-label={t("reader")} value={code ?? ""} onValue={(v) => onCode(v)}>
        {readers.map((r) => (
          <option key={r.code} value={r.code}>
            {r.code} · {r.name}
          </option>
        ))}
      </Select>
      {picked && <ReaderState enabled={picked.enabled} live={live} />}
    </span>
  );
}

interface RfidReadsProps {
  title: string;
  reads: SeenTag[];
  now: number; // when the reads were asked, for "n s ago"
  tools?: ReactNode;
  action?: (read: SeenTag) => ReactNode; // a last column per tag
  plateOf?: (epc: string) => string; // a Plat column after the EPC
}

/** The tags a reader read in the last 30 s, the latest first. */
export function RfidReads({ title, reads, now, tools, action, plateOf }: RfidReadsProps) {
  const t = useTranslations("rfidReads");
  const plate = (r: SeenTag) => plateOf?.(r.epc) ?? "";
  const table = useTable<SeenTag, Column>(reads, {
    columns: plateOf ? WITH_PLATE : COLUMNS,
    label: (c) => t(c),
    value: { ...VALUE, plate },
    text: (r) => `${r.epc} ${plate(r)}`,
  });
  return (
    <DataTable
      title={title}
      table={table}
      tools={tools}
      buttons={action !== undefined}
      empty={reads.length === 0 ? t("empty") : null}
    >
      {table.rows.map((r) => (
        <tr key={r.epc}>
          <td>
            <span className="epc">{r.epc}</span>
          </td>
          {plateOf && <td>{plate(r)}</td>}
          <td>{r.antenna}</td>
          <td>
            <StrengthBadge strength={r.strength} rssi={r.rssi} />
          </td>
          <td>{r.count}</td>
          <td>{t("ago", { s: secondsAgo(r.last, now) })}</td>
          {action && <td className="actions">{action(r)}</td>}
        </tr>
      ))}
    </DataTable>
  );
}
