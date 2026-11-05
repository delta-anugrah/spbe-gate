"use client";

import { useTranslations } from "next-intl";

import { THEMES } from "@/lib/theme";
import { useTheme } from "@/lib/use-theme";

/** Light, dark or the system's scheme, kept on this device. */
export function ThemeChoice() {
  const t = useTranslations("account");
  const { theme, pick } = useTheme();
  return (
    <div className="theme-choice">
      <h3>{t("look")}</h3>
      <div className="choices" role="group" aria-label={t("look")}>
        {THEMES.map((th) => (
          <button key={th} type="button" aria-pressed={th === theme} onClick={() => pick(th)}>
            {t(`themes.${th}`)}
          </button>
        ))}
      </div>
      <p className="hint">{t("lookHint")}</p>
    </div>
  );
}
