"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { DataTable } from "@/components/data-table";
import { Notice, type NoticeText, ok } from "@/components/notice";
import { barrier, type BarrierRelay } from "@/lib/barrier";
import { useReasonText } from "@/lib/reasons";
import { useTable } from "@/lib/use-table";

const COLUMNS = ["lane", "relay", "status"] as const;
const VALUE: Record<(typeof COLUMNS)[number], (r: BarrierRelay) => string | number> = {
  lane: (r) => r.lane,
  relay: (r) => `${r.module} ${r.coil}`,
  status: (r) => state(r),
};

function state(r: BarrierRelay): "sim" | "ok" | "down" {
  if (r.ok === null) return "sim";
  return r.ok ? "ok" : "down";
}

interface RowProps {
  r: BarrierRelay;
  busy: string | null;
  onOpen: () => void;
}

/** A lane's relay, whether its module answers, and its button (none to click on a sim module). */
function BarrierRow({ r, busy, onOpen }: RowProps) {
  const t = useTranslations("barriers");
  return (
    <tr>
      <td>
        <strong>{r.lane}</strong>
      </td>
      <td>
        {t(`drivers.${r.driver}`)} · {r.module} · {t("channel", { n: r.coil })}
      </td>
      <td>
        {t(state(r))}
        {r.relays !== null && <div className="muted">{t("relays", { states: r.relays })}</div>}
      </td>
      <td className="actions">
        <button disabled={r.driver === "sim" || busy !== null} onClick={onOpen}>
          {busy === r.lane ? t("opening") : t("open")}
        </button>
      </td>
    </tr>
  );
}

/** Each lane's barrier relay from the edge config, and a button that clicks it once (barrier_pulse_ms) to try it. */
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

  async function open(lane: string) {
    setBusy(lane);
    try {
      await barrier.open(lane);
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
          <BarrierRow key={r.lane} r={r} busy={busy} onOpen={() => void open(r.lane)} />
        ))}
      </DataTable>
    </>
  );
}
