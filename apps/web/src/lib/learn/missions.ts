/** Belajar's missions at the gate, and which of all missions a staff gets. */

import { registerSteps } from "./register-steps";
import { type Mission, SAVE, SAVE_READY, type Setting, type Step, when } from "./step";

const BARRIER = ".lane-panel .panel-head .tag";
const HOLD = ".lane-panel .hold";
const NO_HOLD = `.lane-panel:not(:has(.hold))`;
const REASON = "dialog[open] input[name=answer]";
const FACE = ".gate-face, .face-done";
const FACE_OK = ".face-done"; // 3 s after the match, once the screen has settled
const OPEN = ".lane-info form button[type=submit]";
const OPEN_READY = `${OPEN}:not(:disabled)`;
const READS_IN = ".id-checks:not(:has(li:not(.done)))";

/** The words another mission has for the same step. */
const wordsOf = (mission: string, id: string): Step["text"] => ({
  title: `learn.steps.${mission}.${id}.title`,
  body: `learn.steps.${mission}.${id}.body`,
});

const page = ({ id, href }: Setting["pages"][number]): Step => ({
  id: `page-${id}`,
  target: `#pages a[href="${href}"]`,
  text: { title: `shell.nav.${id}`, body: `learn.pages.${id}` },
});

const tour = (s: Setting): Step[] => [
  { id: "hello" },
  ...when(s.drawer, {
    id: "openMenu",
    target: ".menu-button",
    act: "tap",
    done: '.app[data-menu="open"]',
  }),
  { id: "lights", target: ".side-status" },
  ...when(s.pull, { id: "pull", target: ".pull-data", names: { pull: "shell.pullData" } }),
  ...s.pages.map(page),
  ...when(s.drawer, {
    id: "closeMenu",
    target: ".menu-close",
    act: "tap",
    done: '.app:not([data-menu="open"])',
  }),
  { id: "lanes", target: ".choices.lanes" },
  { id: "stages", target: ".lane-panel ol.steps" },
  { id: "barrier", target: BARRIER },
  { id: "mode", target: ".lane-mode", names: { start: "gate.mode.start" } },
  ...when(s.emergency, {
    id: "emergency",
    target: ".emergency-button",
    names: { lower: "emergency.buttons.lower", end: "emergency.endHold" },
  }),
];

/** What the gate keeper ticks at the checklist. */
const checks = (s: Setting): Step[] => [
  {
    id: "ppe",
    target: "label.check:has([name=apd_ok])",
    act: "tap",
    done: "[name=apd_ok]:checked",
  },
  ...when(s.cargoCheck, {
    id: "cargo",
    target: "label.check:has([name=qty_ok])",
    act: "tap",
    done: "[name=qty_ok]:checked",
  }),
];

const truckIn = (s: Setting): Step[] => [
  { id: "idle", target: ".lane-panel .lane-state", enter: "clear" },
  { id: "read", target: ".id-checks", act: "wait", done: READS_IN, enter: "truckIn" },
  ...when(s.docCheck, {
    id: "document",
    target: ".document-input .tag-picks li button",
    act: "tap",
    done: ".lane-panel:not(:has(.document-input))",
    enter: "checkIn",
    names: { use: "gate.docPick", check: "gate.docCheck", skip: "gate.docSkip" },
  }),
  { id: "face", target: FACE, act: "wait", done: FACE_OK, enter: "checkIn" },
  ...checks(s),
  {
    id: "open",
    target: OPEN,
    act: "tap",
    done: `${BARRIER}.ok`,
    names: { open: "gate.openBarrier" },
  },
  { id: "pass", target: BARRIER },
];

const truckOut = (s: Setting): Step[] => [
  {
    id: "choose",
    target: ".choices.lanes button.dir-out",
    act: "tap",
    done: ".lane-panel.dir-out",
    enter: "clear",
  },
  { id: "read", target: ".id-checks", act: "wait", done: READS_IN, enter: "truckOut" },
  ...(s.exitCheck
    ? ([
        {
          id: "count",
          target: ".lane-info form label.field",
          act: "fill",
          done: OPEN_READY,
          sample: "count",
          enter: "checkOut",
        },
        {
          id: "send",
          target: OPEN,
          act: "tap",
          done: `${BARRIER}.ok`,
          names: { send: "gate.recordGi" },
        },
      ] satisfies Step[])
    : ([
        {
          id: "visit",
          target: ".lane-panel .lane-state",
          act: "wait",
          done: `${BARRIER}.ok`,
          enter: "checkOut",
        },
      ] satisfies Step[])),
  { id: "pass", target: BARRIER },
];

// as `enforcement: warn` (every site) shows it: a failed check goes on to the checklist, marked red
// shortcut: `block` is not practised, add its Izinkan once a site runs it
const held = (s: Setting): Step[] => [
  { id: "why" },
  { id: "face", target: ".crew-missing", enter: "failedFace" },
  {
    id: "rescan",
    target: ".face-retry > button", // not the camera's own switch above it
    act: "tap",
    done: ".lane-panel:not(:has(.face-retry))",
    names: { rescan: "gate.rescanFace" },
  },
  { id: "matched", target: FACE, act: "wait", done: FACE_OK },
  { id: "tag", target: ".id-checks", enter: "failedTag" },
  ...checks(s).map((step) => ({ ...step, text: wordsOf("in", step.id) })),
  { id: "note", target: "input[name=notes]", act: "fill", done: OPEN_READY, sample: "note" },
  { id: "open", target: OPEN, act: "tap", done: SAVE, names: { open: "gate.openBarrier" } },
  {
    id: "confirm",
    target: SAVE,
    act: "tap",
    done: `${BARRIER}.ok`,
    names: { yes: "gate.openAnyway" },
  },
  {
    id: "stranger",
    target: HOLD,
    enter: "heldStranger",
    names: { register: "gate.registerVehicle" },
  },
  {
    id: "reject",
    target: `${HOLD} .acts button.danger`,
    act: "tap",
    done: REASON,
    names: { reject: "gate.reject" },
  },
  { id: "rejectReason", target: REASON, act: "fill", done: SAVE_READY, sample: "rejectReason" },
  { id: "rejectSend", target: SAVE, act: "tap", done: NO_HOLD, names: { reject: "gate.reject" } },
  { id: "rejected", target: ".lane-panel .lane-state" },
  {
    id: "reset",
    target: ".lane-panel .lane-tools button.danger",
    names: { reset: "gate.reset" },
  },
];

/** The missions this staff can do, in the order to do them; none for one who does not work the gate. */
export function missionsFor(s: Setting): Mission[] {
  if (!s.gate) return [];
  return [
    { id: "tour", screen: "gate", steps: tour(s) },
    { id: "in", screen: "gate", steps: truckIn(s) },
    { id: "out", screen: "gate", steps: truckOut(s) },
    { id: "held", screen: "gate", steps: held(s) },
    ...(s.register
      ? [{ id: "register", screen: "register", steps: registerSteps(s) } satisfies Mission]
      : []),
  ];
}
