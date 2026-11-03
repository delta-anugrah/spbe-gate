import type { ReactNode } from "react";

/** A camera or video view: the live MJPEG stream with chips over its top and bottom edge. */
export function Viewer({
  src,
  label,
  empty,
  children,
}: {
  src: string | null;
  label: string | null;
  empty: string;
  children?: ReactNode;
}) {
  return (
    <div className="viewer">
      {src ? (
        // plain <img>: a live MJPEG stream, nothing for next/image to optimize
        <img src={src} alt={label ?? "Kamera"} />
      ) : (
        <div className="empty">{empty}</div>
      )}
      <div className="overlay-top">
        {src && <span className="glass live">LIVE</span>}
        {label && <span className="glass">{label}</span>}
      </div>
      {children && <div className="overlay-bottom">{children}</div>}
    </div>
  );
}
