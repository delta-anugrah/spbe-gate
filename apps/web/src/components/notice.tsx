"use client";

import { useTranslations } from "next-intl";
import { useEffect, useId, useSyncExternalStore } from "react";
import { createPortal } from "react-dom";

import { ButtonIcon } from "./button-icon";
import { Dialog, DialogHead } from "./dialog";
import { IconAlert, IconCheck } from "./modal-icons";

/** A page's one-line feedback: plain text or `fail()` is a failure (red), `ok()` a success (green), `info()` neutral guidance. */
export type NoticeText = string | { ok: string } | { fail: string } | { info: string } | null;
type Popup = string | { ok: string } | { fail: string };

export const ok = (text: string): NoticeText => ({ ok: text });
// a new object each time: the same failure again pops up again (a page holding the same string never redraws)
export const fail = (text: string): NoticeText => ({ fail: text });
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
// the last message closed (Tutup, Esc, the 3 s of a success): a form opened later with the page's notice never shows it again
let closed: Popup | null = null;
const hide = () => {
  closed = shown?.text ?? closed;
  show(null);
};

/** A failure or a success in a modal over everything, the page blurred behind it (Abel 2026-12-17): a failure stays until closed, a success closes itself after 3 s. */
function NoticeModal({ text }: { text: Popup }) {
  const t = useTranslations("modal");
  const titleId = useId();
  const good = typeof text !== "string" && "ok" in text;
  const body = typeof text === "string" ? text : "ok" in text ? text.ok : text.fail;
  useEffect(() => {
    if (typeof text === "string" || !("ok" in text)) return;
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
          {body}
        </p>
        <div className="modal-actions">
          <button type="button" onClick={hide}>
            <ButtonIcon name="close" />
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
    if (popup === null || popup === closed) return;
    if (shown?.text !== popup) show({ text: popup, owner: id }); // the same message held by another Notice shows once
    return () => {
      if (shown?.owner === id) show(null);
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
