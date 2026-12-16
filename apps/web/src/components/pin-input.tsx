"use client";

import { useTranslations } from "next-intl";
import { type InputHTMLAttributes, useState } from "react";

type Props = Omit<InputHTMLAttributes<HTMLInputElement>, "type" | "inputMode">;

/** A PIN field, hidden until its eye button shows it (the gate tablet is shared). */
export function PinInput(props: Props) {
  const t = useTranslations("shell");
  const [shown, setShown] = useState(false);
  const label = shown ? t("hidePin") : t("showPin");
  return (
    <span className="pin-input">
      <input {...props} type={shown ? "text" : "password"} inputMode="numeric" />
      <button
        type="button"
        className="pin-eye"
        aria-label={label}
        aria-pressed={shown}
        title={label}
        onClick={() => setShown((s) => !s)}
      >
        <svg viewBox="0 0 24 24" aria-hidden="true">
          <path d="M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12Z" />
          <circle cx="12" cy="12" r="3" />
          {shown && <path d="M4 4l16 16" />}
        </svg>
      </button>
    </span>
  );
}
