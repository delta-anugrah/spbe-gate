import { useTranslations } from "next-intl";
import { type ReactNode, useEffect, useRef } from "react";

/** A camera or video view: the live MJPEG stream with chips over its top and bottom edge. */
export function Viewer({
  src,
  label,
  empty,
  live = true,
  big = false,
  children,
}: {
  src: string | null;
  label: string | null;
  empty: string;
  live?: boolean; // false: a still picture, no LIVE badge
  big?: boolean; // as tall as the screen allows
  children?: ReactNode;
}) {
  const t = useTranslations("camera");
  return (
    <div className={big ? "viewer tall" : "viewer"}>
      {src ? (
        <Picture src={src} alt={label ?? t("camera")} />
      ) : (
        <div className="empty">{empty}</div>
      )}
      <div className="overlay-top">
        {src && live && <span className="glass live">{t("live")}</span>}
        {label && <span className="glass">{label}</span>}
      </div>
      {children && <div className="overlay-bottom">{children}</div>}
    </div>
  );
}

/** A plain <img> (a live MJPEG stream: nothing for next/image to optimize). Once React removes it, an MJPEG <img> streams on until garbage collected, so its src is dropped on removal. Set in an effect, so the src comes back after a dev-mode remount. */
function Picture({ src, alt }: { src: string; alt: string }) {
  const ref = useRef<HTMLImageElement>(null);
  useEffect(() => {
    if (ref.current) ref.current.src = src;
  }, [src]);
  useEffect(() => {
    const img = ref.current;
    return () => img?.removeAttribute("src");
  }, []);
  return <img ref={ref} alt={alt} />;
}
