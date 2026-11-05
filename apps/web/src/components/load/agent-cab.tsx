import { Wheel } from "./tractor";

// The agent truck's cab: a red light-duty cab-over, side on and facing left, as on the gate videos.

const DARK = "#2a2f38";

/** The cab with its window, door, lamps, mirror, bumper and the front wheel; `id` names the picture's gradients. */
export function AgentCab({ id }: { id: string }) {
  const body = "M312 452 L304 336 Q300 256 336 248 L466 242 Q494 242 496 266 L500 452 Z";
  const glass = `url(#${id}-glass)`;
  return (
    <g>
      <path d={body} fill={`url(#${id}-red)`} stroke="#8f1714" strokeWidth="1.5" />
      <path d="M318 272 Q320 264 330 263 L398 260 V326 L315 330 Z" fill={glass} />
      <path d="M344 262 H360 L334 328 H318 Z" fill="#ffffff" opacity="0.25" />
      <rect x="420" y="262" width="58" height="44" rx="6" fill={glass} opacity="0.7" />
      <path d="M406 256 V444" stroke="#9e1b18" strokeWidth="2" />
      <rect x="384" y="344" width="16" height="4" rx="2" fill="#f4c9c6" />
      <rect x="306" y="372" width="194" height="6" fill="#ffffff" opacity="0.85" />
      <rect x="296" y="398" width="9" height="18" rx="2" fill="#fff4c2" />
      <rect x="470" y="400" width="8" height="10" rx="2" fill="#f2b705" />
      <path d="M304 282 L286 278" stroke={DARK} strokeWidth="4" />
      <rect x="276" y="266" width="12" height="44" rx="3" fill={DARK} />
      <rect x="296" y="418" width="58" height="34" rx="4" fill={DARK} />
      <rect x="296" y="422" width="10" height="8" rx="2" fill={`url(#${id}-chrome)`} />
      <rect x="362" y="430" width="34" height="4" rx="2" fill="#8b96a6" />
      <path d="M332 452 A48 48 0 0 1 428 452 Z" fill={DARK} />
      <Wheel x={380} />
    </g>
  );
}
