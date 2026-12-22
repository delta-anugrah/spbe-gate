"use client";

import { useTranslations } from "next-intl";
import { type ReactNode, useId, useLayoutEffect, useRef } from "react";

import { IconClose, IconInfo } from "./modal-icons";

interface DialogProps {
  titleId: string;
  onClose: () => void;
  form?: boolean; // wider, and a click on the dimmed page leaves it open: typed data is not lost
  wide?: boolean; // wider only: a record's details
  still?: boolean; // nothing to type: the dialog itself takes the focus, not its close button
  stay?: boolean; // a question that asks for a value: the dimmed page leaves it open, like a form
  children: ReactNode;
}

/** The platform's modal dialog, centered: it dims and locks the page and keeps focus inside; Esc closes it, and so does the dimmed page around a question. */
export function Dialog(props: DialogProps) {
  const { titleId, onClose, form = false, wide = false, still = false, children } = props;
  const stays = form || props.stay === true;
  const ref = useRef<HTMLDialogElement>(null);

  useLayoutEffect(() => {
    const dialog = ref.current;
    dialog?.showModal(); // before the children's effects: a canvas inside measures itself open, not hidden
    if (still) dialog?.focus();
    return () => dialog?.close();
  }, [still]);

  return (
    <dialog
      ref={ref}
      className={form || wide ? "modal wide" : "modal"}
      aria-labelledby={titleId}
      tabIndex={still ? -1 : undefined}
      onCancel={(e) => {
        if (e.target !== e.currentTarget) return; // Esc on a question opened from inside this dialog
        e.preventDefault(); // Esc: closed through state, like the buttons
        onClose();
      }}
      onClick={(e) => !stays && e.target === e.currentTarget && onClose()} // the dimmed page around it
    >
      {children}
    </dialog>
  );
}

/** A dialog's head: its title, a line under it, and the close button; it stays in view while the body scrolls. */
export function DialogHead(props: {
  titleId: string;
  title: ReactNode;
  sub?: ReactNode;
  onClose: () => void;
}) {
  const t = useTranslations("modal");
  return (
    <header className="modal-title">
      <div>
        <h2 id={props.titleId}>{props.title}</h2>
        {props.sub && <p>{props.sub}</p>}
      </div>
      <button
        type="button"
        className="modal-x"
        aria-label={t("close")}
        title={t("close")}
        onClick={props.onClose}
      >
        <IconClose />
      </button>
    </header>
  );
}

/** Nothing to show yet: an icon and a quiet line, in place of a list. */
export function DialogEmpty({ text }: { text: string }) {
  return (
    <p className="modal-empty">
      <IconInfo />
      {text}
    </p>
  );
}

/** A dialog that shows something (a record, its history): the head with its close button, the body, then its actions if it has any. */
export function InfoDialog(props: {
  title: ReactNode;
  sub?: ReactNode;
  onClose: () => void;
  actions?: ReactNode;
  wide?: boolean;
  children: ReactNode;
}) {
  const titleId = useId();
  return (
    <Dialog titleId={titleId} onClose={props.onClose} wide={props.wide} still>
      <div className="modal-body">
        <DialogHead titleId={titleId} title={props.title} sub={props.sub} onClose={props.onClose} />
        {props.children}
        {props.actions && <div className="modal-actions">{props.actions}</div>}
      </div>
    </Dialog>
  );
}
