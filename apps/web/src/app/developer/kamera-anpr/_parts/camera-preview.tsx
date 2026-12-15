"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { Viewer } from "@/components/viewer";
import { type AnprCamera, laneSource } from "@/lib/anpr-cameras";
import { platePreviewUrl } from "@/lib/api";

/** One camera's live view, as the gate sees it; plates read show on the Plat page. */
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
        <select
          aria-label={t("camera")}
          value={picked.code}
          onChange={(e) => setCode(e.target.value)}
        >
          {ready.map((c) => (
            <option key={c.code} value={c.code}>
              {c.code} · {c.lane_code}
            </option>
          ))}
        </select>
      </div>
      <Viewer
        key={picked.code} // a new stream per camera
        src={platePreviewUrl(laneSource(picked.lane_code))}
        label={picked.name}
        empty={t("previewEmpty")}
        live
      />
      <p className="muted">{t("previewHint")}</p>
    </section>
  );
}
