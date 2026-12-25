"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { PIN_MIN } from "@/app/petugas/_parts/staff-actions";
import { ButtonIcon } from "@/components/button-icon";
import { edge } from "@/lib/api";
import { useReasonText } from "@/lib/reasons";
import { useSubmit } from "@/lib/use-submit";
import { type NoticeText, ok } from "@/components/notice";
import { PinInput } from "@/components/pin-input";

const PIN_MAX = 8;

interface PinFieldProps {
  name: string;
  label: string;
  value: string;
  onValue: (value: string) => void;
  auto: "current-password" | "new-password";
}

function PinField({ name, label, value, onValue, auto }: PinFieldProps) {
  return (
    <label className="field">
      <span className="label">{label}</span>
      <PinInput
        name={name}
        autoComplete={auto}
        maxLength={PIN_MAX}
        value={value}
        onChange={(e) => onValue(e.target.value.replace(/\D/g, ""))}
        required
      />
    </label>
  );
}

/** The form's state and its save: the current PIN, then the new one twice. */
function usePinForm(onNotice: (text: NoticeText) => void) {
  const t = useTranslations("account");
  const { errorNotice } = useReasonText();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const { saving, submit } = useSubmit((e) => onNotice(errorNotice(e)));
  const save = () =>
    submit(async () => {
      onNotice(null);
      await edge.changeOwnPin(current, next);
      setCurrent("");
      setNext("");
      setAgain("");
      onNotice(ok(t("saved")));
    });
  const ready = current.length >= PIN_MIN && next.length >= PIN_MIN && next === again;
  return { current, setCurrent, next, setNext, again, setAgain, saving, save, ready };
}

/** The staff's own PIN; the current one is checked before the new one takes its place. */
export function PinForm({ onNotice }: { onNotice: (text: NoticeText) => void }) {
  const t = useTranslations("account");
  const f = usePinForm(onNotice);
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>{t("pinTitle")}</h2>
      </div>
      <p className="hint">{t("pinHint")}</p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void f.save();
        }}
      >
        <fieldset disabled={f.saving}>
          <PinField
            name="current"
            label={t("current")}
            value={f.current}
            onValue={f.setCurrent}
            auto="current-password"
          />
          <PinField
            name="pin"
            label={t("next")}
            value={f.next}
            onValue={f.setNext}
            auto="new-password"
          />
          <PinField
            name="again"
            label={t("again")}
            value={f.again}
            onValue={f.setAgain}
            auto="new-password"
          />
          {f.again !== "" && f.again !== f.next && <p className="tag warn">{t("mismatch")}</p>}
          <button type="submit" className="primary" disabled={!f.ready}>
            <ButtonIcon name="check" />
            {f.saving ? t("saving") : t("save")}
          </button>
        </fieldset>
      </form>
    </section>
  );
}
