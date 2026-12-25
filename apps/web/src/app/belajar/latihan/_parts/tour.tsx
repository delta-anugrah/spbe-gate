"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal, flushSync } from "react-dom";

import type { Mission } from "@/lib/learn/step";
import type { Cue } from "@/lib/practice/backend";

import { Card, type CardProps, type Page } from "./card";
import { guard, type as typeIn } from "./guard";
import { Host } from "./host";
import { type Scene, Stage } from "./stage";

const CALM = "(prefers-reduced-motion: reduce)";
const NOTHING: Scene = { target: null, done: null, open: false, wait: false };

function sceneOf(mission: Mission, page: Page): Scene {
  const step = page.kind === "step" ? mission.steps[page.at] : undefined;
  if (!step) return NOTHING;
  return {
    target: step.target ?? null,
    done: step.done ?? null,
    open: step.act === "tap" || step.act === "fill",
    wait: step.act === "wait",
  };
}

interface TourProps extends Pick<CardProps, "mission" | "following" | "onLeave" | "onOpen"> {
  cue: (cue: Cue) => void;
  onEnd: () => void;
}

const FIRST: Page = { kind: "step", at: 0 };

/** The lesson's place in its mission, and the stage that shows it. */
function useLesson({ mission, cue, onEnd }: TourProps) {
  const [host, setHost] = useState<Host | null>(null);
  const [page, setPage] = useState<Page>(FIRST);
  const [met, setMet] = useState(false);
  const stageRef = useRef<Stage | null>(null);
  const coming = useRef<Page>(FIRST);
  const last = useRef({ mission, cue, onEnd });
  useEffect(() => {
    last.current = { mission, cue, onEnd };
  });

  useEffect(() => {
    const made = new Host();
    setHost(made); // eslint-disable-line react-hooks/set-state-in-effect -- the layer exists only in a browser
    document.documentElement.dataset.tour = "";
    const free = guard((el) => stageRef.current?.lit(el) === true);
    return () => {
      free();
      made.remove();
      delete document.documentElement.dataset.tour;
    };
  }, []);

  /** On to the next page; a second call while the card is leaving changes nothing. */
  const turn = (to: Page): void => {
    if (coming.current !== page) return;
    coming.current = to;
    stageRef.current?.next(sceneOf(last.current.mission, to));
  };
  const forward = (): void => {
    if (page.kind !== "step") return;
    const at = page.at + 1;
    turn(at < mission.steps.length ? { kind: "step", at } : { kind: "end" });
  };
  const latest = useRef(forward);
  useEffect(() => {
    latest.current = forward;
  });
  return { host, page, met, stageRef, coming, last, latest, forward, setPage, setMet };
}

/** Starts the stage once its parts are drawn, and moves the lesson on with the presses it asks for. */
function useStage(l: ReturnType<typeof useLesson>, root: React.RefObject<HTMLElement | null>) {
  const { host, stageRef, coming, last, latest, setPage, setMet } = l;
  useEffect(() => {
    const [shade, block, ring, card] = [...(root.current?.children ?? [])] as HTMLElement[];
    if (!host || !shade || !block || !ring || !card) return;
    const enter = (page: Page): void => {
      const step = page.kind === "step" ? last.current.mission.steps[page.at] : undefined;
      if (step?.enter) last.current.cue(step.enter);
      if (page.kind === "end") last.current.onEnd();
    };
    const stepNow = () =>
      coming.current.kind === "step" ? last.current.mission.steps[coming.current.at] : undefined;
    enter(coming.current);
    const made = new Stage(
      { shade, block, ring, card },
      sceneOf(last.current.mission, coming.current),
      {
        swap: () => {
          // the words change while the card is out of sight, so its new size is known before it returns
          flushSync(() => {
            setPage(coming.current);
            setMet(false);
          });
          enter(coming.current);
        },
        met: (now) => {
          setMet(now);
          if (now && stepNow()?.act === "tap") latest.current();
        },
        lost: () => {
          coming.current = { kind: "lost" };
        },
      },
      window.matchMedia(CALM).matches,
    );
    stageRef.current = made;
    const pressed = (e: MouseEvent): void => {
      const step = stepNow();
      if (step?.act !== "tap" || step.done !== undefined) return;
      if (made.lit(e.target as Node)) latest.current();
    };
    document.addEventListener("click", pressed, true);
    return () => {
      document.removeEventListener("click", pressed, true);
      made.stop();
    };
  }, [host, root, stageRef, coming, last, latest, setPage, setMet]);
}

/** The spotlight lesson over a real screen: one lit part, one card that says what to do. */
export function Tour(props: TourProps) {
  const root = useRef<HTMLDivElement>(null);
  const [astray, setAstray] = useState(0); // presses beside the light: each makes it pulse
  const lesson = useLesson(props);
  useStage(lesson, root);
  const { host, page, met, forward } = lesson;
  if (!host) return null;
  const step = page.kind === "step" ? props.mission.steps[page.at] : undefined;
  const miss = () => setAstray((n) => n + 1);
  return createPortal(
    // hidden until the stage has seen the screen loaded (load-wait.ts)
    <div ref={root} className="tour-parts" style={{ visibility: "hidden" }}>
      <div className="tour-shade" aria-hidden="true" onClick={miss} />
      <div className="tour-block" aria-hidden="true" onClick={miss} />
      <div className="tour-ring" aria-hidden="true">
        {astray > 0 && <span key={astray} />}
      </div>
      <section className="tour-card" aria-live="polite" data-shown="false">
        <Card
          {...props}
          page={page}
          met={met}
          onNext={forward}
          onSample={(text) => step?.target && typeIn(step.target, text)}
        />
      </section>
    </div>,
    host.el,
  );
}
