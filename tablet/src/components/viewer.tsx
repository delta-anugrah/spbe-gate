import { type ReactNode, useEffect, useRef } from "react";

/** A camera or video view: the live MJPEG stream with chips over its top and bottom edge. */
export function Viewer({
  src,
  label,
  empty,
  live = true,
  children,
}: {
  src: string | null;
  label: string | null;
  empty: string;
  live?: boolean; // false: a still picture, no LIVE badge
  children?: ReactNode;
}) {
  return (
    <div className="viewer">
      {src ? <Picture src={src} alt={label ?? "Kamera"} /> : <div className="empty">{empty}</div>}
      <div className="overlay-top">
        {src && live && <span className="glass live">LIVE</span>}
        {label && <span className="glass">{label}</span>}
      </div>
      {children && <div className="overlay-bottom">{children}</div>}
    </div>
  );
}

/** A plain <img> (a live MJPEG stream: nothing for next/image to optimize). Once React removes
    it, an MJPEG <img> streams on until garbage collected, so the edge keeps its camera on and the
    browser runs out of connections: its src is dropped on removal. Set in an effect, so the
    src comes back after a dev-mode remount. */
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
