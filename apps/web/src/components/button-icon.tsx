import type { ReactNode } from "react";

/** One meaning, one icon, on every button of the app (Abel 2026-12-25): pick by what the button does, add a name only for a new meaning. Lucide's shapes, 24px grid, the stroke from .icon. */
export const ICONS = {
  /** the system needs a hand: Palang Darurat */
  alert: (
    <>
      <path d="M12 3.5 2.5 20h19L12 3.5Z" />
      <path d="M12 10v4.5M12 17.5v.01" />
    </>
  ),
  back: <path d="M19 12H5M11 6l-6 6 6 6" />,
  /** switch off or take back a right: Nonaktifkan, Cabut izin */
  ban: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M5.6 5.6l12.8 12.8" />
    </>
  ),
  barrierDown: <path d="M5 21V8M2.5 21h5M5 9.5h17M15 13v7.5M11.5 17l3.5 3.5 3.5-3.5" />,
  barrierUp: <path d="M5 21V11M2.5 21h5M5 12.5 17 3M16 20.5V13M12.5 16.5 16 13l3.5 3.5" />,
  calendar: (
    <>
      <rect x="4" y="5" width="16" height="16" rx="2" />
      <path d="M8 3v4M16 3v4M4 10h16" />
    </>
  ),
  camera: (
    <>
      <path d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3z" />
      <circle cx="12" cy="13" r="3" />
    </>
  ),
  cameraOff: (
    <>
      <path d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3z" />
      <circle cx="12" cy="13" r="3" />
      <path d="M2 2l20 20" />
    </>
  ),
  /** yes to it: Simpan, Pakai, Pilih, Izinkan, Selesai */
  check: <path d="m5 12.5 4.5 4.5L19 7.5" />,
  clock: (
    <>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7v5l3 2" />
    </>
  ),
  /** no to it: Batal, Tutup, Tolak, Batalkan, Kosongkan */
  close: <path d="M6 6l12 12M18 6 6 18" />,
  document: (
    <>
      <path d="M14 3H6a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V8z" />
      <path d="M14 3v5h5M9 13h6M9 17h6" />
    </>
  ),
  edit: <path d="M4 20l1-4L16.5 4.5a2.1 2.1 0 0 1 3 3L8 19zM14.5 6.5l3 3" />,
  face: (
    <>
      <path d="M4 8V6a2 2 0 0 1 2-2h2M16 4h2a2 2 0 0 1 2 2v2M20 16v2a2 2 0 0 1-2 2h-2M8 20H6a2 2 0 0 1-2-2v-2" />
      <path d="M9 9.5v.01M15 9.5v.01M9 14.5a4.2 4.2 0 0 0 6 0" />
    </>
  ),
  history: <path d="M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5M12 7.5V12l3 2" />,
  key: (
    <>
      <circle cx="8" cy="16" r="4.5" />
      <path d="M11.2 12.8 20 4M16 8l3 3" />
    </>
  ),
  /** close an access that was open for a time */
  lock: (
    <>
      <rect x="5" y="10.5" width="14" height="10" rx="2" />
      <path d="M8 10.5V7.5a4 4 0 0 1 8 0v3" />
    </>
  ),
  login: <path d="M14 4h4a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2h-4M4 12h11M11 8l4 4-4 4" />,
  logout: <path d="M10 4H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h4M9 12h11M16 8l4 4-4 4" />,
  /** onward to the next step or page; the one icon right of its label */
  next: <path d="M5 12h14M13 6l6 6-6 6" />,
  photo: (
    <>
      <rect x="3" y="4" width="18" height="16" rx="2" />
      <circle cx="8.5" cy="9.5" r="1.5" />
      <path d="M21 16l-5-5L6 20" />
    </>
  ),
  minus: <path d="M5 12h14" />,
  plus: <path d="M12 5v14M5 12h14" />,
  print: (
    <path d="M7 9V3h10v6M7 18H5a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2M7 14h10v7H7z" />
  ),
  /** the same again: Muat ulang, Coba lagi, Cek ulang, Ulangi, Reset */
  refresh: <path d="M20 11a8 8 0 0 0-14-4.5L4 9M4 4v5h5M4 13a8 8 0 0 0 14 4.5L20 15M20 20v-5h-5" />,
  /** a device reads: a plate, a tag, its settings */
  scan: (
    <path d="M4 8V6a2 2 0 0 1 2-2h2M16 4h2a2 2 0 0 1 2 2v2M20 16v2a2 2 0 0 1-2 2h-2M8 20H6a2 2 0 0 1-2-2v-2M7 12h10" />
  ),
  search: (
    <>
      <circle cx="11" cy="11" r="7" />
      <path d="M20 20l-4-4" />
    </>
  ),
  sound: <path d="M11 5 6.5 9H3v6h3.5l4.5 4zM15 9a4 4 0 0 1 0 6M18 6a8.5 8.5 0 0 1 0 12" />,
  stop: <rect x="6" y="6" width="12" height="12" rx="1.5" />,
  /** the other one of two: Ganti kamera */
  swap: <path d="M4 8h15M15 4l4 4-4 4M20 16H5M9 12l-4 4 4 4" />,
  /** put an RFID tag on a truck */
  tag: <path d="M3 4v7.5L12.5 21l8-8L11 3.5H3.5A.5.5 0 0 0 3 4ZM7.5 8v.01" />,
  tagOff: <path d="M3 4v7.5L12.5 21l8-8L11 3.5H3.5A.5.5 0 0 0 3 4ZM7.5 8v.01M2 22 22 2" />,
  trash: <path d="M4 7h16M9 7V4h6v3M6 7l1 13a1 1 0 0 0 1 1h8a1 1 0 0 0 1-1l1-13M10 11v6M14 11v6" />,
  truck: (
    <>
      <path d="M5 17H2V6h12v11H9M14 9h4l4 4v4h-3M14 17h1" />
      <circle cx="7" cy="17.5" r="2" />
      <circle cx="17" cy="17.5" r="2" />
    </>
  ),
  /** open an access for a time */
  unlock: (
    <>
      <rect x="5" y="10.5" width="14" height="10" rx="2" />
      <path d="M8 10.5V7.5a4 4 0 0 1 7.7-1.5" />
    </>
  ),
  upload: <path d="M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4M12 15V4M7.5 8.5 12 4l4.5 4.5" />,
  /** open to read: Lihat, Detail */
  view: (
    <>
      <path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12Z" />
      <circle cx="12" cy="12" r="3" />
    </>
  ),
} satisfies Record<string, ReactNode>;

export type IconName = keyof typeof ICONS;

/** The line icon beside a button's label; the label alone names the button. */
export function ButtonIcon({ name }: { name: IconName }) {
  return (
    <svg className="icon button-icon" viewBox="0 0 24 24" aria-hidden="true">
      {ICONS[name]}
    </svg>
  );
}
