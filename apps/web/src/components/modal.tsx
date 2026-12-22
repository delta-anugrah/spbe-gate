"use client";

import { useTranslations } from "next-intl";
import { type FormEvent, useId, useRef, useState } from "react";

import { Dialog } from "./dialog";
import { IconAlert, IconCheck, IconClose, IconInfo, IconLock } from "./modal-icons";
import { PinInput } from "./pin-input";

type Ask = {
  title: string;
  message?: string;
  confirmLabel: string;
  danger?: boolean; // a destructive action: red button
  items?: string[]; // a list under the message, e.g. what failed
  // ask for a value, like a prompt; secret: masked, with a digit keypad (a PIN)
  input?: { label: string; placeholder?: string; minLength?: number; secret?: boolean };
};

let asked = 0; // each question's key: a new one starts empty

/** The app's own dialogs, centered over the page, instead of the browser's confirm/prompt that drop from the top of the window (lint: no-alert). Render `modal`; the promises settle on close. */
export function useModal() {
  type Open = Ask & { done: (value: string | null) => void; id: number };
  const [open, setOpen] = useState<Open | null>(null);
  const pending = useRef<Open["done"] | null>(null); // the question on screen, answered "no" if another replaces it

  function ask(a: Ask): Promise<string | null> {
    pending.current?.(null); // never leave a caller awaiting a question nobody can answer
    return new Promise((resolve) => {
      const done = (value: string | null) => {
        if (pending.current === done) {
          pending.current = null;
          setOpen(null);
        }
        resolve(value);
      };
      pending.current = done;
      setOpen({ ...a, done, id: ++asked });
    });
  }

  return {
    confirm: async (a: Omit<Ask, "input">) => (await ask(a)) !== null,
    prompt: (a: Ask & { input: NonNullable<Ask["input"]> }) => ask(a),
    modal: open && <Modal key={open.id} ask={open} onClose={open.done} />, // a new question starts empty
  };
}

function Modal({ ask, onClose }: { ask: Ask; onClose: (value: string | null) => void }) {
  const titleId = useId();
  const [value, setValue] = useState("");
  const enough = value.trim().length >= Math.max(1, ask.input?.minLength ?? 1);

  function submit(e: FormEvent) {
    e.preventDefault();
    if (!ask.input) onClose("");
    else if (enough) onClose(value); // Enter works too: a desk RFID reader ends with one
  }

  return (
    <Dialog titleId={titleId} onClose={() => onClose(null)} stay={ask.input !== undefined}>
      <form onSubmit={submit}>
        <ModalHead ask={ask} titleId={titleId} />
        {ask.items && (
          <ul className="modal-list">
            {ask.items.map((item) => (
              <li key={item}>{item}</li>
            ))}
          </ul>
        )}
        {ask.input?.secret && (
          <PinInput
            name="answer"
            autoComplete="off"
            aria-label={ask.input.label}
            placeholder={ask.input.placeholder}
            value={value}
            onChange={(e) => setValue(e.target.value)}
          />
        )}
        {ask.input && !ask.input.secret && (
          <input
            type="text"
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
    </Dialog>
  );
}

function ModalHead({ ask, titleId }: { ask: Ask; titleId: string }) {
  const icon = ask.danger ? <IconAlert /> : ask.input?.secret ? <IconLock /> : <IconInfo />;
  return (
    <div className="modal-head">
      <span className={ask.danger ? "modal-icon bad" : "modal-icon"}>{icon}</span>
      <div>
        <h2 id={titleId}>{ask.title}</h2>
        {ask.message && <p>{ask.message}</p>}
      </div>
    </div>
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
      {/* red Batal beside a plain action; beside a red (destructive) one it stays plain */}
      <button type="button" className={ask.danger ? undefined : "danger"} onClick={onCancel}>
        <IconClose />
        {t("cancel")}
      </button>
      <button type="submit" className={ask.danger ? "danger" : "primary"} disabled={!ready}>
        <IconCheck />
        {ask.confirmLabel}
      </button>
    </div>
  );
}
