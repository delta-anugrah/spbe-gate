import { usePictureId } from "./scene";
import { Tractor, Wheel } from "./tractor";

// The rig side on, as on the page backdrop: the red tractor, the round white tank trailer behind it.
const VIEW = "250 150 1100 390";
// The window cut into the tank: the whole inside, bottom to top, so the LPG stands at its share of it.
const CUT = { x: 790, y: 236, w: 250, h: 152, mid: 915 } as const;
const SURFACE_H = 6;
const RED = "#d7262b";
const LETTERS = { textAnchor: "middle", fontFamily: "Arial Black, Arial, sans-serif" } as const;
const TANK = { x: 525, y: 212, width: 775, height: 200, rx: 72, ry: 100 } as const;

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

/** An LPG skid tank like the one on the page backdrop, cut open where its LPG stands at `ratio` (0 empty, 1 full). */
export function SkidTank({ ratio, label, title, marks }: SkidTankProps) {
  const id = usePictureId();
  return (
    <svg className="load-svg" viewBox={VIEW} role="img" aria-label={title}>
      <Paints id={id} />
      <ellipse cx="800" cy="522" rx="570" ry="16" fill={`url(#${id}-shadow)`} />
      <rect x="560" y="410" width="740" height="18" rx="3" fill="#2a2f38" />
      <rect {...TANK} fill={`url(#${id}-tank)`} stroke="#b8c3d1" strokeWidth="1.5" />
      <rect {...TANK} fill={`url(#${id}-ends)`} />
      <Fittings />
      <Cutaway id={id} ratio={ratio} label={label} />
      <Lettering marks={marks} />
      <Hazard />
      <TrailerChassis />
      <Tractor id={id} />
    </svg>
  );
}

type Stop = [string, string, string?]; // offset, colour, opacity

const DOWN = { x1: "0", y1: "0", x2: "0", y2: "1" };
const ACROSS = { x1: "0", y1: "0", x2: "1", y2: "0" };
const SLANT = { x1: "0", y1: "0", x2: "1", y2: "1" };
const EDGE = "#8fa1b6";

// The picture's gradients: name, direction, stops.
const PAINTS: [string, typeof DOWN, Stop[]][] = [
  [
    "tank",
    DOWN,
    [
      ["0", "#ffffff"],
      ["0.4", "#f6f8fb"],
      ["0.8", "#d9e1ea"],
      ["1", "#bcc8d6"],
    ],
  ],
  [
    "ends",
    ACROSS,
    [
      ["0", EDGE, "0.45"],
      ["0.07", EDGE, "0"],
      ["0.93", EDGE, "0"],
      ["1", EDGE, "0.4"],
    ],
  ],
  [
    "red",
    DOWN,
    [
      ["0", "#ef5045"],
      ["0.55", "#d42a24"],
      ["1", "#a81c1a"],
    ],
  ],
  [
    "chrome",
    DOWN,
    [
      ["0", "#f4f6f9"],
      ["0.5", "#c9d1db"],
      ["1", "#8f9aa8"],
    ],
  ],
  [
    "glass",
    SLANT,
    [
      ["0", "#a9bdd1"],
      ["0.55", "#5f7d9c"],
      ["1", "#3d566f"],
    ],
  ],
  [
    "liquid",
    DOWN,
    [
      ["0", "#9ad8ff"],
      ["1", "#1f7fd6"],
    ],
  ],
];
const SHADOW: Stop[] = [
  ["0", "#0a1220", "0.32"],
  ["1", "#0a1220", "0"],
];

function Stops({ colours }: { colours: Stop[] }) {
  return colours.map(([offset, colour, opacity = "1"]) => (
    <stop key={offset} offset={offset} stopColor={colour} stopOpacity={opacity} />
  ));
}

/** The picture's paints; `id` keeps two pictures on a page apart. */
function Paints({ id }: { id: string }) {
  return (
    <defs>
      {PAINTS.map(([name, way, stops]) => (
        <linearGradient key={name} id={`${id}-${name}`} {...way}>
          <Stops colours={stops} />
        </linearGradient>
      ))}
      <radialGradient id={`${id}-shadow`} cx="0.5" cy="0.5" r="0.5">
        <Stops colours={SHADOW} />
      </radialGradient>
    </defs>
  );
}

/** What stands on and along the tank: seams, shine, walkway and rail, domes, the rear ladder. */
function Fittings() {
  const rail =
    "M640 190 H1180 M640 190 V207 M730 190 V207 M820 190 V207 M910 190 V207 M1000 190 V207 M1090 190 V207 M1180 190 V207";
  const ladder =
    "M1302 228 V420 M1316 228 V420 M1302 252 H1316 M1302 278 H1316 M1302 304 H1316 M1302 330 H1316 M1302 356 H1316 M1302 382 H1316 M1302 408 H1316";
  return (
    <g>
      <rect x="700" y="212" width="6" height="200" fill="#8c99ab" opacity="0.18" />
      <rect x="1150" y="212" width="6" height="200" fill="#8c99ab" opacity="0.18" />
      <rect x="600" y="228" width="625" height="8" rx="4" fill="#ffffff" opacity="0.9" />
      <rect x="630" y="206" width="560" height="7" rx="2" fill="#c3ccd8" />
      <path d={rail} stroke="#9aa7b7" strokeWidth="3" fill="none" />
      <rect x="760" y="198" width="50" height="10" rx="4" fill="#e8edf3" stroke="#b8c3d1" />
      <rect x="1010" y="198" width="50" height="10" rx="4" fill="#e8edf3" stroke="#b8c3d1" />
      <path d={ladder} stroke="#8b96a6" strokeWidth="3" fill="none" />
    </g>
  );
}

/** The window into the tank: the LPG fills its share of the height, the percent over it. */
function Cutaway({ id, ratio, label }: { id: string; ratio: number; label: string }) {
  const level = CUT.h * ratio;
  const top = CUT.y + CUT.h - level;
  const box = { x: CUT.x, width: CUT.w };
  return (
    <g>
      <clipPath id={`${id}-cut`}>
        <rect {...box} y={CUT.y} height={CUT.h} rx="16" />
      </clipPath>
      <g clipPath={`url(#${id}-cut)`}>
        <rect className="load-inside" {...box} y={CUT.y} height={CUT.h} />
        <rect className="load-liquid" {...box} y={top} height={level} fill={`url(#${id}-liquid)`} />
        {ratio > 0 && ratio < 1 && (
          <rect className="load-surface" {...box} y={top} height={SURFACE_H} />
        )}
      </g>
      <rect className="load-cut" {...box} y={CUT.y} height={CUT.h} rx="16" />
      <text className="load-percent big" x={CUT.mid} y="338" textAnchor="middle">
        {label}
      </text>
    </g>
  );
}

/** LPG in red on the front of the tank, the warning under it. */
function Lettering({ marks }: { marks: TankMarks }) {
  return (
    <g fill={RED} fontWeight="900">
      <text {...LETTERS} x="655" y="300" fontSize="64" letterSpacing="10">
        {marks.product}
      </text>
      <text {...LETTERS} x="655" y="340" fontSize="19" letterSpacing="1">
        {marks.flammable}
      </text>
    </g>
  );
}

/** The orange plate (23 over 1075) and the flammable gas diamond. */
function Hazard() {
  return (
    <g>
      <rect
        x="1088"
        y="252"
        width="74"
        height="56"
        rx="4"
        fill="#f59b1b"
        stroke="#3a4452"
        strokeWidth="2.5"
      />
      <path d="M1088 280 H1162" stroke="#3a4452" strokeWidth="2.5" />
      <g fill="#1f2730" fontSize="19">
        <text {...LETTERS} x="1125" y="274">
          23
        </text>
        <text {...LETTERS} x="1125" y="302">
          1075
        </text>
      </g>
      <rect
        x="-17"
        y="-17"
        width="34"
        height="34"
        fill="#e04848"
        stroke="#ffffff"
        strokeWidth="2.5"
        transform="translate(1236 362) rotate(45)"
      />
      <text {...LETTERS} x="1236" y="369" fontSize="17" fill="#ffffff">
        2
      </text>
    </g>
  );
}

/** Under the tank: the valve cabinet, the landing legs, the three axles and the rear bumper. */
function TrailerChassis() {
  const guard = "M1046 478 Q1048 432 1090 432 H1250 Q1292 432 1294 478";
  return (
    <g>
      <rect x="860" y="414" width="120" height="44" rx="4" fill="#dfe6ee" stroke="#b8c3d1" />
      <path d="M920 418 V454 M876 436 H904 M936 436 H964" stroke="#c3ccd8" strokeWidth="2" />
      <rect x="760" y="446" width="90" height="6" rx="3" fill="#b5c0ce" />
      <rect x="990" y="446" width="50" height="6" rx="3" fill="#b5c0ce" />
      <rect x="736" y="428" width="10" height="44" fill="#3a4452" />
      <rect x="728" y="470" width="26" height="6" rx="2" fill="#3a4452" />
      <path d={guard} fill="none" stroke="#2a2f38" strokeWidth="8" strokeLinecap="round" />
      <rect x="1296" y="440" width="24" height="36" rx="3" fill="#2a2f38" />
      <rect x="1310" y="444" width="9" height="9" rx="2" fill="#e04848" />
      <Wheel x={1090} />
      <Wheel x={1170} />
      <Wheel x={1250} />
    </g>
  );
}
