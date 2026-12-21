"use client";

import { useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";

import { Viewer } from "@/components/viewer";
import { type AnprCamera, laneSource } from "@/lib/anpr-cameras";
import { platePreviewUrl } from "@/lib/api";
import { audioOutput } from "@/lib/audio-output";
import { PlateSpeaker } from "@/lib/plate-speech";
import { DEFAULT_SPEED } from "@/lib/voice-player";
import { Select } from "@/components/inputs";
import { CaptureView } from "@/app/plat/_parts/capture-view";
import { ReadList, type Speak } from "@/app/plat/_parts/read-list";
import { usePlateReads } from "@/app/plat/_parts/use-plate-reads";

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

/** One camera's live view and the plates it reads while the view plays, to try the camera at the gate. */
function LiveCamera({ camera }: { camera: AnprCamera }) {
  const t = useTranslations("anprCameras");
  const source = laneSource(camera.lane_code);
  const { capture, reads } = usePlateReads(source);
  const speak = usePlateSpeech();
  return (
    <>
      <Viewer src={platePreviewUrl(source)} label={camera.name} empty={t("previewEmpty")} live />
      <p className="muted">{t("previewHint")}</p>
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
export function CameraPreview({ cameras }: { cameras: AnprCamera[] }) {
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
      <LiveCamera key={picked.code} camera={picked} />
    </section>
  );
}
