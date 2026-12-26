"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { PhotoZoom } from "@/components/photo-zoom";
import { API } from "@/lib/call";
import { practiceImage, practising } from "@/lib/practice/switch";

/** A pass's evidence photo: the plate camera's frame once read, the face once matched (kept on the PC). */
export function lanePhotoUrl(lane: string, attempt: string, kind: "plate" | "face"): string {
  const src = `${API}/lanes/${encodeURIComponent(lane)}/photo/${encodeURIComponent(attempt)}/${kind}.jpg`;
  return practising() ? practiceImage(src) : src;
}

const RETRY_MS = 1000; // the edge writes the photo a moment after the read
const TRIES = 4;

/** A pass's evidence photo (plate or face) with its caption; asked again a few times while the edge is still writing it, and left out if there is none (an old pass, a camera with no picture). A press opens it large. */
export function EvidencePhoto({ src, caption }: { src: string; caption: string }) {
  const t = useTranslations("photoZoom");
  const [tries, setTries] = useState(0);
  const [loaded, setLoaded] = useState(false); // until then no broken picture
  const [open, setOpen] = useState(false);
  if (tries >= TRIES) return null;
  const url = tries === 0 ? src : `${src}?try=${tries}`;
  return (
    <figure className="evidence-photo" hidden={!loaded}>
      <button
        type="button"
        title={t("open")}
        aria-label={`${t("open")}: ${caption}`}
        onClick={() => setOpen(true)}
      >
        <img
          key={tries}
          src={url}
          alt={caption}
          onLoad={() => setLoaded(true)}
          onError={() => setTimeout(() => setTries((n) => n + 1), RETRY_MS)}
        />
      </button>
      <figcaption>{caption}</figcaption>
      {open && <PhotoZoom src={url} caption={caption} onClose={() => setOpen(false)} />}
    </figure>
  );
}
