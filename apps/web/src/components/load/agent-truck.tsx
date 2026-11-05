import { cylinderSlots } from "@/lib/load";

import { InFront, Paints, Underneath, usePictureId, VIEWBOX } from "./scene";

// Where the cylinders stand: the bed's corner, the step along the truck, across it and up.
const STACK = { x: 46, deck: 207, pitch: 24, h: 28, rowX: 3.4, rowY: -2 } as const;

interface AgentTruckProps {
  count: number;
  label: string;
  title: string;
  sign: string;
}

/** A yellow agent truck with `count` cylinders of LPG 3 kg in the steel cage on its bed. */
export function AgentTruck({ count, label, title, sign }: AgentTruckProps) {
  const id = usePictureId();
  return (
    <svg className="load-svg" viewBox={VIEWBOX} role="img" aria-label={title}>
      <Paints id={id} />
      <Cylinder id={id} />
      <Underneath />
      <Bed />
      <g>
        {cylinderSlots(count).map((s) => (
          <use
            key={`${s.layer}-${s.row}-${s.col}`}
            className="load-cyl"
            href={`#${id}-cyl`}
            x={STACK.x + s.col * STACK.pitch + s.row * STACK.rowX}
            y={STACK.deck - (s.layer + 1) * STACK.h + s.row * STACK.rowY}
          />
        ))}
      </g>
      <CageSide />
      <Headboard />
      <text className="load-count" x="44" y="62">
        {label}
      </text>
      <InFront id={id} cab="yellow" />
      <RoofSign text={sign} />
    </svg>
  );
}

/** One LPG 3 kg cylinder, green, with its collar and valve. */
function Cylinder({ id }: { id: string }) {
  return (
    <defs>
      <symbol id={`${id}-cyl`} viewBox="0 0 20 28" width="20" height="28" overflow="visible">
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

/** The bed and the far side of its cage, under and behind the load. */
function Bed() {
  return (
    <g>
      <polygon className="load-steel-top" points="40,206 392,206 426,186 74,186" />
      <rect className="load-steel" x="40" y="206" width="352" height="12" />
      <polygon className="load-steel-side" points="392,206 426,186 426,198 392,218" />
      <CageSide far />
      <polygon className="load-rail far" points="40,88 44,88 78,68 74,68" />
    </g>
  );
}

/** One side of the cage, rails and posts; the far side is the same one the truck's width back. */
function CageSide({ far = false }: { far?: boolean }) {
  return (
    <g
      className={far ? "load-rail far" : "load-rail"}
      transform={far ? "translate(34 -20)" : undefined}
    >
      {["88", "124", "160", "194"].map((y) => (
        <rect key={y} x="40" y={y} width="352" height="4" />
      ))}
      {["40", "125", "210", "295"].map((x) => (
        <rect key={x} x={x} y="88" width="4" height="118" />
      ))}
    </g>
  );
}

/** The cage's front wall, behind the cab. */
function Headboard() {
  return (
    <g>
      <polygon className="load-steel-side" points="392,88 426,68 426,186 392,206" />
      <polygon className="load-steel-top" points="386,88 392,88 426,68 420,68" />
      <rect className="load-steel" x="386" y="88" width="6" height="118" />
    </g>
  );
}

/** The agent's sign standing on the cab roof. */
function RoofSign({ text }: { text: string }) {
  return (
    <g>
      <polygon className="load-sign-top" points="413,120 493,120 498,117 418,117" />
      <polygon className="load-sign-side" points="493,120 498,117 498,137 493,140" />
      <rect className="load-sign" x="413" y="120" width="80" height="20" rx="1.5" />
      <text className="load-sign-text" x="453" y="133.5" textAnchor="middle">
        {text}
      </text>
    </g>
  );
}
