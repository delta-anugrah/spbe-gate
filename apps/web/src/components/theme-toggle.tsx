"use client";

import { useTranslations } from "next-intl";

import { useTheme } from "@/lib/use-theme";

/** Light or dark at one tap, kept on this device; the account page also offers following the system. */
export function ThemeToggle() {
  const t = useTranslations("shell");
  const { dark, pick } = useTheme();
  const label = dark ? t("toLight") : t("toDark");
  return (
    <button
      type="button"
      className="theme-toggle"
      aria-label={label}
      title={label}
      onClick={() => pick(dark ? "light" : "dark")}
    >
      <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
        {dark ? (
          <>
            <circle cx="12" cy="12" r="4" />
            <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
          </>
        ) : (
          <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
        )}
      </svg>
    </button>
  );
}
