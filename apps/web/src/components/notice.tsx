"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";
import { createPortal } from "react-dom";

import { IconAlert, IconClose } from "./modal-icons";

/** A page's one-line feedback: plain text is a failure (red), `ok()` a success (green), `info()` neutral guidance. */
export type NoticeText = string | { ok: string } | { info: string } | null;

export const ok = (text: string): NoticeText => ({ ok: text });
export const info = (text: string): NoticeText => ({ info: text });

/** A failure pops up at the top of the screen until closed, wherever the page is scrolled, so the operator sees it (Abel 2026-12-16); the rest stays in place. Read out by screen readers: a failure at once (alert), the rest politely (status). */
export function Notice({ text }: { text: NoticeText }) {
  const t = useTranslations("modal");
  const [closed, setClosed] = useState<string | null>(null);
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);
  if (text === null && closed !== null) setClosed(null); // the next failure shows, even the same text
  if (!text) return null;
  if (typeof text === "string")
    return (
      <span ref={setAnchor} hidden>
        {anchor &&
          closed !== text &&
          createPortal(
            <div className="notice bad popup" role="alert">
              <IconAlert />
              <span>{text}</span>
              <button type="button" aria-label={t("close")} onClick={() => setClosed(text)}>
                <IconClose />
              </button>
            </div>,
            // its own dialog, else the page: never a blurred panel, which traps a fixed popup
            anchor.closest("dialog") ?? document.body,
          )}
      </span>
    );
  return (
    <p className={`notice${"ok" in text ? " ok" : ""}`} role="status">
      {"ok" in text ? text.ok : text.info}
    </p>
  );
}
