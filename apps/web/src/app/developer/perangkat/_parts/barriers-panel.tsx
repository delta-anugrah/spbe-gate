"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { DataTable } from "@/components/data-table";
import { Notice, type NoticeText, ok } from "@/components/notice";
import { barrier, type BarrierRelay } from "@/lib/barrier";
import type { BarrierChoice } from "@/lib/barrier-rules";
import { useReasonText } from "@/lib/reasons";
import { useTable } from "@/lib/use-table";

const COLUMNS = ["lane", "relay", "status"] as const;
const VALUE: Record<(typeof COLUMNS)[number], (r: BarrierRelay) => string | number> = {
  lane: (r) => r.lane,
  relay: (r) => `${r.module} ${r.coils.join(" ")}`,
  status: (r) => state(r),
};
// a two-barrier lane's buttons; a one-barrier lane has one, which opens its only barrier
const TWO: readonly BarrierChoice[] = ["left", "right", "both"];
const ONE: readonly BarrierChoice[] = ["both"];

function state(r: BarrierRelay): "sim" | "ok" | "down" {
  if (r.ok === null) return "sim";
  return r.ok ? "ok" : "down";
}

const key = (lane: string, which: BarrierChoice) => `${lane}/${which}`;

/** "relay 1" on a one-barrier lane, "Kiri relay 1 · Kanan relay 3" on a two-barrier one. */
function CoilText({ coils }: { coils: number[] }) {
  const t = useTranslations("barriers");
  const [left, right] = coils;
  if (right === undefined) return <>{t("channel", { n: left ?? "-" })}</>;
  return <>{t("coils", { left: left ?? "-", right })}</>;
}

interface RowProps {
  r: BarrierRelay;
  busy: string | null;
  onOpen: (which: BarrierChoice) => void;
}

/** A lane's relays, whether its module answers, and its buttons (none to click on a sim module). */
function BarrierRow({ r, busy, onOpen }: RowProps) {
  const t = useTranslations("barriers");
  const choices = r.coils[1] === undefined ? ONE : TWO;
  return (
    <tr>
      <td>
        <strong>{r.lane}</strong>
      </td>
      <td>
        {t(`drivers.${r.driver}`)} · {r.module} · <CoilText coils={r.coils} />
      </td>
      <td>
        {t(state(r))}
        {r.relays !== null && <div className="muted">{t("relays", { states: r.relays })}</div>}
      </td>
      <td className="actions">
        {choices.map((which) => (
          <button
            key={which}
            disabled={r.driver === "sim" || busy !== null}
            onClick={() => onOpen(which)}
          >
            {busy === key(r.lane, which)
              ? t("opening")
              : t(choices === ONE ? "open" : `open_${which}`)}
          </button>
        ))}
      </td>
    </tr>
  );
}

/** Each lane's barrier relays from the edge config, and buttons that click them once (barrier_pulse_ms) to try them. */
export function BarriersPanel() {
  const t = useTranslations("barriers");
  const { errorText } = useReasonText();
  const [relays, setRelays] = useState<BarrierRelay[]>([]);
  const [notice, setNotice] = useState<NoticeText>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const onError = useCallback((e: unknown) => setNotice(errorText(e)), [errorText]);
  const reload = useCallback(() => barrier.list().then(setRelays).catch(onError), [onError]);
  const table = useTable(relays, {
    columns: COLUMNS,
    label: (c) => t(`col.${c}`),
    value: VALUE,
    text: (r) => [r.lane, r.module].join(" "),
  });

  useEffect(() => {
    void reload();
  }, [reload]);

  async function open(lane: string, which: BarrierChoice) {
    setBusy(key(lane, which));
    try {
      await barrier.open(lane, which);
      setNotice(ok(t("opened", { lane })));
    } catch (e) {
      onError(e);
    } finally {
      setBusy(null);
      void reload();
    }
  }

  return (
    <>
      <Notice text={notice} />
      <p className="muted">{t("subtitle")}</p>
      <DataTable
        title={t("listTitle")}
        count={t("count", { count: relays.length })}
        table={table}
        empty={relays.length === 0 ? t("empty") : null}
      >
        {table.rows.map((r) => (
          <BarrierRow key={r.lane} r={r} busy={busy} onOpen={(which) => void open(r.lane, which)} />
        ))}
      </DataTable>
    </>
  );
}
