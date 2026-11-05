import { useId } from "react";

// Both pictures share one drawing: an oblique 3D look, the truck's width going up to the right.
export const VIEWBOX = "0 40 540 240";

export type CabColour = "white" | "yellow";

/** An id prefix for one picture's gradients, safe inside url(#…). */
export function usePictureId(): string {
  return `p${useId().replace(/[^a-zA-Z0-9]/g, "")}`;
}

/** The gradients both pictures paint with; `id` keeps two pictures on a page apart. */
export function Paints({ id }: { id: string }) {
  return (
    <defs>
      <linearGradient id={`${id}-white`} x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="#ffffff" />
        <stop offset="0.6" stopColor="#edf1f6" />
        <stop offset="1" stopColor="#c3ccd8" />
      </linearGradient>
      <linearGradient id={`${id}-yellow`} x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="#ffd84f" />
        <stop offset="0.6" stopColor="#f4b400" />
        <stop offset="1" stopColor="#c98a00" />
      </linearGradient>
      <linearGradient id={`${id}-liquid`} x1="0" y1="0" x2="0" y2="1">
        <stop offset="0" stopColor="#9ad8ff" />
        <stop offset="1" stopColor="#1f7fd6" />
      </linearGradient>
      <linearGradient id={`${id}-cylinder`} x1="0" y1="0" x2="1" y2="0">
        <stop offset="0" stopColor="#2aa457" />
        <stop offset="0.4" stopColor="#7ad79a" />
        <stop offset="1" stopColor="#176b34" />
      </linearGradient>
    </defs>
  );
}

/** The truck's shadow, the wheels on the far side and the chassis: what lies under the load. */
export function Underneath() {
  return (
    <g>
      <ellipse className="load-shadow" cx="285" cy="262" rx="250" ry="12" />
      <Wheel x="146" y="218" far />
      <Wheel x="202" y="218" far />
      <Wheel x="472" y="218" far />
      <rect className="load-steel" x="40" y="220" width="442" height="14" />
      <polygon className="load-steel-top" points="40,220 482,220 516,200 74,200" />
    </g>
  );
}

/** The cab and the near wheels: what stands in front of the load. */
export function InFront({ id, cab }: { id: string; cab: CabColour }) {
  return (
    <g>
      <polygon className={`load-cab-top ${cab}`} points="398,148 482,148 516,128 432,128" />
      <polygon className={`load-cab-side ${cab}`} points="482,148 516,128 516,214 482,234" />
      <rect x="398" y="148" width="84" height="86" fill={`url(#${id}-${cab})`} />
      {cab === "white" && <CabStripes />}
      <polygon className="load-window" points="485,155 513,139 513,166 485,182" />
      <rect className="load-window" x="410" y="158" width="46" height="30" rx="4" />
      <rect className="load-door" x="404" y="153" width="58" height="72" rx="3" />
      <polygon className="load-bumper" points="482,222 516,202 516,214 482,234" />
      <polygon className="load-lamp" points="488,212 495,208 495,214 488,218" />
      <Wheel x="112" y="238" />
      <Wheel x="168" y="238" />
      <Wheel x="438" y="238" />
    </g>
  );
}

/** Blue, red and green bands along a white cab, as on the tank. */
function CabStripes() {
  return (
    <g>
      <rect className="load-band blue" x="398" y="198" width="84" height="7" />
      <rect className="load-band red" x="398" y="205" width="84" height="3" />
      <rect className="load-band green" x="398" y="208" width="84" height="3" />
      <polygon className="load-band blue" points="482,198 516,178 516,185 482,205" />
      <polygon className="load-band red" points="482,205 516,185 516,188 482,208" />
      <polygon className="load-band green" points="482,208 516,188 516,191 482,211" />
    </g>
  );
}

function Wheel({ x, y, far = false }: { x: string; y: string; far?: boolean }) {
  return (
    <g className={far ? "load-wheel far" : "load-wheel"}>
      <circle cx={x} cy={y} r="21" className="tyre" />
      <circle cx={x} cy={y} r="9" className="hub" />
    </g>
  );
}
