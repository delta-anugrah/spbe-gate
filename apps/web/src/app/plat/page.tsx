"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { Notice, type NoticeText } from "@/components/notice";
import { Shell } from "@/components/shell";
import { type AnprSource, edge } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";

import { CaptureView } from "./_parts/capture-view";
import { ReadList } from "./_parts/read-list";
import { SourcePanel } from "./_parts/source-panel";
import { usePlateReads } from "./_parts/use-plate-reads";

/** Plat: the gate's ANPR camera (or a recorded gate video) and the last plate it read. */
export default function PlatePage() {
  const t = useTranslations("plate");
  const { errorNotice } = useReasonText();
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
      .catch((e: unknown) => setNotice(errorNotice(e)));
  }, [errorNotice]);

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
