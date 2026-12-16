"use client";

import { useTranslations } from "next-intl";
import { useSyncExternalStore } from "react";

function subscribeScroll(onScroll: () => void): () => void {
  window.addEventListener("scroll", onScroll, { passive: true });
  window.addEventListener("resize", onScroll);
  return () => {
    window.removeEventListener("scroll", onScroll);
    window.removeEventListener("resize", onScroll);
  };
}

const scrolledFar = (): boolean => window.scrollY > window.innerHeight;

/** Back to the top, shown once the page has scrolled about a screen. */
export function ToTop() {
  const t = useTranslations("shell");
  const far = useSyncExternalStore(subscribeScroll, scrolledFar, () => false);
  if (!far) return null;
  const up = (): void => {
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    window.scrollTo({ top: 0, behavior: still ? "auto" : "smooth" });
  };
  return (
    <button
      type="button"
      className="to-top"
      onClick={up}
      aria-label={t("toTop")}
      title={t("toTop")}
    >
      <svg viewBox="0 0 24 24" aria-hidden="true">
        <path d="M12 19V5M6 11l6-6 6 6" />
      </svg>
    </button>
  );
}
