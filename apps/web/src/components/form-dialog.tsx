"use client";

import { useTranslations } from "next-intl";
import { type ReactNode, useId } from "react";

import { Dialog } from "./dialog";
import { Notice } from "./notice";

interface FormDialogProps {
  title: string;
  hint: string;
  saving: boolean;
  onSubmit: () => void;
  onClose: () => void;
  notice: string | null; // why the last save failed: the page's own notice sits behind the backdrop
  children: ReactNode;
}

/** One form in a modal: its title and hint, the fields locked while it saves, a close button. */
export function FormDialog(props: FormDialogProps) {
  const { title, hint, notice, saving, onSubmit, onClose, children } = props;
  const t = useTranslations("modal");
  const titleId = useId();
  return (
    <Dialog titleId={titleId} onClose={onClose} form>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          onSubmit();
        }}
      >
        <h2 id={titleId}>{title}</h2>
        <p>{hint}</p>
        <Notice text={notice} />
        <fieldset disabled={saving}>{children}</fieldset>
        <div className="modal-actions">
          <button type="button" onClick={onClose}>
            {t("cancel")}
          </button>
        </div>
      </form>
    </Dialog>
  );
}
