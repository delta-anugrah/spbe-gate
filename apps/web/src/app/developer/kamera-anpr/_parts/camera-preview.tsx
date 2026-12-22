"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";

import type { NoticeText } from "@/components/notice";
import { Viewer } from "@/components/viewer";
import { type AnprCamera, laneSource, type ReadArea } from "@/lib/anpr-cameras";
import { edge, type Lane, platePreviewUrl } from "@/lib/api";
import { call } from "@/lib/call";
import { SECONDS } from "@/lib/format";
import { usePoll } from "@/lib/use-poll";
import { audioOutput } from "@/lib/audio-output";
import { PlateSpeaker } from "@/lib/plate-speech";
import { DEFAULT_SPEED } from "@/lib/voice-player";
import { Select } from "@/components/inputs";
import { CaptureView } from "@/app/plat/_parts/capture-view";
import { ReadList, type Speak } from "@/app/plat/_parts/read-list";
import { usePlateReads } from "@/app/plat/_parts/use-plate-reads";

import { ReadAreaMarks, ReadAreaPanel } from "./read-area";

/** "Bacakan": a plate spelled on this tablet's speaker only (never the gate's), at Setelan Gate's tablet speed. */
function usePlateSpeech(): Speak {
  const speaker = useRef<PlateSpeaker | null>(null);
  const [playing, setPlaying] = useState<string | null>(null);
  const [speed, setSpeed] = useState<number>(DEFAULT_SPEED); // the edge's default until Setelan Gate answers

  useEffect(() => {
    const s = new PlateSpeaker({ createAudio: (src) => new Audio(src), onPlaying: setPlaying });
    speaker.current = s;
    audioOutput
      .get()
      .then((a) => setSpeed(a.speed))
      .catch(() => {}); // no settings: the default speed still spells the plate
    return () => {
      s.stop();
      speaker.current = null;
    };
  }, []);

  return { playing, onSpeak: (plate) => speaker.current?.press(plate, speed) };
}

// the live view's last analysis of a source (GET /anpr/scan), plate or not
type PlateScan = { at: string; age_s: number; texts: number; plate: string | null };
const plateScan = (source: string) =>
  call<PlateScan | null>(`/anpr/scan?source=${encodeURIComponent(source)}`);

const SCAN_POLL_MS = 1000;
const SCAN_STALE_S = 5; // the preview analyses a frame every 0.1-0.7 s: older means it stopped

/** Whether the live view is still detecting, and what its last frame found: no need to switch tabs to know. */
function ScanStatus({ source }: { source: string }) {
  const t = useTranslations("anprCameras");
  const load = useCallback(() => plateScan(source), [source]);
  const [scan] = usePoll(load, SCAN_POLL_MS);
  const live = scan !== null && scan.age_s < SCAN_STALE_S;
  const text = !live
    ? t("scanIdle")
    : scan.plate
      ? t("scanPlate", { plate: scan.plate })
      : scan.texts > 0
        ? t("scanTexts", { count: scan.texts })
        : t("scanNone");
  return (
    <p className="muted" role="status" aria-live="polite">
      <span className={live ? "tag ok" : "tag warn"}>{live ? "●" : "○"}</span> {text}
      {scan ? ` · ${t("scanAt", { time: SECONDS.format(new Date(scan.at)) })}` : null}
    </p>
  );
}

type LaneRead = { plate: string; source: "local" | "backup" };

/** The last plate the lane's ANPR or Claude read, kept after the pass ends and the lane forgets it. */
function useLastRead(snap: Lane | null): LaneRead | null {
  const [last, setLast] = useState<LaneRead | null>(null);
  const plate = snap?.plate;
  const source = snap?.plate_source;
  // RFID: no camera read at all (plate_from_rfid), so it is not this camera's last read
  if (plate && source && source !== "RFID" && (last?.plate !== plate || last.source !== source))
    setLast({ plate, source });
  return last;
}

/** The gate lane's own plate read (GET /lanes/{id}): Claude reading now, and the last plate and who read it. */
function LaneStatus({ lane }: { lane: string }) {
  const t = useTranslations("anprCameras");
  const load = useCallback(() => edge.lane(lane), [lane]);
  const [snap] = usePoll(load, SCAN_POLL_MS);
  const last = useLastRead(snap);
  return (
    <>
      {snap?.plate_reading && (
        <p role="status" aria-live="polite">
          <span className="tag warn">{t("laneClaude")}</span>
        </p>
      )}
      {last && (
        <p className="muted">
          {t(last.source === "backup" ? "laneClaudeRead" : "laneLocalRead", {
            lane,
            plate: last.plate,
          })}
        </p>
      )}
    </>
  );
}

type Saving = { reload: () => Promise<void>; onNotice: (text: NoticeText) => void };

/** One camera's live view, its read area, and the plates it reads while the view plays, to try the camera at the gate. */
function LiveCamera({ camera, reload, onNotice }: { camera: AnprCamera } & Saving) {
  const t = useTranslations("anprCameras");
  const source = laneSource(camera.lane_code);
  const { capture, reads } = usePlateReads(source);
  const speak = usePlateSpeech();
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<ReadArea | null>(camera.read_area);
  function edit(on: boolean) {
    setDraft(camera.read_area);
    setEditing(on);
  }
  return (
    <>
      <Viewer
        src={platePreviewUrl(source)}
        label={camera.name}
        empty={t("previewEmpty")}
        live
        marks={
          <ReadAreaMarks
            area={editing ? draft : camera.read_area}
            editing={editing}
            onDraw={setDraft}
          />
        }
      />
      <ReadAreaPanel
        camera={camera}
        draft={draft}
        editing={editing}
        onEdit={edit}
        onDraft={setDraft}
        reload={reload}
        onNotice={onNotice}
      />
      <p className="muted">{t("previewHint")}</p>
      <ScanStatus source={source} />
      <LaneStatus lane={camera.lane_code} />
      {capture ? (
        <CaptureView source={source} capture={capture} />
      ) : (
        <p className="muted" role="status">
          {t("readWaiting")}
        </p>
      )}
      <ReadList reads={reads} speak={speak} />
    </>
  );
}

/** Perangkat's tab Kamera ANPR: the picked camera live, as the gate sees it. */
export function CameraPreview({ cameras, ...saving }: { cameras: AnprCamera[] } & Saving) {
  const t = useTranslations("anprCameras");
  const [code, setCode] = useState<string | null>(null);
  const ready = cameras.filter((c) => c.enabled && c.has_password);
  const picked = ready.find((c) => c.code === code) ?? ready.at(0);
  if (!picked) return null;
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{t("previewTitle")}</h2>
        <Select aria-label={t("camera")} value={picked.code} onValue={(v) => setCode(v)}>
          {ready.map((c) => (
            <option key={c.code} value={c.code}>
              {c.code} · {c.lane_code}
            </option>
          ))}
        </Select>
      </div>
      <LiveCamera key={picked.code} camera={picked} {...saving} />
    </section>
  );
}
