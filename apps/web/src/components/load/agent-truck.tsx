import { BED, cylinderSlots } from "@/lib/load";

import { AgentCab } from "./agent-cab";
import { RigPaints } from "./rig-paints";
import { usePictureId } from "./scene";
import { Wheel } from "./tractor";

// The truck side on, as on the gate videos: the red cab, the red steel bed with its high cage.
const VIEW = "250 110 1100 430";
// Where a cylinder stands seen from the side: the near row only, columns from the cab back, layers up.
const STACK = { x: 528, deck: 430, pitch: 52, w: 44, h: 56 } as const;
const POSTS = ["516", "640", "764", "888", "1012", "1136", "1258"];
const RAILS = ["206", "262", "318"];
const RIB = { from: 556, step: 40, count: 18 } as const;
const RIBS = Array.from({ length: RIB.count }, (_, i) => RIB.from + i * RIB.step);
const RED = "#c8231e";
const DARK = "#2a2f38";

interface AgentTruckProps {
  count: number;
  label: string;
  title: string;
  sign: string;
}

/** A red agent truck like those on the gate videos, `count` cylinders of LPG 3 kg in the cage on its bed. */
export function AgentTruck({ count, label, title, sign }: AgentTruckProps) {
  const id = usePictureId();
  const seen = cylinderSlots(count).filter((s) => s.row === 0);
  return (
    <svg className="load-svg" viewBox={VIEW} role="img" aria-label={title}>
      <RigPaints id={id} />
      <Cylinder id={id} />
      <ellipse cx="790" cy="522" rx="520" ry="16" fill={`url(#${id}-shadow)`} />
      <Chassis id={id} />
      <rect x="506" y="140" width="14" height="306" rx="3" fill="#9e1b18" />
      {seen.map((s) => (
        <use
          key={`${s.layer}-${s.col}`}
          className="load-cyl"
          href={`#${id}-cyl`}
          x={STACK.x + (BED.cols - 1 - s.col) * STACK.pitch}
          y={STACK.deck - (s.layer + 1) * STACK.h}
          width={STACK.w}
          height={STACK.h}
        />
      ))}
      <Cage sign={sign} />
      <text className="load-count big" x="300" y="208">
        {label}
      </text>
      <AgentCab id={id} />
    </svg>
  );
}

/** One LPG 3 kg cylinder, green, with its collar and valve. */
function Cylinder({ id }: { id: string }) {
  return (
    <defs>
      <symbol id={`${id}-cyl`} viewBox="0 0 20 28" overflow="visible">
        <rect
          x="1"
          y="7"
          width="18"
          height="18"
          rx="5"
          fill={`url(#${id}-cylinder)`}
          stroke="#0e4a24"
          strokeWidth="0.7"
        />
        <rect x="1" y="15" width="18" height="2" fill="#0b3d1d" fillOpacity="0.18" />
        <ellipse cx="10" cy="8" rx="8.6" ry="3" fill="#8fe0aa" />
        <rect x="5.5" y="1.6" width="9" height="6" rx="2" fill="#1b7a3d" />
        <rect x="8.2" y="3" width="3.6" height="2.2" rx="1" fill="#0b3d1d" />
        <rect x="8.6" y="0" width="2.8" height="2" fill="#d6a92e" />
        <rect x="2.5" y="24" width="15" height="4" rx="1.5" fill="#145c2e" />
      </symbol>
    </defs>
  );
}

/** The frame, the fuel tank, the yellow side guard, the rear wheel and the rear lamps. */
function Chassis({ id }: { id: string }) {
  const guard = "M1036 478 Q1038 432 1080 432 H1100 Q1142 432 1144 478";
  return (
    <g>
      <rect x="320" y="446" width="950" height="14" rx="3" fill={DARK} />
      <rect
        x="540"
        y="458"
        width="76"
        height="22"
        rx="10"
        fill={`url(#${id}-chrome)`}
        stroke="#8b96a6"
      />
      <rect x="640" y="462" width="380" height="7" rx="3" fill="#f2c230" />
      <rect x="1160" y="462" width="90" height="7" rx="3" fill="#f2c230" />
      <path d={guard} fill="none" stroke={DARK} strokeWidth="8" strokeLinecap="round" />
      <Wheel x={1090} />
      <rect x="1262" y="446" width="22" height="32" rx="3" fill={DARK} />
      <rect x="1274" y="450" width="9" height="9" rx="2" fill="#e04848" />
    </g>
  );
}

/** The near side of the bed: the ribbed steel wall, the cage's posts and rails, the agent's banner, the gas diamond. */
function Cage({ sign }: { sign: string }) {
  return (
    <g>
      <rect x="516" y="410" width="750" height="36" fill={RED} stroke="#8f1714" />
      {RIBS.map((x) => (
        <rect key={x} x={x} y="412" width="4" height="32" fill="#9e1b18" />
      ))}
      {POSTS.map((x) => (
        <rect key={x} x={x} y="150" width="8" height="262" fill={RED} />
      ))}
      <rect x="516" y="146" width="750" height="10" rx="3" fill={RED} />
      {RAILS.map((y) => (
        <rect key={y} x="516" y={y} width="750" height="5" fill={RED} />
      ))}
      <rect
        x="560"
        y="160"
        width="330"
        height="40"
        rx="3"
        fill="#1f9a4a"
        stroke="#ffffff"
        strokeWidth="2"
      />
      <text
        x="725"
        y="188"
        textAnchor="middle"
        fontFamily="Arial Black, Arial, sans-serif"
        fontSize="22"
        fill="#ffffff"
      >
        {sign}
      </text>
      <rect
        x="-12"
        y="-12"
        width="24"
        height="24"
        fill="#e04848"
        stroke="#ffffff"
        strokeWidth="2"
        transform="translate(1222 428) rotate(45)"
      />
    </g>
  );
}
