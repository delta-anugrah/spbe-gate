"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { DialogEmpty, InfoDialog } from "@/components/dialog";
import { useModal } from "@/components/modal";
import { Loading } from "@/components/perta-pas-mark";
import { mayDo } from "@/components/views";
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
        {rows === null && <Loading text={t("title")} />}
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
