import { useTranslations } from "next-intl";
import { type ReactNode, useEffect, useRef, useState } from "react";

import { play } from "@/lib/mjpeg";

import { ICONS } from "./button-icon";
import { Loading } from "./perta-pas-mark";

/** A camera glyph (Lucide's camera / camera-off), struck through when `off`. */
export function CameraIcon({ off = false }: { off?: boolean }) {
  return (
    <svg className="cam-icon" viewBox="0 0 24 24" aria-hidden="true">
      {off ? ICONS.cameraOff : ICONS.camera}
    </svg>
  );
}

/** A camera or video view: the live picture with chips over its top and bottom edge. */
export function Viewer({
  src,
  media,
  label,
  empty,
  live = true,
  big = false,
  marks,
  action,
  children,
}: {
  src: string | null;
  media?: ReactNode; // this device's own camera, shown instead of src
  label: string | null;
  empty: string;
  live?: boolean; // false: a still picture, no LIVE badge
  big?: boolean; // as tall as the screen allows
  marks?: ReactNode; // drawn over the picture, under the chips
  action?: ReactNode; // a button in the top right corner (the camera's on/off)
  children?: ReactNode;
}) {
  const t = useTranslations("camera");
  const showing = Boolean(media) || src !== null;
  return (
    <div className={big ? "viewer tall" : "viewer"} data-no-swipe>
      {media || <Screen key={src} src={src} alt={label} empty={empty} />}
      {marks}
      <div className="overlay-top">
        {showing && live && <span className="glass live">{t("live")}</span>}
        {label && <span className="glass">{label}</span>}
      </div>
      <div className="overlay-action">{action}</div>
      {children && <div className="overlay-bottom">{children}</div>}
    </div>
  );
}

/** The stream (a loading mark until its first picture), or what is missing in its place. */
function Screen({ src, alt, empty }: { src: string | null; alt: string | null; empty: string }) {
  const t = useTranslations("camera");
  const loading = useTranslations("loading");
  const [shown, setShown] = useState(false);
  if (src)
    return (
      <>
        {!shown && (
          <div className="empty">
            <Loading text={loading("camera")} />
          </div>
        )}
        <Picture src={src} alt={alt ?? t("camera")} onShown={() => setShown(true)} />
      </>
    );
  return (
    <div className="empty">
      <CameraIcon off />
      {empty}
    </div>
  );
}

export const LEAVE = "page-leave"; // window event: a menu link was pressed, the live pictures let go of the line

/** A plain <img> (a live MJPEG stream: nothing for next/image to optimize) fed frame by frame by lib/mjpeg, which connects again when the stream ends, fails or stalls (an <img> on the stream itself froze silently: the plate reads stopped until the tab was switched, Abel 2026-12-21) and when the screen comes back (a tablet that slept or left the app kept a dead stream, Abel 2026-12-16). Set in an effect, so it starts again after a dev-mode remount. */
export function Picture({
  src,
  alt,
  onShown,
}: {
  src: string;
  alt: string;
  onShown?: () => void; // each picture shown
}) {
  const ref = useRef<HTMLImageElement>(null);
  const told = useRef(onShown);
  useEffect(() => {
    told.current = onShown;
  });
  useEffect(() => {
    const img = ref.current;
    if (!img) return;
    let shown: string | undefined;
    const show = (picture: Blob) => {
      const old = shown;
      img.src = shown = URL.createObjectURL(picture);
      if (old) URL.revokeObjectURL(old);
      told.current?.();
    };
    let stop = play(src, show);
    // hidden: the stream closes (a tab in the background kept pulling ~1 MB/s), back: a fresh one
    const back = () => {
      stop();
      if (document.visibilityState === "visible") stop = play(src, show);
    };
    document.addEventListener("visibilitychange", back);
    const leave = () => stop();
    window.addEventListener(LEAVE, leave);
    return () => {
      stop();
      document.removeEventListener("visibilitychange", back);
      window.removeEventListener(LEAVE, leave);
      img.removeAttribute("src");
      if (shown) URL.revokeObjectURL(shown);
    };
  }, [src]);
  return <img ref={ref} alt={alt} />;
}
