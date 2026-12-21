"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { Viewer } from "@/components/viewer";
import { type AnprCamera, laneSource } from "@/lib/anpr-cameras";
import { platePreviewUrl } from "@/lib/api";
import { Select } from "@/components/inputs";
import { CaptureView } from "@/app/plat/_parts/capture-view";
import { ReadList } from "@/app/plat/_parts/read-list";
import { usePlateReads } from "@/app/plat/_parts/use-plate-reads";

/** One camera's live view and the plates it reads while the view plays, to try the camera at the gate. */
function LiveCamera({ camera }: { camera: AnprCamera }) {
  const t = useTranslations("anprCameras");
  const source = laneSource(camera.lane_code);
  const { capture, reads } = usePlateReads(source);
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
      <ReadList reads={reads} />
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
