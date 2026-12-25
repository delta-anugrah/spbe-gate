"use client";

import { useTranslations } from "next-intl";

import { ButtonIcon } from "@/components/button-icon";
import type { Lane } from "@/lib/api";
import { useGateVoice } from "@/lib/use-gate-voice";

/** Plays the lane's voice events here; a button while the browser wants a tap before it plays sound. */
export function VoiceUnlock({ lane }: { lane: Lane | null }) {
  const t = useTranslations("gateVoice");
  const { locked, unlock } = useGateVoice(lane);
  if (!locked) return null;
  return (
    <button type="button" className="primary" onClick={unlock}>
      <ButtonIcon name="sound" />
      {t("unlock")}
    </button>
  );
}
