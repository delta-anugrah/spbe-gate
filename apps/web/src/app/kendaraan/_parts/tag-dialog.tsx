"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { FormDialog } from "@/components/form-dialog";
import { TextInput } from "@/components/inputs";
import { info, Notice, type NoticeText } from "@/components/notice";
import { ReaderPick } from "@/components/rfid-reads";
import { edge, type Vehicle } from "@/lib/api";
import { secondsAgo } from "@/lib/rfid";
import { useSubmit } from "@/lib/use-submit";
import { useDeskReader } from "@/app/tag-rfid/_parts/tag-panel";

interface TagPicksProps {
  desk: ReturnType<typeof useDeskReader>;
  picked: string;
  onPick: (epc: string) => void;
}

/** The tags in front of the desk reader as a short list, one Pakai each; the one picked is marked (Abel 2026-12-16: the table was cramped in the dialog). */
function TagPicks({ desk, picked, onPick }: TagPicksProps) {
  const t = useTranslations("vehicles");
  const reads = useTranslations("rfidReads");
  const tags = useTranslations("rfidTags");
  if (desk.readers === null) return null;
  if (desk.readers.length === 0) return <Notice text={info(tags("noReader"))} />;
  const seen = desk.reader?.reads ?? [];
  return (
    <section className="tag-picks" aria-label={t("tagReads")}>
      <div className="tag-picks-head">
        <b>{t("tagReads")}</b>
        <ReaderPick
          readers={desk.readers}
          code={desk.code}
          onCode={desk.setCode}
          live={desk.reader}
        />
      </div>
      {seen.length === 0 ? (
        <p className="hint">{reads("empty")}</p>
      ) : (
        <ul>
          {seen.map((r) => {
            const on = r.epc === picked;
            return (
              <li key={r.epc} className={on ? "on" : undefined}>
                <span>
                  <span className="epc">{r.epc}</span>
                  <small>
                    {reads("line", {
                      antenna: r.antenna,
                      rssi: r.rssi,
                      s: secondsAgo(r.last, desk.now),
                    })}
                  </small>
                </span>
                <button type="button" aria-pressed={on} onClick={() => onPick(r.epc)}>
                  {on ? t("tagPicked") : t("useTag")}
                </button>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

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
      <TagPicks desk={desk} picked={epc.trim()} onPick={setEpc} />
    </FormDialog>
  );
}
