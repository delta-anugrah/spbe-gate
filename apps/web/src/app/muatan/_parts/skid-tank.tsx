import { InFront, Paints, Underneath, usePictureId, VIEWBOX } from "./scene";

// The tank's front face, and how far its round body reaches back (the picture's depth).
const TANK = { x: 46, y: 116, w: 336, h: 96, r: 48, bottom: 212, dx: 34, dy: -20 } as const;
const BODY = { steps: 10 } as const;
const SURFACE = { h: 5 } as const;

/** The skid tank cut open: its LPG stands at `ratio` of the tank (0 empty, 1 full). */
export function SkidTank({ ratio, label, title }: { ratio: number; label: string; title: string }) {
  const id = usePictureId();
  const level = TANK.h * ratio;
  const top = TANK.bottom - level;
  return (
    <svg className="load-svg" viewBox={VIEWBOX} role="img" aria-label={title}>
      <Paints id={id} />
      <clipPath id={`${id}-inside`}>
        <rect x="46" y="116" width="336" height="96" rx="48" />
      </clipPath>
      <Underneath />
      <Body id={id} />
      <rect className="load-inside" x="46" y="116" width="336" height="96" rx="48" />
      <g clipPath={`url(#${id}-inside)`}>
        <rect
          className="load-liquid"
          x="46"
          y={top}
          width="336"
          height={level}
          fill={`url(#${id}-liquid)`}
        />
        {ratio > 0 && ratio < 1 && (
          <rect className="load-surface" x="46" y={top} width="336" height={SURFACE.h} />
        )}
      </g>
      <Glass id={id} />
      <text className="load-percent" x="214" y="176" textAnchor="middle">
        {label}
      </text>
      <InFront id={id} />
    </svg>
  );
}

/** The tank's steel, drawn back to front so its round end and its top show. */
function Body({ id }: { id: string }) {
  const depths = Array.from({ length: BODY.steps }, (_, i) => (BODY.steps - i) / BODY.steps);
  return (
    <g>
      {depths.map((f) => (
        <rect
          key={f}
          x={TANK.x + TANK.dx * f}
          y={TANK.y + TANK.dy * f}
          width={TANK.w}
          height={TANK.h}
          rx={TANK.r}
          fill={`url(#${id}-metal)`}
          className={f === 1 ? "load-tank-back" : undefined}
        />
      ))}
      <ellipse className="load-dome" cx="232" cy="109" rx="26" ry="8" />
      <rect className="load-saddle" x="92" y="206" width="28" height="14" />
      <rect className="load-saddle" x="202" y="206" width="28" height="14" />
      <rect className="load-saddle" x="312" y="206" width="28" height="14" />
    </g>
  );
}

/** The front as a window into the tank: its rim, a shine, the quarter marks. */
function Glass({ id }: { id: string }) {
  return (
    <g>
      <rect
        className="load-rim"
        x="46"
        y="116"
        width="336"
        height="96"
        rx="48"
        fill={`url(#${id}-glass)`}
      />
      <rect className="load-shine" x="84" y="123" width="244" height="7" rx="3.5" />
      <line className="load-tick" x1="58" y1="140" x2="70" y2="140" />
      <line className="load-tick" x1="54" y1="164" x2="70" y2="164" />
      <line className="load-tick" x1="58" y1="188" x2="70" y2="188" />
    </g>
  );
}
