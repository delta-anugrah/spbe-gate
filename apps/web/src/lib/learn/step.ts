/** What Belajar's missions are made of: each step names a part of a real screen (a CSS selector), what to do there and how the lesson knows it is done. */

import type { Cue, Screen } from "../practice/backend";

export interface Step {
  id: string;
  target?: string; // none: nothing is lit, the card sits in the middle
  act?: "tap" | "fill" | "wait"; // none: read, then Lanjut
  done?: string; // met once this selector matches; a tap without one is met by the press itself
  sample?: string; // fill: learn.samples' text "Isikan contoh" types
  enter?: Cue; // what happens at the gate as the step opens
  names?: Record<string, string>; // the buttons its text names, by their own message key
  text?: { title: string; body: string }; // message keys in place of learn.steps.<mission>.<step>
}

export interface Mission {
  id: MissionId;
  screen: Screen;
  steps: Step[];
}

export const MISSION_IDS = ["tour", "in", "out", "held", "register"] as const;
export type MissionId = (typeof MISSION_IDS)[number];

/** Belajar is for whoever may open a gate, the real one or the demo (checked with `mayOpen`). */
export const GATE_WORK = { feature: "gate-langsung", also: ["gate"] } as const;

/** What a mission's steps depend on: the gate's switches, the staff's rights and the screen. */
export interface Setting {
  docCheck: boolean;
  cargoCheck: boolean;
  exitCheck: boolean;
  drawer: boolean; // the pages sit behind the menu button (a tablet)
  gate: boolean; // the staff works the gate
  pages: readonly { id: string; href: string }[]; // the staff's own menu
  pull: boolean; // "Tarik data" is shown
  emergency: boolean;
  register: boolean; // Daftar Baru may be opened
  makeDocument: boolean;
}

// parts of the screen several missions use
export const SAVE = "dialog[open] form button[type=submit]";
export const SAVE_READY = `${SAVE}:not(:disabled)`;
export const when = (on: boolean, ...steps: Step[]): Step[] => (on ? steps : []);
