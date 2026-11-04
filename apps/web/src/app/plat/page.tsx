"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { Notice } from "@/components/notice";
import { Shell } from "@/components/shell";
import { type AnprSource, edge } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";
import { usePoll } from "@/lib/use-poll";

import { CaptureView } from "./_parts/capture-view";
import { SourcePanel } from "./_parts/source-panel";

const POLL_MS = 1000;

/** Plat: the gate's ANPR camera (or a recorded gate video) and the last plate it read. */
export default function PlatePage() {
  const t = useTranslations("plate");
  const { errorText } = useReasonText();
  const [notice, setNotice] = useState<string | null>(null);
  const [sources, setSources] = useState<AnprSource[]>([]);
  const [source, setSource] = useState<string | null>(null);
  // The live view reads plates as it plays; ask every second for the last plate it read.
  const load = useCallback(
    () => (source ? edge.plateCapture(source) : Promise.resolve(null)),
    [source],
  );
  const [capture, setCapture] = usePoll(source ? load : null, POLL_MS);

  useEffect(() => {
    edge
      .anprSources()
      .then((list) => {
        setSources(list);
        setSource(list[0]?.id ?? null);
      })
      .catch((e: unknown) => setNotice(errorText(e)));
  }, [errorText]);

  function choose(id: string) {
    setSource(id);
    setCapture(null);
  }

  return (
    <Shell view="plate" title={t("title")} subtitle={t("subtitle")}>
      <Notice text={notice} />
      <div className="columns">
        <SourcePanel sources={sources} source={source} onChoose={choose} onNotice={setNotice} />
        <section className="panel">
          <div className="panel-head">
            <h2>{t("result")}</h2>
            <span className="muted">{t("resultHint")}</span>
          </div>
          {source && capture ? (
            <CaptureView source={source} capture={capture} />
          ) : (
            <p className="muted" role="status">
              {t("waiting")}
            </p>
          )}
        </section>
      </div>
    </Shell>
  );
}
