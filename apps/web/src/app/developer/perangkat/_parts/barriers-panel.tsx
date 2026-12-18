"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { DataTable } from "@/components/data-table";
import { Notice, type NoticeText, ok } from "@/components/notice";
import {
  barrier,
  type BarrierMove,
  type BarrierPortal,
  type BarrierRelay,
  portalNumber,
  portals,
} from "@/lib/barrier";
import type { BarrierChoice } from "@/lib/barrier-rules";
import { useReasonText } from "@/lib/reasons";
import { useTable } from "@/lib/use-table";

const COLUMNS = ["lane", "relay", "status"] as const;
const VALUE: Record<(typeof COLUMNS)[number], (r: BarrierPortal) => string | number> = {
  lane: (r) => r.lanes.join(" "),
  relay: (r) => `${r.module} ${[...r.coils, ...r.close_coils].join(" ")}`,
  status: (r) => state(r),
};

interface Action {
  which: BarrierChoice;
  move: BarrierMove;
  label: "left_up" | "left_down" | "right_up" | "right_down" | "raise" | "lower";
}
// a two-barrier lane raises or lowers each side; a one-barrier lane its only barrier ("both")
const TWO: readonly Action[] = [
  { which: "left", move: "open", label: "left_up" },
  { which: "left", move: "close", label: "left_down" },
  { which: "right", move: "open", label: "right_up" },
  { which: "right", move: "close", label: "right_down" },
];
const ONE: readonly Action[] = [
  { which: "both", move: "open", label: "raise" },
  { which: "both", move: "close", label: "lower" },
];

function state(r: BarrierRelay): "sim" | "ok" | "down" {
  if (r.ok === null) return "sim";
  return r.ok ? "ok" : "down";
}

const key = (lane: string, a: Action) => `${lane}/${a.move}/${a.which}`;

/** "naik 1, turun 2" on a one-barrier lane, "Palang 1: naik 1, turun 2 · Palang 2: naik 3, turun 4" on a two-barrier one. */
function RelayText({ r }: { r: BarrierRelay }) {
  const t = useTranslations("barriers");
  const side = (i: number) => {
    const up = r.coils[i] ?? "-";
    const down = r.close_coils[i];
    return down === undefined ? t("relay_up", { up }) : t("relay_up_down", { up, down });
  };
  if (r.coils[1] === undefined) return <>{side(0)}</>;
  return (
    <>
      {t("left")}: {side(0)} · {t("right")}: {side(1)}
    </>
  );
}

type BarriersT = ReturnType<typeof useTranslations<"barriers">>;

/** "Gate 1 (masuk & keluar)" for a portal IN-1 and OUT-1 share, else "Palang n" by its place in the edge config. */
function portalLabel(t: BarriersT, lanes: string[], nth: number): string {
  const n = portalNumber(lanes);
  return lanes.length > 1 && n !== null ? t("shared", { n }) : t("single", { n: nth });
}

function PortalName({ lanes, nth }: { lanes: string[]; nth: number }) {
  const t = useTranslations("barriers");
  return <strong>{portalLabel(t, lanes, nth)}</strong>;
}

interface RowProps {
  r: BarrierPortal;
  nth: number;
  busy: string | null;
  onMove: (r: BarrierPortal, a: Action) => Promise<void>;
}

/** A lane's (or a shared portal's) relays, whether its module answers, and its buttons (none to click on a sim module). */
function BarrierRow({ r, nth, busy, onMove }: RowProps) {
  const t = useTranslations("barriers");
  const actions = r.coils[1] === undefined ? ONE : TWO;
  // every button shows; one without its relay (a lowering relay not set in io.close_coils) is greyed out
  const noRelay = (a: Action) =>
    a.move === "close" && r.close_coils[a.which === "right" ? 1 : 0] === undefined;
  return (
    <tr>
      <td>
        <PortalName lanes={r.lanes} nth={nth} />
      </td>
      <td>
        {t(`drivers.${r.driver}`)} · {r.module} · <RelayText r={r} />
      </td>
      <td>
        {t(state(r))}
        {r.relays !== null && <div className="muted">{t("relays", { states: r.relays })}</div>}
      </td>
      <td className="actions">
        {actions.map((a) => (
          <button
            key={key(r.lane, a)}
            className={a.move === "open" ? "primary" : undefined}
            disabled={r.driver === "sim" || busy !== null || noRelay(a)}
            title={noRelay(a) ? t("noCloseRelay") : undefined}
            onClick={() => void onMove(r, a)}
          >
            {busy === key(r.lane, a) ? t(a.move === "open" ? "opening" : "closing") : t(a.label)}
          </button>
        ))}
      </td>
    </tr>
  );
}

/** Each lane's barrier relays from the edge config, and buttons that click a raise or lower relay once (barrier_pulse_ms) to try it. */
export function BarriersPanel() {
  const t = useTranslations("barriers");
  const { errorText } = useReasonText();
  const [relays, setRelays] = useState<BarrierPortal[]>([]);
  const [notice, setNotice] = useState<NoticeText>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const onError = useCallback((e: unknown) => setNotice(errorText(e)), [errorText]);
  const reload = useCallback(
    () => barrier.list().then(portals).then(setRelays).catch(onError),
    [onError],
  );
  const table = useTable(relays, {
    columns: COLUMNS,
    label: (c) => t(`col.${c}`),
    value: VALUE,
    text: (r) => [...r.lanes, r.module].join(" "),
  });

  useEffect(() => {
    void reload();
  }, [reload]);

  // a shared portal is driven through its first lane: the relays are the same
  async function move(r: BarrierPortal, a: Action) {
    setBusy(key(r.lane, a));
    try {
      await barrier.move(r.lane, a.move, a.which);
      const name = portalLabel(t, r.lanes, relays.indexOf(r) + 1);
      setNotice(ok(t(a.move === "open" ? "opened" : "closed", { name })));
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
          <BarrierRow key={r.lane} r={r} nth={relays.indexOf(r) + 1} busy={busy} onMove={move} />
        ))}
      </DataTable>
    </>
  );
}
