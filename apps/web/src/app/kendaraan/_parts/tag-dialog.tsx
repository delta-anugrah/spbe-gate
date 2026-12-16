"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { FormDialog } from "@/components/form-dialog";
import { TextInput } from "@/components/inputs";
import type { NoticeText } from "@/components/notice";
import { edge, type Vehicle } from "@/lib/api";
import { useSubmit } from "@/lib/use-submit";
import { DeskReads, useDeskReader } from "@/app/tag-rfid/_parts/tag-panel";

interface TagDialogProps {
  vehicle: Vehicle;
  notice: NoticeText;
  onSaved: (v: Vehicle) => Promise<void>;
  onError: (e: unknown) => void; // must be stable: it runs the readers' load
  onClose: () => void;
  cancelLabel?: string; // right after Tambah kendaraan: Nanti saja, the vehicle stays without a tag
}

/** Pasang tag: a tag read by the desk reader (Pakai), or typed into the field by a USB reader in keyboard mode (its Enter saves). */
export function TagDialog({
  vehicle,
  notice,
  onSaved,
  onError,
  onClose,
  cancelLabel,
}: TagDialogProps) {
  const t = useTranslations("vehicles");
  const [epc, setEpc] = useState("");
  const desk = useDeskReader(onError);
  const { saving, submit } = useSubmit(onError);
  const replacing = vehicle.tags.some((x) => x.status === "ACTIVE");
  const save = () => submit(async () => onSaved(await edge.setVehicleTag(vehicle.id, epc.trim())));
  return (
    <FormDialog
      title={t(replacing ? "tagTitleChange" : "tagTitleSet", { plate: vehicle.plate })}
      hint={replacing ? `${t("tagHint")} ${t("tagReplaced")}` : t("tagHint")}
      notice={notice}
      saving={saving}
      submitLabel={saving ? t("saving") : t("saveTag")}
      canSubmit={epc.trim() !== ""}
      onSubmit={() => void save()}
      onClose={onClose}
      cancelLabel={cancelLabel}
    >
      <TextInput
        name="epc"
        className="epc"
        placeholder={t("epcPlaceholder")}
        aria-label={t("epc")}
        value={epc}
        onValue={setEpc}
        spellCheck={false}
        autoFocus // the USB reader types where the focus is
      />
      <DeskReads
        desk={desk}
        title={t("tagReads")}
        action={(read) => (
          <button type="button" onClick={() => setEpc(read.epc)}>
            {t("useTag")}
          </button>
        )}
      />
    </FormDialog>
  );
}
