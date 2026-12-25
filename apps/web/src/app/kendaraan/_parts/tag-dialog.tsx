"use client";

import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { FormDialog } from "@/components/form-dialog";
import { TextInput } from "@/components/inputs";
import { info, Notice, type NoticeText } from "@/components/notice";
import { StrengthBadge, useRfidLive } from "@/components/rfid-reads";
import { ActiveTags } from "@/components/tag-side";
import { edge, type Vehicle } from "@/lib/api";
import { activeTags, nextSide, rfid, type RfidReader } from "@/lib/rfid";
import { useSubmit } from "@/lib/use-submit";
import { detected } from "@/app/daftar-rfid/_parts/standby";
import { useWhere } from "@/app/daftar-rfid/_parts/use-standby";

/** Every enabled reader's tags now, IN, OUT and the desk alike, each with where it was read and whose it is. */
function useTagsNow(onError: (e: unknown) => void) {
  const [setup, setSetup] = useState<{ readers: RfidReader[]; vehicles: Vehicle[] } | null>(null);
  const live = useRfidLive();
  useEffect(() => {
    Promise.all([rfid.setup(), edge.vehicles()])
      .then(([{ readers }, vehicles]) =>
        setSetup({ readers: readers.filter((r) => r.enabled), vehicles }),
      )
      .catch(onError);
  }, [onError]);
  if (setup === null) return null;
  return {
    readers: setup.readers.length,
    tags: detected(live?.readers ?? [], setup.readers, setup.vehicles),
  };
}

interface TagPicksProps {
  now: NonNullable<ReturnType<typeof useTagsNow>>;
  picked: string;
  onPick: (epc: string) => void;
}

/** The tags read now as a short list, one Pakai each; one already on a vehicle names it instead. */
function TagPicks({ now, picked, onPick }: TagPicksProps) {
  const t = useTranslations("vehicles");
  const tags = useTranslations("rfidTags");
  const where = useWhere();
  if (now.readers === 0) return <Notice text={info(tags("noReader"))} />;
  return (
    <section className="tag-picks" aria-label={t("tagReads")}>
      <div className="tag-picks-head">
        <b>{t("tagReads")}</b>
      </div>
      {now.tags.length === 0 ? (
        <p className="hint" role="status">
          {t("tagWait")}
        </p>
      ) : (
        <ul>
          {now.tags.map((d) => {
            const on = d.epc === picked;
            return (
              <li key={d.epc} className={on ? "on" : undefined}>
                <span>
                  <span className="epc">{d.epc}</span>
                  <small>
                    {where(d)} <StrengthBadge strength={d.strength} rssi={d.rssi} />
                  </small>
                </span>
                {d.owner ? (
                  <span className="tag warn">{t("tagOwned", { plate: d.owner.plate })}</span>
                ) : (
                  <button type="button" aria-pressed={on} onClick={() => onPick(d.epc)}>
                    <ButtonIcon name="check" />
                    {on ? t("tagPicked") : t("useTag")}
                  </button>
                )}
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

/** Pasang tag: a tag read by any reader, IN, OUT or the desk (Pakai), or typed into the field by a USB reader in keyboard mode (its Enter saves). */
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
  const now = useTagsNow(onError);
  const { saving, submit } = useSubmit(onError);
  const second = activeTags(vehicle).length > 0;
  const save = () =>
    submit(async () => onSaved(await edge.vehicleTag(vehicle.id, epc.trim(), nextSide(vehicle))));
  return (
    <FormDialog
      title={t(second ? "tagTitleAdd" : "tagTitleSet", { plate: vehicle.plate })}
      hint={second ? `${t("tagHint")} ${t("tagSecond")}` : t("tagHint")}
      notice={notice}
      saving={saving}
      submitLabel={saving ? t("saving") : t("saveTag")}
      canSubmit={epc.trim() !== ""}
      onSubmit={() => void save()}
      onClose={onClose}
      cancelLabel={cancelLabel}
    >
      <ActiveTags vehicle={vehicle} />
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
      {now && <TagPicks now={now} picked={epc.trim()} onPick={setEpc} />}
    </FormDialog>
  );
}
