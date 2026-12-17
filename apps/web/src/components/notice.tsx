"use client";

import { useTranslations } from "next-intl";
import { useEffect, useId, useSyncExternalStore } from "react";
import { createPortal } from "react-dom";

import { Dialog, DialogHead } from "./dialog";
import { IconAlert, IconCheck } from "./modal-icons";

/** A page's one-line feedback: plain text is a failure (red), `ok()` a success (green), `info()` neutral guidance. */
export type NoticeText = string | { ok: string } | { info: string } | null;
type Popup = string | { ok: string };

export const ok = (text: string): NoticeText => ({ ok: text });
export const info = (text: string): NoticeText => ({ info: text });

const OK_CLOSE_MS = 3000;

// one modal per message: a page and its open form often both hold the same notice
let shown: { text: Popup; owner: string } | null = null;
const listeners = new Set<() => void>();
function show(next: typeof shown) {
  shown = next;
  listeners.forEach((listener) => listener());
}
function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => void listeners.delete(listener);
}
const hide = () => show(null);

/** A failure or a success in a modal over everything, the page blurred behind it (Abel 2026-12-17): a failure stays until closed, a success closes itself after 3 s. */
function NoticeModal({ text }: { text: Popup }) {
  const t = useTranslations("modal");
  const titleId = useId();
  const good = typeof text !== "string";
  useEffect(() => {
    if (typeof text === "string") return;
    const timer = setTimeout(hide, OK_CLOSE_MS);
    return () => clearTimeout(timer);
  }, [text]);
  // a modal dialog sits in the top layer: above an open form's modal, never trapped in a blurred panel
  return createPortal(
    <Dialog titleId={titleId} onClose={hide}>
      <div className={`modal-body notice-modal ${good ? "ok" : "bad"}`}>
        <DialogHead titleId={titleId} title={good ? t("success") : t("failed")} onClose={hide} />
        <p role={good ? "status" : "alert"}>
          <span className={good ? "modal-icon ok" : "modal-icon bad"}>
            {good ? <IconCheck /> : <IconAlert />}
          </span>
          {good ? text.ok : text}
        </p>
        <div className="modal-actions">
          <button type="button" onClick={hide}>
            {t("close")}
          </button>
        </div>
      </div>
    </Dialog>,
    document.body,
  );
}

function split(text: NoticeText): { popup: Popup | null; inline: string | null } {
  if (text === null) return { popup: null, inline: null };
  if (typeof text === "object" && "info" in text) return { popup: null, inline: text.info };
  return { popup: text, inline: null };
}

/** A failure or a success pops up as a modal (NoticeModal); `info()` stays inline where it is. */
export function Notice({ text }: { text: NoticeText }) {
  const id = useId();
  const current = useSyncExternalStore(
    subscribe,
    () => shown,
    () => null,
  );
  const { popup, inline } = split(text);
  useEffect(() => {
    if (popup === null) return;
    if (shown?.text !== popup) show({ text: popup, owner: id }); // the same message held by another Notice shows once
    return () => {
      if (shown?.owner === id) hide();
    };
  }, [popup, id]);
  if (inline !== null)
    return (
      <p className="notice" role="status">
        {inline}
      </p>
    );
  return popup !== null && current?.owner === id && current.text === popup ? (
    <NoticeModal text={popup} />
  ) : null;
}
