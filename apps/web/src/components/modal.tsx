"use client";

import { useTranslations } from "next-intl";
import { type FormEvent, useEffect, useId, useRef, useState } from "react";

type Ask = {
  title: string;
  message?: string;
  confirmLabel: string;
  danger?: boolean; // a destructive action: red button
  // ask for a value, like a prompt; secret: masked, with a digit keypad (a PIN)
  input?: { label: string; placeholder?: string; minLength?: number; secret?: boolean };
};

/** The app's own dialogs, centered over the page, instead of the browser's confirm/prompt that drop from the top of the window (lint: no-alert). Render `modal`; the promises settle on close. */
export function useModal() {
  const [open, setOpen] = useState<(Ask & { done: (value: string | null) => void }) | null>(null);

  function ask(a: Ask): Promise<string | null> {
    return new Promise((resolve) =>
      setOpen({
        ...a,
        done: (value) => {
          setOpen(null);
          resolve(value);
        },
      }),
    );
  }

  return {
    confirm: async (a: Omit<Ask, "input">) => (await ask(a)) !== null,
    prompt: (a: Ask & { input: NonNullable<Ask["input"]> }) => ask(a),
    modal: open && <Modal ask={open} onClose={open.done} />,
  };
}

function Modal({ ask, onClose }: { ask: Ask; onClose: (value: string | null) => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const [value, setValue] = useState("");
  const enough = value.trim().length >= Math.max(1, ask.input?.minLength ?? 1);

  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal(); // the platform's modal: dims and locks the page, keeps focus inside
    return () => dialog?.close();
  }, []);

  function submit(e: FormEvent) {
    e.preventDefault();
    if (!ask.input) onClose("");
    else if (enough) onClose(value); // Enter works too: a desk RFID reader ends with one
  }

  return (
    <dialog
      ref={ref}
      className="modal"
      aria-labelledby={titleId}
      onCancel={(e) => {
        e.preventDefault(); // Esc: closed through state, like the buttons
        onClose(null);
      }}
      onClick={(e) => e.target === e.currentTarget && onClose(null)} // the dimmed page around it
    >
      <form onSubmit={submit}>
        <h2 id={titleId}>{ask.title}</h2>
        {ask.message && <p>{ask.message}</p>}
        {ask.input && (
          <input
            type={ask.input.secret ? "password" : "text"}
            inputMode={ask.input.secret ? "numeric" : undefined}
            name="answer"
            autoComplete="off"
            aria-label={ask.input.label}
            placeholder={ask.input.placeholder}
            value={value}
            onChange={(e) => setValue(e.target.value)}
          />
        )}
        <ModalActions
          ask={ask}
          ready={ask.input === undefined || enough}
          onCancel={() => onClose(null)}
        />
      </form>
    </dialog>
  );
}

function ModalActions({
  ask,
  ready,
  onCancel,
}: {
  ask: Ask;
  ready: boolean;
  onCancel: () => void;
}) {
  const t = useTranslations("modal");
  return (
    <div className="modal-actions">
      <button type="button" onClick={onCancel}>
        {t("cancel")}
      </button>
      <button type="submit" className={ask.danger ? "danger" : "primary"} disabled={!ready}>
        {ask.confirmLabel}
      </button>
    </div>
  );
}
