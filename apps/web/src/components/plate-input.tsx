"use client";

import { useTranslations } from "next-intl";
import { type InputHTMLAttributes, useId, useState } from "react";

import { PLATE_MAX, plateOk, typedPlate } from "@/lib/plate";

type PlateInputProps = Omit<
  InputHTMLAttributes<HTMLInputElement>,
  "value" | "onChange" | "type"
> & {
  value: string;
  onValue: (value: string) => void;
};

/** A plate field: upper case as it is typed, at most PLATE_MAX characters, and once left a red border with the format when it is no Indonesian plate. */
export function PlateInput({ value, onValue, ...rest }: PlateInputProps) {
  const t = useTranslations("plateField");
  const noteId = useId();
  const [left, setLeft] = useState(false);
  const bad = left && value.trim() !== "" && !plateOk(value);
  return (
    <>
      <input
        type="text"
        autoComplete="off"
        autoCapitalize="characters"
        maxLength={PLATE_MAX}
        {...rest}
        value={value}
        aria-invalid={bad || undefined}
        aria-describedby={bad ? noteId : undefined}
        onBlur={() => setLeft(true)}
        onChange={(e) => onValue(typedPlate(e.target.value))}
      />
      {bad && (
        <span id={noteId} className="field-note bad">
          {t("invalid", { max: PLATE_MAX })}
        </span>
      )}
    </>
  );
}
