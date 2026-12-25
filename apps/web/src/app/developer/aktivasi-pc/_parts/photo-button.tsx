"use client";

import { useTranslations } from "next-intl";
import { useRef } from "react";

import { ButtonIcon } from "@/components/button-icon";

interface PhotoButtonProps {
  reading: boolean;
  onFile: (file: File) => void;
}

/** "Foto QR": opens the tablet's camera (a photo works on http, a live camera does not) and hands over the picture. */
export function PhotoButton({ reading, onFile }: PhotoButtonProps) {
  const t = useTranslations("pcPage");
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <input
        ref={input}
        type="file"
        name="photo"
        accept="image/*"
        capture="environment"
        hidden
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = ""; // the same photo can be taken again
          if (file) onFile(file);
        }}
      />
      <button type="button" disabled={reading} onClick={() => input.current?.click()}>
        <ButtonIcon name="camera" />
        {reading ? t("reading") : t("photoQr")}
      </button>
    </>
  );
}
