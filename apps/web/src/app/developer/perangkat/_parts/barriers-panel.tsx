"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { DataTable } from "@/components/data-table";
import { Notice, type NoticeText, ok } from "@/components/notice";
import {
  barrier,
  type BarrierAction,
  barrierActions,
  type BarrierPortal,
  type BarrierRelay,
  type Esp32Access,
  type LoopView,
  noCloseRelay,
  portals,
  sharedClose,
} from "@/lib/barrier";
import { withoutLoop } from "@/lib/emergency";
import { useModal } from "@/components/modal";
import { timeOf } from "@/lib/format";
import { usePortalLabel } from "@/lib/portal-label";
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

function state(r: BarrierRelay): "sim" | "ok" | "offline" {
  if (r.ok === null) return "sim";
  return r.ok ? "ok" : "offline";
}

const key = (lane: string, a: BarrierAction) => `${lane}/${a.move}/${a.which}`;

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

function PortalName({ lanes, nth }: { lanes: string[]; nth: number }) {
  return <strong>{usePortalLabel()(lanes, nth)}</strong>;
}

interface RowProps {
  r: BarrierPortal;
  nth: number;
  busy: string | null;
  onMove: (r: BarrierPortal, a: BarrierAction) => Promise<void>;
}

/** A lane's (or a shared portal's) relays, whether its module answers, and its buttons (none to click on a sim module). */
function BarrierRow({ r, nth, busy, onMove }: RowProps) {
  const t = useTranslations("barriers");
  // every button shows; one without its relay (a lowering relay not set in io.close_coils) is greyed out
  const noRelay = (a: BarrierAction) => noCloseRelay(r, a);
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
        {r.emergency.held && <div className="tag bad">{t("emergencyHeld")}</div>}
      </td>
      <td className="actions">
        {barrierActions(r).map((a) => (
          <button
            key={key(r.lane, a)}
            className={a.move === "open" ? "primary" : undefined}
            disabled={r.driver === "sim" || busy !== null || noRelay(a)}
            title={noRelay(a) ? t("noCloseRelay") : undefined}
            onClick={() => void onMove(r, a)}
          >
            <ButtonIcon name={a.move === "open" ? "barrierUp" : "barrierDown"} />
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
  const { errorNotice } = useReasonText();
  const [access, setAccess] = useState<Esp32Access | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<NoticeText>(null);
  const onError = useCallback((e: unknown) => setNotice(errorNotice(e)), [errorNotice]);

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
          <ButtonIcon name="unlock" />
          {t(access.active ? "esp32Renew" : "esp32Open")}
        </button>
        {access.active && (
          <button disabled={busy} onClick={() => void set(false)}>
            <ButtonIcon name="lock" />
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
  const [loops, setLoops] = useState<LoopView[]>([]);
  const reload = useCallback(
    async () =>
      // no loop list (an older edge): every portal counts as without a loop, so Turun asks twice
      Promise.all([barrier.list(), barrier.loops().catch(() => [])])
        .then(([list, loopList]) => {
          setRelays(portals(list));
          setLoops(loopList);
        })
        .catch(onError),
    [onError],
  );
  useEffect(() => {
    void reload();
  }, [reload]);
  return { relays, loops, reload };
}

/** One press on the Palang tab: a Turun where a lane reads no loop asks first and says so to the edge, then its answer in the notice. */
function useMove(
  { relays, loops, reload }: ReturnType<typeof usePortals>,
  onNotice: (text: NoticeText) => void,
  onError: (e: unknown) => void,
) {
  const t = useTranslations("barriers");
  const e = useTranslations("emergency");
  const portalLabel = usePortalLabel();
  const { confirm, modal } = useModal();
  const [busy, setBusy] = useState<string | null>(null);
  const look = () =>
    confirm({
      title: e("noLoopTitle"),
      message: e("noLoopMessage"),
      confirmLabel: e("yes"),
      danger: true,
    });

  // a shared portal is driven through its first lane: the relays are the same
  async function move(r: BarrierPortal, a: BarrierAction) {
    // a lane without a loop: the edge cannot refuse, so the staff looks first and the close says so
    const blind = a.move === "close" && withoutLoop(r.lanes, loops);
    if (blind && !(await look())) return;
    setBusy(key(r.lane, a));
    try {
      await barrier.move(r.lane, a.move, a.which, blind);
      const name = portalLabel(r.lanes, relays.indexOf(r) + 1);
      onNotice(ok(t(a.move === "open" ? "opened" : "closed", { name })));
    } catch (err) {
      onError(err);
    } finally {
      setBusy(null);
      void reload();
    }
  }
  return { busy, move, modal };
}

/** Each lane's barrier relays from the edge config, and buttons that click a raise or lower relay once (barrier_pulse_ms) to try it. */
function BarrierRelays() {
  const t = useTranslations("barriers");
  const { errorNotice } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const onError = useCallback((e: unknown) => setNotice(errorNotice(e)), [errorNotice]);
  const found = usePortals(onError);
  const { relays, reload } = found;
  const portalLabel = usePortalLabel();
  const { busy, move, modal } = useMove(found, setNotice, onError);
  const table = useTable(relays, {
    columns: COLUMNS,
    label: (c) => t(`col.${c}`),
    value: VALUE,
    text: (r) => [...r.lanes, r.module].join(" "),
  });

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
        rows={relays.map((r, i) => ({ r, name: portalLabel(r.lanes, i + 1) }))}
        reload={reload}
        onNotice={setNotice}
        onError={onError}
      />
      {modal}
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
