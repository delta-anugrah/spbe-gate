// The red cab-over tractor of the skid tank picture, side on and facing left, as on the page backdrop.

const DARK = "#2a2f38";

/** A wheel standing on the road, `x` its middle. */
export function Wheel({ x }: { x: number }) {
  return (
    <g transform={`translate(${x} 480)`}>
      <circle r="40" fill="#20262f" />
      <circle r="33" fill="none" stroke="#323b48" strokeWidth="3" />
      <circle r="21" fill="#d3dae3" stroke="#9aa6b5" strokeWidth="2" />
      <circle r="7" fill="#7d8898" />
    </g>
  );
}

/** The cab with its roof deflector, windows, lamps and mirror; `id` names the picture's gradients. */
function Cab({ id }: { id: string }) {
  const body = "M312 452 L300 316 Q296 240 326 226 L476 212 Q500 212 504 236 L508 452 Z";
  const glass = `url(#${id}-glass)`;
  return (
    <g>
      <path d="M372 220 Q398 192 468 188 Q494 190 498 212 L476 214 Z" fill="#b8211d" />
      <path d={body} fill={`url(#${id}-red)`} stroke="#8f1714" strokeWidth="1.5" />
      <path d="M316 252 Q318 244 328 243 L392 240 V312 L313 316 Z" fill={glass} />
      <path d="M342 242 H358 L332 314 H316 Z" fill="#ffffff" opacity="0.25" />
      <rect x="420" y="250" width="56" height="40" rx="6" fill={glass} opacity="0.7" />
      <path d="M402 238 V444" stroke="#9e1b18" strokeWidth="2" />
      <rect x="380" y="330" width="16" height="4" rx="2" fill="#f4c9c6" />
      <rect x="296" y="396" width="9" height="18" rx="2" fill="#fff4c2" />
      <rect x="470" y="398" width="8" height="10" rx="2" fill="#f2b705" />
      <path d="M304 262 L286 258" stroke={DARK} strokeWidth="4" />
      <rect x="276" y="246" width="12" height="46" rx="3" fill={DARK} />
    </g>
  );
}

/** The whole tractor: exhaust, frame, fuel tank, steps, cab and its three wheels. */
export function Tractor({ id }: { id: string }) {
  const chrome = `url(#${id}-chrome)`;
  return (
    <g>
      <rect x="512" y="196" width="9" height="250" fill={chrome} />
      <rect x="508" y="190" width="17" height="10" rx="2" fill="#8f9aa8" />
      <rect x="300" y="446" width="360" height="16" rx="3" fill={DARK} />
      <rect x="560" y="436" width="84" height="12" rx="3" fill="#3a4452" />
      <path
        d="M535 478 Q537 432 580 432 H660 Q703 432 705 478"
        fill="none"
        stroke={DARK}
        strokeWidth="8"
        strokeLinecap="round"
      />
      <Cab id={id} />
      <rect x="430" y="452" width="82" height="26" rx="12" fill={chrome} stroke="#8b96a6" />
      <rect x="298" y="414" width="56" height="38" rx="4" fill={DARK} />
      <rect x="354" y="442" width="154" height="10" fill={DARK} />
      <rect x="360" y="428" width="34" height="4" rx="2" fill="#8b96a6" />
      <rect x="360" y="440" width="34" height="4" rx="2" fill="#8b96a6" />
      <path d="M332 452 A48 48 0 0 1 428 452 Z" fill={DARK} />
      <Wheel x={380} />
      <Wheel x={580} />
      <Wheel x={660} />
    </g>
  );
}
