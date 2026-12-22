"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { Viewer } from "@/components/viewer";
import { type AnprSource, edge, platePreviewUrl } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";
import type { NoticeText } from "@/components/notice";

interface SourcePanelProps {
  sources: AnprSource[];
  source: string | null;
  onChoose: (id: string) => void;
  onNotice: (text: NoticeText) => void;
}

/** Play and pause a recorded gate video; a live camera has no controls (null). */
function usePlayback(
  source: string | null,
  isVideo: boolean,
  onNotice: (text: NoticeText) => void,
) {
  const { errorNotice } = useReasonText();
  const [playing, setPlaying] = useState<boolean | null>(null);

  useEffect(() => {
    if (!source || !isVideo) return;
    edge
      .playback(source)
      .then((p) => setPlaying(p.playing))
      .catch((e: unknown) => onNotice(errorNotice(e)));
  }, [source, isVideo, onNotice, errorNotice]);

  async function toggle() {
    if (!source || playing === null) return;
    try {
      setPlaying((await edge.setPlayback(source, !playing)).playing);
    } catch (e) {
      onNotice(errorNotice(e));
    }
  }

  return { playing: isVideo ? playing : null, toggle };
}

function SourceChoices({ sources, source, onChoose }: Omit<SourcePanelProps, "onNotice">) {
  const t = useTranslations("plate");
  if (sources.length <= 1) return null;
  return (
    <div className="choices" role="group" aria-label={t("sources")}>
      {sources.map((s) => (
        <button key={s.id} aria-pressed={s.id === source} onClick={() => onChoose(s.id)}>
          {s.label}
        </button>
      ))}
    </div>
  );
}

/** The camera or video the plates are read from, with a source picker when there are several. */
export function SourcePanel({ sources, source, onChoose, onNotice }: SourcePanelProps) {
  const t = useTranslations("plate");
  const current = sources.find((s) => s.id === source);
  const { playing, toggle } = usePlayback(source, current?.video ?? false, onNotice);
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{t("camera")}</h2>
        <span className="muted">{t("cameraHint")}</span>
      </div>
      <SourceChoices sources={sources} source={source} onChoose={onChoose} />
      <Viewer
        src={source ? platePreviewUrl(source) : null}
        label={current?.label ?? null}
        empty={t("noSource")}
        live={playing !== false}
      >
        {playing === false && <span className="glass">{t("paused")}</span>}
      </Viewer>
      {playing !== null && (
        <button className={`wide${playing ? "" : " primary"}`} onClick={() => void toggle()}>
          {playing ? t("pause") : t("play")}
        </button>
      )}
    </section>
  );
}
