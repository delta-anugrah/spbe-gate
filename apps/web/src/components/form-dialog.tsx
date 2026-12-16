"use client";

import { useTranslations } from "next-intl";
import { type ReactNode, useId } from "react";

import { Dialog, DialogHead } from "./dialog";
import { IconCheck, IconClose } from "./modal-icons";
import { Notice, type NoticeText } from "./notice";

interface FormDialogProps {
  title: string;
  hint: string;
  saving: boolean;
  submitLabel: string;
  canSubmit?: boolean; // false: the fields are not complete yet
  onSubmit: () => void;
  onClose: () => void;
  cancelLabel?: string; // in place of Batal, as a plain button: closing skips a step, loses nothing
  notice: NoticeText; // why the last save failed: the page's own notice sits behind the backdrop
  children: ReactNode;
}

/** One form in a modal: its title and hint, the fields locked while it saves, then Batal and the save side by side. */
export function FormDialog(props: FormDialogProps) {
  const { title, hint, notice, saving, submitLabel, canSubmit = true } = props;
  const t = useTranslations("modal");
  const titleId = useId();
  return (
    <Dialog titleId={titleId} onClose={props.onClose} form>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          e.stopPropagation(); // a form opened from inside another form's modal must not submit that one too
          props.onSubmit();
        }}
      >
        <DialogHead titleId={titleId} title={title} sub={hint} onClose={props.onClose} />
        <Notice text={notice} />
        <fieldset disabled={saving}>{props.children}</fieldset>
        <div className="modal-actions">
          <button
            type="button"
            className={props.cancelLabel ? undefined : "danger"}
            onClick={props.onClose}
          >
            <IconClose />
            {props.cancelLabel ?? t("cancel")}
          </button>
          <button type="submit" className="primary" disabled={saving || !canSubmit}>
            <IconCheck />
            {submitLabel}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
