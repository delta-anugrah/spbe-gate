"use client";

import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { Notice, type NoticeText } from "@/components/notice";
import { Shell } from "@/components/shell";
import { type AnprSource, edge, type PlateCapture } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";
import { usePoll } from "@/lib/use-poll";

import { CaptureView } from "./_parts/capture-view";
import { ReadList } from "./_parts/read-list";
import { SourcePanel } from "./_parts/source-panel";

const POLL_MS = 1000;
const READS_MAX = 50;

/** The last plate the source read, and the plates read since the page opened (the edge keeps only the last). */
function usePlateReads(source: string | null) {
  const [reads, setReads] = useState<PlateCapture[]>([]);
  // The live view reads plates as it plays; ask every second for the last plate it read.
  const load = useCallback(async () => {
    if (!source) return null;
    const c = await edge.plateCapture(source);
    if (c) setReads((rs) => (rs[0]?.at === c.at ? rs : [c, ...rs].slice(0, READS_MAX)));
    return c;
  }, [source]);
  const [capture, setCapture] = usePoll(source ? load : null, POLL_MS);
  const clear = () => {
    setCapture(null);
    setReads([]);
  };
  return { capture, reads, clear };
}

/** Plat: the gate's ANPR camera (or a recorded gate video) and the last plate it read. */
export default function PlatePage() {
  const t = useTranslations("plate");
  const { errorText } = useReasonText();
  const [notice, setNotice] = useState<NoticeText>(null);
  const [sources, setSources] = useState<AnprSource[]>([]);
  const [source, setSource] = useState<string | null>(null);
  const { capture, reads, clear } = usePlateReads(source);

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
    clear();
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
      <ReadList reads={reads} />
    </Shell>
  );
}
