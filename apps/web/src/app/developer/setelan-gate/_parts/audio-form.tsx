"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { Select } from "@/components/inputs";
import type { NoticeText } from "@/components/notice";
import { AUDIO_OUTPUTS, type AudioOutput, audioOutput } from "@/lib/audio-output";
import { useSubmit } from "@/lib/use-submit";

import { ClipTest } from "./clip-test";

interface AudioFormProps {
  onSaved: () => void;
  onError: (e: unknown) => void;
  onNotice: (notice: NoticeText) => void;
}

/** Where the gate's voice clips play: the tablet, the mini PC's speaker or both; loads its own value. */
export function AudioForm({ onSaved, onError, onNotice }: AudioFormProps) {
  const t = useTranslations("gateSettingsPage");
  const [draft, setDraft] = useState<AudioOutput | null>(null);
  const { saving, submit } = useSubmit(onError);

  useEffect(() => {
    audioOutput
      .get()
      .then((r) => setDraft(r.output))
      .catch(onError);
  }, [onError]);

  if (draft === null) return null;
  return (
    <section className="panel">
      <h2>{t("audio.title")}</h2>
      <p className="muted">{t("audio.hint")}</p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void submit(async () => {
            setDraft((await audioOutput.save(draft)).output);
            onSaved();
          });
        }}
      >
        <Select
          name="audio_output"
          aria-label={t("audio.title")}
          value={draft}
          onValue={(v) => setDraft(v as AudioOutput)}
        >
          {AUDIO_OUTPUTS.map((output) => (
            <option key={output} value={output}>
              {t(`audio.${output}`)}
            </option>
          ))}
        </Select>
        <button type="submit" className="primary" disabled={saving}>
          {saving ? t("saving") : t("audio.save")}
        </button>
      </form>
      <ClipTest output={draft} onError={onError} onNotice={onNotice} />
    </section>
  );
}
