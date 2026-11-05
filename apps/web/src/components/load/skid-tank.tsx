import { InFront, Paints, Underneath, usePictureId, VIEWBOX } from "./scene";

// The tank's front face, how far its round body reaches back, and the cut that shows its inside.
const TANK = { x: 46, y: 116, w: 336, h: 96, r: 48, bottom: 212, dx: 34, dy: -20 } as const;
const BODY = { steps: 10 } as const;
const CUT = { x: 200, w: 118, mid: 259 } as const;
const SURFACE = { h: 4 } as const;

/** What is written on the tank, in the page's language. */
export interface TankMarks {
  product: string;
  flammable: string;
}

interface SkidTankProps {
  ratio: number;
  label: string;
  title: string;
  marks: TankMarks;
}

/** A white LPG skid tank with its bands and hazard signs, cut open where its LPG stands at `ratio` (0 empty, 1 full). */
export function SkidTank({ ratio, label, title, marks }: SkidTankProps) {
  const id = usePictureId();
  const level = TANK.h * ratio;
  const top = TANK.bottom - level;
  return (
    <svg className="load-svg" viewBox={VIEWBOX} role="img" aria-label={title}>
      <Paints id={id} />
      <clipPath id={`${id}-tank`}>
        <rect x="46" y="116" width="336" height="96" rx="48" />
      </clipPath>
      <Underneath />
      <Body id={id} />
      <g clipPath={`url(#${id}-tank)`}>
        <rect x="46" y="116" width="336" height="96" fill={`url(#${id}-white)`} />
        <rect className="load-band blue" x="46" y="186" width="336" height="9" />
        <rect className="load-band red" x="46" y="195" width="336" height="4" />
        <rect className="load-band green" x="46" y="199" width="336" height="4" />
        <rect className="load-inside" x={CUT.x} y="116" width={CUT.w} height="96" />
        <rect
          className="load-liquid"
          x={CUT.x}
          y={top}
          width={CUT.w}
          height={level}
          fill={`url(#${id}-liquid)`}
        />
        {ratio > 0 && ratio < 1 && (
          <rect className="load-surface" x={CUT.x} y={top} width={CUT.w} height={SURFACE.h} />
        )}
        <rect className="load-cut" x={CUT.x} y="116" width={CUT.w} height="96" />
      </g>
      <rect className="load-rim" x="46" y="116" width="336" height="96" rx="48" />
      <rect className="load-steel" x="40" y="192" width="26" height="28" rx="2" />
      <Marks marks={marks} />
      <text className="load-percent" x={CUT.mid} y="176" textAnchor="middle">
        {label}
      </text>
      <InFront id={id} cab="white" />
    </svg>
  );
}

/** The tank drawn back to front so its round end and its top show, with what stands on it. */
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
          fill={`url(#${id}-white)`}
          className={f === 1 ? "load-tank-back" : undefined}
        />
      ))}
      <ellipse className="load-dome" cx="232" cy="109" rx="26" ry="8" />
      <rect className="load-valve" x="292" y="98" width="8" height="10" rx="1.5" />
      <rect className="load-valve" x="306" y="97" width="8" height="10" rx="1.5" />
      <rect className="load-saddle" x="92" y="206" width="28" height="14" />
      <rect className="load-saddle" x="202" y="206" width="28" height="14" />
      <rect className="load-saddle" x="312" y="206" width="28" height="14" />
    </g>
  );
}

/** The flammable gas diamond, the product, the warning and the orange LPG plate (23 over 1075). */
function Marks({ marks }: { marks: TankMarks }) {
  return (
    <g>
      <polygon className="load-diamond" points="80,134 98,152 80,170 62,152" />
      <path className="load-flame" d="M80,139 C86,146 86,154 80,158 C74,154 74,146 80,139 Z" />
      <text className="load-diamond-text" x="80" y="167" textAnchor="middle">
        2
      </text>
      <text className="load-product" x="106" y="166">
        {marks.product}
      </text>
      <text className="load-warning" x="106" y="180">
        {marks.flammable}
      </text>
      <rect className="load-placard" x="330" y="134" width="36" height="28" rx="2" />
      <line className="load-placard-line" x1="330" y1="148" x2="366" y2="148" />
      <text className="load-placard-text" x="348" y="145" textAnchor="middle">
        23
      </text>
      <text className="load-placard-text" x="348" y="159" textAnchor="middle">
        1075
      </text>
    </g>
  );
}
