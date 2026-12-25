/** Every step of every mission has its words, in both languages, whatever the gate's switches. */

import { describe, expect, it } from "vitest";

import en from "../../../messages/en.json";
import id from "../../../messages/id.json";
import { VIEWS } from "../../components/views";
import { missionsFor } from "./missions";
import type { Setting, Step } from "./step";

const FULL: Setting = {
  docCheck: true,
  cargoCheck: true,
  exitCheck: true,
  drawer: true,
  gate: true,
  pages: VIEWS.filter((v) => v.group !== "developer"), // a new page needs its line in learn.pages
  pull: true,
  emergency: true,
  register: true,
  makeDocument: true,
};
const BARE: Setting = {
  ...FULL,
  docCheck: false,
  cargoCheck: false,
  exitCheck: false,
  makeDocument: false,
};

const at = (messages: object, key: string): unknown =>
  key
    .split(".")
    .reduce<unknown>((o, k) => (o as Record<string, unknown> | undefined)?.[k], messages);

/** The message keys a step shows, and the {names} its own words ask for. */
function missing(messages: object, mission: string, step: Step): string[] {
  const base = `learn.steps.${mission}.${step.id}`;
  const text = step.text ?? { title: `${base}.title`, body: `${base}.body` };
  const keys = [text.title, text.body, ...Object.values(step.names ?? {})];
  if (step.sample) keys.push(`learn.samples.${step.sample}`);
  const words = `${String(at(messages, text.title))} ${String(at(messages, text.body))}`;
  const asked = [...words.matchAll(/\{(\w+)\}/g)].map((m) => String(m[1]));
  return [
    ...keys.filter((k) => typeof at(messages, k) !== "string"),
    ...asked.filter((name) => !step.names?.[name]).map((name) => `${base}: {${name}}`),
  ];
}

describe("missionsFor", () => {
  it.each([
    ["id", id],
    ["en", en],
  ])("has words for every step (%s)", (_, messages) => {
    const lacks = [FULL, BARE].flatMap((s) =>
      missionsFor(s).flatMap((m) => m.steps.flatMap((step) => missing(messages, m.id, step))),
    );
    expect(lacks).toEqual([]);
  });

  it("leaves no step's words unused", () => {
    const used = [FULL, BARE].flatMap((s) =>
      missionsFor(s).flatMap((m) => m.steps.filter((x) => !x.text).map((x) => `${m.id}.${x.id}`)),
    );
    const written = Object.entries(id.learn.steps).flatMap(([m, steps]) =>
      Object.keys(steps).map((step) => `${m}.${step}`),
    );
    expect(written.filter((step) => !used.includes(step))).toEqual([]);
  });

  it("gives a staff only what they may do", () => {
    const ids = (s: Partial<Setting>) => missionsFor({ ...FULL, ...s }).map((m) => m.id);
    expect(ids({})).toEqual(["tour", "in", "out", "held", "register"]);
    expect(ids({ register: false })).toEqual(["tour", "in", "out", "held"]);
    expect(ids({ gate: false })).toEqual([]);
  });

  it("asks for a press or a fill only where it can tell it was done", () => {
    const steps = missionsFor(FULL).flatMap((m) => m.steps);
    const blind = steps.filter((s) => (s.act === "fill" || s.act === "wait") && !s.done);
    expect(blind.map((s) => s.id)).toEqual([]);
  });
});
