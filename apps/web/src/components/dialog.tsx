"use client";

import { type ReactNode, useEffect, useRef } from "react";

interface DialogProps {
  titleId: string;
  onClose: () => void;
  form?: boolean; // wider, and a click on the dimmed page leaves it open: typed data is not lost
  children: ReactNode;
}

/** The platform's modal dialog, centered: it dims and locks the page and keeps focus inside; Esc closes it, and so does the dimmed page around a question. */
export function Dialog({ titleId, onClose, form = false, children }: DialogProps) {
  const ref = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);

  return (
    <dialog
      ref={ref}
      className={form ? "modal wide" : "modal"}
      aria-labelledby={titleId}
      onCancel={(e) => {
        e.preventDefault(); // Esc: closed through state, like the buttons
        onClose();
      }}
      onClick={(e) => !form && e.target === e.currentTarget && onClose()} // the dimmed page around it
    >
      {children}
    </dialog>
  );
}
