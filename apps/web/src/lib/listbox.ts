// Pure helpers of the app's popovers (components/select.tsx, components/date-input.tsx): keys and placement.

/** The first enabled index from `from` going `dir` (1 down, -1 up); -1 when there is none. */
function seek(disabled: boolean[], from: number, dir: 1 | -1): number {
  for (let i = from; i >= 0 && i < disabled.length; i += dir) if (!disabled[i]) return i;
  return -1;
}

/** Where a key moves the active option, skipping disabled ones; null: the key does not move it. */
export function moveActive(key: string, active: number, disabled: boolean[]): number | null {
  const last = disabled.length - 1;
  const to = (from: number, dir: 1 | -1): number => {
    const i = seek(disabled, Math.max(0, Math.min(last, from)), dir);
    return i === -1 ? active : i;
  };
  switch (key) {
    case "ArrowDown":
      return to(active + 1, 1);
    case "ArrowUp":
      return to(active - 1, -1);
    case "Home":
      return to(0, 1);
    case "End":
      return to(last, -1);
    default:
      return null;
  }
}

export type KeyAction = "open" | "move" | "choose" | "commit" | "close" | "type";

const OPEN_KEYS: Record<string, KeyAction> = {
  Escape: "close",
  Enter: "choose",
  " ": "choose",
  Tab: "commit", // chooses and lets focus move on
  ArrowDown: "move",
  ArrowUp: "move",
  Home: "move",
  End: "move",
};
const CLOSED_KEYS: Record<string, KeyAction> = {
  ArrowDown: "open",
  ArrowUp: "open",
  Enter: "open",
  " ": "open",
  Home: "move",
  End: "move",
};

/** What a key does to a select-only combobox (ARIA APG); null: nothing. A space while typing is part of the name. */
export function keyAction(
  key: string,
  open: boolean,
  typing: boolean,
  alt: boolean,
): KeyAction | null {
  if (key === " " && typing) return "type";
  if (open && alt && key === "ArrowUp") return "choose";
  const action = (open ? OPEN_KEYS : CLOSED_KEYS)[key];
  if (action) return action;
  return key.length === 1 ? "type" : null;
}

/** The option a typed prefix lands on, from the one after `from`; the same letter again goes to the next match. */
export function typeAhead(
  labels: string[],
  disabled: boolean[],
  from: number,
  query: string,
): number | null {
  const q = query.toLocaleLowerCase("id");
  if (!q) return null;
  const repeat = [...q].every((c) => c === q[0]);
  const needle = repeat ? q.charAt(0) : q;
  const start = repeat ? from + 1 : Math.max(from, 0);
  for (let k = 0; k < labels.length; k++) {
    const i = (start + k) % labels.length;
    if (!disabled[i] && (labels[i] ?? "").toLocaleLowerCase("id").startsWith(needle)) return i;
  }
  return null;
}

const squash = (text: string) => text.toLocaleLowerCase("id").replace(/\s+/g, "");

/** The options whose label holds the typed text anywhere, case and spaces ignored, so "d8083" finds "D 8083 FU". */
export const matching = <T extends { label: string }>(options: T[], query: string): T[] =>
  options.filter((o) => squash(o.label).includes(squash(query)));

interface Box {
  top: number;
  bottom: number;
  left: number;
}
interface Size {
  width: number;
  height: number;
}

const GAP = 4; // between the field and its popover
const MARGIN = 8; // kept free at the screen's edges

/** A popover's place under its field, or over it when there is more room above; it scrolls past `maxHeight`. */
export function placeBelow(field: Box, popover: Size, view: Size) {
  const below = view.height - field.bottom - GAP - MARGIN;
  const above = field.top - GAP - MARGIN;
  const down = popover.height <= below || below >= above;
  const maxHeight = Math.max(0, down ? below : above);
  const top = down ? field.bottom + GAP : field.top - GAP - Math.min(popover.height, maxHeight);
  const left = Math.max(MARGIN, Math.min(field.left, view.width - popover.width - MARGIN));
  return { top, left, maxHeight };
}
