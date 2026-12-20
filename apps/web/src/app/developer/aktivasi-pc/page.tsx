"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";

import { Notice, type NoticeText } from "@/components/notice";
import { Shell } from "@/components/shell";
import { type PcStatus, pc } from "@/lib/pc";
import { useReasonText } from "@/lib/reasons";

import { ActivationForm } from "./_parts/activation-form";
import { PcStatusPanel } from "./_parts/pc-status";
import { UpdateCard } from "./_parts/update-card";

const POLL_MS = 10_000; // the agent reports and queues all day: keep the numbers fresh

/** The agent's status, refreshed every POLL_MS and on demand. A failed refresh keeps the last good status and says why (`problem`); an answer older than the latest refresh is dropped. */
function usePcStatus(onProblem: () => void) {
  const { errorText } = useReasonText();
  const [status, setStatus] = useState<PcStatus | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const latest = useRef(0);

  const refresh = useCallback(async (): Promise<void> => {
    const mine = ++latest.current;
    try {
      const fresh = await pc.status();
      if (mine !== latest.current) return;
      setProblem(null);
      setStatus(fresh);
    } catch (e) {
      if (mine !== latest.current) return;
      onProblem();
      setProblem(errorText(e));
    }
  }, [errorText, onProblem]);

  useEffect(() => {
    const poll = () => void refresh();
    const first = setTimeout(poll, 0); // a timer, so the first answer is not set inside the effect itself
    const id = setInterval(poll, POLL_MS);
    return () => {
      clearTimeout(first);
      clearInterval(id);
    };
  }, [refresh]);

  return { status, problem, refresh };
}

/** Aktivasi PC (Developer only): whether this PC's location agent is activated, how it is doing, and the form that activates it. */
export default function PcPage() {
  const t = useTranslations("pcPage");
  const [notice, setNotice] = useState<NoticeText>(null);
  const clearNotice = useCallback(() => setNotice(null), []); // a new problem replaces an older message
  const { status, problem, refresh } = usePcStatus(clearNotice);

  return (
    <Shell view="devPcs" title={t("title")} subtitle={t("subtitle")}>
      <Notice text={notice} />
      <Notice text={problem} />
      {status && <PcStatusPanel status={status} />}
      {status && !status.activated && <ActivationForm onNotice={setNotice} onActivated={refresh} />}
      <UpdateCard />
    </Shell>
  );
}
