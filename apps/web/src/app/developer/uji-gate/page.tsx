"use client";

import { useTranslations } from "next-intl";
import { useSearchParams } from "next/navigation";
import { Suspense } from "react";

import { TabRow } from "@/components/tabs";
import { useMe } from "@/lib/use-switches";

import { GateView } from "../../gate/_parts/gate-view";

const OUT = "keluar";

function GateTest() {
  const t = useTranslations("gateTestPage");
  const out = useSearchParams().get("tab") === OUT;
  const live = useMe()?.switches.live_gate === true;
  const tabs = (
    <>
      <TabRow
        label={t("title")}
        current={out ? OUT : "demo"}
        tabs={[
          { id: "demo", label: t("tabs.demo") },
          { id: OUT, label: t("tabs.out") },
        ]}
      />
      {!out && live && <p className="notice warn">{t("realLane")}</p>}
    </>
  );
  // the key: each tab starts afresh, with its own lanes
  return (
    <GateView key={String(out)} view="devGateTest" simulate={!out} outOnly={out} tabs={tabs} />
  );
}

/** Uji Gate (Developer only): tab Demo, the gate with its devices simulated, and tab Gate Keluar Saja, lane OUT on real devices started by hand, so a truck that never came in through the gate can try the exit (held NO_OPEN_VISIT, allowed with a reason). */
export default function GateTestPage() {
  return (
    <Suspense fallback={null}>
      <GateTest />
    </Suspense>
  );
}
