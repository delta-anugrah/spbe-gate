import { useTranslations } from "next-intl";
import { type ReactNode, useEffect, useRef } from "react";

/** A camera glyph (Lucide's camera / camera-off), struck through when `off`. */
export function CameraIcon({ off = false }: { off?: boolean }) {
  return (
    <svg className="cam-icon" viewBox="0 0 24 24" aria-hidden="true">
      <path d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3z" />
      <circle cx="12" cy="13" r="3" />
      {off && <path d="M2 2l20 20" />}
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
      {media || <Screen src={src} alt={label} empty={empty} />}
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

/** The stream, or what is missing in its place. */
function Screen({ src, alt, empty }: { src: string | null; alt: string | null; empty: string }) {
  const t = useTranslations("camera");
  if (src) return <Picture src={src} alt={alt ?? t("camera")} />;
  return (
    <div className="empty">
      <CameraIcon off />
      {empty}
    </div>
  );
}

const RETRY_MS = 2000; // a broken stream asks again after this

/** A plain <img> (a live MJPEG stream: nothing for next/image to optimize). It connects again after an error and when the screen comes back (a tablet that slept or left the app kept a dead stream: the plate preview went blank, Abel 2026-12-16). Once React removes it, an MJPEG <img> streams on until garbage collected, so its src is dropped on removal. Set in an effect, so the src comes back after a dev-mode remount. */
export function Picture({ src, alt }: { src: string; alt: string }) {
  const ref = useRef<HTMLImageElement>(null);
  useEffect(() => {
    const img = ref.current;
    if (!img) return;
    let tries = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    // a new address each time, so the browser opens a new stream instead of keeping the old one
    const connect = () => {
      img.src = tries === 0 ? src : `${src}${src.includes("?") ? "&" : "?"}try=${tries}`;
      tries += 1;
    };
    const retry = () => {
      clearTimeout(timer);
      if (document.hidden) return; // back in view connects again
      timer = setTimeout(connect, RETRY_MS);
    };
    // hidden: the stream closes (a tab in the background kept pulling ~1 MB/s), back: a fresh one
    const back = () => {
      clearTimeout(timer);
      if (document.visibilityState === "visible") connect();
      else img.removeAttribute("src");
    };
    img.addEventListener("error", retry);
    document.addEventListener("visibilitychange", back);
    connect();
    return () => {
      clearTimeout(timer);
      img.removeEventListener("error", retry);
      document.removeEventListener("visibilitychange", back);
      img.removeAttribute("src");
    };
  }, [src]);
  return <img ref={ref} alt={alt} />;
}
