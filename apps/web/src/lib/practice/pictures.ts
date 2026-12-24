/** What the practice page's cameras see: drawings, so no real driver or truck is ever shown. */

const SKY = "#cfdcea";
const ROAD = "#7d8794";
const PAINT = "#2b6cb0";

const PLATE_VIEW = { width: 640, height: 360 };
const FACE_VIEW = { width: 640, height: 480 };
const FACE = { x: 0.355, y: 0.235, w: 0.29, h: 0.46 }; // shares of the picture

const svg = ({ width, height }: typeof PLATE_VIEW, body: string): string =>
  `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">${body}</svg>`;

const road = `<rect width="640" height="360" fill="${SKY}"/><rect y="236" width="640" height="124" fill="${ROAD}"/><path d="M0 300h640" stroke="#e8edf3" stroke-width="6" stroke-dasharray="46 34"/>`;

/** The plate camera: an empty road, or a truck's front with its plate. */
export function platePicture(plate: string | null): string {
  if (plate === null) return svg(PLATE_VIEW, road);
  const cab = `<rect x="190" y="52" width="260" height="236" rx="22" fill="${PAINT}"/><rect x="214" y="78" width="212" height="88" rx="12" fill="#dcebf8"/><rect x="206" y="196" width="46" height="26" rx="8" fill="#fff3c4"/><rect x="388" y="196" width="46" height="26" rx="8" fill="#fff3c4"/><rect x="196" y="282" width="52" height="42" rx="8" fill="#1d2430"/><rect x="392" y="282" width="52" height="42" rx="8" fill="#1d2430"/>`;
  const board = `<rect x="238" y="234" width="164" height="42" rx="6" fill="#f7f9fb" stroke="#10151d" stroke-width="3"/><text x="320" y="264" text-anchor="middle" font-family="Arial, sans-serif" font-weight="700" font-size="26" fill="#10151d">${plate}</text>`;
  return svg(PLATE_VIEW, road + cab + board);
}

/** The face camera: a driver in a cap, or the empty booth. */
export function facePicture(someone: boolean): string {
  const room = `<rect width="640" height="480" fill="#dfe7ef"/>`;
  if (!someone) return svg(FACE_VIEW, room);
  const driver = `<path d="M150 480c12-104 78-138 170-138s158 34 170 138z" fill="${PAINT}"/><rect x="284" y="286" width="72" height="76" rx="26" fill="#d9a77f"/><ellipse cx="320" cy="222" rx="86" ry="104" fill="#e6b88f"/><path d="M228 190c2-78 48-104 92-104s90 26 92 104c-58-20-126-20-184 0z" fill="#21456e"/><path d="M222 194c62-26 134-26 196 0l-4 14c-60-18-128-18-188 0z" fill="#183352"/><circle cx="286" cy="226" r="8" fill="#2a2118"/><circle cx="354" cy="226" r="8" fill="#2a2118"/><path d="M288 274c18 14 46 14 64 0" fill="none" stroke="#8a5a3b" stroke-width="7" stroke-linecap="round"/>`;
  return svg(FACE_VIEW, room + driver);
}

/** Where the driver's face is in facePicture, as shares of the picture. */
export const FACE_BOX: [number, number, number, number] = [FACE.x, FACE.y, FACE.w, FACE.h];
export const FACE_RATIO = FACE_VIEW.width / FACE_VIEW.height;
