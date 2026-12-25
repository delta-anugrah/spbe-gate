"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { Select } from "@/components/inputs";
import type { NoticeText } from "@/components/notice";
import {
  AUDIO_OUTPUTS,
  type AudioOutput,
  type AudioSettings,
  audioOutput,
} from "@/lib/audio-output";
import { useSubmit } from "@/lib/use-submit";
import { VOICE_SPEEDS, type VoiceSpeed } from "@/lib/voice-player";

import { ClipTest } from "./clip-test";

interface AudioFormProps {
  onSaved: () => void;
  onError: (e: unknown) => void;
  onNotice: (notice: NoticeText) => void;
}

/** How fast the tablet plays the clips; the gate speaker (aplay) always plays them at 1x. */
function SpeedSelect({ speed, onSpeed }: { speed: VoiceSpeed; onSpeed: (s: VoiceSpeed) => void }) {
  const t = useTranslations("gateSettingsPage");
  return (
    <Select
      name="voice_speed"
      aria-label={t("audio.speed")}
      value={speed}
      onValue={(v) => onSpeed(Number(v) as VoiceSpeed)}
    >
      {VOICE_SPEEDS.map((s) => (
        <option key={s} value={s}>
          {t(`audio.speeds.${s}`)}
        </option>
      ))}
    </Select>
  );
}

/** Where the gate's voice clips play (the tablet, the mini PC's speaker or both) and how fast on the tablet; loads its own value. */
export function AudioForm({ onSaved, onError, onNotice }: AudioFormProps) {
  const t = useTranslations("gateSettingsPage");
  const [draft, setDraft] = useState<AudioSettings | null>(null);
  const { saving, submit } = useSubmit(onError);

  useEffect(() => {
    audioOutput.get().then(setDraft).catch(onError);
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
            setDraft(await audioOutput.save(draft));
            onSaved();
          });
        }}
      >
        <Select
          name="audio_output"
          aria-label={t("audio.title")}
          value={draft.output}
          onValue={(v) => setDraft({ ...draft, output: v as AudioOutput })}
        >
          {AUDIO_OUTPUTS.map((output) => (
            <option key={output} value={output}>
              {t(`audio.${output}`)}
            </option>
          ))}
        </Select>
        <SpeedSelect speed={draft.speed} onSpeed={(speed) => setDraft({ ...draft, speed })} />
        <button type="submit" className="primary" disabled={saving}>
          <ButtonIcon name="check" />
          {saving ? t("saving") : t("audio.save")}
        </button>
      </form>
      <ClipTest settings={draft} onError={onError} onNotice={onNotice} />
    </section>
  );
}
