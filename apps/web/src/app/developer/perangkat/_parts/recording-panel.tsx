"use client";

import { useTranslations } from "next-intl";
import { useCallback, useState } from "react";

import { DataTable } from "@/components/data-table";
import { Notice, type NoticeText } from "@/components/notice";
import { DAY, NUM, TIME } from "@/lib/format";
import { useReasonText } from "@/lib/reasons";
import {
  gbOf,
  lengthOf,
  lookOf,
  mbOf,
  recording,
  type RecordingCamera,
  type RecordingLook,
  type RecordingStatus,
} from "@/lib/recording";
import { usePoll } from "@/lib/use-poll";
import { useTable } from "@/lib/use-table";

const POLL_MS = 5000;

const CLASS: Record<RecordingLook, string> = { on: "tag ok", idle: "tag warn", off: "tag bad" };

const COLUMNS = ["lane", "camera", "status", "newest", "size", "switch"] as const;
const VALUE: Record<(typeof COLUMNS)[number], (c: RecordingCamera) => string | number> = {
  lane: (c) => c.lane,
  camera: (c) => c.name,
  status: (c) => lookOf(c),
  newest: (c) => c.newest?.at ?? "",
  size: (c) => c.bytes,
  switch: (c) => Number(c.recording),
};

const when = (iso: string): string => `${DAY.format(new Date(iso))} ${TIME.format(new Date(iso))}`;

interface RowProps {
  c: RecordingCamera;
  busy: boolean;
  onSwitch: (c: RecordingCamera, on: boolean) => void;
}

function CameraRow({ c, busy, onSwitch }: RowProps) {
  const t = useTranslations("recording");
  return (
    <tr>
      <td>{c.lane}</td>
      <td>
        {c.name} <span className="muted">{c.code}</span>
      </td>
      <td>
        <span className={CLASS[lookOf(c)]}>{t(`look.${lookOf(c)}`)}</span>
      </td>
      <td className="nowrap">
        {c.newest
          ? t("file", { at: when(c.newest.at), mb: NUM.format(mbOf(c.newest.bytes)) })
          : t("noFile")}
      </td>
      <td className="nowrap">{t("gb", { gb: NUM.format(gbOf(c.bytes)) })}</td>
      <td>
        <label className="check">
          <input
            type="checkbox"
            checked={c.recording}
            disabled={busy}
            onChange={(e) => onSwitch(c, e.target.checked)}
          />
          {t(c.recording ? "switchOn" : "switchOff")}
        </label>
      </td>
    </tr>
  );
}

/** The recorder's status every 5 s (a failure shown inline, the last answer dropped) and the switch, which fetches it again. */
function useRecording() {
  const { errorText, errorNotice } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const load = useCallback(
    () =>
      recording.status().then(
        (s) => {
          setLoadError(null);
          return s;
        },
        (e: unknown) => {
          setLoadError(errorText(e));
          throw e;
        },
      ),
    [errorText],
  );
  const [status, setStatus] = usePoll(load, POLL_MS);

  async function onSwitch(c: RecordingCamera, on: boolean) {
    setBusy(true);
    try {
      await recording.set(c.id, on);
      setStatus(await load());
    } catch (e) {
      setNotice(errorNotice(e));
    } finally {
      setBusy(false);
    }
  }

  return { status, notice, loadError, busy, onSwitch };
}

function Summary({ status }: { status: RecordingStatus }) {
  const t = useTranslations("recording");
  if (!status.configured) return <p>{t("notConfigured")}</p>;
  return (
    <>
      <p>{t(`mode.${status.mode}`, lengthOf(status.piece_s))}</p>
      <p>
        {t("total", {
          used: NUM.format(gbOf(status.total_bytes)),
          max: NUM.format(status.max_gb),
          free: status.free_bytes === null ? "-" : NUM.format(gbOf(status.free_bytes)),
        })}
      </p>
    </>
  );
}

/** Perangkat's tab Rekaman (Developer only): the plate camera recording (its mode as the edge runs it), and a switch per camera. */
export function RecordingPanel() {
  const t = useTranslations("recording");
  const { status, notice, loadError, busy, onSwitch } = useRecording();
  const cameras = status?.cameras ?? [];
  const table = useTable(cameras, {
    columns: COLUMNS,
    label: (c) => t(`col.${c}`),
    value: VALUE,
    text: (c) => [c.lane, c.name, c.code].join(" "),
  });
  return (
    <>
      <Notice text={notice} />
      <p className="muted">{t("subtitle")}</p>
      {loadError !== null && (
        <p>
          <span className="tag bad">{loadError}</span>
        </p>
      )}
      {status && <Summary status={status} />}
      <DataTable
        title={t("listTitle")}
        count={t("count", { count: cameras.length })}
        table={table}
        buttons={false}
        empty={cameras.length === 0 ? t("empty") : null}
      >
        {table.rows.map((c) => (
          <CameraRow key={c.id} c={c} busy={busy} onSwitch={(cam, on) => void onSwitch(cam, on)} />
        ))}
      </DataTable>
    </>
  );
}
