"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { DialogEmpty, InfoDialog } from "@/components/dialog";
import { useModal } from "@/components/modal";
import { fail, type NoticeText, ok } from "@/components/notice";
import { Loading } from "@/components/perta-pas-mark";
import { mayDo } from "@/components/may-open";
import type { Lane } from "@/lib/api";
import {
  barrier,
  type BarrierAction,
  barrierActions,
  type BarrierPortal,
  type EmergencyAction,
  type LoopView,
  noCloseRelay,
  portals,
} from "@/lib/barrier";
import type { BarrierChoice } from "@/lib/barrier-rules";
import { withoutLoop } from "@/lib/emergency";
import { usePortalLabel } from "@/lib/portal-label";
import { useReasonText } from "@/lib/reasons";
import { useMe } from "@/lib/use-switches";

type Result = { ok: boolean; text: string } | null;
type Step = { action: EmergencyAction; which: BarrierChoice; label: string };

/** Naik | Turun side by side, a row per barrier, then both at once (a Turun without its relay greyed out). */
function BarrierRows(props: {
  r: BarrierPortal;
  disabled: boolean;
  onPress: (step: Step) => void;
}) {
  const { r, disabled, onPress } = props;
  const t = useTranslations("emergency");
  const names = useTranslations("barriers");
  const rows = (["left", "right", "both"] as const)
    .map((w) => barrierActions(r).filter((a) => a.which === w))
    .filter((row) => row.length > 0);
  const step = (a: BarrierAction): Step => ({
    action: a.move,
    which: a.which,
    label: t(`buttons.${a.label}`),
  });
  return rows.map((row) => (
    <div key={row[0]!.which} className="emergency-row">
      {row.map((a) => (
        <button
          key={`${a.move}/${a.which}`}
          type="button"
          className={a.move === "open" ? "primary" : "danger"}
          disabled={disabled || noCloseRelay(r, a)}
          title={noCloseRelay(r, a) ? names("noCloseRelay") : undefined}
          onClick={() => onPress(step(a))}
        >
          <ButtonIcon name={a.move === "open" ? "barrierUp" : "barrierDown"} />
          {t(`buttons.${a.label}`)}
        </button>
      ))}
    </div>
  ));
}

/** Which barrier is which on a two-barrier portal, seen from above: 1 beside the RFID reader and plate camera, 2 across the road (Abel 2026-12-25). */
function BarrierMap() {
  const t = useTranslations("emergency.where");
  return (
    <figure className="barrier-map">
      <svg viewBox="0 0 120 84" aria-hidden="true">
        <rect className="road" x="0" y="22" width="120" height="40" />
        <path className="lane-line" d="M4 42h112" />
        <rect className="device" x="4" y="3" width="36" height="16" rx="3" />
        <path className="arm" d="M60 14v26M60 70V44" />
        <circle cx="60" cy="12" r="8" />
        <circle cx="60" cy="72" r="8" />
        <text x="60" y="15.5">
          1
        </text>
        <text x="60" y="75.5">
          2
        </text>
        <text className="small" x="22" y="15">
          {t("device")}
        </text>
      </svg>
      <figcaption>
        <strong>{t("title")}</strong>
        <span>{t("left")}</span>
        <span>{t("right")}</span>
      </figcaption>
    </figure>
  );
}

/** One portal: its name, its hold, its barrier buttons and, while held, Selesai darurat. */
function PortalRow(props: {
  r: BarrierPortal;
  name: string;
  disabled: boolean;
  onPress: (r: BarrierPortal, name: string, step: Step) => void;
}) {
  const { r, name, disabled, onPress } = props;
  const t = useTranslations("emergency");
  return (
    <section className="emergency-portal" aria-label={name}>
      <div className="emergency-portal-head">
        <strong>{name}</strong>
        {r.emergency.held && <span className="tag bad">{t("held")}</span>}
      </div>
      {!r.holdable && <p className="hint">{t("notHoldable")}</p>}
      {r.coils.length > 1 && <BarrierMap />}
      <BarrierRows r={r} disabled={disabled} onPress={(step) => onPress(r, name, step)} />
      {r.emergency.held && (
        <div className="actions">
          <button
            type="button"
            disabled={disabled}
            onClick={() =>
              onPress(r, name, { action: "end_hold", which: "both", label: t("endHold") })
            }
          >
            <ButtonIcon name="check" />
            {t("endHold")}
          </button>
        </div>
      )}
    </section>
  );
}

/** The portals and their loops, fetched when the dialog opens and after every press. */
function usePortals(onError: (text: string) => void) {
  const { errorText } = useReasonText();
  const [rows, setRows] = useState<BarrierPortal[] | null>(null);
  const [loops, setLoops] = useState<LoopView[]>([]);
  const reload = useCallback(
    () =>
      // no loop list (an older edge): every portal counts as without a loop, so Turun asks twice
      Promise.all([barrier.list(), barrier.loops().catch(() => [])])
        .then(([list, loopList]) => {
          setRows(portals(list));
          setLoops(loopList);
        })
        .catch((e: unknown) => {
          onError(errorText(e));
          setRows((r) => r ?? []);
        }),
    [errorText, onError],
  );
  useEffect(() => {
    void reload();
  }, [reload]);
  return { rows, loops, reload };
}

const CONFIRM: Record<EmergencyAction, "confirmOpen" | "confirmClose" | "confirmEnd"> = {
  open: "confirmOpen",
  close: "confirmClose",
  end_hold: "confirmEnd",
};

/** One press: its confirmation (twice for a Turun with no loop to read), the call, and its answer in the dialog. */
function usePress(onResult: (result: Result) => void) {
  const t = useTranslations("emergency");
  const { errorText } = useReasonText();
  const { confirm, modal } = useModal();
  const [busy, setBusy] = useState(false);
  const { rows, loops, reload } = usePortals(
    useCallback((text: string) => onResult({ ok: false, text }), [onResult]),
  );

  // a shared portal is driven through its first lane, as on Perangkat: the relays are the same
  async function press(r: BarrierPortal, name: string, step: Step) {
    const asked = await confirm({
      title: t("confirmTitle", { action: step.label, name }),
      message: t(CONFIRM[step.action]),
      confirmLabel: step.label,
      danger: step.action === "close",
    });
    if (!asked) return;
    // no loop to read: the edge cannot refuse, so the gate keeper looks first
    const looked =
      step.action !== "close" ||
      !withoutLoop(r.lanes, loops) ||
      (await confirm({
        title: t("noLoopTitle"),
        message: t("noLoopMessage"),
        confirmLabel: t("yes"),
        danger: true,
      }));
    if (!looked) return;
    setBusy(true);
    onResult(null);
    try {
      // reaching here past the second look on a lane without a loop is the confirmation the edge asks for
      const confirmNoLoop = step.action === "close" && withoutLoop(r.lanes, loops);
      await barrier.emergency(r.lane, {
        action: step.action,
        which: step.which,
        confirm_no_loop: confirmNoLoop,
      });
      const done =
        step.action === "end_hold" ? t("ended", { name }) : t("done", { action: step.label, name });
      onResult({ ok: true, text: done });
    } catch (e) {
      onResult({ ok: false, text: errorText(e) });
    } finally {
      setBusy(false);
      void reload();
    }
  }
  return { rows, busy, press, modal };
}

function EmergencyDialog({ onClose }: { onClose: () => void }) {
  const t = useTranslations("emergency");
  const portalLabel = usePortalLabel();
  const [result, setResult] = useState<Result>(null);
  const { rows, busy, press, modal } = usePress(setResult);

  return (
    <>
      <InfoDialog title={t("title")} sub={t("sub")} onClose={onClose} wide>
        {result && (
          <p className={result.ok ? "notice" : "notice warn"} role={result.ok ? "status" : "alert"}>
            {result.text}
          </p>
        )}
        {rows === null && <Loading />}
        {rows?.length === 0 && <DialogEmpty text={t("empty")} />}
        {rows?.map((r, i) => (
          <PortalRow
            key={r.lane}
            r={r}
            name={portalLabel(r.lanes, i + 1)}
            disabled={busy}
            onPress={(row, name, step) => void press(row, name, step)}
          />
        ))}
      </InfoDialog>
      {modal}
    </>
  );
}

/** Turun for the lane's portal, through the same press as Palang Darurat's. */
function LowerButton({ lane, onResult }: { lane: string; onResult: (result: Result) => void }) {
  const t = useTranslations("emergency");
  const portalLabel = usePortalLabel();
  const { rows, busy, press, modal } = usePress(onResult);
  const nth = rows?.findIndex((r) => r.lanes.includes(lane)) ?? -1;
  const r = rows?.[nth];
  const down = r && barrierActions(r).find((a) => a.move === "close" && a.which === "both");
  if (!r || !down) return null;
  const label = t(`buttons.${down.label}`);
  const step: Step = { action: "close", which: "both", label };
  return (
    <div className="acts">
      <button
        type="button"
        className="danger"
        disabled={busy}
        onClick={() => void press(r, portalLabel(r.lanes, nth + 1), step)}
      >
        <ButtonIcon name="barrierDown" />
        {label}
      </button>
      {modal}
    </div>
  );
}

/** The barrier is not known to be down and no pass has it raised: said in red, with Turun for a staff who may press it. Its answer goes to the page, as this line is gone while the barrier moves. */
export function BarrierUp(props: {
  lane: Lane;
  feature: string;
  onNotice: (text: NoticeText) => void;
}) {
  const { lane, feature, onNotice } = props;
  const t = useTranslations("emergency.up");
  const me = useMe();
  if (!lane.barrier_up || lane.barrier === "closed") return null;
  return (
    <div className="hold">
      <span role="alert">{t(lane.barrier)}</span>
      {me !== null && mayDo(me, feature, "barrier_emergency") && (
        <LowerButton
          lane={lane.lane}
          onResult={(r) => onNotice(r && (r.ok ? ok(r.text) : fail(r.text)))}
        />
      )}
    </div>
  );
}

/** The red Palang Darurat button in the gate page's header, for a staff holding the gate feature's barrier_emergency. */
export function EmergencyButton({ feature }: { feature: string }) {
  const t = useTranslations("emergency");
  const me = useMe();
  const [open, setOpen] = useState(false);
  if (me === null || !mayDo(me, feature, "barrier_emergency")) return null;
  return (
    <>
      <button type="button" className="danger emergency-button" onClick={() => setOpen(true)}>
        <ButtonIcon name="alert" />
        {t("button")}
      </button>
      {open && <EmergencyDialog onClose={() => setOpen(false)} />}
    </>
  );
}
