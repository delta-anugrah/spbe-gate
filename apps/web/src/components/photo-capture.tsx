"use client";

import { useTranslations } from "next-intl";
import { useRef, useState } from "react";

const PHOTO_MAX_PX = 1600; // a document page stays readable; the JPEG stays well under the server's 2 MB
const JPEG_QUALITY = 0.8;

/** The tablet camera's picture as a JPEG data URL, at most 1600 px on its long side. */
async function toJpeg(file: File): Promise<string> {
  const bitmap = await createImageBitmap(file);
  const scale = Math.min(1, PHOTO_MAX_PX / Math.max(bitmap.width, bitmap.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.round(bitmap.width * scale);
  canvas.height = Math.round(bitmap.height * scale);
  canvas.getContext("2d")?.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
  bitmap.close();
  return canvas.toDataURL("image/jpeg", JPEG_QUALITY);
}

interface PhotoCaptureProps {
  label: string;
  value: string | undefined; // the photo in use
  onChange: (jpeg: string | undefined) => void;
}

/** A document photo from the tablet's back camera: the shot is shown first, and only "Pakai foto ini" puts it to use; "Ulangi" takes another. */
export function PhotoCapture({ label, value, onChange }: PhotoCaptureProps) {
  const t = useTranslations("photo");
  const input = useRef<HTMLInputElement>(null);
  const [taken, setTaken] = useState<string | null>(null);
  const shown = taken ?? value;
  const take = () => input.current?.click();
  return (
    <div className="field photo-capture">
      <span className="label">{label}</span>
      <input
        ref={input}
        type="file"
        name="photo"
        accept="image/*"
        capture="environment"
        hidden
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = ""; // the same shot can be taken again
          if (file) void toJpeg(file).then(setTaken);
        }}
      />
      {shown && <img src={shown} alt={label} />}
      <div className="photo-actions">
        <button type="button" onClick={take}>
          {t(shown ? "retake" : "take")}
        </button>
        {taken !== null && (
          <button
            type="button"
            className="primary"
            onClick={() => {
              onChange(taken);
              setTaken(null);
            }}
          >
            {t("use")}
          </button>
        )}
        {taken === null && value !== undefined && (
          <button type="button" className="danger" onClick={() => onChange(undefined)}>
            {t("remove")}
          </button>
        )}
      </div>
    </div>
  );
}
