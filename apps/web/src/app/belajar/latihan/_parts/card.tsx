"use client";

import { useTranslations } from "next-intl";
import type { ReactNode } from "react";

import { ButtonIcon } from "@/components/button-icon";
import type { Mission, Step } from "@/lib/learn/step";

/** What the card shows: a step, a part of the screen that never came, or the end. */
export type Page = { kind: "step"; at: number } | { kind: "lost" } | { kind: "end" };

export interface CardProps {
  mission: Mission;
  page: Page;
  met: boolean; // the step's own condition holds
  following: Mission | null;
  onNext: () => void;
  onSample: (text: string) => void;
  onLeave: () => void;
  onOpen: (mission: Mission) => void;
}

const bold = { b: (chunks: ReactNode) => <b>{chunks}</b> };

/** A step's words, with the names of the buttons it speaks of as the screen shows them. */
function StepText({ mission, step }: { mission: Mission; step: Step }) {
  const t = useTranslations();
  const base = `learn.steps.${mission.id}.${step.id}`;
  const text = step.text ?? { title: `${base}.title`, body: `${base}.body` };
  const names = Object.fromEntries(
    Object.entries(step.names ?? {}).map(([name, key]) => [name, t(key)]),
  );
  return (
    <>
      <h2>{t(text.title, names)}</h2>
      <p>{t.rich(text.body, { ...names, ...bold })}</p>
    </>
  );
}

/** Lanjut, "Isikan contoh", or what the lesson is waiting for. */
function StepActions({ step, met, onNext, onSample }: { step: Step } & CardProps) {
  const t = useTranslations("learn");
  if (step.act === "tap") return <span className="tour-ask">{t("press")}</span>;
  const { sample } = step;
  if (sample !== undefined && !met)
    return (
      <button type="button" onClick={() => onSample(t(`samples.${sample}`))}>
        <ButtonIcon name="edit" />
        {t("sample")}
      </button>
    );
  const waiting = step.act === "wait" && !met;
  return (
    <button
      type="button"
      className="primary"
      disabled={step.act !== undefined && !met}
      onClick={onNext}
    >
      {waiting && <ButtonIcon name="clock" />}
      {waiting ? t("waiting") : t("next")}
      {!waiting && <ButtonIcon name="next" />}
    </button>
  );
}

function StepCard(props: CardProps & { at: number }) {
  const { mission, at, onLeave } = props;
  const t = useTranslations("learn");
  const step = mission.steps[at];
  if (!step) return null;
  return (
    <>
      <div className="tour-head">
        <span>{t(`missions.${mission.id}.title`)}</span>
        <span>{t("count", { at: at + 1, all: mission.steps.length })}</span>
      </div>
      <progress max={mission.steps.length} value={at + 1} aria-hidden="true" />
      <StepText mission={mission} step={step} />
      <div className="tour-acts">
        <button type="button" className="tour-leave" onClick={onLeave}>
          <ButtonIcon name="close" />
          {t("leave")}
        </button>
        <StepActions {...props} step={step} />
      </div>
    </>
  );
}

/** The mission done: the next one, or back to the list. */
function EndCard({ mission, following, onLeave, onOpen }: CardProps) {
  const t = useTranslations("learn");
  return (
    <>
      <h2>{t("end")}</h2>
      <p>{t.rich(`missions.${mission.id}.done`, bold)}</p>
      <div className="tour-acts">
        <button type="button" className={following ? undefined : "primary"} onClick={onLeave}>
          <ButtonIcon name="back" />
          {t("toList")}
        </button>
        {following && (
          <button type="button" className="primary" onClick={() => onOpen(following)}>
            {t("following", { title: t(`missions.${following.id}.title`) })}
            <ButtonIcon name="next" />
          </button>
        )}
      </div>
    </>
  );
}

function LostCard({ mission, onLeave, onOpen }: CardProps) {
  const t = useTranslations("learn");
  return (
    <>
      <h2>{t("lost")}</h2>
      <p>{t("lostBody")}</p>
      <div className="tour-acts">
        <button type="button" onClick={onLeave}>
          <ButtonIcon name="back" />
          {t("toList")}
        </button>
        <button type="button" className="primary" onClick={() => onOpen(mission)}>
          <ButtonIcon name="refresh" />
          {t("again")}
        </button>
      </div>
    </>
  );
}

export function Card(props: CardProps) {
  const { page } = props;
  if (page.kind === "step") return <StepCard {...props} at={page.at} />;
  return page.kind === "end" ? <EndCard {...props} /> : <LostCard {...props} />;
}
