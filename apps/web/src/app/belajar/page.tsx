"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { Loading } from "@/components/perta-pas-mark";
import { Shell } from "@/components/shell";
import type { Mission } from "@/lib/learn/step";
import { finished, offer } from "@/lib/learn/progress";
import { PRACTICE_PATH } from "@/lib/practice/switch";
import { useMe } from "@/lib/use-switches";

import { useMissions } from "./_parts/use-missions";

const GATE = "/mulai"; // the gate this staff may open

interface MissionRowProps {
  mission: Mission;
  number: number;
  done: boolean;
  first: boolean; // the one to do now
}

function MissionRow({ mission, number, done, first }: MissionRowProps) {
  const t = useTranslations("learn");
  // a full page load: the practice page starts, and is left, with nothing kept from a real screen
  const open = () => window.location.assign(`${PRACTICE_PATH}?misi=${mission.id}`);
  return (
    <li className={done ? "done" : undefined}>
      <span className="mission-number" aria-hidden="true">
        {done ? (
          <svg viewBox="0 0 24 24">
            <path d="M6 12.5l4 4 8-9" />
          </svg>
        ) : (
          number
        )}
      </span>
      <div>
        <h2>
          {t(`missions.${mission.id}.title`)}
          {done && <span className="tag ok">{t("finished")}</span>}
        </h2>
        <p>{t(`missions.${mission.id}.about`)}</p>
      </div>
      <button type="button" className={first ? "primary" : undefined} onClick={open}>
        {done && <ButtonIcon name="refresh" />}
        {done ? t("redo") : t("start")}
        {!done && <ButtonIcon name="next" />}
      </button>
    </li>
  );
}

/** Belajar: the missions, each practised on the real screens with made-up data. */
export default function LearnPage() {
  const t = useTranslations("learn");
  const me = useMe();
  const missions = useMissions(me);
  const [done, setDone] = useState<string[]>([]);
  const id = me?.id;
  useEffect(() => {
    if (id === undefined) return;
    offer(localStorage, id);
    setDone(finished(localStorage, id)); // eslint-disable-line react-hooks/set-state-in-effect -- kept in the browser only
  }, [id]);
  const next = missions?.find((m) => !done.includes(m.id));
  return (
    <Shell view="learn" title={t("title")} subtitle={t("subtitle")}>
      <section className="panel">
        <div className="panel-head">
          <h2>{t("heading")}</h2>
        </div>
        <p className="missions-intro">{t.rich("intro", { b: (c) => <b>{c}</b> })}</p>
        {missions ? (
          <ol className="missions">
            {missions.map((m, i) => (
              <MissionRow
                key={m.id}
                mission={m}
                number={i + 1}
                done={done.includes(m.id)}
                first={m === next}
              />
            ))}
          </ol>
        ) : (
          <Loading text={t("title")} />
        )}
        <a className="button missions-gate" href={GATE}>
          {t(next ? "skip" : "toGate")}
        </a>
      </section>
    </Shell>
  );
}
