import { useTranslations } from "next-intl";
import { type ReactNode, useEffect, useRef } from "react";

/** The picture: this device's own camera (media, a video element), the MJPEG stream (src), or what to say instead. */
function Screen(props: { src: string | null; media: ReactNode; alt: string; empty: string }) {
  if (props.media) return props.media;
  if (props.src) return <Picture src={props.src} alt={props.alt} />;
  return <div className="empty">{props.empty}</div>;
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
  children,
}: {
  src: string | null;
  media?: ReactNode; // this device's own camera, shown instead of src
  label: string | null;
  empty: string;
  live?: boolean; // false: a still picture, no LIVE badge
  big?: boolean; // as tall as the screen allows
  marks?: ReactNode; // drawn over the picture, under the chips
  children?: ReactNode;
}) {
  const t = useTranslations("camera");
  const showing = Boolean(media) || src !== null;
  return (
    <div className={big ? "viewer tall" : "viewer"}>
      <Screen src={src} media={media} alt={label ?? t("camera")} empty={empty} />
      {marks}
      <div className="overlay-top">
        {showing && live && <span className="glass live">{t("live")}</span>}
        {label && <span className="glass">{label}</span>}
      </div>
      {children && <div className="overlay-bottom">{children}</div>}
    </div>
  );
}

/** A plain <img> (a live MJPEG stream: nothing for next/image to optimize). Once React removes it, an MJPEG <img> streams on until garbage collected, so its src is dropped on removal. Set in an effect, so the src comes back after a dev-mode remount. */
export function Picture({ src, alt }: { src: string; alt: string }) {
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
