"use client";

import { useTranslations } from "next-intl";
import { useCallback, useState } from "react";

import { DataTable } from "@/components/data-table";
import { barrier, type LoopView } from "@/lib/barrier";
import { SECONDS } from "@/lib/format";
import { usePoll } from "@/lib/use-poll";
import { useTable } from "@/lib/use-table";

const POLL_MS = 500; // a truck rolling over the loop shows within half a second
const CHANGES_MAX = 50;

type Look = "occupied" | "clear" | "unreadable" | "none" | "waiting";
type Change = { lane: string; look: Look; at: string };

const CLASS: Record<Look, string> = {
  occupied: "tag warn",
  clear: "tag ok",
  unreadable: "tag bad",
  none: "tag",
  waiting: "tag info",
};

function lookOf(l: LoopView): Look {
  if (!l.sensor) return "none";
  if (l.unreadable) return "unreadable";
  return l.state ?? "waiting";
}

function LoopTag({ look }: { look: Look }) {
  const t = useTranslations("loops");
  return <span className={CLASS[look]}>{t(`look.${look}`)}</span>;
}

const COLUMNS = ["lane", "input", "status", "since"] as const;
const VALUE: Record<(typeof COLUMNS)[number], (l: LoopView) => string | number> = {
  lane: (l) => l.lane,
  input: (l) => l.loop_input,
  status: (l) => lookOf(l),
  since: (l) => l.since ?? "",
};

/** Each lane's loop and its changes since the tab opened (the edge keeps only the state). */
function useLoops() {
  const [changes, setChanges] = useState<Change[]>([]);
  const load = useCallback(async () => {
    const rows = await barrier.loops();
    setChanges((cs) => {
      const fresh = rows
        .filter((l) => l.sensor && l.since)
        .map((l) => ({ lane: l.lane, look: lookOf(l), at: l.since ?? "" }))
        .filter((c) => !cs.some((o) => o.lane === c.lane && o.at === c.at));
      return fresh.length ? [...fresh, ...cs].slice(0, CHANGES_MAX) : cs;
    });
    return rows;
  }, []);
  const [rows] = usePoll(load, POLL_MS);
  return { rows: rows ?? [], changes };
}

function ChangeList({ changes }: { changes: Change[] }) {
  const t = useTranslations("loops");
  const table = useTable(changes, {
    columns: ["time", "lane", "status"] as const,
    label: (c) => t(`col.${c}`),
    value: { time: (c) => c.at, lane: (c) => c.lane, status: (c) => c.look },
    text: (c) => c.lane,
  });
  return (
    <DataTable
      title={t("changesTitle")}
      count={t("count", { count: changes.length })}
      table={table}
      buttons={false}
      empty={changes.length === 0 ? t("changesEmpty") : null}
    >
      {table.rows.map((c) => (
        <tr key={`${c.lane} ${c.at}`}>
          <td className="nowrap">{SECONDS.format(new Date(c.at))}</td>
          <td>{c.lane}</td>
          <td>
            <LoopTag look={c.look} />
          </td>
        </tr>
      ))}
    </DataTable>
  );
}

/** Perangkat's tab Loop (Developer only): stand on or drive over a loop and watch it read here; read only. */
export function LoopsPanel() {
  const t = useTranslations("loops");
  const { rows, changes } = useLoops();
  const table = useTable(rows, {
    columns: COLUMNS,
    label: (c) => t(`col.${c}`),
    value: VALUE,
    text: (l) => [l.lane, l.module].join(" "),
  });
  return (
    <>
      <p className="muted">{t("subtitle")}</p>
      <DataTable
        title={t("listTitle")}
        count={t("count", { count: rows.length })}
        table={table}
        buttons={false}
        empty={rows.length === 0 ? t("empty") : null}
      >
        {table.rows.map((l) => (
          <tr key={l.lane}>
            <td>{l.lane}</td>
            <td className="nowrap">{l.sensor ? `${l.module} · ${l.loop_input}` : "-"}</td>
            <td>
              <LoopTag look={lookOf(l)} />
            </td>
            <td className="nowrap">{l.since ? SECONDS.format(new Date(l.since)) : "-"}</td>
          </tr>
        ))}
      </DataTable>
      <ChangeList changes={changes} />
    </>
  );
}
