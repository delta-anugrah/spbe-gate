"use client";

import { useTranslations } from "next-intl";
import { useCallback, useState } from "react";

import { Notice } from "@/components/notice";
import { Shell } from "@/components/shell";
import { pc } from "@/lib/pc";
import { useReasonText } from "@/lib/reasons";
import { usePoll } from "@/lib/use-poll";

import { ActivationForm } from "./_parts/activation-form";
import { PcStatusPanel } from "./_parts/pc-status";

const POLL_MS = 10_000; // the agent reports and queues all day: keep the numbers fresh

/** Aktivasi PC (Developer only): whether this PC's location agent is activated, how it is doing, and the form that activates it. */
export default function PcPage() {
  const t = useTranslations("pcPage");
  const { errorText } = useReasonText();
  const [notice, setNotice] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null); // why the status is missing, cleared by the next good answer

  const load = useCallback(
    () =>
      pc.status().then(
        (status) => {
          setProblem(null);
          return status;
        },
        (e: unknown) => {
          setProblem(errorText(e));
          throw e;
        },
      ),
    [errorText],
  );
  const [status, setStatus] = usePoll(load, POLL_MS);
  const reload = () => load().then(setStatus, () => setStatus(null));

  return (
    <Shell view="devPcs" title={t("title")} subtitle={t("subtitle")}>
      <Notice text={notice ?? problem} />
      {status && <PcStatusPanel status={status} />}
      {status && !status.aktif && <ActivationForm onNotice={setNotice} onActivated={reload} />}
    </Shell>
  );
}
