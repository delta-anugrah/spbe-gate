"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { useReasonText } from "@/lib/reasons";
import { rfid, type TagUpload } from "@/lib/rfid";
import { useSubmit } from "@/lib/use-submit";

const ACCEPTED = new Set(["baru", "sudah"]);

/** One-time: the tags registered here before the cloud did it go to the cloud, with its answer per tag. */
export function TagUploadPanel({ onError }: { onError: (e: unknown) => void }) {
  const t = useTranslations("rfidTags");
  const { reason } = useReasonText(); // TAG_CLOUD_* and AGEN_DOWN live in "reasons"
  const [sent, setSent] = useState<TagUpload[] | null>(null);
  const { saving, submit } = useSubmit(onError);
  const upload = () => submit(async () => setSent(await rfid.uploadTags()));
  const text = (outcome: string) =>
    ACCEPTED.has(outcome) ? t(`upload.${outcome}`) : reason(outcome);
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{t("upload.title")}</h2>
      </div>
      <p className="hint">{t("upload.hint")}</p>
      <button className="primary" disabled={saving} onClick={() => void upload()}>
        <ButtonIcon name="upload" />
        {saving ? t("upload.sending") : t("upload.send")}
      </button>
      {sent && (
        <ul className="lookup-result" role="status" aria-label={t("upload.result")}>
          {sent.length === 0 && <li className="muted">{t("upload.none")}</li>}
          {sent.map((s) => (
            <li key={s.epc}>
              <span className="epc">{s.epc}</span> · <span className="plate small">{s.plate}</span>
              {": "}
              <span className={ACCEPTED.has(s.outcome) ? undefined : "muted"}>
                {text(s.outcome)}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
