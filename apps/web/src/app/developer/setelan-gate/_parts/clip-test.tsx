"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { Select } from "@/components/inputs";
import { type NoticeText, ok } from "@/components/notice";
import { type AudioOutput, testClip } from "@/lib/audio-output";
import { useSubmit } from "@/lib/use-submit";
import { VOICE_CLIPS, type VoiceClip } from "@/lib/voice-player";

interface ClipTestProps {
  output: AudioOutput; // the one picked in the panel, saved or not
  onError: (e: unknown) => void;
  onNotice: (notice: NoticeText) => void;
}

/** "Tes suara": one voice clip, played where `output` says. */
export function ClipTest({ output, onError, onNotice }: ClipTestProps) {
  const t = useTranslations("gateSettingsPage");
  const [clip, setClip] = useState<VoiceClip>(VOICE_CLIPS[0]);
  const { saving, submit } = useSubmit(onError);

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        onNotice(null); // the same failure again pops up again
        void submit(async () => {
          await testClip(output, clip);
          onNotice(ok(t(`audio.tested.${output}`)));
        });
      }}
    >
      <Select
        name="test_clip"
        aria-label={t("audio.clip")}
        value={clip}
        onValue={(v) => setClip(v as VoiceClip)}
      >
        {VOICE_CLIPS.map((c) => (
          <option key={c} value={c}>
            {t(`audio.clips.${c}`)}
          </option>
        ))}
      </Select>
      <button
        type="submit"
        disabled={saving}
        onClick={(e) => {
          if (e.detail > 1) e.preventDefault(); // a double click plays once
        }}
      >
        {t("audio.test")}
      </button>
    </form>
  );
}
