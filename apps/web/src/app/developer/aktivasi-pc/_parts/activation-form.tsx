"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { ButtonIcon } from "@/components/button-icon";
import { FormPanel } from "@/components/form-panel";
import { TextInput } from "@/components/inputs";
import { ApiError } from "@/lib/api";
import { bacaQr, rapikanKode } from "@/lib/kode-aktivasi";
import { pc } from "@/lib/pc";
import { useReasonText } from "@/lib/reasons";
import { useSubmit } from "@/lib/use-submit";

import { PhotoButton } from "./photo-button";
import type { NoticeText } from "@/components/notice";

const REJECTED_WITH_ID = "Ditolak. ID"; // the agent's words for a refusal that carries an ID for the Perta Solusi Energi team
const CODE_MAX = 40; // the cloud reads at most this much of a typed code

interface ActivationFormProps {
  onNotice: (text: NoticeText) => void;
  onActivated: () => Promise<void>;
}

/** The code, what a QR photo puts in it, and the activation: a code is tidied before it is sent. */
function useActivation({ onNotice, onActivated }: ActivationFormProps) {
  const t = useTranslations("pcPage");
  const { errorText } = useReasonText();
  const [code, setCode] = useState("");
  const [reading, setReading] = useState(false);
  const tidy = rapikanKode(code);

  const failText = (e: unknown): string =>
    e instanceof ApiError &&
    e.reason === "ACTIVATION_FAILED" &&
    String(e.params.message).startsWith(REJECTED_WITH_ID)
      ? `${errorText(e)} ${t("giveId")}`
      : errorText(e);
  const { saving, submit } = useSubmit((e) => onNotice(failText(e)));

  async function readPhoto(file: File): Promise<void> {
    onNotice(null);
    setReading(true);
    const read = await bacaQr(file).catch(() => null);
    setReading(false);
    const found = read === null ? null : rapikanKode(read);
    if (found === null) onNotice(t("qrFailed"));
    else setCode(found);
  }

  const activate = () =>
    submit(async () => {
      if (tidy === null) return;
      onNotice(null);
      await pc.activate(tidy);
      await onActivated();
    });

  return { code, setCode, tidy, reading, readPhoto, saving, activate };
}

/** The code field, "Foto QR" and Aktivasi. */
export function ActivationForm(props: ActivationFormProps) {
  const t = useTranslations("pcPage");
  const f = useActivation(props);
  return (
    <FormPanel
      title={t("formTitle")}
      hint={t("hint")}
      saving={f.saving}
      onSubmit={() => void f.activate()}
    >
      <TextInput
        name="code"
        placeholder={t("codePlaceholder")}
        aria-label={t("code")}
        value={f.code}
        onValue={f.setCode}
        maxLength={CODE_MAX}
        autoCapitalize="characters"
        autoCorrect="off"
        spellCheck={false}
        required
      />
      <div className="acts">
        <PhotoButton reading={f.reading} onFile={(file) => void f.readPhoto(file)} />
        <button type="submit" className="primary" disabled={f.tidy === null}>
          <ButtonIcon name="key" />
          {f.saving ? t("activating") : t("activate")}
        </button>
      </div>
    </FormPanel>
  );
}
