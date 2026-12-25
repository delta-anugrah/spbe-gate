"use client";

import { useTranslations } from "next-intl";
import { useRef, useState } from "react";

import { ButtonIcon } from "./button-icon";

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
  value: string[]; // the photos in use, in order
  max: number;
  onChange: (jpegs: string[]) => void;
}

/** The photos in use as thumbnails, each with its own Hapus foto. */
function PhotoList({ label, value, onChange }: Omit<PhotoCaptureProps, "max">) {
  const t = useTranslations("photo");
  if (value.length === 0) return null;
  return (
    <div className="photo-list">
      {value.map((photo, i) => (
        <figure key={i}>
          <img src={photo} alt={`${label} ${String(i + 1)}`} />
          <button
            type="button"
            className="danger"
            onClick={() => onChange(value.filter((_, j) => j !== i))}
          >
            <ButtonIcon name="trash" />
            {t("remove")}
          </button>
        </figure>
      ))}
    </div>
  );
}

/** Document photos from the tablet's back camera, one page at a time: each shot is shown first, and only "Pakai foto ini" adds it; "Ulangi" takes another; each photo in use has its own Hapus. */
export function PhotoCapture({ label, value, max, onChange }: PhotoCaptureProps) {
  const t = useTranslations("photo");
  const input = useRef<HTMLInputElement>(null);
  const [taken, setTaken] = useState<string | null>(null);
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
      <PhotoList label={label} value={value} onChange={onChange} />
      {taken !== null && <img src={taken} alt={label} />}
      <div className="photo-actions">
        {(taken !== null || value.length < max) && (
          <button type="button" onClick={take}>
            <ButtonIcon name={taken !== null ? "refresh" : "camera"} />
            {t(taken !== null ? "retake" : value.length > 0 ? "takeMore" : "take")}
          </button>
        )}
        {taken !== null && (
          <button
            type="button"
            className="primary"
            onClick={() => {
              onChange([...value, taken]);
              setTaken(null);
            }}
          >
            <ButtonIcon name="check" />
            {t("use")}
          </button>
        )}
      </div>
      {value.length >= max && <p className="muted">{t("full", { max })}</p>}
    </div>
  );
}
