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
  type Esp32Access,
  portalNumber,
  portals,
  sharedClose,
} from "@/lib/barrier";
import type { BarrierChoice } from "@/lib/barrier-rules";
import { timeOf } from "@/lib/format";
import { useReasonText } from "@/lib/reasons";
import { useTable } from "@/lib/use-table";

import { Esp32TrafficPanel } from "./esp32-traffic";
import { RelayForms } from "./relay-form";

const COLUMNS = ["lane", "relay", "status"] as const;
const VALUE: Record<(typeof COLUMNS)[number], (r: BarrierPortal) => string | number> = {
  lane: (r) => r.lanes.join(" "),
  relay: (r) => `${r.module} ${[...r.coils, ...r.close_coils].join(" ")}`,
  status: (r) => state(r),
};

interface Action {
  which: BarrierChoice;
  move: BarrierMove;
  label:
    | "left_up"
    | "left_down"
    | "right_up"
    | "right_down"
    | "both_up"
    | "both_down"
    | "raise"
    | "lower";
}
// a two-barrier lane raises or lowers each side, or both at once; a one-barrier lane its only barrier ("both")
const TWO: readonly Action[] = [
  { which: "left", move: "open", label: "left_up" },
  { which: "left", move: "close", label: "left_down" },
  { which: "right", move: "open", label: "right_up" },
  { which: "right", move: "close", label: "right_down" },
  { which: "both", move: "open", label: "both_up" },
  { which: "both", move: "close", label: "both_down" },
];
// one lowering relay for both barriers (close_coils [3, 3]): a single "both down"
const SHARED: readonly Action[] = [
  { which: "left", move: "open", label: "left_up" },
  { which: "right", move: "open", label: "right_up" },
  { which: "both", move: "open", label: "both_up" },
  { which: "both", move: "close", label: "both_down" },
];
const ONE: readonly Action[] = [
  { which: "both", move: "open", label: "raise" },
  { which: "both", move: "close", label: "lower" },
];

function state(r: BarrierRelay): "sim" | "ok" | "offline" {
  if (r.ok === null) return "sim";
  return r.ok ? "ok" : "offline";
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
  if (sharedClose(r))
    return (
      <>
        {t("left")}: {t("relay_up", { up: r.coils[0]! })} · {t("right")}:{" "}
        {t("relay_up", { up: r.coils[1] })} · {t("relay_shared_down", { down: r.close_coils[0]! })}
      </>
    );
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
  const actions = r.coils[1] === undefined ? ONE : sharedClose(r) ? SHARED : TWO;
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

/** "Tertutup", or until when it is open and step by step how to reach the ESP32 (easy to forget). */
function Esp32State({ access }: { access: Esp32Access }) {
  const t = useTranslations("barriers");
  const target = access.target ?? "-";
  if (!access.active || access.until === null)
    return <p>{t("esp32Off", { target, url: access.url })}</p>;
  return (
    <>
      <p>
        <strong>{t("esp32On", { until: timeOf(access.until) })}</strong>
      </p>
      <ol>
        <li>{t("esp32Step1")}</li>
        <li>
          {t("esp32Step2")}
          <a href={access.url} target="_blank" rel="noreferrer">
            {access.url}
          </a>
        </li>
        <li>{t("esp32Step3", { target })}</li>
        <li>{t("esp32Step4")}</li>
        <li>{t("esp32Step5", { until: timeOf(access.until) })}</li>
      </ol>
    </>
  );
}

/** The ESP32 bridge: the hotspot keeps its clients apart, so a tablet or laptop reaches the relay board through the PC, for 60 minutes. */
function Esp32AccessRow() {
  const t = useTranslations("barriers");
  const { errorText } = useReasonText();
  const [access, setAccess] = useState<Esp32Access | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<NoticeText>(null);
  const onError = useCallback((e: unknown) => setNotice(errorText(e)), [errorText]);

  useEffect(() => {
    barrier.esp32Access().then(setAccess).catch(onError);
  }, [onError]);

  async function set(on: boolean) {
    setBusy(true);
    try {
      setAccess(await barrier.setEsp32Access(on));
      setNotice(ok(t(on ? "esp32Opened" : "esp32Closed")));
    } catch (e) {
      onError(e);
    } finally {
      setBusy(false);
    }
  }

  if (!access?.available) return null; // no ESP32 relay on this gate
  return (
    <section>
      <Notice text={notice} />
      <h3>{t("esp32Title")}</h3>
      <p className="muted">{t("esp32Hint")}</p>
      <Esp32State access={access} />
      <div className="actions">
        <button className="primary" disabled={busy} onClick={() => void set(true)}>
          {t(access.active ? "esp32Renew" : "esp32Open")}
        </button>
        {access.active && (
          <button disabled={busy} onClick={() => void set(false)}>
            {t("esp32Close")}
          </button>
        )}
      </div>
    </section>
  );
}

/** The Palang tab's rows, one per portal, and how to fetch them again. */
function usePortals(onError: (e: unknown) => void) {
  const [relays, setRelays] = useState<BarrierPortal[]>([]);
  const reload = useCallback(
    async () => barrier.list().then(portals).then(setRelays).catch(onError),
    [onError],
  );
  useEffect(() => {
    void reload();
  }, [reload]);
  return { relays, reload };
}

/** Each lane's barrier relays from the edge config, and buttons that click a raise or lower relay once (barrier_pulse_ms) to try it. */
function BarrierRelays() {
  const t = useTranslations("barriers");
  const { errorText } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const onError = useCallback((e: unknown) => setNotice(errorText(e)), [errorText]);
  const { relays, reload } = usePortals(onError);
  const table = useTable(relays, {
    columns: COLUMNS,
    label: (c) => t(`col.${c}`),
    value: VALUE,
    text: (r) => [...r.lanes, r.module].join(" "),
  });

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
      <RelayForms
        rows={relays.map((r, i) => ({ r, name: portalLabel(t, r.lanes, i + 1) }))}
        reload={reload}
        onNotice={setNotice}
        onError={onError}
      />
    </>
  );
}

export function BarriersPanel() {
  return (
    <>
      <BarrierRelays />
      <Esp32AccessRow />
      <Esp32TrafficPanel />
    </>
  );
}
