"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { Select } from "@/components/inputs";
import { type NoticeText, ok } from "@/components/notice";
import { type AudioSettings, testClip } from "@/lib/audio-output";
import { useSubmit } from "@/lib/use-submit";
import { VOICE_CLIPS, type VoiceClip } from "@/lib/voice-player";

interface ClipTestProps {
  settings: AudioSettings; // the ones picked in the panel, saved or not
  onError: (e: unknown) => void;
  onNotice: (notice: NoticeText) => void;
}

/** "Tes suara": one voice clip, played where and as fast as `settings` say. */
export function ClipTest({ settings, onError, onNotice }: ClipTestProps) {
  const t = useTranslations("gateSettingsPage");
  const [clip, setClip] = useState<VoiceClip>(VOICE_CLIPS[0]);
  const { saving, submit } = useSubmit(onError);

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        onNotice(null); // the same failure again pops up again
        void submit(async () => {
          await testClip(settings, clip);
          onNotice(ok(t(`audio.tested.${settings.output}`)));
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
        <ButtonIcon name="sound" />
        {t("audio.test")}
      </button>
    </form>
  );
}
