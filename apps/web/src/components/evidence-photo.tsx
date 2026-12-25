"use client";

import { useState } from "react";

import { API } from "@/lib/call";
import { practiceImage, practising } from "@/lib/practice/switch";

/** A pass's evidence photo: the plate camera's frame once read, the face once matched (kept on the PC). */
export function lanePhotoUrl(lane: string, attempt: string, kind: "plate" | "face"): string {
  const src = `${API}/lanes/${encodeURIComponent(lane)}/photo/${encodeURIComponent(attempt)}/${kind}.jpg`;
  return practising() ? practiceImage(src) : src;
}

const RETRY_MS = 1000; // the edge writes the photo a moment after the read
const TRIES = 4;

/** A pass's evidence photo (plate or face) with its caption; asked again a few times while the edge is still writing it, and left out if there is none (an old pass, a camera with no picture). */
export function EvidencePhoto({ src, caption }: { src: string; caption: string }) {
  const [tries, setTries] = useState(0);
  if (tries >= TRIES) return null;
  return (
    <figure className="evidence-photo">
      <img
        key={tries}
        src={tries === 0 ? src : `${src}?try=${tries}`}
        alt={caption}
        onError={() => setTimeout(() => setTries((n) => n + 1), RETRY_MS)}
      />
      <figcaption>{caption}</figcaption>
    </figure>
  );
}
