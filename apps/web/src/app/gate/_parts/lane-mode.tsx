"use client";

import { useTranslations } from "next-intl";

import { ButtonIcon } from "@/components/button-icon";
import type { Lane } from "@/lib/api";
import { LANE_MODES, laneMode, manualBanner, scanButton } from "@/lib/lane-mode";

import type { Run } from "./run";

interface Props {
  lane: Lane;
  laneId: string;
  run: Run;
}

/** Otomatis / Manual for this lane, kept on the PC; switching never touches a pass already running. */
export function ModeSwitch({ lane, laneId, run }: Props) {
  const t = useTranslations("gate.mode");
  return (
    <div className="choices lane-mode" role="group" aria-label={t("label")}>
      {LANE_MODES.map((m) => (
        <button
          key={m}
          type="button"
          aria-pressed={lane.mode === m}
          onClick={() => lane.mode !== m && void run(() => laneMode.set(laneId, m))}
        >
          {t(m)}
        </button>
      ))}
    </div>
  );
}

/** Mulai scan, or the open window's countdown and Batal. */
function ScanButton({ lane, laneId, run }: Props) {
  const t = useTranslations("gate.mode");
  const shown = scanButton(lane);
  if (shown === "start")
    return (
      <button
        type="button"
        className="primary"
        onClick={() => void run(() => laneMode.scan(laneId))}
      >
        <ButtonIcon name="scan" />
        {t("start")}
      </button>
    );
  if (shown === null) return null;
  return (
    <span className="row-tools">
      <b className="scan-left">{t("scanning", { s: lane.scan_left_s ?? 0 })}</b>
      <button type="button" onClick={() => void run(() => laneMode.cancel(laneId))}>
        <ButtonIcon name="close" />
        {t("cancel")}
      </button>
    </span>
  );
}

/** A Manual lane: a red banner that stays (no close), so the gate keeper knows a tag starts nothing until Mulai scan. */
export function ManualBanner({ lane, laneId, run }: Props) {
  const t = useTranslations("gate.mode");
  if (!manualBanner(lane)) return null;
  return (
    <div className="manual-banner">
      <p role="status">{t("banner")}</p>
      <ScanButton lane={lane} laneId={laneId} run={run} />
    </div>
  );
}
