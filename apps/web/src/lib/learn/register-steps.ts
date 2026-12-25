/** The steps of Belajar's Daftar Baru mission. */

import { SAVE, SAVE_READY, type Setting, type Step } from "./step";

const NEXT = ".flow-nav button.primary";
/** Saved: the form is gone (its "Berhasil" may still show) and the way on is open. */
const CAN_GO_ON = `body:not(:has(dialog[open] form)) ${NEXT}:not(:disabled)`;
const AT = { vehicle: 2, driver: 3, document: 4, summary: 5 }; // the flow's numbered steps

const goOn = (id: string, step: keyof typeof AT): Step => ({
  id,
  target: NEXT,
  act: "tap",
  done: `.flow-steps li:nth-child(${AT[step]}).on`,
  names: { next: "registerFlow.next" },
});

const company: Step[] = [
  { id: "plan", target: ".flow-steps" },
  {
    id: "addCompany",
    target: ".flow-pick-head button.primary",
    act: "tap",
    done: "dialog[open] input[name=name]",
    names: { add: "registerFlow.addCompany" },
  },
  {
    id: "companyName",
    target: "dialog[open] input[name=name]",
    act: "fill",
    done: SAVE_READY,
    sample: "company",
  },
  {
    id: "saveCompany",
    target: SAVE,
    act: "tap",
    done: CAN_GO_ON,
    names: { save: "companies.save" },
  },
  goOn("toVehicle", "vehicle"),
];

const vehicle: Step[] = [
  {
    id: "addVehicle",
    target: ".flow-pick-head button.primary",
    act: "tap",
    done: "dialog[open] input[name=plate]",
    names: { add: "registerFlow.addVehicle" },
  },
  {
    id: "plate",
    target: "dialog[open] input[name=plate]",
    act: "fill",
    done: SAVE_READY,
    sample: "plate",
  },
  {
    id: "saveVehicle",
    target: SAVE,
    act: "tap",
    done: "dialog[open] input[name=epc]",
    names: { save: "vehicles.save" },
  },
  {
    id: "tag",
    target: "dialog[open] .tag-picks li button",
    act: "tap",
    done: "dialog[open] .tag-picks li.on",
    enter: "tagHeld",
    names: { use: "vehicles.useTag" },
  },
  {
    id: "side",
    target: "dialog[open] fieldset > .select",
    act: "tap",
    done: SAVE_READY, // the tag is picked already: only its side was missing
    names: { pick: "tagSide.pick", driver: "tagSide.SOPIR", helper: "tagSide.KENEK" },
  },
  { id: "saveTag", target: SAVE, act: "tap", done: CAN_GO_ON, names: { save: "vehicles.saveTag" } },
  goOn("toDriver", "driver"),
];

const driver: Step[] = [
  {
    id: "addDriver",
    target: ".flow-pick-head button.primary",
    act: "tap",
    done: ".flow-body .columns",
    names: { add: "registerFlow.addDriver" },
  },
  {
    id: "consent",
    target: ".flow-body label.check",
    act: "tap",
    done: ".flow-body label.check :checked",
  },
  {
    id: "takeFace",
    target: ".flow-body .columns section:first-child button.primary.wide",
    act: "tap",
    names: { take: "register.capture" },
  },
  {
    id: "face",
    target: ".flow-body .face-guide",
    act: "wait",
    done: ".flow-body .columns section:first-child button.wide:not(.primary):not(:disabled)",
  },
  {
    id: "driverName",
    target: ".flow-body .columns input[name=name]",
    act: "fill",
    done: ".flow-body .columns section:last-child button.primary:not(:disabled)",
    sample: "driver",
  },
  {
    id: "saveDriver",
    target: ".flow-body .columns section:last-child button.primary",
    act: "tap",
    done: CAN_GO_ON,
    names: { save: "registerFlow.saveDriver" },
  },
  goOn("toDocument", "document"),
];

const papers = (allowed: boolean): Step[] =>
  allowed
    ? [
        {
          id: "addDocument",
          target: ".flow-body button.primary.wide",
          act: "tap",
          done: "dialog[open] input[name=number]",
          names: { add: "registerFlow.addDocument", skip: "registerFlow.skip" },
        },
        {
          id: "number",
          target: "dialog[open] input[name=number]",
          act: "fill",
          done: SAVE_READY,
          sample: "document",
        },
        {
          id: "saveDocument",
          target: SAVE,
          act: "tap",
          done: "body:not(:has(dialog[open] form)) .flow-body p.muted + p:not(.hint)",
          names: { save: "documents.save" },
        },
        goOn("toSummary", "summary"),
      ]
    : [{ ...goOn("skipDocument", "summary"), names: { skip: "registerFlow.skip" } }];

/** Daftar Baru from the agent to the summary, one new truck. */
export const registerSteps = (s: Setting): Step[] => [
  ...company,
  ...vehicle,
  ...driver,
  ...papers(s.makeDocument),
  { id: "summary", target: ".flow-summary" },
];
