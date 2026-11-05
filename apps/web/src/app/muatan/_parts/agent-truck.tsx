import { cylinderSlots } from "@/lib/load";

import { InFront, Paints, Underneath, usePictureId, VIEWBOX } from "./scene";

// Where the cylinders stand: the bed's corner, the step along the truck, across it and up.
const STACK = { x: 46, deck: 207, pitch: 24, h: 28, rowX: 3.4, rowY: -2 } as const;

/** An agent truck with `count` cylinders of LPG 3 kg on its bed. */
export function AgentTruck({
  count,
  label,
  title,
}: {
  count: number;
  label: string;
  title: string;
}) {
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
      <Rails />
      <text className="load-count" x="44" y="72">
        {label}
      </text>
      <InFront id={id} />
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

/** The bed and its far rail, under the load. */
function Bed() {
  return (
    <g>
      <polygon className="load-steel-top" points="40,206 392,206 426,186 74,186" />
      <rect className="load-steel" x="40" y="206" width="352" height="12" />
      <polygon className="load-steel-side" points="392,206 426,186 426,198 392,218" />
      <rect className="load-rail far" x="74" y="172" width="352" height="6" />
      <rect className="load-rail far" x="74" y="172" width="5" height="14" />
      <rect className="load-rail far" x="421" y="172" width="5" height="14" />
    </g>
  );
}

/** The board behind the cab and the near rail, in front of the load. */
function Rails() {
  return (
    <g>
      <polygon className="load-steel-side" points="392,150 426,130 426,186 392,206" />
      <polygon className="load-steel-top" points="386,150 392,150 426,130 420,130" />
      <rect className="load-steel" x="386" y="150" width="6" height="56" />
      <rect className="load-rail" x="40" y="194" width="352" height="6" />
      {["40", "126", "212", "298"].map((x) => (
        <rect key={x} className="load-rail" x={x} y="194" width="5" height="12" />
      ))}
    </g>
  );
}
