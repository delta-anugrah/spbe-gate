"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import RegisterFlowPage from "@/app/daftar-baru/page";
import { GateView } from "@/app/gate/_parts/gate-view";
import { mayOpen } from "@/components/may-open";
import { Loading } from "@/components/perta-pas-mark";
import type { Me } from "@/lib/api";
import { browserClock } from "@/lib/clock";
import type { Mission } from "@/lib/learn/step";
import { finish } from "@/lib/learn/progress";
import { type Backend, createBackend } from "@/lib/practice/backend";
import { PRACTICE_PATH, setPractice } from "@/lib/practice/switch";
import { useMe } from "@/lib/use-switches";

import { useMissions } from "../_parts/use-missions";
import { Tour } from "./_parts/tour";
import { useArrival } from "./_parts/use-arrival";

const LIST = "/belajar";
const GATE = "/mulai";
const LANE_KEY = "gate-lane"; // the lane the gate page opens on (gate-view.tsx)
const TELL_MS = 2500; // long enough to read that a truck came

/** The practice's own edge for one mission, in place before its screen mounts; the real gate's lane is put back after. */
function useBackend(me: Me | null, mission: Mission | null): Backend | null {
  const [backend, setBackend] = useState<Backend | null>(null);
  const switches = me?.switches;
  const screen = mission?.screen;
  useEffect(() => {
    if (!switches || !screen) return;
    const made = createBackend({ switches, screen, now: () => browserClock.now() });
    const lane = localStorage.getItem(LANE_KEY);
    localStorage.removeItem(LANE_KEY);
    const restore = () =>
      lane === null ? localStorage.removeItem(LANE_KEY) : localStorage.setItem(LANE_KEY, lane);
    setPractice(made);
    setBackend(made); // eslint-disable-line react-hooks/set-state-in-effect -- the screen may mount only now
    window.addEventListener("pagehide", restore);
    return () => {
      window.removeEventListener("pagehide", restore);
      restore();
      made.stop();
      setPractice(null);
    };
  }, [switches, screen]);
  return backend;
}

/** The mission the address names, kept once found (turning the tablet must not restart it); the list again when it names none of this staff's. */
function useMission(missions: Mission[] | null): Mission | null {
  const [mission, setMission] = useState<Mission | null>(null);
  const wanted = () => new URLSearchParams(window.location.search).get("misi");
  const found = mission ?? missions?.find((m) => m.id === wanted()) ?? null;
  if (found !== mission) setMission(found);
  const none = missions !== null && found === null;
  useEffect(() => {
    if (none) window.location.replace(LIST);
  }, [none]);
  return found;
}

function Screen({ mission, me }: { mission: Mission; me: Me }) {
  if (mission.screen === "register") return <RegisterFlowPage />;
  const live = mayOpen(me, { feature: "gate-langsung" }); // off too while its switch is, as the missions count it
  return <GateView view={live ? "gateLive" : "gate"} simulate={false} />;
}

/** Latihan: one mission on a real screen, its data made up in this browser. A truck at the real gate ends it. */
export default function PracticePage() {
  const t = useTranslations("learn");
  const latest = useMe();
  const [me, setMe] = useState<Me | null>(null);
  if (me === null && latest !== null) setMe(latest); // the first answer stays: a refresh must not restart the lesson
  const missions = useMissions(me);
  const mission = useMission(missions);
  const backend = useBackend(me, mission);
  const [truck, setTruck] = useState(false);
  const onTruck = useCallback(() => {
    setTruck(true);
    setTimeout(() => window.location.assign(GATE), TELL_MS);
  }, []);
  useArrival(onTruck);
  if (truck)
    return (
      <main className="view practice-over" role="alert">
        <div className="panel">
          <h1>{t("truckCame")}</h1>
          <p>{t("truckCameBody")}</p>
        </div>
      </main>
    );
  if (!me || !missions || !mission || !backend) return <Loading text={t("title")} />;
  return (
    <>
      <Screen mission={mission} me={me} />
      <Tour
        mission={mission}
        following={missions[missions.findIndex((m) => m.id === mission.id) + 1] ?? null}
        cue={backend.cue}
        onEnd={() => finish(localStorage, me.id, mission.id)}
        onLeave={() => window.location.assign(LIST)}
        onOpen={(m) => window.location.assign(`${PRACTICE_PATH}?misi=${m.id}`)}
      />
    </>
  );
}
